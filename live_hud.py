"""
Option A: Live Desktop Terminal HUD
===================================
Real-Time Orderbook, Tape, and Scalping Cockpit designed to snap beside Bookmap.
Features:
- ANSI Color Telemetry with 1.5-Second Auto-Refresh
- 3-Way Exchange Matrix (Binance, Bybit, Hyperliquid) & Lead-Lag Basis Spread (bps)
- Standardized Signal Tags ([🟢 BULLISH / LONG], [🔴 BEARISH / SHORT], [⚠️ CAUTION / WARNING])
- Plain-English Status Telemetry (e.g. 'REAL BUYERS HOLDING', 'WALL BREAK HAZARD', 'BURST RHYTHM')
- 1-Minute Scalp Matrix (1m Buy/Sell vol, RVOL, 1m Stoch, Top Trader L/S ratio vs Retail ratio)
- 1m & 5m Open Interest % Delta Co-Movement Matrix
- Resting Limit Wall Persistence Timers & Wall Pull % Alarm (>40% Emergency Exit)
- Zero-Drawdown Execution Plan, Emergency Red Alarms & Toxic Sweep Vetoes
"""

import sys
import os
import time
import argparse

# Resilient path resolution to locate the core orderflow engine
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
POSSIBLE_ENGINE_DIRS = [
    CURRENT_DIR,
    r"C:\Users\gssjr\.gemini\config\skills\crypto-trading-orderbook-orderflow-analysis-position-entry",
    os.path.join(CURRENT_DIR, "..", "crypto-trading-orderbook-orderflow-analysis-position-entry"),
]

for edir in POSSIBLE_ENGINE_DIRS:
    if os.path.exists(edir) and edir not in sys.path:
        sys.path.insert(0, edir)

try:
    from scripts.telemetry_cli import generate_telemetry
except ImportError as e:
    print(f"[ERROR] Could not import engine modules: {e}")
    sys.exit(1)

# Fix Windows console ANSI escape codes
if sys.platform == "win32":
    os.system("color")
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
    except Exception:
        pass

# ANSI Color Constants
C_RESET = "\033[0m"
C_BOLD = "\033[1m"
C_GREEN = "\033[92m"
C_RED = "\033[91m"
C_YELLOW = "\033[93m"
C_CYAN = "\033[96m"
C_BLUE = "\033[94m"
C_MAGENTA = "\033[95m"
C_BG_GREEN = "\033[42m\033[30m"
C_BG_RED = "\033[41m\033[30m"
C_BG_YELLOW = "\033[43m\033[30m"

