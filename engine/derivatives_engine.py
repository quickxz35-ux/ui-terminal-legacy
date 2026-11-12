"""
Derivatives Engine Module: Delta-OI Matrix, Liquidation Forensics & Auction Profiles
Synthesizes:
- 3-Way Exchange Matrix (Binance vs Bybit vs Hyperliquid) & Lead-Lag Basis Spread in bps:
    Basis = ((P_Hyperliquid - P_Binance) / P_Binance) * 10,000
- Top Trader Long/Short Ratio vs. Retail Long/Short Ratio (Crowded Retail Traps vs. Smart Money Backing)
- 1m & 5m Open Interest % Delta Co-Movement Matrix:
  * Delta (+) & OI (+) = Aggressive Long Accumulation
  * Delta (-) & OI (-) = Long Liquidation / Capitulation
  * Delta (-) & OI (+) = Aggressive Short Accumulation
  * Delta (+) & OI (-) = Short Covering / Squeeze
- Funding Rate & Premium Index Skews
- Auction Market Theory Profiles (b-shaped weak low vs. p-shaped weak high)
- Low Volume Nodes (LVNs) & Air Pockets
"""

import time
from collections import defaultdict, deque
from typing import Dict, List, Tuple, Any, Optional

_ROLLING_BASIS_DEQUES: Dict[str, deque] = defaultdict(lambda: deque(maxlen=30))
_LAST_PRICES: Dict[str, Dict[str, float]] = defaultdict(lambda: {"binance": 0.0, "hyperliquid": 0.0, "time": 0.0})

