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
import urllib.error
import json
import sys
import os
import tempfile

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

import web_server
from web_server import HTTPServer, LiveTerminalHandler
from engine import metrics_engine

def run_tests():
    tmpdir_obj = tempfile.TemporaryDirectory()
    tmpdir = tmpdir_obj.name
    orig_pos_path = web_server.POSITIONING_HISTORY_PATH
    orig_wl_path = web_server.WATCHLIST_FILE
    orig_mwl_path = web_server.MEME_WATCHLIST_FILE
    orig_pos_buffers = {k: list(v) for k, v in web_server._POSITIONING_BUFFERS.items()}
    orig_de_buffers = {k: list(v) for k, v in metrics_engine._COIN_DE_BUFFER.items()}

    web_server.POSITIONING_HISTORY_PATH = os.path.join(tmpdir, "positioning_history.json")
    web_server.WATCHLIST_FILE = os.path.join(tmpdir, "user_watchlist.json")
    web_server.MEME_WATCHLIST_FILE = os.path.join(tmpdir, "user_meme_watchlist.json")
    with open(web_server.WATCHLIST_FILE, "w", encoding="utf-8") as f:
        json.dump(["BTC", "ETH", "SOL"], f)
    with open(web_server.MEME_WATCHLIST_FILE, "w", encoding="utf-8") as f:
        json.dump(["DOGE", "PEPE"], f)

    server = HTTPServer(("127.0.0.1", 0), LiveTerminalHandler)
    port = server.server_address[1]
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    print(f"[TEST] Web server started on isolated ephemeral port {port}")
    time.sleep(0.2)

    try:
        # Test 0: GET /health reports memory_mb cleanly
        print("\n--- TEST 0: GET /health ---")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=10) as resp:
            health_data = json.loads(resp.read().decode("utf-8"))
        assert resp.status == 200
        assert health_data.get("status") == "ok"
        assert float(health_data.get("memory_mb", 0.0)) > 0.0, f"Expected positive memory_mb, got {health_data}"
        print(f"Health OK: memory_mb={health_data['memory_mb']}")

        # Test 1: GET /api/telemetry?symbol=BTC&vol_tf=1m&ls_tf=5m
        print("\n--- TEST 1: GET /api/telemetry?symbol=BTC&vol_tf=1m&ls_tf=5m ---")
        url_telem = f"http://127.0.0.1:{port}/api/telemetry?symbol=BTC&vol_tf=1m&ls_tf=5m"
        req = urllib.request.Request(url_telem)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                status = resp.status
                body = resp.read().decode("utf-8")
                data = json.loads(body)
        except urllib.error.HTTPError as e:
            print("HTTPError on Test 1:", e.code, e.read().decode("utf-8"))
            raise
        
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

        # 5. Market Mode Module (4 Plain-English Modes)
        assert "market_mode" in data, "Missing 'market_mode'"
        mm = data["market_mode"]
        for k in ["mode", "label", "action", "color"]:
            assert k in mm, f"Missing key '{k}' in market_mode"
        assert mm["mode"] in ["ROCKET", "FALLING_KNIFE", "PING_PONG", "WHALE_SPONGE"], f"Invalid mode: {mm['mode']}"
        print(f"Market Mode: [{mm['mode']}] Label='{mm['label']}' Action='{mm['action']}' Color={mm['color']}")

        # 6. Live Alert Stream
        assert "recent_alerts" in data, "Missing 'recent_alerts'"
        assert isinstance(data["recent_alerts"], list), "recent_alerts must be a list"
        print(f"Recent Alerts count: {len(data['recent_alerts'])}")
        print(">>> TEST 1 (Core Telemetry, Radar & Market Mode) PASSED! <<<")

        # Test 2: Multi-Timeframe Parameter Switching & Decoupling
        print("\n--- TEST 2: GET /api/telemetry?symbol=BTC&vol_tf=5m&ls_tf=15m&oi_tf=1h ---")
        url_telem_mtf = f"http://127.0.0.1:{port}/api/telemetry?symbol=BTC&vol_tf=5m&ls_tf=15m&oi_tf=1h"
        req_mtf = urllib.request.Request(url_telem_mtf)
        with urllib.request.urlopen(req_mtf, timeout=10) as resp:
            data_mtf = json.loads(resp.read().decode("utf-8"))
        assert data_mtf.get("vol_timeframe") == "5m", f"Expected vol_timeframe 5m, got {data_mtf.get('vol_timeframe')}"
        assert data_mtf["volume_pressure"]["timeframe"] == "5m"
        assert data_mtf.get("ls_timeframe") == "15m", f"Expected ls_timeframe 15m, got {data_mtf.get('ls_timeframe')}"
        assert data_mtf["smart_money_mtf"]["timeframe"] == "15m"
        assert data_mtf.get("oi_timeframe") == "1h", f"Expected oi_timeframe 1h, got {data_mtf.get('oi_timeframe')}"
        assert "whales_vs_retail" in data_mtf, "Missing whales_vs_retail card payload"
        print(">>> TEST 2 (MTF Parameters & Decoupling) PASSED! <<<")

        # Test 3: POST /api/chat - Intent: debate
        print("\n--- TEST 3: POST /api/chat (Intent: debate) ---")
        url_chat = f"http://127.0.0.1:{port}/api/chat"
        payload = json.dumps({"message": "Debate BTC setup with stop loss and liquidation defense", "symbol": "BTC"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            chat_data = json.loads(resp.read().decode("utf-8"))

        assert chat_data.get("intent") == "debate"
        assert len(chat_data["dialogue"]) == 4, f"Expected 4 dialogue bubbles, got {len(chat_data['dialogue'])}"
        assert all(b.get("text", "").strip() for b in chat_data["dialogue"]), f"Empty bubble detected: {chat_data['dialogue']}"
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

        # Test 7: GET /api/telemetry includes adverse_selection payload
        print("\n--- TEST 7: Telemetry adverse_selection Dictionary ---")
        assert "adverse_selection" in data, "Telemetry payload missing 'adverse_selection' dict"
        adv_telem = data["adverse_selection"]
        for key in ["active", "side", "entry_price", "current_price", "elapsed_sec", "remaining_sec", "price_drift_bps", "max_adverse_bps", "adverse_flag", "toxic_alarm", "status_badge", "status_text"]:
            assert key in adv_telem, f"Missing key '{key}' in adverse_selection"
        print(f"Telemetry Adverse Selection State: Active={adv_telem['active']} Badge=[{adv_telem['status_badge']}] Text='{adv_telem['status_text']}'")
        print(">>> TEST 7 (Telemetry Adverse Selection Payload) PASSED! <<<")

        # Test 8: POST /api/trade_fill - Action: enter (LONG fill)
        print("\n--- TEST 8: POST /api/trade_fill (Action: enter) ---")
        url_fill = f"http://127.0.0.1:{port}/api/trade_fill"
        fill_payload = json.dumps({
            "action": "enter",
            "side": "long",
            "price": 65000.0,
            "symbol": "BTC",
            "window_sec": 60
        }).encode("utf-8")
        req_fill = urllib.request.Request(url_fill, data=fill_payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_fill, timeout=10) as resp:
            fill_resp = json.loads(resp.read().decode("utf-8"))
        assert fill_resp.get("status") == "ok", f"Expected ok status, got {fill_resp}"
        assert fill_resp.get("action") == "enter", f"Expected action enter, got {fill_resp.get('action')}"
        adv_fill = fill_resp.get("adverse_selection", {})
        assert adv_fill.get("active") is True, "Expected active fill to be True"
        assert adv_fill.get("side") == "long", f"Expected side 'long', got {adv_fill.get('side')}"
        assert adv_fill.get("entry_price") == 65000.0, f"Expected entry 65000.0, got {adv_fill.get('entry_price')}"
        assert adv_fill.get("symbol") == "BTC"
        assert "max_adverse_bps" in adv_fill
        assert "price_drift_bps" in adv_fill
        print(f"1-Click Fill Entered: Side={adv_fill['side'].upper()} @ ${adv_fill['entry_price']:,.2f} | MAE={adv_fill['max_adverse_bps']} bps")
        print(">>> TEST 8 (POST /api/trade_fill Enter) PASSED! <<<")

        # Test 9: GET /api/adverse_status
        print("\n--- TEST 9: GET /api/adverse_status ---")
        url_adv_status = f"http://127.0.0.1:{port}/api/adverse_status?symbol=BTC"
        req_status = urllib.request.Request(url_adv_status)
        with urllib.request.urlopen(req_status, timeout=10) as resp:
            adv_status = json.loads(resp.read().decode("utf-8"))
        assert adv_status.get("active") is True, "Active fill should be True"
        assert adv_status.get("side") == "long"
        assert adv_status.get("entry_price") == 65000.0
        assert "elapsed_sec" in adv_status
        assert "price_drift_bps" in adv_status
        assert "max_adverse_bps" in adv_status
        assert "adverse_flag" in adv_status
        assert "toxic_alarm" in adv_status
        print(f"Adverse Status: Elapsed={adv_status['elapsed_sec']}s Drift={adv_status['price_drift_bps']} bps MAE={adv_status['max_adverse_bps']} bps Flag={adv_status['adverse_flag']} Toxic={adv_status['toxic_alarm']}")
        print(">>> TEST 9 (GET /api/adverse_status) PASSED! <<<")

        # Test 10: POST /api/trade_fill - Action: clear / scratch
        print("\n--- TEST 10: POST /api/trade_fill (Action: clear) ---")
        clear_payload = json.dumps({"action": "clear"}).encode("utf-8")
        req_clear = urllib.request.Request(url_fill, data=clear_payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_clear, timeout=10) as resp:
            clear_resp = json.loads(resp.read().decode("utf-8"))
        assert clear_resp.get("status") == "ok"
        assert clear_resp.get("action") == "clear"
        assert clear_resp.get("adverse_selection", {}).get("active") is False
        assert clear_resp.get("adverse_selection", {}).get("side") is None
        assert clear_resp.get("adverse_selection", {}).get("entry_price") == 0

        # Verify status endpoint reflects cleared state
        req_cleared_status = urllib.request.Request(url_adv_status)
        with urllib.request.urlopen(req_cleared_status, timeout=10) as resp:
            cleared_status = json.loads(resp.read().decode("utf-8"))
        assert cleared_status.get("active") is False
        assert cleared_status.get("status_badge") == "STANDBY"
        print("Adverse tracker successfully reset to Standby.")
        print(">>> TEST 10 (POST /api/trade_fill Clear / Scratch) PASSED! <<<")

        # Test 11: Watchlist GET rejects mutations (405) & POST sanitizes symbols
        print("\n--- TEST 11: Watchlist POST-Only Mutations & XSS Sanitization ---")
        for bad_get in (
            f"http://127.0.0.1:{port}/api/watchlist?action=add&coin=XSS",
            f"http://127.0.0.1:{port}/api/meme_watchlist?action=add&coin=XSS",
        ):
            try:
                urllib.request.urlopen(bad_get, timeout=5)
                raise AssertionError(f"Expected 405 on mutating GET {bad_get}")
            except urllib.error.HTTPError as e:
                code = e.code
                e.close()
                assert code == 405, f"Expected 405, got {code}"

        req_bad_post = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/watchlist",
            data=json.dumps({"action": "add", "coin": "<>'\"&/\\;"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(req_bad_post, timeout=5)
            raise AssertionError("Expected 400 for symbol containing only unsafe characters")
        except urllib.error.HTTPError as e:
            code = e.code
            e.close()
            assert code == 400, f"Expected 400, got {code}"

        req_good_post = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/meme_watchlist",
            data=json.dumps({"action": "add", "coin": "WIF"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req_good_post, timeout=5) as resp:
            mwl_resp = json.loads(resp.read().decode("utf-8"))
        assert mwl_resp["watchlist"] == ["DOGE", "PEPE", "WIF"]
        print(">>> TEST 11 (Watchlist POST-Only & XSS Sanitization) PASSED! <<<")

        print("\n==========================================================================")
        print("🎉 ALL SERVER ENDPOINTS, MTF, WATCHLIST SECURITY & ADVERSE TRACKER PASSED!")
        print("==========================================================================")

    finally:
        server.shutdown()
        server.server_close()
        web_server.POSITIONING_HISTORY_PATH = orig_pos_path
        web_server.WATCHLIST_FILE = orig_wl_path
        web_server.MEME_WATCHLIST_FILE = orig_mwl_path
        from collections import deque
        web_server._POSITIONING_BUFFERS.clear()
        for k, v in orig_pos_buffers.items():
            web_server._POSITIONING_BUFFERS[k] = deque(v, maxlen=864)
        metrics_engine._COIN_DE_BUFFER.clear()
        for k, v in orig_de_buffers.items():
            metrics_engine._COIN_DE_BUFFER[k] = deque(v, maxlen=288)
        tmpdir_obj.cleanup()
        print("[TEST] Server stopped cleanly and isolated temp state discarded.")

if __name__ == "__main__":
    run_tests()
