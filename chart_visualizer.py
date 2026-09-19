"""
Chart Visualizer & TradingView Level Projector
==============================================
Generates high-definition candlestick chart images with:
1. HTF Bullish & Bearish Order Blocks (OB)
2. Fair Value Gaps (FVG)
3. Asia Session High / Low (00:00 - 08:00 UTC)
4. Previous Day High & Low (PDH / PDL)
5. Bookmap Resting Liquidity Walls (L2 Depth)
6. Anchored VWAP with ±1σ Bands
7. Pine Script v5 auto-generator for TradingView 1-click import.
"""

import sys
import os
import math
import time
from datetime import datetime, timezone
import matplotlib
matplotlib.use('Agg')  # Headless rendering
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# Add parent directory to path to import engine modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.data_fetcher import fetch_bybit_depth, fetch_hyperliquid_depth
from engine.htf_smc_engine import (
    fetch_htf_klines,
    detect_order_blocks,
    detect_fair_value_gaps,
    detect_session_liquidity_benchmarks,
    calculate_anchored_vwap
)

def generate_pine_script(symbol: str, benchmarks: dict, obs: dict, fvgs: dict, walls: dict) -> str:
    """Generates Pine Script v5 code to project exact levels onto user's TradingView chart."""
    asia_h = benchmarks.get("asia_high")
    asia_l = benchmarks.get("asia_low")
    pdh = benchmarks.get("pdh")
    pdl = benchmarks.get("pdl")

    bull_ob = obs.get("nearest_bullish_ob")
    bear_ob = obs.get("nearest_bearish_ob")
    bull_fvg = fvgs.get("nearest_bullish_fvg")
    bear_fvg = fvgs.get("nearest_bearish_fvg")

    bid_wall = walls.get("bid_wall")
    ask_wall = walls.get("ask_wall")

    pine = f"""//@version=5
indicator("Bookmap & SMC Engine Key Levels [{symbol}]", overlay=true)

// --- Color Palette ---
color_asia = color.new(#00bcd4, 0)
color_pdh_pdl = color.new(#ffeb3b, 0)
color_bull_ob = color.new(#089981, 75)
color_bear_ob = color.new(#f23645, 75)
color_fvg = color.new(#9c27b0, 80)
color_bid_wall = color.new(#00e676, 20)
color_ask_wall = color.new(#ff1744, 20)

// --- Asia Session High / Low ---
"""
    if asia_h and asia_l:
        pine += f"""var line asia_h = line.new(bar_index - 40, {asia_h}, bar_index + 15, {asia_h}, color=color_asia, style=line.style_dotted, width=2)
var line asia_l = line.new(bar_index - 40, {asia_l}, bar_index + 15, {asia_l}, color=color_asia, style=line.style_dotted, width=2)
line.set_x2(asia_h, bar_index + 15)
line.set_x2(asia_l, bar_index + 15)
label.new(bar_index + 15, {asia_h}, "Asia High: {asia_h}", color=color.new(color.black, 100), textcolor=color_asia, style=label.style_label_left)
label.new(bar_index + 15, {asia_l}, "Asia Low: {asia_l}", color=color.new(color.black, 100), textcolor=color_asia, style=label.style_label_left)
"""
    if pdh and pdl:
        pine += f"""
// --- Previous Day High / Low ---
var line pdh_line = line.new(bar_index - 40, {pdh}, bar_index + 15, {pdh}, color=color_pdh_pdl, style=line.style_dashed, width=2)
var line pdl_line = line.new(bar_index - 40, {pdl}, bar_index + 15, {pdl}, color=color_pdh_pdl, style=line.style_dashed, width=2)
line.set_x2(pdh_line, bar_index + 15)
line.set_x2(pdl_line, bar_index + 15)
label.new(bar_index + 15, {pdh}, "PDH: {pdh}", color=color.new(color.black, 100), textcolor=color_pdh_pdl, style=label.style_label_left)
label.new(bar_index + 15, {pdl}, "PDL: {pdl}", color=color.new(color.black, 100), textcolor=color_pdh_pdl, style=label.style_label_left)
"""
    if bull_ob:
        pine += f"""
// --- Institutional Bullish Order Block ---
var box b_ob = box.new(bar_index - 30, {bull_ob['top']}, bar_index + 15, {bull_ob['bottom']}, bgcolor=color_bull_ob, border_color=color.green)
box.set_right(b_ob, bar_index + 15)
label.new(bar_index + 15, {bull_ob['top']}, "Bullish OB [{bull_ob['bottom']:.2f} - {bull_ob['top']:.2f}]", color=color.new(color.black, 100), textcolor=color.green, style=label.style_label_left)
"""
    if bear_ob:
        pine += f"""
// --- Institutional Bearish Order Block ---
var box s_ob = box.new(bar_index - 30, {bear_ob['top']}, bar_index + 15, {bear_ob['bottom']}, bgcolor=color_bear_ob, border_color=color.red)
box.set_right(s_ob, bar_index + 15)
label.new(bar_index + 15, {bear_ob['bottom']}, "Bearish OB [{bear_ob['bottom']:.2f} - {bear_ob['top']:.2f}]", color=color.new(color.black, 100), textcolor=color.red, style=label.style_label_left)
"""
    if bull_fvg:
        pine += f"""
// --- Bullish Fair Value Gap ---
var box b_fvg = box.new(bar_index - 25, {bull_fvg['top']}, bar_index + 15, {bull_fvg['bottom']}, bgcolor=color_fvg, border_color=color.purple)
box.set_right(b_fvg, bar_index + 15)
label.new(bar_index + 15, {bull_fvg['top']}, "Bullish FVG [{bull_fvg['bottom']:.2f} - {bull_fvg['top']:.2f}]", color=color.new(color.black, 100), textcolor=color.purple, style=label.style_label_left)
"""
    if bear_fvg:
        pine += f"""
// --- Bearish Fair Value Gap ---
var box s_fvg = box.new(bar_index - 25, {bear_fvg['top']}, bar_index + 15, {bear_fvg['bottom']}, bgcolor=color_fvg, border_color=color.purple)
box.set_right(s_fvg, bar_index + 15)
label.new(bar_index + 15, {bear_fvg['bottom']}, "Bearish FVG [{bear_fvg['bottom']:.2f} - {bear_fvg['top']:.2f}]", color=color.new(color.black, 100), textcolor=color.purple, style=label.style_label_left)
"""
    if bid_wall:
        pine += f"""
// --- Bookmap Resting Bid Wall ---
var line bid_w = line.new(bar_index - 20, {bid_wall['price']}, bar_index + 15, {bid_wall['price']}, color=color_bid_wall, style=line.style_solid, width=3)
line.set_x2(bid_w, bar_index + 15)
label.new(bar_index + 15, {bid_wall['price']}, "BID WALL ({bid_wall['size']:.1f} qty @ {bid_wall['price']:.2f})", color=color.new(color.black, 100), textcolor=color_bid_wall, style=label.style_label_left)
"""
    if ask_wall:
        pine += f"""
// --- Bookmap Resting Ask Wall ---
var line ask_w = line.new(bar_index - 20, {ask_wall['price']}, bar_index + 15, {ask_wall['price']}, color=color_ask_wall, style=line.style_solid, width=3)
line.set_x2(ask_w, bar_index + 15)
label.new(bar_index + 15, {ask_wall['price']}, "ASK WALL ({ask_wall['size']:.1f} qty @ {ask_wall['price']:.2f})", color=color.new(color.black, 100), textcolor=color_ask_wall, style=label.style_label_left)
"""
    return pine


