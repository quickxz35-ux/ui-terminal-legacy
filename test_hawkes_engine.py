"""
Unit & Integration Tests for HERMES-Audited Hawkes Flow Intensity Engine
Verifies:
1. Ogata MLE calibration across instruments with ~10x arrival-rate differences.
2. Non-overlapping Schmitt-trigger hysteresis states (CASCADE_ACTIVE / COILING / DECAYED).
3. 1m realized-volatility percentile scaling of beta decay rate.
4. Multiplicative safety gate in web_server.AsymmetricRegimeEngine:
   - n < 0.30 NEVER triggers PROVISIONAL GO alone (requires taker_delta > 0 and bid_refill >= 70%).
   - Fast exhaustion unlocks PROVISIONAL GO after >= 1.5s when absorption confirms.
   - Sustained active cascade (CASCADE_ACTIVE) blocks PROVISIONAL GO past 5.0s and revokes stale GO.
"""

import os
import sys
import time

UI_DIR = os.path.dirname(os.path.abspath(__file__))
if UI_DIR not in sys.path:
    sys.path.insert(0, UI_DIR)

from engine.metrics_engine import (
    calibrate_hawkes_mle,
    calculate_hawkes_flow_intensity,
    _update_hawkes_hysteresis_state,
    _HAWKES_STATE_CACHE,
    _COIN_VOL_1M_BUFFER,
    _HAWKES_CALIBRATION_CACHE,
)
from web_server import AsymmetricRegimeEngine


def test_mle_calibration_multiscale():
    # Generate 240 timestamps at ~10 trades/sec vs ~1 trade/sec
    btc_ts = [1000.0 + i * 0.1 + (0.01 if i % 5 == 0 else 0.0) for i in range(240)]
    alt_ts = [1000.0 + i * 1.0 + (0.02 if i % 5 == 0 else 0.0) for i in range(60)]

    fit_btc = calibrate_hawkes_mle(btc_ts)
    fit_alt = calibrate_hawkes_mle(alt_ts)
    assert fit_btc is not None and fit_alt is not None
    assert fit_btc["alpha"] < fit_btc["beta"], "Stationarity violated on BTC fit"
    assert fit_alt["alpha"] < fit_alt["beta"], "Stationarity violated on ALT fit"
    assert fit_btc["mu"] > fit_alt["mu"] * 3.0, (
        f"Expected significantly higher baseline mu for BTC vs ALT: {fit_btc['mu']} vs {fit_alt['mu']}"
    )
    print(f"[PASS] MLE Calibration: BTC mu={fit_btc['mu']:.2f}/s vs ALT mu={fit_alt['mu']:.2f}/s")


def test_hysteresis_non_overlapping():
    _HAWKES_STATE_CACHE.pop("TESTHYST", None)
    assert _update_hawkes_hysteresis_state("TESTHYST", 0.20) == "CASCADE_DECAYED"
    # Stay decayed below exit band 0.42
    assert _update_hawkes_hysteresis_state("TESTHYST", 0.38) == "CASCADE_DECAYED"
    # Enter coiling at 0.45
    assert _update_hawkes_hysteresis_state("TESTHYST", 0.45) == "AVALANCHE_COILING"
    # Enter CASCADE_ACTIVE at >= 0.80
    assert _update_hawkes_hysteresis_state("TESTHYST", 0.84) == "CASCADE_ACTIVE"
    # Hold CASCADE_ACTIVE above 0.65 exit band (prevents flicker around 0.80)
    assert _update_hawkes_hysteresis_state("TESTHYST", 0.70) == "CASCADE_ACTIVE"
    # Drop to coiling below 0.65
    assert _update_hawkes_hysteresis_state("TESTHYST", 0.55) == "AVALANCHE_COILING"
    # Drop to decayed below 0.30
    assert _update_hawkes_hysteresis_state("TESTHYST", 0.24) == "CASCADE_DECAYED"
    print("[PASS] Non-overlapping Schmitt hysteresis bands verified.")


