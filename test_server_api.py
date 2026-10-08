"""
Automated Test Verification Script for Web Server Endpoints
Verifies:
1. GET /api/telemetry?symbol=BTC&vol_tf=1m&ls_tf=5m
   - Verifies volume_pressure, smart_money_mtf, distance_radar_matrix, dynamic_tactical_gameplan, recent_alerts
2. GET /api/telemetry?symbol=BTC&vol_tf=5m&ls_tf=15m
   - Verifies timeframe parameters vol_tf and ls_tf are honored
3. POST /api/chat with various intents (debate, check_walls, check_liq, entry_plan)
   - Checks presence of sequential dialogue bubbles and execution passport / veto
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
        # Test 1: GET /api/telemetry?symbol=BTC&vol_tf=1m&ls_tf=5m
        print("\n--- TEST 1: GET /api/telemetry?symbol=BTC&vol_tf=1m&ls_tf=5m ---")
        url_telem = f"http://127.0.0.1:{PORT}/api/telemetry?symbol=BTC&vol_tf=1m&ls_tf=5m"
        req = urllib.request.Request(url_telem)
        with urllib.request.urlopen(req, timeout=10) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            data = json.loads(body)
        
        print(f"Status Code: {status}")
        assert status == 200, f"Expected 200, got {status}"
        assert data.get("symbol") == "BTC", f"Expected symbol BTC, got {data.get('symbol')}"
        assert data.get("vol_timeframe") == "1m", f"Expected vol_timeframe 1m, got {data.get('vol_timeframe')}"
        assert data.get("ls_timeframe") == "5m", f"Expected ls_timeframe 5m, got {data.get('ls_timeframe')}"
        
        # 1. Volume Pressure Module
        assert "volume_pressure" in data, "Missing 'volume_pressure'"
        vp = data["volume_pressure"]
        for k in ["buy_pct", "sell_pct", "buy_vol", "sell_vol", "net_delta", "dominance", "timeframe"]:
            assert k in vp, f"Missing key '{k}' in volume_pressure"
        print(f"Volume Pressure (1m): Buy={vp['buy_pct']}% | Sell={vp['sell_pct']}% | Delta={vp['net_delta']} | Dominance={vp['dominance']}")

        # 2. Smart Money MTF Module
        assert "smart_money_mtf" in data, "Missing 'smart_money_mtf'"
        sm = data["smart_money_mtf"]
        for k in ["top_trader_long_pct", "retail_long_pct", "ratio", "timeframe", "bias"]:
            assert k in sm, f"Missing key '{k}' in smart_money_mtf"
        print(f"Smart Money MTF (5m): Whales={sm['top_trader_long_pct']}% | Retail={sm['retail_long_pct']}% | Bias={sm['bias']}")

        # 3. Enhanced Distance Radar Matrix Grid
        assert "distance_radar_matrix" in data, "Missing 'distance_radar_matrix'"
        drm = data["distance_radar_matrix"]
        for level in ["asia_high", "asia_low", "pdh", "pdl", "h4_high", "h4_low", "bull_ob", "bear_ob", "long_liq", "short_liq", "nearest_level"]:
            assert level in drm, f"Missing level '{level}' in distance_radar_matrix"
        nearest = drm["nearest_level"]
        print(f"Radar Matrix: Nearest={nearest.get('name')} at ${nearest.get('price'):,.2f} ({nearest.get('dist_pct'):+.2f}%) [{nearest.get('badge')}]")

        # 4. Dynamic Tactical Gameplan
        assert "dynamic_tactical_gameplan" in data, "Missing 'dynamic_tactical_gameplan'"
        dtg = data["dynamic_tactical_gameplan"]
        for k in ["playbook", "action", "summary", "wall_hazard", "proximity_trigger", "liquidation_buffer", "invalidation", "direction", "direction_badge"]:
            assert k in dtg, f"Missing key '{k}' in dynamic_tactical_gameplan"
        print(f"Tactical Gameplan: Direction=[{dtg['direction']}] ({dtg['direction_badge']}) Playbook=[{dtg['playbook']}] Action='{dtg['action']}'")

        # 5. Live Alert Stream
        assert "recent_alerts" in data, "Missing 'recent_alerts'"
        assert isinstance(data["recent_alerts"], list), "recent_alerts must be a list"
        print(f"Recent Alerts count: {len(data['recent_alerts'])}")
        print(">>> TEST 1 (Core Telemetry & Radar) PASSED! <<<")

        # Test 2: Multi-Timeframe Parameter Switching
        print("\n--- TEST 2: GET /api/telemetry?symbol=BTC&vol_tf=5m&ls_tf=15m ---")
        url_telem_mtf = f"http://127.0.0.1:{PORT}/api/telemetry?symbol=BTC&vol_tf=5m&ls_tf=15m"
        req_mtf = urllib.request.Request(url_telem_mtf)
        with urllib.request.urlopen(req_mtf, timeout=10) as resp:
            data_mtf = json.loads(resp.read().decode("utf-8"))
        assert data_mtf.get("vol_timeframe") == "5m", f"Expected vol_timeframe 5m, got {data_mtf.get('vol_timeframe')}"
        assert data_mtf["volume_pressure"]["timeframe"] == "5m"
        assert data_mtf.get("ls_timeframe") == "15m", f"Expected ls_timeframe 15m, got {data_mtf.get('ls_timeframe')}"
        assert data_mtf["smart_money_mtf"]["timeframe"] == "15m"
        print(">>> TEST 2 (MTF Parameters) PASSED! <<<")

        # Test 3: POST /api/chat - Intent: debate
        print("\n--- TEST 3: POST /api/chat (Intent: debate) ---")
        url_chat = f"http://127.0.0.1:{PORT}/api/chat"
        payload = json.dumps({"message": "Debate BTC setup with stop loss and liquidation defense", "symbol": "BTC"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            chat_data = json.loads(resp.read().decode("utf-8"))

        assert chat_data.get("intent") == "debate"
        assert len(chat_data["dialogue"]) == 4, f"Expected 4 dialogue bubbles, got {len(chat_data['dialogue'])}"
        reply = chat_data["reply"]
        assert "[🏛️ SMC KEY LEVELS]" in reply
        assert "[🧱 BOOKMAP MICROSTRUCTURE]" in reply
        assert "[🌐 DERIVATIVES & LIQ POOLS]" in reply
        assert "[🛡️ RISK OFFICER]" in reply
        has_passport = "INSTITUTIONAL EXECUTION PASSPORT" in reply
        has_veto = "RISK VETO" in reply or "NO-GO" in reply or "VETO" in reply
        assert has_passport or has_veto, "Missing Execution Passport or Risk Veto in Council dialogue"
        print(f"Debate Verdict: {chat_data.get('verdict')}")
        print(">>> TEST 3 (Debate) PASSED! <<<")

        # Test 4: POST /api/chat - Intent: check_walls
        print("\n--- TEST 4: POST /api/chat (Intent: check_walls) ---")
        payload = json.dumps({"message": "Check resting walls and tape absorption for BTC", "symbol": "BTC", "intent": "check_walls"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            walls_data = json.loads(resp.read().decode("utf-8"))
        assert walls_data.get("intent") == "check_walls"
        assert walls_data["dialogue"][0]["agent"] == "bookmap"
        print(f"Check Walls leader: {walls_data['dialogue'][0]['role']}")
        print(">>> TEST 4 (Check Walls) PASSED! <<<")

        # Test 5: POST /api/chat - Intent: check_liq
        print("\n--- TEST 5: POST /api/chat (Intent: check_liq) ---")
        payload = json.dumps({"message": "Check liq cascade risk on ETH", "symbol": "ETH"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            liq_res = json.loads(resp.read().decode("utf-8"))
        assert liq_res.get("intent") == "check_liq"
        assert liq_res["dialogue"][0]["agent"] == "deriv"
        print(f"Check Liq leader: {liq_res['dialogue'][0]['role']}")
        print(">>> TEST 5 (Check Liq) PASSED! <<<")

        # Test 6: POST /api/chat - Intent: entry_plan
        print("\n--- TEST 6: POST /api/chat (Intent: entry_plan) ---")
        payload = json.dumps({"message": "What is the exact entry plan and scratch rule?", "symbol": "SOL"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            plan_res = json.loads(resp.read().decode("utf-8"))
        assert plan_res.get("intent") == "entry_plan"
        assert plan_res["dialogue"][0]["agent"] == "risk"
        print(f"Entry Plan leader: {plan_res['dialogue'][0]['role']}")
        print(">>> TEST 6 (Entry Plan) PASSED! <<<")

        print("\n==========================================================================")
        print("🎉 ALL SERVER ENDPOINTS, MTF PARAMETERS & RADAR MATRIX TESTED CLEANLY!")
        print("==========================================================================")

    finally:
        server.shutdown()
        server.server_close()
        print("[TEST] Server stopped cleanly.")

if __name__ == "__main__":
    run_tests()