def compute_exchange_lead_lag_matrix(
    mid_binance: float,
    mid_bybit: float,
    mid_hyperliquid: float,
    symbol: str = "BTC"
) -> Dict[str, Any]:
    """
    Compares mid-prices across Binance, Bybit, and Hyperliquid.
    Calculates the live Lead-Lag Basis Spread in basis points (bps):
        Basis = ((P_Hyperliquid - P_Binance) / P_Binance) * 10,000
    Computes rolling Basis Z-Score and detects Leader Disconnect (Drift Stall).
    Translates into direct, plain-English scalper decisions:
    - 🛑 DON'T GO LONG (OVERHEATED TOP)
    - 🧲 REVERSAL BOUNCE (OVERSOLD BOTTOM)
    - ⚡ CATCH-UP IMMINENT (LAG DETECTED)
    - ✅ NORMAL FLOW (IN SYNC)
    """
    sym = symbol.upper()
    rolling_deq = _ROLLING_BASIS_DEQUES[sym]
    last_prices = _LAST_PRICES[sym]

    if mid_binance > 0 and mid_hyperliquid > 0:
        basis_hl_binance = ((mid_hyperliquid - mid_binance) / mid_binance) * 10000.0
    else:
        basis_hl_binance = 0.0

    if mid_binance > 0 and mid_bybit > 0:
        basis_bybit_binance = ((mid_bybit - mid_binance) / mid_binance) * 10000.0
    else:
        basis_bybit_binance = 0.0

    # Rolling Z-score calculation partitioned by symbol
    rolling_deq.append(basis_hl_binance)
    n = len(rolling_deq)
    b_mean = sum(rolling_deq) / n
    variance = sum((x - b_mean) ** 2 for x in rolling_deq) / n if n > 1 else 0.0
    b_std = variance ** 0.5
    z_score = round((basis_hl_binance - b_mean) / b_std, 2) if b_std > 0.05 and n >= 5 else 0.0

    # Velocity / Drift Stall check
    now = time.time()
    dt = now - last_prices["time"]
    drift_stall = False
    drift_direction = "NONE"

    if last_prices["binance"] > 0 and last_prices["hyperliquid"] > 0 and 0.2 <= dt <= 20.0:
        binance_move_bps = ((mid_binance - last_prices["binance"]) / last_prices["binance"]) * 10000.0
        hl_move_bps = ((mid_hyperliquid - last_prices["hyperliquid"]) / last_prices["hyperliquid"]) * 10000.0
        
        # Leader velocity disconnect: Binance moves >= 5 bps while Hyperliquid lags with >= 4 bps spread
        if abs(binance_move_bps) >= 5.0 and abs(basis_hl_binance) >= 4.0:
            drift_stall = True
            if binance_move_bps > 0 and mid_hyperliquid < mid_binance:
                drift_direction = "BULLISH_CATCHUP"
            elif binance_move_bps < 0 and mid_hyperliquid > mid_binance:
                drift_direction = "BEARISH_CATCHUP"

    last_prices["binance"] = mid_binance
    last_prices["hyperliquid"] = mid_hyperliquid
    last_prices["time"] = now

    # Determine lead venue
    if basis_hl_binance >= 1.5:
        lead_exchange = "Hyperliquid"
        lead_lag_status = "HYPERLIQUID_PREMIUM_LEAD"
    elif basis_hl_binance <= -1.5:
        lead_exchange = "Hyperliquid"
        lead_lag_status = "HYPERLIQUID_DISCOUNT_LAG"
    elif abs(basis_bybit_binance) >= 1.5:
        lead_exchange = "Bybit"
        lead_lag_status = "BYBIT_LEAD"
    else:
        lead_exchange = "In_Sync"
        lead_lag_status = "SYNCHRONIZED_ARBITRAGE"

    # Actionable Plain-English Scalper Decisions:
    if drift_stall:
        if drift_direction == "BULLISH_CATCHUP":
            action_badge = "⚡ CATCH-UP IMMINENT"
            action_color = "#00e5ff" # Cyan
            badge_tag = "LAG DETECTED"
            scalper_advice = "Binance surged ahead! Hyperliquid lagging below — expect quick catch-up bounce."
        else:
            action_badge = "⚡ CATCH-UP IMMINENT"
            action_color = "#f59e0b" # Amber
            badge_tag = "LAG DETECTED"
            scalper_advice = "Binance flushed down! Hyperliquid lagging above — expect quick catch-up drop."
    elif z_score >= 2.5 or basis_hl_binance >= 15.0:
        action_badge = "🛑 DON'T GO LONG"
        action_color = "#ff1744" # Red
        badge_tag = "OVERHEATED TOP"
        scalper_advice = "Perps over-leveraged into resistance. Do NOT chase longs — high reversal drop risk."
    elif z_score <= -2.5 or basis_hl_binance <= -15.0:
        action_badge = "🧲 REVERSAL BOUNCE"
        action_color = "#00e676" # Green
        badge_tag = "EXHAUSTION BOUNCE"
        scalper_advice = "Sellers panic-exhausted into discount. Watch defending bid wall for long bounce entry."
    else:
        action_badge = "✅ NORMAL FLOW"
        action_color = "#00e5ff" # Cyan
        badge_tag = "IN SYNC"
        scalper_advice = "Exchanges in sync within normal arbitrage. Trade standard Bookmap setup."

    return {
        "binance_mid": round(mid_binance, 4),
        "bybit_mid": round(mid_bybit, 4),
        "hyperliquid_mid": round(mid_hyperliquid, 4),
        "basis_hl_binance_bps": round(basis_hl_binance, 2),
        "basis_bybit_binance_bps": round(basis_bybit_binance, 2),
        "lead_exchange": lead_exchange,
        "lead_lag_status": lead_lag_status,
        "lead_lag_interpretation": scalper_advice,
        "z_score": z_score,
        "drift_stall": drift_stall,
        "drift_direction": drift_direction,
        "action_badge": action_badge,
        "action_color": action_color,
        "badge_tag": badge_tag,
        "scalper_advice": scalper_advice
    }

