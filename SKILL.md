---
name: ui-terminal
description: Smart Orderflow & Bookmap UI Terminal Suite. Includes the interactive browser-based trading cockpit, desktop ANSI console HUD, always-on-top floating audio signal panel, and war room consensus engine. Provides sub-second microstructure analytics, resting wall tracking, toxic sweep alerts, and audio cues for active crypto scalpers.
---

# Smart Orderflow & Bookmap UI Terminal Suite Skill

A zero-dependency, ultra-low resource ($< 45\text{MB}$ RAM, $\sim 0.2\%$ CPU) real-time orderflow cockpit and trade execution terminal connecting directly to **Binance**, **Bybit**, and **Hyperliquid** L2 orderbooks and taker trade feeds.

Designed specifically for active scalpers using **Bookmap** and **TradingView** who require instant, plain-English human decision support without confusing quant jargon.

## 0. Position in the Desk Architecture (Pillar 3 of 3)
This cockpit is the last pillar of a 3-pillar pipeline: the **institutional-level-engine** exports per-coin level packages to `C:\Users\gssjr\.bookmap\institutional_levels_<COIN>.json`, the **bookmap-institutional-column** JAR renders them as pills inside Bookmap, and this terminal overlays live microstructure + audio GO/NO-GO gating. Full topology, briefing-file locations, and desk role rules: skill `crypto-desk-sessions` (`references/tool-topology.md`).

Cockpit note: wall-defense scoring tracks cumulative ABSORBED volume vs peak defended wall (not resting size — partial fills must not reset the sponge score), and the liquidation gate is dual-mode (accelerating cascade = stand down; decelerating flush into refilling walls = valid SFP). Confirm which cards are live in the current build against `/api/telemetry` before trusting any card description below — the cockpit spec evolves faster than this SKILL.md.

---

## 1. Available Terminal Interfaces

| Interface | Launcher / Script | Best Used For |
| :--- | :--- | :--- |
| **🔊 Floating Audio HUD** | `START_AUDIO_SIGNAL_PANEL.bat`<br>`signal_panel.py` | Minimalist always-on-top floating card over Bookmap with audio alerts (Bull/Bear/Warning beeps). Zero screen clutter, $<20\text{MB}$ RAM. |
| **🌐 Interactive Browser Terminal** | `START_BROWSER_TERMINAL.bat`<br>`web_server.py` | Full visual candlestick chart with Bookmap walls, tug-of-war pressure bars, and toggle buttons at `http://localhost:8765`. |
| **💻 Desktop Console HUD** | `START_DESKTOP_HUD.bat`<br>`live_hud.py` | Compact dark-mode terminal window streaming live ANSI colored metrics every 1.5s beside Bookmap. |
| **⚔️ War Room Consensus Engine** | `RUN_WAR_ROOM_CHAT.bat`<br>`war_room_debate.py` | Multi-agent scalping debate panel evaluating setups across orderbook defense, tape momentum, and structure. |

---

## 2. CLI Usage & Launch Commands

### 1. Launch Always-On-Top Floating Audio HUD
```powershell
# Default asset (BTC)
python signal_panel.py

# Custom asset with 1.5s refresh
python signal_panel.py --symbol SOL --refresh 1.5
```

### 2. Launch Desktop Console HUD
```powershell
# Monitor Bitcoin
python live_hud.py --symbol BTC

# Monitor Solana or Ethereum
python live_hud.py --symbol SOL
python live_hud.py --symbol ETH --refresh 1.0
```

### 3. Launch Browser Terminal Web Server
```powershell
python web_server.py
```
*Then open browser to `http://localhost:8765`.*

### 4. Run War Room Agent Debate
```powershell
python war_room_debate.py --symbol BTCUSDT
```

---

## 3. Core Scalper Signals & Telemetry

- **Decision Badge**:
  - `🟢 [BULLISH / LONG]`: Buyers defending prominent wall + tape aligned.
  - `🔴 [BEARISH / SHORT]`: Sellers defending ask ceiling + tape collapsing.
  - `⚠️ [CAUTION / STAND ASIDE]`: Mixed signals / wall under attack / retail trap.
  - `🚨 [EMERGENCY RED ALARM]`: Defending wall canceled ($> 40\%$ drop) or toxic sweep detected.
- **Tug-of-War Pressure Meter**: Real-time ratio of aggressive market buyers eating limit orders vs sellers hitting bids.
- **Top Trader vs Retail Positioning**: Contrasts Binance Top Trader positioning with retail sentiment to prevent crowd traps.
- **Hyperliquid Lead-Lag Lead**: Quantifies perp premium and velocity leads between Hyperliquid and Binance.
- **Bookmap Resting Walls**: Live detection of $\ge \$300\text{k}-\$1\text{M}$ resting limit walls to lean on for stop-loss protection.

