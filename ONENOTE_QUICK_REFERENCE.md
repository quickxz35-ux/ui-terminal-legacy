================================================================================
SMART ORDERFLOW & BOOKMAP UI TERMINAL — QUICK REFERENCE
================================================================================
Location: C:\Users\gssjr\OneDrive\Desktop\AI AGENT SKILLS\(new crypto-skills-plugins)\ui-terminal
Cloud Railway URL: https://ui-terminal-production-2e55.up.railway.app
GitHub Repo: https://github.com/quickxz35-ux/ui-terminal.git (main branch)

1. HOW TO START (1-CLICK BATCH FILES)
--------------------------------------------------------------------------------
• CLOUD TERMINAL (RAILWAY):
  - Accessible on any device (Desktop, Laptop, Tablet, Mobile) at:
    https://ui-terminal-production-2e55.up.railway.app
  - Zero local setup needed, automatically updates upon git push.

• FLOATING AUDIO HUD: Double-click "START_AUDIO_SIGNAL_PANEL.bat"
  - Minimalist always-on-top floating card over Bookmap
  - Plays audio tone beeps (Bullish tone, Bearish tone, Warning beep) for zero screen clutter (<20MB RAM)

• LOCAL BROWSER TERMINAL: Double-click "START_BROWSER_TERMINAL.bat"
  - Opens in Chrome/Edge at http://localhost:8765 (or port in config)
  - True OLED pitch black layout with live sub-second orderbook telemetry
  - Streams live updates every 1.5 seconds (<35MB RAM, ~0.2% CPU)

• DESKTOP CONSOLE HUD: Double-click "START_DESKTOP_HUD.bat"
  - Compact terminal window that snaps right beside Bookmap
  - ANSI colored live tape, wall timers, and alarms refreshing every 1.5s

2. POWERSHELL / TERMINAL COMMAND LIST
--------------------------------------------------------------------------------
# Step 1: Open PowerShell and go to directory
cd "C:\Users\gssjr\OneDrive\Desktop\AI AGENT SKILLS\(new crypto-skills-plugins)\ui-terminal"

# Launch Browser Terminal Server (runs at http://localhost:8765)
python web_server.py

# Launch Desktop HUD for Bitcoin (Default)
python live_hud.py --symbol BTC

# Launch Desktop HUD for Solana
python live_hud.py --symbol SOL

# Launch Desktop HUD for Ethereum with 1-second refresh
python live_hud.py --symbol ETH --refresh 1.0

# Stop any running terminal: Press Ctrl + C in the console window.

3. HOW TO READ THE TERMINAL IN 5 SECONDS (ZERO-SQUINT ACTIVE TRADER HUD)
--------------------------------------------------------------------------------
[TOP DECISION BADGE & MASTER SCALP GATEKEEPER]
• 🟢 [BULLISH / LONG] ➔ High-probability trade: Buyers defending real resting wall + smart money aligned. Trade GO.
• 🔴 [BEARISH / SHORT] ➔ High-probability trade: Sellers defending overhead wall + tape collapsing. Trade GO.
• ⚠️ [STAND ASIDE / WAIT] ➔ High hazard: Wall under attack, microprice divergence trap, or chop zone.
• 🚨 [EMERGENCY RED ALARM] ➔ Defending wall was pulled (>40% drop) or toxic sweep in progress. Bail immediately!

[TOP PRICE HEADER: MULTI-TIMEFRAME MOVE QUALITY & ORDERBOOK FUSION] (NEW!)
• ⏱️ MULTI-TIMEFRAME SWITCHER PILL: `[15m | 1h | 24h]`
  - Clicking `15m`, `1h`, or `24h` immediately updates BOTH the price change percentage AND the Move Quality badge.
  - 15m evaluates short-term scalp impulse against 15m open interest.
  - 1h evaluates hourly directional trend against 1h open interest.
  - 24h evaluates macro session displacement against 4h/24h cumulative open interest.