def test_volatility_beta_scaling_and_cascade_decay():
    sym = "SOLVOLTEST"
    _HAWKES_STATE_CACHE.pop(sym, None)
    _HAWKES_CALIBRATION_CACHE.pop(sym, None)
    _COIN_VOL_1M_BUFFER[sym] = _COIN_VOL_1M_BUFFER.get(sym) or __import__("collections").deque(maxlen=288)
    _COIN_VOL_1M_BUFFER[sym].clear()
    # Seed 25 normal 1m vol bars (~10 bps)
    for _ in range(25):
        _COIN_VOL_1M_BUFFER[sym].append(10.0)

    # Low/Normal vol klines (~10 bps) vs extreme vol klines (~35 bps)
    calm_klines = [{"open_time": i, "close": 100.0 * (1.001 ** (i % 2))} for i in range(15)]
    wild_klines = [{"open_time": i, "close": 100.0 * (1.005 if i % 2 else 0.995)} for i in range(15)]

    base_ms = 1_700_000_000_000.0
    # 50 rapid burst prints inside 200ms
    burst_trades = [{"time": base_ms + i * 4.0, "price": 100.0 - i * 0.01, "size": 5.0, "side": "Sell"} for i in range(50)]

    res_burst_calm = calculate_hawkes_flow_intensity(burst_trades, klines=calm_klines, symbol=sym, now_ms=base_ms + 200.0)
    res_burst_wild = calculate_hawkes_flow_intensity(burst_trades, klines=wild_klines, symbol=sym, now_ms=base_ms + 200.0)

    assert res_burst_calm["hawkes_state"] == "CASCADE_ACTIVE", f"Expected CASCADE_ACTIVE, got {res_burst_calm}"
    assert res_burst_wild["beta_decay"] < res_burst_calm["beta_decay"], (
        f"High 1m vol should compress beta_decay: wild={res_burst_wild['beta_decay']} vs calm={res_burst_calm['beta_decay']}"
    )

    # Wait 2.0s after last trade -> cascade intensity decays completely below 0.30
    res_decayed = calculate_hawkes_flow_intensity(burst_trades, klines=calm_klines, symbol=sym, now_ms=base_ms + 2200.0)
    assert res_decayed["branching_n"] < 0.30 and res_decayed["hawkes_state"] == "CASCADE_DECAYED", (
        f"Expected CASCADE_DECAYED after 2s pause, got {res_decayed}"
    )
    print(f"[PASS] Volatility scaling & decay: burst_n={res_burst_calm['branching_n']} -> 2s later_n={res_decayed['branching_n']}")


def test_multiplicative_safety_in_regime_engine():
    engine = AsymmetricRegimeEngine()
    bids_heavy = [(100.0, 50.0), (99.98, 50.0)]  # $10,000 touch depth
    bids_thin = [(98.0, 2.0)]                     # $196 touch depth
    asks = [(100.1, 10.0), (100.2, 10.0)]

    # Initialize BTC baseline on heavy bids
    engine.evaluate_poll("BTC", bids_heavy, asks, 50000, 50000, 100.05)

    # Enter FALLING_KNIFE via Cycle 0 crash
    res_crash = engine.evaluate_poll(
        "BTC", bids_thin, asks, 1000, 500000, 98.05,
        toxic_alarm=True, vpin_status="TOXIC_SELL_CASCADE", taker_delta=-499000,
        hawkes_branching_n=0.90, hawkes_state="CASCADE_ACTIVE"
    )
    assert res_crash["mode"] == "FALLING_KNIFE"
    assert res_crash["provisional_go"] is False

    # 1. CRITICAL: Hawkes decayed (n=0.15) WITHOUT absorption (delta <= 0 or no bid_refill) must NEVER trigger GO
    st = engine._states["BTC"]
    st.entered_at = time.monotonic() - 2.0  # > 1.5s minimum dwell
    res_no_abs = engine.evaluate_poll(
        "BTC", bids_thin, asks, 2000, 5000, 98.05,
        taker_delta=-3000, hawkes_branching_n=0.15, hawkes_state="CASCADE_DECAYED"
    )
    assert res_no_abs["provisional_go"] is False, "Multiplicative safety violated: n<0.30 triggered GO without absorption!"

    # 2. Fast Unlock (< 5.0s, e.g. 2.1s) when BOTH Hawkes decayed AND absorption refill confirm
    st.entered_at = time.monotonic() - 2.1
    bids_refill = [(98.05, 110.0), (98.03, 50.0)]  # > 70% depth restored vs pre-crash $10k
    res_fast_go = engine.evaluate_poll(
        "BTC", bids_refill, asks, 25000, 10000, 98.08,
        taker_delta=15000, hawkes_branching_n=0.18, hawkes_state="CASCADE_DECAYED"
    )
    assert res_fast_go["provisional_go"] is True, f"Expected fast provisional GO at 2.1s, got {res_fast_go}"
    assert "Hawkes Decayed" in res_fast_go["provisional_reason"]

    # 3. Cascade Re-Accelerates (even at 6.5s+ dwell) -> LOCKS OUT / REVOKES GO immediately
    st.entered_at = time.monotonic() - 6.5
    res_revoked = engine.evaluate_poll(
        "BTC", bids_refill, asks, 25000, 10000, 98.08,
        taker_delta=15000, hawkes_branching_n=0.86, hawkes_state="CASCADE_ACTIVE"
    )
    assert res_revoked["provisional_go"] is False, "Expected CASCADE_ACTIVE at 6.5s to revoke/lockout PROVISIONAL GO!"
    print("[PASS] HERMES Multiplicative Safety & Sub-5s Unlock / >5s Cascade Lockout verified.")


if __name__ == "__main__":
    test_mle_calibration_multiscale()
    test_hysteresis_non_overlapping()
    test_volatility_beta_scaling_and_cascade_decay()
    test_multiplicative_safety_in_regime_engine()
    print("\nAll HERMES Hawkes Microstructure Engine tests PASSED!")
