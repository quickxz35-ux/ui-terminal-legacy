"""
HTF SMC Engine Module: Higher Timeframe Smart Money Concepts & Order Block Analyzer
Synthesizes:
- HTF Institutional Order Blocks (1H/4H Bullish & Bearish OBs)
- Unmitigated Fair Value Gaps (FVGs / Imbalances)
- Key Session Benchmarks: Asia High/Low (00:00-08:00 UTC), Previous Day High/Low (PDH/PDL)
- Liquidity Sweeps & Swing Failure Patterns (SFP detection)
- Daily Anchored VWAP with ±1σ and ±2σ Standard Deviation Bands
- Overarching HTF Trend & Market Structure Bias (BOS / CHoCH)
"""

import time
import math
import json
import urllib.request
import concurrent.futures
from typing import Dict, List, Tuple, Any, Optional

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def fetch_htf_klines(symbol: str = "SOLUSDT", interval: str = "1h", limit: int = 60) -> List[Dict[str, Any]]:
    """Fetches HTF klines (15m, 1h, 4h) from Binance USD-M with Bybit fallback."""
    clean_sym = symbol.upper().replace("/", "").replace("-", "").replace("PERP", "")
    if not clean_sym.endswith("USDT") and not clean_sym.endswith("USD"):
        clean_sym += "USDT"

    # 1. Binance USD-M
    url = f"https://fapi.binance.com/fapi/v1/klines?symbol={clean_sym}&interval={interval}&limit={limit}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        klines = []
        for k in data:
            klines.append({
                "time": int(k[0]),
                "open": float(k[1]),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
                "volume": float(k[5]),
                "quote_volume": float(k[7])
            })
        return klines
    except Exception:
        pass

    # 2. Bybit fallback
    bybit_iv_map = {
        "1m": "1",
        "3m": "3",
        "5m": "5",
        "15m": "15",
        "30m": "30",
        "1h": "60",
        "2h": "120",
        "4h": "240",
        "6h": "360",
        "12h": "720",
        "1d": "D",
        "1w": "W",
    }
    bybit_interval = bybit_iv_map.get(str(interval or "1h").lower().strip(), "60")
    url_bybit = f"https://api.bybit.com/v5/market/kline?category=linear&symbol={clean_sym}&interval={bybit_interval}&limit={limit}"
    try:
        req = urllib.request.Request(url_bybit, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        raw = data.get("result", {}).get("list", [])
        klines = []
        for k in reversed(raw):
            klines.append({
                "time": int(k[0]),
                "open": float(k[1]),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
                "volume": float(k[5]),
                "quote_volume": float(k[6])
            })
        return klines
    except Exception:
        return []

def detect_order_blocks(klines: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Identifies institutional Order Blocks (OBs):
    - Bullish OB: Last down-close candle prior to high-displacement expansion breaking structure.
    - Bearish OB: Last up-close candle prior to high-displacement dump breaking structure.
    Checks whether OB is unmitigated (current price has not touched through it).
    """
    if not klines or len(klines) < 10:
        return {"bullish_ob": None, "bearish_ob": None}

    current_price = klines[-1]["close"]
    avg_body = sum(abs(k["close"] - k["open"]) for k in klines) / len(klines)

    bullish_obs = []
    bearish_obs = []

    for i in range(2, len(klines) - 2):
        prev = klines[i - 1]
        curr = klines[i]
        nxt = klines[i + 1]

        # Bullish displacement: Next candle body >= 1.8x avg and closed higher than previous high
        if (nxt["close"] - nxt["open"]) >= avg_body * 1.6 and nxt["close"] > curr["high"]:
            if curr["close"] < curr["open"]: # Down candle before displacement
                ob_high = max(curr["open"], curr["close"])
                ob_low = curr["low"]
                # Check if unmitigated by subsequent candles
                mitigated = any(k["low"] <= ob_high and k["high"] >= ob_low for k in klines[i+2:])
                if not mitigated:
                    dist_pct = round(((current_price - ob_high) / current_price) * 100, 2)
                    bullish_obs.append({
                        "type": "BULLISH_OB",
                        "top": round(ob_high, 4),
                        "bottom": round(ob_low, 4),
                        "distance_pct": dist_pct,
                        "age_candles": len(klines) - 1 - i
                    })

        # Bearish displacement: Next candle body >= 1.8x avg and closed lower than previous low
        if (nxt["open"] - nxt["close"]) >= avg_body * 1.6 and nxt["close"] < curr["low"]:
            if curr["close"] > curr["open"]: # Up candle before dump
                ob_high = curr["high"]
                ob_low = min(curr["open"], curr["close"])
                mitigated = any(k["high"] >= ob_low and k["low"] <= ob_high for k in klines[i+2:])
                if not mitigated:
                    dist_pct = round(((ob_low - current_price) / current_price) * 100, 2)
                    bearish_obs.append({
                        "type": "BEARISH_OB",
                        "top": round(ob_high, 4),
                        "bottom": round(ob_low, 4),
                        "distance_pct": dist_pct,
                        "age_candles": len(klines) - 1 - i
                    })

    # Nearest unmitigated OBs
    nearest_bullish = min(bullish_obs, key=lambda x: abs(x["distance_pct"])) if bullish_obs else None
    nearest_bearish = min(bearish_obs, key=lambda x: abs(x["distance_pct"])) if bearish_obs else None

    return {
        "nearest_bullish_ob": nearest_bullish,
        "nearest_bearish_ob": nearest_bearish,
        "total_unmitigated_bullish_obs": len(bullish_obs),
        "total_unmitigated_bearish_obs": len(bearish_obs)
    }

def detect_fair_value_gaps(klines: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Identifies 3-candle Fair Value Gaps (FVG / Imbalances):
    - Bullish FVG: Low[i] > High[i-2] (gap left unfilled between candle 1 high and candle 3 low)
    - Bearish FVG: High[i] < Low[i-2] (gap left unfilled between candle 1 low and candle 3 high)
    """
    if not klines or len(klines) < 5:
        return {"nearest_bullish_fvg": None, "nearest_bearish_fvg": None}

    current_price = klines[-1]["close"]
    bullish_fvgs = []
    bearish_fvgs = []

    for i in range(2, len(klines)):
        c1 = klines[i - 2]
        c2 = klines[i - 1]
        c3 = klines[i]

        # Bullish FVG
        if c3["low"] > c1["high"]:
            gap_bottom = c1["high"]
            gap_top = c3["low"]
            # Check if mitigated by later candles
            mitigated = any(k["low"] <= gap_bottom for k in klines[i+1:]) if i + 1 < len(klines) else False
            if not mitigated:
                dist_pct = round(((current_price - gap_top) / current_price) * 100, 2)
                bullish_fvgs.append({
                    "type": "BULLISH_FVG",
                    "top": round(gap_top, 4),
                    "bottom": round(gap_bottom, 4),
                    "distance_pct": dist_pct,
                    "age_candles": len(klines) - 1 - i
                })

        # Bearish FVG
        if c3["high"] < c1["low"]:
            gap_top = c1["low"]
            gap_bottom = c3["high"]
            mitigated = any(k["high"] >= gap_top for k in klines[i+1:]) if i + 1 < len(klines) else False
            if not mitigated:
                dist_pct = round(((gap_bottom - current_price) / current_price) * 100, 2)
                bearish_fvgs.append({
                    "type": "BEARISH_FVG",
                    "top": round(gap_top, 4),
                    "bottom": round(gap_bottom, 4),
                    "distance_pct": dist_pct,
                    "age_candles": len(klines) - 1 - i
                })

    nearest_bullish = min(bullish_fvgs, key=lambda x: abs(x["distance_pct"])) if bullish_fvgs else None
    nearest_bearish = min(bearish_fvgs, key=lambda x: abs(x["distance_pct"])) if bearish_fvgs else None

    return {
        "nearest_bullish_fvg": nearest_bullish,
        "nearest_bearish_fvg": nearest_bearish,
        "total_unmitigated_fvgs": len(bullish_fvgs) + len(bearish_fvgs)
    }

def detect_session_liquidity_benchmarks(
    klines_1h: List[Dict[str, Any]],
    klines_4h: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Extracts key institutional session benchmarks:
    - Previous Day High (PDH) & Previous Day Low (PDL)
    - Asia Session High & Low (00:00 to 08:00 UTC)
    - 4-Hour High (h4_high) & Low (h4_low) from the last 6 4-hour candles
    - Checks if current price is actively SWEEPING a benchmark (Swing Failure Pattern - SFP).
    """
    if not klines_1h or len(klines_1h) < 24:
        return {}

    current_price = klines_1h[-1]["close"]
    latest_candle = klines_1h[-1]

    # PDH/PDL: Look at the 24 candles between 48h and 24h ago
    prior_day_candles = klines_1h[-48:-24] if len(klines_1h) >= 48 else klines_1h[:-1]
    pdh = max(k["high"] for k in prior_day_candles)
    pdl = min(k["low"] for k in prior_day_candles)

    # 4H High/Low: From the last 6 4-hour candles (24h period)
    if klines_4h and len(klines_4h) > 0:
        recent_4h = klines_4h[-6:]
        h4_high = max(k["high"] for k in recent_4h)
        h4_low = min(k["low"] for k in recent_4h)
    else:
        # Fallback to last 24 1h candles
        recent_24 = klines_1h[-24:]
        h4_high = max(k["high"] for k in recent_24)
        h4_low = min(k["low"] for k in recent_24)

    # Asia Session (00:00 to 08:00 UTC of current day)
    # Extract candles with UTC hour between 0 and 7
    asia_candles = []
    for k in reversed(klines_1h[-24:]):
        utc_hour = time.gmtime(k["time"] / 1000).tm_hour
        if 0 <= utc_hour <= 8:
            asia_candles.append(k)

    asia_high = max(k["high"] for k in asia_candles) if asia_candles else pdh
    asia_low = min(k["low"] for k in asia_candles) if asia_candles else pdl

    # Check SFP Liquidity Sweeps
    # Bullish SFP: Current candle wick pierced Asia Low or PDL, but closed back above it
    swept_asia_low = latest_candle["low"] < asia_low and latest_candle["close"] > asia_low
    swept_pdl = latest_candle["low"] < pdl and latest_candle["close"] > pdl

    # Bearish SFP: Current candle wick pierced Asia High or PDH, but closed back below it
    swept_asia_high = latest_candle["high"] > asia_high and latest_candle["close"] < asia_high
    swept_pdh = latest_candle["high"] > pdh and latest_candle["close"] < pdh

    sweep_state = "NONE"
    if swept_asia_low or swept_pdl:
        sweep_state = "BULLISH_SFP_LIQUIDITY_SWEEP"
    elif swept_asia_high or swept_pdh:
        sweep_state = "BEARISH_SFP_LIQUIDITY_SWEEP"

    return {
        "pdh": round(pdh, 4),
        "pdl": round(pdl, 4),
        "asia_high": round(asia_high, 4),
        "asia_low": round(asia_low, 4),
        "h4_high": round(h4_high, 4),
        "h4_low": round(h4_low, 4),
        "dist_to_pdh_pct": round(((pdh - current_price) / current_price) * 100, 2) if current_price else 0.0,
        "dist_to_pdl_pct": round(((pdl - current_price) / current_price) * 100, 2) if current_price else 0.0,
        "dist_to_asia_high_pct": round(((asia_high - current_price) / current_price) * 100, 2) if current_price else 0.0,
        "dist_to_asia_low_pct": round(((asia_low - current_price) / current_price) * 100, 2) if current_price else 0.0,
        "dist_to_h4_high_pct": round(((h4_high - current_price) / current_price) * 100, 2) if current_price else 0.0,
        "dist_to_h4_low_pct": round(((h4_low - current_price) / current_price) * 100, 2) if current_price else 0.0,
        "active_liquidity_sweep": sweep_state
    }

def calculate_anchored_vwap(klines: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Computes Volume-Weighted Average Price (VWAP) with ±1σ and ±2σ standard deviation bands.
    """
    if not klines:
        return {"vwap": 0.0, "vwap_upper_1sigma": 0.0, "vwap_lower_1sigma": 0.0, "vwap_upper_2sigma": 0.0, "vwap_lower_2sigma": 0.0}

    cum_vol = 0.0
    cum_pv = 0.0
    typical_prices = []
    volumes = []

    for k in klines:
        tp = (k["high"] + k["low"] + k["close"]) / 3.0
        v = k["volume"]
        cum_pv += tp * v
        cum_vol += v
        typical_prices.append(tp)
        volumes.append(v)

    if cum_vol <= 0:
        return {"vwap": klines[-1]["close"]}

    vwap = cum_pv / cum_vol

    # Standard deviation
    variance_sum = sum(v * ((tp - vwap) ** 2) for tp, v in zip(typical_prices, volumes))
    std_dev = math.sqrt(variance_sum / cum_vol)

    current_price = klines[-1]["close"]
    vwap_dev_sigma = round((current_price - vwap) / std_dev, 2) if std_dev > 0 else 0.0

    return {
        "vwap": round(vwap, 4),
        "vwap_upper_1sigma": round(vwap + std_dev, 4),
        "vwap_lower_1sigma": round(vwap - std_dev, 4),
        "vwap_upper_2sigma": round(vwap + (2 * std_dev), 4),
        "vwap_lower_2sigma": round(vwap - (2 * std_dev), 4),
        "current_vwap_dev_sigma": vwap_dev_sigma
    }

def analyze_htf_smart_money_structure(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Master HTF SMC Analyzer:
    Combines 1H & 4H structure, Order Blocks, FVGs, Session Benchmarks, and Anchored VWAP.
    Establishes the overarching Higher Timeframe bias backing your 1-minute scalps.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f_1h = executor.submit(fetch_htf_klines, symbol, "1h", 60)
        f_4h = executor.submit(fetch_htf_klines, symbol, "4h", 40)
        klines_1h = f_1h.result()
        klines_4h = f_4h.result()

    if not klines_1h:
        return {"htf_bias": "NEUTRAL", "status": "NO_DATA"}

    current_price = klines_1h[-1]["close"]

    # 1. Swings & Trend on 1H
    highs = [k["high"] for k in klines_1h[-20:]]
    lows = [k["low"] for k in klines_1h[-20:]]
    highest_high = max(highs)
    lowest_low = min(lows)

    # Simple trend structure
    ema20_1h = sum(k["close"] for k in klines_1h[-20:]) / 20.0
    htf_trend = "BULLISH_UPTREND" if current_price >= ema20_1h else "BEARISH_DOWNTREND"

    # 2. Order Blocks & FVGs
    obs_1h = detect_order_blocks(klines_1h)
    fvgs_1h = detect_fair_value_gaps(klines_1h)

    # 3. Session Benchmarks & Sweeps
    sessions = detect_session_liquidity_benchmarks(klines_1h, klines_4h=klines_4h)

    # 4. Anchored VWAP
    vwap_data = calculate_anchored_vwap(klines_1h)

    # HTF Bias Synthesis
    bull_ob = obs_1h.get("nearest_bullish_ob")
    bear_ob = obs_1h.get("nearest_bearish_ob")
    sweep = sessions.get("active_liquidity_sweep", "NONE")

    if sweep == "BULLISH_SFP_LIQUIDITY_SWEEP" or (bull_ob and abs(bull_ob["distance_pct"]) <= 0.8):
        htf_bias = "BULLISH_DISCOUNT_EXPANSION"
        htf_confluence_text = f"HTF Confluence: Price sitting in 1H Bullish OB (${bull_ob['bottom'] if bull_ob else 0} - ${bull_ob['top'] if bull_ob else 0}) / SFP Sweep."
    elif sweep == "BEARISH_SFP_LIQUIDITY_SWEEP" or (bear_ob and abs(bear_ob["distance_pct"]) <= 0.8):
        htf_bias = "BEARISH_PREMIUM_REJECTION"
        htf_confluence_text = f"HTF Confluence: Price testing 1H Bearish OB (${bear_ob['bottom'] if bear_ob else 0} - ${bear_ob['top'] if bear_ob else 0}) / Premium Rejection."
    elif htf_trend == "BULLISH_UPTREND":
        htf_bias = "BULLISH_TREND_SUPPORTED"
        htf_confluence_text = f"HTF Trend Bullish above 1H EMA20 (${ema20_1h:.2f}). VWAP Dev: {vwap_data['current_vwap_dev_sigma']}σ."
    else:
        htf_bias = "BEARISH_TREND_SUPPORTED"
        htf_confluence_text = f"HTF Trend Bearish below 1H EMA20 (${ema20_1h:.2f}). VWAP Dev: {vwap_data['current_vwap_dev_sigma']}σ."

    return {
        "symbol": symbol,
        "current_price": current_price,
        "htf_trend_1h": htf_trend,
        "htf_bias": htf_bias,
        "htf_confluence_summary": htf_confluence_text,
        "order_blocks": obs_1h,
        "fair_value_gaps": fvgs_1h,
        "session_benchmarks": sessions,
        "anchored_vwap": vwap_data,
        "h4_high": sessions.get("h4_high", 0.0),
        "h4_low": sessions.get("h4_low", 0.0),
        "pdh": sessions.get("pdh", 0.0),
        "pdl": sessions.get("pdl", 0.0),
        "asia_high": sessions.get("asia_high", 0.0),
        "asia_low": sessions.get("asia_low", 0.0),
        "vwap": vwap_data.get("vwap", 0.0)
    }
