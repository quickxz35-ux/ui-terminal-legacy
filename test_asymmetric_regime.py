import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

@dataclass
class SymbolRegimeState:
    mode: str = "PING_PONG"
    entered_at: float = field(default_factory=time.monotonic)
    last_ts: float = field(default_factory=time.monotonic)

    # Leaky Integrator Buckets [0.0 -> 1.0]
    s_sponge: float = 0.0
    s_rocket: float = 0.0
    s_knife: float = 0.0

    # Rolling EWMA Baselines (self-calibrating per coin)
    ewma_vol: float = 0.0
    ewma_bps: float = 3.0
    prev_mid: float = 0.0
    prev_bid: float = 0.0
    prev_touch_bid_depth: float = 0.0

    # Structural Reference Levels for P0 Preemption & V-Bottom Release
    sponge_wall_price: float = 0.0
    knife_breakdown_price: float = 0.0
    knife_low_price: float = 0.0


class AsymmetricRegimeEngine:
    """
    Cadence-Invariant Asymmetric State Machine with Leaky Integrators
    & Schmitt Trigger Hysteresis for 1.0s-1.5s Microstructure Polling.
    """
    # Decay Time Constants (seconds)
    TAU_SPONGE = 4.5
    TAU_ROCKET = 2.5
    TAU_KNIFE = 3.2

    # Schmitt Trigger Hysteresis Thresholds (Enter, Exit)
    TH_SPONGE = (0.75, 0.40)
    TH_ROCKET = (0.70, 0.38)
    TH_KNIFE = (0.70, 0.35)

    KNIFE_HARD_LOCK_SEC = 2.5
    COLLISION_BAND_BPS = 3.0
    BROKEN_SPONGE_BPS = 2.0

    def __init__(self) -> None:
        self._states: Dict[str, SymbolRegimeState] = {}

    @staticmethod
    def _clip(val: float, lo: float, hi: float) -> float:
        return max(lo, min(hi, val))

    def evaluate_poll(
        self,
        symbol: str,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        buy_vol_usd: float,
        sell_vol_usd: float,
        mid_price: float = 0.0,
        toxic_alarm: bool = False,
        vpin_status: str = "BENIGN_FLOW",
        absorption_index: float = 0.0,
        skew: float = 1.0,
        dt_override: float = 0.0
    ) -> dict:
        now = time.monotonic()
        st = self._states.setdefault(symbol, SymbolRegimeState(entered_at=now, last_ts=now))

        best_bid = float(bids[0][0]) if bids and len(bids) > 0 else (mid_price * 0.9999 if mid_price > 0 else 0.0)
        best_ask = float(asks[0][0]) if asks and len(asks) > 0 else (mid_price * 1.0001 if mid_price > 0 else 0.0)
        mid = mid_price if mid_price > 0 else (0.5 * (best_bid + best_ask) if (best_bid and best_ask) else max(best_bid, best_ask))

        # First-time initialization
        if st.prev_mid <= 0.0 or mid <= 0.0:
            st.prev_mid = mid
            st.prev_bid = best_bid
            st.last_ts = now
            st.ewma_vol = max(buy_vol_usd + sell_vol_usd, 1000.0)
            return self._build_payload(st, now, broken_sponge=False, skew=skew, spread_bps=1.0)

        dt = dt_override if dt_override > 0.0 else self._clip(now - st.last_ts, 0.5, 5.0)
        st.last_ts = now

        # 1. Price Displacement & Active Collision Zone (+/- 3 bps around touch)
        mid_chg_bps = ((mid - st.prev_mid) / max(0.0001, st.prev_mid)) * 1e4
        bid_chg_bps = ((best_bid - st.prev_bid) / max(0.0001, st.prev_bid)) * 1e4
        total_vol = buy_vol_usd + sell_vol_usd

        bid_floor = best_bid * (1.0 - self.COLLISION_BAND_BPS * 1e-4)
        ask_ceil = best_ask * (1.0 + self.COLLISION_BAND_BPS * 1e-4)
        touch_bid_usd = sum(p * q for p, q in bids if p >= bid_floor) if bids else 0.0
        touch_ask_usd = sum(p * q for p, q in asks if p <= ask_ceil) if asks else 0.0
        touch_skew_bid = touch_bid_usd / (touch_bid_usd + touch_ask_usd + 1e-9)

        # 2. Update Slow EWMA Baselines (alpha = 0.05)
        base_vol = max(st.ewma_vol, 1.0)
        base_bps = max(st.ewma_bps, 1.5)
        st.ewma_vol = 0.95 * base_vol + 0.05 * max(total_vol, base_vol * 0.2)
        st.ewma_bps = self._clip(0.95 * base_bps + 0.05 * abs(mid_chg_bps), 1.5, 25.0)

        # 3. Compute Exponential Decay Multipliers
        a_sponge = math.exp(-dt / self.TAU_SPONGE)
        a_rocket = math.exp(-dt / self.TAU_ROCKET)
        a_knife = math.exp(-dt / self.TAU_KNIFE)

        # 4. WHALE_SPONGE Impulse (Active Collision Zone Bid Absorption)
        rel_sell = sell_vol_usd / base_vol
        w_hold = self._clip(1.0 - max(0.0, -bid_chg_bps) / 2.0, 0.0, 1.0)
        m_wall = self._clip((touch_skew_bid - 0.45) / 0.25, 0.0, 1.2)
        # Factor in absorption_index bonus
        abs_bonus = self._clip(float(absorption_index or 0.0) / 0.50, 0.0, 1.2)
        r_sponge = math.tanh(0.65 * rel_sell * w_hold * max(m_wall, abs_bonus))
        i_sponge = 0.52 * ((1.0 - a_sponge) / 0.2835) * r_sponge
        st.s_sponge = self._clip(st.s_sponge * a_sponge + i_sponge, 0.0, 1.0)

        if st.s_sponge >= 0.55:
            st.sponge_wall_price = best_bid if st.sponge_wall_price <= 0.0 else (
                0.8 * st.sponge_wall_price + 0.2 * best_bid
            )

        # 5. ROCKET Impulse (Aggressive Buy Sweep + Upward Displacement)
        buy_ratio = buy_vol_usd / (total_vol + 1e-9)
        rel_buy = buy_vol_usd / base_vol
        up_disp = max(0.0, mid_chg_bps) / base_bps
        delta_boost = max(0.0, 2.5 * (buy_ratio - 0.55))
        vpin_runaway = 1.5 if vpin_status == "TOXIC_BUY_RUNAWAY" else 1.0
        r_rocket = math.tanh(0.50 * rel_buy * up_disp * delta_boost * vpin_runaway)
        i_rocket = 0.78 * ((1.0 - a_rocket) / 0.4512) * r_rocket
        st.s_rocket = self._clip(st.s_rocket * a_rocket + i_rocket, 0.0, 1.0)

        # 6. FALLING_KNIFE Impulse + Broken Sponge P0 Preemption
        broken_sponge = False
        if (st.mode == "WHALE_SPONGE" or st.s_sponge >= 0.55) and st.sponge_wall_price > 0.0:
            wall_breach_bps = ((st.sponge_wall_price - best_bid) / st.sponge_wall_price) * 1e4
            if wall_breach_bps >= self.BROKEN_SPONGE_BPS and sell_vol_usd > 0.8 * base_vol:
                broken_sponge = True

        bid_evac = (
            st.prev_touch_bid_depth > 0.0
            and (touch_bid_usd / st.prev_touch_bid_depth) < 0.45
        )
        velocity_crash = (mid_chg_bps <= -max(6.0, 2.5 * base_bps)) and (
            rel_sell >= 2.2 or bid_evac or toxic_alarm or vpin_status == "TOXIC_SELL_CASCADE"
        )

        if broken_sponge or velocity_crash or toxic_alarm or vpin_status == "TOXIC_SELL_CASCADE":
            i_knife = 1.0  # Cycle 0 Fast-Path Trigger
            st.s_sponge = 0.0
            st.sponge_wall_price = 0.0
        else:
            down_disp = max(0.0, -mid_chg_bps) / base_bps
            r_knife = math.tanh(0.45 * rel_sell * down_disp)
            i_knife = 0.60 * ((1.0 - a_knife) / 0.3742) * r_knife

        st.s_knife = self._clip(st.s_knife * a_knife + i_knife, 0.0, 1.0)

        # 7. Priority Preemption + Schmitt Trigger State Transition
        prev_mode = st.mode
        dwell_sec = now - st.entered_at

        if prev_mode == "FALLING_KNIFE":
            st.knife_low_price = min(st.knife_low_price, mid) if st.knife_low_price > 0 else mid
            drop_range = max(st.knife_breakdown_price - st.knife_low_price, mid * 5e-4)
            v_reclaim = (mid >= st.knife_low_price + 0.50 * drop_range) and (buy_ratio >= 0.60)

            # Enforce 2.5s Hard Lock, then allow Dynamic V-Bottom Release or Schmitt Exit
            if dwell_sec >= self.KNIFE_HARD_LOCK_SEC:
                if st.s_sponge >= self.TH_SPONGE[0]:
                    st.s_knife = 0.0
                    st.mode = "WHALE_SPONGE"
                elif v_reclaim and st.s_rocket >= self.TH_ROCKET[0]:
                    st.s_knife = 0.0
                    st.mode = "ROCKET"
                elif st.s_knife < self.TH_KNIFE[1]:
                    st.mode = "PING_PONG"
        else:
            # P0 -> P1 -> P2 -> P3 Preemption Hierarchy
            if st.s_knife >= self.TH_KNIFE[0] or broken_sponge:
                st.mode = "FALLING_KNIFE"
                st.knife_breakdown_price = st.prev_mid
                st.knife_low_price = mid
            elif st.s_rocket >= self.TH_ROCKET[0] or (
                prev_mode == "ROCKET" and st.s_rocket >= self.TH_ROCKET[1]
            ):
                st.mode = "ROCKET"
            elif st.s_sponge >= self.TH_SPONGE[0] or (
                prev_mode == "WHALE_SPONGE" and st.s_sponge >= self.TH_SPONGE[1]
            ):
                st.mode = "WHALE_SPONGE"
            else:
                st.mode = "PING_PONG"

        if st.mode != prev_mode:
            st.entered_at = now
            if st.mode != "WHALE_SPONGE":
                st.sponge_wall_price = 0.0

        st.prev_mid = mid
        st.prev_bid = best_bid
        st.prev_touch_bid_depth = touch_bid_usd

        spread = max(0.0, best_ask - best_bid)
        spread_bps = round((spread / max(0.001, mid)) * 10000.0, 2)
        return self._build_payload(st, now, broken_sponge, skew=skew, spread_bps=spread_bps)

    def _build_payload(self, st: SymbolRegimeState, now: float, broken_sponge: bool, skew: float, spread_bps: float) -> dict:
        dwell_sec = round(now - st.entered_at, 1)
        mode = st.mode

        if mode == "FALLING_KNIFE":
            return {
                "mode": "FALLING_KNIFE",
                "label": "🚨 FALLING KNIFE",
                "full_label": f"🚨 FALLING KNIFE ({dwell_sec}s)",
                "action": "Stand Aside / Do Not Catch",
                "trader_action": "[🚫 DO NOT CATCH — Await Absorption Wick]",
                "color": "rose",
                "bg_color": "bg-rose-950/80",
                "border_color": "border-[#ff1744]",
                "text_color": "text-[#ff1744]",
                "pulse_class": "alarm-pulse siren-active",
                "dwell_seconds": dwell_sec,
                "broken_sponge_alert": broken_sponge,
                "scores": {
                    "whale_sponge": round(st.s_sponge, 3),
                    "rocket": round(st.s_rocket, 3),
                    "falling_knife": round(st.s_knife, 3)
                },
                "details": f"Liquidation cascade active ({dwell_sec}s). Score {st.s_knife:.2f}, spread {spread_bps:.1f} bps."
            }
        elif mode == "WHALE_SPONGE":
            return {
                "mode": "WHALE_SPONGE",
                "label": "🧽 WHALE SPONGE",
                "full_label": f"🧽 WHALE SPONGE ({dwell_sec}s)",
                "action": "Safe to Buy Long",
                "trader_action": "[🛡️ SAFE LONG ENTRY — Wall Defense]",
                "color": "emerald",
                "bg_color": "bg-emerald-950/80",
                "border_color": "border-[#00e676]",
                "text_color": "text-[#00e676]",
                "pulse_class": "defended-glow",
                "dwell_seconds": dwell_sec,
                "broken_sponge_alert": False,
                "scores": {
                    "whale_sponge": round(st.s_sponge, 3),
                    "rocket": round(st.s_rocket, 3),
                    "falling_knife": round(st.s_knife, 3)
                },
                "details": f"Resting bid absorption confirmed ({dwell_sec}s). Score {st.s_sponge:.2f}, OFI skew {skew:.2f}x."
            }
        elif mode == "ROCKET":
            return {
                "mode": "ROCKET",
                "label": "🚀 ROCKET",
                "full_label": f"🚀 ROCKET ({dwell_sec}s)",
                "action": "Ride Momentum Long",
                "trader_action": "[⚡ RIDE MOMENTUM — Trail Stop Close]",
                "color": "cyan",
                "bg_color": "bg-cyan-950/80",
                "border_color": "border-[#00e5ff]",
                "text_color": "text-[#00e5ff]",
                "pulse_class": "live-pulse",
                "dwell_seconds": dwell_sec,
                "broken_sponge_alert": False,
                "scores": {
                    "whale_sponge": round(st.s_sponge, 3),
                    "rocket": round(st.s_rocket, 3),
                    "falling_knife": round(st.s_knife, 3)
                },
                "details": f"Aggressive breakout momentum ({dwell_sec}s). Score {st.s_rocket:.2f}."
            }
        else:
            return {
                "mode": "PING_PONG",
                "label": "🏓 PING-PONG",
                "full_label": f"🏓 PING-PONG ({dwell_sec}s)",
                "action": "Fade Boundaries / Stand Aside",
                "trader_action": "[🏓 FADE THE EDGES — Scalp Range Extremes]",
                "color": "amber",
                "bg_color": "bg-amber-950/80",
                "border_color": "border-[#f59e0b]",
                "text_color": "text-[#f59e0b]",
                "pulse_class": "",
                "dwell_seconds": dwell_sec,
                "broken_sponge_alert": False,
                "scores": {
                    "whale_sponge": round(st.s_sponge, 3),
                    "rocket": round(st.s_rocket, 3),
                    "falling_knife": round(st.s_knife, 3)
                },
                "details": f"Balanced rangebound auction ({dwell_sec}s). Spread {spread_bps:.1f} bps."
            }

