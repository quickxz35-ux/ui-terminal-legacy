"""
Metrics Engine Module: Quantitative Orderbook, Tape, and Microstructure Calculations
Synthesizes the Bookmap 63-Lesson Knowledge Base:
- Order Book Skew (OFI) across 5, 10, 20 ticks
- Microprice (Volume-Weighted Fair Value) & Spread Deviation
- Effort vs. Result (Absorption Index = Taker Vol / Ticks Displaced)
- CVD Acceleration (d²Δ/dt²) & Delta Flip
- Relative Volume Bubble Clustering
- Iceberg Reload Ratio (V_executed / V_visible)
- 1-Minute Microstructure & Momentum Matrix:
  * 1m Buy vs. Sell Volume Ratio
  * 1m RVOL (Current 1m volume / 20-period average 1m volume)
  * 1m Stochastic Oscillator (14-period Fast %K, %D)
  * 1m Local High & Local Low (over last 15 candles)
- Microprice Divergence Trap (WALL_BREAK_HAZARD)
- Sweep Velocity & Flow Toxicity Filter (TOXIC_SWEEP_IN_PROGRESS: >= 4 ticks in < 150ms)
- Hawkes Self-Excitation Point Process (MLE-calibrated per instrument + 1m realized vol scaling)
- Persistent Rolling Memory Buffer (60-snapshot log, wall cancel protection, burst rhythm)
"""

import json
import math
import os
import time
from collections import deque
from typing import Dict, List, Tuple, Any, Optional

# Persistent wall cache to measure wall age (seconds) and cancellation velocity
_WALL_CACHE: Dict[str, Dict[str, Any]] = {}

# Rolling turnover, DE, and 1m realized-volatility buffers per coin for Calibration Ledger percentile bands
_COIN_ROLLING_VOL: Dict[str, float] = {}
_COIN_DE_BUFFER: Dict[str, deque] = {}
_COIN_VOL_1M_BUFFER: Dict[str, deque] = {}

# Per-instrument Hawkes calibration cache & Schmitt hysteresis state
_HAWKES_CALIBRATION_CACHE: Dict[str, Dict[str, Any]] = {}
_HAWKES_STATE_CACHE: Dict[str, str] = {}
_HAWKES_DISK_LOADED: bool = False
_HAWKES_WEEKLY_TTL_SEC: float = 7.0 * 24.0 * 3600.0
_HAWKES_CAL_FILE: str = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "hawkes_calibration.json",
)

# Instrument-specific Hawkes priors capturing ~10x arrival-rate differential across majors vs alts
_HAWKES_INSTRUMENT_PRIORS: Dict[str, Dict[str, float]] = {
    "BTC": {"mu": 12.0, "alpha": 1.08, "beta": 6.0},
    "ETH": {"mu": 8.0, "alpha": 0.99, "beta": 5.5},
    "SOL": {"mu": 4.5, "alpha": 0.90, "beta": 5.0},
    "BNB": {"mu": 2.5, "alpha": 0.81, "beta": 4.5},
    "XRP": {"mu": 2.5, "alpha": 0.81, "beta": 4.5},
    "DOGE": {"mu": 2.5, "alpha": 0.81, "beta": 4.5},
    "_DEFAULT": {"mu": 1.2, "alpha": 0.72, "beta": 4.0},
}

# -------------------------------------------------------------------------
# Persistent Rolling Memory Buffer (60 Snapshots per Symbol)
# -------------------------------------------------------------------------

class RollingMemoryBuffer:
    """
    Maintains a rolling history log of the last 60 market snapshots per symbol.
    Ensures metrics are NEVER wiped if a wall cancels.
    Tracks trade burst rhythm (e.g. bursts every 30s vs 3 mins).
    """
    def __init__(self, maxlen: int = 60):
        self.maxlen = maxlen
        self._history: Dict[str, deque] = {}
        self._last_walls: Dict[str, Dict[str, Any]] = {}
        self._burst_timestamps: Dict[str, deque] = {}
        self._canceled_walls_history: Dict[str, List[Dict[str, Any]]] = {}

    def _get_history(self, symbol: str) -> deque:
        if symbol not in self._history:
            self._history[symbol] = deque(maxlen=self.maxlen)
        return self._history[symbol]

    def _get_bursts(self, symbol: str) -> deque:
        if symbol not in self._burst_timestamps:
            self._burst_timestamps[symbol] = deque(maxlen=30)
        return self._burst_timestamps[symbol]

    def record_snapshot(self, symbol: str, metrics: Dict[str, Any]) -> Dict[str, Any]:
        """
        Appends a snapshot into the 60-slot rolling buffer.
        Detects wall cancellations and tracks trade burst rhythms.
        """
        now = time.time()
        sym = symbol.upper()
        history = self._get_history(sym)
        bursts = self._get_bursts(sym)

        # 1. Inspect Wall Changes & Detect Wall Cancellations
        current_bid_wall = metrics.get("major_bid_wall", {})
        current_ask_wall = metrics.get("major_ask_wall", {})

        last_known = self._last_walls.get(sym, {})
        last_bid = last_known.get("bid_wall")
        last_ask = last_known.get("ask_wall")

        canceled_events: List[Dict[str, Any]] = []

        # Check if previous real bid wall vanished or shrank > 50%
        if last_bid and last_bid.get("qty", 0) > 0 and last_bid.get("status") in ["CONFIRMED_REAL", "STABLE"]:
            bid_px = last_bid.get("price", 0.0)
            curr_bid_px = current_bid_wall.get("price", 0.0)
            curr_bid_qty = current_bid_wall.get("qty", 0.0)

            # Check if wall price moved or size dropped WITHOUT absorption (real pull)
            is_absorbed = (abs(curr_bid_px - bid_px) <= 0.05 and current_bid_wall.get("absorbed_qty", 0) > 0)
            if not is_absorbed and (abs(curr_bid_px - bid_px) > 0.05 or curr_bid_qty < (last_bid["qty"] * 0.5)):
                cancel_event = {
                    "wall_side": "BID",
                    "price": bid_px,
                    "previous_qty": last_bid["qty"],
                    "lifetime_sec": last_bid.get("age_seconds", 0),
                    "canceled_at": now,
                    "reason": "WALL_VANISHED_OR_SHRUNK_OVER_50PCT"
                }
                canceled_events.append(cancel_event)
                if sym not in self._canceled_walls_history:
                    self._canceled_walls_history[sym] = []
                self._canceled_walls_history[sym].append(cancel_event)
                # Keep last 10 canceled walls
                self._canceled_walls_history[sym] = self._canceled_walls_history[sym][-10:]

        # Update last known walls
        self._last_walls[sym] = {
            "bid_wall": current_bid_wall.copy() if current_bid_wall else last_bid,
            "ask_wall": current_ask_wall.copy() if current_ask_wall else last_ask,
            "updated_at": now
        }

        # 2. Track Trade Burst Events
        # High burst triggered by high trades/sec, high RVOL, or HIGH_BURST clustering
        tps = metrics.get("trades_per_second", 0.0)
        clustering = metrics.get("bubble_clustering", "NORMAL")
        rvol = metrics.get("rvol_1m", 1.0)

        is_burst = (clustering == "HIGH_BURST" or tps >= 12.0 or rvol >= 1.8)
        if is_burst:
            # Avoid recording bursts within 5 seconds of the last recorded burst
            if not bursts or (now - bursts[-1]) >= 5.0:
                bursts.append(now)

        # 3. Compute Burst Rhythm Interval
        rhythm_info = self.calculate_burst_rhythm(sym)

        # 4. Snapshot record
        snapshot = {
            "timestamp": now,
            "mid_price": metrics.get("mid_price", 0.0),
            "microprice": metrics.get("microprice", 0.0),
            "skew_top10": metrics.get("skew_top10", 1.0),
            "net_delta": metrics.get("net_delta", 0.0),
            "delta_acceleration": metrics.get("delta_acceleration", 0.0),
            "absorption_index": metrics.get("absorption_index", 0.0),
            "trades_per_second": tps,
            "rvol_1m": rvol,
            "major_bid_wall": current_bid_wall,
            "major_ask_wall": current_ask_wall,
            "wall_break_hazard": metrics.get("wall_break_hazard", False),
            "toxic_sweep": metrics.get("toxic_sweep_in_progress", False)
        }
        history.append(snapshot)

        # Clean recent canceled walls (within last 60 seconds)
        recent_cancels = [
            c for c in self._canceled_walls_history.get(sym, [])
            if (now - c["canceled_at"]) <= 60.0
        ]
        self._canceled_walls_history[sym] = recent_cancels

        return {
            "buffer_depth": len(history),
            "burst_rhythm": rhythm_info["rhythm_label"],
            "avg_burst_interval_sec": rhythm_info["avg_interval_sec"],
            "total_bursts_logged": len(bursts),
            "time_since_last_burst_sec": rhythm_info["time_since_last_burst_sec"],
            "recent_canceled_walls": recent_cancels,
            "has_recent_bid_wall_pull": any(c["wall_side"] == "BID" for c in recent_cancels),
            "last_known_bid_wall": self._last_walls[sym].get("bid_wall"),
            "last_known_ask_wall": self._last_walls[sym].get("ask_wall")
        }

    def calculate_burst_rhythm(self, symbol: str) -> Dict[str, Any]:
        """
        Calculates trade burst interval rhythm (e.g. bursts every 30s vs 3 mins).
        """
        sym = symbol.upper()
        bursts = list(self._get_bursts(sym))
        now = time.time()

        if not bursts:
            return {
                "rhythm_label": "QUIET_CONTINUOUS",
                "avg_interval_sec": 0.0,
                "time_since_last_burst_sec": 999.0
            }

        time_since_last = round(now - bursts[-1], 1)

        if len(bursts) < 2:
            return {
                "rhythm_label": "INITIAL_BURST_RECORDED",
                "avg_interval_sec": 0.0,
                "time_since_last_burst_sec": time_since_last
            }

        # Calculate deltas between consecutive bursts
        intervals = [bursts[i] - bursts[i - 1] for i in range(1, len(bursts))]
        avg_interval = sum(intervals) / len(intervals)

        if avg_interval <= 45.0:
            label = "BURSTS_EVERY_30S"
        elif avg_interval <= 100.0:
            label = "BURSTS_EVERY_1M"
        elif avg_interval <= 220.0:
            label = "BURSTS_EVERY_3M"
        else:
            label = "SPORADIC_BURSTS"

        return {
            "rhythm_label": label,
            "avg_interval_sec": round(avg_interval, 1),
            "time_since_last_burst_sec": time_since_last
        }

    def get_history(self, symbol: str) -> List[Dict[str, Any]]:
        """Returns the list of recorded snapshots for a symbol."""
        return list(self._get_history(symbol.upper()))

    def clear(self, symbol: Optional[str] = None):
        """Clears buffer for testing or reset."""
        if symbol:
            sym = symbol.upper()
            if sym in self._history:
                self._history[sym].clear()
            if sym in self._burst_timestamps:
                self._burst_timestamps[sym].clear()
            if sym in self._canceled_walls_history:
                self._canceled_walls_history[sym].clear()
            if sym in self._last_walls:
                del self._last_walls[sym]
        else:
            self._history.clear()
            self._burst_timestamps.clear()
            self._canceled_walls_history.clear()
            self._last_walls.clear()

