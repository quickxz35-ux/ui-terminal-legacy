"""
Telemetry CLI Tool: Generates Instant Cockpit Telemetry Cards or Full Quantitative Audit
Designed for Option C (Interactive Chat Agent Responses) and Sub-Second Human Decision Support.
Usage:
    python scripts/telemetry_cli.py BTC
    python scripts/telemetry_cli.py --symbol SOL --risk-protocol on
    python scripts/telemetry_cli.py BTC --format json
"""

import sys
import os
import time
import json
import tempfile
import argparse
import concurrent.futures
from typing import Dict, Any
from datetime import datetime
try:
    from zoneinfo import ZoneInfo
    _CHICAGO_TZ = ZoneInfo("America/Chicago")
except ImportError:
    _CHICAGO_TZ = None

def chicago_now_str() -> str:
    """Returns current Chicago time in 12-hour AM/PM format."""
    try:
        dt = datetime.now(_CHICAGO_TZ) if _CHICAGO_TZ else datetime.now()
        return dt.strftime("%I:%M:%S %p")
    except Exception:
        return datetime.now().strftime("%I:%M:%S %p")

# Ensure engine package is in python path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from engine.data_fetcher import (
    clean_symbol,
    fetch_multibook_depth,
    fetch_raw_trades_with_failover,
    fetch_1m_klines,
    fetch_klines_by_interval,
    fetch_1m_scalp_metrics,
    fetch_long_short_ratios,
    fetch_long_short_ratios_by_timeframe,
    compute_volume_pressure_by_timeframe,
    fetch_open_interest_deltas,
    fetch_multi_timeframe_open_interest,
    fetch_all_volume_pressures,
    fetch_all_long_short_ratios,
    fetch_funding_rate
)
from engine.metrics_engine import (
    calculate_complete_microstructure_metrics
)
from engine.derivatives_engine import (
    compute_delta_oi_matrix,
    analyze_funding_and_liquidations,
    analyze_auction_profile,
    compute_exchange_lead_lag_matrix,
    analyze_trader_sentiment_ratios,
    compute_cvd_line_oscillator
)
from engine.htf_smc_engine import analyze_htf_smart_money_structure
from engine.liquidation_engine import compute_liquidation_cascade_levels
from engine.risk_protocol import evaluate_scalp_setup

# Windows console UTF-8 fix
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