if __name__ == "__main__":
    engine = AsymmetricRegimeEngine()
    print("Testing AsymmetricRegimeEngine...")

    # Test 1: Ground state on first tick
    bids = [(100.0, 10.0), (99.9, 15.0)]
    asks = [(100.1, 10.0), (100.2, 15.0)]
    res1 = engine.evaluate_poll("BTC", bids, asks, 50000, 50000, 100.05)
    assert res1["mode"] == "PING_PONG"
    print("Test 1 Passed: Ground state PING_PONG")

    # Test 2: Spoof flicker (single spike) should NOT trigger WHALE_SPONGE
    time.sleep(0.1)
    res2 = engine.evaluate_poll("BTC", bids, asks, 10000, 200000, 100.05, absorption_index=0.6, skew=1.8)
    assert res2["mode"] == "PING_PONG", f"Expected PING_PONG on single spoof tick, got {res2['mode']}"
    print(f"Test 2 Passed: Single spoof tick rejected (s_sponge={res2['scores']['whale_sponge']:.2f})")

    # Test 3: Emergency crash trigger should trigger FALLING_KNIFE on Cycle 0
    time.sleep(0.1)
    crash_bids = [(98.0, 2.0)]
    crash_asks = [(100.1, 50.0)]
    res3 = engine.evaluate_poll("BTC", crash_bids, crash_asks, 1000, 500000, 98.5, toxic_alarm=True)
    assert res3["mode"] == "FALLING_KNIFE", f"Expected FALLING_KNIFE on emergency, got {res3['mode']}"
    print(f"Test 3 Passed: Emergency Cycle 0 Fast-Path FALLING_KNIFE (s_knife={res3['scores']['falling_knife']:.2f})")

    # Test 4: Multi-poll sustained absorption on a new coin (e.g. SOL) at 1.5s cadence
    sol_bids = [(150.0, 100.0)]
    sol_asks = [(150.05, 20.0)]
    engine.evaluate_poll("SOL", sol_bids, sol_asks, 10000, 10000, 150.02, dt_override=1.5) # init
    # Poll 1 (1.5s)
    p1 = engine.evaluate_poll("SOL", sol_bids, sol_asks, 10000, 80000, 150.02, absorption_index=0.7, skew=1.6, dt_override=1.5)
    # Poll 2 (3.0s)
    p2 = engine.evaluate_poll("SOL", sol_bids, sol_asks, 10000, 90000, 150.02, absorption_index=0.75, skew=1.7, dt_override=1.5)
    # Poll 3 (4.5s)
    p3 = engine.evaluate_poll("SOL", sol_bids, sol_asks, 10000, 95000, 150.02, absorption_index=0.8, skew=1.8, dt_override=1.5)
    assert p3["mode"] == "WHALE_SPONGE", f"Expected WHALE_SPONGE on 3rd sustained poll, got {p3['mode']}"
    print(f"Test 4 Passed: Multi-poll sustained absorption entered WHALE_SPONGE (s_sponge={p3['scores']['whale_sponge']:.2f})")

    # Test 5: Tape pauses for 1 poll (quiet poll), sponge score should stay above 0.40 exit threshold!
    p4 = engine.evaluate_poll("SOL", sol_bids, sol_asks, 1000, 1000, 150.02, absorption_index=0.2, skew=1.1, dt_override=1.5)
    assert p4["mode"] == "WHALE_SPONGE", f"Expected WHALE_SPONGE to HOLD during pause, got {p4['mode']} (score={p4['scores']['whale_sponge']:.2f})"
    print(f"Test 5 Passed: 1-poll pause held WHALE_SPONGE with hysteresis (s_sponge={p4['scores']['whale_sponge']:.2f} > 0.40)")

    # Test 6: Broken Sponge Trap — Wall breaks 2.5 bps lower, immediate P0 preemption to FALLING_KNIFE!
    broken_bids = [(149.60, 5.0)] # 150.0 -> 149.60 = ~26 bps drop
    broken_asks = [(149.70, 50.0)]
    p5 = engine.evaluate_poll("SOL", broken_bids, broken_asks, 2000, 150000, 149.65, dt_override=1.5)
    assert p5["mode"] == "FALLING_KNIFE", f"Expected Broken Sponge to trigger FALLING_KNIFE, got {p5['mode']}"
    assert p5["broken_sponge_alert"] is True, "Expected broken_sponge_alert to be True"
    print(f"Test 6 Passed: Broken Sponge P0 Preemption fired FALLING_KNIFE immediately (broken_sponge_alert={p5['broken_sponge_alert']})")

    print("\nAll unit tests passed successfully!")