# Global Singleton Rolling Memory Buffer
_GLOBAL_ROLLING_BUFFER = RollingMemoryBuffer(maxlen=60)

def get_rolling_buffer() -> RollingMemoryBuffer:
    """Returns the global persistent rolling memory buffer."""
    return _GLOBAL_ROLLING_BUFFER

def update_rolling_memory(symbol: str, metrics: Dict[str, Any]) -> Dict[str, Any]:
    """Helper to record snapshot into the global rolling memory buffer."""
    return _GLOBAL_ROLLING_BUFFER.record_snapshot(symbol, metrics)

# -------------------------------------------------------------------------
# Pillar 1: Orderbook Microstructure & L2 Metrics
# -------------------------------------------------------------------------

def calculate_order_book_skew(bids: List[List[float]], asks: List[List[float]]) -> Dict[str, float]:
    """
    Computes Order Book Skew Ratio (OFI) across top 5, 10, 20 ticks.
    Skew = sum(Bids) / sum(Asks).
    > 2.0 = Strong Bid Pressure | < 0.5 = Strong Ask Pressure.
    """
    if not bids or not asks:
        return {"skew_top5": 1.0, "skew_top10": 1.0, "skew_top20": 1.0, "bid_vol_top10": 0.0, "ask_vol_top10": 0.0}

    def sum_vol(book: List[List[float]], n: int) -> float:
        return sum(x[1] for x in book[:n])

    bid5 = sum_vol(bids, 5)
    ask5 = sum_vol(asks, 5)
    bid10 = sum_vol(bids, 10)
    ask10 = sum_vol(asks, 10)
    bid20 = sum_vol(bids, 20)
    ask20 = sum_vol(asks, 20)

    skew5 = round(bid5 / ask5, 2) if ask5 > 0 else 9.99
    skew10 = round(bid10 / ask10, 2) if ask10 > 0 else 9.99
    skew20 = round(bid20 / ask20, 2) if ask20 > 0 else 9.99

    return {
        "skew_top5": skew5,
        "skew_top10": skew10,
        "skew_top20": skew20,
        "bid_vol_top10": round(bid10, 2),
        "ask_vol_top10": round(ask10, 2)
    }

def calculate_microprice(bids: List[List[float]], asks: List[List[float]]) -> Dict[str, float]:
    """
    Computes Volume-Weighted Microprice (Fair Value) from top of book.
    Microprice = (P_bid * Q_ask + P_ask * Q_bid) / (Q_bid + Q_ask)
    Positive spread deviation implies institutional buy pressure.
    """
    if not bids or not asks:
        return {"microprice": 0.0, "mid_price": 0.0, "spread": 0.0, "spread_deviation_bps": 0.0}

    best_bid, bid_qty = bids[0][0], bids[0][1]
    best_ask, ask_qty = asks[0][0], asks[0][1]
    mid = (best_bid + best_ask) / 2.0
    spread = best_ask - best_bid

    tot_qty = bid_qty + ask_qty
    if tot_qty > 0:
        micro = (best_bid * ask_qty + best_ask * bid_qty) / tot_qty
    else:
        micro = mid

    dev_bps = ((micro - mid) / mid) * 10000 if mid > 0 else 0.0

    def _round_dyn(p: float) -> float:
        if p >= 100:
            return round(p, 2)
        elif p >= 1:
            return round(p, 4)
        elif p >= 0.001:
            return round(p, 6)
        else:
            return round(p, 8)

    return {
        "microprice": _round_dyn(micro),
        "mid_price": _round_dyn(mid),
        "spread": _round_dyn(spread),
        "spread_deviation_bps": round(dev_bps, 2)
    }

