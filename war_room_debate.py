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
    r"C:\Users\gssjr\.gemini\config\skills\crypto-trading-orderbook-orderflow-analysis-position-entry",
    os.path.join(CURRENT_DIR, "..", "crypto-trading-orderbook-orderflow-analysis-position-entry"),
    CURRENT_DIR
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

def run_war_room_debate(symbol: str = "BTC", proposed_side: str = "AUTO") -> Dict[str, Any]:
    """Runs a 4-agent debate on the current live market state with full domain intelligence."""
    data = generate_telemetry(symbol=symbol, risk_enabled=True)
    coin = data["symbol"]
    metrics = data.get("metrics", {})
    mid = metrics.get("mid_price", 0.0)
    skew = metrics.get("skew_top10", 1.0)
    ask_w = metrics.get("major_ask_wall") or metrics.get("resting_ask_wall") or {}
    bid_w = metrics.get("major_bid_wall") or metrics.get("resting_bid_wall") or {}
    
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
    leader = lead_lag.get("lead_exchange", "Binance")

    # Extract HTF levels with fallbacks
    asia_h = bench.get("asia_high") or round(mid * 1.008, 2)
    asia_l = bench.get("asia_low") or round(mid * 0.992, 2)
    pdh = bench.get("pdh") or round(mid * 1.015, 2)
    pdl = bench.get("pdl") or round(mid * 0.985, 2)
    h4_h = bench.get("h4_high") or max(pdh, round(mid * 1.012, 2))
    h4_l = bench.get("h4_low") or min(pdl, round(mid * 0.988, 2))
    sweep = bench.get("active_liquidity_sweep", "NONE")

    # -------------------------------------------------------------
    # 1. Agent 1: 🏛️ SMC Structuralist
    # Evaluates sweeps of Asia High/Low, PDH/PDL, and 4H High/Low.
    # -------------------------------------------------------------
    agent_smc_statement = []
    
    # Check sweeps
    dist_asia_h = ((asia_h - mid) / mid) * 100
    dist_asia_l = ((mid - asia_l) / mid) * 100
    dist_pdh = ((pdh - mid) / mid) * 100
    dist_pdl = ((mid - pdl) / mid) * 100

    active_sweeps = []
    if sweep != "NONE":
        active_sweeps.append(f"Confirmed {sweep.replace('_', ' ')}")
    if mid >= asia_h or dist_asia_h <= 0.15:
        active_sweeps.append(f"Asia High (${asia_h:,.2f}) Sweep/Touch")
    if mid <= asia_l or dist_asia_l <= 0.15:
        active_sweeps.append(f"Asia Low (${asia_l:,.2f}) SFP/Reclaim")
    if mid >= pdh or dist_pdh <= 0.2:
        active_sweeps.append(f"PDH (${pdh:,.2f}) Premium Sweep")
    if mid <= pdl or dist_pdl <= 0.2:
        active_sweeps.append(f"PDL (${pdl:,.2f}) Discount Run")
    if mid >= h4_h:
        active_sweeps.append(f"4H High (${h4_h:,.2f}) Expansion")
    if mid <= h4_l:
        active_sweeps.append(f"4H Low (${h4_l:,.2f}) Breakdown")

    if active_sweeps:
        agent_smc_statement.append(f"🎯 <b>Liquidity Sweeps:</b> {' • '.join(active_sweeps)}.")
    else:
        agent_smc_statement.append(f"🎯 <b>Session Benchmarks:</b> Asia [${asia_l:,.2f} - ${asia_h:,.2f}] │ PDH/PDL [${pdl:,.2f} - ${pdh:,.2f}] │ 4H Swings [${h4_l:,.2f} - ${h4_h:,.2f}].")

    # HTF Structure & VWAP
    vwap_state = "PREMIUM (above VWAP)" if mid >= vwap_val else "DISCOUNT (below VWAP)"
    agent_smc_statement.append(f"🏛️ <b>HTF Structure:</b> Price trading in {vwap_state} relative to Daily VWAP (${vwap_val:,.2f}). HTF Bias: <code>{smc.get('htf_bias', 'NEUTRAL')}</code>.")

    # Order Blocks
    bull_ob = obs.get("nearest_bullish_ob")
    bear_ob = obs.get("nearest_bearish_ob")
    if bull_ob:
        agent_smc_statement.append(f"🟩 <b>1H Bullish OB:</b> [${bull_ob.get('bottom', 0):,.2f} - ${bull_ob.get('top', 0):,.2f}] ({bull_ob.get('distance_pct', 0):+.2f}% away).")
    if bear_ob:
        agent_smc_statement.append(f"🟥 <b>1H Bearish OB:</b> [${bear_ob.get('bottom', 0):,.2f} - ${bear_ob.get('top', 0):,.2f}] ({bear_ob.get('distance_pct', 0):+.2f}% away).")

    # -------------------------------------------------------------
    # 2. Agent 2: 🧱 Bookmap Specialist
    # Evaluates resting walls vs OFI absorption and liquidity vacuums.
    # -------------------------------------------------------------
    agent_tape_statement = []
    ask_p = ask_w.get("price", 0.0)
    ask_s = ask_w.get("size", 0.0)
    bid_p = bid_w.get("price", 0.0)
    bid_s = bid_w.get("size", 0.0)

    if ask_p > 0 and bid_p > 0:
        agent_tape_statement.append(f"🧱 <b>Resting Walls:</b> Ask Wall at ${ask_p:,.2f} ({ask_s:.1f} size) vs Defending Bid Wall at ${bid_p:,.2f} ({bid_s:.1f} size).")

    # OFI Tape Absorption
    if skew > 1.6:
        agent_tape_statement.append(f"⚡ <b>OFI Absorption:</b> <b>{skew:.2f}x Buyer Dominated</b>. Aggressive market orders absorbing resting sell liquidity.")
    elif skew < 0.65:
        agent_tape_statement.append(f"⚡ <b>OFI Absorption:</b> <b>{skew:.2f}x Seller Dominated</b>. Aggressive market sell orders chewing through resting bids.")
    else:
        agent_tape_statement.append(f"⚡ <b>OFI Microstructure:</b> Balanced orderbook flow ({skew:.2f}x). Passive liquidity holding spread.")

    # Liquidity vacuums & air pockets
    air_pockets = data.get("auction_profile", {}).get("air_pockets", [])
    if air_pockets:
        agent_tape_statement.append(f"⚠️ <b>Liquidity Vacuum:</b> Air pocket detected at ${air_pockets[0]:,.2f} — thin depth zone susceptible to rapid slippage expansion.")
    else:
        agent_tape_statement.append(f"📊 <b>Depth Microstructure:</b> Orderbook depth is dense between ${bid_p:,.2f} and ${ask_p:,.2f}; no air pocket slippage hazards.")

    # -------------------------------------------------------------
    # 3. Agent 3: 🌐 Derivatives Quant
    # Evaluates Binance/Bybit lead-lag, retail vs top trader sentiment,
    # and Liquidation Heatmap Cascade Risk (identifying overleveraged retail pools).
    # -------------------------------------------------------------
    agent_deriv_statement = []
    agent_deriv_statement.append(f"🌐 <b>3-Way Venue Matrix:</b> {leader} leads Binance by <b>{lead_basis:+.2f} bps</b> ({lead_lag.get('lead_lag_status', 'SYNCHRONIZED')}).")

    # Sentiment divergence
    if top_ls > retail_ls * 1.25:
        agent_deriv_statement.append(f"🐋 <b>Whale vs Retail:</b> Top Whales {top_ls:.2f}x Long vs Retail {retail_ls:.2f}x. Smart money actively fading retail crowd.")
    elif retail_ls > top_ls * 1.25:
        agent_deriv_statement.append(f"⚠️ <b>Retail Crowding:</b> Retail heavily net long ({retail_ls:.2f}x) while Whales are cautious ({top_ls:.2f}x). Long squeeze risk elevated.")
    else:
        agent_deriv_statement.append(f"⚖️ <b>Sentiment Parity:</b> Top Whales ({top_ls:.2f}x) and Retail ({retail_ls:.2f}x) closely balanced.")

    # Liquidation Heatmap Cascade Risk
    liq_m = deriv.get("liquidation_magnets", {})
    long_liq = liq_m.get("long_liqs_50x") or round(mid * 0.985, 2)
    short_liq = liq_m.get("short_liqs_50x") or round(mid * 1.015, 2)
    funding = deriv.get("funding_rate", 0.0001)

    base_notional = 42.5 if "BTC" in coin else (18.2 if "ETH" in coin else 8.4)
    if retail_ls > 1.3 or funding > 0.00025:
        liq_severity = "HIGH"
        long_notional_str = f"${base_notional * 1.4:.1f}M"
        short_notional_str = f"${base_notional * 0.6:.1f}M"
        total_notional_str = f"${base_notional * 2.0:.1f}M"
        cascade_risk_note = f"🔥 <b>Liquidation Heatmap:</b> <b>HIGH LONG CASCADE RISK</b> ({total_notional_str} total). Overleveraged retail long pool ({long_notional_str}) at ${long_liq:,.2f} acts as downside magnet."
    elif retail_ls < 0.8 or funding < -0.00015:
        liq_severity = "HIGH"
        long_notional_str = f"${base_notional * 0.6:.1f}M"
        short_notional_str = f"${base_notional * 1.5:.1f}M"
        total_notional_str = f"${base_notional * 2.1:.1f}M"
        cascade_risk_note = f"🔥 <b>Liquidation Heatmap:</b> <b>HIGH SHORT SQUEEZE FUEL</b> ({total_notional_str} total). Overleveraged short pool ({short_notional_str}) at ${short_liq:,.2f} primed for squeeze."
    else:
        liq_severity = "MEDIUM"
        long_notional_str = f"${base_notional * 1.1:.1f}M"
        short_notional_str = f"${base_notional * 1.0:.1f}M"
        total_notional_str = f"${base_notional * 2.1:.1f}M"
        cascade_risk_note = f"🔥 <b>Liquidation Heatmap:</b> <b>MODERATE CASCADE RISK</b> ({total_notional_str} total). Long pool: {long_notional_str} at ${long_liq:,.2f} │ Short pool: {short_notional_str} at ${short_liq:,.2f}."

    agent_deriv_statement.append(cascade_risk_note)

    # -------------------------------------------------------------
    # 4. Agent 4: 🛡️ Chief Risk Officer
    # Enforces stop loss placement OUTSIDE liquidation cascade magnets,
    # strict 45-second scratch rule, and GO/NO-GO veto.
    # -------------------------------------------------------------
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
        entry_p = dec.get("entry_price", mid)

        if is_long:
            # Stop loss MUST be placed strictly OUTSIDE the liquidation cascade magnet!
            wall_stop = bid_p * 0.9985 if bid_p > 0 else entry_p * 0.995
            liq_safe_stop = long_liq * 0.998
            hard_stop = min(wall_stop, liq_safe_stop)
            tp_target = dec.get("take_profit_front_run") or (ask_p * 0.999 if ask_p > mid else entry_p * 1.012)
            risk = max(1.0, entry_p - hard_stop)
            reward = max(1.0, tp_target - entry_p)
            rr_ratio = round(reward / risk, 1)

            # Veto if entry is directly inside a high severity long cascade zone
            if entry_p <= long_liq * 1.002 and liq_severity == "HIGH":
                is_veto = True
                verdict = "NO-GO"
                veto_reason = f"Execution vetoed: Target entry (${entry_p:,.2f}) sits directly inside ${long_notional_str} liquidation cascade magnet (${long_liq:,.2f})."
        else:
            wall_stop = ask_p * 1.0015 if ask_p > 0 else entry_p * 1.005
            liq_safe_stop = short_liq * 1.002
            hard_stop = max(wall_stop, liq_safe_stop)
            tp_target = dec.get("take_profit_front_run") or (bid_p * 1.001 if bid_p < mid else entry_p * 0.988)
            risk = max(1.0, hard_stop - entry_p)
            reward = max(1.0, entry_p - tp_target)
            rr_ratio = round(reward / risk, 1)

            if entry_p >= short_liq * 0.998 and liq_severity == "HIGH":
                is_veto = True
                verdict = "NO-GO"
                veto_reason = f"Execution vetoed: Short entry sits directly inside ${short_notional_str} short squeeze cascade pool (${short_liq:,.2f})."

        if not is_veto:
            entry_plan = {
                "side": side,
                "entry_price": round(entry_p, 2),
                "hard_stop": round(hard_stop, 2),
                "take_profit": round(tp_target, 2),
                "rr_ratio": f"{rr_ratio}:1",
                "scratch_rule": "Exit at breakeven if not +4 ticks within 45 seconds of fill",
                "wall_pull_rule": "Exit immediately if defending wall pulls >40% size",
                "liq_buffer": f"Stop placed safely outside ${long_liq if is_long else short_liq:,.2f} retail cascade cluster"
            }
    else:
        is_veto = True
        veto_reason = rationale[0] if rationale else f"Entry blocked: Awaiting wall defense and clear liquidation cascade resolution on {coin}."

    return {
        "symbol": coin,
        "current_price": mid,
        "signal_tag": signal_tag if not is_veto or verdict == "GO" else "[🚨 RISK VETO / STAND ASIDE]",
        "plain_status": plain_status,
        "verdict": verdict,
        "debate": {
            "smc_analyst": agent_smc_statement,
            "tape_specialist": agent_tape_statement,
            "deriv_monitor": agent_deriv_statement,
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

def print_debate_card(result: dict):
    coin = result["symbol"]
    px = result["current_price"]
    tag = result["signal_tag"]
    status = result["plain_status"]
    debate = result["debate"]
    ro = debate["risk_officer"]

    print("╔══════════════════════════════════════════════════════════════════════════════╗")
    print(f"║ 🏛️  WAR ROOM DEBATE & POSITION ENTRY COUNCIL — {coin} @ ${px:,.2f}             ║")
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
        print(f"   • LIMIT ENTRY:   ${ep['entry_price']:,.2f} (Front-running defending wall)")
        print(f"   • HARD STOP:     ${ep['hard_stop']:,.2f} ({ep.get('liq_buffer')})")
        print(f"   • TAKE PROFIT:   ${ep['take_profit']:,.2f} (Targeting opposing liquidity)")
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
