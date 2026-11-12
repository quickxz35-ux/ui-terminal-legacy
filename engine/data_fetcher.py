"""
Data Fetcher Module: Multi-Venue Orderbook, Tape, and Derivatives API Client
Connects to Binance USD-M, Bybit Linear, and Hyperliquid L1 without credentials.
Supports resilient multi-venue failover and multibook depth aggregation.
"""

import json
import re
import time
import urllib.request
import urllib.parse
import concurrent.futures
from typing import Dict, List, Tuple, Any, Optional

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

MULTIPLIER_MAP = {
    "PEPE": ("1000PEPE", "1000PEPEUSDT"),
    "SHIB": ("1000SHIB", "1000SHIBUSDT"),
    "BONK": ("1000BONK", "1000BONKUSDT"),
    "FLOKI": ("1000FLOKI", "1000FLOKIUSDT"),
    "SATS": ("1000SATS", "1000SATSUSDT"),
    "LUNC": ("1000LUNC", "1000LUNCUSDT"),
    "XEC": ("1000XEC", "1000XECUSDT"),
    "MOG": ("1000000MOG", "1000000MOGUSDT"),
    "BABYDOGE": ("1MBABYDOGE", "1MBABYDOGEUSDT"),
    "CHEEMS": ("1000CHEEMS", "1000CHEEMSUSDT"),
    "CAT": ("1000CAT", "1000CATUSDT"),
    "RATS": ("1000RATS", "1000RATSUSDT"),
}

def clean_symbol(symbol: str) -> Tuple[str, str]:
    """Returns (base_coin, standard_pair), e.g. ('SOL', 'SOLUSDT'), supporting futures contract multipliers."""
    raw = str(symbol or "BTC").upper().strip().replace("PERP", "")
    # Strictly strip unsafe XSS/delimiter characters (< > ' " & / \ ;) and non-alphanumeric chars
    s = re.sub(r"[^A-Z0-9]", "", raw)
    if s.endswith("USDT") and len(s) > 4:
        coin = s[:-4]
    elif s.endswith("USD") and len(s) > 3:
        coin = s[:-3]
    else:
        coin = s
    if not coin:
        coin = "BTC"
    if coin in MULTIPLIER_MAP:
        return MULTIPLIER_MAP[coin]
    return coin, f"{coin}USDT"

# -------------------------------------------------------------------------
# L2 Orderbook Depth Fetchers
# -------------------------------------------------------------------------

def fetch_bybit_depth(symbol: str = "SOLUSDT", limit: int = 50) -> Tuple[List[List[float]], List[List[float]], float]:
    """Fetches L2 orderbook from Bybit Linear Perps. Returns (bids, asks, latency_ms)."""
    _, pair = clean_symbol(symbol)
    url = f"https://api.bybit.com/v5/market/orderbook?category=linear&symbol={pair}&limit={limit}"
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latency = (time.time() - t0) * 1000
        res = data.get("result", {})
        bids = [[float(p), float(q)] for p, q in res.get("b", [])]
        asks = [[float(p), float(q)] for p, q in res.get("a", [])]
        return bids, asks, latency
    except Exception:
        return [], [], (time.time() - t0) * 1000

def fetch_hyperliquid_depth(symbol: str = "SOL") -> Tuple[List[List[float]], List[List[float]], float]:
    """Fetches L2 orderbook from Hyperliquid L1 Perps. Returns (bids, asks, latency_ms)."""
    coin, _ = clean_symbol(symbol)
    hl_coin = coin
    if hl_coin.startswith("1000"):
        cand = f"k{hl_coin[4:]}"
        if cand in ["kPEPE", "kSHIB", "kBONK"]:
            hl_coin = cand
    elif f"k{hl_coin}" in ["kPEPE", "kSHIB", "kBONK"]:
        hl_coin = f"k{hl_coin}"
    url = "https://api.hyperliquid.xyz/info"
    payload = json.dumps({"type": "l2Book", "coin": hl_coin}).encode("utf-8")
    t0 = time.time()
    try:
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", **HEADERS})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latency = (time.time() - t0) * 1000
        levels = data.get("levels", [[], []])
        bids = [[float(x["px"]), float(x["sz"])] for x in levels[0]]
        asks = [[float(x["px"]), float(x["sz"])] for x in levels[1]]
        return bids, asks, latency
    except Exception:
        return [], [], (time.time() - t0) * 1000

def fetch_binance_depth(symbol: str = "SOLUSDT", limit: int = 50) -> Tuple[List[List[float]], List[List[float]], float]:
    """Fetches L2 orderbook from Binance USD-M Futures. Returns (bids, asks, latency_ms)."""
    _, pair = clean_symbol(symbol)
    url = f"https://fapi.binance.com/fapi/v1/depth?symbol={pair}&limit={limit}"
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latency = (time.time() - t0) * 1000
        bids = [[float(p), float(q)] for p, q in data.get("bids", [])]
        asks = [[float(p), float(q)] for p, q in data.get("asks", [])]
        return bids, asks, latency
    except Exception:
        return [], [], (time.time() - t0) * 1000