def analyze_resting_walls(symbol: str, bids: List[List[float]], asks: List[List[float]]) -> Dict[str, Any]:
    """
    Identifies major institutional resting bid/ask walls within 1.5% of price.
    Calculates Wall Persistence / Age (seconds) and flags spoofing/flashing orders.
    Preserves historical walls even if current book dips.
    """
    if not bids or not asks:
        return {}

    mid = (bids[0][0] + asks[0][0]) / 2.0
    # Average level size for baseline
    avg_bid_sz = sum(x[1] for x in bids[:30]) / max(1, min(30, len(bids)))
    avg_ask_sz = sum(x[1] for x in asks[:30]) / max(1, min(30, len(asks)))

    # Find maximum bid wall and ask wall (threshold >= 2.2x average)
    major_bids = [x for x in bids if x[1] >= avg_bid_sz * 2.2 and abs(x[0] - mid)/mid <= 0.015]
    major_asks = [x for x in asks if x[1] >= avg_ask_sz * 2.2 and abs(x[0] - mid)/mid <= 0.015]

    top_bid_wall = max(major_bids, key=lambda x: x[1]) if major_bids else bids[0]
    top_ask_wall = max(major_asks, key=lambda x: x[1]) if major_asks else asks[0]

    now = time.time()
    cache_key_bid = f"{symbol}_bid_{round(top_bid_wall[0], 2)}"
    cache_key_ask = f"{symbol}_ask_{round(top_ask_wall[0], 2)}"

    # Tick size estimate
    tick_size = round(abs(bids[0][0] - bids[1][0]), 4) if len(bids) > 1 else 0.01

    # Track persistence and cumulative absorbed volume (immune to partial fills)
    if cache_key_bid not in _WALL_CACHE:
        _WALL_CACHE[cache_key_bid] = {
            "first_seen": now, "last_seen": now, "max_qty": top_bid_wall[1],
            "last_qty": top_bid_wall[1], "absorbed_qty": 0.0
        }
    else:
        prev_bq = _WALL_CACHE[cache_key_bid].get("last_qty", top_bid_wall[1])
        bid_dist_ticks = abs(top_bid_wall[0] - bids[0][0]) / max(1e-6, tick_size) if len(bids) > 0 else 0
        if top_bid_wall[1] < prev_bq and bid_dist_ticks <= 2.0:
            _WALL_CACHE[cache_key_bid]["absorbed_qty"] = _WALL_CACHE[cache_key_bid].get("absorbed_qty", 0.0) + (prev_bq - top_bid_wall[1])
        _WALL_CACHE[cache_key_bid]["last_seen"] = now
        _WALL_CACHE[cache_key_bid]["max_qty"] = max(_WALL_CACHE[cache_key_bid]["max_qty"], top_bid_wall[1])
        _WALL_CACHE[cache_key_bid]["last_qty"] = top_bid_wall[1]

    if cache_key_ask not in _WALL_CACHE:
        _WALL_CACHE[cache_key_ask] = {
            "first_seen": now, "last_seen": now, "max_qty": top_ask_wall[1],
            "last_qty": top_ask_wall[1], "absorbed_qty": 0.0
        }
    else:
        prev_aq = _WALL_CACHE[cache_key_ask].get("last_qty", top_ask_wall[1])
        ask_dist_ticks = abs(top_ask_wall[0] - asks[0][0]) / max(1e-6, tick_size) if len(asks) > 0 else 0
        if top_ask_wall[1] < prev_aq and ask_dist_ticks <= 2.0:
            _WALL_CACHE[cache_key_ask]["absorbed_qty"] = _WALL_CACHE[cache_key_ask].get("absorbed_qty", 0.0) + (prev_aq - top_ask_wall[1])
        _WALL_CACHE[cache_key_ask]["last_seen"] = now
        _WALL_CACHE[cache_key_ask]["max_qty"] = max(_WALL_CACHE[cache_key_ask]["max_qty"], top_ask_wall[1])
        _WALL_CACHE[cache_key_ask]["last_qty"] = top_ask_wall[1]

    bid_age_sec = int(now - _WALL_CACHE[cache_key_bid]["first_seen"])
    ask_age_sec = int(now - _WALL_CACHE[cache_key_ask]["first_seen"])

    max_bid_qty = _WALL_CACHE[cache_key_bid]["max_qty"]
    bid_absorbed = _WALL_CACHE[cache_key_bid].get("absorbed_qty", 0.0)
    bid_dist_ticks = abs(top_bid_wall[0] - bids[0][0]) / max(1e-6, tick_size) if len(bids) > 0 else 0
    if bid_dist_ticks <= 1.5:
        bid_pull_pct = 0.0
    else:
        unacc_b = max(0.0, (max_bid_qty - top_bid_wall[1]) - bid_absorbed)
        bid_pull_pct = round((unacc_b / max_bid_qty) * 100.0, 1) if max_bid_qty > 0 else 0.0

    max_ask_qty = _WALL_CACHE[cache_key_ask]["max_qty"]
    ask_absorbed = _WALL_CACHE[cache_key_ask].get("absorbed_qty", 0.0)
    ask_dist_ticks = abs(top_ask_wall[0] - asks[0][0]) / max(1e-6, tick_size) if len(asks) > 0 else 0
    if ask_dist_ticks <= 1.5:
        ask_pull_pct = 0.0
    else:
        unacc_a = max(0.0, (max_ask_qty - top_ask_wall[1]) - ask_absorbed)
        ask_pull_pct = round((unacc_a / max_ask_qty) * 100.0, 1) if max_ask_qty > 0 else 0.0

    # Classification: Age >= 45s -> Real Institutional Shelf
    bid_status = "CONFIRMED_REAL" if bid_age_sec >= 45 else ("STABLE" if bid_age_sec >= 15 else "NEW_OR_FLASHING")
    ask_status = "CONFIRMED_REAL" if ask_age_sec >= 45 else ("STABLE" if ask_age_sec >= 15 else "NEW_OR_FLASHING")

    # Tick size estimate
    tick_size = round(abs(bids[0][0] - bids[1][0]), 4) if len(bids) > 1 else 0.01

    return {
        "major_bid_wall": {
            "price": top_bid_wall[0],
            "qty": round(top_bid_wall[1], 2),
            "multiple_of_avg": round(top_bid_wall[1] / max(0.001, avg_bid_sz), 1),
            "distance_pct": round(((top_bid_wall[0] - mid) / mid) * 100, 2),
            "age_seconds": bid_age_sec,
            "status": bid_status,
            "pull_pct": bid_pull_pct,
            "absorbed_qty": round(bid_absorbed, 2),
            "absorption_ratio": round(bid_absorbed / max(1e-3, max_bid_qty), 2)
        },
        "major_ask_wall": {
            "price": top_ask_wall[0],
            "qty": round(top_ask_wall[1], 2),
            "multiple_of_avg": round(top_ask_wall[1] / max(0.001, avg_ask_sz), 1),
            "distance_pct": round(((top_ask_wall[0] - mid) / mid) * 100, 2),
            "age_seconds": ask_age_sec,
            "status": ask_status,
            "pull_pct": ask_pull_pct,
            "absorbed_qty": round(ask_absorbed, 2),
            "absorption_ratio": round(ask_absorbed / max(1e-3, max_ask_qty), 2)
        },
        "estimated_tick_size": tick_size
    }

# -------------------------------------------------------------------------
# Microprice Divergence Trap (WALL_BREAK_HAZARD)
# -------------------------------------------------------------------------