---

## 4. 1-Click Post-Fill Adverse Selection Tracker & Cockpit Controls

Designed around the **Zero-Drawdown Entry Doctrine**: in institutional crypto futures scalping, sitting through adverse excursion indicates that resting liquidity failed to absorb aggressive aggressors. A valid scalp should defend entry immediately within 3 to 10 seconds.

### Control Panel & Cockpit HUD
- **`[⚡ LONG FILL]`**: Instantly records long execution at live price and starts 60-second markout countdown.
- **`[⚡ SHORT FILL]`**: Instantly records short execution at live price and starts 60-second markout countdown.
- **`[✕ SCRATCH / EXIT]`**: Clears active fill, logs scratch event, and resets cockpit to Standby.
- **`[🔊 AUDIO ON / MUTED]`**: Toggles built-in Web Audio API synthesizer for instant acoustic telemetry.

### Visual & Audio Alert States
| State | Trigger Threshold | Visual Display | Audio Cue |
| :--- | :--- | :--- | :--- |
| **🛡️ DEFENDED** | $\text{Adverse Drift} \le 1.0\text{ bps}$ | Glowing green badge (`#00e676`) | Soft confirmation chime (587Hz $\rightarrow$ 880Hz) |
| **⚠️ NOISE BAND** | $1.0\text{ bps} < \text{Adverse Drift} \le 6.0\text{ bps}$ | Amber warning badge (`#f59e0b`) | Silent monitoring |
| **🚨 TOXIC ALARM** | $\text{Adverse Drift} > 6.0\text{ bps}$ | Pulsing red alarm badge (`#ff1744`) + `alarm-pulse` | High-frequency two-tone emergency siren (880Hz $\rightarrow$ 440Hz sweep) |

### REST Endpoints
- **`POST /api/trade_fill`**:
  - Enter: `{"action": "enter", "side": "long"|"short", "price": 82850.0, "symbol": "BTC", "window_sec": 60}`
  - Scratch: `{"action": "clear"}`
- **`GET /api/adverse_status?symbol=BTC`**:
  - Returns `{ active, side, entry_price, current_price, elapsed_sec, remaining_sec, price_drift_bps, max_adverse_bps, adverse_flag, toxic_alarm, status_badge, status_text }`.
- **`GET /api/telemetry`**:
  - Returns `adverse_selection` dictionary embedded in the live 1.5s stream.

### Screener endpoints (same daemon)
- **`GET /api/quietness_compression`**: QCR pre-breakout screener — composite + full gate chain (`g_safety`, `f_fuel`, `g_fric`, `d_eatr_exp/curr`, `reversal_edge_bps`, `rho_reversal`, `fade_verdict`, `nearest_magnet_price`, `veto_reason`).
- **`GET /api/meme_squeeze_radar`**: Meme float × OI squeeze radar — `squeeze_index`, `concentration_c10`, `float_ratio`, `funding_rate`, taxonomy badges. Supports `?refresh=1` for forced instant re-scan and `?symbols=...` for custom baskets.
- **`GET /api/meme_watchlist` & `POST /api/meme_watchlist`**: Dynamic persistent meme watchlist engine saved to `user_meme_watchlist.json` with Top 10, Top 15, and Top 25 presets and custom coin additions/removals.
- **`GET /api/magnet_zones`**: Magnet POI confluence card — institutional POI rows (`dist_bps`, `magnet_liq_usd`, guard `guard_code`/`guard_status`/`guard_protocol` with directional danger strings) inside a provenance envelope (`provenance`, `is_synthetic`, `source_timestamp`, `age_seconds`). Serves three modes: `LIVE_BOOKMAP_BRIDGE` (local bridge file), `CLOUD_L2_CLEARINGHOUSE` (Binance L2 + Hyperliquid liq clusters), `SYNTHETIC_SIMULATION`; deploys to localhost and Railway cloud.
- Audit these the same way: pull the JSON, hand-recompute every row, and pin the deployment target (localhost vs Railway) in the log before accepting a 'fixed' claim. Write every audit and sign-off as paste-ready chat text (the user relays it verbatim to the build agents and credits Hermes) — never as a file, which the user wants deleted. Math pitfalls distilled from those audits: `references/orderflow-screener-math-pitfalls.md`.

---

## 5. Plain-English 4 Market Modes (Asymmetric Leaky Integrator State Machine)

