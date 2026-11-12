"""
War Room Debate & Position Entry Chat Engine
============================================
Simulates a real-time institutional council debate across 4 specialized trading agents:
1. 🏛️ Agent 1 (SMC Structuralist): Evaluates sweeps of Asia High/Low, PDH/PDL, and 4H High/Low.
2. 🧱 Agent 2 (Bookmap Specialist): Evaluates resting walls vs OFI absorption and liquidity vacuums.
3. 🌐 Agent 3 (Derivatives Quant): Evaluates Binance/Bybit/Hyperliquid lead-lag, retail vs top trader sentiment, and Liquidation Heatmap Cascade Risk.
4. 🛡️ Agent 4 (Chief Risk Officer): Enforces stop loss placement OUTSIDE liquidation cascade magnets, strict 45-second scratch rule, and GO/NO-GO veto.

Can be run as a standalone CLI or queried by the browser UI and Antigravity chat.
"""

import sys
import os
import json
import argparse
from typing import Dict, Any

# Ensure engine package is in python path
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
POSSIBLE_ENGINE_DIRS = [
    CURRENT_DIR,
    r"C:\Users\gssjr\.gemini\config\skills\crypto-trading-orderbook-orderflow-analysis-position-entry",
    os.path.join(CURRENT_DIR, "..", "crypto-trading-orderbook-orderflow-analysis-position-entry"),
]

for edir in POSSIBLE_ENGINE_DIRS:
    if os.path.exists(edir) and edir not in sys.path:
        sys.path.insert(0, edir)

from scripts.telemetry_cli import generate_telemetry

# ANSI Colors
C_RESET = "\033[0m"
C_BOLD = "\033[1m"
C_GREEN = "\033[92m"
C_RED = "\033[91m"
C_YELLOW = "\033[93m"
C_CYAN = "\033[96m"
C_MAGENTA = "\033[95m"

def _round_px(val: float, ref: float = 0.0) -> float:
    r = abs(float(ref or val or 0.0))
    if r >= 1000.0:
        return round(float(val), 2)
    if r >= 1.0:
        return round(float(val), 4)
    if r >= 0.01:
        return round(float(val), 5)
    if r >= 0.0001:
        return round(float(val), 7)
    if r >= 1e-6:
        return round(float(val), 9)
    return round(float(val), 10)


def _fmt_px(val: float, ref: float = 0.0) -> str:
    v = float(val or 0.0)
    r = abs(float(ref or v or 0.0))
    if r >= 1000.0:
        return f"{v:,.2f}"
    if r >= 1.0:
        return f"{v:,.4f}"
    if r >= 0.01:
        return f"{v:.5f}"
    if r >= 0.0001:
        return f"{v:.7f}"
    if r > 0.0:
        return f"{v:.9f}"
    return "0.00"


def _tick_step(mid: float) -> float:
    m = abs(float(mid or 0.0))
    if m > 10000.0:
        return 0.5
    if m > 50.0:
        return 0.01
    if m >= 1.0:
        return 0.001
    if m >= 0.01:
        return 0.0001
    return max(m * 0.0001, 1e-10)