def detect_microprice_divergence_trap(
    micro_metrics: Dict[str, float],
    wall_metrics: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Microprice Divergence Trap:
    If P_micro < Mid while a large bid wall is resting -> Flag WALL_BREAK_HAZARD (veto long).
    If P_micro > Mid while a large ask wall is resting -> Flag ASK_WALL_BREAK_HAZARD (veto short).

    Rationale: When aggressive selling overwhelms best bid queue, Microprice tilts below Mid
    despite a resting bid shelf beneath. This divergence indicates the wall is being penetrated
    or is about to cancel, causing a 'trapdoor flush'.
    """
    microprice = micro_metrics.get("microprice", 0.0)
    mid_price = micro_metrics.get("mid_price", 0.0)
    bid_wall = wall_metrics.get("major_bid_wall", {})
    ask_wall = wall_metrics.get("major_ask_wall", {})

    wall_break_hazard = False
    ask_wall_break_hazard = False
    reasons = []

    # Check Bid Wall Break Hazard (Veto Long) - only when price is actively testing the wall (<= 0.20% / ~20 bps)
    if bid_wall and bid_wall.get("multiple_of_avg", 0) >= 1.5 and abs(bid_wall.get("distance_pct", 99)) <= 0.20:
        # Microprice leaning lower into the resting bid wall
        if microprice < mid_price - 1e-4:
            wall_break_hazard = True
            reasons.append(
                f"WALL_BREAK_HAZARD: Microprice (${microprice}) < Mid (${mid_price}) into resting Bid Wall "
                f"${bid_wall.get('price')} ({bid_wall.get('qty')} sz). Orderbook leaning down, high probability of wall collapse."
            )

    # Check Ask Wall Break Hazard (Veto Short) - only when price is actively testing the wall (<= 0.20% / ~20 bps)
    if ask_wall and ask_wall.get("multiple_of_avg", 0) >= 1.5 and abs(ask_wall.get("distance_pct", 99)) <= 0.20:
        # Microprice leaning higher into the resting ask wall
        if microprice > mid_price + 1e-4:
            ask_wall_break_hazard = True
            reasons.append(
                f"ASK_WALL_BREAK_HAZARD: Microprice (${microprice}) > Mid (${mid_price}) into resting Ask Wall "
                f"${ask_wall.get('price')} ({ask_wall.get('qty')} sz). Orderbook leaning up, high probability of upward squeeze."
            )

    return {
        "wall_break_hazard": wall_break_hazard,
        "ask_wall_break_hazard": ask_wall_break_hazard,
        "veto_long_divergence": wall_break_hazard,
        "veto_short_divergence": ask_wall_break_hazard,
        "hazard_reasons": reasons
    }

# -------------------------------------------------------------------------
# Sweep Velocity & Flow Toxicity Filter (TOXIC_SWEEP_IN_PROGRESS)
# -------------------------------------------------------------------------

def detect_sweep_velocity_and_toxicity(
    trades: List[Dict[str, Any]],
    tick_size: float = 0.01
) -> Dict[str, Any]:
    """
    Sweep Velocity & Flow Toxicity Filter:
    Detects if >= 4 ticks are swept in < 150ms -> Flags TOXIC_SWEEP_IN_PROGRESS.
    Computes sweep direction (BUY_SWEEP vs SELL_SWEEP) and ticks-per-second velocity.
    """
    if not trades or len(trades) < 2:
        return {
            "toxic_sweep_in_progress": False,
            "sweep_direction": "NONE",
            "ticks_swept": 0,
            "sweep_duration_ms": 0,
            "sweep_velocity_ticks_per_sec": 0.0,
            "toxicity_state": "BENIGN"
        }

    # Normalize trades chronologically (oldest to newest)
    sorted_trades = sorted(trades, key=lambda x: x["time"])
    t_latest = sorted_trades[-1]["time"]
    t_size = max(0.0001, tick_size)

    toxic_sweep = False
    max_ticks_swept = 0
    sweep_direction = "NONE"
    sweep_duration_ms = 0
    sweep_velocity = 0.0

    # Sliding window over trades within 150ms
    n = len(sorted_trades)
    for i in range(n):
        for j in range(i + 1, n):
            dt_ms = sorted_trades[j]["time"] - sorted_trades[i]["time"]
            if dt_ms > 150:
                break # exceeded 150ms window

            prices = [t["price"] for t in sorted_trades[i:j+1]]
            p_min, p_max = min(prices), max(prices)
            ticks = round((p_max - p_min) / t_size)

            if ticks >= 4 and ticks > max_ticks_swept:
                # Check recency: must be within last 4000ms of latest trade to be active
                is_active = (t_latest - sorted_trades[j]["time"]) <= 4000
                if is_active:
                    toxic_sweep = True
                    max_ticks_swept = ticks
                    sweep_duration_ms = max(1, dt_ms)
                    sweep_velocity = round((ticks / sweep_duration_ms) * 1000.0, 1)

                    # Determine direction
                    p_start = sorted_trades[i]["price"]
                    p_end = sorted_trades[j]["price"]
                    if p_end < p_start:
                        sweep_direction = "SELL_SWEEP"
                    elif p_end > p_start:
                        sweep_direction = "BUY_SWEEP"
                    else:
                        sell_vol = sum(t["size"] for t in sorted_trades[i:j+1] if t["side"] == "Sell")
                        buy_vol = sum(t["size"] for t in sorted_trades[i:j+1] if t["side"] == "Buy")
                        sweep_direction = "SELL_SWEEP" if sell_vol > buy_vol else "BUY_SWEEP"

    return {
        "toxic_sweep_in_progress": toxic_sweep,
        "sweep_direction": sweep_direction,
        "ticks_swept": max_ticks_swept,
        "sweep_duration_ms": sweep_duration_ms,
        "sweep_velocity_ticks_per_sec": sweep_velocity,
        "toxicity_state": "TOXIC_SWEEP_ACTIVE" if toxic_sweep else "BENIGN",
        "veto_counter_trend": toxic_sweep
    }

# -------------------------------------------------------------------------
# 1-Minute Microstructure & Momentum Matrix
# -------------------------------------------------------------------------

def calculate_1m_microstructure_matrix(
    klines: List[Dict[str, Any]],
    recent_trades: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    1-Minute Microstructure & Momentum Matrix:
    1. 1m Buy vs. Sell Volume Ratio & Dominance
    2. 1m RVOL (Relative Volume = Current 1m volume / 20-period average 1m volume)
    3. 1m Stochastic Oscillator (14-period Fast %K, %D)
    4. 1m Local High & Local Low (over last 15 candles)
    """
    default_matrix = {
        "buy_volume_1m": 0.0,
        "sell_volume_1m": 0.0,
        "buy_sell_ratio_1m": 1.0,
        "volume_dominance": "BALANCED",
        "current_1m_volume": 0.0,
        "avg_20_volume": 0.0,
        "rvol_1m": 1.0,
        "rvol_status": "NORMAL",
        "stoch_k_1m": 50.0,
        "stoch_d_1m": 50.0,
        "stoch_state": "NEUTRAL",
        "local_high_15m": 0.0,
        "local_low_15m": 0.0,
        "local_range_pct": 0.0,
        "dist_to_local_high_pct": 0.0,
        "dist_to_local_low_pct": 0.0,
        "range_position_pct": 50.0
    }

    if not klines:
        return default_matrix

    # Ensure chronological order (oldest to newest)
    sorted_klines = sorted(klines, key=lambda x: x["open_time"])
    latest_kline = sorted_klines[-1]
    curr_px = latest_kline.get("close", 0.0)

    # 1. 1m Buy vs. Sell Volume Ratio
    buy_vol = latest_kline.get("taker_buy_volume", 0.0)
    sell_vol = latest_kline.get("taker_sell_volume", 0.0)
    total_vol = latest_kline.get("volume", 0.0)

    # Fallback to recent_trades if kline volume breakdown is absent or equal split
    if (buy_vol == 0.0 and sell_vol == 0.0) and recent_trades:
        buy_vol = sum(t["size"] for t in recent_trades if t["side"] == "Buy")
        sell_vol = sum(t["size"] for t in recent_trades if t["side"] == "Sell")
        total_vol = buy_vol + sell_vol

    if sell_vol > 0:
        buy_sell_ratio = round(buy_vol / sell_vol, 2)
    elif buy_vol > 0:
        buy_sell_ratio = 9.99
    else:
        buy_sell_ratio = 1.0

    if buy_sell_ratio >= 1.2:
        vol_dominance = "BUYER_DOMINANT"
    elif buy_sell_ratio <= 0.8:
        vol_dominance = "SELLER_DOMINANT"
    else:
        vol_dominance = "BALANCED"

    # 2. 1m RVOL (Relative Volume: Current 1m volume / 20-period average 1m volume)
    prior_candles = sorted_klines[-21:-1] if len(sorted_klines) > 1 else []
    if prior_candles:
        avg_20_vol = sum(k.get("volume", 0.0) for k in prior_candles) / len(prior_candles)
    else:
        avg_20_vol = total_vol

    rvol = round(total_vol / max(1e-6, avg_20_vol), 2)

    if rvol >= 2.0:
        rvol_status = "HIGH_VOLUME_SURGE"
    elif rvol >= 1.2:
        rvol_status = "ABOVE_AVERAGE"
    elif rvol <= 0.6:
        rvol_status = "LOW_VOLUME_DROUGHT"
    else:
        rvol_status = "NORMAL"

    # 3. 1m Stochastic Oscillator (14-period Fast %K, %D)
    # Calculate %K for each candle in last 3 candles to compute 3-period %D
    stoch_k_values = []
    num_candles = len(sorted_klines)

    for offset in range(min(3, num_candles)):
        end_idx = num_candles - offset
        window = sorted_klines[max(0, end_idx - 14):end_idx]
        if window:
            window_low = min(k.get("low", 0.0) for k in window)
            window_high = max(k.get("high", 0.0) for k in window)
            c = window[-1].get("close", 0.0)
            denom = max(1e-6, window_high - window_low)
            k_val = max(0.0, min(100.0, ((c - window_low) / denom) * 100.0))
            stoch_k_values.append(k_val)

    stoch_k = stoch_k_values[0] if stoch_k_values else 50.0
    stoch_d = sum(stoch_k_values) / len(stoch_k_values) if stoch_k_values else stoch_k

    if stoch_k > stoch_d and stoch_k < 40.0:
        stoch_state = "BULLISH_REVERSAL_CROSS"
    elif stoch_k < stoch_d and stoch_k > 60.0:
        stoch_state = "BEARISH_REVERSAL_CROSS"
    elif stoch_k <= 20.0:
        stoch_state = "OVERSOLD"
    elif stoch_k >= 80.0:
        stoch_state = "OVERBOUGHT"
    else:
        stoch_state = "NEUTRAL"

    # 4. 1m Local High & Local Low (over last 15 candles)
    last_15 = sorted_klines[-15:]
    local_high = max(k.get("high", 0.0) for k in last_15)
    local_low = min(k.get("low", 0.0) for k in last_15)
    local_range_pct = round(((local_high - local_low) / max(1e-6, local_low)) * 100.0, 2)

    dist_to_high_pct = round(((local_high - curr_px) / max(1e-6, curr_px)) * 100.0, 2)
    dist_to_low_pct = round(((curr_px - local_low) / max(1e-6, curr_px)) * 100.0, 2)
    range_pos_pct = round(((curr_px - local_low) / max(1e-6, local_high - local_low)) * 100.0, 1)

    return {
        "buy_volume_1m": round(buy_vol, 2),
        "sell_volume_1m": round(sell_vol, 2),
        "buy_sell_ratio_1m": buy_sell_ratio,
        "volume_dominance": vol_dominance,
        "current_1m_volume": round(total_vol, 2),
        "avg_20_volume": round(avg_20_vol, 2),
        "rvol_1m": rvol,
        "rvol_status": rvol_status,
        "stoch_k_1m": round(stoch_k, 2),
        "stoch_d_1m": round(stoch_d, 2),
        "stoch_state": stoch_state,
        "local_high_15m": round(local_high, 4),
        "local_low_15m": round(local_low, 4),
        "local_range_pct": local_range_pct,
        "dist_to_local_high_pct": dist_to_high_pct,
        "dist_to_local_low_pct": dist_to_low_pct,
        "range_position_pct": max(0.0, min(100.0, range_pos_pct))
    }

# -------------------------------------------------------------------------
# Tape, Delta & Iceberg Forensics
# -------------------------------------------------------------------------

def analyze_tape_and_delta(trades: List[Dict[str, Any]], sym: str = "BTC") -> Dict[str, Any]:
    """
    Computes:
    - Net Taker Delta & CVD
    - Effort vs. Result (Absorption Index = Taker Vol / Ticks Displaced)
    - Delta Acceleration (d²Δ/dt²) across trade slices
    - Relative Bubble Volume Clustering
    - Delta Flip Detection
    """
    if not trades:
        return {
            "net_delta": 0.0,
            "buy_volume": 0.0,
            "sell_volume": 0.0,
            "absorption_index": 0.0,
            "delta_acceleration": 0.0,
            "delta_state": "NEUTRAL",
            "bubble_clustering": "NORMAL",
            "trades_per_second": 0.0,
            "recent_trades_count": 0,
            "displacement_efficiency": 0.0,
            "displacement_regime": "DE_DATA_MISSING",
            "displacement_label": "⚠️ DE DATA MISSING (NO TAPE PRINTS)",
            "de_norm": 0.0,
            "disp_bps": 0.0,
            "range_bps": 0.0,
            "tot_usd_vol": 0.0,
            "rvol": 0.0,
            "de_components": "DE: N/A | ΔP: 0.0 bps | Range: 0.0 bps | Vol: $0.00M (FEED MISSING)"
        }

    # Ensure chronological order (oldest to newest) for robust delta acceleration & flip detection
    trades_sorted = sorted(trades, key=lambda x: x.get("time", 0))

    # Total volume & delta
    buy_vol = sum(t["size"] for t in trades_sorted if t["side"] == "Buy")
    sell_vol = sum(t["size"] for t in trades_sorted if t["side"] == "Sell")
    tot_vol = buy_vol + sell_vol
    net_delta = buy_vol - sell_vol

    # Price displacement across the trade window
    prices = [t["price"] for t in trades_sorted]
    p_high, p_low = max(prices), min(prices)
    disp = abs(trades_sorted[-1]["price"] - trades_sorted[0]["price"]) if trades_sorted else 0.0
    mid_px = (trades_sorted[-1]["price"] + trades_sorted[0]["price"]) / 2.0 if trades_sorted else 1.0

    # Effort vs Result: High volume with zero displacement = 100% absorption
    absorption_idx = round(tot_vol / max(0.01, disp * 100), 1)

    # Split trades into two chronological halves to measure Delta Acceleration (d²Δ/dt²) & Tape Momentum
    half = len(trades_sorted) // 2
    older_half = trades_sorted[:half]
    recent_half = trades_sorted[half:]

    buy_recent = sum(t["size"] for t in recent_half if t["side"] == "Buy")
    buy_older = sum(t["size"] for t in older_half if t["side"] == "Buy")
    sell_recent = sum(t["size"] for t in recent_half if t["side"] == "Sell")
    sell_older = sum(t["size"] for t in older_half if t["side"] == "Sell")

    delta_recent = buy_recent - sell_recent
    delta_older = buy_older - sell_older

    delta_accel = round(delta_recent - delta_older, 2)

    # Classify CVD Momentum (Second Derivative / Delta Acceleration)
    if delta_recent < 0:
        if delta_accel > 0:
            cvd_momentum = "SELLS_BRAKING"
            cvd_label = "[🛑 SELLS SLAMMING BRAKES - BOUNCE LOADING]"
        else:
            cvd_momentum = "SELLS_ACCELERATING"
            cvd_label = "[🚨 SELLS SPEEDING UP - DUMP EXPANDING]"
    elif delta_recent > 0:
        if delta_accel > 0:
            cvd_momentum = "BUYS_ACCELERATING"
            cvd_label = "[🚀 BUYS SPEEDING UP - EXPANSION]"
        else:
            cvd_momentum = "BUYS_BRAKING"
            cvd_label = "[📉 BUYS SLAMMING BRAKES - EXHAUSTION]"
    else:
        cvd_momentum = "BALANCED"
        cvd_label = "[⚖️ BALANCED MOMENTUM]"

    # Delta Flip detection
    if delta_older < 0 and delta_recent > 0:
        delta_state = "BULLISH_DELTA_FLIP"
    elif delta_older > 0 and delta_recent < 0:
        delta_state = "BEARISH_DELTA_FLIP"
    elif net_delta > 0:
        delta_state = "BUYER_DOMINANT"
    else:
        delta_state = "SELLER_DOMINANT"

    # 5-Tier Tape Pace & Bubble Clustering (trades per second)
    time_span_ms = max(1, abs(trades_sorted[-1]["time"] - trades_sorted[0]["time"])) if len(trades_sorted) > 1 else 1
    trades_per_sec = len(trades_sorted) / (time_span_ms / 1000.0)
    tps = round(trades_per_sec, 1)

    if tps >= 60.0:
        tape_pace_status = "FRENZY_CASCADE"
        tape_pace_label = f"[🚨 FRENZY CASCADE: {int(tps)}/sec]"
        tape_pace_color = "#ff1744"
        clustering = "HIGH_BURST"
    elif tps >= 30.0:
        tape_pace_status = "HIGH_BURST"
        tape_pace_label = f"[🔥 HIGH BURST: {int(tps)}/sec]"
        tape_pace_color = "#00e676"
        clustering = "HIGH_BURST"
    elif tps >= 15.0:
        tape_pace_status = "HEATING_UP"
        tape_pace_label = f"[⚡ HEATING UP: {int(tps)}/sec]"
        tape_pace_color = "#f59e0b"
        clustering = "MODERATE"
    elif tps >= 4.0:
        tape_pace_status = "STEADY_FLOW"
        tape_pace_label = f"[⚖️ STEADY FLOW: {int(tps)}/sec]"
        tape_pace_color = "#00e5ff"
        clustering = "MODERATE"
    else:
        tape_pace_status = "DEAD_DRIFTING"
        tape_pace_label = f"[💤 DEAD / DRIFTING: {max(1, int(tps))}/sec]"
        tape_pace_color = "#9ca3af"
        clustering = "LOW_DRIFT" 

    # Calibrated Displacement Efficiency (DE_norm): bps per 1.0x Rolling RVOL
    disp_bps = (disp / mid_px) * 10000.0 if mid_px > 0 else 0.0
    range_bps = ((p_high - p_low) / mid_px) * 10000.0 if mid_px > 0 else 0.0
    tot_usd_vol = tot_vol * mid_px

    # 1. Update rolling volume baseline per symbol (EWMA alpha=0.05)
    clean_s = sym.upper().replace("USDT", "").replace("PERP", "")
    prev_vol = _COIN_ROLLING_VOL.get(clean_s, 0.0)
    if prev_vol <= 0.0:
        rolling_avg_vol = max(tot_usd_vol, 50000.0)
    else:
        rolling_avg_vol = 0.95 * prev_vol + 0.05 * max(tot_usd_vol, 1000.0)
    _COIN_ROLLING_VOL[clean_s] = rolling_avg_vol

    # 2. Dynamic coin-relative turnover floor
    if clean_s in ("BTC", "ETH"):
        coin_floor = 50000.0
    elif clean_s in ("SOL", "BNB"):
        coin_floor = 20000.0
    else:
        coin_floor = 5000.0
    turnover_floor = max(coin_floor, 0.05 * rolling_avg_vol)

    # 3. Handle data missing / low liquidity idle below turnover floor
    if tot_usd_vol <= 0.0:
        disp_efficiency = 0.0
        disp_regime = "DE_DATA_MISSING"
        disp_label = "⚠️ DE DATA MISSING (ZERO VOLUME)"
        rvol = 0.0
        de_comp = "DE: N/A | ΔP: 0.0 bps | Range: 0.0 bps | Vol: $0.00M (FEED MISSING)"
    elif tot_usd_vol < turnover_floor:
        disp_efficiency = 0.0
        disp_regime = "LOW_LIQUIDITY_IDLE"
        disp_label = "💤 LOW LIQUIDITY IDLE (BELOW TURNOVER FLOOR)"
        rvol = round(tot_usd_vol / max(1.0, rolling_avg_vol), 2)
        de_comp = f"DE: N/A | ΔP: {disp_bps:+.1f} bps | Range: {range_bps:.1f} bps | Vol: ${tot_usd_vol/1e3:.1f}k (BELOW FLOOR)"
    else:
        rvol = max(0.05, tot_usd_vol / max(1.0, rolling_avg_vol))
        raw_de = round(disp_bps / rvol, 3)
        disp_efficiency = raw_de

        # Record in rolling buffer for per-coin percentile bands
        de_buf = _COIN_DE_BUFFER.setdefault(clean_s, deque(maxlen=288))
        de_buf.append(raw_de)

        # Range / Wick check (mean-reversion guard)
        is_volatile_wick = (range_bps > 15.0 and range_bps >= 2.5 * max(1.0, disp_bps))

        if is_volatile_wick:
            disp_regime = "VOLATILE_WICK"
            disp_label = "⚡ VOLATILE WICK (MEAN-REVERTING CHOP)"
        elif len(de_buf) >= 30:
            s_buf = sorted(de_buf)
            n = len(s_buf)
            p25 = s_buf[int(0.25 * n)]
            p75 = s_buf[int(0.75 * n)]
            p95 = s_buf[int(0.95 * n)]

            if raw_de < p25:
                disp_regime = "WALL_HOLDING"
                disp_label = f"🛡️ WALL HOLDING (SOAKING FLOW • <p25={p25:.1f})"
            elif raw_de <= p75:
                disp_regime = "BALANCED"
                disp_label = f"⚖️ BALANCED AUCTION (p25-p75)"
            elif raw_de <= p95:
                disp_regime = "ELEVATED_SLIPPAGE"
                disp_label = f"⚠️ ELEVATED SLIPPAGE (p75-p95)"
            else:
                disp_regime = "AIR_POCKET"
                disp_label = f"🕳️ THIN BOOK (AIR POCKET • >p95={p95:.1f})"
        else:
            # Calibrated baseline fallback during warmup
            if raw_de < 3.0:
                disp_regime = "WALL_HOLDING"
                disp_label = "🛡️ WALL HOLDING (SOAKING FLOW)"
            elif raw_de <= 15.0:
                disp_regime = "BALANCED"
                disp_label = "⚖️ BALANCED AUCTION"
            elif raw_de <= 35.0:
                disp_regime = "ELEVATED_SLIPPAGE"
                disp_label = "⚠️ ELEVATED SLIPPAGE"
            else:
                disp_regime = "AIR_POCKET"
                disp_label = "🕳️ THIN BOOK (AIR POCKET / VACUUM)"

        de_comp = f"DE: {raw_de:.2f}x | ΔP: {disp_bps:+.1f} bps | Range: {range_bps:.1f} bps | Vol: ${tot_usd_vol/1e6:.2f}M ({rvol:.1f}x RVOL)"

    return {
        "buy_volume": round(buy_vol, 2),
        "sell_volume": round(sell_vol, 2),
        "net_delta": round(net_delta, 2),
        "delta_state": delta_state,
        "absorption_index": absorption_idx,
        "displacement_efficiency": disp_efficiency,
        "displacement_regime": disp_regime,
        "displacement_label": disp_label,
        "de_norm": disp_efficiency,
        "disp_bps": round(disp_bps, 2),
        "range_bps": round(range_bps, 2),
        "tot_usd_vol": round(tot_usd_vol, 2),
        "rvol": round(rvol, 2),
        "de_components": de_comp,
        "delta_acceleration": delta_accel,
        "cvd_momentum": cvd_momentum,
        "cvd_label": cvd_label,
        "tape_pace_status": tape_pace_status,
        "tape_pace_label": tape_pace_label,
        "tape_pace_color": tape_pace_color,
        "trades_per_second": tps,
        "bubble_clustering": clustering,
        "recent_trades_count": len(trades_sorted)
    }

def detect_iceberg_and_spoofing(
    trades: List[Dict[str, Any]],
    bids: List[List[float]],
    asks: List[List[float]]
) -> Dict[str, Any]:
    """
    Calculates Stop & Iceberg (SI) Reload Ratio and Avellaneda-Stoikov Inventory Skew:
    - SI Reload Ratio: V_executed at price / V_visible on DOM
    - Ratio >= 3.5 indicates hidden institutional iceberg reloading.
    """
    if not trades or not bids or not asks:
        return {"iceberg_detected": False, "iceberg_side": "NONE", "reload_ratio": 1.0}

    # Group executed volume by price tick
    vol_by_price: Dict[float, float] = {}
    for t in trades:
        px = round(t["price"], 3)
        vol_by_price[px] = vol_by_price.get(px, 0.0) + t["size"]

    max_px, max_vol = max(vol_by_price.items(), key=lambda x: x[1])

    # Dynamic tick tolerance matching: adapt to coin price and tick scale (BTC/ETH vs Altcoins)
    tick_sz = 0.5 if max_px > 10000 else (0.01 if max_px > 100 else (0.001 if max_px > 1 else max_px * 0.0002))
    tick_tol = max(0.01, tick_sz * 1.5, max_px * 0.00015)

    # Compare with visible depth at that price level
    visible_qty = 1.0
    side = "NONE"
    for p, q in bids[:15]:
        if abs(p - max_px) <= tick_tol:
            visible_qty = max(1.0, q)
            side = "BID_ICEBERG"
            break
    if side == "NONE":
        for p, q in asks[:15]:
            if abs(p - max_px) <= tick_tol:
                visible_qty = max(1.0, q)
                side = "ASK_ICEBERG"
                break

    reload_ratio = round(max_vol / visible_qty, 2)
    is_iceberg = reload_ratio >= 3.5

    return {
        "iceberg_detected": is_iceberg,
        "iceberg_side": side if is_iceberg else "NONE",
        "reload_price": max_px,
        "executed_vol_at_price": round(max_vol, 2),
        "reload_ratio": reload_ratio
    }

# -------------------------------------------------------------------------
# Directional VPIN Engine (Volume-Synchronized Probability of Toxicity)
# -------------------------------------------------------------------------

def calculate_directional_vpin(
    trades: List[Dict[str, Any]],
    bucket_size: float = 0.0,
    n_buckets: int = 20
) -> Dict[str, Any]:
    """
    Computes Volume-Synchronized Probability of Toxicity (VPIN) with Directional Flow:
    1. Groups executed trades chronologically into volume buckets V.
    2. Measures volume toxicity: VPIN = sum(|V_buy - V_sell|) / (N * V).
    3. Measures directional net drift: dir_net = sum(V_buy - V_sell) / (N * V).
    4. Categorizes into institutional regimes:
       - TOXIC_BUY_RUNAWAY (Whale aggressive sweep into asks)
       - TOXIC_SELL_CASCADE (Whale dumping into bids)
       - HIGH_TOXICITY_CHURN (Two-way institutional battle)
       - MODERATE_FLOW / BENIGN_FLOW (Safe scalping conditions)
    """
    if not trades or len(trades) < 2:
        return {
            "vpin_pct": 25.0,
            "toxicity_status": "BENIGN_FLOW",
            "directional_bias": "NEUTRAL",
            "is_toxic": False,
            "vpin_raw": 0.25,
            "dir_net": 0.0
        }

    total_vol = sum(t.get("size", t.get("qty", 0.0)) for t in trades)
    if total_vol <= 0:
        return {
            "vpin_pct": 25.0,
            "toxicity_status": "BENIGN_FLOW",
            "directional_bias": "NEUTRAL",
            "is_toxic": False,
            "vpin_raw": 0.25,
            "dir_net": 0.0
        }

    # Determine bucket size dynamically if not provided
    if bucket_size <= 0:
        bucket_size = max(0.001, total_vol / max(1, n_buckets))

    # Chronological trade sequence
    sorted_trades = sorted(trades, key=lambda x: x.get("time", 0))

    buckets: List[Tuple[float, float]] = []
    cur_b = 0.0
    cur_s = 0.0
    cur_rem = bucket_size

    for t in sorted_trades:
        sz = float(t.get("size", t.get("qty", 0.0)))
        if sz <= 0:
            continue
        side = str(t.get("side", "")).lower()
        is_buy = side in ("buy", "b", "taker_buy")

        while sz > 0:
            fill = min(sz, cur_rem)
            if is_buy:
                cur_b += fill
            else:
                cur_s += fill
            sz -= fill
            cur_rem -= fill

            if cur_rem <= 1e-7:
                buckets.append((cur_b, cur_s))
                cur_b = 0.0
                cur_s = 0.0
                cur_rem = bucket_size

    if not buckets and (cur_b + cur_s) > 0:
        buckets.append((cur_b, cur_s))

    recent_buckets = buckets[-n_buckets:]
    if not recent_buckets:
        return {
            "vpin_pct": 25.0,
            "toxicity_status": "BENIGN_FLOW",
            "directional_bias": "NEUTRAL",
            "is_toxic": False,
            "vpin_raw": 0.25,
            "dir_net": 0.0
        }

    denom = sum(b[0] + b[1] for b in recent_buckets)
    if denom <= 0:
        denom = 1.0

    abs_imb = sum(abs(b[0] - b[1]) for b in recent_buckets)
    dir_imb = sum(b[0] - b[1] for b in recent_buckets)

    vpin_raw = min(1.0, max(0.0, abs_imb / denom))
    dir_net = max(-1.0, min(1.0, dir_imb / denom))
    vpin_pct = round(vpin_raw * 100.0, 1)

    if vpin_raw >= 0.70 and dir_net >= 0.20:
        status = "TOXIC_BUY_RUNAWAY"
        bias = "BULLISH"
    elif vpin_raw >= 0.70 and dir_net <= -0.20:
        status = "TOXIC_SELL_CASCADE"
        bias = "BEARISH"
    elif vpin_raw >= 0.65:
        status = "HIGH_TOXICITY_CHURN"
        bias = "NEUTRAL"
    elif vpin_raw >= 0.40:
        status = "MODERATE_FLOW"
        bias = "BULLISH" if dir_net > 0 else ("BEARISH" if dir_net < 0 else "NEUTRAL")
    else:
        status = "BENIGN_FLOW"
        bias = "NEUTRAL"

    return {
        "vpin_pct": vpin_pct,
        "toxicity_status": status,
        "directional_bias": bias,
        "is_toxic": vpin_raw >= 0.70,
        "vpin_raw": round(vpin_raw, 3),
        "dir_net": round(dir_net, 3)
    }

# -------------------------------------------------------------------------
# Hawkes Self-Excitation Point Process (HERMES-Audited Microstructure Engine)
# -------------------------------------------------------------------------

def _normalize_hawkes_symbol(symbol: str) -> str:
    s = (symbol or "BTC").upper()
    for tok in ("USDT", "USDC", "PERP", "-", "/"):
        s = s.replace(tok, "")
    return s or "BTC"


def _to_epoch_seconds(ts_raw: float) -> float:
    return (float(ts_raw) / 1000.0) if abs(float(ts_raw)) > 1e11 else float(ts_raw)


def _ensure_hawkes_disk_loaded() -> None:
    global _HAWKES_DISK_LOADED
    if _HAWKES_DISK_LOADED:
        return
    _HAWKES_DISK_LOADED = True
    try:
        if os.path.exists(_HAWKES_CAL_FILE):
            with open(_HAWKES_CAL_FILE, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                _HAWKES_CALIBRATION_CACHE.update(loaded)
    except Exception:
        pass


def _persist_hawkes_calibration() -> None:
    try:
        os.makedirs(os.path.dirname(_HAWKES_CAL_FILE), exist_ok=True)
        with open(_HAWKES_CAL_FILE, "w", encoding="utf-8") as fh:
            json.dump(_HAWKES_CALIBRATION_CACHE, fh, indent=2)
    except Exception:
        pass


def _ogata_log_likelihood(
    rel_times: List[float],
    horizon: float,
    mu: float,
    alpha: float,
    beta: float,
) -> float:
    """
    Exact O(N) Ogata recursive log-likelihood for a univariate exponential Hawkes process:
      lambda(t) = mu + sum_{t_i < t} alpha * exp(-beta * (t - t_i))
    """
    if mu <= 0.0 or beta <= 0.0 or alpha < 0.0 or alpha >= beta or horizon <= 0.0:
        return -1e18

    n_events = len(rel_times)
    if n_events == 0:
        return -mu * horizon

    log_sum = 0.0
    comp_sum = 0.0
    a_prev = 0.0
    prev_t = rel_times[0]

    for idx, t_cur in enumerate(rel_times):
        if idx > 0:
            dt = max(0.0, t_cur - prev_t)
            a_prev = math.exp(-beta * dt) * (1.0 + a_prev)
        lam = mu + alpha * a_prev
        if lam <= 1e-12:
            return -1e18
        log_sum += math.log(lam)
        comp_sum += 1.0 - math.exp(-beta * max(0.0, horizon - t_cur))
        prev_t = t_cur

    return log_sum - (mu * horizon) - ((alpha / beta) * comp_sum)


def calibrate_hawkes_mle(timestamps_sec: List[float]) -> Optional[Dict[str, Any]]:
    """
    Calibrate instrument-specific Hawkes parameters (mu, alpha, beta) via Maximum
    Likelihood Estimation on historical trade arrival timestamps (in seconds).
    Requires >= 40 trades spanning >= 3.0s and enforces stationarity (alpha < beta).
    """
    if not timestamps_sec or len(timestamps_sec) < 40:
        return None

    sorted_ts = sorted(float(t) for t in timestamps_sec)
    t0 = sorted_ts[0]
    rel_times = [t - t0 for t in sorted_ts]
    horizon = rel_times[-1]
    if horizon < 3.0:
        return None

    mean_rate = len(rel_times) / horizon
    best_ll = -1e18
    best_params = (max(0.2, mean_rate * 0.8), 0.9, 5.0)

    # Coarse grid search anchored on stationary identity E[lambda] = mu / (1 - n)
    beta_grid = (1.5, 3.0, 4.5, 6.0, 8.5, 12.0, 16.0)
    n_grid = (0.08, 0.16, 0.25, 0.35, 0.50, 0.65, 0.78)

    for beta_cand in beta_grid:
        for n_cand in n_grid:
            alpha_cand = n_cand * beta_cand
            mu_cand = max(0.1, min(200.0, mean_rate * (1.0 - n_cand)))
            ll = _ogata_log_likelihood(rel_times, horizon, mu_cand, alpha_cand, beta_cand)
            if ll > best_ll:
                best_ll = ll
                best_params = (mu_cand, alpha_cand, beta_cand)

    # Local coordinate refinement around best coarse point
    mu_cur, alpha_cur, beta_cur = best_params
    n_cur = min(0.85, max(0.05, alpha_cur / max(1e-6, beta_cur)))
    for step_scale in (0.25, 0.10):
        improved = True
        while improved:
            improved = False
            for d_mu in (-step_scale, 0.0, step_scale):
                for d_beta in (-step_scale, 0.0, step_scale):
                    for d_n in (-step_scale * 0.5, 0.0, step_scale * 0.5):
                        if d_mu == 0.0 and d_beta == 0.0 and d_n == 0.0:
                            continue
                        mu_try = max(0.1, min(200.0, mu_cur * (1.0 + d_mu)))
                        beta_try = max(0.5, min(25.0, beta_cur * (1.0 + d_beta)))
                        n_try = max(0.05, min(0.85, n_cur + d_n))
                        alpha_try = n_try * beta_try
                        ll_try = _ogata_log_likelihood(rel_times, horizon, mu_try, alpha_try, beta_try)
                        if ll_try > best_ll + 1e-6:
                            best_ll = ll_try
                            mu_cur, alpha_cur, beta_cur, n_cur = mu_try, alpha_try, beta_try, n_try
                            improved = True

    return {
        "mu": round(mu_cur, 4),
        "alpha": round(alpha_cur, 4),
        "beta": round(beta_cur, 4),
        "branching_ratio": round(alpha_cur / beta_cur, 4),
        "log_likelihood": round(best_ll, 3),
        "sample_count": len(rel_times),
        "span_sec": round(horizon, 2),
        "method": "OGATA_MLE",
        "calibrated_at": time.time(),
    }


def _estimate_1m_realized_vol_bps(
    klines: Optional[List[Dict[str, Any]]],
    trades: List[Dict[str, Any]],
) -> float:
    """Estimate trailing 1-minute realized volatility (bps) from 1m klines or trade range fallback."""
    if klines and len(klines) >= 3:
        sorted_k = sorted(klines, key=lambda x: x.get("open_time", 0))[-21:]
        closes = [float(k.get("close", 0.0)) for k in sorted_k if float(k.get("close", 0.0)) > 0.0]
        if len(closes) >= 3:
            rets_sq = []
            for i in range(1, len(closes)):
                ret_bps = math.log(closes[i] / closes[i - 1]) * 10000.0
                rets_sq.append(ret_bps * ret_bps)
            if rets_sq:
                return max(1.0, math.sqrt(sum(rets_sq) / len(rets_sq)))

    # Fallback estimate from recent trade range scaled toward 1-minute variance
    if trades and len(trades) >= 2:
        prices = [float(t.get("price", 0.0)) for t in trades if float(t.get("price", 0.0)) > 0.0]
        if len(prices) >= 2:
            p_min, p_max = min(prices), max(prices)
            mid_p = 0.5 * (p_min + p_max)
            if mid_p > 0.0:
                range_bps = ((p_max - p_min) / mid_p) * 10000.0
                t_start = _to_epoch_seconds(trades[0].get("time", 0.0))
                t_end = _to_epoch_seconds(trades[-1].get("time", 0.0))
                span_sec = max(1.0, abs(t_end - t_start))
                scale_to_1m = math.sqrt(min(60.0, 60.0 / span_sec))
                # Parkinson range-to-std factor (~1.67 for Gaussian increments)
                return max(1.0, (range_bps / 1.67) * scale_to_1m)

    return 10.0


def _scale_beta_with_vol(clean_sym: str, beta_base: float, vol_1m_bps: float) -> Tuple[float, float, str]:
    """
    Scale Hawkes decay rate beta using 1m realized volatility percentile bands
    (mirroring Calibration Ledger): high vol slows decay (smaller beta) so cascade lock holds longer.
    """
    vol_buf = _COIN_VOL_1M_BUFFER.setdefault(clean_sym, deque(maxlen=288))
    if vol_1m_bps > 0.0:
        vol_buf.append(vol_1m_bps)

    if len(vol_buf) >= 20:
        s_vol = sorted(vol_buf)
        n = len(s_vol)
        p25 = s_vol[int(0.25 * n)]
        p50 = s_vol[int(0.50 * n)]
        p75 = s_vol[int(0.75 * n)]
        p95 = s_vol[int(0.95 * n)]

        vol_ratio = p50 / max(vol_1m_bps, 1e-6)
        vol_scale = max(0.50, min(1.75, vol_ratio))
        if vol_1m_bps > p95:
            vol_regime = "EXTREME_VOL"
        elif vol_1m_bps > p75:
            vol_regime = "HIGH_VOL"
        elif vol_1m_bps >= p25:
            vol_regime = "NORMAL_VOL"
        else:
            vol_regime = "LOW_VOL"
    else:
        vol_scale = 1.0
        vol_regime = "WARMUP"

    return max(0.5, beta_base * vol_scale), vol_scale, vol_regime


def _update_hawkes_hysteresis_state(clean_sym: str, n_eff: float) -> str:
    """
    Non-overlapping Schmitt-trigger hysteresis bands for Hawkes cascade decay:
      - CASCADE_ACTIVE: enter >= 0.80, exit < 0.65 (direct jump to CASCADE_DECAYED if < 0.30)
      - CASCADE_DECAYED: enter < 0.30, exit >= 0.42
      - AVALANCHE_COILING: transitional band
    """
    prev = _HAWKES_STATE_CACHE.get(clean_sym)
    if prev is None:
        if n_eff >= 0.80:
            nxt = "CASCADE_ACTIVE"
        elif n_eff < 0.30:
            nxt = "CASCADE_DECAYED"
        else:
            nxt = "AVALANCHE_COILING"
    elif prev == "CASCADE_ACTIVE":
        if n_eff < 0.30:
            nxt = "CASCADE_DECAYED"
        elif n_eff < 0.65:
            nxt = "AVALANCHE_COILING"
        else:
            nxt = "CASCADE_ACTIVE"
    elif prev == "CASCADE_DECAYED":
        if n_eff >= 0.80:
            nxt = "CASCADE_ACTIVE"
        elif n_eff >= 0.42:
            nxt = "AVALANCHE_COILING"
        else:
            nxt = "CASCADE_DECAYED"
    else:
        # AVALANCHE_COILING
        if n_eff >= 0.80:
            nxt = "CASCADE_ACTIVE"
        elif n_eff < 0.30:
            nxt = "CASCADE_DECAYED"
        else:
            nxt = "AVALANCHE_COILING"

    _HAWKES_STATE_CACHE[clean_sym] = nxt
    return nxt


def calculate_hawkes_flow_intensity(
    trades: List[Dict[str, Any]],
    klines: Optional[List[Dict[str, Any]]] = None,
    symbol: str = "BTC",
    now_ms: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Computes VisualHFT-grade Hawkes Flow Intensity & Cascade Decay State.
    - Instrument-specific baseline/MLE calibration (rolling weekly re-estimation).
    - Dynamic beta scaling via 1-minute realized volatility percentile bands.
    - Non-overlapping Schmitt-trigger hysteresis state output (no UI meter bloat).
    Note: Multiplicative safety only — CASCADE_DECAYED never triggers trade GO alone.
    """
    _ensure_hawkes_disk_loaded()
    clean_sym = _normalize_hawkes_symbol(symbol)

    # Resolve calibrated baseline parameters (prior -> cached weekly MLE -> fresh MLE when eligible)
    prior = _HAWKES_INSTRUMENT_PRIORS.get(clean_sym, _HAWKES_INSTRUMENT_PRIORS["_DEFAULT"])
    cal = _HAWKES_CALIBRATION_CACHE.get(clean_sym)
    cal_source = "INSTRUMENT_PRIOR"
    wall_now = time.time()

    if not trades:
        mu_base = float(cal["mu"]) if cal else prior["mu"]
        alpha_base = float(cal["alpha"]) if cal else prior["alpha"]
        beta_base = float(cal["beta"]) if cal else prior["beta"]
        if cal:
            cal_source = str(cal.get("method", "CACHED_MLE"))
        state = _update_hawkes_hysteresis_state(clean_sym, 0.0)
        return {
            "branching_n": 0.0,
            "intensity_lambda": round(mu_base, 3),
            "mu_baseline": round(mu_base, 3),
            "alpha_jump": round(alpha_base, 3),
            "beta_decay": round(beta_base, 3),
            "half_life_ms": round((math.log(2.0) / max(0.1, beta_base)) * 1000.0, 1),
            "vol_1m_bps": 0.0,
            "vol_scale": 1.0,
            "vol_regime": "NO_TAPE",
            "hawkes_state": state,
            "is_cascade_active": False,
            "is_cascade_decayed": True,
            "calibration_source": cal_source,
        }

    times_sec = sorted(_to_epoch_seconds(t.get("time", 0.0)) for t in trades if t.get("time") is not None)
    if not times_sec:
        times_sec = [wall_now]

    span_sec = times_sec[-1] - times_sec[0]
    needs_weekly_cal = (cal is None) or ((wall_now - float(cal.get("calibrated_at", 0.0))) >= _HAWKES_WEEKLY_TTL_SEC)
    if needs_weekly_cal and len(times_sec) >= 40 and span_sec >= 30.0:
        mle_fit = calibrate_hawkes_mle(times_sec)
        if mle_fit is not None:
            _HAWKES_CALIBRATION_CACHE[clean_sym] = mle_fit
            _persist_hawkes_calibration()
            cal = mle_fit

    if cal is not None:
        mu_base = float(cal["mu"])
        alpha_base = float(cal["alpha"])
        beta_base = float(cal["beta"])
        cal_source = str(cal.get("method", "OGATA_MLE"))
    else:
        mu_base = prior["mu"]
        alpha_base = prior["alpha"]
        beta_base = prior["beta"]

    # Volatility-scaled decay parameter beta_eff
    vol_1m_bps = _estimate_1m_realized_vol_bps(klines, trades)
    beta_eff, vol_scale, vol_regime = _scale_beta_with_vol(clean_sym, beta_base, vol_1m_bps)
    alpha_eff = min(alpha_base, 0.92 * beta_eff)

    # Determine evaluation timestamp (honor explicit now_ms; else wall clock if aligned within 60s)
    t_last = times_sec[-1]
    if now_ms is not None:
        t_eval = max(t_last, _to_epoch_seconds(now_ms))
    elif abs(wall_now - t_last) <= 60.0:
        t_eval = max(t_last, wall_now)
    else:
        t_eval = t_last

    # Recursive self-excitation accumulation E(t) = sum alpha * exp(-beta * (t - t_i))
    excitation = 0.0
    prev_t = times_sec[0]
    for t_cur in times_sec:
        dt = max(0.0, t_cur - prev_t)
        excitation = excitation * math.exp(-beta_eff * dt) + alpha_eff
        prev_t = t_cur

    dt_tail = max(0.0, t_eval - prev_t)
    excitation_now = excitation * math.exp(-beta_eff * dt_tail)
    lam_now = mu_base + excitation_now
    n_eff = max(0.0, min(0.999, excitation_now / max(1e-9, lam_now)))

    state = _update_hawkes_hysteresis_state(clean_sym, n_eff)

    return {
        "branching_n": round(n_eff, 3),
        "intensity_lambda": round(lam_now, 3),
        "mu_baseline": round(mu_base, 3),
        "alpha_jump": round(alpha_eff, 3),
        "beta_decay": round(beta_eff, 3),
        "half_life_ms": round((math.log(2.0) / max(0.1, beta_eff)) * 1000.0, 1),
        "vol_1m_bps": round(vol_1m_bps, 2),
        "vol_scale": round(vol_scale, 3),
        "vol_regime": vol_regime,
        "hawkes_state": state,
        "is_cascade_active": (state == "CASCADE_ACTIVE"),
        "is_cascade_decayed": (state == "CASCADE_DECAYED"),
        "calibration_source": cal_source,
    }


# -------------------------------------------------------------------------
# Complete Microstructure Master Aggregator
# -------------------------------------------------------------------------

def calculate_complete_microstructure_metrics(
    bids: List[List[float]],
    asks: List[List[float]],
    trades: List[Dict[str, Any]],
    klines: Optional[List[Dict[str, Any]]] = None,
    symbol: str = "SOL"
) -> Dict[str, Any]:
    """
    Unified entrypoint: Computes all Orderbook, Tape, 1m Microstructure,
    Microprice Divergence Traps, Sweep Toxicity, Hawkes Flow Intensity, and updates Rolling Memory Buffer.
    """
    sym = symbol.upper()

    # 1. Base L2 & Tape Metrics
    skew_metrics = calculate_order_book_skew(bids, asks)
    micro_metrics = calculate_microprice(bids, asks)
    wall_metrics = analyze_resting_walls(sym, bids, asks)
    tape_metrics = analyze_tape_and_delta(trades, sym=sym)
    iceberg_metrics = detect_iceberg_and_spoofing(trades, bids, asks)

    # 2. Directional VPIN Metrics
    vpin_metrics = calculate_directional_vpin(trades)

    # 3. 1-Minute Microstructure & Momentum Matrix
    matrix_1m = calculate_1m_microstructure_matrix(klines or [], recent_trades=trades)

    # 4. Microprice Divergence Trap
    trap_metrics = detect_microprice_divergence_trap(micro_metrics, wall_metrics)

    # 5. Sweep Velocity & Flow Toxicity Filter
    tick_sz = wall_metrics.get("estimated_tick_size", 0.01)
    sweep_metrics = detect_sweep_velocity_and_toxicity(trades, tick_size=tick_sz)

    # 6. Hawkes Flow Intensity & Cascade Decay State (HERMES Q1 Audited Engine)
    hawkes_metrics = calculate_hawkes_flow_intensity(trades, klines=klines, symbol=sym)

    # Combine metrics
    merged = {
        **skew_metrics,
        **micro_metrics,
        **wall_metrics,
        **tape_metrics,
        **iceberg_metrics,
        "vpin_metrics": vpin_metrics,
        **vpin_metrics,
        "hawkes_metrics": hawkes_metrics,
        "hawkes_branching_n": hawkes_metrics["branching_n"],
        "hawkes_state": hawkes_metrics["hawkes_state"],
        **matrix_1m,
        **trap_metrics,
        **sweep_metrics
    }

    # 7. Update Persistent Rolling Memory Buffer
    buffer_stats = update_rolling_memory(sym, merged)
    merged["rolling_buffer"] = buffer_stats

    return merged