• 🏷️ WHAT THE MOVE QUALITY BADGE MEANS (WYCKOFF EFFORT-VS-RESULT + DERIVATIVES MATRIX):
  - 🔥 `[🔥 REAL BUYERS]` (Emerald `#00e676`): Price UP + Open Interest UP. Organic institutional accumulation committing fresh margin.
  - ⚠️ `[⚠️ FAKE RALLY (SQUEEZE)]` (Amber `#ff9100`): Price UP + Open Interest DOWN. Shorts forced to cover into an air pocket; fragile rally that exhausts once covering ends.
  - 🚨 `[🚨 REAL DUMP / CASCADE]` (Rose `#ff1744`): Price DOWN + Open Interest UP or uncontained `FALLING KNIFE`. Aggressive short sellers pressing down; stand aside / do not catch.
  - 🧽 `[🧽 ABSORPTION ZONE]` (Emerald `#00e676`): Price DOWN on candle, BUT orderbook is in active `WHALE SPONGE` defense! Massive institutional limit bids soaking the sell tape; prime asymmetric long entry with stop 1 tick behind the wall.
  - 💧 `[💧 FLUSH INTO SPONGE]` (Cyan `#00e5ff`): Long stop flush arrested by resting whale wall; high-probability reversal bounce setup.
  - ⚖️ `[⚖️ BALANCED CHOP]` (Zinc `#a0aec0`): Price drift is within normal noise bands; two-sided auction consolidation within fair value range.

[TOP TACTICAL HEADER: MARKET MODE HUD & VPIN TOXICITY METER] (UPGRADED!)
• 🎯 DEDICATED MARKET MODE HUD CARD (ASYMMETRIC LEAKY INTEGRATOR ENGINE):
  - Backed by cadence-invariant Leaky Integrator accumulation + Schmitt Trigger hysteresis for 1.0s–1.5s polling.
  - 100% Boundary Jitter Immunity: A 1-second spoof wall or momentary pause in tape will NEVER flip the badge.
  - Smooth 60fps Live Dwell Timer: Shows live regime duration (e.g. `🧽 WHALE SPONGE • 14.5s`).
  - 💥 BROKEN SPONGE P0 PREEMPTION: If price breaches an active absorption wall (>2 bps drop), immediately shatters hysteresis and fires `FALLING KNIFE` in Cycle 0 (<100ms) with emergency siren!
  - 🚀 ROCKET (Breakout / Momentum): Cyan badge (`#00e5ff`) ➔ "[⚡ RIDE MOMENTUM — Trail Stop Close]" (Requires 2 polls sustained buy sweep + upward price displacement).
  - 🚨 FALLING KNIFE (Liquidation Cascade): Red pulsing alarm card + acoustic siren ➔ "[🚫 DO NOT CATCH — Await Absorption Wick]" (Cycle 0 fast-path trigger; 2.5s hard lock + dynamic V-bottom release).
  - 🏓 PING-PONG (Range Chop): Amber badge (`#f59e0b`) ➔ "[🏓 FADE THE EDGES — Scalp Range Extremes]" (Default ground state when all buckets decay below Schmitt floors).
  - 🧽 WHALE SPONGE (Absorption Accumulation): Green badge (`#00e676`) ➔ "[🛡️ SAFE LONG ENTRY — Wall Defense]" (Requires 3 polls sustained limit absorption in Active Collision Zone ±3 bps).
• ⚡ TOP VPIN TOXICITY METER: Real-time volume toxicity percentage (<40% Benign Safe, ≥70% Toxic Cascade/Runaway).
• 🦶 SIMPLE FOOTPRINT POC MIGRATION PILL:
  - ↗️ CLIMBING: Emerald badge (`#00e676`) ➔ Value migrating higher candle-by-candle (Aggressive buyers stepping up). Safe to trend-follow long or defend bids.
  - ↘️ SINKING: Rose badge (`#ff1744`) ➔ Value migrating lower candle-by-candle (Aggressive sellers stepping down). Counter-trend long hazard.
  - ⚖️ STABLE: Cyan/zinc badge (`#00e5ff`) ➔ Value migrating sideways in balanced auction. Good for range boundary trades.

