"""
Automated Test Verification Script for Web Server Endpoints
Verifies:
1. GET /api/telemetry?symbol=BTC
2. POST /api/chat with {"message": "Debate BTC", "symbol": "BTC"}
3. Checks presence of htf_levels, liquidation_heatmap, and rich HTML cards
"""

import threading
import time
import urllib.request
import json
import sys
import os

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from web_server import HTTPServer, LiveTerminalHandler, PORT

def run_tests():
    server = HTTPServer(("127.0.0.1", PORT), LiveTerminalHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    print(f"[TEST] Web server started on port {PORT}")
    time.sleep(1.0)

    try:
        # Test 1: GET /api/telemetry?symbol=BTC&timeframe=5m
        print("\n--- TEST 1: GET /api/telemetry?symbol=BTC&timeframe=5m ---")
        url_telem = f"http://127.0.0.1:{PORT}/api/telemetry?symbol=BTC&timeframe=5m"
        req = urllib.request.Request(url_telem)
        with urllib.request.urlopen(req, timeout=10) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            data = json.loads(body)
        
        print(f"Status Code: {status}")
        assert status == 200, f"Expected 200, got {status}"
        assert data.get("symbol") == "BTC", f"Expected symbol BTC, got {data.get('symbol')}"
        assert data.get("timeframe") == "5m", f"Expected timeframe 5m, got {data.get('timeframe')}"
        assert "htf_levels" in data, "Missing 'htf_levels'"
        assert "liquidation_heatmap" in data, "Missing 'liquidation_heatmap'"
        assert "cvd_oscillator" in data, "Missing 'cvd_oscillator'"
        assert "klines" in data, "Missing 'klines'"
        
        cvd_osc = data["cvd_oscillator"]
        assert "cvd_series" in cvd_osc, "Missing 'cvd_series' in cvd_oscillator"
        assert "cvd_slope" in cvd_osc, "Missing 'cvd_slope' in cvd_oscillator"
        assert "cvd_divergence" in cvd_osc, "Missing 'cvd_divergence' in cvd_oscillator"
        print(f"CVD Oscillator: series_len={len(cvd_osc['cvd_series'])}, slope={cvd_osc['cvd_slope']}, div={cvd_osc['cvd_divergence']}")
        print(f"Klines count: {len(data['klines'])}")
        
        htf = data["htf_levels"]
        print(f"HTF Levels: PDH={htf.get('pdh')} | PDL={htf.get('pdl')} | Asia High={htf.get('asia_high')} | 4H High={htf.get('h4_high')}")
        
        liq = data["liquidation_heatmap"]
        print(f"Liquidation Heatmap: Long Liq={liq.get('long_liq')} | Short Liq={liq.get('short_liq')} | Notional={liq.get('notional')} | Severity={liq.get('severity')}")
        print(">>> TEST 1 PASSED! <<<")

        # Test 2: POST /api/chat - Intent: debate
        print("\n--- TEST 2: POST /api/chat (Intent: debate) ---")
        url_chat = f"http://127.0.0.1:{PORT}/api/chat"
        payload = json.dumps({"message": "Debate BTC setup with stop loss and liquidation defense", "symbol": "BTC"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            chat_data = json.loads(body)

        print(f"Status Code: {status}")
        assert status == 200, f"Expected 200, got {status}"
        assert chat_data.get("intent") == "debate", f"Expected intent debate, got {chat_data.get('intent')}"
        assert "dialogue" in chat_data, "Missing 'dialogue' in chat response"
        assert len(chat_data["dialogue"]) == 4, f"Expected 4 dialogue bubbles in debate, got {len(chat_data['dialogue'])}"
        assert "reply" in chat_data, "Missing 'reply' in chat response"
        reply = chat_data["reply"]
        
        # Verify council badges
        assert "[🏛️ SMC KEY LEVELS]" in reply, "Missing SMC council badge"
        assert "[🧱 BOOKMAP MICROSTRUCTURE]" in reply, "Missing Bookmap badge"
        assert "[🌐 DERIVATIVES & LIQ POOLS]" in reply, "Missing Derivatives badge"
        assert "[🛡️ RISK OFFICER]" in reply, "Missing Risk Officer badge"
        
        # Check for card structure (Passport or Risk Veto in dialogue)
        has_passport = "INSTITUTIONAL EXECUTION PASSPORT" in reply
        has_veto = "RISK VETO" in reply or "NO-GO" in reply or "VETO" in reply
        assert has_passport or has_veto, "Missing Execution Passport or Risk Veto in Council dialogue"
        
        print(f"Verdict: {chat_data.get('verdict')}")
        print(f"Outcome: {'EXECUTION PASSPORT CLEARED' if has_passport else 'RISK VETO DIALOGUE ENFORCED'}")
        print(">>> TEST 2 (Debate) PASSED! <<<")

        # Test 3: POST /api/chat - Intent: check_walls
        print("\n--- TEST 3: POST /api/chat (Intent: check_walls) ---")
        payload = json.dumps({"message": "Check resting walls and tape absorption for BTC", "symbol": "BTC", "intent": "check_walls"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            walls_data = json.loads(body)
        assert status == 200
        assert walls_data.get("intent") == "check_walls"
        assert walls_data["dialogue"][0]["agent"] == "bookmap", "Expected Bookmap to lead check_walls"
        print(f"Check Walls leader: {walls_data['dialogue'][0]['role']}")
        print(">>> TEST 3 (Check Walls) PASSED! <<<")

        # Test 4: POST /api/chat - Intent: check_liq
        print("\n--- TEST 4: POST /api/chat (Intent: check_liq) ---")
        payload = json.dumps({"message": "Check liq cascade risk on ETH", "symbol": "ETH"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            liq_res = json.loads(body)
        assert status == 200
        assert liq_res.get("intent") == "check_liq"
        assert liq_res["dialogue"][0]["agent"] == "deriv", "Expected Derivatives Quant to lead check_liq"
        print(f"Check Liq leader: {liq_res['dialogue'][0]['role']}")
        print(">>> TEST 4 (Check Liq) PASSED! <<<")

        # Test 5: POST /api/chat - Intent: entry_plan
        print("\n--- TEST 5: POST /api/chat (Intent: entry_plan) ---")
        payload = json.dumps({"message": "What is the exact entry plan and scratch rule?", "symbol": "SOL"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            plan_res = json.loads(body)
        assert status == 200
        assert plan_res.get("intent") == "entry_plan"
        assert plan_res["dialogue"][0]["agent"] == "risk", "Expected Risk Officer to lead entry_plan"
        print(f"Entry Plan leader: {plan_res['dialogue'][0]['role']}")
        print(">>> TEST 5 (Entry Plan) PASSED! <<<")

        print("\n====================================================")
        print("🎉 ALL SERVER ENDPOINTS & INTENTS TESTED CLEANLY!")
        print("====================================================")

    finally:
        server.shutdown()
        server.server_close()
        print("[TEST] Server stopped cleanly.")

if __name__ == "__main__":
    run_tests()
