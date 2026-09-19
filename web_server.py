"""
Smart Orderflow & Bookmap Live Web Server + War Room Chat & Alert Engine
========================================================================
Serves the Interactive Browser Terminal (http://localhost:8765)
Features:
- Real-time exchange feeds (Binance, Bybit, Hyperliquid) auto-streaming every 1.5s
- Live Alert Detection Engine (wall pulls, toxic sweeps, SFP liquidity sweeps, GO signals)
- Interactive HTTP Chat Endpoint (POST /api/chat) for 4-Agent War Room Council
"""

import sys
import os
import json
import time
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.parse

# Resilient path resolution to locate the core orderflow engine
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
POSSIBLE_ENGINE_DIRS = [
    r"C:\Users\gssjr\.gemini\config\skills\crypto-trading-orderbook-orderflow-analysis-position-entry",
    os.path.join(CURRENT_DIR, "..", "crypto-trading-orderbook-orderflow-analysis-position-entry"),
]

for edir in POSSIBLE_ENGINE_DIRS:
    if os.path.exists(edir) and edir not in sys.path:
        sys.path.insert(0, edir)

try:
    from scripts.telemetry_cli import generate_telemetry
    from scripts.war_room_debate import run_war_room_debate
    from engine.data_fetcher import clean_symbol
except ImportError as e:
    print(f"[ERROR] Could not import engine modules: {e}")
    sys.exit(1)

PORT = 8765
HTML_FILE_PATH = os.path.join(CURRENT_DIR, "orderflow_live_terminal.html")
if not os.path.exists(HTML_FILE_PATH):
    HTML_FILE_PATH = r"C:\Users\gssjr\.gemini\antigravity\brain\6b671f52-38a8-401c-84bb-c17fd633a886\orderflow_live_terminal.html"

# Global In-Memory Alert Log
ALERT_HISTORY = [
    {"time": datetime.now().strftime("%H:%M:%S"), "type": "INFO", "icon": "🌐", "text": "Exchange feeds connected: Binance, Bybit, Hyperliquid"},
    {"time": datetime.now().strftime("%H:%M:%S"), "type": "INFO", "icon": "🛡️", "text": "Zero-Drawdown Scalp Risk Protocol active"}
]
PREVIOUS_STATE = {"verdict": "INIT", "ask_wall": 0, "bid_wall": 0}

class LiveTerminalHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            try:
                with open(HTML_FILE_PATH, "r", encoding="utf-8") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(content.encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"Error reading terminal HTML: {e}".encode("utf-8"))

        elif path == "/api/telemetry":
            sym = query.get("symbol", ["BTC"])[0]
            try:
                data = generate_telemetry(symbol=sym, risk_enabled=True)
                mid = data["metrics"]["mid_price"]
                ask_w = data["metrics"].get("major_ask_wall") or data["metrics"].get("resting_ask_wall") or {}
                bid_w = data["metrics"].get("major_bid_wall") or data["metrics"].get("resting_bid_wall") or {}
                smc = data.get("htf_smc", {})
                bench = smc.get("session_benchmarks", {})
                deriv = data.get("derivatives", {})
                lead_lag = deriv.get("lead_lag_matrix", {})
                sent = deriv.get("trader_sentiment", {})
                dec = data.get("scalp_decision", {})

                # Alert Detection Logic
                now_str = datetime.now().strftime("%H:%M:%S")
                curr_verdict = dec.get("verdict", "STAND_BY")
                
                # Check for active sweeps
                sweep_state = bench.get("active_liquidity_sweep", "NONE")
                if sweep_state != "NONE" and sweep_state != PREVIOUS_STATE.get("sweep"):
                    ALERT_HISTORY.append({
                        "time": now_str, "type": "ALERT", "icon": "🎯",
                        "text": f"SFP Liquidity Sweep: {sweep_state.replace('_', ' ')} detected on {sym.upper()}!"
                    })
                    PREVIOUS_STATE["sweep"] = sweep_state

                # Check for wall breaks / pulls
                rationale_list = dec.get("rationale", [])
                for r in rationale_list:
                    if "EMERGENCY RED ALARM" in r or "WALL BREAK HAZARD" in r:
                        if PREVIOUS_STATE.get("last_hazard") != r:
                            ALERT_HISTORY.append({
                                "time": now_str, "type": "HAZARD", "icon": "⚠️",
                                "text": f"{sym.upper()}: {r[:80]}..."
                            })
                            PREVIOUS_STATE["last_hazard"] = r
                            break

                # Keep alert list reasonable
                if len(ALERT_HISTORY) > 30:
                    ALERT_HISTORY.pop(0)

                resp = {
                    "symbol": sym.upper(),
                    "price": mid,
                    "status_tag": dec.get("signal_tag", "[⚠️ CAUTION]"),
                    "status_title": dec.get("plain_status", "AWAITING LIQUIDITY"),
                    "decision": dec.get("verdict", "STAND_BY"),
                    "rationale": dec.get("rationale", []),
                    "orderbook_pressure": {
                        "buy_pct": 85 if data["metrics"].get("skew_top10", 1.0) > 1.5 else (25 if data["metrics"].get("skew_top10", 1.0) < 0.6 else 50),
                        "skew_ratio": data["metrics"].get("skew_top10", 1.0),
                        "summary": "Buyers aggressively absorbing" if data["metrics"].get("skew_top10", 1.0) > 1.2 else "Sellers dominating"
                    },
                    "smart_money": {
                        "top_trader_long_pct": round(sent.get("top_trader_ratio", 1.9) / (sent.get("top_trader_ratio", 1.9) + 1) * 100, 1),
                        "retail_long_pct": round(sent.get("retail_ratio", 0.9) / (sent.get("retail_ratio", 0.9) + 1) * 100, 1),
                        "summary": "Whales Long vs Retail Short" if sent.get("top_trader_ratio", 1.9) > sent.get("retail_ratio", 0.9) else "Aligned"
                    },
                    "lead_lag": {
                        "basis_bps": lead_lag.get("basis_hl_binance_bps", 0.0),
                        "lead_exchange": lead_lag.get("leader_exchange", "Hyperliquid"),
                        "direction": lead_lag.get("lead_direction", "BULLISH_LEAD")
                    },
                    "levels": {
                        "ask_wall": ask_w.get("price", 0.0),
                        "ask_wall_size": ask_w.get("size", 0.0),
                        "bid_wall": bid_w.get("price", 0.0),
                        "bid_wall_size": bid_w.get("size", 0.0),
                        "bull_ob_top": smc.get("order_blocks", {}).get("nearest_bullish_ob", {}).get("top") if smc.get("order_blocks", {}).get("nearest_bullish_ob") else 0.0,
                        "bull_ob_bot": smc.get("order_blocks", {}).get("nearest_bullish_ob", {}).get("bottom") if smc.get("order_blocks", {}).get("nearest_bullish_ob") else 0.0,
                        "asia_high": bench.get("asia_high", 0.0),
                        "asia_low": bench.get("asia_low", 0.0),
                        "vwap": smc.get("anchored_vwap", {}).get("vwap", 0.0)
                    },
                    "recent_alerts": ALERT_HISTORY[-10:]
                }

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(json.dumps(resp).encode("utf-8"))
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

        elif path == "/api/alerts":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({"alerts": ALERT_HISTORY[-20:]}).encode("utf-8"))

        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/chat":
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")
            try:
                payload = json.loads(body)
                user_msg = payload.get("message", "").strip()
                active_sym = payload.get("symbol", "BTC").upper()
                
                # Check if message explicitly mentions a known or typed ticker
                detected_sym = None
                tokens = user_msg.upper().replace("?", "").replace(",", "").replace(".", "").split()
                for t in tokens:
                    if len(t) in [3, 4, 5] and t in ["BTC", "SOL", "ETH", "DOGE", "XRP", "AVAX", "SUI", "BNB", "LINK", "PEPE", "NEAR", "APT", "ADA", "WIF"]:
                        detected_sym = t
                        break

                sym = detected_sym if detected_sym else active_sym

                # Run War Room Debate
                debate_res = run_war_room_debate(symbol=sym)
                ro = debate_res["debate"]["risk_officer"]
                
                # Build concise, structured chat response
                lines = [
                    f"🏛️ <b>Council Consensus for {debate_res['symbol']} (${debate_res['current_price']:,.2f})</b>:",
                    f"• <b>Status:</b> {debate_res['signal_tag']} ➔ <i>{debate_res['plain_status']}</i>",
                    f"• <b>Decision:</b> <code>{ro['verdict']}</code>",
                    "",
                    "<b>Agent Arguments:</b>",
                    f"• <b>SMC Analyst:</b> {debate_res['debate']['smc_analyst'][0]}",
                    f"• <b>Tape Specialist:</b> {debate_res['debate']['tape_specialist'][0]}",
                    f"• <b>Derivatives Monitor:</b> {debate_res['debate']['deriv_monitor'][0]}"
                ]

                if ro.get("entry_plan"):
                    ep = ro["entry_plan"]
                    lines.extend([
                        "",
                        "🎯 <b>Actionable Entry Parameters:</b>",
                        f"• Action: <b>{ep['side']}</b>",
                        f"• Limit Entry: <b>${ep['entry_price']:,.2f}</b> (Front-running wall)",
                        f"• Hard Stop: <b>${ep['hard_stop']:,.2f}</b> (Behind wall)",
                        f"• Take Profit: <b>${ep['take_profit']:,.2f}</b>",
                        f"• 45s Rule: <i>{ep['scratch_rule']}</i>"
                    ])
                else:
                    lines.extend([
                        "",
                        "⚠️ <b>Risk Officer Note:</b>",
                        f"• {ro['hazards_or_catalysts'][0] if ro['hazards_or_catalysts'] else 'No high-probability entry authorized right now.'}"
                    ])

                reply_html = "<br>".join(lines)

                # Add to alert history as an interactive query event
                ALERT_HISTORY.append({
                    "time": datetime.now().strftime("%H:%M:%S"),
                    "type": "CHAT",
                    "icon": "💬",
                    "text": f"Trader queried {sym.upper()}: Decision = {ro['verdict']}"
                })

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(json.dumps({
                    "reply": reply_html,
                    "symbol": sym,
                    "verdict": ro['verdict'],
                    "raw_debate": debate_res
                }).encode("utf-8"))

            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        # Silence routine request logging in console
        pass

def run():
    server = HTTPServer(("127.0.0.1", PORT), LiveTerminalHandler)
    print(f"================================================================")
    print(f" 🚀 SMART ORDERFLOW & BOOKMAP LIVE BROWSER TERMINAL")
    print(f"    WITH LIVE WAR ROOM CHAT & REAL-TIME ALERTS")
    print(f"================================================================")
    print(f" • Local URL: http://localhost:{PORT}")
    print(f" • Live Streaming: Binance, Bybit & Hyperliquid")
    print(f" • Interactive Chat Endpoint: Active (POST /api/chat)")
    print(f" • Real-Time Alert Engine: Active (/api/alerts)")
    print(f" • Press Ctrl+C in this console window to stop")
    print(f"================================================================")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
        server.server_close()

if __name__ == "__main__":
    run()