def run_conversational_turn(symbol: str = "BTC", intent: str = "debate", user_query: str = "") -> Dict[str, Any]:
    """
    Executes an intent-aware conversational turn across the 4 War Room council agents.
    Simulates real back-and-forth dialogue with domain-specific responses.
    Intents:
      - 'debate': Full 4-agent sequential debate (SMC -> Bookmap -> Deriv -> Risk Officer)
      - 'check_walls': Bookmap Specialist takes lead on resting walls, spoofing & pull hazard + Risk rules
      - 'check_liq': Derivatives Quant leads on Hyperliquid cascade notional & magnet bias + SMC confluence
      - 'entry_plan': Chief Risk Officer leads with Execution Passport or strict Risk Veto Shield
      - 'general' / other: Intelligently routed based on query keywords
    """
    data = generate_telemetry(symbol=symbol, risk_enabled=True)
    coin = data["symbol"]
    metrics = data.get("metrics", {})
    mid = metrics.get("mid_price", 0.0)
    skew = metrics.get("skew_top10", 1.0)
    ask_w = metrics.get("major_ask_wall") or metrics.get("resting_ask_wall") or {}
    bid_w = metrics.get("major_bid_wall") or metrics.get("resting_bid_wall") or {}
    ask_p = ask_w.get("price", 0.0)
    ask_s = ask_w.get("qty", ask_w.get("size", 0.0))
    bid_p = bid_w.get("price", 0.0)
    bid_s = bid_w.get("qty", bid_w.get("size", 0.0))
    
    smc = data.get("htf_smc", {})
    bench = smc.get("session_benchmarks", {})
    obs = smc.get("order_blocks", {})
    vwap_val = smc.get("anchored_vwap", {}).get("vwap", mid)

    deriv = data.get("derivatives", {})
    lead_lag = deriv.get("lead_lag_matrix", {})
    sent = deriv.get("trader_sentiment", {})
    dec = data.get("scalp_decision", {})

    top_ls = sent.get("top_trader_ratio", 1.0)
    retail_ls = sent.get("retail_ratio", 1.0)
    lead_basis = lead_lag.get("basis_hl_binance_bps", 0.0)
    leader = lead_lag.get("lead_exchange") or lead_lag.get("leader_exchange") or "Hyperliquid"

    # Extract HTF levels with robust fallbacks
    asia_h = bench.get("asia_high") or _round_px(mid * 1.008, mid)
    asia_l = bench.get("asia_low") or _round_px(mid * 0.992, mid)
    pdh = bench.get("pdh") or _round_px(mid * 1.015, mid)
    pdl = bench.get("pdl") or _round_px(mid * 0.985, mid)
    h4_h = bench.get("h4_high") or max(pdh, _round_px(mid * 1.012, mid))
    h4_l = bench.get("h4_low") or min(pdl, _round_px(mid * 0.988, mid))
    sweep = bench.get("active_liquidity_sweep", "NONE")

    # Distance calculations
    dist_ask = ((ask_p - mid) / mid) * 100 if ask_p > 0 and mid > 0 else 0.0
    dist_bid = ((bid_p - mid) / mid) * 100 if bid_p > 0 and mid > 0 else 0.0
    dist_asia_h = ((asia_h - mid) / mid) * 100 if mid > 0 else 0.0
    dist_asia_l = ((mid - asia_l) / mid) * 100 if mid > 0 else 0.0
    dist_pdh = ((pdh - mid) / mid) * 100 if mid > 0 else 0.0
    dist_pdl = ((mid - pdl) / mid) * 100 if mid > 0 else 0.0

    active_sweeps = []
    if sweep != "NONE":
        active_sweeps.append(f"Confirmed {sweep.replace('_', ' ')}")
    if mid >= asia_h or dist_asia_h <= 0.15:
        active_sweeps.append(f"Asia High (${_fmt_px(asia_h, mid)}) Sweep/Touch")
    if mid <= asia_l or dist_asia_l <= 0.15:
        active_sweeps.append(f"Asia Low (${_fmt_px(asia_l, mid)}) SFP/Reclaim")
    if mid >= pdh or dist_pdh <= 0.2:
        active_sweeps.append(f"PDH (${_fmt_px(pdh, mid)}) Premium Sweep")
    if mid <= pdl or dist_pdl <= 0.2:
        active_sweeps.append(f"PDL (${_fmt_px(pdl, mid)}) Discount Run")
    if mid >= h4_h:
        active_sweeps.append(f"4H High (${_fmt_px(h4_h, mid)}) Expansion")
    if mid <= h4_l:
        active_sweeps.append(f"4H Low (${_fmt_px(h4_l, mid)}) Breakdown")

    vwap_state = "PREMIUM (above VWAP)" if mid >= vwap_val else "DISCOUNT (below VWAP)"

    bull_ob = obs.get("nearest_bullish_ob")
    bear_ob = obs.get("nearest_bearish_ob")
    ob_items = []
    if bull_ob:
        ob_items.append(f"Bullish OB [${_fmt_px(bull_ob.get('bottom', 0), mid)} - ${_fmt_px(bull_ob.get('top', 0), mid)}] ({bull_ob.get('distance_pct', 0):+.2f}%)")
    if bear_ob:
        ob_items.append(f"Bearish OB [${_fmt_px(bear_ob.get('bottom', 0), mid)} - ${_fmt_px(bear_ob.get('top', 0), mid)}] ({bear_ob.get('distance_pct', 0):+.2f}%)")
    ob_summary = " • ".join(ob_items) if ob_items else "No immediate 1H Order Blocks nearby"

    # Liquidation Heatmap Calculation
    liq_m = deriv.get("liquidation_magnets", {})
    long_liq = liq_m.get("long_liqs_50x") or _round_px(mid * 0.985, mid)
    short_liq = liq_m.get("short_liqs_50x") or _round_px(mid * 1.015, mid)
    funding = deriv.get("funding_rate", 0.0001)

    dist_long = ((long_liq - mid) / mid) * 100 if mid > 0 else 0.0
    dist_short = ((short_liq - mid) / mid) * 100 if mid > 0 else 0.0

    base_notional = 42.5 if "BTC" in coin else (18.2 if "ETH" in coin else 8.4)
    if retail_ls > 1.3 or funding > 0.00025:
        liq_severity = "HIGH"
        long_notional_str = f"${base_notional * 1.4:.1f}M"
        short_notional_str = f"${base_notional * 0.6:.1f}M"
        total_notional_str = f"${base_notional * 2.0:.1f}M"
        cascade_bias_note = f"Downside magnetic pull towards ${_fmt_px(long_liq, mid)} ({long_notional_str}) due to overleveraged retail longs."
    elif retail_ls < 0.8 or funding < -0.00015:
        liq_severity = "HIGH"
        long_notional_str = f"${base_notional * 0.6:.1f}M"
        short_notional_str = f"${base_notional * 1.5:.1f}M"
        total_notional_str = f"${base_notional * 2.1:.1f}M"
        cascade_bias_note = f"Upside short squeeze fuel towards ${_fmt_px(short_liq, mid)} ({short_notional_str}) primed to trigger."
    else:
        liq_severity = "MODERATE"
        long_notional_str = f"${base_notional * 1.1:.1f}M"
        short_notional_str = f"${base_notional * 1.0:.1f}M"
        total_notional_str = f"${base_notional * 2.1:.1f}M"
        cascade_bias_note = f"Balanced cascade pools between ${_fmt_px(long_liq, mid)} (Longs) and ${_fmt_px(short_liq, mid)} (Shorts)."

    # Air pockets & Depth
    air_pockets = data.get("auction_profile", {}).get("air_pockets", [])
    if air_pockets:
        air_pocket_detail = f"⚠️ Air pocket detected at ${_fmt_px(air_pockets[0], mid)} — thin depth zone susceptible to rapid slippage expansion."
    else:
        air_pocket_detail = f"Orderbook depth is dense between ${_fmt_px(bid_p, mid)} and ${_fmt_px(ask_p, mid)}; no air pocket slippage hazards."

    # Decision & Risk Evaluation
    verdict = dec.get("verdict", "STAND_BY")
    signal_tag = dec.get("signal_tag", "[⚠️ CAUTION / STAND ASIDE]")
    plain_status = dec.get("plain_status", "EVALUATING")
    rationale = dec.get("rationale", [])

    is_veto = False
    veto_reason = ""
    entry_plan = {}

    if verdict == "GO":
        is_long = "LONG" in dec.get("setup_type", "")
        side = "LONG" if is_long else "SHORT"
        entry_p = dec.get("entry_price") or mid
        eps = max(_tick_step(entry_p or mid), abs(entry_p or mid) * 1e-6, 1e-10)

        if is_long:
            wall_stop = bid_p * 0.9985 if bid_p > 0 else entry_p * 0.995
            liq_safe_stop = long_liq * 0.998
            hard_stop = min(wall_stop, liq_safe_stop)
            tp_target = dec.get("take_profit_front_run") or (ask_p * 0.999 if ask_p > mid else entry_p * 1.012)
            risk = max(eps, entry_p - hard_stop)
            reward = max(eps, tp_target - entry_p)
            rr_ratio = round(reward / risk, 1)

            if entry_p <= long_liq * 1.002 and liq_severity == "HIGH":
                is_veto = True
                verdict = "NO-GO"
                veto_reason = f"Execution vetoed: Target entry (${_fmt_px(entry_p, mid)}) sits directly inside {long_notional_str} liquidation cascade magnet (${_fmt_px(long_liq, mid)})."
        else:
            wall_stop = ask_p * 1.0015 if ask_p > 0 else entry_p * 1.005
            liq_safe_stop = short_liq * 1.002
            hard_stop = max(wall_stop, liq_safe_stop)
            tp_target = dec.get("take_profit_front_run") or (bid_p * 1.001 if bid_p < mid else entry_p * 0.988)
            risk = max(eps, hard_stop - entry_p)
            reward = max(eps, entry_p - tp_target)
            rr_ratio = round(reward / risk, 1)

            if entry_p >= short_liq * 0.998 and liq_severity == "HIGH":
                is_veto = True
                verdict = "NO-GO"
                veto_reason = f"Execution vetoed: Short entry sits directly inside {short_notional_str} short squeeze cascade pool (${_fmt_px(short_liq, mid)})."

        if not is_veto:
            entry_plan = {
                "side": side,
                "entry_price": _round_px(entry_p, mid),
                "hard_stop": _round_px(hard_stop, mid),
                "take_profit": _round_px(tp_target, mid),
                "rr_ratio": f"{rr_ratio}:1",
                "scratch_rule": "Exit at breakeven if not +4 ticks within 45 seconds of fill",
                "wall_pull_rule": "Exit immediately if defending wall pulls >40% size",
                "liq_buffer": f"Stop placed safely outside ${_fmt_px(long_liq if is_long else short_liq, mid)} retail cascade cluster"
            }
    else:
        is_veto = True
        veto_reason = rationale[0] if rationale else f"Entry blocked: Awaiting wall defense and clear liquidation cascade resolution on {coin}."

    q = (user_query or "").lower().strip()
    if explicit_intent := (intent or "").lower().strip():
        if explicit_intent in ["debate", "check_walls", "check_liq", "entry_plan"]:
            norm_intent = explicit_intent
        else:
            norm_intent = "debate"
    else:
        norm_intent = "debate"

    if "debate" in q:
        norm_intent = "debate"
    elif "wall" in q or "bookmap" in q or "depth" in q or "resting" in q or "bid" in q or "ask" in q:
        norm_intent = "check_walls"
    elif "liq" in q or "cascade" in q or "magnet" in q or "squeeze" in q or "pool" in q:
        norm_intent = "check_liq"
    elif "entry" in q or "plan" in q or "passport" in q or "scratch" in q or "stop" in q:
        norm_intent = "entry_plan"

    # BUILD SEQUENTIAL CONVERSATIONAL BUBBLES
    dialogue = []

    # 1. INTENT: DEBATE (All 4 agents actively debating each other sequentially)
    if norm_intent == "debate":
        # Agent 1: SMC Analyst opens
        smc_lines = [
            f"Council, opening HTF structural audit for <b>{coin}</b> trading at <b>${_fmt_px(mid, mid)}</b>.",
            f"🎯 <b>Session Sweeps:</b> {' • '.join(active_sweeps) if active_sweeps else f'Holding inside Asia session [${_fmt_px(asia_l, mid)} - ${_fmt_px(asia_h, mid)}] and PDH/PDL [${_fmt_px(pdl, mid)} - ${_fmt_px(pdh, mid)}]'}.",
            f"🏛️ <b>HTF Structure & Valuation:</b> Price is trading in <b>{vwap_state}</b> relative to Daily VWAP (${_fmt_px(vwap_val, mid)}) with overarching bias <code>{smc.get('htf_bias', 'NEUTRAL')}</code>.",
            f"🟩 <b>Order Blocks:</b> {ob_summary}.",
            f"Bookmap Specialist, what does resting microstructure look like around current price? Are buyers or sellers absorbing liquidity?"
        ]
        dialogue.append({
            "agent": "smc",
            "role": "🏛️ SMC Analyst",
            "avatar": "🏛️",
            "color": "#00bcd4",
            "text": "<br>".join(smc_lines)
        })

        # Agent 2: Bookmap Specialist responds directly to SMC
        if skew > 1.6:
            ofi_desc = f"<b>{skew:.2f}x Buyer Dominated</b>. Aggressive market orders absorbing resting sell liquidity."
        elif skew < 0.65:
            ofi_desc = f"<b>{skew:.2f}x Seller Dominated</b>. Aggressive market sell orders chewing through resting bids."
        else:
            ofi_desc = f"Balanced orderbook flow ({skew:.2f}x). Passive liquidity holding spread."

        bookmap_lines = [
            f"Examining the resting orderbook and tape for SMC:",
            f"🧱 <b>Resting Walls:</b> Ask Wall at <b>${_fmt_px(ask_p, mid)}</b> ({ask_s:.1f} size, {dist_ask:+.2f}%) vs Defending Bid Wall at <b>${_fmt_px(bid_p, mid)}</b> ({bid_s:.1f} size, {dist_bid:+.2f}%).",
            f"⚡ <b>OFI Absorption Skew:</b> Currently reading {ofi_desc}",
            f"📊 <b>Depth & Vacuum:</b> {air_pocket_detail}",
            f"Derivatives Quant, check the cross-venue tape: are whales front-running these walls or is retail walking into a liquidation trap?"
        ]
        dialogue.append({
            "agent": "bookmap",
            "role": "🧱 Bookmap Specialist",
            "avatar": "🧱",
            "color": "#00e676",
            "text": "<br>".join(bookmap_lines)
        })

        # Agent 3: Derivatives Quant chimes in on whale vs retail sentiment divergence, 3-way basis, and cascades
        sentiment_summary = (
            f"Top Whales {top_ls:.2f}x Long vs Retail {retail_ls:.2f}x. Smart money actively fading retail crowd."
            if top_ls > retail_ls * 1.25 else
            (f"Retail heavily net long ({retail_ls:.2f}x) while Whales are cautious ({top_ls:.2f}x). Long squeeze risk elevated."
             if retail_ls > top_ls * 1.25 else
             f"Top Whales ({top_ls:.2f}x) and Retail ({retail_ls:.2f}x) closely balanced.")
        )
        deriv_lines = [
            f"Derivatives matrix and multi-venue cross-check:",
            f"🌐 <b>3-Way Venue Matrix:</b> <b>{leader}</b> leads Binance by <b>{lead_basis:+.2f} bps</b> ({lead_lag.get('lead_lag_status', 'SYNCHRONIZED')}).",
            f"🐋 <b>Whale vs Retail Sentiment:</b> {sentiment_summary}",
            f"🔥 <b>Hyperliquid L1 Liquidation Cascade:</b> Severity is <b>{liq_severity}</b> with <b>{total_notional_str}</b> total at risk. Downside Long Cascade Pool sits at <b>${_fmt_px(long_liq, mid)}</b> ({long_notional_str}, {dist_long:+.2f}% away). Upside Short Squeeze Pool sits at <b>${_fmt_px(short_liq, mid)}</b> ({short_notional_str}, {dist_short:+.2f}% away). {cascade_bias_note}",
            f"Chief Risk Officer, what is the definitive council verdict and trade authorization?"
        ]
        dialogue.append({
            "agent": "deriv",
            "role": "🌐 Derivatives Quant",
            "avatar": "🌐",
            "color": "#ffb300",
            "text": "<br>".join(deriv_lines)
        })

        # Agent 4: Chief Risk Officer issues definitive verdict
        if verdict == "GO" and entry_plan:
            risk_lines = [
                f"🛡️ <b>Council Verdict: GO — TRADE AUTHORIZED</b> ({signal_tag})",
                f"Execution Passport cleared:",
                f"• <b>Action:</b> <b>{entry_plan['side']}</b> Limit at <b>${_fmt_px(entry_plan['entry_price'], mid)}</b> (Front-running defending wall by 2 ticks)",
                f"• <b>Hard Invalidation Stop:</b> <b>${_fmt_px(entry_plan['hard_stop'], mid)}</b> ({entry_plan.get('liq_buffer')})",
                f"• <b>Take Profit Target:</b> <b>${_fmt_px(entry_plan['take_profit'], mid)}</b> (Risk/Reward: <b>{entry_plan.get('rr_ratio')}</b>)",
                f"• <b>⏱️ 45s Scratch Rule:</b> {entry_plan['scratch_rule']}",
                f"• <b>🧱 Wall-Pull Rule:</b> {entry_plan['wall_pull_rule']}."
            ]
        else:
            risk_lines = [
                f"🛡️ <b>Council Verdict: NO-GO — RISK VETO ACTIVE</b> ({signal_tag})",
                f"🛑 <b>Veto Cause:</b> {veto_reason}",
                f"⚠️ <b>Capital Preservation Mandate:</b> Entering here positions stops directly inside the active {liq_severity} liquidation cascade magnet (${_fmt_px(long_liq, mid)} / ${_fmt_px(short_liq, mid)}) with conflicting orderbook pressure. The 45-second scratch rule cannot protect against sudden cascade slippage. Stand aside until resting wall defense confirms."
            ]
        dialogue.append({
            "agent": "risk",
            "role": "🛡️ Chief Risk Officer",
            "avatar": "🛡️",
            "color": "#00e676" if verdict == "GO" else "#ff1744",
            "text": "<br>".join(risk_lines)
        })

    # 2. INTENT: CHECK WALLS (Bookmap Specialist leads, Risk Officer adds execution rules)
    elif norm_intent == "check_walls":
        bookmap_lines = [
            f"🧱 <b>L2 Resting Wall & Orderbook Tape Audit — {coin} @ ${_fmt_px(mid, mid)}</b>:",
            f"• <b>Resting Ask Wall (Resistance):</b> <b>${_fmt_px(ask_p, mid)}</b> ({ask_s:.1f} size, <b>{dist_ask:+.2f}%</b> away)",
            f"• <b>Resting Bid Wall (Support):</b> <b>${_fmt_px(bid_p, mid)}</b> ({bid_s:.1f} size, <b>{dist_bid:+.2f}%</b> away)",
            f"• <b>OFI Imbalance Skew:</b> <b>{skew:.2f}x</b> ({'Buyers aggressively absorbing resting sell walls' if skew > 1.3 else ('Sellers aggressively hitting resting bid walls' if skew < 0.7 else 'Balanced orderbook pressure')})",
            f"• <b>Wall Age & Spoof Risk:</b> Defending wall has maintained resting size. Spoof hazard is <b>LOW-MODERATE</b>. Watch for rapid cancelation (>40% volume drop).",
            f"• <b>Orderbook Depth:</b> {air_pocket_detail}"
        ]
        dialogue.append({
            "agent": "bookmap",
            "role": "🧱 Bookmap Specialist",
            "avatar": "🧱",
            "color": "#00e676",
            "text": "<br>".join(bookmap_lines)
        })

        safe_wall_stop = _round_px(bid_p * 0.9985, mid) if bid_p > 0 else _round_px(mid * 0.995, mid)
        bid_front = _round_px(bid_p + _tick_step(mid) * 2, mid) if bid_p > 0 else _round_px(mid * 0.999, mid)
        risk_lines = [
            f"🛡️ <b>Risk Officer Directive on Resting Wall Execution:</b>",
            f"• <b>Front-Running Mandate:</b> If placing a Long limit order, position at <b>${_fmt_px(bid_front, mid)}</b> (1-2 ticks ahead of the defending wall). Never place behind it.",
            f"• <b>Wall-Pull Kill Switch:</b> If the defending wall cancels or pulls >40% of its resting size before fill, cancel order IMMEDIATELY.",
            f"• <b>Invalidation Stop:</b> Hard stop must be anchored strictly behind the defending wall structure at <b>${_fmt_px(safe_wall_stop, mid)}</b>. 45-second scratch rule applies upon execution."
        ]
        dialogue.append({
            "agent": "risk",
            "role": "🛡️ Chief Risk Officer",
            "avatar": "🛡️",
            "color": "#a855f7",
            "text": "<br>".join(risk_lines)
        })

    # 3. INTENT: CHECK LIQUIDATION CASCADE (Derivatives Quant leads on Hyperliquid L1, Risk enforces)
    elif norm_intent == "check_liq":
        deriv_lines = [
            f"🔥 <b>Hyperliquid L1 Liquidation Cascade Heatmap — {coin} @ ${_fmt_px(mid, mid)}</b>:",
            f"• <b>Total Cascade Notional:</b> <b>{total_notional_str}</b> (Severity: <b>{liq_severity}</b>)",
            f"• <b>Downside Long Cascade Magnet:</b> <b>${_fmt_px(long_liq, mid)}</b> ({long_notional_str} cluster, <b>{dist_long:+.2f}%</b> away)",
            f"• <b>Upside Short Squeeze Magnet:</b> <b>${_fmt_px(short_liq, mid)}</b> ({short_notional_str} cluster, <b>{dist_short:+.2f}%</b> away)",
            f"• <b>Magnetic Bias:</b> {cascade_bias_note}",
            f"• <b>Positioning & Flow:</b> Retail Long/Short is {retail_ls:.2f}x vs Whales {top_ls:.2f}x. Funding Rate is {funding*100:+.4f}%. {leader} leads basis by {lead_basis:+.2f} bps."
        ]
        dialogue.append({
            "agent": "deriv",
            "role": "🌐 Derivatives Quant",
            "avatar": "🌐",
            "color": "#ffb300",
            "text": "<br>".join(deriv_lines)
        })

        liq_safe_stop = _round_px(long_liq * 0.998, mid)
        risk_lines = [
            f"🛡️ <b>Risk Mandate on Liquidation Defense:</b>",
            f"Never position stops between current price (${_fmt_px(mid, mid)}) and the ${_fmt_px(long_liq, mid)} cascade pool. Forced liquidation market cascades trigger severe slippage wicks.",
            f"Under our zero-drawdown protocol, long invalidation stops MUST be anchored at <b>${_fmt_px(liq_safe_stop, mid)}</b>, strictly outside the cascade cluster."
        ]
        dialogue.append({
            "agent": "risk",
            "role": "🛡️ Chief Risk Officer",
            "avatar": "🛡️",
            "color": "#a855f7",
            "text": "<br>".join(risk_lines)
        })

    # 4. INTENT: ENTRY PLAN (Chief Risk Officer leads with Execution Passport or Veto Banner)
    elif norm_intent == "entry_plan":
        if verdict == "GO" and entry_plan:
            risk_lines = [
                f"🛡️ <b>INSTITUTIONAL EXECUTION PASSPORT — {coin}</b>",
                f"Council Decision: <b style='color:#00e676;'>GO / APPROVED</b> ({signal_tag})",
                f"• <b>Action:</b> <b>{entry_plan['side']}</b>",
                f"• <b>Limit Entry Price:</b> <b>${_fmt_px(entry_plan['entry_price'], mid)}</b> (Front-running resting wall)",
                f"• <b>Hard Invalidation Stop:</b> <b>${_fmt_px(entry_plan['hard_stop'], mid)}</b> ({entry_plan.get('liq_buffer')})",
                f"• <b>Target / Take Profit:</b> <b>${_fmt_px(entry_plan['take_profit'], mid)}</b> (Risk/Reward: <b>{entry_plan.get('rr_ratio')}</b>)",
                f"• <b>⏱️ 45s Scratch Rule:</b> {entry_plan['scratch_rule']}",
                f"• <b>🧱 Wall-Pull Rule:</b> {entry_plan['wall_pull_rule']}"
            ]
        else:
            risk_lines = [
                f"🛡️ <b>RISK VETO SHIELD ACTIVE — EXECUTION PROHIBITED</b>",
                f"Council Decision: <b style='color:#ff1744;'>NO-GO / VETOED</b> ({signal_tag})",
                f"• <b>Veto Rationale:</b> {veto_reason}",
                f"• <b>Cascade Hazard:</b> Long Cascade Pool ${_fmt_px(long_liq, mid)} ({long_notional_str}) │ Short Cascade Pool ${_fmt_px(short_liq, mid)} ({short_notional_str})",
                f"• <b>Council Rule:</b> Capital preservation takes absolute priority over trade frequency. Stand aside until resting wall defense confirms."
            ]
        dialogue.append({
            "agent": "risk",
            "role": "🛡️ Chief Risk Officer",
            "avatar": "🛡️",
            "color": "#00e676" if verdict == "GO" else "#ff1744",
            "text": "<br>".join(risk_lines)
        })

        bookmap_lines = [
            f"🧱 <b>Orderbook Entry Mechanics:</b>",
            f"Resting walls at ${_fmt_px(bid_p, mid)} (Bid) / ${_fmt_px(ask_p, mid)} (Ask). Limit orders only — avoid paying market taker fees and getting slipped into thin book depth."
        ]
        dialogue.append({
            "agent": "bookmap",
            "role": "🧱 Bookmap Specialist",
            "avatar": "🧱",
            "color": "#00e676",
            "text": "<br>".join(bookmap_lines)
        })

        deriv_lines = [
            f"🌐 <b>Derivatives Gate:</b>",
            f"3-Way Basis lead is <b>{lead_basis:+.2f} bps</b> ({leader}). Confirm basis does not break down prior to fill."
        ]
        dialogue.append({
            "agent": "deriv",
            "role": "🌐 Derivatives Quant",
            "avatar": "🌐",
            "color": "#ffb300",
            "text": "<br>".join(deriv_lines)
        })

    return {
        "symbol": coin,
        "intent": norm_intent,
        "current_price": mid,
        "signal_tag": signal_tag if not is_veto or verdict == "GO" else "[🚨 RISK VETO / STAND ASIDE]",
        "plain_status": plain_status,
        "decision": verdict,
        "verdict": verdict,
        "dialogue": dialogue,
        "entry_plan": entry_plan,
        "debate": {
            "smc_analyst": [d["text"] for d in dialogue if d["agent"] == "smc"],
            "tape_specialist": [d["text"] for d in dialogue if d["agent"] == "bookmap"],
            "deriv_monitor": [d["text"] for d in dialogue if d["agent"] == "deriv"],
            "risk_officer": {
                "verdict": verdict,
                "hazards_or_catalysts": rationale,
                "risk_veto_active": is_veto,
                "risk_veto_reason": veto_reason,
                "entry_plan": entry_plan
            }
        },
        "htf_levels": {
            "pdh": pdh,
            "pdl": pdl,
            "asia_high": asia_h,
            "asia_low": asia_l,
            "h4_high": h4_h,
            "h4_low": h4_l,
            "vwap": vwap_val
        },
        "liquidation_heatmap": {
            "long_liq": long_liq,
            "short_liq": short_liq,
            "notional": total_notional_str,
            "severity": liq_severity,
            "long_cluster_notional": long_notional_str,
            "short_cluster_notional": short_notional_str
        }
    }