def fetch_multibook_depth(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Fetches depth from Bybit, Hyperliquid, and Binance concurrently.
    Aggregates multi-venue depth into a consolidated orderbook to eliminate single-venue spoofing.
    Prioritizes Binance and multi-venue consolidation.
    """
    # Parallelize fetch across Bybit, Hyperliquid, and Binance to cut latency to sub-300ms
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        f_bybit = ex.submit(fetch_bybit_depth, symbol, 50)
        f_hl = ex.submit(fetch_hyperliquid_depth, symbol)
        f_bin = ex.submit(fetch_binance_depth, symbol, 50)
        try:
            b_bids, b_asks, b_lat = f_bybit.result(timeout=1.8)
        except Exception:
            b_bids, b_asks, b_lat = [], [], 999.0
        try:
            h_bids, h_asks, h_lat = f_hl.result(timeout=1.8)
        except Exception:
            h_bids, h_asks, h_lat = [], [], 999.0
        try:
            bin_bids, bin_asks, bin_lat = f_bin.result(timeout=1.8)
        except Exception:
            bin_bids, bin_asks, bin_lat = [], [], 999.0

    def _safe_mid_precision(bids, asks):
        if not bids or not asks:
            return 0.0
        m = (bids[0][0] + asks[0][0]) / 2.0
        if m >= 100.0:
            return round(m, 2)
        elif m >= 1.0:
            return round(m, 4)
        elif m >= 0.001:
            return round(m, 6)
        else:
            return round(m, 8)

    p_bybit = _safe_mid_precision(b_bids, b_asks)
    p_hl = _safe_mid_precision(h_bids, h_asks)
    p_binance = _safe_mid_precision(bin_bids, bin_asks)

    active_venues = []
    if bin_bids: active_venues.append("Binance")
    if b_bids: active_venues.append("Bybit")
    if h_bids: active_venues.append("Hyperliquid")

    # If multiple venues active, consolidate orderbooks
    if len(active_venues) > 1:
        ref_px = p_binance or p_bybit or p_hl or 100.0
        if ref_px > 10000:
            precision = 1
        elif ref_px > 10:
            precision = 2
        elif ref_px > 1:
            precision = 4
        elif ref_px > 0.001:
            precision = 6
        else:
            precision = 8

        bids_map = {}
        for book in (bin_bids, b_bids, h_bids):
            for p, q in book:
                pr = round(p, precision)
                bids_map[pr] = bids_map.get(pr, 0.0) + q

        asks_map = {}
        for book in (bin_asks, b_asks, h_asks):
            for p, q in book:
                pr = round(p, precision)
                asks_map[pr] = asks_map.get(pr, 0.0) + q

        cons_bids = sorted([[p, q] for p, q in bids_map.items()], key=lambda x: x[0], reverse=True)[:50]
        cons_asks = sorted([[p, q] for p, q in asks_map.items()], key=lambda x: x[0])[:50]
        primary = f"Aggregated ({' + '.join(active_venues)})"
        bids = cons_bids
        asks = cons_asks
    elif bin_bids:
        primary = "Binance"
        bids = bin_bids
        asks = bin_asks
    elif b_bids:
        primary = "Bybit"
        bids = b_bids
        asks = b_asks
    elif h_bids:
        primary = "Hyperliquid"
        bids = h_bids
        asks = h_asks
    else:
        primary = "None"
        bids = []
        asks = []

    return {
        "primary_venue": primary,
        "primary_bids": bids,
        "primary_asks": asks,
        "bybit_mid": p_bybit,
        "hyperliquid_mid": p_hl,
        "binance_mid": p_binance,
        "bybit_available": len(b_bids) > 0,
        "hyperliquid_available": len(h_bids) > 0,
        "binance_available": len(bin_bids) > 0,
        "venue_latencies_ms": {
            "bybit": round(b_lat, 1),
            "hyperliquid": round(h_lat, 1),
            "binance": round(bin_lat, 1)
        }
    }

# -------------------------------------------------------------------------
# Public Trades & Tape Fetchers with Failover
# -------------------------------------------------------------------------

def fetch_binance_trades(symbol: str = "SOLUSDT", limit: int = 100) -> List[Dict[str, Any]]:
    """
    Fetches recent public trades from Binance USD-M Futures.
    Returns normalized trades ordered NEWEST FIRST:
    [{"price": float, "size": float, "side": "Buy"|"Sell", "time": ms_timestamp}]
    """
    _, pair = clean_symbol(symbol)
    url = f"https://fapi.binance.com/fapi/v1/trades?symbol={pair}&limit={limit}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        trades = []
        for t in data:
            # isBuyerMaker: True -> maker is buyer, taker is seller ('Sell')
            # isBuyerMaker: False -> maker is seller, taker is buyer ('Buy')
            side = "Sell" if t.get("isBuyerMaker", False) else "Buy"
            trades.append({
                "price": float(t["price"]),
                "size": float(t.get("qty", t.get("size", 0.0))),
                "side": side,
                "time": int(t["time"])
            })
        # Ensure chronological order: NEWEST FIRST
        trades.sort(key=lambda x: x["time"], reverse=True)
        return trades
    except Exception:
        return []

def fetch_bybit_trades(symbol: str = "SOLUSDT", limit: int = 100) -> List[Dict[str, Any]]:
    """
    Fetches recent public trades from Bybit Linear Perps.
    Returns normalized trades ordered NEWEST FIRST.
    """
    _, pair = clean_symbol(symbol)
    url = f"https://api.bybit.com/v5/market/recent-trade?category=linear&symbol={pair}&limit={limit}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        raw = data.get("result", {}).get("list", [])
        trades = []
        for t in raw:
            trades.append({
                "price": float(t["price"]),
                "size": float(t["size"]),
                "side": t["side"], # 'Buy' or 'Sell'
                "time": int(t["time"])
            })
        # Ensure newest first
        trades.sort(key=lambda x: x["time"], reverse=True)
        return trades
    except Exception:
        return []

def fetch_raw_trades_with_failover(symbol: str = "SOLUSDT", limit: int = 100) -> Tuple[List[Dict[str, Any]], str]:
    """
    Resilient failover trade fetcher.
    Tries Binance USD-M -> Bybit Linear. Returns (trades, venue_name).
    """
    # 1. Try Binance
    trades = fetch_binance_trades(symbol, limit=limit)
    if trades:
        return trades, "Binance"

    # 2. Fallback to Bybit
    trades = fetch_bybit_trades(symbol, limit=limit)
    if trades:
        return trades, "Bybit"

    return [], "None"

# -------------------------------------------------------------------------
# 1-Minute Kline / Candlestick Fetchers with Multi-Venue Failover
# -------------------------------------------------------------------------

def fetch_binance_klines(symbol: str = "SOLUSDT", interval: str = "1m", limit: int = 30) -> List[Dict[str, Any]]:
    """
    Fetches 1m Klines from Binance USD-M Futures:
    https://fapi.binance.com/fapi/v1/klines?symbol=SOLUSDT&interval=1m&limit=30
    Returns list of dicts ordered chronologically (OLDEST to NEWEST).
    """
    _, pair = clean_symbol(symbol)
    url = f"https://fapi.binance.com/fapi/v1/klines?symbol={pair}&interval={interval}&limit={limit}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        klines = []
        for k in data:
            base_vol = float(k[5])
            taker_buy_vol = float(k[9])
            taker_sell_vol = max(0.0, base_vol - taker_buy_vol)
            klines.append({
                "open_time": int(k[0]),
                "open": float(k[1]),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
                "volume": base_vol,
                "close_time": int(k[6]),
                "quote_volume": float(k[7]),
                "trades_count": int(k[8]),
                "taker_buy_volume": taker_buy_vol,
                "taker_sell_volume": taker_sell_vol
            })
        # Ensure chronological order (oldest to newest)
        klines.sort(key=lambda x: x["open_time"])
        return klines
    except Exception:
        return []

def fetch_bybit_klines(symbol: str = "SOLUSDT", interval: str = "1", limit: int = 30) -> List[Dict[str, Any]]:
    """
    Fetches Klines from Bybit Linear Perps.
    Fallback when Binance is unavailable.
    """
    _, pair = clean_symbol(symbol)
    bybit_interval_map = {
        "1m": "1", "5m": "5", "15m": "15", "1h": "60", "60m": "60", "4h": "240", "1d": "D",
        "1": "1", "5": "5", "15": "15", "60": "60"
    }
    bybit_interval = bybit_interval_map.get(str(interval).lower(), interval)
    interval_ms_map = {
        "1": 60_000, "1m": 60_000,
        "5": 300_000, "5m": 300_000,
        "15": 900_000, "15m": 900_000,
        "60": 3_600_000, "1h": 3_600_000
    }
    dur_ms = interval_ms_map.get(str(interval).lower(), 60_000)

    url = f"https://api.bybit.com/v5/market/kline?category=linear&symbol={pair}&interval={bybit_interval}&limit={limit}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        raw = data.get("result", {}).get("list", [])
        klines = []
        for k in raw:
            # Bybit format: [startTime, openPrice, highPrice, lowPrice, closePrice, volume, turnover]
            vol = float(k[5])
            klines.append({
                "open_time": int(k[0]),
                "open": float(k[1]),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
                "volume": vol,
                "close_time": int(k[0]) + dur_ms - 1,
                "quote_volume": float(k[6]),
                "trades_count": 0,
                "taker_buy_volume": vol * 0.5, # Estimated neutral split if not broken down
                "taker_sell_volume": vol * 0.5
            })
        klines.sort(key=lambda x: x["open_time"])
        return klines
    except Exception:
        return []

def fetch_hyperliquid_klines(symbol: str = "SOL", interval: str = "1m", limit: int = 30) -> List[Dict[str, Any]]:
    """
    Fetches Klines from Hyperliquid L1 Perps.
    Additional decentralized fallback.
    """
    coin, _ = clean_symbol(symbol)
    hl_coin = coin
    if hl_coin.startswith("1000"):
        cand = f"k{hl_coin[4:]}"
        if cand in ["kPEPE", "kSHIB", "kBONK"]:
            hl_coin = cand
    elif f"k{hl_coin}" in ["kPEPE", "kSHIB", "kBONK"]:
        hl_coin = f"k{hl_coin}"
    url = "https://api.hyperliquid.xyz/info"
    interval_minutes = {
        "1m": 1,
        "5m": 5,
        "15m": 15,
        "1h": 60,
    }.get(str(interval).lower(), 1)
    start_ms = int((time.time() - (limit + 5) * interval_minutes * 60) * 1000)
    payload = json.dumps({
        "type": "candleSnapshot",
        "req": {"coin": hl_coin, "interval": interval, "startTime": start_ms}
    }).encode("utf-8")
    try:
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", **HEADERS})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        klines = []
        for k in data[-limit:]:
            vol = float(k.get("v", 0.0))
            klines.append({
                "open_time": int(k.get("t", 0)),
                "open": float(k.get("o", 0.0)),
                "high": float(k.get("h", 0.0)),
                "low": float(k.get("l", 0.0)),
                "close": float(k.get("c", 0.0)),
                "volume": vol,
                "close_time": int(k.get("T", 0)),
                "quote_volume": 0.0,
                "trades_count": int(k.get("n", 0)),
                "taker_buy_volume": vol * 0.5,
                "taker_sell_volume": vol * 0.5
            })
        klines.sort(key=lambda x: x["open_time"])
        return klines
    except Exception:
        return []

def fetch_klines_by_interval(
    symbol: str = "SOLUSDT",
    interval: str = "1m",
    limit: int = 60
) -> Tuple[List[Dict[str, Any]], str]:
    """
    Resilient multi-venue failover for multi-timeframe Klines.
    Supports intervals: "1m", "5m", "15m", "1h".
    Hierarchy: Binance USD-M -> Bybit Linear -> Hyperliquid L1.
    Returns (klines_list, venue_source).
    Each kline dict includes:
    - open_time, open, high, low, close, volume, taker_buy_volume, taker_sell_volume
    """
    valid_intervals = ["1m", "5m", "15m", "1h"]
    norm_interval = interval.lower()
    if norm_interval not in valid_intervals:
        norm_map = {"1": "1m", "5": "5m", "15": "15m", "60": "1h", "1hour": "1h"}
        norm_interval = norm_map.get(norm_interval, "1m")

    threshold = max(5, min(15, limit // 2))

    # 1. Binance USD-M
    klines = fetch_binance_klines(symbol, interval=norm_interval, limit=limit)
    if len(klines) >= threshold:
        return klines, "Binance"

    # 2. Bybit Linear
    bybit_iv_map = {"1m": "1", "5m": "5", "15m": "15", "1h": "60"}
    klines = fetch_bybit_klines(symbol, interval=bybit_iv_map.get(norm_interval, "1"), limit=limit)
    if len(klines) >= threshold:
        return klines, "Bybit"

    # 3. Hyperliquid L1
    klines = fetch_hyperliquid_klines(symbol, interval=norm_interval, limit=limit)
    if len(klines) >= threshold:
        return klines, "Hyperliquid"

    # Return whatever was retrieved or empty
    return klines, "None"

def fetch_1m_klines(symbol: str = "SOLUSDT", limit: int = 30) -> Tuple[List[Dict[str, Any]], str]:
    """
    Resilient multi-venue failover for 1m Klines.
    Hierarchy: Binance USD-M -> Bybit Linear -> Hyperliquid L1.
    Returns (klines_list, venue_source).
    """
    return fetch_klines_by_interval(symbol, interval="1m", limit=limit)

# -------------------------------------------------------------------------
# Binance Long / Short Sentiment Ratios
# -------------------------------------------------------------------------

def fetch_binance_top_long_short_ratio(symbol: str = "SOLUSDT", period: str = "5m", limit: int = 13) -> Dict[str, Any]:
    """
    Fetches top trader long/short position ratio (volume-weighted size) AND account headcount ratio
    from Binance Futures API, including 1-hour positioning shift (Delta SM).
    """
    _, pair = clean_symbol(symbol)
    pos_data = None
    acc_data = None

    # 1. Fetch Position Ratio (Volume-Weighted Margin Size) with limit=13 for 1h shift
    url_pos = f"https://fapi.binance.com/futures/data/topLongShortPositionRatio?symbol={pair}&period={period}&limit={limit}"
    try:
        req = urllib.request.Request(url_pos, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            pos_data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        pass

    # 2. Fetch Account Ratio (Headcount of top 20% wallets)
    url_acc = f"https://fapi.binance.com/futures/data/topLongShortAccountRatio?symbol={pair}&period={period}&limit=2"
    try:
        req = urllib.request.Request(url_acc, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            acc_data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        pass

    if pos_data and isinstance(pos_data, list):
        latest_pos = pos_data[-1]
        pos_long = round(float(latest_pos.get("longAccount", 0.5)) * 100.0, 2)
        pos_short = round(float(latest_pos.get("shortAccount", 0.5)) * 100.0, 2)
        pos_ratio = round(float(latest_pos.get("longShortRatio", 1.0)), 4)

        # 1-Hour Shift (Delta SM): compare current vs 1 hour ago (12-13 periods back on 5m)
        one_hour_shift = 0.0
        if len(pos_data) >= 12:
            old_pos = float(pos_data[0].get("longAccount", 0.5)) * 100.0
            one_hour_shift = round(pos_long - old_pos, 2)
        elif len(pos_data) >= 2:
            old_pos = float(pos_data[0].get("longAccount", 0.5)) * 100.0
            one_hour_shift = round(pos_long - old_pos, 2)

        # Account headcount
        acc_long = pos_long
        acc_short = pos_short
        acc_ratio = pos_ratio
        if acc_data and isinstance(acc_data, list):
            latest_acc = acc_data[-1]
            acc_long = round(float(latest_acc.get("longAccount", 0.5)) * 100.0, 2)
            acc_short = round(float(latest_acc.get("shortAccount", 0.5)) * 100.0, 2)
            acc_ratio = round(float(latest_acc.get("longShortRatio", 1.0)), 4)

        return {
            "symbol": pair,
            "top_long_position_pct": pos_long,
            "top_short_position_pct": pos_short,
            "top_position_ratio": pos_ratio,
            "top_long_account_pct": acc_long,
            "top_short_account_pct": acc_short,
            "top_long_short_ratio": acc_ratio,
            "one_hour_shift_pct": one_hour_shift,
            "timestamp": int(latest_pos.get("timestamp", 0)),
            "available": True
        }

    proxy = fetch_binance_taker_ls_proxy(symbol, period)
    if proxy:
        buy_pct = proxy["long_pct"]
        top_buy = min(92.0, max(8.0, round(buy_pct * 1.05 if buy_pct >= 50 else buy_pct * 0.95, 2)))
        top_sell = round(100.0 - top_buy, 2)
        top_ratio = round(top_buy / max(0.1, top_sell), 4)
        return {
            "symbol": pair,
            "top_long_position_pct": top_buy,
            "top_short_position_pct": top_sell,
            "top_position_ratio": top_ratio,
            "top_long_account_pct": top_buy,
            "top_short_account_pct": top_sell,
            "top_long_short_ratio": top_ratio,
            "one_hour_shift_pct": 0.0,
            "timestamp": proxy["timestamp"],
            "available": True,
            "is_taker_proxy": True
        }

    return {
        "symbol": pair,
        "top_long_position_pct": 50.0,
        "top_short_position_pct": 50.0,
        "top_position_ratio": 1.0,
        "top_long_account_pct": 50.0,
        "top_short_account_pct": 50.0,
        "top_long_short_ratio": 1.0,
        "one_hour_shift_pct": 0.0,
        "timestamp": 0,
        "available": False
    }

def fetch_binance_24h_ticker(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Fetches 24-hour rolling ticker from Binance Futures API:
    https://fapi.binance.com/fapi/v1/ticker/24hr?symbol=SOLUSDT
    """
    _, pair = clean_symbol(symbol)
    url = f"https://fapi.binance.com/fapi/v1/ticker/24hr?symbol={pair}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data and isinstance(data, dict):
            return {
                "symbol": pair,
                "price_change_24h_pct": round(float(data.get("priceChangePercent", 0.0)), 2),
                "last_price": float(data.get("lastPrice", 0.0)),
                "high_24h": float(data.get("highPrice", 0.0)),
                "low_24h": float(data.get("lowPrice", 0.0)),
                "volume_24h": float(data.get("volume", 0.0)),
                "available": True
            }
    except Exception:
        pass
    return {
        "symbol": pair,
        "price_change_24h_pct": 0.0,
        "last_price": 0.0,
        "high_24h": 0.0,
        "low_24h": 0.0,
        "volume_24h": 0.0,
        "available": False
    }

def fetch_binance_taker_ls_proxy(symbol: str = "SOLUSDT", period: str = "5m") -> Optional[Dict[str, Any]]:
    """
    Fallback for newly listed tokens or altcoins that lack account-level positioning data on Binance.
    Calculates aggressive long/short market participation from taker buy vs. sell volume in klines.
    """
    _, pair = clean_symbol(symbol)
    valid_map = {"5m": "5m", "15m": "15m", "1h": "1h", "4h": "4h"}
    iv = valid_map.get(str(period).lower(), "5m")
    url = f"https://fapi.binance.com/fapi/v1/klines?symbol={pair}&interval={iv}&limit=2"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data and isinstance(data, list) and len(data) >= 1:
            c = data[-1]
            tot = float(c[5])
            buy = float(c[9])
            if tot > 0:
                buy_pct = round((buy / tot) * 100.0, 2)
                sell_pct = round(100.0 - buy_pct, 2)
                ratio = round(buy / max(0.0001, tot - buy), 4)
                return {
                    "symbol": pair,
                    "long_pct": buy_pct,
                    "short_pct": sell_pct,
                    "ratio": ratio,
                    "timestamp": int(c[0]),
                    "available": True,
                    "is_taker_proxy": True
                }
    except Exception:
        pass
    return None

def fetch_binance_global_long_short_ratio(symbol: str = "SOLUSDT", period: str = "5m", limit: int = 2) -> Dict[str, Any]:
    """
    Fetches global accounts long/short ratio from Binance Futures API:
    https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol=SOLUSDT&period=5m&limit=2
    """
    _, pair = clean_symbol(symbol)
    url = f"https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol={pair}&period={period}&limit={limit}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data and isinstance(data, list):
            latest = data[-1]
            return {
                "symbol": pair,
                "global_long_account_pct": round(float(latest.get("longAccount", 0.5)) * 100.0, 2),
                "global_short_account_pct": round(float(latest.get("shortAccount", 0.5)) * 100.0, 2),
                "global_long_short_ratio": round(float(latest.get("longShortRatio", 1.0)), 4),
                "timestamp": int(latest.get("timestamp", 0)),
                "available": True
            }
    except Exception:
        pass

    proxy = fetch_binance_taker_ls_proxy(symbol, period)
    if proxy:
        return {
            "symbol": pair,
            "global_long_account_pct": proxy["long_pct"],
            "global_short_account_pct": proxy["short_pct"],
            "global_long_short_ratio": proxy["ratio"],
            "timestamp": proxy["timestamp"],
            "available": True,
            "is_taker_proxy": True
        }

    return {
        "symbol": pair,
        "global_long_account_pct": 50.0,
        "global_short_account_pct": 50.0,
        "global_long_short_ratio": 1.0,
        "timestamp": 0,
        "available": False
    }

def fetch_long_short_ratios_by_timeframe(symbol: str = "SOLUSDT", timeframe: str = "5m") -> Dict[str, Any]:
    """
    Aggregates Top Trader vs. Retail Global Long/Short ratios by timeframe ("5m", "15m", "1h", "4h")
    from Binance USD-M with resilient period fallback logic.
    """
    valid_periods = {
        "5m": "5m", "5": "5m",
        "15m": "15m", "15": "15m",
        "1h": "1h", "60m": "1h", "60": "1h",
        "4h": "4h", "240m": "4h", "240": "4h"
    }
    period = valid_periods.get(str(timeframe).lower(), "5m")

    # Primary fetch with requested period (limit=13 to calculate 1h shift on 5m)
    top = fetch_binance_top_long_short_ratio(symbol, period=period, limit=13)
    glo = fetch_binance_global_long_short_ratio(symbol, period=period, limit=2)

    # Resilient fallback to 5m if requested period returned unavailable and was not 5m
    if not top.get("available", False) and period != "5m":
        top = fetch_binance_top_long_short_ratio(symbol, period="5m", limit=13)
    if not glo.get("available", False) and period != "5m":
        glo = fetch_binance_global_long_short_ratio(symbol, period="5m", limit=2)

    top_ratio = top.get("top_long_short_ratio", 1.0)
    glo_ratio = glo.get("global_long_short_ratio", 1.0)
    top_pos_l = top.get("top_long_position_pct", top.get("top_long_account_pct", 50.0))
    top_pos_s = top.get("top_short_position_pct", top.get("top_short_account_pct", 50.0))
    one_hour_shift = top.get("one_hour_shift_pct", 0.0)

    # Detect institutional vs retail positioning divergence
    if top_ratio > 1.3 and glo_ratio < 0.9:
        divergence = "BULLISH_SMART_MONEY_ACCUMULATION"
    elif top_ratio < 0.8 and glo_ratio > 1.2:
        divergence = "BEARISH_SMART_MONEY_DISTRIBUTION"
    elif top_ratio > 1.5 and glo_ratio > 1.5:
        divergence = "CROWDED_LONGS_SQUEEZE_HAZARD"
    elif top_ratio < 0.7 and glo_ratio < 0.7:
        divergence = "CROWDED_SHORTS_SQUEEZE_HAZARD"
    else:
        divergence = "BALANCED_POSITIONING"

    _, pair = clean_symbol(symbol)
    return {
        "timeframe": period,
        "symbol": pair,
        "top_trader": top,
        "global_account": glo,
        "top_ls_ratio": top_ratio,
        "global_ls_ratio": glo_ratio,
        "top_long_account_pct": top.get("top_long_account_pct", 50.0),
        "top_short_account_pct": top.get("top_short_account_pct", 50.0),
        "top_long_position_pct": top_pos_l,
        "top_short_position_pct": top_pos_s,
        "one_hour_shift_pct": one_hour_shift,
        "global_long_account_pct": glo.get("global_long_account_pct", 50.0),
        "global_short_account_pct": glo.get("global_short_account_pct", 50.0),
        "positioning_divergence": divergence,
        "available": top.get("available", False) or glo.get("available", False),
        "smart_money": {
            "top_trader_long_pct": top.get("top_long_account_pct", 50.0),
            "top_trader_position_pct": top_pos_l,
            "retail_long_pct": glo.get("global_long_account_pct", 50.0),
            "one_hour_shift_pct": one_hour_shift,
            "summary": divergence,
            "divergence": divergence,
            "top_trader_ratio": top_ratio,
            "retail_ratio": glo_ratio
        },
        "global_long_short_mtf": {
            "timeframe": period,
            "long_pct": glo.get("global_long_account_pct", 50.0),
            "short_pct": glo.get("global_short_account_pct", 50.0),
            "ratio": glo_ratio
        }
    }

def fetch_long_short_ratios(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Aggregates Top Trader vs. Retail Global Long/Short ratios with sentiment divergence detection.
    Default 5m timeframe.
    """
    return fetch_long_short_ratios_by_timeframe(symbol, timeframe="5m")

def compute_volume_pressure_by_timeframe(symbol: str = "SOLUSDT", timeframe: str = "1m") -> Dict[str, Any]:
    """
    Fetches Klines for the specified timeframe ("1m", "5m", "15m", "1h")
    and calculates volume pressure metrics:
    - buy_volume, sell_volume, net_volume_delta, buy_volume_pct, sell_volume_pct, dominance_status.
    """
    valid_map = {
        "1m": "1m", "1": "1m",
        "5m": "5m", "5": "5m",
        "15m": "15m", "15": "15m",
        "1h": "1h", "60m": "1h", "60": "1h"
    }
    tf = valid_map.get(str(timeframe).lower(), "1m")
    klines, venue = fetch_klines_by_interval(symbol, interval=tf, limit=30)

    if not klines:
        return {
            "timeframe": tf,
            "buy_volume": 0.0,
            "sell_volume": 0.0,
            "net_volume_delta": 0.0,
            "buy_volume_pct": 50.0,
            "sell_volume_pct": 50.0,
            "dominance_status": "BALANCED",
            "buy_pct": 50.0,
            "sell_pct": 50.0,
            "buy_vol": 0.0,
            "sell_vol": 0.0,
            "net_delta": 0.0,
            "dominance": "BALANCED",
            "total_volume": 0.0,
            "kline_venue": venue,
            "vpin": {
                "vpin_pct": 25.0,
                "toxicity_status": "BENIGN_FLOW",
                "directional_bias": "NEUTRAL",
                "is_toxic": False,
                "vpin_raw": 0.25,
                "dir_net": 0.0
            },
            "vpin_pct": 25.0,
            "vpin_status": "BENIGN_FLOW",
            "vpin_bias": "NEUTRAL",
            "is_toxic": False
        }

    latest = klines[-1]
    vol = float(latest.get("volume", 0.0))
    buy_vol = float(latest.get("taker_buy_volume", 0.0))
    sell_vol = float(latest.get("taker_sell_volume", 0.0))

    if buy_vol == 0.0 and sell_vol == 0.0 and vol > 0.0:
        o = float(latest.get("open", 0.0))
        c = float(latest.get("close", 0.0))
        h = float(latest.get("high", 0.0))
        l = float(latest.get("low", 0.0))
        rng = max(0.0001, h - l)
        ratio = 0.5 + 0.4 * ((c - o) / rng) if c >= o else 0.5 - 0.4 * ((o - c) / rng)
        ratio = max(0.08, min(0.92, ratio))
        buy_vol = vol * ratio
        sell_vol = vol * (1.0 - ratio)

    total_vol = buy_vol + sell_vol
    if total_vol > 0.0:
        buy_pct = round((buy_vol / total_vol) * 100.0, 2)
        sell_pct = round((sell_vol / total_vol) * 100.0, 2)
    else:
        buy_pct = 50.0
        sell_pct = 50.0

    net_delta = round(buy_vol - sell_vol, 4)

    if buy_pct >= 55.0:
        dominance = "BUYER_DOMINANT"
    elif sell_pct >= 55.0:
        dominance = "SELLER_DOMINANT"
    else:
        dominance = "BALANCED"

    # Dynamic VPIN across rolling klines (last 20 bars)
    bars_for_vpin = klines[-20:]
    denom = 0.0
    abs_imb = 0.0
    dir_imb = 0.0
    for k in bars_for_vpin:
        b = float(k.get("taker_buy_volume", 0.0))
        s = float(k.get("taker_sell_volume", 0.0))
        v = float(k.get("volume", 0.0))
        if b == 0.0 and s == 0.0 and v > 0.0:
            ko = float(k.get("open", 0.0))
            kc = float(k.get("close", 0.0))
            kh = float(k.get("high", 0.0))
            kl_low = float(k.get("low", 0.0))
            krng = max(0.0001, kh - kl_low)
            kratio = 0.5 + 0.4 * ((kc - ko) / krng) if kc >= ko else 0.5 - 0.4 * ((ko - kc) / krng)
            kratio = max(0.08, min(0.92, kratio))
            b = v * kratio
            s = v * (1.0 - kratio)
        tot_k = b + s
        denom += tot_k
        abs_imb += abs(b - s)
        dir_imb += (b - s)

    if denom > 0:
        vpin_raw = min(1.0, max(0.0, abs_imb / denom))
        dir_net = max(-1.0, min(1.0, dir_imb / denom))
    else:
        vpin_raw = 0.25
        dir_net = 0.0
    vpin_pct = round(vpin_raw * 100.0, 1)

    if vpin_raw >= 0.70 and dir_net >= 0.20:
        v_status = "TOXIC_BUY_RUNAWAY"
        v_bias = "BULLISH"
    elif vpin_raw >= 0.70 and dir_net <= -0.20:
        v_status = "TOXIC_SELL_CASCADE"
        v_bias = "BEARISH"
    elif vpin_raw >= 0.65:
        v_status = "HIGH_TOXICITY_CHURN"
        v_bias = "NEUTRAL"
    elif vpin_raw >= 0.40:
        v_status = "MODERATE_FLOW"
        v_bias = "BULLISH" if dir_net > 0 else ("BEARISH" if dir_net < 0 else "NEUTRAL")
    else:
        v_status = "BENIGN_FLOW"
        v_bias = "NEUTRAL"

    return {
        "timeframe": tf,
        "buy_volume": round(buy_vol, 4),
        "sell_volume": round(sell_vol, 4),
        "net_volume_delta": net_delta,
        "buy_volume_pct": buy_pct,
        "sell_volume_pct": sell_pct,
        "dominance_status": dominance,
        "buy_pct": buy_pct,
        "sell_pct": sell_pct,
        "buy_vol": round(buy_vol, 4),
        "sell_vol": round(sell_vol, 4),
        "net_delta": net_delta,
        "dominance": dominance,
        "total_volume": round(total_vol, 4),
        "kline_venue": venue,
        "vpin": {
            "vpin_pct": vpin_pct,
            "toxicity_status": v_status,
            "directional_bias": v_bias,
            "is_toxic": vpin_raw >= 0.70,
            "vpin_raw": round(vpin_raw, 3),
            "dir_net": round(dir_net, 3)
        },
        "vpin_pct": vpin_pct,
        "vpin_status": v_status,
        "vpin_bias": v_bias,
        "is_toxic": vpin_raw >= 0.70
    }

# -------------------------------------------------------------------------
# Open Interest & Funding Rate Fetchers with Failover
# -------------------------------------------------------------------------

def fetch_bybit_open_interest(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """Fetches 5m Open Interest snapshots from Bybit to compute 5m OI % Delta."""
    _, pair = clean_symbol(symbol)
    url = f"https://api.bybit.com/v5/market/open-interest?category=linear&symbol={pair}&intervalTime=5min&limit=3"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        records = data.get("result", {}).get("list", [])
        if len(records) >= 2:
            latest = float(records[0]["openInterest"])
            prior = float(records[1]["openInterest"])
            pct_delta = ((latest - prior) / prior) * 100 if prior > 0 else 0.0
            return {
                "latest_oi": latest,
                "prior_oi": prior,
                "oi_pct_delta_5m": round(pct_delta, 2),
                "timestamp": int(records[0]["timestamp"]),
                "venue": "Bybit"
            }
        elif len(records) == 1:
            val = float(records[0]["openInterest"])
            return {"latest_oi": val, "prior_oi": val, "oi_pct_delta_5m": 0.0, "timestamp": int(records[0]["timestamp"]), "venue": "Bybit"}
    except Exception:
        pass
    return {"latest_oi": 0.0, "prior_oi": 0.0, "oi_pct_delta_5m": 0.0, "timestamp": 0, "venue": "None"}

def fetch_binance_open_interest(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """Fetches Open Interest from Binance USD-M Futures."""
    _, pair = clean_symbol(symbol)
    url = f"https://fapi.binance.com/fapi/v1/openInterest?symbol={pair}"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        oi = float(data.get("openInterest", 0.0))
        ts = int(data.get("time", 0))
        return {
            "latest_oi": oi,
            "prior_oi": oi,
            "oi_pct_delta_5m": 0.0,
            "timestamp": ts,
            "venue": "Binance"
        }
    except Exception:
        return {"latest_oi": 0.0, "prior_oi": 0.0, "oi_pct_delta_5m": 0.0, "timestamp": 0, "venue": "None"}

def fetch_open_interest_with_failover(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """Fetches Open Interest with primary Bybit (for 5m delta) and Binance fallback."""
    oi_data = fetch_bybit_open_interest(symbol)
    if oi_data["latest_oi"] > 0:
        return oi_data
    bin_oi = fetch_binance_open_interest(symbol)
    if bin_oi["latest_oi"] > 0:
        return bin_oi
    return oi_data

def fetch_funding_rate(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Fetches funding rate and predicted next rate with Bybit -> Binance failover.
    """
    _, pair = clean_symbol(symbol)
    # 1. Try Bybit
    url_bybit = f"https://api.bybit.com/v5/market/tickers?category=linear&symbol={pair}"
    try:
        req = urllib.request.Request(url_bybit, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        tickers = data.get("result", {}).get("list", [])
        if tickers:
            t = tickers[0]
            return {
                "funding_rate": float(t.get("fundingRate", 0.0)),
                "predicted_funding_rate": float(t.get("predictedDeliveryPrice", 0.0) or t.get("fundingRate", 0.0)),
                "next_funding_time": t.get("nextFundingTime", ""),
                "turnover_24h": float(t.get("turnover24h", 0.0)),
                "volume_24h": float(t.get("volume24h", 0.0)),
                "mark_price": float(t.get("markPrice", 0.0)),
                "index_price": float(t.get("indexPrice", 0.0)),
                "venue": "Bybit"
            }
    except Exception:
        pass

    # 2. Try Binance fallback
    url_binance = f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={pair}"
    try:
        req = urllib.request.Request(url_binance, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            t = json.loads(resp.read().decode("utf-8"))
        if t and "lastFundingRate" in t:
            return {
                "funding_rate": float(t.get("lastFundingRate", 0.0)),
                "predicted_funding_rate": float(t.get("lastFundingRate", 0.0)),
                "next_funding_time": str(t.get("nextFundingTime", "")),
                "turnover_24h": 0.0,
                "volume_24h": 0.0,
                "mark_price": float(t.get("markPrice", 0.0)),
                "index_price": float(t.get("indexPrice", 0.0)),
                "venue": "Binance"
            }
    except Exception:
        pass

    return {"funding_rate": 0.0, "mark_price": 0.0, "index_price": 0.0, "venue": "None"}

# -------------------------------------------------------------------------
# Rolling Open Interest History & Scalp Feed Metrics
# -------------------------------------------------------------------------

_OI_CACHE: Dict[str, List[Tuple[float, float]]] = {}

def fetch_open_interest_deltas(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Fetches Open Interest and computes both 1m and 5m OI % Delta.
    Maintains rolling in-memory snapshots to track real-time 1m shifts.
    """
    _, pair = clean_symbol(symbol)
    base_oi = fetch_open_interest_with_failover(symbol)
    latest_oi = base_oi.get("latest_oi", 0.0)
    oi_pct_5m = base_oi.get("oi_pct_delta_5m", 0.0)
    now = time.time()

    if pair not in _OI_CACHE:
        _OI_CACHE[pair] = []

    if latest_oi > 0:
        _OI_CACHE[pair].append((now, latest_oi))
        # Keep last 15 minutes of snapshots
        _OI_CACHE[pair] = [(t, v) for t, v in _OI_CACHE[pair] if now - t <= 900]

    # Look for a snapshot approximately 60s ago (between 30s and 90s)
    history = _OI_CACHE[pair]
    oi_1m_ago = None
    for t, v in history:
        if 30 <= (now - t) <= 90:
            oi_1m_ago = v
            break

    if oi_1m_ago and oi_1m_ago > 0 and latest_oi > 0:
        oi_pct_1m = round(((latest_oi - oi_1m_ago) / oi_1m_ago) * 100.0, 2)
    else:
        # Initial call fallback: estimate 1m delta proportional to 5m delta
        oi_pct_1m = round(oi_pct_5m / 5.0, 2)

    return {
        "latest_oi": latest_oi,
        "prior_oi": base_oi.get("prior_oi", latest_oi),
        "oi_pct_delta_5m": oi_pct_5m,
        "oi_pct_delta_1m": oi_pct_1m,
        "timestamp": base_oi.get("timestamp", int(now * 1000)),
        "venue": base_oi.get("venue", "None")
    }

def _oi_pair_candidates(pair: str) -> Tuple[List[str], List[str]]:
    """Returns ordered (bybit_pairs, binance_pairs) handling 1000-prefix exchange naming differences."""
    bybit_cands = [pair]
    binance_cands = [pair]
    alt_bybit = {
        "1000SHIBUSDT": "SHIB1000USDT",
        "1000XECUSDT": "1000XECUSDT",
        "1MBABYDOGEUSDT": "1000000BABYDOGEUSDT",
        "1000000MOGUSDT": "1000MOGUSDT",
    }
    if pair in alt_bybit and alt_bybit[pair] not in bybit_cands:
        bybit_cands.append(alt_bybit[pair])
    if pair.startswith("1000") and len(pair) > 8:
        base_pair = pair[4:]
        if pair != "1000SHIBUSDT" and f"{pair[4:-4]}1000USDT" not in bybit_cands:
            bybit_cands.append(f"{pair[4:-4]}1000USDT")
        if base_pair not in bybit_cands:
            bybit_cands.append(base_pair)
        if base_pair not in binance_cands:
            binance_cands.append(base_pair)
    elif pair.endswith("1000USDT") and len(pair) > 9:
        pref = f"1000{pair[:-8]}USDT"
        if pref not in bybit_cands:
            bybit_cands.append(pref)
        if pref not in binance_cands:
            binance_cands.append(pref)
    return bybit_cands, binance_cands


def _compute_1h_from_5m_buckets(records: List[Dict[str, float]]) -> Optional[Tuple[float, float, float]]:
    """Computes (delta_pct, cur_oi, prior_oi) using ~60m window from 5m chronological OI samples."""
    valid = [r for r in records if r.get("oi", 0.0) > 0]
    if len(valid) < 2:
        return None
    valid.sort(key=lambda r: r.get("ts", 0.0))
    latest = valid[-1]
    latest_ts = latest.get("ts", 0.0)
    cur_oi = latest["oi"]
    prior_oi = 0.0
    if latest_ts > 0:
        target_ts = latest_ts - 3600_000.0
        window_cands = [r for r in valid[:-1] if 1800_000.0 <= (latest_ts - r.get("ts", 0.0)) <= 5400_000.0]
        if window_cands:
            anchor = min(window_cands, key=lambda r: abs(r.get("ts", 0.0) - target_ts))
            prior_oi = anchor["oi"]
    if prior_oi <= 0 and len(valid) >= 13:
        prior_oi = valid[-13]["oi"]
    elif prior_oi <= 0 and len(valid) >= 6:
        prior_oi = valid[0]["oi"]
    if prior_oi <= 0:
        return None
    delta = round(((cur_oi - prior_oi) / prior_oi) * 100.0, 2)
    return delta, cur_oi, prior_oi


def fetch_multi_timeframe_open_interest(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Fetches Open Interest across multiple timeframes: 5m, 15m, 1h, 4h.
    Uses Bybit Linear API with Binance Futures failover, alternate 1000-prefix symbol fallback,
    chronological bucket ordering, and 5m-bucket backfill for 1h deltas.
    """
    _, pair = clean_symbol(symbol)
    bybit_cands, binance_cands = _oi_pair_candidates(pair)
    bybit_map = {"5m": "5min", "15m": "15min", "1h": "1h", "4h": "4h"}
    out = {
        "symbol": pair,
        "venue": "Bybit",
        "selected": "5m"
    }

    def _classify_oi_status(pct: float, timeframe: str) -> str:
        strong_th = 0.50 if timeframe in ["5m", "15m"] else 1.50
        mod_th = 0.15 if timeframe in ["5m", "15m"] else 0.40
        if pct >= strong_th:
            return "⚡ STRONG INFLOW (+POSITIONS)"
        elif pct >= mod_th:
            return "📈 MODERATE INFLOW (+POSITIONS)"
        elif pct <= -strong_th:
            return "🚨 HEAVY FLUSH (-LIQUIDATIONS)"
        elif pct <= -mod_th:
            return "📉 LIQUIDATION CONTRACTION"
        return "⚖️ STABLE"

    def _fetch_bybit_series(cand_pair: str, btf: str, limit: int = 3) -> List[Dict[str, float]]:
        url = f"https://api.bybit.com/v5/market/open-interest?category=linear&symbol={cand_pair}&intervalTime={btf}&limit={limit}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=3) as resp:
            d = json.loads(resp.read().decode("utf-8"))
        items = d.get("result", {}).get("list", [])
        parsed = []
        for it in items:
            try:
                parsed.append({
                    "oi": float(it["openInterest"]),
                    "ts": float(it.get("timestamp", 0)),
                })
            except Exception:
                continue
        if parsed and all(p["ts"] > 0 for p in parsed):
            parsed.sort(key=lambda r: r["ts"])
        elif len(parsed) > 1:
            # Bybit returns newest-first when timestamps omitted in mocks
            parsed = list(reversed(parsed))
        return parsed

    def _get_bybit_single(tf: str, btf: str):
        for cand_pair in bybit_cands:
            try:
                series = _fetch_bybit_series(cand_pair, btf, limit=3)
                if len(series) >= 2:
                    cur = series[-1]["oi"]
                    prev = series[-2]["oi"]
                    delta = round(((cur - prev) / prev) * 100.0, 2) if prev > 0 else 0.0
                    return tf, {"oi_delta_pct": delta, "oi_pct_delta_5m": delta, "current_oi": cur, "prior_oi": prev, "available": True}
                if tf == "1h" and len(series) == 1:
                    # Backfill 1h delta from 5m buckets if exchange 1h endpoint only has 1 bucket
                    try:
                        m5_series = _fetch_bybit_series(cand_pair, "5min", limit=20)
                        bf = _compute_1h_from_5m_buckets(m5_series)
                        if bf is not None:
                            delta, cur, prev = bf
                            return tf, {"oi_delta_pct": delta, "oi_pct_delta_5m": delta, "current_oi": cur, "prior_oi": prev, "available": True, "backfilled_from_5m": True}
                    except Exception:
                        pass
            except Exception:
                continue
        return tf, None

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_get_bybit_single, tf, btf) for tf, btf in bybit_map.items()]
        for f in concurrent.futures.as_completed(futs):
            tf, res = f.result()
            if res is not None:
                res["status"] = _classify_oi_status(res["oi_delta_pct"], tf)
                res["oi_pct_delta_5m"] = res["oi_delta_pct"]
                out[tf] = res

    # If any timeframe missing from Bybit, try Binance failover (with candidate resolution & 5m backfill)
    missing_tfs = [t for t in ["5m", "15m", "1h", "4h"] if t not in out]
    if missing_tfs:
        def _fetch_binance_series(cand_pair: str, tf: str, limit: int = 3) -> List[Dict[str, Any]]:
            url = f"https://fapi.binance.com/futures/data/openInterestHist?symbol={cand_pair}&period={tf}&limit={limit}"
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=3) as resp:
                d = json.loads(resp.read().decode("utf-8"))
            if not isinstance(d, list):
                return []
            parsed = []
            for it in d:
                try:
                    parsed.append({
                        "oi": float(it["sumOpenInterest"]),
                        "ts": float(it.get("timestamp", 0)),
                        "usd": float(it.get("sumOpenInterestValue", 0.0)),
                    })
                except Exception:
                    continue
            if parsed and all(p["ts"] > 0 for p in parsed):
                parsed.sort(key=lambda r: r["ts"])
            return parsed

        def _get_binance_single(tf: str):
            for cand_pair in binance_cands:
                try:
                    series = _fetch_binance_series(cand_pair, tf, limit=3)
                    if len(series) >= 2:
                        cur = series[-1]["oi"]
                        prev = series[-2]["oi"]
                        val = series[-1].get("usd", 0.0)
                        delta = round(((cur - prev) / prev) * 100.0, 2) if prev > 0 else 0.0
                        return tf, {"oi_delta_pct": delta, "oi_pct_delta_5m": delta, "current_oi": cur, "prior_oi": prev, "usd": val, "available": True}
                    if tf == "1h":
                        m5_series = _fetch_binance_series(cand_pair, "5m", limit=20)
                        bf = _compute_1h_from_5m_buckets(m5_series)
                        if bf is not None:
                            delta, cur, prev = bf
                            return tf, {"oi_delta_pct": delta, "oi_pct_delta_5m": delta, "current_oi": cur, "prior_oi": prev, "available": True, "backfilled_from_5m": True}
                except Exception:
                    continue
            return tf, None

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(_get_binance_single, tf) for tf in missing_tfs]
            for f in concurrent.futures.as_completed(futs):
                tf, res = f.result()
                if res is not None:
                    res["status"] = _classify_oi_status(res["oi_delta_pct"], tf)
                    res["oi_pct_delta_5m"] = res["oi_delta_pct"]
                    out[tf] = res
                    out["venue"] = "Binance"

    # Baseline fallback for any remaining missing
    for t in ["5m", "15m", "1h", "4h"]:
        if t not in out:
            out[t] = {
                "oi_delta_pct": 0.0,
                "oi_pct_delta_5m": 0.0,
                "current_oi": 0.0,
                "prior_oi": 0.0,
                "available": False,
                "status": "⚖️ STABLE"
            }

    latest = out.get("5m", {}).get("current_oi", 0.0)
    out["latest_oi"] = latest
    return out

def fetch_all_volume_pressures(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Fetches volume pressure for all timeframes in parallel: 1m, 5m, 15m, 1h.
    """
    tfs = ["1m", "5m", "15m", "1h"]
    res = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(compute_volume_pressure_by_timeframe, symbol, tf): tf for tf in tfs}
        for f in concurrent.futures.as_completed(futs):
            tf = futs[f]
            try:
                res[tf] = f.result()
            except Exception:
                res[tf] = {
                    "timeframe": tf,
                    "buy_volume": 0.0, "sell_volume": 0.0,
                    "net_volume_delta": 0.0,
                    "buy_volume_pct": 50.0, "sell_volume_pct": 50.0,
                    "dominance_status": "BALANCED",
                    "buy_pct": 50.0, "sell_pct": 50.0,
                    "buy_vol": 0.0, "sell_vol": 0.0,
                    "net_delta": 0.0, "dominance": "BALANCED",
                    "vpin": {
                        "vpin_pct": 25.0,
                        "toxicity_status": "BENIGN_FLOW",
                        "directional_bias": "NEUTRAL",
                        "is_toxic": False,
                        "vpin_raw": 0.25,
                        "dir_net": 0.0
                    },
                    "vpin_pct": 25.0,
                    "vpin_status": "BENIGN_FLOW",
                    "vpin_bias": "NEUTRAL",
                    "is_toxic": False
                }
    res["selected"] = "1m"
    return res

def fetch_all_long_short_ratios(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Fetches long/short ratios for all timeframes in parallel: 5m, 15m, 1h, 4h.
    """
    tfs = ["5m", "15m", "1h", "4h"]
    res = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(fetch_long_short_ratios_by_timeframe, symbol, tf): tf for tf in tfs}
        for f in concurrent.futures.as_completed(futs):
            tf = futs[f]
            try:
                res[tf] = f.result()
            except Exception:
                res[tf] = {
                    "timeframe": tf,
                    "global_ls_ratio": 1.0,
                    "global_long_account_pct": 50.0,
                    "global_short_account_pct": 50.0,
                    "positioning_divergence": "BALANCED_POSITIONING"
                }
    res["selected"] = "5m"
    return res

def fetch_1m_scalp_metrics(symbol: str = "SOLUSDT") -> Dict[str, Any]:
    """
    Fetches 1m klines and calculates:
    - 1m Total Volume, Taker Buy Volume, Taker Sell Volume
    - 1m Relative Volume (RVOL relative to 20-period SMA)
    - 1m Fast Stochastic (%K, %D with 14-period lookback, 3-period SMA)
    - Stochastic state (OVERSOLD, OVERBOUGHT, NEUTRAL)
    """
    klines, venue = fetch_1m_klines(symbol, limit=25)
    if not klines or len(klines) < 5:
        return {
            "volume_1m": 0.0,
            "buy_volume_1m": 0.0,
            "sell_volume_1m": 0.0,
            "rvol_1m": 1.0,
            "stoch_k_1m": 50.0,
            "stoch_d_1m": 50.0,
            "stoch_state": "NEUTRAL",
            "kline_venue": venue
        }

    latest = klines[-1]
    vol_1m = float(latest.get("volume", 0.0))
    buy_vol_1m = float(latest.get("taker_buy_volume", vol_1m * 0.5))
    sell_vol_1m = float(latest.get("taker_sell_volume", vol_1m - buy_vol_1m))

    # Calculate RVOL against past 20 bars
    past_vols = [float(k.get("volume", 0.0)) for k in klines[:-1]]
    avg_vol = (sum(past_vols) / len(past_vols)) if past_vols else vol_1m
    rvol = round(vol_1m / max(0.001, avg_vol), 2) if avg_vol > 0 else 1.0

    # Calculate 14-period Stochastic
    lookback = min(14, len(klines))
    recent = klines[-lookback:]
    highs = [float(k["high"]) for k in recent]
    lows = [float(k["low"]) for k in recent]
    hh = max(highs)
    ll = min(lows)
    current_close = float(latest["close"])

    if hh > ll:
        stoch_k = round(((current_close - ll) / (hh - ll)) * 100.0, 1)
    else:
        stoch_k = 50.0

    # 3-period %D smoothing
    stoch_k_list = []
    for i in range(max(0, len(klines) - 3), len(klines)):
        sub = klines[max(0, i - lookback + 1): i + 1]
        sub_hh = max([float(x["high"]) for x in sub])
        sub_ll = min([float(x["low"]) for x in sub])
        c = float(klines[i]["close"])
        val = ((c - sub_ll) / (sub_hh - sub_ll) * 100.0) if sub_hh > sub_ll else 50.0
        stoch_k_list.append(val)

    stoch_d = round(sum(stoch_k_list) / len(stoch_k_list), 1) if stoch_k_list else stoch_k

    if stoch_k >= 80.0:
        stoch_state = "OVERBOUGHT"
    elif stoch_k <= 20.0:
        stoch_state = "OVERSOLD"
    else:
        stoch_state = "NEUTRAL"

    return {
        "volume_1m": round(vol_1m, 2),
        "buy_volume_1m": round(buy_vol_1m, 2),
        "sell_volume_1m": round(sell_vol_1m, 2),
        "rvol_1m": rvol,
        "stoch_k_1m": stoch_k,
        "stoch_d_1m": stoch_d,
        "stoch_state": stoch_state,
        "kline_venue": venue
    }

