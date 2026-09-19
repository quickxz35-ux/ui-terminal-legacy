"""
War Room Debate & Position Entry Chat Engine
============================================
Simulates a real-time institutional council debate across 4 specialized trading agents:
1. 🏛️ HTF Market Structure & SMC Specialist (1H/4H Order Blocks, FVGs, Asia Range, VWAP)
2. 🧱 Bookmap Orderbook & Tape Specialist (Resting Walls, OFI Skew, Microprice Traps, CVD)
3. 🌐 Derivatives & Lead-Lag Monitor (Hyperliquid Basis, Top vs Retail L/S, OI Delta)
4. 🛡️ Chief Risk & Execution Officer (Zero-Drawdown Filter, Front-Run Entry, Stop Loss, 45s Scratch)

Can be run as a standalone CLI or queried by the browser UI and Antigravity chat.
"""

import sys
import os
import json
import argparse
from typing import Dict, Any

# Ensure engine package is in python path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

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
    """Runs a 4-agent debate on the current live market state."""
    data = generate_telemetry(symbol=symbol, risk_enabled=True)
    coin = data["symbol"]
    metrics = data.get("metrics", {})
    mid = metrics.get("mid_price", 0.0)
    mp = metrics.get("microprice", mid)
    skew = metrics.get("skew_top10", 1.0)
    ask_w = metrics.get("major_ask_wall") or {}
    bid_w = metrics.get("major_bid_wall") or {}
    
    smc = data.get("htf_smc", {})
    bench = smc.get("session_benchmarks", {})
    obs = smc.get("order_blocks", {})
    vwap_val = smc.get("anchored_vwap", {}).get("vwap", mid)

    deriv = data.get("derivatives", {})
    lead_lag = deriv.get("lead_lag_matrix", {})
    sent = deriv.get("trader_sentiment", {})
    scalp = data.get("scalp_1m", {})
    dec = data.get("scalp_decision", {})

    top_ls = sent.get("top_trader_ratio", 1.0)
    retail_ls = sent.get("retail_ratio", 1.0)
    lead_basis = lead_lag.get("basis_hl_binance_bps", 0.0)
    leader = lead_lag.get("leader_exchange", "Binance")

    # 1. Agent 1: HTF Structure & SMC Specialist
    htf_bias = smc.get("htf_trend_bias", "NEUTRAL")
    asia_h = bench.get("asia_high", 0.0)
    asia_l = bench.get("asia_low", 0.0)
    sweep = bench.get("active_liquidity_sweep", "NONE")
    
    agent_smc_statement = []
    if "BULLISH" in htf_bias:
        agent_smc_statement.append(f"Higher timeframe market structure is BULLISH above daily VWAP (${vwap_val:,.2f}).")
    elif "BEARISH" in htf_bias:
        agent_smc_statement.append(f"Higher timeframe market structure is BEARISH below daily VWAP (${vwap_val:,.2f}).")
    else:
        agent_smc_statement.append(f"Price is consolidating around daily VWAP (${vwap_val:,.2f}).")

    if sweep != "NONE":
        agent_smc_statement.append(f"ACTIVE LIQUIDITY SWEEP: {sweep.replace('_', ' ')} detected!")
    else:
        agent_smc_statement.append(f"Session Range: Asia High ${asia_h:,.2f} is overhead liquidity target; Asia Low ${asia_l:,.2f} is major demand.")

    # 2. Agent 2: Bookmap Tape & Orderbook Specialist
    agent_tape_statement = []
    if skew > 1.8:
        agent_tape_statement.append(f"Orderbook buying pressure is high (OFI Skew {skew:.2f}x). Buyers are aggressively absorbing limit sell orders.")
    elif skew < 0.6:
        agent_tape_statement.append(f"Orderbook selling pressure is dominating (OFI Skew {skew:.2f}x). Sellers are hitting bids relentlessly.")
    else:
        agent_tape_statement.append(f"Orderbook pressure is balanced ({skew:.2f}x). Waiting for directional volume burst.")

    if ask_w:
        agent_tape_statement.append(f"Resting Ask Wall at ${ask_w.get('price', 0):,.2f} ({ask_w.get('size', 0):.1f} size). Watch for absorption or rejection.")
    if bid_w:
        agent_tape_statement.append(f"Defending Bid Wall at ${bid_w.get('price', 0):,.2f} ({bid_w.get('size', 0):.1f} size). Provides immediate floor.")

    # 3. Agent 3: Derivatives & Lead-Lag Monitor
    agent_deriv_statement = []
    if top_ls > retail_ls * 1.3:
        agent_deriv_statement.append(f"Top Whales are {top_ls:.2f}x Long while Retail is {retail_ls:.2f}x. Smart money is taking the opposite side of retail crowd.")
    elif retail_ls > top_ls * 1.3:
        agent_deriv_statement.append(f"Retail is heavily net long ({retail_ls:.2f}x) while Whales are cautious ({top_ls:.2f}x). Long squeeze risk present.")
    else:
        agent_deriv_statement.append(f"Whale and retail positioning are balanced (Top: {top_ls:.2f}x, Retail: {retail_ls:.2f}x).")

    if abs(lead_basis) > 5.0:
        agent_deriv_statement.append(f"{leader} is leading the market by {lead_basis:+.2f} bps ({lead_lag.get('lead_direction', 'NEUTRAL')}).")

    # 4. Agent 4: Chief Risk & Execution Officer (Final Position Entry Verdict)
    verdict = dec.get("verdict", "STAND_BY")
    signal_tag = dec.get("signal_tag", "[⚠️ CAUTION / STAND ASIDE]")
    plain_status = dec.get("plain_status", "EVALUATING")
    rationale = dec.get("rationale", [])
    entry_plan = {}

    if verdict == "GO":
        entry_plan = {
            "side": "LONG" if "LONG" in dec.get("setup_type", "") else "SHORT",
            "entry_price": dec.get("entry_price", mid),
            "hard_stop": dec.get("hard_stop", mid * 0.998),
            "take_profit": dec.get("take_profit_front_run", mid * 1.005),
            "scratch_rule": "Exit at breakeven if not +4 ticks within 45 seconds of fill",
            "wall_pull_rule": "Exit immediately if defending wall pulls >40% size"
        }

    return {
        "symbol": coin,
        "current_price": mid,
        "signal_tag": signal_tag,
        "plain_status": plain_status,
        "verdict": verdict,
        "debate": {
            "smc_analyst": agent_smc_statement,
            "tape_specialist": agent_tape_statement,
            "deriv_monitor": agent_deriv_statement,
            "risk_officer": {
                "verdict": verdict,
                "hazards_or_catalysts": rationale,
                "entry_plan": entry_plan
            }
        }
    }