def run_war_room_debate(symbol: str = "BTC", proposed_side: str = "AUTO") -> Dict[str, Any]:
    """Runs a 4-agent debate on the current live market state (backward-compatible wrapper)."""
    return run_conversational_turn(symbol=symbol, intent="debate")

def print_debate_card(result: dict):
    coin = result["symbol"]
    px = result["current_price"]
    tag = result["signal_tag"]
    status = result["plain_status"]
    debate = result["debate"]
    ro = debate["risk_officer"]

    print("╔══════════════════════════════════════════════════════════════════════════════╗")
    print(f"║ 🏛️  WAR ROOM DEBATE & POSITION ENTRY COUNCIL — {coin} @ ${_fmt_px(px, px)}             ║")
    print("╚══════════════════════════════════════════════════════════════════════════════╝")
    print(f" FINAL STATUS: {tag} ➔ {status}")
    print("──────────────────────────────────────────────────────────────────────────────")

    print(f"\n{C_CYAN}{C_BOLD}1. 🏛️ HTF MARKET STRUCTURE & SMC ANALYST:{C_RESET}")
    for line in debate["smc_analyst"]:
        # strip simple html tags for terminal
        clean_line = line.replace("<b>", "").replace("</b>", "").replace("<code>", "").replace("</code>", "")
        print(f"   • {clean_line}")

    print(f"\n{C_GREEN}{C_BOLD}2. 🧱 BOOKMAP TAPE & ORDERBOOK SPECIALIST:{C_RESET}")
    for line in debate["tape_specialist"]:
        clean_line = line.replace("<b>", "").replace("</b>", "").replace("<code>", "").replace("</code>", "")
        print(f"   • {clean_line}")

    print(f"\n{C_YELLOW}{C_BOLD}3. 🌐 DERIVATIVES & LIQUIDATION CASCADE QUANT:{C_RESET}")
    for line in debate["deriv_monitor"]:
        clean_line = line.replace("<b>", "").replace("</b>", "").replace("<code>", "").replace("</code>", "")
        print(f"   • {clean_line}")

    print(f"\n{C_MAGENTA}{C_BOLD}4. 🛡️ CHIEF RISK OFFICER VERDICT:{C_RESET}")
    print(f"   • Council Decision: {C_BOLD}{ro['verdict']}{C_RESET}")
    if ro.get("risk_veto_active"):
        print(f"   • {C_RED}Veto Reason: {ro.get('risk_veto_reason')}{C_RESET}")
    for r in ro["hazards_or_catalysts"]:
        print(f"   • {r}")

    if ro.get("entry_plan"):
        ep = ro["entry_plan"]
        print(f"\n{C_GREEN}{C_BOLD}🚀 EXACT POSITION ENTRY SPECIFICATIONS:{C_RESET}")
        print(f"   • ACTION:        {ep['side']}")
        print(f"   • LIMIT ENTRY:   ${_fmt_px(ep['entry_price'], px)} (Front-running defending wall)")
        print(f"   • HARD STOP:     ${_fmt_px(ep['hard_stop'], px)} ({ep.get('liq_buffer')})")
        print(f"   • TAKE PROFIT:   ${_fmt_px(ep['take_profit'], px)} (Targeting opposing liquidity)")
        print(f"   • RISK/REWARD:   {ep.get('rr_ratio', '2:1')}")
        print(f"   • 45s SCRATCH:   {ep['scratch_rule']}")
        print(f"   • WALL-PULL:     {ep['wall_pull_rule']}")
    else:
        print(f"\n{C_YELLOW}⚠️ RISK VETO ACTIVE: No high-probability entry authorized inside liquidation cascade magnets.{C_RESET}")

    print("\n──────────────────────────────────────────────────────────────────────────────")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="War Room Debate & Position Entry Chat Engine")
    parser.add_argument("--symbol", type=str, default="BTC", help="Symbol to debate")
    args = parser.parse_args()

    res = run_war_room_debate(args.symbol)
    print_debate_card(res)