def analyze_trader_sentiment_ratios(
    top_trader_ratio: float,
    retail_ratio: float
) -> Dict[str, Any]:
    """
    Processes Top Trader Long/Short ratio vs. Retail (Global) Long/Short ratio.
    Identifies crowded retail traps vs. smart money backing:
    - CROWDED_RETAIL_LONG_TRAP: Retail heavily long (>1.25) while top traders are short (<0.95).
    - SMART_MONEY_LONG_BACKING: Top traders heavily long (>1.25) while retail is short (<0.85).
    - OVERHEATED_CONSENSUS: Both groups crowded in the same direction.
    """
    top = round(float(top_trader_ratio), 2)
    retail = round(float(retail_ratio), 2)
    divergence = round(top - retail, 2)

    if retail >= 1.25 and top <= 0.95:
        sentiment_regime = "CROWDED_RETAIL_LONG_TRAP"
        is_retail_trap = True
        is_smart_money_backed = False
        interpretation = "Retail crowd heavily net long ({:.2f}x) while top smart money is net short ({:.2f}x); high risk of liquidation flush down.".format(retail, top)
    elif retail <= 0.85 and top >= 1.25:
        sentiment_regime = "SMART_MONEY_LONG_BACKING"
        is_retail_trap = False
        is_smart_money_backed = True
        interpretation = "Top smart money traders heavily net long ({:.2f}x) absorbing retail shorts ({:.2f}x); prime short squeeze continuation setup.".format(top, retail)
    elif retail >= 1.40 and top >= 1.40:
        sentiment_regime = "OVERHEATED_CONSENSUS_LONGS"
        is_retail_trap = True
        is_smart_money_backed = False
        interpretation = "Extreme consensus long positioning across both retail and top traders; highly vulnerable to abrupt deleveraging.".format()
    elif retail <= 0.75 and top <= 0.75:
        sentiment_regime = "OVERHEATED_CONSENSUS_SHORTS"
        is_retail_trap = True
        is_smart_money_backed = False
        interpretation = "Extreme consensus short positioning; market heavily crowded on the short side; high risk of violent squeeze upward.".format()
    elif top >= retail + 0.20:
        sentiment_regime = "SMART_MONEY_ACCUMULATION"
        is_retail_trap = False
        is_smart_money_backed = True
        interpretation = "Top traders positioning longer than retail crowd (divergence +{:.2f}).".format(divergence)
    elif retail >= top + 0.20:
        sentiment_regime = "RETAIL_FOMO_HAZARD"
        is_retail_trap = True
        is_smart_money_backed = False
        interpretation = "Retail accounts buying more aggressively than top traders (divergence {:.2f}); caution on longs.".format(divergence)
    else:
        sentiment_regime = "BALANCED_POSITIONING"
        is_retail_trap = False
        is_smart_money_backed = False
        interpretation = "Top trader and retail positioning aligned near parity ({:.2f}x vs {:.2f}x).".format(top, retail)

    return {
        "top_trader_ratio": top,
        "retail_ratio": retail,
        "ratio_divergence": divergence,
        "sentiment_regime": sentiment_regime,
        "is_retail_trap": is_retail_trap,
        "is_smart_money_backed": is_smart_money_backed,
        "interpretation": interpretation
    }

def compute_delta_oi_matrix(
    net_delta: float,
    oi_pct_delta_5m: float,
    oi_pct_delta_1m: float = 0.0
) -> Dict[str, Any]:
    """
    Evaluates the 4-quadrant Derivative Delta-OI Co-Movement Matrix across 1m and 5m horizons:
    - Delta (+) & OI (+) = Aggressive Long Accumulation (Healthy trend continuation)
    - Delta (-) & OI (-) = Long Liquidation / Capitulation (Climax bottom / Snapback long)
    - Delta (-) & OI (+) = Aggressive Short Accumulation (Healthy breakdown continuation)
    - Delta (+) & OI (-) = Short Covering / Squeeze (Weak top / Fade candidate)
    """
    delta_pos = net_delta >= 0
    oi_5m_pos = oi_pct_delta_5m >= 0.05
    oi_5m_neg = oi_pct_delta_5m <= -0.05
    oi_1m_pos = oi_pct_delta_1m >= 0.02
    oi_1m_neg = oi_pct_delta_1m <= -0.02

    if delta_pos and oi_5m_pos:
        if oi_1m_neg:
            regime = "LONG_ACCUMULATION_WITH_1M_FLUSH"
            bias = "CAUTION_LOCAL_FLUSH"
            interpretation = "5m accumulation intact but acute 1m position flushing/profit-taking detected."
        else:
            regime = "AGGRESSIVE_LONG_ACCUMULATION"
            bias = "BULLISH_CONTINUATION"
            interpretation = "New institutional longs opening positions aggressively; organic trend expansion."
    elif not delta_pos and oi_5m_neg:
        regime = "LONG_LIQUIDATION_CAPITULATION"
        bias = "POTENTIAL_SNAPBACK_LONG"
        interpretation = "Over-leveraged longs flushed out; stops triggering; selling exhaustion near."
    elif not delta_pos and oi_5m_pos:
        regime = "AGGRESSIVE_SHORT_ACCUMULATION"
        bias = "BEARISH_CONTINUATION"
        interpretation = "New institutional shorts opening aggressively; downward momentum building."
    elif delta_pos and oi_5m_neg:
        regime = "SHORT_COVERING_SQUEEZE"
        bias = "POTENTIAL_EXHAUSTION_SHORT"
        interpretation = "Price lifting solely on short covering / stop runs; weak high structure."
    else:
        if delta_pos and oi_1m_pos:
            regime = "MICRO_LONG_ACCUMULATION"
            bias = "SHORT_TERM_BULLISH"
            interpretation = "1m Open Interest expanding with positive buyer delta."
        elif not delta_pos and oi_1m_pos:
            regime = "MICRO_SHORT_ACCUMULATION"
            bias = "SHORT_TERM_BEARISH"
            interpretation = "1m Open Interest expanding with seller delta."
        else:
            regime = "BALANCED_CHOP"
            bias = "RANGE_ROTATION"
            interpretation = "Delta and Open Interest in equilibrium; monitor range extremes."

    return {
        "regime": regime,
        "structural_bias": bias,
        "interpretation": interpretation,
        "5m_oi_pct_delta": round(oi_pct_delta_5m, 2),
        "1m_oi_pct_delta": round(oi_pct_delta_1m, 2),
        "net_delta": round(net_delta, 2)
    }