def render_chart_image(symbol: str = "BTCUSDT", interval: str = "1h", output_path: str = None) -> tuple:
    """Fetches real market data, computes SMC & Orderbook levels, and renders a visual chart image."""
    print(f"Fetching {interval} data for {symbol}...")
    candles = fetch_htf_klines(symbol, interval=interval, limit=80)
    if not candles:
        raise ValueError(f"Failed to fetch {interval} klines for {symbol}")

    # Fetch 1h klines for session benchmarks (Asia & PDH/PDL)
    candles_1h = fetch_htf_klines(symbol, interval="1h", limit=60)
    benchmarks = detect_session_liquidity_benchmarks(candles_1h)

    # Order Blocks & FVGs
    obs = detect_order_blocks(candles)
    fvgs = detect_fair_value_gaps(candles)

    # Anchored VWAP
    vwap_data = calculate_anchored_vwap(candles)

    # L2 Orderbook Depth for Resting Walls (Bybit / Hyperliquid)
    bids, asks, _ = fetch_bybit_depth(symbol, limit=50)
    bid_wall = None
    ask_wall = None
    if bids and asks:
        sorted_bids = sorted(bids, key=lambda x: x[1], reverse=True)
        sorted_asks = sorted(asks, key=lambda x: x[1], reverse=True)
        if sorted_bids:
            bid_wall = {"price": sorted_bids[0][0], "size": sorted_bids[0][1]}
        if sorted_asks:
            ask_wall = {"price": sorted_asks[0][0], "size": sorted_asks[0][1]}

    walls = {"bid_wall": bid_wall, "ask_wall": ask_wall}

    # Setup dark theme styling (TradingView Charcoal Palette)
    bg_color = "#131722"
    panel_color = "#1e222d"
    text_color = "#d1d4dc"
    bull_color = "#089981"
    bear_color = "#f23645"
    grid_color = "#2a2e39"

    fig, ax = plt.subplots(figsize=(15, 8.5), dpi=150)
    fig.patch.set_facecolor(bg_color)
    ax.set_facecolor(panel_color)

    # Candlestick plotting
    n_candles = len(candles)
    width = 0.55

    closes = [c["close"] for c in candles]
    highs = [c["high"] for c in candles]
    lows = [c["low"] for c in candles]
    current_price = closes[-1]

    # Calculate local price bounds
    local_min = min(lows)
    local_max = max(highs)
    local_span = local_max - local_min

    # For LTF (1m, 5m, 15m), only plot levels within realistic proximity (e.g. ±1.8% or 2x local span)
    is_ltf = interval in ["1m", "3m", "5m", "15m"]
    max_dist_pct = 2.0 if is_ltf else 15.0

    labels_to_draw = []

    for i, c in enumerate(candles):
        color = bull_color if c["close"] >= c["open"] else bear_color
        # Upper & lower wicks
        ax.vlines(i, c["low"], c["high"], color=color, linewidth=1.2, zorder=2)
        # Candle Body
        body_bottom = min(c["open"], c["close"])
        body_height = max(abs(c["close"] - c["open"]), (c["high"] - c["low"]) * 0.02)
        rect = patches.Rectangle((i - width/2, body_bottom), width, body_height, facecolor=color, edgecolor=color, zorder=3)
        ax.add_patch(rect)

    # Overlay Anchored VWAP
    if vwap_data.get("vwap"):
        vwap_val = vwap_data["vwap"]
        up1 = vwap_data.get("vwap_upper_1sigma", vwap_val)
        lo1 = vwap_data.get("vwap_lower_1sigma", vwap_val)
        if abs((vwap_val - current_price) / current_price) * 100 <= max_dist_pct:
            ax.axhline(vwap_val, color="#ff9800", linestyle="-", linewidth=1.5, alpha=0.85, zorder=4)
            labels_to_draw.append((vwap_val, f"VWAP: {vwap_val:,.2f}", "#ff9800"))
            ax.axhline(up1, color="#ffb74d", linestyle=":", linewidth=1.0, alpha=0.5, zorder=4)
            ax.axhline(lo1, color="#ffb74d", linestyle=":", linewidth=1.0, alpha=0.5, zorder=4)

    # Plot Asia Session High / Low
    if benchmarks.get("asia_high") and benchmarks.get("asia_low"):
        ah = benchmarks["asia_high"]
        al = benchmarks["asia_low"]
        if abs((ah - current_price) / current_price) * 100 <= max_dist_pct:
            ax.axhline(ah, color="#00bcd4", linestyle="--", linewidth=1.4, alpha=0.85, zorder=4)
            labels_to_draw.append((ah, f"Asia High: {ah:,.2f}", "#00bcd4"))
        if abs((al - current_price) / current_price) * 100 <= max_dist_pct:
            ax.axhline(al, color="#00bcd4", linestyle="--", linewidth=1.4, alpha=0.85, zorder=4)
            labels_to_draw.append((al, f"Asia Low: {al:,.2f}", "#00bcd4"))

    # Plot PDH / PDL
    if benchmarks.get("pdh") and benchmarks.get("pdl"):
        pdh = benchmarks["pdh"]
        pdl = benchmarks["pdl"]
        if abs((pdh - current_price) / current_price) * 100 <= max_dist_pct:
            ax.axhline(pdh, color="#ffeb3b", linestyle="-.", linewidth=1.4, alpha=0.85, zorder=4)
            labels_to_draw.append((pdh, f"PDH: {pdh:,.2f}", "#ffeb3b"))
        if abs((pdl - current_price) / current_price) * 100 <= max_dist_pct:
            ax.axhline(pdl, color="#ffeb3b", linestyle="-.", linewidth=1.4, alpha=0.85, zorder=4)
            labels_to_draw.append((pdl, f"PDL: {pdl:,.2f}", "#ffeb3b"))

    # Plot Order Blocks
    bull_ob = obs.get("nearest_bullish_ob")
    if bull_ob:
        y_bot = bull_ob["bottom"]
        y_top = bull_ob["top"]
        if abs((y_bot - current_price) / current_price) * 100 <= max_dist_pct:
            rect = patches.Rectangle((n_candles - 25, y_bot), 25 + 14, y_top - y_bot,
                                     facecolor=bull_color, alpha=0.25, edgecolor=bull_color, linewidth=1.2, zorder=1)
            ax.add_patch(rect)
            labels_to_draw.append(((y_top + y_bot)/2, f"Bullish OB [{y_bot:,.2f} - {y_top:,.2f}]", bull_color))

    bear_ob = obs.get("nearest_bearish_ob")
    if bear_ob:
        y_bot = bear_ob["bottom"]
        y_top = bear_ob["top"]
        if abs((y_top - current_price) / current_price) * 100 <= max_dist_pct:
            rect = patches.Rectangle((n_candles - 25, y_bot), 25 + 14, y_top - y_bot,
                                     facecolor=bear_color, alpha=0.25, edgecolor=bear_color, linewidth=1.2, zorder=1)
            ax.add_patch(rect)
            labels_to_draw.append(((y_top + y_bot)/2, f"Bearish OB [{y_bot:,.2f} - {y_top:,.2f}]", bear_color))

    # Plot Resting Orderbook Walls
    if bid_wall:
        bw_px = bid_wall["price"]
        if abs((bw_px - current_price) / current_price) * 100 <= max_dist_pct:
            ax.axhline(bw_px, color="#00e676", linewidth=2.2, linestyle="-", alpha=0.9, zorder=4)
            labels_to_draw.append((bw_px, f"BID WALL ({bid_wall['size']:.1f} @ {bw_px:,.2f})", "#00e676"))

    if ask_wall:
        aw_px = ask_wall["price"]
        if abs((aw_px - current_price) / current_price) * 100 <= max_dist_pct:
            ax.axhline(aw_px, color="#ff1744", linewidth=2.2, linestyle="-", alpha=0.9, zorder=4)
            labels_to_draw.append((aw_px, f"ASK WALL ({ask_wall['size']:.1f} @ {aw_px:,.2f})", "#ff1744"))

    # Anti-collision label rendering
    labels_to_draw.sort(key=lambda x: x[0])  # Sort by price
    min_separation = (local_span * 0.035) if is_ltf else (local_span * 0.025)

    adjusted_labels = []
    last_y = -999999.0
    for price, text, color in labels_to_draw:
        y_pos = max(price, last_y + min_separation)
        adjusted_labels.append((y_pos, text, color))
        last_y = y_pos

    for y_pos, text, color in adjusted_labels:
        ax.text(n_candles, y_pos, f"  {text}", color=color, va="center", fontsize=8.5, fontweight="bold", zorder=6)

    # Smart Y-Limit scaling
    visible_prices = [p for p, _, _ in labels_to_draw] + lows + highs
    y_min = min(visible_prices) * 0.998
    y_max = max(visible_prices) * 1.002

    ax.set_ylim(y_min, y_max)
    ax.set_xlim(-1, n_candles + 24)
    ax.grid(True, color=grid_color, linestyle=":", alpha=0.6)

    # Axis colors
    ax.tick_params(colors=text_color, labelsize=9)
    for spine in ax.spines.values():
        spine.set_color(grid_color)

    # Header & Macro Info Box
    title = f"{symbol} • {interval.upper()} Smart Money & Orderflow Liquidity Levels\nCurrent Price: {current_price:,.2f}"
    plt.title(title, color="#ffffff", fontsize=12, fontweight="bold", pad=12, loc="left")

    # If LTF, add a neat subtitle with distant HTF anchors
    if is_ltf and benchmarks.get("pdh") and benchmarks.get("pdl"):
        pdh_dist = benchmarks.get("dist_to_pdh_pct", 0)
        pdl_dist = benchmarks.get("dist_to_pdl_pct", 0)
        htf_sub = f"HTF Anchors: PDH {benchmarks['pdh']:,.2f} ({pdh_dist:+.1f}%) | PDL {benchmarks['pdl']:,.2f} ({pdl_dist:+.1f}%) | Asia High {benchmarks.get('asia_high', 0):,.2f} | Asia Low {benchmarks.get('asia_low', 0):,.2f}"
        ax.text(0, y_max * 0.999, htf_sub, color="#90caf9", fontsize=8, va="top", ha="left",
                bbox=dict(boxstyle="round,pad=0.3", facecolor="#1e222d", edgecolor="#37474f", alpha=0.9))

    plt.subplots_adjust(left=0.06, right=0.88, top=0.93, bottom=0.07)

    if not output_path:
        artifact_dir = r"C:\Users\gssjr\.gemini\antigravity\brain\6b671f52-38a8-401c-84bb-c17fd633a886"
        output_path = os.path.join(artifact_dir, f"chart_{symbol.lower()}_{interval}.png")

    plt.savefig(output_path, facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print(f"Chart image saved successfully to: {output_path}")

    # Generate Pine Script
    pine_code = generate_pine_script(symbol, benchmarks, obs, fvgs, walls)
    pine_path = output_path.replace(".png", ".pine")
    with open(pine_path, "w", encoding="utf-8") as f:
        f.write(pine_code)
    print(f"Pine Script saved to: {pine_path}")

    return output_path, pine_path, {
        "benchmarks": benchmarks,
        "obs": obs,
        "fvgs": fvgs,
        "walls": walls,
        "current_price": current_price
    }

if __name__ == "__main__":
    sym = sys.argv[1] if len(sys.argv) > 1 else "BTCUSDT"
    tf = sys.argv[2] if len(sys.argv) > 2 else "1h"
    img_path, pine_path, data = render_chart_image(sym, tf)
    print(f"COMPLETED: Image at {img_path}")
    print(f"COMPLETED: Pine script at {pine_path}")
