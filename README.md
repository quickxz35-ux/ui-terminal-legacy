# Smart Orderflow & Bookmap UI Terminal Suite

A zero-dependency, ultra-low resource (<45MB RAM, ~0.2% CPU) real-time orderflow cockpit that connects directly to **Binance**, **Bybit**, and **Hyperliquid** orderbooks and trade feeds.

Designed specifically for active scalpers using **Bookmap** and **TradingView** who want instant, plain-English human decision support without confusing quant jargon.

---

## 🚀 Quick Start (1-Click Launchers)

This directory contains three standalone interfaces:

| Interface | Launcher File | Best Used For |
| :--- | :--- | :--- |
| **🔊 Floating Audio HUD** | `START_AUDIO_SIGNAL_PANEL.bat` | Minimalist always-on-top floating card over Bookmap with audio alerts (Bull/Bear/Warning beeps). Zero screen clutter, <20MB RAM. |
| **🌐 Interactive Browser Terminal** | `START_BROWSER_TERMINAL.bat` | Visual candlestick chart with Bookmap walls, tug-of-war pressure bars, and toggle buttons. Opens in Chrome/Edge at `http://localhost:8765`. |
| **💻 Desktop Console HUD** | `START_DESKTOP_HUD.bat` | Compact, dark-mode terminal window streaming live ANSI colored metrics every 1.5s. Snaps right beside Bookmap. |

---

## ⚡ Command Line Quick Start (PowerShell / Terminal)

If you prefer running commands directly from PowerShell or Command Prompt:

### 1. Start Floating Audio HUD (Always-on-Top over Bookmap)
```powershell
# Launch default (BTC)
python signal_panel.py

# Launch for any coin with custom refresh
python signal_panel.py --symbol SOL --refresh 1.5
```

### 2. Start Browser Terminal
```powershell
# Navigate to this directory
cd "C:\Users\gssjr\OneDrive\Desktop\AI AGENT SKILLS\(new crypto-skills-plugins)\ui-terminal"

# Launch the live web server
python web_server.py
```
*Then open your browser to `http://localhost:8765`.*

### 3. Start Desktop Console HUD (Any Coin)
```powershell
# Monitor Bitcoin (Default)
python live_hud.py --symbol BTC

# Monitor Solana
python live_hud.py --symbol SOL

# Monitor Ethereum with 1-second refresh
python live_hud.py --symbol ETH --refresh 1.0
```

---

## 🧠 How to Read the Terminal in 5 Seconds (Zero Confusion)

### 1. The Decision Badge (Top Banner)
* `🟢 [BULLISH / LONG]` ➔ High-probability trade: buyers defending wall + smart money aligned.
* `🔴 [BEARISH / SHORT]` ➔ High-probability trade: sellers defending wall + tape collapsing.
* `⚠️ [CAUTION / STAND ASIDE]` ➔ Dangerous condition (e.g. wall under attack, chop zone, or retail trap).
* `🚨 [EMERGENCY RED ALARM]` ➔ Defending wall was pulled (>40% drop) or toxic sweep detected. Exit immediately.

### 2. The 3 Core Pillars (Plain English)
1. **Orderbook Pressure (Tug-of-War Meter)**:
   * `85% Buying vs 15% Selling`: Aggressive buyers are eating into sell limit orders without price falling. Do NOT short into this.
2. **Smart Money vs Retail**:
   * `Whales 67% Long │ Retail 52% Short`: Top institutional traders are betting on a continuation while the retail crowd is fighting the trend.
3. **Fast-Exchange Lead (Hyperliquid)**:
   * `+$76.40 Lead`: Hyperliquid perps are trading at a premium over Binance/Bybit spot. Fast money is pushing prices higher.

### 3. Chart Visual Elements
* 🧱 **Heavy Sell Wall (Red Line)**: Resting limit sell orders overhead on Bookmap.
* 🛡️ **Defense Buy Wall (Green Line)**: Resting limit bids protecting the downside.
* 🟩 **Institutional Buy Zone (Green Box)**: 1-Hour unmitigated Order Block.
* 🌐 **Asia Session High / Low (Cyan Dotted)**: 00:00 - 08:00 UTC liquidity targets.
* 🟠 **Fair Value Line (Orange)**: Volume-Weighted Average Price (VWAP).

---

## 🛡️ Zero-Drawdown Scalper Rules Enforced
1. **Front-Run Entry**: Always place limit orders 1 to 2 ticks *ahead* of the defending Bookmap wall so retail fills you first.
2. **Hard Invalidation**: Stop loss is placed strictly 1 to 2 ticks *behind* the defending wall. Max risk is minimized.
3. **45-Second Scratch Rule**: If your entry fills and the trade does not immediately move +4 ticks in your favor within 45 seconds, exit at break-even.
4. **Wall-Pull Alarm**: If the defending wall cancels or drops by >40% size, the terminal sounds an emergency exit veto.

---

## 📁 File Manifest
* `signal_panel.py`: Always-on-top floating desktop audio HUD with dynamic card states and audio beeps.
* `START_AUDIO_SIGNAL_PANEL.bat`: 1-click batch launcher for the Floating Audio HUD.
* `orderflow_live_terminal.html`: Standalone interactive HTML5/Canvas visual terminal.
* `web_server.py`: Zero-dependency Python server streaming real-time telemetry to the browser.
* `live_hud.py`: Standalone ANSI terminal console HUD.
* `START_BROWSER_TERMINAL.bat`: 1-click batch launcher for Browser Terminal.
* `START_DESKTOP_HUD.bat`: 1-click batch launcher for Desktop Console HUD.
* `README.md`: This reference documentation.