def _round_px(val: float, ref: float = 0.0) -> float:
    r = abs(float(ref or val or 0.0))
    if r >= 1000.0:
        return round(val, 2)
    if r >= 1.0:
        return round(val, 4)
    if r >= 0.01:
        return round(val, 5)
    if r >= 0.0001:
        return round(val, 7)
    if r > 0.0:
        return round(val, 9)
    return round(val, 2)


def analyze_funding_and_liquidations(funding_rate: float, mark_price: float) -> Dict[str, Any]:
    """
    Analyzes Funding Rate Skew and projects high-leverage liquidation magnets:
    - Long Squeeze Hazard: Funding > +0.03% (annualized > 30%)
    - Short Squeeze Fuel: Funding < -0.01% (negative funding)
    - Projects 25x, 50x, 100x retail liquidation clusters based on current mark price.
    """
    # Annualized funding estimate
    annualized_pct = funding_rate * 3 * 365 * 100

    if funding_rate >= 0.0003:
        crowd_state = "OVERLEVERAGED_LONGS"
        hazard = "LONG_SQUEEZE_HAZARD"
    elif funding_rate <= -0.0001:
        crowd_state = "OVERLEVERAGED_SHORTS"
        hazard = "SHORT_SQUEEZE_FUEL"
    else:
        crowd_state = "NEUTRAL_POSITIONING"
        hazard = "LOW"

    # Estimated high-leverage liquidation bands (50x & 100x)
    long_liq_50x = _round_px(mark_price * 0.98, mark_price)   # -2%
    long_liq_100x = _round_px(mark_price * 0.99, mark_price)  # -1%
    short_liq_50x = _round_px(mark_price * 1.02, mark_price)  # +2%
    short_liq_100x = _round_px(mark_price * 1.01, mark_price) # +1%

    return {
        "funding_rate": funding_rate,
        "funding_rate_bps": round(funding_rate * 10000, 2),
        "annualized_funding_pct": round(annualized_pct, 1),
        "crowd_sentiment": crowd_state,
        "squeeze_hazard": hazard,
        "liquidation_magnets": {
            "long_liqs_100x": long_liq_100x,
            "long_liqs_50x": long_liq_50x,
            "short_liqs_100x": short_liq_100x,
            "short_liqs_50x": short_liq_50x
        }
    }

