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
        # Test 1: GET /api/telemetry?symbol=BTC
        print("\n--- TEST 1: GET /api/telemetry?symbol=BTC ---")
        url_telem = f"http://127.0.0.1:{PORT}/api/telemetry?symbol=BTC"
        req = urllib.request.Request(url_telem)
        with urllib.request.urlopen(req, timeout=10) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            data = json.loads(body)
        
        print(f"Status Code: {status}")
        assert status == 200, f"Expected 200, got {status}"
        assert "symbol" in data, "Missing 'symbol'"
        assert "htf_levels" in data, "Missing 'htf_levels'"
        assert "liquidation_heatmap" in data, "Missing 'liquidation_heatmap'"
        
        htf = data["htf_levels"]
        print(f"HTF Levels: PDH={htf.get('pdh')} | PDL={htf.get('pdl')} | Asia High={htf.get('asia_high')} | 4H High={htf.get('h4_high')}")
        
        liq = data["liquidation_heatmap"]
        print(f"Liquidation Heatmap: Long Liq={liq.get('long_liq')} | Short Liq={liq.get('short_liq')} | Notional={liq.get('notional')} | Severity={liq.get('severity')}")
        print(">>> TEST 1 PASSED! <<<")

        # Test 2: POST /api/chat
        print("\n--- TEST 2: POST /api/chat ---")
        url_chat = f"http://127.0.0.1:{PORT}/api/chat"
        payload = json.dumps({"message": "Debate BTC setup with stop loss and liquidation defense", "symbol": "BTC"}).encode("utf-8")
        req_post = urllib.request.Request(url_chat, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req_post, timeout=15) as resp:
            status = resp.status
            body = resp.read().decode("utf-8")
            chat_data = json.loads(body)

        print(f"Status Code: {status}")
        assert status == 200, f"Expected 200, got {status}"
        assert "reply" in chat_data, "Missing 'reply' in chat response"
        reply = chat_data["reply"]
        
        # Verify council badges
        assert "[🏛️ SMC KEY LEVELS]" in reply, "Missing SMC council badge"
        assert "[🧱 BOOKMAP MICROSTRUCTURE]" in reply, "Missing Bookmap badge"
        assert "[🌐 DERIVATIVES & LIQ POOLS]" in reply, "Missing Derivatives badge"
        assert "[🛡️ RISK OFFICER]" in reply, "Missing Risk Officer badge"
        
        # Check for card structure (Passport or Risk Veto)
        has_passport = "INSTITUTIONAL EXECUTION PASSPORT" in reply
        has_veto = "RISK VETO SHIELD ACTIVE" in reply
        assert has_passport or has_veto, "Missing Execution Passport or Risk Veto Card"
        
        print(f"Verdict: {chat_data.get('verdict')}")
        print(f"Card Type Rendered: {'EXECUTION PASSPORT' if has_passport else 'RISK VETO SHIELD BANNER'}")
        print(f"Reply HTML preview (first 300 chars):\n{reply[:300]}...")
        print(">>> TEST 2 PASSED! <<<")

        print("\n====================================================")
        print("🎉 ALL SERVER ENDPOINTS TESTED & VERIFIED CLEANLY!")
        print("====================================================")

    finally:
        server.shutdown()
        server.server_close()
        print("[TEST] Server stopped cleanly.")

if __name__ == "__main__":
    run_tests()