[1-CLICK POST-FILL ADVERSE SELECTION TRACKER & COCKPIT CONTROLS] (NEW!)
• Zero-Drawdown Doctrine: A valid scalp should defend your fill immediately within 3–10 seconds.
• Controls:
  - `[⚡ LONG FILL]` / `[⚡ SHORT FILL]`: 1-click execution logging at live price; starts 60s countdown timer.
  - `[✕ SCRATCH / EXIT]`: Instantly clears fill and resets cockpit to Standby.
  - `[🔊 AUDIO ON / MUTED]`: Toggles Web Audio API synthesizer chimes & emergency siren.
• Real-Time Markout States:
  - 🛡️ DEFENDED (Drift ≤ 1.0 bps): Glowing green badge, confirmation chime.
  - ⚠️ NOISE BAND (1.0 - 6.0 bps): Amber warning badge, normal market jitter.
  - 🚨 TOXIC ALARM (Drift > 6.0 bps): Red flashing alarm strobe + two-tone emergency siren. Immediate bailout mandate!

[ROW 1: LIVE ALERTS & CURRENT TACTICAL GAMEPLAN]
• Live Telemetry Alert Feed (Left):
  - Real-time stream of SFP liquidity sweeps, wall break hazards, proximity alerts, and emergency pulls.
  - Formatted with Chicago 12-hour AM/PM timestamps.
• Current Tactical Gameplan (Right):
  - Stance Banner: Displays immediate playbook (e.g. EQUILIBRIUM, BID WALL DEFENSE, OVERHEAD REJECTION).
  - Defending Floor vs Overhead Cap: Displays exact resting Bookmap wall prices and live coin sizes.
  - Nearest Target: Displays the structural target (Asia High, PDH, Liquidity Pool) with exact distance %.
  - 45s Scratch & Invalidation Rule: Instant exit mandate if the tape stalls or the wall pulls >40%.
  - 🎯 CLICK-TO-TRADE EXACT EXECUTION TRIGGER:
    * 🎯 ENTRY: Exact limit order price placed 1-2 ticks AHEAD of defending wall.
    * 🛑 HARD STOP: Exact invalidation stop placed 1-2 ticks BEHIND the defending wall.
    * 🏁 TARGET: Exact take-profit price targeting opposing resting liquidity.

[ROW 2: THE 6-CARD INSTITUTIONAL MICROSTRUCTURE GRID]
• CARD A — Orderbook Pressure & Resting Walls:
  - Tug-of-War Pressure: 85% Buying vs 15% Selling indicates buyers aggressively eating sell limit orders.
  - Accurate Coin Wall Sizes: Displays true resting depth (e.g., $82,934.30 | 2.37 BTC) with zero "0.00" errors.
  - Wall Age Persistence Badges:
    * "58s REAL": Wall has rested >45s. Verified institutional limit order shelf.
    * "8s SPOOF?": Wall just appeared (<15s). High probability of algorithmic fakeout or pull.
  - 🧊 Iceberg Reload Tag: Flags when a whale is secretly refilling hidden size (e.g., "🧊 ICEBERG: 3.8x (BID)").
  - 🛡️ Bookmap Displacement Efficiency & Absorption:
    * 🛡️ "WALL HOLDING (SOAKING SELLS)": Heavy volume absorbed with minimal price movement (Efficiency < 0.2). Wall holding strong!
    * 🕳️ "THIN BOOK (AIR POCKET)": Minimal volume displacing price easily (Efficiency > 1.0). Fast slippage/air pocket hazard!

