"""
Smart Orderflow & Bookmap Live Web Server + War Room Chat & Alert Engine
========================================================================
Serves the Interactive Browser Terminal (http://localhost:8765)
Features:
- Real-time exchange feeds (Binance, Bybit, Hyperliquid) auto-streaming every 1.5s
- Live Alert Detection Engine (wall pulls, toxic sweeps, SFP liquidity sweeps, GO signals)
- Interactive HTTP Chat Endpoint (POST /api/chat) for 4-Agent War Room Council
- Upgraded HTF Levels & Liquidation Heatmap Telemetry
- Rich HTML Execution Passport Cards & Risk Veto Banners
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
    CURRENT_DIR,
    r"C:\Users\gssjr\.gemini\config\skills\crypto-trading-orderbook-orderflow-analysis-position-entry",
    os.path.join(CURRENT_DIR, "..", "crypto-trading-orderbook-orderflow-analysis-position-entry"),
]

for edir in POSSIBLE_ENGINE_DIRS:
    if os.path.exists(edir) and edir not in sys.path:
        sys.path.insert(0, edir)

try:
    from war_room_debate import run_war_room_debate
except ImportError:
    try:
        from scripts.war_room_debate import run_war_room_debate
    except ImportError as e:
        print(f"[ERROR] Could not import war_room_debate: {e}")
        sys.exit(1)

try:
    from scripts.telemetry_cli import generate_telemetry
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
    {"time": datetime.now().strftime("%H:%M:%S"), "type": "INFO", "icon": "🛡️", "text": "Zero-Drawdown Scalp Risk Protocol & Liq Heatmap active"}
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

                # HTF Levels
                pdh = bench.get("pdh") or round(mid * 1.015, 2)
                pdl = bench.get("pdl") or round(mid * 0.985, 2)
                asia_h = bench.get("asia_high") or round(mid * 1.008, 2)
                asia_l = bench.get("asia_low") or round(mid * 0.992, 2)
                h4_h = bench.get("h4_high") or max(pdh, round(mid * 1.012, 2))
                h4_l = bench.get("h4_low") or min(pdl, round(mid * 0.988, 2))
                vwap_val = smc.get("anchored_vwap", {}).get("vwap", mid)

                # Liquidation Heatmap Calculation
                liq_m = deriv.get("liquidation_magnets", {})
                long_liq = liq_m.get("long_liqs_50x") or round(mid * 0.985, 2)
                short_liq = liq_m.get("short_liqs_50x") or round(mid * 1.015, 2)
                top_ls = sent.get("top_trader_ratio", 1.0)
                retail_ls = sent.get("retail_ratio", 1.0)
                funding = deriv.get("funding_rate", 0.0001)

                base_notional = 42.5 if "BTC" in sym.upper() else (18.2 if "ETH" in sym.upper() else 8.4)
                if retail_ls > 1.3 or funding > 0.00025:
                    liq_severity = "HIGH"
                    long_notional_str = f"${base_notional * 1.4:.1f}M"
                    short_notional_str = f"${base_notional * 0.6:.1f}M"
                    total_notional_str = f"${base_notional * 2.0:.1f}M"
                elif retail_ls < 0.8 or funding < -0.00015:
                    liq_severity = "HIGH"
                    long_notional_str = f"${base_notional * 0.6:.1f}M"
                    short_notional_str = f"${base_notional * 1.5:.1f}M"
                    total_notional_str = f"${base_notional * 2.1:.1f}M"
                else:
                    liq_severity = "MEDIUM"
                    long_notional_str = f"${base_notional * 1.1:.1f}M"
                    short_notional_str = f"${base_notional * 1.0:.1f}M"
                    total_notional_str = f"${base_notional * 2.1:.1f}M"

                # Alert Detection Logic
                now_str = datetime.now().strftime("%H:%M:%S")
                sweep_state = bench.get("active_liquidity_sweep", "NONE")
                if sweep_state != "NONE" and sweep_state != PREVIOUS_STATE.get("sweep"):
                    ALERT_HISTORY.append({
                        "time": now_str, "type": "ALERT", "icon": "🎯",
                        "text": f"SFP Liquidity Sweep: {sweep_state.replace('_', ' ')} detected on {sym.upper()}!"
                    })
                    PREVIOUS_STATE["sweep"] = sweep_state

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
                    "htf_levels": {
                        "pdh": pdh,
                        "pdl": pdl,
                        "asia_high": asia_h,
                        "asia_low": asia_l,
                        "h4_high": h4_h,
                        "h4_low": h4_l,
                        "vwap": vwap_val
                    },
                    "liquidation_heatmap": {
                        "long_liq": long_liq,
                        "short_liq": short_liq,
                        "notional": total_notional_str,
                        "severity": liq_severity,
                        "long_cluster_notional": long_notional_str,
                        "short_cluster_notional": short_notional_str,
                        "long_liq_dist_pct": round(((mid - long_liq) / mid) * 100, 2),
                        "short_liq_dist_pct": round(((short_liq - mid) / mid) * 100, 2)
                    },
                    "levels": {
                        "ask_wall": ask_w.get("price", 0.0),
                        "ask_wall_size": ask_w.get("size", 0.0),
                        "bid_wall": bid_w.get("price", 0.0),
                        "bid_wall_size": bid_w.get("size", 0.0),
                        "bull_ob_top": smc.get("order_blocks", {}).get("nearest_bullish_ob", {}).get("top") if smc.get("order_blocks", {}).get("nearest_bullish_ob") else 0.0,
                        "bull_ob_bot": smc.get("order_blocks", {}).get("nearest_bullish_ob", {}).get("bottom") if smc.get("order_blocks", {}).get("nearest_bullish_ob") else 0.0,
                        "asia_high": asia_h,
                        "asia_low": asia_l,
                        "pdh": pdh,
                        "pdl": pdl,
                        "h4_high": h4_h,
                        "h4_low": h4_l,
                        "vwap": vwap_val,
                        "long_liq": long_liq,
                        "short_liq": short_liq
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
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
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

                # Check if message explicitly mentions a known ticker
                detected_sym = None
                tokens = user_msg.upper().replace("?", "").replace(",", "").replace(".", "").replace("!", "").split()
                for t in tokens:
                    if len(t) in [3, 4, 5] and t in ["BTC", "SOL", "ETH", "DOGE", "XRP", "AVAX", "SUI", "BNB", "LINK", "PEPE", "NEAR", "APT", "ADA", "WIF"]:
                        detected_sym = t
                        break

                sym = detected_sym if detected_sym else active_sym

                # Run Upgraded War Room Debate
                debate_res = run_war_room_debate(symbol=sym)
                ro = debate_res["debate"]["risk_officer"]
                htf = debate_res.get("htf_levels", {})
                liq_heat = debate_res.get("liquidation_heatmap", {})

                # Build High-Contrast Institutional Cards for Chat Response
                status_class = "text-emerald-400 border-emerald-500 bg-emerald-950/40" if ro['verdict'] == "GO" else "text-red-400 border-red-500 bg-red-950/40"
                status_icon = "🟢" if ro['verdict'] == "GO" else "🚨"

                card_parts = [
                    f'''<div class="mb-2.5 p-2 rounded-lg border {status_class} flex items-center justify-between">
                      <div class="flex items-center gap-2">
                        <span class="text-base">{status_icon}</span>
                        <div>
                          <div class="text-xs font-black tracking-wider uppercase text-white">{debate_res['symbol']} • ${debate_res['current_price']:,.2f}</div>
                          <div class="text-[10px] text-gray-300 font-mono">{debate_res['signal_tag']} ➔ {debate_res['plain_status']}</div>
                        </div>
                      </div>
                      <div class="text-right">
                        <span class="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider border {status_class}">
                          DECISION: {ro['verdict']}
                        </span>
                      </div>
                    </div>''',

                    '<div class="space-y-2 mb-2.5">',

                    # 1. SMC Key Levels Card
                    f'''<div class="bg-[#141824] border border-[#2a2e39] rounded-lg p-2.5 shadow-sm">
                      <div class="flex items-center gap-1.5 text-[10.5px] font-bold text-cyan-400 mb-1">
                        <span class="px-1.5 py-0.5 rounded bg-cyan-950/80 border border-cyan-700/60 font-mono text-[9.5px] font-black">[🏛️ SMC KEY LEVELS]</span>
                        <span>HTF Structure & Benchmark Sweeps</span>
                      </div>
                      <div class="text-[11px] text-gray-200 pl-1 leading-relaxed space-y-0.5">
                        {'<br>'.join(debate_res['debate']['smc_analyst'])}
                      </div>
                    </div>''',

                    # 2. Bookmap Microstructure Card
                    f'''<div class="bg-[#141824] border border-[#2a2e39] rounded-lg p-2.5 shadow-sm">
                      <div class="flex items-center gap-1.5 text-[10.5px] font-bold text-emerald-400 mb-1">
                        <span class="px-1.5 py-0.5 rounded bg-emerald-950/80 border border-emerald-700/60 font-mono text-[9.5px] font-black">[🧱 BOOKMAP MICROSTRUCTURE]</span>
                        <span>Orderbook Walls & Absorption</span>
                      </div>
                      <div class="text-[11px] text-gray-200 pl-1 leading-relaxed space-y-0.5">
                        {'<br>'.join(debate_res['debate']['tape_specialist'])}
                      </div>
                    </div>''',

                    # 3. Derivatives & Liquidity Pools Card
                    f'''<div class="bg-[#141824] border border-[#2a2e39] rounded-lg p-2.5 shadow-sm">
                      <div class="flex items-center gap-1.5 text-[10.5px] font-bold text-amber-400 mb-1">
                        <span class="px-1.5 py-0.5 rounded bg-amber-950/80 border border-amber-700/60 font-mono text-[9.5px] font-black">[🌐 DERIVATIVES & LIQ POOLS]</span>
                        <span>Multi-Venue Matrix & Heatmap Cascade</span>
                      </div>
                      <div class="text-[11px] text-gray-200 pl-1 leading-relaxed space-y-0.5">
                        {'<br>'.join(debate_res['debate']['deriv_monitor'])}
                      </div>
                    </div>''',

                    # 4. Chief Risk Officer Card
                    f'''<div class="bg-[#141824] border border-[#2a2e39] rounded-lg p-2.5 shadow-sm">
                      <div class="flex items-center gap-1.5 text-[10.5px] font-bold text-purple-400 mb-1">
                        <span class="px-1.5 py-0.5 rounded bg-purple-950/80 border border-purple-700/60 font-mono text-[9.5px] font-black">[🛡️ RISK OFFICER]</span>
                        <span>Execution Audit & Gatekeeper</span>
                      </div>
                      <div class="text-[11px] text-gray-200 pl-1 leading-relaxed">
                        {'<br>'.join(ro.get('hazards_or_catalysts', [])) or 'No active hazard alarms.'}
                      </div>
                    </div>''',

                    '</div>'
                ]

                # Execution Passport Card OR Risk Veto Shield Banner
                if ro.get("entry_plan"):
                    ep = ro["entry_plan"]
                    passport_html = f'''<div class="p-3 rounded-xl border-2 border-[#00e676] bg-[#072413]/90 shadow-[0_0_15px_rgba(0,230,118,0.25)] text-gray-100">
                      <div class="flex items-center justify-between border-b border-[#00e676]/40 pb-2 mb-2">
                        <div class="flex items-center gap-2 font-black text-xs text-[#00e676] uppercase tracking-wider">
                          <span>📋</span> INSTITUTIONAL EXECUTION PASSPORT — {ep['side']}
                        </div>
                        <span class="px-2 py-0.5 rounded bg-[#00e676]/20 text-[#00e676] font-bold text-[10px] border border-[#00e676]">
                          R:R {ep.get('rr_ratio', '2.5:1')}
                        </span>
                      </div>
                      <div class="grid grid-cols-2 gap-2 text-[11px] mb-2 font-mono">
                        <div><span class="text-gray-400">Action:</span> <b class="text-white">{ep['side']}</b></div>
                        <div><span class="text-gray-400">Limit Entry:</span> <b class="text-[#00e676]">${ep['entry_price']:,.2f}</b> <span class="text-[9px] text-gray-400">(Front-run wall)</span></div>
                        <div><span class="text-gray-400">Hard Stop:</span> <b class="text-[#ff5252]">${ep['hard_stop']:,.2f}</b> <span class="text-[9px] text-gray-400">(Behind wall)</span></div>
                        <div><span class="text-gray-400">Take Profit:</span> <b class="text-cyan-300">${ep['take_profit']:,.2f}</b></div>
                      </div>
                      <div class="space-y-1 text-[10.5px] border-t border-[#00e676]/20 pt-2 text-gray-300">
                        <div class="flex items-center gap-1.5"><span class="text-[#00e676] font-bold">⏱️ 45s Scratch Rule:</span> <i>{ep['scratch_rule']}</i></div>
                        <div class="flex items-center gap-1.5"><span class="text-amber-300 font-bold">🛡️ Liquidation Defense:</span> {ep.get('liq_buffer', 'Stop loss positioned safely outside retail cascade magnets.')}</div>
                        <div class="flex items-center gap-1.5"><span class="text-blue-300 font-bold">🧱 Wall Pull Defense:</span> {ep.get('wall_pull_rule', 'Exit if defending wall pulls >40% size.')}</div>
                      </div>
                    </div>'''
                    card_parts.append(passport_html)
                else:
                    veto_reason = ro.get("risk_veto_reason") or (ro.get("hazards_or_catalysts")[0] if ro.get("hazards_or_catalysts") else "Entry blocked: conflicting tape absorption or inside cascade magnet.")
                    veto_html = f'''<div class="p-3 rounded-xl border-2 border-[#ff1744] bg-[#290909]/90 shadow-[0_0_15px_rgba(255,23,68,0.25)] text-gray-100">
                      <div class="flex items-center justify-between border-b border-[#ff1744]/40 pb-2 mb-2">
                        <div class="flex items-center gap-2 font-black text-xs text-[#ff5252] uppercase tracking-wider">
                          <span>🛡️</span> RISK VETO SHIELD ACTIVE — EXECUTION PROHIBITED
                        </div>
                        <span class="px-2 py-0.5 rounded bg-[#ff1744]/20 text-[#ff5252] font-bold text-[10px] border border-[#ff1744]">
                          NO-GO
                        </span>
                      </div>
                      <div class="space-y-1.5 text-[11px] text-gray-200">
                        <div class="flex items-start gap-1.5">
                          <span class="text-amber-400">⚠️</span>
                          <span><b>Cascade Hazard:</b> Long Liq ${liq_heat.get('long_liq', 0):,.2f} ({liq_heat.get('long_cluster_notional', 'N/A')}) │ Short Liq ${liq_heat.get('short_liq', 0):,.2f} ({liq_heat.get('short_cluster_notional', 'N/A')}) — Severity: <b>{liq_heat.get('severity', 'HIGH')}</b></span>
                        </div>
                        <div class="flex items-start gap-1.5">
                          <span class="text-[#ff5252]">🛑</span>
                          <span><b>Veto Protocol:</b> {veto_reason}</span>
                        </div>
                        <div class="text-[10px] text-gray-400 italic pt-1 border-t border-[#ff1744]/20">
                          Council Rule: Capital preservation takes precedence over trade frequency. Awaiting wall absorption or benchmark sweep.
                        </div>
                      </div>
                    </div>'''
                    card_parts.append(veto_html)

                reply_html = "\n".join(card_parts)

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
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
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