def print_debate_card(result: dict):
    coin = result["symbol"]
    px = result["current_price"]
    tag = result["signal_tag"]
    status = result["plain_status"]
    debate = result["debate"]

    print("╔══════════════════════════════════════════════════════════════════════════════╗")
    print(f"║ 🏛️  WAR ROOM DEBATE & POSITION ENTRY COUNCIL — {coin} @ ${px:,.2f}             ║")
    print("╚══════════════════════════════════════════════════════════════════════════════╝")
    print(f" FINAL STATUS: {tag} ➔ {status}")
    print("──────────────────────────────────────────────────────────────────────────────")

    print(f"\n{C_CYAN}{C_BOLD}1. 🏛️ HTF MARKET STRUCTURE & SMC ANALYST:{C_RESET}")
    for line in debate["smc_analyst"]:
        print(f"   • {line}")

    print(f"\n{C_GREEN}{C_BOLD}2. 🧱 BOOKMAP TAPE & ORDERBOOK SPECIALIST:{C_RESET}")
    for line in debate["tape_specialist"]:
        print(f"   • {line}")

    print(f"\n{C_YELLOW}{C_BOLD}3. 🌐 DERIVATIVES & LEAD-LAG MONITOR:{C_RESET}")
    for line in debate["deriv_monitor"]:
        print(f"   • {line}")

    print(f"\n{C_MAGENTA}{C_BOLD}4. 🛡️ CHIEF RISK & EXECUTION OFFICER VERDICT:{C_RESET}")
    ro = debate["risk_officer"]
    print(f"   • Council Decision: {C_BOLD}{ro['verdict']}{C_RESET}")
    for r in ro["hazards_or_catalysts"]:
        print(f"   • {r}")

    if ro.get("entry_plan"):
        ep = ro["entry_plan"]
        print(f"\n{C_GREEN}{C_BOLD}🚀 EXACT POSITION ENTRY SPECIFICATIONS:{C_RESET}")
        print(f"   • ACTION:        {ep['side']}")
        print(f"   • LIMIT ENTRY:   ${ep['entry_price']:,.2f} (Front-running defending wall)")
        print(f"   • HARD STOP:     ${ep['hard_stop']:,.2f} (Behind defending wall)")
        print(f"   • TAKE PROFIT:   ${ep['take_profit']:,.2f} (Front-running opposing wall)")
        print(f"   • 45s SCRATCH:   {ep['scratch_rule']}")
        print(f"   • WALL-PULL:     {ep['wall_pull_rule']}")
    else:
        print(f"\n{C_YELLOW}⚠️ NO ACTIVE ENTRY AUTHORIZED RIGHT NOW (Awaiting Wall Cleanout or Absorption Retest){C_RESET}")

    print("\n──────────────────────────────────────────────────────────────────────────────")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="War Room Debate & Position Entry Chat Engine")
    parser.add_argument("--symbol", type=str, default="BTC", help="Symbol to debate")
    args = parser.parse_args()

    res = run_war_room_debate(args.symbol)
    print_debate_card(res)