def analyze_auction_profile(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Analyzes Auction Market Theory Profile shape:
    - b-shaped Profile: Volume concentrated in the lower 35% of recent range -> Completed sell auction -> Weak Low.
    - p-shaped Profile: Volume concentrated in the upper 35% of recent range -> Completed buy auction -> Weak High.
    - D-shaped Profile: Balanced bell curve at mid-range.
    - Low Volume Nodes (LVNs): Price zones with < 20% average volume -> Air pockets / vacuum slippage zones.
    """
    if not trades or len(trades) < 15:
        return {"profile_shape": "D_SHAPED", "profile_bias": "BALANCED", "poc_price": 0.0, "air_pockets": []}

    prices = [t["price"] for t in trades]
    p_min, p_max = min(prices), max(prices)
    span = max(abs(p_min) * 1e-6, 1e-10, p_max - p_min)

    # Filter out micro-tick noise (if trade span < 0.04% of price, e.g. < $33 on BTC, it's just tight spread noise)
    if (p_max - p_min) < p_min * 0.0004:
        poc_price = _round_px(sum(prices) / len(prices), p_min)
        return {
            "profile_shape": "D_SHAPED",
            "profile_bias": "VALUE_BALANCED",
            "poc_price": poc_price,
            "lower_volume_ratio": 0.33,
            "upper_volume_ratio": 0.33,
            "air_pockets": []
        }

    # 10 price buckets
    num_bins = 10
    bin_size = span / num_bins
    bin_volumes = [0.0] * num_bins

    for t in trades:
        idx = int((t["price"] - p_min) / bin_size)
        idx = min(num_bins - 1, max(0, idx))
        bin_volumes[idx] += t["size"]

    tot_vol = sum(bin_volumes)
    if tot_vol <= 0:
        return {"profile_shape": "D_SHAPED", "profile_bias": "BALANCED", "poc_price": (p_min + p_max) / 2.0, "air_pockets": []}

    # Volume percentages in lower 3 buckets vs upper 3 buckets
    lower_vol_pct = sum(bin_volumes[:3]) / tot_vol
    upper_vol_pct = sum(bin_volumes[7:]) / tot_vol

    poc_idx = bin_volumes.index(max(bin_volumes))
    poc_price = _round_px(p_min + (poc_idx + 0.5) * bin_size, p_min)

    # Air pockets (bins with < 3% total volume)
    # Cluster contiguous thin bins into clean price zones
    air_pockets = []
    current_cluster = []

    for i, vol in enumerate(bin_volumes):
        if (vol / tot_vol) < 0.03:
            b_low = p_min + i * bin_size
            b_high = p_min + (i + 1) * bin_size
            current_cluster.append((b_low, b_high))
        else:
            if current_cluster:
                c_low = current_cluster[0][0]
                c_high = current_cluster[-1][1]
                mid_p = _round_px((c_low + c_high) / 2.0, p_min)
                air_pockets.append(mid_p)
                current_cluster = []

    if current_cluster:
        c_low = current_cluster[0][0]
        c_high = current_cluster[-1][1]
        mid_p = _round_px((c_low + c_high) / 2.0, p_min)
        air_pockets.append(mid_p)

    if lower_vol_pct >= 0.45:
        shape = "B_SHAPED"
        bias = "WEAK_LOW_MEAN_REVERSION_LONG"
    elif upper_vol_pct >= 0.45:
        shape = "P_SHAPED"
        bias = "WEAK_HIGH_MEAN_REVERSION_SHORT"
    else:
        shape = "D_SHAPED"
        bias = "VALUE_BALANCED"

    return {
        "profile_shape": shape,
        "profile_bias": bias,
        "poc_price": poc_price,
        "lower_volume_ratio": round(lower_vol_pct, 2),
        "upper_volume_ratio": round(upper_vol_pct, 2),
        "air_pockets": air_pockets
    }

def compute_cvd_line_oscillator(klines: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Calculates the continuous Cumulative Volume Delta (CVD) series:
        delta = taker_buy_volume - taker_sell_volume
        cumulative_cvd = cumulative_cvd + delta
    Returns:
        cvd_series: list of {"time": k["open_time"] // 1000, "value": round(cvd, 2)}
        current_cvd: latest CVD value
        cvd_slope: "RISING_BULLISH", "FALLING_BEARISH", or "FLAT_NEUTRAL"
        cvd_divergence: "BEARISH_ABSORPTION_DIVERGENCE", "BULLISH_ABSORPTION_DIVERGENCE", or "NONE"
    """
    if not klines:
        return {
            "cvd_series": [],
            "current_cvd": 0.0,
            "cvd_slope": "FLAT_NEUTRAL",
            "cvd_divergence": "NONE",
            "net_delta": 0.0
        }

    # Ensure chronological order (oldest to newest)
    sorted_klines = sorted(klines, key=lambda k: k.get("open_time", k.get("time", 0)))

    cumulative_cvd = 0.0
    cvd_series = []

    for k in sorted_klines:
        taker_buy = float(k.get("taker_buy_volume", 0.0))
        taker_sell = float(k.get("taker_sell_volume", 0.0))
        delta = taker_buy - taker_sell
        cumulative_cvd += delta

        t_val = k.get("open_time", k.get("time", 0))
        # Ensure timestamp is in seconds
        t_sec = int(t_val) // 1000 if int(t_val) > 10000000000 else int(t_val)

        cvd_series.append({
            "time": t_sec,
            "value": round(cumulative_cvd, 2)
        })

    current_cvd = round(cumulative_cvd, 2)
    latest_delta = round(
        float(sorted_klines[-1].get("taker_buy_volume", 0.0)) - float(sorted_klines[-1].get("taker_sell_volume", 0.0)),
        2
    )

    # Calculate CVD Slope
    if len(cvd_series) >= 2:
        window = min(5, len(cvd_series))
        recent_k = sorted_klines[-window:]
        tot_vol = sum(float(k.get("volume", 0.0)) for k in recent_k)
        cvd_change = cvd_series[-1]["value"] - cvd_series[-window]["value"]

        # If total volume exists, use 1% threshold, else 0.001
        threshold = (tot_vol * 0.01) if tot_vol > 0 else 0.001
        if cvd_change > threshold:
            cvd_slope = "RISING_BULLISH"
        elif cvd_change < -threshold:
            cvd_slope = "FALLING_BEARISH"
        else:
            cvd_slope = "FLAT_NEUTRAL"
    else:
        cvd_slope = "FLAT_NEUTRAL"

    # Detect CVD Divergence
    # - Bearish Absorption Divergence: Price making Higher High while CVD is falling
    # - Bullish Absorption Divergence: Price making Lower Low while CVD is rising
    cvd_divergence = "NONE"
    if len(sorted_klines) >= 2:
        lookback = min(30, len(sorted_klines))
        half = max(1, lookback // 2)

        prior_k = sorted_klines[-lookback : -half]
        recent_k = sorted_klines[-half :]

        prior_cvd = cvd_series[-lookback : -half]
        recent_cvd = cvd_series[-half :]

        prior_high = max(float(k.get("high", k.get("close", 0.0))) for k in prior_k)
        recent_high = max(float(k.get("high", k.get("close", 0.0))) for k in recent_k)

        prior_low = min(float(k.get("low", k.get("close", 0.0))) for k in prior_k)
        recent_low = min(float(k.get("low", k.get("close", 0.0))) for k in recent_k)

        prior_cvd_max = max(p["value"] for p in prior_cvd)
        recent_cvd_max = max(p["value"] for p in recent_cvd)

        prior_cvd_min = min(p["value"] for p in prior_cvd)
        recent_cvd_min = min(p["value"] for p in recent_cvd)

        cvd_start = cvd_series[-lookback]["value"]
        cvd_end = cvd_series[-1]["value"]
        price_start = float(sorted_klines[-lookback].get("close", 0.0))
        price_end = float(sorted_klines[-1].get("close", 0.0))

        is_price_higher_high = (recent_high > prior_high) or (price_end > price_start and recent_high >= prior_high)
        is_cvd_falling = (recent_cvd_max < prior_cvd_max) or (cvd_end < cvd_start) or (recent_cvd[-1]["value"] < prior_cvd[-1]["value"])

        is_price_lower_low = (recent_low < prior_low) or (price_end < price_start and recent_low <= prior_low)
        is_cvd_rising = (recent_cvd_min > prior_cvd_min) or (cvd_end > cvd_start) or (recent_cvd[-1]["value"] > prior_cvd[-1]["value"])

        if is_price_higher_high and is_cvd_falling:
            cvd_divergence = "BEARISH_ABSORPTION_DIVERGENCE"
        elif is_price_lower_low and is_cvd_rising:
            cvd_divergence = "BULLISH_ABSORPTION_DIVERGENCE"

    return {
        "cvd_series": cvd_series,
        "current_cvd": current_cvd,
        "cvd_slope": cvd_slope,
        "cvd_divergence": cvd_divergence,
        "net_delta": latest_delta
    }
