# -*- coding: utf-8 -*-
"""호가창 3 칸 배치 (v0.9.12, 옛 PC 명세 dev\\ref_hoga_20261212\\SPEC_호가_체결_v0910.md) 시험 - 네트워크는 쓰지 않는다.
quote_more 자료 꼴 (52 주 · 5 / 20 일 고저 · 두 거래일 정규장 1 분 종가) + 화면 코드 글자 검사."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import sfm_core as core  # noqa: E402
import sfm_live as live  # noqa: E402
import sfm_news as news  # noqa: E402


class QuoteMoreTest(unittest.TestCase):
    def setUp(self):
        self.old = (news._get, core.fetch_ohlcv, live.minute_bars)

    def tearDown(self):
        news._get, core.fetch_ohlcv, live.minute_bars = self.old

    def test_shape(self):
        news._get = lambda url, ttl=60, timeout=12, headers=None: {"high52wPrice": 374500.0, "high52wDate": "2026-06-19",
                                                                   "low52wPrice": 102700.0, "low52wDate": "2025-12-16"}
        days = ["202611%02d" % d for d in range(1, 26)]
        core.fetch_ohlcv = lambda code, s, e: {d: {"date": d, "high": 100 + i, "low": 50 + i} for i, d in enumerate(days)}
        bars = []
        for d in ("20261209", "20261210", "20261211"):
            for t in ("0800", "0900", "0901", "1530", "1600"):        # NXT 시간 (08:00 · 16:00) 은 빠짐
                bars.append({"t": d + t, "c": 1000.0})
        live.minute_bars = lambda code, unit, days: bars
        r = news.quote_more("005930")
        self.assertEqual(list(r), ["code", "hi52", "hi52d", "lo52", "lo52d", "hi5", "lo5", "hi20", "lo20", "days", "time"])
        self.assertEqual((r["hi52"], r["lo52d"]), (374500, "2025-12-16"))
        self.assertEqual((r["hi5"], r["lo5"]), (124, 70))            # 마지막 5 일: 높이 120 ~ 124, 낮이 70 ~ 74
        self.assertEqual((r["hi20"], r["lo20"]), (124, 55))
        self.assertEqual([d["date"] for d in r["days"]], ["20261210", "20261211"])
        self.assertEqual(r["days"][1]["t"], [900, 901, 1530])

    def test_failures_are_empty(self):
        def boom(*a, **k):
            raise OSError("no network")
        news._get = boom
        core.fetch_ohlcv = boom
        live.minute_bars = boom
        r = news.quote_more("005930")
        self.assertIsNone(r["hi52"])
        self.assertIsNone(r["hi5"])
        self.assertEqual(r["days"], [])

    def test_ui(self):
        ui = open(os.path.join(HERE, "..", "bin", "ui", "index.html"), encoding="utf-8").read()
        for s in ('td class="hpan"', "function hgInfo(", "function hgSpark(", "function hgTr(", "function hogaDelta(",
                  'class="tot3"', 'id="hgFull"', 'call("quote_more"', "hogaHTML(q, true)"):
            self.assertIn(s, ui)


if __name__ == "__main__":
    unittest.main()