def generate_telemetry(
    symbol: str = "SOL",
    risk_enabled: bool = True,
    use_cache: bool = True,
    timeframe: str = "1m",
    vol_timeframe: str = "1m",
    ls_timeframe: str = "5m"
) -> Dict[str, Any]:
    coin, pair = clean_symbol(symbol)
    valid_timeframes = ["1m", "5m", "15m", "1h"]
    tf = timeframe.lower() if str(timeframe).lower() in valid_timeframes else "1m"
    vol_tf = vol_timeframe.lower() if str(vol_timeframe).lower() in valid_timeframes else "1m"
    valid_ls_timeframes = ["5m", "15m", "1h", "4h"]
    ls_tf = ls_timeframe.lower() if str(ls_timeframe).lower() in valid_ls_timeframes else "5m"

    # 0. Micro-cache layer (10.0-second TTL for sub-second agent responses)
    cache_file = os.path.join(tempfile.gettempdir(), f"telemetry_{coin.lower()}_{tf}_{vol_tf}_{ls_tf}.json")
    now = time.time()
    if use_cache and os.path.exists(cache_file):
        try:
            mtime = os.path.getmtime(cache_file)
            if (now - mtime) < 10.0:
                with open(cache_file, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                    if (
                        isinstance(cached, dict)
                        and cached.get("symbol") == coin
                        and cached.get("active_timeframe") == tf
                        and cached.get("vol_timeframe") == vol_tf
                        and cached.get("ls_timeframe") == ls_tf
                    ):
                        return cached
        except Exception:
            pass

    # 1. High-speed parallelized data ingestion across all venues
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as executor:
        fut_mb = executor.submit(fetch_multibook_depth, pair)
        fut_trades = executor.submit(fetch_raw_trades_with_failover, pair, 100)
        fut_klines = executor.submit(fetch_klines_by_interval, pair, tf, 60)
        fut_vol_all = executor.submit(fetch_all_volume_pressures, pair)      # all TFs at once
        fut_ls_all  = executor.submit(fetch_all_long_short_ratios, pair)     # all TFs at once
        fut_oi_all  = executor.submit(fetch_multi_timeframe_open_interest, pair)  # all TFs at once
        fut_funding = executor.submit(fetch_funding_rate, pair)
        fut_htf = executor.submit(analyze_htf_smart_money_structure, pair)
        fut_liq = executor.submit(compute_liquidation_cascade_levels, coin)

        multibook = fut_mb.result()
        trades, trade_venue = fut_trades.result()
        klines, kline_venue = fut_klines.result()
        vol_press_all = fut_vol_all.result()   # dict: {"1m": {...}, "5m": {...}, "15m": {...}, "1h": {...}, "selected": "1m"}
        ls_all        = fut_ls_all.result()    # dict: {"5m": {...}, "15m": {...}, "1h": {...}, "4h": {...}, "selected": "5m"}
        oi_all        = fut_oi_all.result()    # dict: {"5m": {...}, "15m": {...}, "1h": {...}, "4h": {...}, "selected": "5m"}
        funding_data  = fut_funding.result()
        htf_smc = fut_htf.result()
        liquidation_heatmap = fut_liq.result()

    # Resolve single-timeframe views for downstream calculations
    volume_pressure = vol_press_all.get(vol_tf, vol_press_all.get("1m", {}))
    smart_money_mtf = ls_all.get(ls_tf, ls_all.get("5m", {}))
    oi_data = oi_all.get("5m", {"latest_oi": 0.0, "oi_pct_delta_5m": 0.0})
    ls_data = smart_money_mtf

    # 2. Extract Primary Orderbook Depths
    bids = multibook["primary_bids"]
    asks = multibook["primary_asks"]
    binance_mid = multibook.get("binance_mid", 0.0)
    bybit_mid = multibook.get("bybit_mid", 0.0)
    hl_mid = multibook.get("hyperliquid_mid", 0.0)

    # 3. 3-Way Exchange Matrix & Lead-Lag Basis
    lead_lag_matrix = compute_exchange_lead_lag_matrix(
        mid_binance=binance_mid,
        mid_bybit=bybit_mid,
        mid_hyperliquid=hl_mid
    )

    # 4. 1-Minute Scalp Metrics
    scalp_1m = fetch_1m_scalp_metrics(pair)

    # 5. Trader Sentiment Ratios
    top_ls_val = ls_data.get("top_ls_ratio", 1.0)
    glo_ls_val = ls_data.get("global_ls_ratio", 1.0)
    sentiment_analysis = analyze_trader_sentiment_ratios(top_ls_val, glo_ls_val)

    # 6. Complete Microstructure Metrics
    combined_metrics = calculate_complete_microstructure_metrics(
        bids=bids,
        asks=asks,
        trades=trades,
        klines=klines,
        symbol=coin
    )
    combined_metrics.update(scalp_1m)

    # 7. Derivatives & Profile Analysis
    derivatives_matrix = compute_delta_oi_matrix(
        net_delta=combined_metrics.get("net_delta", 0.0),
        oi_pct_delta_5m=oi_data.get("oi_pct_delta_5m", 0.0),
        oi_pct_delta_1m=oi_data.get("oi_pct_delta_1m", 0.0)
    )
    funding_analysis = analyze_funding_and_liquidations(
        funding_rate=funding_data.get("funding_rate", 0.0),
        mark_price=combined_metrics.get("mid_price", 0.0)
    )
    profile_analysis = analyze_auction_profile(trades)

    combined_derivatives = {
        **derivatives_matrix,
        **funding_analysis,
        "lead_lag_matrix": lead_lag_matrix,
        "trader_sentiment": sentiment_analysis,
        "long_short_ratios": ls_data,
        "oi_deltas": oi_data
    }

    # 8. HTF Key Levels Dictionary (PDH/PDL, Asia H/L, 4H H/L, VWAP)
    htf_levels = {
        "pdh": htf_smc.get("pdh", 0.0),
        "pdl": htf_smc.get("pdl", 0.0),
        "asia_high": htf_smc.get("asia_high", 0.0),
        "asia_low": htf_smc.get("asia_low", 0.0),
        "h4_high": htf_smc.get("h4_high", 0.0),
        "h4_low": htf_smc.get("h4_low", 0.0),
        "vwap": htf_smc.get("vwap", 0.0)
    }

    # 9. CVD Line Oscillator & Divergence
    cvd_osc = compute_cvd_line_oscillator(klines)
    combined_derivatives["cvd_oscillator"] = cvd_osc

    # 10. Scalping Risk Protocol Evaluation
    scalp_eval = evaluate_scalp_setup(
        metrics=combined_metrics,
        derivatives=combined_derivatives,
        profile=profile_analysis,
        bids=bids,
        asks=asks,
        symbol=coin,
        enabled=risk_enabled
    )

    # 11. Distance Radar Matrix & Proximity Detection
    mid_px = combined_metrics.get("mid_price", 0.0)
    if mid_px <= 0:
        mid_px = multibook.get("binance_mid", 0.0) or multibook.get("bybit_mid", 0.0) or 1.0

    obs = htf_smc.get("order_blocks", {})
    bull_ob = obs.get("nearest_bullish_ob") or {}
    bear_ob = obs.get("nearest_bearish_ob") or {}
    sess = htf_smc.get("session_benchmarks", {})

    radar_targets = {
        "asia_high": float(sess.get("asia_high", 0.0) or htf_levels.get("asia_high", 0.0)),
        "asia_low": float(sess.get("asia_low", 0.0) or htf_levels.get("asia_low", 0.0)),
        "pdh": float(htf_levels.get("pdh", 0.0)),
        "pdl": float(htf_levels.get("pdl", 0.0)),
        "h4_high": float(htf_levels.get("h4_high", 0.0)),
        "h4_low": float(htf_levels.get("h4_low", 0.0)),
        "bull_ob_top": float(bull_ob.get("top", 0.0)),
        "bull_ob_bot": float(bull_ob.get("bottom", 0.0)),
        "bear_ob_top": float(bear_ob.get("top", 0.0)),
        "bear_ob_bot": float(bear_ob.get("bottom", 0.0)),
        "long_liq": float(liquidation_heatmap.get("long_liq_price", 0.0)),
        "short_liq": float(liquidation_heatmap.get("short_liq_price", 0.0))
    }

    radar_labels = {
        "asia_high": ("Asia High", "Watch for SFP sweep!"),
        "asia_low": ("Asia Low", "Watch for SFP sweep / absorption!"),
        "pdh": ("Previous Day High (PDH)", "Watch for liquidity sweep / rejection!"),
        "pdl": ("Previous Day Low (PDL)", "Watch for liquidity run / defense!"),
        "h4_high": ("4H High", "Watch for breakout or sweep!"),
        "h4_low": ("4H Low", "Watch for breakout or sweep!"),
        "bull_ob_top": ("Bullish Order Block Top", "Watch for institutional demand defense!"),
        "bull_ob_bot": ("Bullish Order Block Bottom", "Watch for institutional demand invalidation!"),
        "bear_ob_top": ("Bearish Order Block Top", "Watch for institutional supply invalidation!"),
        "bear_ob_bot": ("Bearish Order Block Bottom", "Watch for institutional supply defense!"),
        "long_liq": ("Long Liquidation Magnet", "Watch for cascade flush / bounce!"),
        "short_liq": ("Short Liquidation Magnet", "Watch for short squeeze acceleration!"),
    }

    distance_radar_matrix = {}
    for key, target_px in radar_targets.items():
        if target_px > 0 and mid_px > 0:
            dist = target_px - mid_px
            dist_pct = ((target_px - mid_px) / mid_px) * 100.0
            abs_dist_pct = abs(dist_pct)
            if abs_dist_pct < 0.35:
                prox_status = "CRITICAL"
            elif abs_dist_pct < 0.85:
                prox_status = "APPROACHING"
            else:
                prox_status = "NORMAL"
            distance_radar_matrix[key] = {
                "price": round(target_px, 4),
                "distance": round(dist, 4),
                "distance_pct": round(dist_pct, 3),
                "abs_distance_pct": round(abs_dist_pct, 3),
                "proximity_status": prox_status
            }
        else:
            distance_radar_matrix[key] = {
                "price": 0.0,
                "distance": 0.0,
                "distance_pct": 999.0,
                "abs_distance_pct": 999.0,
                "proximity_status": "NORMAL"
            }

    # 12. Real-Time Proximity Alerts (<= 0.5% of any level/OB/cascade pool)
    proximity_alerts = []
    alert_candidates = [
        (k, v) for k, v in distance_radar_matrix.items()
        if v["price"] > 0 and v["abs_distance_pct"] <= 0.5
    ]
    alert_candidates.sort(key=lambda x: x[1]["abs_distance_pct"])

    fmt_px = lambda p: f"${p:,.2f}" if p >= 1.0 else f"${p:g}"

    for key, radar_item in alert_candidates:
        label, hint = radar_labels.get(key, (key, "Monitor for action!"))
        sign = "+" if radar_item["distance_pct"] >= 0 else ""
        alert_msg = f"🎯 PROXIMITY ALERT: Price within {sign}{radar_item['distance_pct']:.2f}% of {label} ({fmt_px(radar_item['price'])}) - {hint}"
        proximity_alerts.append(alert_msg)

    # 13. Dynamic Tactical Gameplan
    if combined_metrics.get("wall_break_hazard"):
        status_headline = "[STAND ASIDE / NO-GO] WALL BREAK HAZARD"
    elif scalp_eval.get("setup_type") == "EMERGENCY_WALL_PULL_EXIT":
        status_headline = "[EMERGENCY EXIT] WALL PULL DETECTED"
    elif scalp_eval.get("setup_type") in ["TOXIC_SWEEP_IN_PROGRESS", "TOXIC_SWEEP_VETO"]:
        status_headline = "[STAND ASIDE / NO-GO] TOXIC SWEEP IN PROGRESS"
    elif scalp_eval.get("verdict") == "GO":
        if "LONG" in scalp_eval.get("setup_type", "") or "LONG" in scalp_eval.get("signal_tag", ""):
            status_headline = "[TACTICAL GO LONG] WALL ABSORPTION CONFIRMED"
        else:
            status_headline = "[TACTICAL GO SHORT] WALL ABSORPTION CONFIRMED"
    elif scalp_eval.get("verdict") == "NO-GO":
        reasons = scalp_eval.get("rationale", ["RISK PROTOCOL VETO"])
        status_headline = f"[STAND ASIDE / NO-GO] {reasons[0].upper()}"
    else:
        plain_st = scalp_eval.get("plain_status", "AWAITING LIQUIDITY TOUCH").upper()
        status_headline = f"[STAND ASIDE / WAIT] {plain_st}"

    micro_px = combined_metrics.get("microprice", 0.0)
    skew_val = combined_metrics.get("skew_top10", 1.0)
    bid_w = combined_metrics.get("major_bid_wall", {})
    ask_w = combined_metrics.get("major_ask_wall", {})
    delta_st = combined_metrics.get("delta_state", "NEUTRAL")
    net_d = combined_metrics.get("net_delta", 0.0)
    delta_acc = combined_metrics.get("delta_acceleration", 0.0)
    micro_diff = micro_px - mid_px

    orderbook_tape_detail = (
        f"Microprice {fmt_px(micro_px)} vs Mid {fmt_px(mid_px)} ({micro_diff:+.2f}) | "
        f"OFI Skew {skew_val:.2f}x | "
        f"Bid Wall {fmt_px(bid_w.get('price', 0.0))} ({bid_w.get('qty', 0):g} sz, pull {bid_w.get('pull_pct', 0.0):.1f}%) vs "
        f"Ask Wall {fmt_px(ask_w.get('price', 0.0))} ({ask_w.get('qty', 0):g} sz, pull {ask_w.get('pull_pct', 0.0):.1f}%) | "
        f"Tape Delta {delta_st} ({net_d:+g}, accel {delta_acc:+g})"
    )

    valid_targets = [
        (k, v) for k, v in distance_radar_matrix.items()
        if v.get("price", 0.0) > 0 and v.get("abs_distance_pct", 999.0) < 900.0
    ]
    if valid_targets:
        valid_targets.sort(key=lambda x: x[1]["abs_distance_pct"])
        n_k, n_v = valid_targets[0]
        n_label, _ = radar_labels.get(n_k, (n_k, ""))
        sign = "+" if n_v["distance_pct"] >= 0 else ""
        nearest_proximity_target = (
            f"{n_label} ({fmt_px(n_v['price'])}) at {sign}{n_v['distance_pct']:.2f}% "
            f"({n_v['distance']:+.2f}) [{n_v['proximity_status']}]"
        )
    else:
        nearest_proximity_target = "None within active range"

    if scalp_eval.get("verdict") == "GO":
        entry_p = scalp_eval.get("entry_price", mid_px)
        stop_p = scalp_eval.get("hard_stop", mid_px)
        tp_p = scalp_eval.get("take_profit_front_run", mid_px)
        execution_mandate = (
            f"Entry {fmt_px(entry_p)} (Shielded) | Hard Stop {fmt_px(stop_p)} (1-2 ticks behind wall) | "
            f"Front-run TP {fmt_px(tp_p)} | Mandatory 45s Scratch Rule: Exit immediately if no +4 ticks within 45s of fill. "
            f"Emergency Wall-Pull Rule: Immediate market exit if defending wall pulls > 40%."
        )
    else:
        wall_ref = bid_w.get("price", mid_px) if "LONG" in scalp_eval.get("setup_type", "") else ask_w.get("price", mid_px)
        execution_mandate = (
            f"Stand aside. If entering, hard invalidation stop must sit 1-2 ticks behind defending wall ({fmt_px(wall_ref)}). "
            f"Invalidate immediately if microprice breaks through wall. Strict 45s scratch rule post-fill."
        )

    dynamic_tactical_gameplan = {
        "status_headline": status_headline,
        "orderbook_tape_detail": orderbook_tape_detail,
        "nearest_proximity_target": nearest_proximity_target,
        "execution_mandate": execution_mandate
    }

    telemetry_data = {
        "symbol": coin,
        "pair": pair,
        "active_timeframe": tf,
        "vol_timeframe": vol_tf,
        "ls_timeframe": ls_tf,
        "venue": multibook.get("primary_venue", "Unknown"),
        "trade_venue": trade_venue,
        "kline_venue": kline_venue,
        "latencies_ms": multibook.get("venue_latencies_ms", {}),
        "lead_lag_matrix": lead_lag_matrix,
        "scalp_1m": scalp_1m,
        "cvd_oscillator": cvd_osc,
        "trader_sentiment": sentiment_analysis,
        "smart_money": {
            "top_trader_long_pct": smart_money_mtf.get("top_long_account_pct", 50.0),
            "retail_long_pct": smart_money_mtf.get("global_long_account_pct", 50.0),
            "summary": smart_money_mtf.get("positioning_divergence", "BALANCED_POSITIONING"),
            "top_trader_ratio": smart_money_mtf.get("top_ls_ratio", 1.0),
            "retail_ratio": smart_money_mtf.get("global_ls_ratio", 1.0)
        },
        "global_long_short_mtf": {
            "timeframe": ls_tf,
            "long_pct": smart_money_mtf.get("global_long_account_pct", 50.0),
            "short_pct": smart_money_mtf.get("global_short_account_pct", 50.0),
            "ratio": smart_money_mtf.get("global_ls_ratio", 1.0)
        },
        "smart_money_mtf": smart_money_mtf,
        "volume_pressure": volume_pressure,
        # ── New: full MTF bundles for instant front-end switching ──
        "vol_press_all": vol_press_all,
        "ls_all": ls_all,
        "oi_all": oi_all,
        # ──────────────────────────────────────────────────────────
        "distance_radar_matrix": distance_radar_matrix,
        "proximity_alerts": proximity_alerts,
        "dynamic_tactical_gameplan": dynamic_tactical_gameplan,
        "htf_smc": htf_smc,
        "htf_levels": htf_levels,
        "liquidation_heatmap": liquidation_heatmap,
        "metrics": combined_metrics,
        "derivatives": combined_derivatives,
        "auction_profile": profile_analysis,
        "scalp_decision": scalp_eval
    }

    # Cache telemetry for rapid sub-400ms repeated calls
    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(telemetry_data, f)
    except Exception:
        pass

    return telemetry_data

def format_cockpit_card(data: Dict[str, Any]) -> str:
    coin = data["symbol"]
    dec = data["scalp_decision"]
    metrics = data["metrics"]
    deriv = data["derivatives"]
    prof = data["auction_profile"]
    lead_lag = deriv.get("lead_lag_matrix", {})
    sentiment = deriv.get("trader_sentiment", {})
    scalp_1m = data.get("scalp_1m", {})
    cvd_osc = data.get("cvd_oscillator", {})
    tf_active = data.get("active_timeframe", "1m")

    verdict = dec.get("verdict", "STAND_BY")
    signal_tag = dec.get("signal_tag", "[⚠️ CAUTION / WARNING]")
    plain_status = dec.get("plain_status", "AWAITING LIQUIDITY TOUCH")
    setup_type = dec.get("setup_type", "STAND_BY")

    mid = metrics.get("mid_price", 0.0)
    micro = metrics.get("microprice", 0.0)
    skew = metrics.get("skew_top10", 1.0)
    bid_wall = metrics.get("major_bid_wall", {})
    ask_wall = metrics.get("major_ask_wall", {})
    delta_state = metrics.get("delta_state", "NEUTRAL")
    delta_accel = metrics.get("delta_acceleration", 0.0)
    oi_delta_5m = deriv.get("5m_oi_pct_delta", 0.0)
    oi_delta_1m = deriv.get("1m_oi_pct_delta", 0.0)
    regime = deriv.get("regime", "BALANCED_CHOP")
    shape = prof.get("profile_shape", "D_SHAPED")

    # 1m Scalp Matrix fields
    vol_1m = scalp_1m.get("volume_1m", metrics.get("volume_1m", 0.0))
    buy_vol = scalp_1m.get("buy_volume_1m", metrics.get("buy_volume_1m", 0.0))
    sell_vol = scalp_1m.get("sell_volume_1m", metrics.get("sell_volume_1m", 0.0))
    rvol = scalp_1m.get("rvol_1m", metrics.get("rvol_1m", 1.0))
    stoch_k = scalp_1m.get("stoch_k_1m", metrics.get("stoch_k_1m", 50.0))
    stoch_d = scalp_1m.get("stoch_d_1m", metrics.get("stoch_d_1m", 50.0))
    stoch_state = scalp_1m.get("stoch_state", metrics.get("stoch_state", "NEUTRAL"))

    # Trader Sentiment
    top_ls = sentiment.get("top_trader_ratio", 1.0)
    glo_ls = sentiment.get("retail_ratio", 1.0)
    sentiment_regime = sentiment.get("sentiment_regime", "BALANCED_POSITIONING")

    # 3-Way Exchange Matrix
    bin_mid = lead_lag.get("binance_mid", 0.0)
    bybit_mid = lead_lag.get("bybit_mid", 0.0)
    hl_mid = lead_lag.get("hyperliquid_mid", 0.0)
    basis_bps = lead_lag.get("basis_hl_binance_bps", 0.0)
    lead_status = lead_lag.get("lead_lag_status", "SYNCHRONIZED_ARBITRAGE")

    lines = []
    lines.append("╔══════════════════════════════════════════════════════════════════╗")
    lines.append(f"║ {signal_tag} [{coin}-PERP] — {setup_type:<24} ║")
    lines.append(f"║ STATUS: [{plain_status:<48}] ║")
    lines.append("╚══════════════════════════════════════════════════════════════════╝")
    lines.append(f"📊 L2 & MICROPRICE: Mid ${mid:g} | Microprice ${micro:g} | OFI Skew {skew}x ({metrics.get('bid_vol_top10', 0):g} vs {metrics.get('ask_vol_top10', 0):g})")

    # Emergency Alerts or Veto banners
    if setup_type == "EMERGENCY_WALL_PULL_EXIT":
        lines.append(f"🚨 EMERGENCY RED ALARM: Defending wall pulled/canceled > 40%! Market exit triggered!")
    elif setup_type in ["TOXIC_SWEEP_IN_PROGRESS", "TOXIC_SWEEP_VETO"]:
        lines.append(f"🚨 TOXIC SWEEP RED ALARM: Aggressive market sweep in progress! Trade VETOED!")
    elif metrics.get("wall_break_hazard"):
        lines.append(f"⚠️ HAZARD: WALL BREAK HAZARD! Microprice leaning into Bid Wall — Trapdoor Risk!")

    # 3-Way Exchange Matrix Section
    lines.append(f"🌐 3-WAY EXCHANGE MATRIX & LEAD-LAG BASIS:")
    lines.append(f"   • Binance: ${bin_mid:g} │ Bybit: ${bybit_mid:g} │ Hyperliquid: ${hl_mid:g}")
    lines.append(f"   • Lead-Lag Basis: {basis_bps:+.2f} bps [{lead_status}] (Lead: {lead_lag.get('lead_exchange', 'In_Sync')})")

    # Liquidation Cascade Heatmap Section
    liq = data.get("liquidation_heatmap", {})
    if liq:
        long_liq = liq.get("long_liq_price", 0.0)
        short_liq = liq.get("short_liq_price", 0.0)
        closest_pct = liq.get("closest_liq_pct", 0.0)
        mag_bias = liq.get("magnetic_bias", "SWEEP_LONGS_FIRST")
        risk_sev = liq.get("cascade_risk_severity", "MODERATE")
        long_ntl = liq.get("long_notional_usd", 0.0) / 1e6
        short_ntl = liq.get("short_notional_usd", 0.0) / 1e6
        avg_lev = liq.get("avg_leverage", 20.0)

        lines.append(f"🌊 LIQUIDATION CASCADE HEATMAP (HYPERLIQUID L1):")
        lines.append(f"   • Long Liq Magnet:  ${long_liq:g} (Long Ntl: ${long_ntl:.1f}M) │ Short Liq Magnet: ${short_liq:g} (Short Ntl: ${short_ntl:.1f}M)")
        lines.append(f"   • Magnetic Bias:    [{mag_bias}] │ Closest Liq: {closest_pct:.2f}% │ Cascade Risk: [{risk_sev}] (Avg Lev: {avg_lev}x)")

    # Active Timeframe Scalp Matrix & CVD Oscillator Section
    tf_str = tf_active.upper()
    lines.append(f"⚡ {tf_str} SCALP & CVD MATRIX:")
    lines.append(f"   • {tf_str} Volume: {vol_1m:g} (Buy: {buy_vol:g} │ Sell: {sell_vol:g}) │ RVOL: {rvol:.2f}x")
    lines.append(f"   • CVD ({tf_active}): {cvd_osc.get('current_cvd', 0.0):+g} [{cvd_osc.get('cvd_slope', 'FLAT_NEUTRAL')}] │ Div: [{cvd_osc.get('cvd_divergence', 'NONE')}]")
    lines.append(f"   • 1m Stochastic: %K {stoch_k:.1f}% (%D: {stoch_d:.1f}%) — [{stoch_state}]")
    lines.append(f"   • Positioning: Top L/S {top_ls:.2f}x vs Retail L/S {glo_ls:.2f}x [{sentiment_regime}]")
    lines.append(f"   • OI Delta: 1m {oi_delta_1m:+.2f}% │ 5m {oi_delta_5m:+.2f}%")

    # Multi-Timeframe Volume Pressure & Smart Money Section
    vol_press = data.get("volume_pressure", {})
    sm_mtf = data.get("smart_money_mtf", {})
    vol_tf = data.get("vol_timeframe", "1m")
    ls_tf = data.get("ls_timeframe", "5m")
    if vol_press or sm_mtf:
        vp_buy = vol_press.get("buy_volume", 0.0)
        vp_sell = vol_press.get("sell_volume", 0.0)
        vp_buy_pct = vol_press.get("buy_volume_pct", 50.0)
        vp_sell_pct = vol_press.get("sell_volume_pct", 50.0)
        vp_dom = vol_press.get("dominance_status", "BALANCED")
        sm_top = sm_mtf.get("top_ls_ratio", top_ls)
        sm_glo = sm_mtf.get("global_ls_ratio", glo_ls)
        sm_top_long = sm_mtf.get("top_long_account_pct", 50.0)
        sm_div = sm_mtf.get("positioning_divergence", sentiment_regime)

        lines.append(f"📈 MTF VOLUME PRESSURE ({vol_tf.upper()}) & SMART MONEY ({ls_tf.upper()}):")
        lines.append(f"   • Vol Pressure ({vol_tf}): Buy {vp_buy:g} ({vp_buy_pct:.1f}%) │ Sell {vp_sell:g} ({vp_sell_pct:.1f}%) │ Dominance: [{vp_dom}]")
        lines.append(f"   • Smart Money ({ls_tf}): Top L/S {sm_top:.2f}x ({sm_top_long:.1f}% Long) │ Retail L/S {sm_glo:.2f}x │ Regime: [{sm_div}]")

    # HTF Smart Money & Order Blocks Section
    htf = data.get("htf_smc", {})
    obs = htf.get("order_blocks", {})
    bull_ob = obs.get("nearest_bullish_ob")
    bear_ob = obs.get("nearest_bearish_ob")
    sess = htf.get("session_benchmarks", {})
    vwap_info = htf.get("anchored_vwap", {})
    htf_levs = data.get("htf_levels", {})

    lines.append(f"🏛️ HTF SMART MONEY & KEY LEVELS (1H/4H):")
    lines.append(f"   • Trend & Bias: {htf.get('htf_trend_1h', 'NEUTRAL')} │ [{htf.get('htf_bias', 'BALANCED')}]")
    if bull_ob:
        lines.append(f"   • Bullish OB: ${bull_ob['bottom']:g} - ${bull_ob['top']:g} ({bull_ob['distance_pct']:+}%) [UNMITIGATED]")
    if bear_ob:
        lines.append(f"   • Bearish OB: ${bear_ob['bottom']:g} - ${bear_ob['top']:g} ({bear_ob['distance_pct']:+}%) [UNMITIGATED]")
    lines.append(f"   • Key Benchmarks: PDH ${htf_levs.get('pdh', 0):g} │ PDL ${htf_levs.get('pdl', 0):g} │ 4H High ${htf_levs.get('h4_high', 0):g} │ 4H Low ${htf_levs.get('h4_low', 0):g}")
    lines.append(f"   • Session Benchmarks: Asia High ${sess.get('asia_high', 0):g} │ Asia Low ${sess.get('asia_low', 0):g} │ Sweep: {sess.get('active_liquidity_sweep', 'NONE')}")
    lines.append(f"   • Anchored VWAP: ${vwap_info.get('vwap', 0):g} (Dev: {vwap_info.get('current_vwap_dev_sigma', 0)}σ)")

    # Real-Time Proximity Alerts
    prox_alerts = data.get("proximity_alerts", [])
    if prox_alerts:
        lines.append(f"🎯 REAL-TIME PROXIMITY ALERTS (≤ 0.50%):")
        for alert in prox_alerts:
            lines.append(f"   {alert}")

    # Institutional Resting Walls
    lines.append(f"🛡️ DEFENSE BID WALL: ${bid_wall.get('price', 0):g} ({bid_wall.get('qty', 0):g} sz | Age: {bid_wall.get('age_seconds', 0)}s | {bid_wall.get('status', 'N/A')} | Pull: {bid_wall.get('pull_pct', 0):.1f}%)")
    lines.append(f"⚔️ RESISTANCE ASK:  ${ask_wall.get('price', 0):g} ({ask_wall.get('qty', 0):g} sz | Age: {ask_wall.get('age_seconds', 0)}s | {ask_wall.get('status', 'N/A')} | Pull: {ask_wall.get('pull_pct', 0):.1f}%)")
    lines.append(f"⚡ TAPE & REGIME: {regime} │ Delta: {metrics.get('net_delta', 0):+g} (Accel: {delta_accel:+g}) │ Profile: {shape}")

    # Dynamic Tactical Gameplan
    gameplan = data.get("dynamic_tactical_gameplan", {})
    if gameplan:
        lines.append("──────────────────────────────────────────────────────────────────")
        lines.append(f"⚔️ DYNAMIC TACTICAL GAMEPLAN: {gameplan.get('status_headline', 'N/A')}")
        lines.append(f"   • Microstructure: {gameplan.get('orderbook_tape_detail', 'N/A')}")
        lines.append(f"   • Nearest Target: {gameplan.get('nearest_proximity_target', 'N/A')}")
        lines.append(f"   • Mandate:        {gameplan.get('execution_mandate', 'N/A')}")

    if dec.get("protocol_enabled") and verdict == "GO":
        lines.append("──────────────────────────────────────────────────────────────────")
        lines.append("🚀 EXECUTION TELEMETRY:")
        lines.append(f"   • TARGET ENTRY:  ${dec.get('entry_price', 0):g} (Shielded by wall)")
        lines.append(f"   • HARD STOP:     ${dec.get('hard_stop', 0):g} (1-2 ticks behind wall)")
        lines.append(f"   • FRONT-RUN TP:  ${dec.get('take_profit_front_run', 0):g} (2 ticks ahead of opposing wall)")
        lines.append("   • SCRATCH RULE:  Bail immediately if no +4 ticks within 45s of fill!")
        lines.append("   • WALL-PULL EXIT: Immediate emergency exit if defending wall pulls > 40%!")

    elif verdict in ["NO-GO", "EMERGENCY_EXIT"]:
        lines.append("──────────────────────────────────────────────────────────────────")
        lines.append("⚠️ VETO / EMERGENCY REASONS:")
        for r in dec.get("rationale", []):
            lines.append(f"   • {r}")
    else:
        lines.append("──────────────────────────────────────────────────────────────────")
        lines.append("ℹ️ STATUS RATIONALE:")
        for r in dec.get("rationale", []):
            lines.append(f"   • {r}")

    return "\n".join(lines)

def main():
    parser = argparse.ArgumentParser(description="Orderbook & Orderflow Telemetry CLI")
    parser.add_argument("pos_symbol", nargs="?", default=None, help="Coin symbol (positional, e.g. BTC, SOL)")
    parser.add_argument("-s", "--symbol", type=str, default=None, help="Coin symbol (flag, e.g. SOL, BTC, ETH)")
    parser.add_argument("-t", "--timeframe", type=str, default="1m", choices=["1m", "5m", "15m", "1h"], help="Active Kline timeframe (1m, 5m, 15m, 1h)")
    parser.add_argument("--vol-timeframe", type=str, default="1m", choices=["1m", "5m", "15m", "1h"], help="Volume pressure Kline timeframe (1m, 5m, 15m, 1h)")
    parser.add_argument("--ls-timeframe", type=str, default="5m", choices=["5m", "15m", "1h", "4h"], help="Long/Short ratio timeframe (5m, 15m, 1h, 4h)")
    parser.add_argument("--risk-protocol", type=str, default="on", choices=["on", "off"], help="Toggle Scalping Risk Protocol")
    parser.add_argument("--format", type=str, default="card", choices=["card", "json"], help="Output format: card or json")
    parser.add_argument("--no-cache", action="store_true", help="Bypass telemetry micro-cache")

    args = parser.parse_args()
    target_symbol = args.pos_symbol or args.symbol or "SOL"
    risk_enabled = (args.risk_protocol.lower() == "on")
    use_cache = not args.no_cache

    telemetry = generate_telemetry(
        symbol=target_symbol,
        risk_enabled=risk_enabled,
        use_cache=use_cache,
        timeframe=args.timeframe,
        vol_timeframe=args.vol_timeframe,
        ls_timeframe=args.ls_timeframe
    )

    if args.format == "json":
        print(json.dumps(telemetry, indent=2))
    else:
        card = format_cockpit_card(telemetry)
        print(card)

if __name__ == "__main__":
    main()
