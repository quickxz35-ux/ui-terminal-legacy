"""
Risk Protocol Module: Scalping Framework (< 1-Hour Horizon, Zero Drawdown, Scratch on Stall)
Features:
- Emergency Red Alarm (EMERGENCY_WALL_PULL_EXIT when defending wall pulls > 40%)
- Toxic Sweep Red Alarm (TOXIC_SWEEP_VETO when aggressive taker flow sweeps liquidity)
- Standardized Signal Tags (Exactly 3 clean categories: [🟢 BULLISH / LONG], [🔴 BEARISH / SHORT], [⚠️ CAUTION / WARNING])
- 1-Minute Stochastic (%K) & RVOL Scalp Gatekeepers
- Zero-Drawdown Entry Filter (Verified resting absorption barrier + exhausted retest)
- Microprice Divergence Trap (WALL_BREAK_HAZARD Veto)
- 45-Second Momentum Stall Scratch Rule (Immediate HARD SCRATCH if no +4 ticks in 45s)
- Take-Profit 2-to-3 Tick Front-Running Calculator (Avoids FIFO queue entrapment)
- Supports Master Toggle: --risk-protocol on | off
"""

from typing import Dict, List, Tuple, Any, Optional

def evaluate_scalp_setup(
    metrics: Dict[str, Any],
    derivatives: Dict[str, Any],
    profile: Dict[str, Any],
    bids: List[List[float]],
    asks: List[List[float]],
    symbol: str = "SOL",
    enabled: bool = True
) -> Dict[str, Any]:
    """
    Evaluates orderbook microstructure and returns clear Human Decision Support:
    - VERDICT: GO | NO-GO | STAND_BY | EMERGENCY_EXIT
    - SIGNAL_TAG: Standardized to exactly:
        * [🟢 BULLISH / LONG]
        * [🔴 BEARISH / SHORT]
        * [⚠️ CAUTION / WARNING]
    - PLAIN_STATUS: Plain-English situational status (e.g. 'REAL BUYERS HOLDING', 'WALL BREAK HAZARD', 'BURST RHYTHM')
    - SETUP_TYPE: Specific setup or veto identifier
    - EXACT_ENTRY: Price level
    - HARD_STOP: 1-2 ticks behind defending wall
    - TAKE_PROFIT: 2-3 ticks front-running opposing resting wall
    - SCRATCH_CONDITION: 45s timeout or defending wall pull
    """
    if not enabled:
        return {
            "protocol_enabled": False,
            "verdict": "TELEMETRY_ONLY",
            "signal_tag": "[⚠️ CAUTION / WARNING]",
            "plain_status": "TELEMETRY MONITORING ONLY",
            "setup_type": "TELEMETRY_ONLY",
            "message": "Risk Protocol is toggled OFF. Displaying pure quantitative telemetry."
        }

    if not bids or not asks:
        return {
            "protocol_enabled": True,
            "verdict": "NO-GO",
            "signal_tag": "[⚠️ CAUTION / WARNING]",
            "plain_status": "INSUFFICIENT BOOK DEPTH",
            "setup_type": "INSUFFICIENT_DATA",
            "reason": "Insufficient orderbook depth data."
        }

    mid_price = metrics.get("mid_price", (bids[0][0] + asks[0][0]) / 2.0)
    skew = metrics.get("skew_top10", 1.0)
    bid_wall = metrics.get("major_bid_wall", {})
    ask_wall = metrics.get("major_ask_wall", {})
    delta_state = metrics.get("delta_state", "NEUTRAL")
    delta_accel = metrics.get("delta_acceleration", 0.0)
    regime = derivatives.get("regime", "BALANCED_CHOP")
    shape = profile.get("profile_shape", "D_SHAPED")
    tick_size = metrics.get("estimated_tick_size", 0.01)

    # 1-Minute Microstructure & Momentum Factors
    rvol = float(metrics.get("rvol", metrics.get("rvol_1m", 1.0)))
    stoch_k = float(metrics.get("stoch_k", metrics.get("stoch_k_1m", 50.0)))
    stoch_state = metrics.get("stoch_state", "NEUTRAL")
    vol_dominance = metrics.get("volume_dominance", "BALANCED")
    clustering = metrics.get("bubble_clustering", "NORMAL")

    # Trader Sentiment & Traps
    trader_sentiment = derivatives.get("trader_sentiment", {})
    is_retail_trap = trader_sentiment.get("is_retail_trap", False)
    is_smart_money_backed = trader_sentiment.get("is_smart_money_backed", False)

    # Divergence Traps & Toxicity Flags
    wall_break_hazard = metrics.get("wall_break_hazard", False)
    ask_wall_break_hazard = metrics.get("ask_wall_break_hazard", False)
    toxic_sweep = metrics.get("toxic_sweep_in_progress", False)
    sweep_dir = metrics.get("sweep_direction", "NONE")
    has_recent_bid_pull = metrics.get("rolling_buffer", {}).get("has_recent_bid_wall_pull", False)

    bid_pull_pct = float(bid_wall.get("pull_pct", 0.0))
    ask_pull_pct = float(ask_wall.get("pull_pct", 0.0))

    # Base wall validity
    is_long_wall_valid = (
        bid_wall.get("status") in ["CONFIRMED_REAL", "STABLE"] and
        bid_wall.get("multiple_of_avg", 0) >= 2.0 and
        abs(bid_wall.get("distance_pct", 99)) <= 0.6
    )

    is_long_tape_support = (
        delta_accel >= 0 or
        delta_state in ["BULLISH_DELTA_FLIP", "BUYER_DOMINANT"] or
        regime in ["AGGRESSIVE_LONG_ACCUMULATION", "LONG_LIQUIDATION_CAPITULATION"]
    )

    is_short_wall_valid = (
        ask_wall.get("status") in ["CONFIRMED_REAL", "STABLE"] and
        ask_wall.get("multiple_of_avg", 0) >= 2.0 and
        abs(ask_wall.get("distance_pct", 99)) <= 0.6
    )

    is_short_tape_support = (
        delta_accel <= 0 or
        delta_state in ["BEARISH_DELTA_FLIP", "SELLER_DOMINANT"] or
        regime in ["AGGRESSIVE_SHORT_ACCUMULATION", "SHORT_COVERING_SQUEEZE"]
    )

    # -------------------------------------------------------------------------
    # 1. EMERGENCY RED ALARMS (Immediate Overrides)
    # -------------------------------------------------------------------------

    # 1A. Defending Wall Pull / Cancellation Alarm (> 40%)
    if (is_long_wall_valid or abs(bid_wall.get("distance_pct", 99)) <= 0.6) and bid_pull_pct >= 40.0:
        return {
            "protocol_enabled": True,
            "verdict": "EMERGENCY_EXIT",
            "signal_tag": "[⚠️ CAUTION / WARNING]",
            "plain_status": "WALL BREAK HAZARD",
            "setup_type": "EMERGENCY_WALL_PULL_EXIT",
            "symbol": symbol,
            "mid_price": mid_price,
            "entry_price": 0.0,
            "hard_stop": 0.0,
            "take_profit_front_run": 0.0,
            "rvol": round(rvol, 2),
            "stoch_k": round(stoch_k, 1),
            "scratch_rule_sec": 45,
            "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
            "emergency_exit_description": "Defending wall pulled/decremented by > 40%. Emergency market exit triggered.",
            "rationale": [
                f"🚨 EMERGENCY RED ALARM: Defending Bid Wall at ${bid_wall.get('price')} pulled/canceled by {bid_pull_pct:.1f}% (> 40%).",
                "Market makers withdrew liquidity shelf; severe trapdoor collapse hazard.",
                "Execute IMMEDIATE EMERGENCY EXIT at market. Stand down on new longs."
            ]
        }

    if (is_short_wall_valid or abs(ask_wall.get("distance_pct", 99)) <= 0.6) and ask_pull_pct >= 40.0:
        return {
            "protocol_enabled": True,
            "verdict": "EMERGENCY_EXIT",
            "signal_tag": "[⚠️ CAUTION / WARNING]",
            "plain_status": "WALL BREAK HAZARD",
            "setup_type": "EMERGENCY_WALL_PULL_EXIT",
            "symbol": symbol,
            "mid_price": mid_price,
            "entry_price": 0.0,
            "hard_stop": 0.0,
            "take_profit_front_run": 0.0,
            "rvol": round(rvol, 2),
            "stoch_k": round(stoch_k, 1),
            "scratch_rule_sec": 45,
            "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
            "emergency_exit_description": "Defending wall pulled/decremented by > 40%. Emergency market exit triggered.",
            "rationale": [
                f"🚨 EMERGENCY RED ALARM: Defending Ask Wall at ${ask_wall.get('price')} pulled/canceled by {ask_pull_pct:.1f}% (> 40%).",
                "Ask resistance shelf pulled; severe short squeeze breakthrough hazard.",
                "Execute IMMEDIATE EMERGENCY EXIT at market. Stand down on new shorts."
            ]
        }

    # 1B. Toxic Sweep Alarm
    is_toxic_sweep_event = (
        toxic_sweep or
        (rvol >= 2.0 and abs(delta_accel) >= 150) or
        metrics.get("toxic_sweep_detected", False)
    )

    if is_toxic_sweep_event:
        ticks_swept = metrics.get("ticks_swept", 4)
        vel = metrics.get("sweep_velocity_ticks_per_sec", 0.0)
        direction = sweep_dir if sweep_dir != "NONE" else ("SELL_SWEEP" if delta_accel < 0 else "BUY_SWEEP")
        return {
            "protocol_enabled": True,
            "verdict": "NO-GO",
            "signal_tag": "[⚠️ CAUTION / WARNING]",
            "plain_status": "TOXIC SWEEP IN PROGRESS",
            "setup_type": "TOXIC_SWEEP_VETO",
            "symbol": symbol,
            "mid_price": mid_price,
            "entry_price": 0.0,
            "hard_stop": 0.0,
            "take_profit_front_run": 0.0,
            "rvol": round(rvol, 2),
            "stoch_k": round(stoch_k, 1),
            "scratch_rule_sec": 45,
            "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
            "emergency_exit_description": "Toxic aggressive sweep in progress; orders clearing book without absorption.",
            "rationale": [
                f"🚨 EMERGENCY RED ALARM: Toxic aggressive {direction} in progress (RVOL: {rvol:.2f}x | Ticks swept: {ticks_swept} | Vel: {vel} ticks/s).",
                "Aggressive taker flow blowing through limit book liquidity without absorption.",
                "Trade VETOED. Stand down until sweep completes and absorption shelf confirms."
            ]
        }

    # 1C. Microprice Divergence Traps
    if wall_break_hazard:
        return {
            "protocol_enabled": True,
            "verdict": "NO-GO",
            "signal_tag": "[⚠️ CAUTION / WARNING]",
            "plain_status": "WALL BREAK HAZARD",
            "setup_type": "WALL_BREAK_HAZARD",
            "symbol": symbol,
            "mid_price": mid_price,
            "entry_price": 0.0,
            "hard_stop": 0.0,
            "take_profit_front_run": 0.0,
            "rvol": round(rvol, 2),
            "stoch_k": round(stoch_k, 1),
            "scratch_rule_sec": 45,
            "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
            "emergency_exit_description": "If defending wall pulls/cancels by > 40%, execute IMMEDIATE EMERGENCY EXIT at market.",
            "rationale": [
                f"WALL BREAK HAZARD: Microprice (${metrics.get('microprice')}) < Mid (${mid_price}) into resting Bid Wall ${bid_wall.get('price')}.",
                "Heavy orderbook selling pressure leaning through the bid wall; high risk of wall penetration."
            ]
        }

    if ask_wall_break_hazard:
        return {
            "protocol_enabled": True,
            "verdict": "NO-GO",
            "signal_tag": "[⚠️ CAUTION / WARNING]",
            "plain_status": "WALL BREAK HAZARD",
            "setup_type": "ASK_WALL_BREAK_HAZARD",
            "symbol": symbol,
            "mid_price": mid_price,
            "entry_price": 0.0,
            "hard_stop": 0.0,
            "take_profit_front_run": 0.0,
            "rvol": round(rvol, 2),
            "stoch_k": round(stoch_k, 1),
            "scratch_rule_sec": 45,
            "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
            "emergency_exit_description": "If defending wall pulls/cancels by > 40%, execute IMMEDIATE EMERGENCY EXIT at market.",
            "rationale": [
                f"WALL BREAK HAZARD: Microprice (${metrics.get('microprice')}) > Mid (${mid_price}) into resting Ask Wall ${ask_wall.get('price')}.",
                "Orderbook buying pressure leaning through the ask wall; high risk of upward breakout squeeze."
            ]
        }

    if has_recent_bid_pull and is_long_wall_valid:
        return {
            "protocol_enabled": True,
            "verdict": "NO-GO",
            "signal_tag": "[⚠️ CAUTION / WARNING]",
            "plain_status": "WALL BREAK HAZARD",
            "setup_type": "DEFENDING_WALL_PULLED",
            "symbol": symbol,
            "mid_price": mid_price,
            "entry_price": 0.0,
            "hard_stop": 0.0,
            "take_profit_front_run": 0.0,
            "rvol": round(rvol, 2),
            "stoch_k": round(stoch_k, 1),
            "scratch_rule_sec": 45,
            "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
            "emergency_exit_description": "If defending wall pulls/cancels by > 40%, execute IMMEDIATE EMERGENCY EXIT at market.",
            "rationale": [
                "Defending bid wall was canceled or pulled by > 40% within the last 60 seconds.",
                "Market makers withdrew liquidity shelf; avoid entering on ghost liquidity."
            ]
        }

    # -------------------------------------------------------------------------
    # 2. 1-MINUTE SCALP GATEKEEPERS (RVOL & Stochastic Filters)
    # -------------------------------------------------------------------------

    # 2A. Candidate Long Setup Evaluation
    if is_long_wall_valid and is_long_tape_support and skew >= 1.2 and vol_dominance != "SELLER_DOMINANT":
        # Stoch Overbought Gatekeeper: Do not buy into overbought extreme
        if stoch_k >= 80.0:
            return {
                "protocol_enabled": True,
                "verdict": "STAND_BY",
                "signal_tag": "[⚠️ CAUTION / WARNING]",
                "plain_status": "STOCH OVERBOUGHT EXHAUSTION",
                "setup_type": "OVERBOUGHT_STOCH_GATE",
                "symbol": symbol,
                "mid_price": mid_price,
                "entry_price": 0.0,
                "hard_stop": 0.0,
                "take_profit_front_run": 0.0,
                "rvol": round(rvol, 2),
                "stoch_k": round(stoch_k, 1),
                "scratch_rule_sec": 45,
                "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
                "emergency_exit_description": "If defending wall pulls/cancels by > 40%, execute IMMEDIATE EMERGENCY EXIT at market.",
                "rationale": [
                    f"1m Stochastic (%K: {stoch_k:.1f}%) is in overbought territory (>= 80%).",
                    "Scalp gatekeeper vetoes long entry at overbought extreme to prevent buying the local cycle top.",
                    "Stand by for 1m Stochastic to cool down and reset before entering."
                ]
            }

        # RVOL Low Participation Gatekeeper
        if rvol < 0.40:
            return {
                "protocol_enabled": True,
                "verdict": "STAND_BY",
                "signal_tag": "[⚠️ CAUTION / WARNING]",
                "plain_status": "VOLUME DROUGHT / CHOP",
                "setup_type": "LOW_RVOL_GATE",
                "symbol": symbol,
                "mid_price": mid_price,
                "entry_price": 0.0,
                "hard_stop": 0.0,
                "take_profit_front_run": 0.0,
                "rvol": round(rvol, 2),
                "stoch_k": round(stoch_k, 1),
                "scratch_rule_sec": 45,
                "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
                "emergency_exit_description": "If defending wall pulls/cancels by > 40%, execute IMMEDIATE EMERGENCY EXIT at market.",
                "rationale": [
                    f"1m RVOL ({rvol:.2f}x) is below minimum scalp threshold (0.40x).",
                    "Market volume is dead/dry; insufficient institutional participation to sustain displacement.",
                    "Stand by for RVOL expansion before risking capital."
                ]
            }

        # Long Setup Validated!
        verdict = "GO"
        signal_tag = "[🟢 BULLISH / LONG]"
        setup = "LONG_ABSORPTION_REVERSAL"
        defending_wall = bid_wall["price"]
        entry_price = round(defending_wall + tick_size, 4)
        hard_stop = round(defending_wall - (tick_size * 2), 4)
        opposing_wall = ask_wall.get("price", mid_price * 1.01)
        take_profit = round(opposing_wall - (tick_size * 2), 4)

        if is_smart_money_backed:
            plain_status = "SMART MONEY SQUEEZE ACTIVE"
        elif clustering == "HIGH_BURST":
            plain_status = "BURST RHYTHM"
        else:
            plain_status = "REAL BUYERS HOLDING"

        reasons = [
            f"Resting Bid Wall ${defending_wall} holding ({bid_wall.get('qty')} size | Age: {bid_wall.get('age_seconds')}s - {bid_wall.get('status')} | Pull: {bid_pull_pct:.1f}%)",
            f"OFI Skew {skew}x favors buyers",
            f"Delta state: {delta_state} (Accel: {delta_accel:+g})",
            f"1m Scalp Matrix: RVOL {rvol:.2f}x | Stoch: {stoch_k:.1f}% ({stoch_state})"
        ]

    # 2B. Candidate Short Setup Evaluation
    elif is_short_wall_valid and is_short_tape_support and skew <= 0.8 and vol_dominance != "BUYER_DOMINANT":
        # Stoch Oversold Gatekeeper: Do not short into oversold extreme
        if stoch_k <= 20.0:
            return {
                "protocol_enabled": True,
                "verdict": "STAND_BY",
                "signal_tag": "[⚠️ CAUTION / WARNING]",
                "plain_status": "STOCH OVERSOLD BOUNCE RISK",
                "setup_type": "OVERSOLD_STOCH_GATE",
                "symbol": symbol,
                "mid_price": mid_price,
                "entry_price": 0.0,
                "hard_stop": 0.0,
                "take_profit_front_run": 0.0,
                "rvol": round(rvol, 2),
                "stoch_k": round(stoch_k, 1),
                "scratch_rule_sec": 45,
                "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
                "emergency_exit_description": "If defending wall pulls/cancels by > 40%, execute IMMEDIATE EMERGENCY EXIT at market.",
                "rationale": [
                    f"1m Stochastic (%K: {stoch_k:.1f}%) is in oversold territory (<= 20%).",
                    "Scalp gatekeeper vetoes short entry at oversold extreme to prevent shorting into snapback bounce.",
                    "Stand by for 1m Stochastic bounce exhaustion before entering."
                ]
            }

        # RVOL Low Participation Gatekeeper
        if rvol < 0.40:
            return {
                "protocol_enabled": True,
                "verdict": "STAND_BY",
                "signal_tag": "[⚠️ CAUTION / WARNING]",
                "plain_status": "VOLUME DROUGHT / CHOP",
                "setup_type": "LOW_RVOL_GATE",
                "symbol": symbol,
                "mid_price": mid_price,
                "entry_price": 0.0,
                "hard_stop": 0.0,
                "take_profit_front_run": 0.0,
                "rvol": round(rvol, 2),
                "stoch_k": round(stoch_k, 1),
                "scratch_rule_sec": 45,
                "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
                "emergency_exit_description": "If defending wall pulls/cancels by > 40%, execute IMMEDIATE EMERGENCY EXIT at market.",
                "rationale": [
                    f"1m RVOL ({rvol:.2f}x) is below minimum scalp threshold (0.40x).",
                    "Market volume is dead/dry; insufficient institutional participation to sustain displacement.",
                    "Stand by for RVOL expansion before risking capital."
                ]
            }

        # Short Setup Validated!
        verdict = "GO"
        signal_tag = "[🔴 BEARISH / SHORT]"
        setup = "SHORT_EXHAUSTION_REVERSAL"
        defending_wall = ask_wall["price"]
        entry_price = round(defending_wall - tick_size, 4)
        hard_stop = round(defending_wall + (tick_size * 2), 4)
        opposing_wall = bid_wall.get("price", mid_price * 0.99)
        take_profit = round(opposing_wall + (tick_size * 2), 4)

        if clustering == "HIGH_BURST":
            plain_status = "BURST RHYTHM"
        else:
            plain_status = "REAL SELLERS CAPPING"

        reasons = [
            f"Resting Ask Wall ${defending_wall} capping ({ask_wall.get('qty')} size | Age: {ask_wall.get('age_seconds')}s - {ask_wall.get('status')} | Pull: {ask_pull_pct:.1f}%)",
            f"OFI Skew {skew}x favors sellers",
            f"Delta state: {delta_state} (Accel: {delta_accel:+g})",
            f"1m Scalp Matrix: RVOL {rvol:.2f}x | Stoch: {stoch_k:.1f}% ({stoch_state})"
        ]

    # 2C. Flashing Wall Spoofing Risk
    elif bid_wall.get("status") == "NEW_OR_FLASHING" and abs(bid_wall.get("distance_pct", 99)) <= 0.2:
        verdict = "NO-GO"
        signal_tag = "[⚠️ CAUTION / WARNING]"
        plain_status = "WALL BREAK HAZARD"
        setup = "SPOOF_RISK_DETECTED"
        entry_price = 0.0
        hard_stop = 0.0
        take_profit = 0.0
        reasons = [
            f"Near-bid wall at ${bid_wall.get('price')} is flashing (Age: {bid_wall.get('age_seconds')}s) - High cancellation risk.",
            "Stand down to avoid getting trapped in a trapdoor flush."
        ]

    # 2D. Crowded Retail Trap Alert
    elif is_retail_trap:
        verdict = "STAND_BY"
        signal_tag = "[⚠️ CAUTION / WARNING]"
        sent_status = trader_sentiment.get("sentiment_regime") or trader_sentiment.get("sentiment_status") or ""
        if "SHORT" in sent_status:
            plain_status = "CROWDED RETAIL SHORT TRAP"
            setup = "CROWDED_RETAIL_SHORT_TRAP"
        else:
            plain_status = "CROWDED RETAIL LONG TRAP"
            setup = "CROWDED_RETAIL_LONG_TRAP"
        entry_price = 0.0
        hard_stop = 0.0
        take_profit = 0.0
        reasons = [
            f"Crowded Retail Trap detected: {trader_sentiment.get('interpretation', 'Retail crowd vulnerable.')}",
            "Standing down to avoid front-running retail liquidation hunt."
        ]

    # 2E. Default Standby / Awaiting Touch
    else:
        verdict = "STAND_BY"
        signal_tag = "[⚠️ CAUTION / WARNING]"
        if clustering == "HIGH_BURST":
            plain_status = "BURST RHYTHM"
        else:
            plain_status = "AWAITING LIQUIDITY TOUCH"
        setup = "AWAITING_LIQUIDITY_TOUCH"
        entry_price = 0.0
        hard_stop = 0.0
        take_profit = 0.0
        reasons = [
            f"Market in {regime} - no resting wall contact currently confirmed.",
            f"Nearest Bid: ${bid_wall.get('price')} ({bid_wall.get('distance_pct')}%) | Nearest Ask: ${ask_wall.get('price')} ({ask_wall.get('distance_pct')}%)"
        ]

    return {
        "protocol_enabled": True,
        "verdict": verdict,
        "signal_tag": signal_tag,
        "plain_status": plain_status,
        "setup_type": setup,
        "symbol": symbol,
        "mid_price": mid_price,
        "entry_price": entry_price,
        "hard_stop": hard_stop,
        "take_profit_front_run": take_profit,
        "rvol": round(rvol, 2),
        "stoch_k": round(stoch_k, 1),
        "scratch_rule_sec": 45,
        "scratch_rule_description": "If price does not displace >= 4 ticks in your favor within 45s of fill, HARD SCRATCH at breakeven.",
        "emergency_exit_description": "If defending wall pulls/cancels by > 40% or toxic sweep occurs, trigger EMERGENCY_WALL_PULL_EXIT or TOXIC_SWEEP_VETO immediately.",
        "rationale": reasons
    }