• CARD B — Volume Pressure & Directional VPIN:
  - 1m, 5m, 15m, 1h Multi-Timeframe Pills: Instant 0ms client-side switching.
  - Directional VPIN Toxicity Meter:
    * < 40% [BENIGN FLOW]: Calm, safe trading environment for limit scalp entries.
    * 40% - 69% [MODERATE FLOW]: Standard volatility; respect resting walls.
    * ≥ 70% [TOXIC BUY RUNAWAY]: Informed whales aggressively sweeping all overhead ask limit orders. Squeeze runaway active!
    * ≥ 70% [TOXIC SELL CASCADE]: Informed whales aggressively dumping market sells into bid shelves. Cascade flush active!

• CARD C — Whales vs Retail:
  - Top Whales Long vs Retail Long: Shows positioning divergence (e.g., Whales 61% Long vs Retail 48% Long).
  - Identifies who is trapped and where institutional fuel will push the market.

• CARD D — Global Long/Short Ratio:
  - Real-time trader crowd bias across 5m, 15m, 1h, 4h timeframes.
  - Flags when longs or shorts are overcrowded (>60% long = long squeeze hazard).

• CARD E — Basis Lead (Plain-English Scalper Decisions):
  - Tracks live Perp vs Spot basis spread in basis points (BPS) and rolling 30-period basis deviations.
  - Direct Actionable Scalper Badges:
    * 🛑 [DON'T GO LONG]: Retail FOMO longing into overhead resistance. High top reversal / long trap risk.
    * 🧲 [REVERSAL BOUNCE]: Sellers panic-exhausted into discount. High-probability bounce setup off defending bid wall.
    * ⚡ [CATCH-UP IMMINENT]: Binance velocity broke out while Hyperliquid is lagging. Expect rapid follower catch-up pop/drop.
    * ✅ [NORMAL FLOW]: Exchanges closely synchronized within normal arbitrage. Trade standard setup.

• CARD F — Open Interest (OI) % Change:
  - Shows real-time leverage expansion or flush.
  - +OI with rising price = Aggressive institutional breakout (+Positions).
  - -OI with falling price = Retail long liquidation flush (-Positions).

[ROW 3: PROXIMITY HEALTH BAR THREAT METER]
• 🌪️ AIR POCKET SQUEEZE RUNWAY BANNER:
  - Scans Auction Market Theory profile for low-volume nodes (<3% volume).
  - Displays thin-depth liquidity vacuums (e.g., "$82,937 - $82,944 Thin Depth Squeeze Runway").
  - Warns the trader where price will experience zero-friction free-fall or violent acceleration.
• 8-Zone Threat Radar:
  - Monitors distance to: PDH, PDL, Asia High, Asia Low, Bull OB, Bear OB, Long Liq Pool, Short Liq Pool.
  - Visual Health Bars:
    * 🟢 SAFE BUFFER (>2.5% away)
    * 🟡 APPROACHING (0.8% - 2.5% away)
    * 🔴 🚨 AT LEVEL / TEST (<0.5% away — High-threat trigger zone!)

[ROW 4: CONTINUOUS CVD LINE OSCILLATOR]
• Plots 1-minute candlestick price overlaid with Cumulative Volume Delta (CVD).
• Instantly flags Absorption Divergences:
  - Bullish Absorption Divergence: Price falling into support while CVD rises (Whale silently buying).
  - Bearish Absorption Divergence: Price rising into resistance while CVD falls (Whale silently dumping).

4. ZERO-DRAWDOWN SCALPER EXECUTION RULES
--------------------------------------------------------------------------------
1. Front-Run Entry: Place limit order 1 to 2 ticks AHEAD of defending Bookmap wall.
2. Hard Invalidation: Place Stop Loss 1 to 2 ticks BEHIND defending wall (outside the liquidation magnet).
3. 45s Scratch Rule: If filled and the trade does not immediately produce momentum within 45 seconds, scratch at break-even (+0 or -1 tick). Never let a winning scalp turn into a loser.
4. Wall-Pull Alarm: If the defending wall cancels or drops by >40% volume, exit immediately.
5. VPIN Toxicity Gate: Never enter limit bids into a `TOXIC_SELL_CASCADE` (VPIN ≥ 70%). Wait for the toxic cascade to exhaust before entering on an absorption wick.

================================================================================