Mounted directly in the top **Tactical Header** beside the **VPIN Toxicity Meter**, the **Market Mode HUD Card** translates complex L2 orderbook skew, spread compression, and taker volume delta into 4 actionable plain-English execution regimes.

Backed by a cadence-invariant **Asymmetric Dual-Speed State Machine with Leaky Integrator Accumulation & Schmitt Trigger Hysteresis**:
- **Zero Noise / Jitter Immunity**: 1-second spoof spikes or brief pauses in trading will never flip the badge.
- **Fast-Path Emergency Override (<100ms)**: Bypasses debouncers to trigger `FALLING_KNIFE` on Cycle 0 upon liquidation cascade or wall break.
- **💥 Broken Sponge P0 Preemption**: If price drops 2 bps below an active absorption wall ($P_{\text{bid}} < P_{\text{sponge}} - 2\text{ bps}$), immediately trips `FALLING_KNIFE` to prevent holding trapped longs.
- **Smart V-Bottom Dynamic Cooldown**: Enforces a 2.5s hard lock against dead-cat bounces, followed by dynamic release if a bottom absorption shelf reclaims the breakdown band.
- **Smooth 60fps Live Dwell Timer**: Displays live regime hold time (e.g. `🧽 WHALE SPONGE (Absorption Accumulation • 14.5s)`).

| Mode | Visual & Color | Microstructure Engine Trigger | Trader Action | Audio Cue |
| :--- | :--- | :--- | :--- | :--- |
| 🚀 **ROCKET**<br>*(Breakout / Momentum)* | Glowing cyan badge (`#00e5ff`) | Leaky Integrator $S_{\text{rocket}} \ge 0.70$ (2 polls sustained buy sweep + upward price displacement) | `[⚡ RIDE MOMENTUM — Trail Stop Close]` | Soft confirmation chime |
| 🚨 **FALLING KNIFE**<br>*(Liquidation Cascade)* | Pulsing red card (`#ff1744`) + `alarm-pulse siren-active` | Cycle 0 Fast-Path Trigger ($S_{\text{knife}} \ge 0.70$, Broken Sponge wall breach, or velocity collapse) | `[🚫 DO NOT CATCH — Await Absorption Wick]` | **Active Two-Tone Emergency Siren** (880Hz $\rightarrow$ 440Hz sweep) |
| 🏓 **PING-PONG**<br>*(Range Chop)* | Amber badge (`#f59e0b`) | Balanced ground state (All directional/absorption buckets below Schmitt exit thresholds) | `[🏓 FADE THE EDGES — Scalp Range Extremes]` | Silent monitoring |
| 🧽 **WHALE SPONGE**<br>*(Absorption Accumulation)* | Glowing emerald badge (`#00e676`) + `defended-glow` | Leaky Integrator $S_{\text{sponge}} \ge 0.75$ (3 polls sustained limit absorption + Active Collision Zone defense) | `[🛡️ SAFE LONG ENTRY — Wall Defense]` | Soft confirmation chime |

### REST & WebSocket Telemetry Schema
Each 1.5s poll of `/api/telemetry` delivers the `market_mode` payload:
```json
{
  "mode": "WHALE_SPONGE",
  "label": "🧽 WHALE SPONGE",
  "full_label": "🧽 WHALE SPONGE (Absorption Accumulation • 14.5s)",
  "action": "Safe to Buy Long",
  "trader_action": "[🛡️ SAFE LONG ENTRY — Wall Defense]",
  "color": "emerald",
  "bg_color": "bg-emerald-950/80",
  "border_color": "border-[#00e676]",
  "text_color": "text-[#00e676]",
  "pulse_class": "defended-glow",
  "dwell_seconds": 14.5,
  "broken_sponge_alert": false,
  "scores": {
    "whale_sponge": 0.812,
    "rocket": 0.145,
    "falling_knife": 0.052
  },
  "details": "Resting bid absorption confirmed (14.5s). Score 0.81, OFI skew 1.45x."
}
```
When `FALLING KNIFE` or `BROKEN SPONGE` is triggered, the cockpit automatically activates the **siren-active red strobe** and sounds the acoustic warning siren to prevent catching liquidation dumps.

---

## 6. Simple Footprint POC Migration Pill

Mounted directly in the top **Tactical Header** between the **VPIN Toxicity Meter** and the **Market Mode HUD Card**, the **Footprint POC Pill** gives active scalpers a single, ultra-clean visual badge of candle-by-candle value migration:

