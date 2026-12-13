# -*- coding: utf-8 -*-
"""2026-12-13 코드 검토 (dev\\REVIEW_20261212.md) 낮음 항목 고친 것 시험 - 임시 폴더만 쓰고 네트워크는 쓰지 않는다."""
import datetime
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import sfm_alert as al  # noqa: E402
import sfm_core as core  # noqa: E402
import sfm_news as news  # noqa: E402


class ReviewLowTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = (core.ROOT, al.quotes, al._daily, news._get)
        core.ROOT = self.dir
        os.makedirs(os.path.join(self.dir, "config"), exist_ok=True)

    def tearDown(self):
        core.ROOT, al.quotes, al._daily, news._get = self.old
        shutil.rmtree(self.dir, ignore_errors=True)

    # P8: 날짜는 한국 시간
    def test_p8_kst(self):
        k = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
        self.assertEqual(core.kst(), k.strftime("%Y%m%d"))
        self.assertEqual(core.kst(days_ago=1), (k - datetime.timedelta(days=1)).strftime("%Y%m%d"))

    # P9: 상태 배지는 SELL 타점과 같은 문턱 (exit_pct)
    def test_p9_state_threshold(self):
        S = {"date": ["20261210", "20261211"], "close": [100.0, 98.0], "f_avg": [100.0, 100.0],
             "i_avg": [None, None], "p_avg": [None, None]}
        for k in ("vratio", "f_flow", "mfi", "frgn", "has_flow"):
            S[k] = [None, None]
        self.assertEqual(core.current_state(S, [], {"exit_pct": 5.0})["zone"], "above")     # 2 % 아래 - 손절 문턱 5 % 안
        self.assertEqual(core.current_state(S, [], {"exit_pct": 0.0})["zone"], "below")

    def _rule(self, **kw):
        r = dict(code="005930", name="삼성전자", kind="chg_le", value=-3, repeat="daily", enabled=True)
        r.update(kw)
        return al.rule_save(r)

    # P10: 등락률이 없으면 등락률 규칙은 울리지 않음 · R13: 장 밖 (CLOSE) 시세는 울리지 않음
    def test_p10_r13(self):
        self._rule()
        al.quotes = lambda codes: {"005930": {"price": 70000, "ratio": None, "vol": 1, "market": "OPEN", "name": ""}}
        self.assertEqual(al.check(), [])
        al.quotes = lambda codes: {"005930": {"price": 70000, "ratio": -5.0, "vol": 1, "market": "CLOSE", "name": ""}}
        self.assertEqual(al.check(), [])                       # 휴장 · 장 밖
        al.quotes = lambda codes: {"005930": {"price": 70000, "ratio": -5.0, "vol": 1, "market": "OPEN", "name": ""}}
        self.assertEqual(len(al.check()), 1)

    # P11: 규칙을 고쳐도 같은 종류면 평단 위 · 아래 기억 (side) 유지
    def test_p11_keep_side(self):
        r = self._rule(kind="favg_up", value=None)
        al._daily = lambda code: (60000.0, None)
        al.quotes = lambda codes: {"005930": {"price": 50000, "ratio": 0.0, "vol": 1, "market": "OPEN", "name": ""}}
        al.check()
        self.assertEqual(al.load()["rules"][0]["side"], "dn")
        r2 = al.rule_save(dict(r, memo="고침"))
        self.assertEqual(r2["side"], "dn")
        r3 = al.rule_save(dict(r2, kind="favg_dn"))
        self.assertIsNone(r3["side"])

    # P14: 공시 본문에서 meta · iframe · object · embed · base 도 지움
    def test_p14_sanitize(self):
        h = ('<p>a</p><meta http-equiv="refresh" content="0;url=x"><iframe src="x">q</iframe><OBJECT data="y">o</OBJECT>'
             '<embed src="z"><base href="w"><script>1</script><b onclick="z()">b</b>')
        news._get = lambda url, ttl=0: {"disclosure": {"contents": h}}
        out = news.disclosure_body("005930", 1)["html"]
        self.assertEqual(out, "<p>a</p><b>b</b>")

    # P15 · P12 · P13: 화면 코드 (글자 검사)
    def test_ui_static(self):
        ui = open(os.path.join(HERE, "..", "bin", "ui", "index.html"), encoding="utf-8").read()
        self.assertIn('"\'":"&#39;"', ui)                                # esc 가 ' 도 바꿈
        self.assertNotIn("c.buildMenu(c.opt.menu)", ui)                  # 언어 바꿀 때 메뉴 다시 만들지 않음
        self.assertEqual(len(re.findall(r"new A\(\)", ui)), 1)           # AudioContext 하나
        self.assertIn("if (!ALAC || ALAC.state", ui)


if __name__ == "__main__":
    unittest.main()
