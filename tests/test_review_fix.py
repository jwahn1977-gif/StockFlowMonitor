# -*- coding: utf-8 -*-
"""2026-12-12 코드 검토 (dev\\REVIEW_20261212.md) 높음 · 중간 항목 고친 것 시험 - 임시 폴더만 쓰고 네트워크는 쓰지 않는다."""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import sfm_core as core  # noqa: E402
import sfm_portfolio as pf  # noqa: E402


class ReviewFixTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = (pf.PF_PATH, core.CONFIG_PATH, pf._quotes)

    def tearDown(self):
        pf.PF_PATH, core.CONFIG_PATH, pf._quotes = self.old
        shutil.rmtree(self.dir, ignore_errors=True)

    # P2: 한 계좌를 골라도 다른 계좌 합계가 맞아야 한다
    def test_p2_per_account_with_selection(self):
        pf.PF_PATH = os.path.join(self.dir, "portfolio.json")
        acc = {"broker": "", "kr_rate": 0, "us_rate": 0, "us_min": 0}
        tr = lambda i, a, code: {"id": i, "account": a, "code": code, "name": code, "market": "KR", "date": "20261201",
                                 "side": "BUY", "qty": 10, "price": 1000, "fee": 0, "tax": 0, "memo": ""}
        with open(pf.PF_PATH, "w", encoding="utf-8") as f:
            json.dump({"accounts": [dict(acc, id="a1", name="가"), dict(acc, id="a2", name="나")],
                       "trades": [tr("t1", "a1", "005930"), tr("t2", "a2", "000660")]}, f, ensure_ascii=False)
        asked = []
        pf._quotes = lambda codes: (asked.append(list(codes)) or {c: {"price": 2000, "pct": 0} for c in codes}, "")
        s = pf.summary("a1")
        self.assertEqual(sorted(asked[0]), ["000660", "005930"])
        per = {p["id"]: p["total"]["KR"]["eval"] for p in s["per_account"]}
        self.assertEqual(per, {"a1": 20000, "a2": 20000})
        self.assertEqual(s["total"]["KR"]["eval"], 20000)          # 고른 계좌만

    # P4: 설정은 .tmp + replace, 깨지면 .bak 으로 살림
    def test_p4_settings_atomic_and_bak(self):
        core.CONFIG_PATH = os.path.join(self.dir, "config", "settings.json")
        s = core.load_settings()
        s["stocks"] = [{"code": "123456", "name": "가"}]
        core.save_settings(s)
        s["stocks"].append({"code": "654321", "name": "나"})
        core.save_settings(s)                                        # 첫 저장본이 .bak 이 됨
        with open(core.CONFIG_PATH, "w", encoding="utf-8") as f:
            f.write('{"stocks": [')                                   # 쓰다 만 파일
        got = core.load_settings()
        self.assertEqual([x["code"] for x in got["stocks"]], ["123456"])
        self.assertFalse([n for n in os.listdir(os.path.dirname(core.CONFIG_PATH)) if n.endswith(".tmp")])

    # P5: 기간 0 · 엉뚱한 값은 범위 안으로
    def test_p5_clean_rule(self):
        r = core.clean_rule({"vol_window": 0, "flow_days": "abc", "mfi_days": 9999, "near_pct": float("nan"), "min_score": 3.7})
        self.assertEqual(r["vol_window"], 1)
        self.assertEqual(r["flow_days"], core.DEFAULT_SETTINGS["rule"]["flow_days"])
        self.assertEqual(r["mfi_days"], 250)
        self.assertEqual(r["near_pct"], core.DEFAULT_SETTINGS["rule"]["near_pct"])
        self.assertEqual(r["min_score"], 3)

    # P7: 깨진 캐시는 None (→ 새로 받음)
    def test_p7_broken_cache(self):
        p = os.path.join(self.dir, "x.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write("{")
        self.assertIsNone(core.read_json(p))
        core.write_json(p, {"a": 1})
        self.assertEqual(core.read_json(p), {"a": 1})

    # P1: 토큰이 없거나 틀리면 403, 맞으면 답함. 화면 파일 (GET) 은 토큰 없이
    def test_p1_server_token(self):
        import sfm_app
        tok = sfm_app.new_token()
        srv = sfm_app.make_server(0, tok)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d" % srv.server_address[1]
        try:
            def post(h):
                req = urllib.request.Request(base + "/api/info", data=b"[]", headers=h, method="POST")
                try:
                    with urllib.request.urlopen(req, timeout=5) as r:
                        return r.status
                except urllib.error.HTTPError as e:
                    return e.code
            self.assertEqual(post({}), 403)
            self.assertEqual(post({"X-SFM-Token": "x" + tok}), 403)
            self.assertEqual(post({"X-SFM-Token": tok}), 200)
            with urllib.request.urlopen(base + "/index.html", timeout=5) as r:
                self.assertEqual(r.status, 200)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