| State | Badge Display | Meaning & Scalper Rule |
| :--- | :--- | :--- |
| **↗️ CLIMBING** | Emerald badge (`#00e676`) | Value migrating higher candle-by-candle. Aggressive buyers stepping up. Safe to trend-follow long or defend bids. |
| **↘️ SINKING** | Rose badge (`#ff1744`) | Value migrating lower candle-by-candle. Aggressive sellers stepping down. Counter-trend long hazard. |
| **⚖️ STABLE** | Cyan / zinc badge (`#00e5ff`) | Value migrating sideways in balanced auction. Good for mean-reversion range boundaries. |

Hovering or inspecting the pill displays the exact candle centroid POC series (e.g., `83448.83 -> 83515.09`) calculated from taker quote volume.

---

## 7. Smarter Header Price Badge & Move Quality Engine

Mounted directly in the header next to the live price, the **Smarter Price Badge** replaces naive 1.5-second tick flickers with an interactive multi-timeframe toggle and real-time **Move Quality** auction assessment:

### 1-Click Timeframe Switcher
- **`[15m | 1h | 24h]`**: Instant 0ms client-side switching of price percentage change.
- **`+1.43%`**: Live percentage return over the selected timeframe.

### Plain-English Move Quality Badges (Wyckoff Effort-vs-Result + Derivatives Matrix)
| Move Quality Badge | Color | Physical Auction Meaning | Scalper Action |
| :--- | :--- | :--- | :--- |
| **`[🔥 REAL BUYERS]`** | Emerald (`#00e676`) | Price UP + Open Interest UP + Volume Expansion. Organic institutional buying committing fresh margin. | Join long momentum; lean on rising resting bids. |
| **`[⚠️ FAKE RALLY (SQUEEZE)]`** | Amber (`#ff9100`) | Price UP + Open Interest DOWN. Forced short liquidations covering into vacuum; no organic margin expansion. | Do NOT chase; prepare for rally exhaustion and fade. |
| **`[🚨 REAL DUMP]`** | Rose (`#ff1744`) | Price DOWN + Open Interest UP + Aggressive Taker Sells. Smart money aggressively building short inventory. | Immediate long scratch; look for breakdown continuation. |
| **`[💧 LONG FLUSH]`** | Cyan (`#29b6f6`) | Price DOWN + Open Interest DOWN. Overleveraged long liquidation cascade dumping into limit bids. | Do not panic sell; look for absorption bottom wicks. |
| **`[⚖️ BALANCED CHOP]`** | Gray (`#a0aec0`) | Two-sided auction consolidation within fair value range. | Scalp range extremes or stand aside. |

---

## 8. Upgraded Whales vs. Retail Card C (Smart Money Conviction)

Anchored to **Binance Futures** (`📡 FEED: BINANCE FUTURES`), Card C contrasts smart money conviction with retail crowd positioning:

### Visual Layout
- **🟣 TOP WHALES (Smart Money)**:
  - **Accounts %**: Headcount percentage of top 20% margin wallets that are long.
  - **Position Size % 💰**: True dollar volume margin percentage backing positions. High whale size (>65%) demonstrates genuine institutional conviction.
  - **1-Hour Shift ($\Delta\text{SM}$)**: Direction and velocity of whale margin repositioning over the past 60 minutes (e.g. `↗️ +3.4%`).
  - **Flow Badge**:
    - `[🔥 AGGRESSIVE BUY]`: Chasing market sweeps with positive CVD delta.
    - `[🧽 PASSIVE ABSORPTION]`: Whale Sponge limit bids absorbing market sell pressure.
    - `[🛡️ PASSIVE DISTRIBUTION]`: Iceberg limit orders distributing into retail FOMO.
    - `[🚨 AGGRESSIVE DUMP]`: Aggressive market selling / panic shorting.
    - `[⚖️ ROUTINE FLOW]`: Balanced institutional repositioning.
- **🟠 RETAIL HERD (The Crowd)**:
  - **Accounts %**: Global retail headcount percentage.
  - **Short Side %**: Retail short proportion.
  - **Crowd Trap**:
    - `🔥 TRAPPED SHORT (Squeeze Fuel)`: Heavy retail shorting providing rocket fuel for upward continuation.
    - `⚠️ TRAPPED LONG (Flush Hazard)`: Overleveraged retail longs vulnerable to liquidation flush.
    - `⚖️ BALANCED HERD`: No extreme retail crowding.
- **🎯 BOTTOM LINE FOR YOU**:
  - Single plain-English takeaway sentence providing instant, zero-math bias (e.g. `STRONG LONG BIAS • Whales holding 74.8% of margin while retail is short.`).