def render_hud(data: dict, risk_enabled: bool = True):
    coin = data["symbol"]
    venue = data.get("venue", "Bybit/Hyperliquid/Binance")
    dec = data["scalp_decision"]
    metrics = data["metrics"]
    deriv = data["derivatives"]
    prof = data["auction_profile"]
    lead_lag = deriv.get("lead_lag_matrix", {})
    sentiment = deriv.get("trader_sentiment", {})
    scalp_1m = data.get("scalp_1m", {})

    verdict = dec.get("verdict", "STAND_BY")
    signal_tag = dec.get("signal_tag", "[⚠️ CAUTION / WARNING]")
    plain_status = dec.get("plain_status", "AWAITING LIQUIDITY TOUCH")
    setup = dec.get("setup_type", "AWAITING_TOUCH")

    # Badge styling based on standardized signal tags
    if "[🟢 BULLISH / LONG]" in signal_tag or verdict == "GO" and "LONG" in setup:
        badge = f"{C_BG_GREEN}  🟢 [BULLISH / LONG]  {C_RESET}"
    elif "[🔴 BEARISH / SHORT]" in signal_tag or verdict == "GO" and "SHORT" in setup:
        badge = f"{C_BG_RED}  🔴 [BEARISH / SHORT]  {C_RESET}"
    elif "EMERGENCY" in verdict or "WALL_PULL" in setup or "TOXIC_SWEEP" in setup:
        badge = f"{C_BG_RED}  🚨 [EMERGENCY RED ALARM]  {C_RESET}"
    else:
        badge = f"{C_BG_YELLOW}  ⚠️ [CAUTION / WARNING]  {C_RESET}"

    # Clear screen for crisp HUD dashboard update
    if sys.platform == "win32":
        os.system("cls")
    else:
        os.system("clear")

    print(f"╔═════════════════════════════════════════════════════════════════════════════╗")
    print(f"║ {C_BOLD}BOOKMAP INSTITUTIONAL ORDERFLOW & SCALPING COCKPIT{C_RESET}                        ║")
    print(f"║ ASSET: {C_CYAN}{C_BOLD}{coin}-PERP{C_RESET} │ VENUES: {venue}                                 ║")
    print(f"╚═════════════════════════════════════════════════════════════════════════════╝")
    print(f" {badge}  {C_BOLD}DECISION:{C_RESET} {verdict}  │  {C_BOLD}STATUS:{C_RESET} {plain_status}")
    print(f"──────────────────────────────────────────────────────────────────────────────")

    # 1. Price, Microprice, & Lead-Lag Matrix
    mid = metrics.get("mid_price", 0.0)
    mp = metrics.get("microprice", 0.0)
    spread = metrics.get("spread", 0.0)
    dev = metrics.get("microprice_divergence", 0.0)
    leader = lead_lag.get("leader_exchange", "NONE")
    max_basis = lead_lag.get("max_lead_basis_bps", 0.0)
    lead_dir = lead_lag.get("lead_direction", "NEUTRAL")

    col_lead = C_GREEN if "BULLISH" in lead_dir else (C_RED if "BEARISH" in lead_dir else C_YELLOW)
    print(f" {C_BOLD}📊 L2 PRICING & LEAD-LAG BASIS:{C_RESET}")
    print(f"   • Mid Price:      ${mid:,.2f}  │ Spread: ${spread:.2f} ({metrics.get('spread_bps', 0.0):.2f} bps)")
    print(f"   • Microprice:     ${mp:,.2f}  │ Div: {dev:+.3f} ticks ({metrics.get('microprice_regime', 'NEUTRAL')})")
    print(f"   • Venues Mid:     Binance: ${lead_lag.get('binance_mid', 0):,.2f} │ Bybit: ${lead_lag.get('bybit_mid', 0):,.2f} │ HL: ${lead_lag.get('hyperliquid_mid', 0):,.2f}")
    print(f"   • Basis Leader:   {col_lead}{leader} ({max_basis:+.2f} bps) ➔ {lead_dir}{C_RESET}")
    print(f"──────────────────────────────────────────────────────────────────────────────")

    # 2. OFI, Imbalance & Auction Profile
    ofi = metrics.get("ofi_flow", 0.0)
    skew = metrics.get("ofi_skew_ratio", 1.0)
    profile_shape = prof.get("shape", "D_SHAPED")
    poc = prof.get("poc_price", mid)

    print(f" {C_BOLD}⚡ ORDER FLOW IMBALANCE (OFI) & AUCTION PROFILE:{C_RESET}")
    print(f"   • OFI Skew Ratio: {skew:.2f}x ({metrics.get('bid_depth_top10', 0):.2f} bids vs {metrics.get('ask_depth_top10', 0):.2f} asks)")
    print(f"   • Market Regime:  {metrics.get('market_regime', 'BALANCED_CHOP')}")
    print(f"   • Profile POC:    ${poc:,.2f} ({profile_shape}) ➔ {prof.get('description', '')}")
    print(f"──────────────────────────────────────────────────────────────────────────────")

    # 3. 1-Minute Scalp Matrix & Positioning
    vol_1m = scalp_1m.get("volume_1m", 0.0)
    buy_v = scalp_1m.get("buy_volume_1m", 0.0)
    sell_v = scalp_1m.get("sell_volume_1m", 0.0)
    rvol = scalp_1m.get("rvol", 1.0)
    stoch_k = scalp_1m.get("stoch_k", 50.0)
    stoch_d = scalp_1m.get("stoch_d", 50.0)
    stoch_state = scalp_1m.get("stoch_regime", "NEUTRAL")

    col_rvol = C_GREEN if rvol >= 1.5 else (C_YELLOW if rvol >= 0.8 else C_RESET)
    col_stoch = C_GREEN if "OVERSOLD" in stoch_state else (C_RED if "OVERBOUGHT" in stoch_state else C_RESET)

    print(f" {C_BOLD}⏱️ 1-MINUTE MICROSTRUCTURE MATRIX:{C_RESET}")
    print(f"   • Volume Flow:    Total: {vol_1m:.1f} (Buy: {buy_v:.1f} │ Sell: {sell_v:.1f}) │ RVOL: {col_rvol}{rvol:.2f}x{C_RESET}")
    print(f"   • 1m Stochastic:  %K: {stoch_k:.1f}% │ %D: {stoch_d:.1f}% ➔ {col_stoch}[{stoch_state}]{C_RESET}")
    print(f"   • Top vs Retail:  Top: {sentiment.get('top_trader_long_ratio', 1.0):.2f}x vs Retail: {sentiment.get('retail_long_ratio', 1.0):.2f}x ({sentiment.get('divergence_bias', 'NEUTRAL')})")
    print(f"   • OI Co-Movement: 1m OI: {deriv.get('oi_deltas', {}).get('oi_delta_1m_pct', 0.0):+.2f}% │ 5m OI: {deriv.get('oi_deltas', {}).get('oi_delta_5m_pct', 0.0):+.2f}%")
    print(f"──────────────────────────────────────────────────────────────────────────────")

    # 4. Institutional Walls & Health
    bid_w = metrics.get("resting_bid_wall")
    ask_w = metrics.get("resting_ask_wall")

    print(f" {C_BOLD}🛡️ RESTING BOOKMAP LIQUIDITY WALLS:{C_RESET}")
    if bid_w:
        print(f"   • {C_GREEN}DEFENDING BID WALL:{C_RESET} ${bid_w['price']:,.2f} ({bid_w['size']:.1f} qty) │ Age: {bid_w.get('age_seconds', 0)}s │ Pull: {bid_w.get('pull_percentage', 0):.1f}%")
    else:
        print(f"   • {C_GREEN}DEFENDING BID WALL:{C_RESET} None Detected")

    if ask_w:
        print(f"   • {C_RED}RESISTANCE ASK WALL:{C_RESET} ${ask_w['price']:,.2f} ({ask_w['size']:.1f} qty) │ Age: {ask_w.get('age_seconds', 0)}s │ Pull: {ask_w.get('pull_percentage', 0):.1f}%")
    else:
        print(f"   • {C_RED}RESISTANCE ASK WALL:{C_RESET} None Detected")
    print(f"──────────────────────────────────────────────────────────────────────────────")

    # 5. HTF SMC & Session Benchmarks
    smc = data.get("htf_smc", {})
    benchmarks = smc.get("session_benchmarks", {})
    obs = smc.get("order_blocks", {})
    vwap_info = smc.get("anchored_vwap", {})

    print(f" {C_BOLD}🏛️ HTF SMART MONEY STRUCTURE & SESSION BENCHMARKS:{C_RESET}")
    print(f"   • Asia Session:   High: ${benchmarks.get('asia_high', 0):,.2f} │ Low: ${benchmarks.get('asia_low', 0):,.2f} (Sweep: {benchmarks.get('active_liquidity_sweep', 'NONE')})")
    print(f"   • Daily Anchors:  PDH: ${benchmarks.get('pdh', 0):,.2f} │ PDL: ${benchmarks.get('pdl', 0):,.2f} │ VWAP: ${vwap_info.get('vwap', 0):,.2f}")
    if obs.get("nearest_bullish_ob"):
        bob = obs["nearest_bullish_ob"]
        print(f"   • Bullish OB:     ${bob['bottom']:,.2f} - ${bob['top']:,.2f} ({bob['distance_pct']:+.2f}%)")
    if obs.get("nearest_bearish_ob"):
        sob = obs["nearest_bearish_ob"]
        print(f"   • Bearish OB:     ${sob['bottom']:,.2f} - ${sob['top']:,.2f} ({sob['distance_pct']:+.2f}%)")
    print(f"──────────────────────────────────────────────────────────────────────────────")

    # 6. Actionable Execution Plan
    if verdict == "GO":
        print(f" {C_BG_GREEN} 🚀 ZERO-DRAWDOWN SCALP EXECUTION PLAN: {C_RESET}")
        print(f"   • {C_BOLD}TARGET ENTRY:{C_RESET}  ${dec.get('entry_price', 0):.4f} (Shielded by institutional wall)")
        print(f"   • {C_BOLD}HARD STOP:{C_RESET}     ${dec.get('hard_stop', 0):.4f} (1-2 ticks behind wall)")
        print(f"   • {C_BOLD}FRONT-RUN TP:{C_RESET}  ${dec.get('take_profit_front_run', 0):.4f} (2 ticks ahead of opposing wall)")
        print(f"   • {C_YELLOW}{C_BOLD}45s SCRATCH:{C_RESET}   Bail immediately if no +4 ticks within 45s of fill!")
        print(f"   • {C_RED}{C_BOLD}WALL-PULL:{C_RESET}     Emergency market exit if defending wall cancels or drops >40%!")
    else:
        print(f" {C_BG_RED} ⚠️ TRADE VETO / HAZARDS: {C_RESET}")
        for r in dec.get("rationale", []):
            print(f"   • {r}")

    print(f"──────────────────────────────────────────────────────────────────────────────")
    print(f" {C_CYAN}[Ctrl+C to Exit] │ Auto-updating every 1.5s │ Pure Human Decision Support{C_RESET}")

def main():
    parser = argparse.ArgumentParser(description="Live Desktop Terminal HUD for Crypto Scalpers")
    parser.add_argument("--symbol", type=str, default="BTC", help="Coin symbol (e.g. BTC, SOL, ETH)")
    parser.add_argument("--risk-protocol", type=str, default="on", choices=["on", "off"], help="Toggle Scalping Risk Protocol")
    parser.add_argument("--refresh", type=float, default=1.5, help="Refresh interval in seconds")

    args = parser.parse_args()
    risk_enabled = (args.risk_protocol.lower() == "on")

    print(f"Starting Live HUD for {args.symbol.upper()}... Connecting to exchange feeds...")
    try:
        while True:
            telemetry = generate_telemetry(symbol=args.symbol, risk_enabled=risk_enabled)
            render_hud(telemetry, risk_enabled=risk_enabled)
            time.sleep(args.refresh)
    except KeyboardInterrupt:
        print(f"\n{C_YELLOW}HUD stopped. Goodbye!{C_RESET}")

if __name__ == "__main__":
    main()
