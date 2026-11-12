"""
Tier 1 Regression Test Suite (TDD)
Covers:
1. Passport builder crashes (`scalp_decision` NameError, `stop_dist` UnboundLocalError)
2. `POST /api/chat` nested `debate` unpacking & verdict preservation (`GO`/`NO-GO`/`CAUTION`)
3. Sub-cent meme precision in `web_server.compute_dynamic_tactical_gameplan` & `war_room_debate`
4. 1h OI delta (`delta_oi_1h_pct`) calculation & `1000`-prefix / Bybit-Binance failover
5. Watchlist XSS sanitization (`clean_symbol`, HTML rendering) & POST-only watchlist mutations
6. `/health` `psutil` memory, `requirements.txt`, `data/positioning_history.json` hygiene,
   `RUN_WAR_ROOM_CHAT.bat`, `htf_smc_engine.py`, `signal_panel.py`, `risk_protocol.py`, `live_hud.py`.
"""

import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from http.server import HTTPServer
from unittest.mock import patch

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

import web_server
import war_room_debate
import live_hud
from engine import data_fetcher, htf_smc_engine, risk_protocol


class Tier1RegressionTests(unittest.TestCase):
    def test_1_passport_gameplan_go_and_near_liq_no_crash(self):
        # 1A: GO verdict previously raised NameError: name 'scalp_decision' is not defined
        gp_long = web_server.compute_dynamic_tactical_gameplan(
            mid=85000.0,
            dec={"verdict": "GO", "signal_tag": "[🟢 BULLISH / LONG]"},
            skew=1.6,
            ask_w={"price": 85200.0, "qty": 12.0},
            bid_w={"price": 84900.0, "qty": 18.0},
            radar_matrix={"nearest_level": {"name": "PDH", "dist_pct": 0.24, "price": 85200.0, "badge": "CRITICAL"}},
            liq_data={"long_liq": 83500.0, "short_liq": 86500.0},
            coin="BTC",
            vol_press={"buy_pct": 68.0, "sell_pct": 32.0, "timeframe": "1m"},
            sm_mtf={"top_trader_long_pct": 62.0, "retail_long_pct": 45.0},
        )
        self.assertEqual(gp_long["direction"], "LONG")
        self.assertGreater(gp_long["active_entry"], 0.0)
        self.assertGreater(gp_long["active_stop"], 0.0)

        gp_short = web_server.compute_dynamic_tactical_gameplan(
            mid=85000.0,
            dec={"verdict": "GO", "signal_tag": "[🔴 BEARISH / SHORT]"},
            skew=0.6,
            ask_w={"price": 85100.0, "qty": 20.0},
            bid_w={"price": 84800.0, "qty": 9.0},
            radar_matrix={"nearest_level": {"name": "PDL", "dist_pct": -0.24, "price": 84800.0, "badge": "CRITICAL"}},
            liq_data={"long_liq": 83500.0, "short_liq": 86500.0},
            coin="BTC",
            vol_press={"buy_pct": 30.0, "sell_pct": 70.0, "timeframe": "1m"},
            sm_mtf={"top_trader_long_pct": 42.0, "retail_long_pct": 64.0},
        )
        self.assertEqual(gp_short["direction"], "SHORT")

        # 1B: near_liq + is_exhausted previously raised UnboundLocalError on stop_dist
        gp_liq = web_server.compute_dynamic_tactical_gameplan(
            mid=84000.0,
            dec={"verdict": "STAND_BY", "signal_tag": "[⚠️ CAUTION]"},
            skew=1.25,
            ask_w={"price": 84300.0, "qty": 10.0},
            bid_w={"price": 83920.0, "qty": 25.0},
            radar_matrix={
                "nearest_level": {
                    "name": "Long Liquidation Magnet",
                    "dist_pct": -0.15,
                    "price": 83870.0,
                    "badge": "CRITICAL",
                    "is_near": True,
                }
            },
            liq_data={"long_liq": 83870.0, "short_liq": 85500.0},
            coin="BTC",
            vol_press={"buy_pct": 55.0, "sell_pct": 45.0, "timeframe": "1m", "cvd_label": "BOUNCE"},
            sm_mtf={"top_trader_long_pct": 58.0, "retail_long_pct": 48.0},
        )
        self.assertEqual(gp_liq["playbook"], "SFP_LIQUIDATION_EXHAUSTION_ENTRY")
        self.assertEqual(gp_liq["direction"], "LONG")
        self.assertNotIn("0.00", gp_liq["execution_mandate"].split("behind")[0].split("Stop ")[-1])

    def test_2_passport_gameplan_subcent_meme_pricing(self):
        # 1000PEPE / PEPE sub-cent price ~$0.0045
        gp = web_server.compute_dynamic_tactical_gameplan(
            mid=0.0045,
            dec={"verdict": "GO", "signal_tag": "[🟢 BULLISH / LONG]"},
            skew=1.5,
            ask_w={"price": 0.00452, "qty": 1500000.0},
            bid_w={"price": 0.00448, "qty": 2000000.0},
            radar_matrix={
                "nearest_level": {"name": "PDH", "dist_pct": 0.44, "price": 0.00452, "badge": "NORMAL"}
            },
            liq_data={"long_liq": 0.00441, "short_liq": 0.00459},
            coin="1000PEPE",
            vol_press={"buy_pct": 65.0, "sell_pct": 35.0, "timeframe": "1m"},
            sm_mtf={"top_trader_long_pct": 60.0, "retail_long_pct": 45.0},
        )
        self.assertGreater(gp["hard_stop"], 0.0, f"hard_stop collapsed or negative: {gp['hard_stop']}")
        self.assertLess(gp["hard_stop"], gp["entry_long"])
        self.assertGreater(gp["target_price"], 0.0, f"target_price collapsed to 0: {gp['target_price']}")
        self.assertGreater(gp["target_price"], 0.0045)
        self.assertNotIn("$0.00 ", gp["status_headline"])
        self.assertNotIn("$0.00)", gp["liquidation_buffer"])

        # Ultra-sub-cent raw PEPE ~$0.0000045
        gp_raw = web_server.compute_dynamic_tactical_gameplan(
            mid=0.0000045,
            dec={"verdict": "GO", "signal_tag": "[🟢 BULLISH / LONG]"},
            skew=1.5,
            ask_w={"price": 0.00000452, "qty": 1e9},
            bid_w={"price": 0.00000448, "qty": 2e9},
            radar_matrix={"nearest_level": {"name": "PDH", "dist_pct": 0.44, "price": 0.00000452, "badge": "NORMAL"}},
            liq_data={"long_liq": 0.00000441, "short_liq": 0.00000459},
            coin="PEPE",
            vol_press={"buy_pct": 65.0, "sell_pct": 35.0, "timeframe": "1m"},
            sm_mtf={"top_trader_long_pct": 60.0, "retail_long_pct": 45.0},
        )
        self.assertGreater(gp_raw["hard_stop"], 0.0)
        self.assertLess(gp_raw["hard_stop"], gp_raw["entry_long"])
        self.assertGreater(gp_raw["target_price"], 0.0)

    def test_3_war_room_debate_subcent_meme_pricing(self):
        fake_telem = {
            "symbol": "PEPE",
            "metrics": {
                "mid_price": 0.0045,
                "skew_top10": 1.6,
                "major_bid_wall": {"price": 0.00448, "qty": 2000000.0},
                "major_ask_wall": {"price": 0.00452, "qty": 1500000.0},
            },
            "htf_smc": {
                "session_benchmarks": {},
                "order_blocks": {},
                "anchored_vwap": {"vwap": 0.00449},
                "htf_bias": "BULLISH",
            },
            "derivatives": {
                "lead_lag_matrix": {"lead_exchange": "Binance", "basis_hl_binance_bps": 1.2},
                "trader_sentiment": {"top_trader_ratio": 1.35, "retail_ratio": 0.9},
                "liquidation_magnets": {"long_liqs_50x": 0.00441, "short_liqs_50x": 0.00459},
                "funding_rate": -0.0001,
            },
            "auction_profile": {"air_pockets": []},
            "scalp_decision": {
                "verdict": "GO",
                "setup_type": "FRONT_RUN_LONG",
                "signal_tag": "[🟢 BULLISH / LONG]",
                "plain_status": "WALL ABSORPTION CONFIRMED",
                "entry_price": 0.004482,
                "hard_stop": 0.00446,
                "take_profit_front_run": 0.004519,
                "rationale": ["Bid absorption confirmed."],
            },
        }
        with patch.object(war_room_debate, "generate_telemetry", return_value=fake_telem):
            plan_res = war_room_debate.run_conversational_turn("PEPE", intent="entry_plan")
            ep = plan_res["entry_plan"]
            self.assertTrue(ep, "Expected non-empty entry_plan on GO")
            self.assertGreater(ep["entry_price"], 0.0, f"entry_price collapsed: {ep}")
            self.assertGreater(ep["hard_stop"], 0.0, f"hard_stop collapsed: {ep}")
            self.assertGreater(ep["take_profit"], 0.0, f"take_profit collapsed: {ep}")
            # entry_p - hard_stop (~0.000079), tp - entry_p (~0.000037) -> ratio ~ 0.5:1, NOT forced 1.0:1
            self.assertNotEqual(ep["rr_ratio"], "1.0:1")

            walls_res = war_room_debate.run_conversational_turn("PEPE", intent="check_walls")
            risk_msg = [d["text"] for d in walls_res["dialogue"] if d["agent"] == "risk"][0]
            self.assertNotIn("$1.00", risk_msg, f"Hardcoded +1.0 front-run leaked into sub-cent meme: {risk_msg}")
            self.assertNotIn("$0.00<", risk_msg, f"Sub-cent price truncated to $0.00: {risk_msg}")

            liq_res = war_room_debate.run_conversational_turn("PEPE", intent="check_liq")
            liq_risk_msg = [d["text"] for d in liq_res["dialogue"] if d["agent"] == "risk"][0]
            self.assertNotIn("$0.00<", liq_risk_msg)

    def test_4_post_api_chat_unwraps_debate_and_preserves_verdicts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_pos = web_server.POSITIONING_HISTORY_PATH
            orig_wl = web_server.WATCHLIST_FILE
            orig_mwl = web_server.MEME_WATCHLIST_FILE
            web_server.POSITIONING_HISTORY_PATH = os.path.join(tmpdir, "pos.json")
            web_server.WATCHLIST_FILE = os.path.join(tmpdir, "wl.json")
            web_server.MEME_WATCHLIST_FILE = os.path.join(tmpdir, "mwl.json")
            server = HTTPServer(("127.0.0.1", 0), web_server.LiveTerminalHandler)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                def post_chat(mock_payload, intent="debate"):
                    with patch.object(war_room_debate, "run_war_room_debate", return_value=mock_payload):
                        req = urllib.request.Request(
                            f"http://127.0.0.1:{port}/api/chat",
                            data=json.dumps({"symbol": "BTC", "intent": intent, "message": "audit"}).encode("utf-8"),
                            headers={"Content-Type": "application/json"},
                        )
                        with urllib.request.urlopen(req, timeout=5) as resp:
                            return json.loads(resp.read().decode("utf-8"))

                # Case A: nested GO verdict
                go_payload = {
                    "symbol": "BTC",
                    "verdict": "GO",
                    "entry_plan": {"side": "LONG", "entry_price": 85000.0},
                    "debate": {
                        "smc_analyst": ["SMC Bullish OB at 84900"],
                        "tape_specialist": ["Bid wall absorption 2.1x"],
                        "deriv_monitor": ["Funding negative squeeze fuel"],
                        "risk_officer": {
                            "verdict": "GO",
                            "hazards_or_catalysts": ["Cleared for limit long"],
                            "risk_veto_active": False,
                            "entry_plan": {"side": "LONG", "entry_price": 85000.0},
                        },
                    },
                }
                res_go = post_chat(go_payload)
                self.assertEqual(res_go["verdict"], "GO")
                for b in res_go["dialogue"]:
                    self.assertTrue(b["text"].strip(), f"Empty bubble for {b['agent']}")
                self.assertIn("SMC Bullish OB", res_go["dialogue"][0]["text"])
                self.assertIn("INSTITUTIONAL EXECUTION PASSPORT GRANTED", res_go["reply"])

                # Case B: nested NO-GO verdict ("GO" in "NO-GO" must NOT grant passport!)
                nogo_payload = {
                    "symbol": "BTC",
                    "verdict": "NO-GO",
                    "entry_plan": {},
                    "debate": {
                        "smc_analyst": ["SMC Bearish rejection"],
                        "tape_specialist": ["Wall pulling >40%"],
                        "deriv_monitor": ["Heavy long cascade at 83000"],
                        "risk_officer": {
                            "verdict": "NO-GO",
                            "hazards_or_catalysts": ["Wall pull veto active"],
                            "risk_veto_active": True,
                            "risk_veto_reason": "Execution vetoed: cascade magnet",
                            "entry_plan": {},
                        },
                    },
                }
                res_nogo = post_chat(nogo_payload)
                self.assertEqual(res_nogo["verdict"], "NO-GO")
                self.assertNotIn("INSTITUTIONAL EXECUTION PASSPORT GRANTED", res_nogo["reply"])
                self.assertIn("RISK VETO ACTIVE: NO-GO", res_nogo["reply"])

                # Case C: nested CAUTION verdict preserved verbatim
                caution_payload = {
                    "symbol": "BTC",
                    "verdict": "CAUTION",
                    "entry_plan": {},
                    "debate": {
                        "smc_analyst": ["Mid-range chop"],
                        "tape_specialist": ["Balanced 1.0x skew"],
                        "deriv_monitor": ["Neutral funding"],
                        "risk_officer": {
                            "verdict": "CAUTION",
                            "hazards_or_catalysts": ["Awaiting touch"],
                            "risk_veto_active": True,
                            "entry_plan": {},
                        },
                    },
                }
                res_caut = post_chat(caution_payload)
                self.assertEqual(res_caut["verdict"], "CAUTION")
                self.assertIn("Mid-range chop", res_caut["dialogue"][0]["text"])
                self.assertNotIn("INSTITUTIONAL EXECUTION PASSPORT GRANTED", res_caut["reply"])
            finally:
                server.shutdown()
                server.server_close()
                web_server.POSITIONING_HISTORY_PATH = orig_pos
                web_server.WATCHLIST_FILE = orig_wl
                web_server.MEME_WATCHLIST_FILE = orig_mwl

    def test_5_meme_delta_oi_1h_pct_and_1000_prefix_resolution(self):
        # 5A: compute_single_meme returns real non-null delta_oi_1h_pct and propagates into v_accel
        fake_oi_mtf = {
            "symbol": "1000PEPEUSDT",
            "venue": "Bybit",
            "1h": {"oi_delta_pct": 2.5, "current_oi": 1e10, "prior_oi": 9.756e9, "status": "STRONG"},
        }
        with web_server.SCREENER_OI_LOCK:
            web_server.SCREENER_OI_CACHE.clear()
        with patch.object(web_server, "fetch_binance_open_interest", return_value={"latest_oi": 2e10}), \
             patch.object(web_server, "fetch_binance_24h_ticker", return_value={"last_price": 0.0045, "volume_24h": 5e9}), \
             patch.object(web_server, "fetch_binance_depth", return_value=([], [[0.0045, 5e7]], 5.0)), \
             patch.object(web_server, "fetch_funding_rate", return_value={"funding_rate": -0.0002}), \
             patch.object(web_server, "fetch_multi_timeframe_open_interest", return_value=fake_oi_mtf):
            row_pepe = web_server.compute_single_meme("PEPE")
            row_1000 = web_server.compute_single_meme("1000PEPE")
            row_wif = web_server.compute_single_meme("WIF")

        for r in (row_pepe, row_1000, row_wif):
            self.assertIn("delta_oi_1h_pct", r)
            self.assertIsNotNone(r["delta_oi_1h_pct"])
            self.assertAlmostEqual(r["delta_oi_1h_pct"], 2.5, places=2)
            # With g_dir = 1.0 and delta_oi_1h_pct = 2.5 -> z_oi = 0.5 -> v_accel = 0.75 != 0.50
            self.assertAlmostEqual(r["v_accel"], 0.75, places=3)

        # 5B: fetch_multi_timeframe_open_interest handles SHIB->SHIB1000USDT Bybit alternate & 5m backfill
        class _FakeResp:
            def __init__(self, payload):
                self._b = json.dumps(payload).encode("utf-8")
            def read(self):
                return self._b
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=3):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "api.bybit.com" in url:
                # Simulate SHIB1000USDT succeeding on Bybit when 1000SHIBUSDT has empty list,
                # AND simulate 1h returning only 1 item while 5min has a 60-minute series for backfill!
                if "symbol=1000SHIBUSDT" in url:
                    return _FakeResp({"result": {"list": []}})
                if "symbol=SHIB1000USDT" in url:
                    if "intervalTime=1h" in url:
                        return _FakeResp({"result": {"list": [{"openInterest": "1040", "timestamp": "1700003600000"}]}})
                    if "intervalTime=5min" in url:
                        # 13 buckets (newest first, 5m apart: t0+3600s -> t0)
                        items = [
                            {"openInterest": str(1000.0 + (12 - i) * (40.0 / 12.0)), "timestamp": str((1700003600 - i * 300) * 1000)}
                            for i in range(13)
                        ]
                        return _FakeResp({"result": {"list": items}})
                    return _FakeResp({"result": {"list": [
                        {"openInterest": "1010", "timestamp": "1700003600000"},
                        {"openInterest": "1000", "timestamp": "1700003300000"},
                    ]}})
            # Simulate Binance geo-block / outage
            raise urllib.error.HTTPError(url, 451, "Unavailable For Legal Reasons", {}, None)

        with patch.object(data_fetcher.urllib.request, "urlopen", side_effect=fake_urlopen):
            res_shib = data_fetcher.fetch_multi_timeframe_open_interest("SHIB")
        self.assertIn("1h", res_shib)
        self.assertGreater(res_shib["1h"]["current_oi"], 0.0)
        self.assertAlmostEqual(res_shib["1h"]["oi_delta_pct"], 4.0, places=2)

    def test_6_watchlist_xss_and_post_only_mutations(self):
        # 6A: clean_symbol removes all XSS/injection chars in both modules
        dirty_inputs = [
            "<script>alert(1)</script>",
            "BTC');alert(1)//",
            'ETH" onclick="alert(1)',
            "PEPE&/\\;DROP",
        ]
        forbidden = set("<>'\"&/\\;")
        for bad in dirty_inputs:
            c1, p1 = web_server.clean_symbol(bad)
            c2, p2 = data_fetcher.clean_symbol(bad)
            self.assertFalse(any(ch in forbidden for ch in c1 + p1), f"Unsafe chars leaked in web_server.clean_symbol({bad!r}) -> {(c1, p1)}")
            self.assertFalse(any(ch in forbidden for ch in c2 + p2), f"Unsafe chars leaked in data_fetcher.clean_symbol({bad!r}) -> {(c2, p2)}")

        # 6B: HTML UI escapes symbols and avoids inline onclick="...('${...}')" interpolation
        html_path = os.path.join(CURRENT_DIR, "orderflow_live_terminal.html")
        with open(html_path, "r", encoding="utf-8") as f:
            html = f.read()
        self.assertNotIn("onclick=\"selectScreenerCoin('${", html)
        self.assertNotIn("onclick=\"removeMemeCoin('${", html)
        self.assertNotIn("onclick=\"removeWatchlistCoin('${", html)
        self.assertIn("escapeHtml", html)

        # 6C: HTTP GET mutating watchlist endpoints return 405 without mutating files; POST works
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_wl = web_server.WATCHLIST_FILE
            orig_mwl = web_server.MEME_WATCHLIST_FILE
            web_server.WATCHLIST_FILE = os.path.join(tmpdir, "wl.json")
            web_server.MEME_WATCHLIST_FILE = os.path.join(tmpdir, "mwl.json")
            with open(web_server.WATCHLIST_FILE, "w", encoding="utf-8") as f:
                json.dump(["BTC", "ETH"], f)
            with open(web_server.MEME_WATCHLIST_FILE, "w", encoding="utf-8") as f:
                json.dump(["DOGE", "PEPE"], f)

            server = HTTPServer(("127.0.0.1", 0), web_server.LiveTerminalHandler)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                for path in (
                    "/api/watchlist?action=add&coin=XSSCOIN",
                    "/api/watchlist?action=clear",
                    "/api/meme_watchlist?action=add&coin=XSSMEME",
                    "/api/meme_watchlist?action=preset&size=25",
                ):
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5)
                    code = ctx.exception.code
                    ctx.exception.close()
                    self.assertEqual(code, 405, f"Expected 405 on mutating GET {path}, got {code}")

                # Verify files unchanged after blocked GETs
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/watchlist", timeout=5) as r:
                    self.assertEqual(json.loads(r.read())["watchlist"], ["BTC", "ETH"])
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meme_watchlist", timeout=5) as r:
                    self.assertEqual(json.loads(r.read())["watchlist"], ["DOGE", "PEPE"])

                # Verify POST JSON works cleanly & rejects/sanitizes XSS
                req_add = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/watchlist",
                    data=json.dumps({"action": "add", "coin": "SOL"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(req_add, timeout=5) as r:
                    self.assertEqual(json.loads(r.read())["watchlist"], ["BTC", "ETH", "SOL"])
            finally:
                server.shutdown()
                server.server_close()
                web_server.WATCHLIST_FILE = orig_wl
                web_server.MEME_WATCHLIST_FILE = orig_mwl

    def test_7_health_psutil_hygiene_and_helper_scripts(self):
        # 7A: psutil in requirements.txt and /health reports > 0.0 memory_mb
        with open(os.path.join(CURRENT_DIR, "requirements.txt"), "r", encoding="utf-8") as f:
            reqs = f.read().lower()
        self.assertIn("psutil", reqs)

        server = HTTPServer(("127.0.0.1", 0), web_server.LiveTerminalHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
                health = json.loads(r.read().decode("utf-8"))
            self.assertEqual(health["status"], "ok")
            self.assertGreater(health["memory_mb"], 0.0)
        finally:
            server.shutdown()
            server.server_close()

        # 7B: data/positioning_history.json free of FAKECOIN999 while keeping legitimate coins
        with open(os.path.join(CURRENT_DIR, "data", "positioning_history.json"), "r", encoding="utf-8") as f:
            pos_data = json.load(f)
        self.assertNotIn("FAKECOIN999", pos_data.get("positioning", {}))
        self.assertIn("BTC", pos_data.get("positioning", {}))

        # 7C: RUN_WAR_ROOM_CHAT.bat points to existing war_room_chat.py
        with open(os.path.join(CURRENT_DIR, "RUN_WAR_ROOM_CHAT.bat"), "r", encoding="utf-8") as f:
            bat = f.read()
        self.assertNotIn("scripts\\war_room_chat.py", bat)
        self.assertIn("war_room_chat.py", bat)

        # 7D: htf_smc_engine.py maps '4h' -> '240' (not '460') in Bybit fallback URL
        seen_urls = []
        class _EmptyResp:
            def read(self): return b'{"result":{"list":[]}}'
            def __enter__(self): return self
            def __exit__(self, *a): return False
        def fake_htf_open(req, timeout=5):
            u = req.full_url if hasattr(req, "full_url") else str(req)
            seen_urls.append(u)
            if "fapi.binance.com" in u:
                raise RuntimeError("Force Bybit fallback")
            return _EmptyResp()
        with patch.object(htf_smc_engine.urllib.request, "urlopen", side_effect=fake_htf_open):
            htf_smc_engine.fetch_htf_klines("BTC", interval="4h", limit=10)
        bybit_urls = [u for u in seen_urls if "api.bybit.com" in u]
        self.assertTrue(bybit_urls)
        self.assertIn("interval=240", bybit_urls[0])
        self.assertNotIn("interval=460", bybit_urls[0])

        # 7E: signal_panel.py reads recent_alerts
        with open(os.path.join(CURRENT_DIR, "signal_panel.py"), "r", encoding="utf-8") as f:
            sp_src = f.read()
        self.assertIn("recent_alerts", sp_src)

        # 7F: risk_protocol.py reads sentiment_regime (detecting SHORT traps cleanly)
        dec_trap = risk_protocol.evaluate_scalp_setup(
            metrics={
                "mid_price": 100.0,
                "skew_top10": 1.0,
                "major_bid_wall": {"price": 99.5, "distance_pct": -0.5, "status": "CONFIRMED_REAL", "pull_pct": 0.0},
                "major_ask_wall": {"price": 100.5, "distance_pct": 0.5, "status": "CONFIRMED_REAL", "pull_pct": 0.0},
                "rvol_1m": 1.0,
                "stoch_k_1m": 50.0,
                "stoch_state": "NEUTRAL",
                "rolling_buffer": {},
            },
            derivatives={
                "trader_sentiment": {
                    "is_retail_trap": True,
                    "sentiment_regime": "OVERHEATED_CONSENSUS_SHORTS",
                    "interpretation": "Retail shorts crowded",
                },
                "oi_deltas": {},
                "lead_lag_matrix": {},
            },
            profile={},
            bids=[[99.9, 10]],
            asks=[[100.1, 10]],
            symbol="SOL",
            enabled=True,
        )
        self.assertEqual(dec_trap["setup_type"], "CROWDED_RETAIL_SHORT_TRAP")

        # 7G: live_hud.render_hud works with generate_telemetry schema (major_bid_wall/qty/pull_pct/lead_exchange)
        sample_telem = {
            "symbol": "1000PEPE",
            "venue": "Bybit",
            "scalp_decision": {
                "verdict": "GO",
                "signal_tag": "[🟢 BULLISH / LONG]",
                "plain_status": "BID WALL ABSORPTION",
                "setup_type": "FRONT_RUN_LONG",
                "entry_price": 0.004482,
                "hard_stop": 0.00446,
                "take_profit_front_run": 0.004519,
                "rationale": ["Confirmed"],
            },
            "metrics": {
                "mid_price": 0.0045,
                "microprice": 0.004502,
                "spread": 0.00001,
                "spread_deviation_bps": 2.2,
                "microprice_deviation_bps": 4.4,
                "skew_top10": 1.8,
                "bid_vol_top10": 500000.0,
                "ask_vol_top10": 280000.0,
                "displacement_regime": "BALANCED",
                "major_bid_wall": {"price": 0.00448, "qty": 2000000.0, "age_seconds": 55, "pull_pct": 0.0},
                "major_ask_wall": {"price": 0.00452, "qty": 1500000.0, "age_seconds": 50, "pull_pct": 0.0},
            },
            "derivatives": {
                "regime": "AGGRESSIVE_LONG_ACCUMULATION",
                "1m_oi_pct_delta": 0.12,
                "5m_oi_pct_delta": 0.45,
                "lead_lag_matrix": {
                    "lead_exchange": "Hyperliquid",
                    "basis_hl_binance_bps": 1.85,
                    "lead_lag_status": "BULLISH_LEADING",
                    "binance_mid": 0.004499,
                    "bybit_mid": 0.0045,
                    "hyperliquid_mid": 0.004501,
                },
                "trader_sentiment": {
                    "top_trader_ratio": 1.45,
                    "retail_ratio": 0.92,
                    "sentiment_regime": "SMART_MONEY_LONG_BACKING",
                },
            },
            "scalp_1m": {
                "volume_1m": 5000000.0,
                "buy_volume_1m": 3200000.0,
                "sell_volume_1m": 1800000.0,
                "rvol_1m": 2.1,
                "stoch_k_1m": 22.0,
                "stoch_d_1m": 19.0,
                "stoch_state": "OVERSOLD",
            },
            "auction_profile": {"profile_shape": "B_SHAPED", "poc_price": 0.004495, "profile_description": "Absorption"},
            "htf_smc": {"session_benchmarks": {"asia_high": 0.0046, "asia_low": 0.0044, "pdh": 0.0047, "pdl": 0.0043}, "order_blocks": {}, "anchored_vwap": {"vwap": 0.00449}},
        }
        buf = io.StringIO()
        with patch.object(live_hud.os, "system", return_value=0), redirect_stdout(buf):
            live_hud.render_hud(sample_telem, risk_enabled=True)
        hud_out = buf.getvalue()
        self.assertIn("Hyperliquid (+1.85 bps)", hud_out)
        self.assertIn("1.80x", hud_out)
        self.assertIn("B_SHAPED", hud_out)
        self.assertIn("2.10x", hud_out)
        self.assertIn("0.00448", hud_out)
        self.assertNotIn("0.0000", hud_out.split("TARGET ENTRY")[1].split("\n")[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
