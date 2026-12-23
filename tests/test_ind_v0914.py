# -*- coding: utf-8 -*-
"""0.9.14: 확인 조건 3 가지 (60일선 위 · 외인·기관 동반 · CMF) · 새 보조지표 (ADX · ATR · CMF) · 백테스트 (다음 거래일 시가 + 왕복 비용).
지표 기준값은 TA-Lib 0.8 (ADX · DI · ATR) 과 ta (CMF) 로 미리 계산해 둔 것 - 시험에는 두 라이브러리가 필요 없다. 네트워크는 쓰지 않는다."""
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import sfm_core as core  # noqa: E402

H = [10078, 10168, 10085, 10207, 10325, 10308, 10164, 10290, 10435, 10437, 10412, 10178, 10038, 10250, 10210, 10045, 10285, 10277, 10495, 10406, 10388, 10164, 9959, 9742, 9551, 9433, 9574, 9558, 9730, 9828, 10110, 10173, 10406, 10431, 10556, 10789, 11098, 11087, 10874, 11096, 11130, 11197, 10979, 10905, 11257, 11262, 11249, 11649, 11620, 11463, 11368, 11352, 11321, 11221, 11194, 10977, 10812, 10803, 10882, 10966]
L = [9720, 9778, 9916, 9950, 10070, 10068, 9993, 10039, 10168, 10396, 10092, 9861, 9822, 9910, 9875, 9840, 9936, 10118, 10161, 10338, 10109, 9778, 9621, 9422, 9306, 9297, 9266, 9410, 9382, 9548, 9786, 9915, 10117, 10214, 10296, 10518, 10663, 10823, 10729, 10696, 11018, 10922, 10771, 10821, 10735, 11071, 11097, 11125, 11335, 11257, 11200, 11152, 10940, 10923, 10849, 10779, 10596, 10560, 10687, 10791]
C = [9809, 10048, 10009, 10169, 10275, 10096, 10119, 10188, 10416, 10397, 10168, 9896, 9987, 10136, 9950, 10022, 10220, 10197, 10393, 10353, 10144, 9872, 9688, 9483, 9355, 9371, 9498, 9460, 9620, 9820, 10020, 10171, 10286, 10341, 10523, 10765, 11038, 10835, 10732, 11032, 11098, 10947, 10882, 10852, 11170, 11168, 11245, 11555, 11417, 11319, 11269, 11290, 11022, 11161, 10952, 10785, 10629, 10787, 10876, 10838]
V = [7186, 3220, 1594, 6605, 8445, 8133, 3133, 6174, 5516, 6338, 3761, 2674, 8653, 1773, 6221, 1775, 2587, 2787, 5099, 7702, 1968, 4374, 5800, 8977, 4728, 4580, 1777, 2935, 8692, 2173, 5681, 6774, 1170, 4014, 3476, 6147, 3097, 1284, 1002, 5272, 1287, 1014, 5101, 2702, 3719, 8336, 8550, 7448, 7892, 4146, 5535, 8801, 8648, 3780, 1845, 6670, 4989, 8347, 1871, 5434]
AT = [13, 14, 19, 26, 27, 28, 40, 59]
REF = {"adx": [None, None, None, None, 20.547823, 19.643094, 30.502087, 25.11155],
       "p": [None, 22.671831, 28.203599, 19.437053, 18.598234, 21.635137, 37.790102, 22.029648],
       "m": [None, 19.158179, 14.378184, 29.373835, 28.106188, 25.337328, 12.303248, 19.535945],
       "atr": [None, 254.928571, 243.641401, 259.199419, 251.256603, 258.166846, 262.997052, 252.385369],
       "cmf": [None, None, 0.010045, -0.172917, -0.202554, -0.212109, 0.161491, 0.052263]}


def rows_of(opens, closes, frgn=None, inst=None):
    n = len(closes)
    return [{"date": str(20260101 + i), "open": opens[i], "high": max(opens[i], closes[i]) + 1, "low": min(opens[i], closes[i]) - 1,
             "close": closes[i], "volume": 1000, "frgn": (frgn or [0] * n)[i], "inst": (inst or [0] * n)[i], "indiv": 0} for i in range(n)]


class Backtest(unittest.TestCase):
    S = {"date": ["d0", "d1", "d2", "d3", "d4"], "open": [100, 110, 120, 90, 95], "close": [105, 115, 100, 92, 99]}

    @staticmethod
    def sig(i, t, score=7):
        return {"i": i, "date": "d%d" % i, "type": t, "score": score}

    def test_next_open_and_cost(self):
        b = core.backtest(self.S, [self.sig(0, "BUY"), self.sig(2, "SELL")], 0, 0.25)
        t = b["trades"][0]
        self.assertEqual((t["in"], t["in_px"], t["out"], t["out_px"], t["days"], t["open"]), ("d1", 110, "d3", 90, 2, False))
        self.assertEqual(t["ret"], round((90 / 110 * 0.9975 - 1) * 100, 2))
        self.assertEqual(b["buy_hold"], round((99 / 105 * 0.9975 - 1) * 100, 2))
        # 자산: d1 115/110 = 최고, d3 시가에 90/110 x 0.9975 로 팔림
        self.assertEqual(b["mdd"], round((90 / 110 * 0.9975 / (115 / 110) - 1) * 100, 2))
        self.assertEqual(b["hold_mdd"], round((92 / 115 - 1) * 100, 2))
        self.assertIsNone(b["pending"])

    def test_last_day_signal_is_pending(self):
        b = core.backtest(self.S, [self.sig(4, "BUY")])
        self.assertEqual((b["count"], b["pending"], b["mdd"]), (0, {"type": "BUY", "date": "d4"}, 0))
        b = core.backtest(self.S, [self.sig(0, "BUY"), self.sig(4, "SELL")])
        self.assertEqual((b["count"], b["trades"][0]["open"], b["pending"]["type"]), (1, True, "SELL"))

    def test_zero_open_uses_close(self):
        S = dict(self.S, open=[100, 0, 120, 90, 95])
        self.assertEqual(core.backtest(S, [self.sig(0, "BUY")])["trades"][0]["in_px"], 115)

    def test_min_score_and_empty(self):
        self.assertEqual(core.backtest(self.S, [self.sig(0, "BUY", 2)], 3)["count"], 0)
        self.assertEqual(core.analyze([])["backtest"]["count"], 0)

    def test_cost_rule(self):
        self.assertEqual(core.clean_rule({})["cost_pct"], 0.25)
        self.assertEqual(core.clean_rule({"cost_pct": 99})["cost_pct"], 5.0)
        self.assertEqual(core.clean_rule({"cost_pct": "0"})["cost_pct"], 0.0)


class Checks(unittest.TestCase):
    def test_new_checks(self):
        """61 번째 날 외국인 순매수 시작: 60일선 위 · 동반은 조건이 맞을 때만, 타점 자체는 같다."""
        px = [100 + i for i in range(62)]
        fr = [0] * 60 + [10, 0]
        for inst, both in ((5, True), (-5, False)):
            r = core.analyze(rows_of(px, px, fr, [0] * 60 + [inst, 0]))
            s = r["signals"][0]
            self.assertEqual((s["i"], s["type"], s["score"]), (60, "BUY", len(s["checks"])))
            self.assertIn("60일선 위", s["checks"])
            self.assertEqual("외인·기관 동반" in s["checks"], both)
        short = core.analyze(rows_of(px[:30], px[:30], [0] * 28 + [10, 0]))["signals"][0]
        self.assertNotIn("60일선 위", short["checks"])          # 60 일이 안 됨 → 판정하지 않음

    def test_cmf_reference(self):
        got = core.cmf(H, L, C, V, 20)
        for i, x in zip(AT, REF["cmf"]):
            self.assertEqual(got[i] is None, x is None, i)
            if x is not None:
                self.assertAlmostEqual(got[i], x, places=5)


@unittest.skipUnless(shutil.which("node"), "node 없음")
class ChartIndicators(unittest.TestCase):
    def test_reference(self):
        with open(os.path.join(HERE, "..", "bin", "ui", "chart.js"), encoding="utf-8") as f:
            src = f.read()
        js = "var window={};" + src[src.index("function trueRange"):src.index("window.SFM_IND")] + (
            "var d=JSON.parse(require('fs').readFileSync(0,'utf8')),x=adx(d.H,d.L,d.C,14);"
            "console.log(JSON.stringify({adx:x.a,p:x.p,m:x.m,atr:atr(d.H,d.L,d.C,14),cmf:cmf(d.H,d.L,d.C,d.V,20)}));")
        r = subprocess.run(["node", "-e", js], input=json.dumps({"H": H, "L": L, "C": C, "V": V}), capture_output=True, text=True,
                           encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        for k, xs in REF.items():
            for i, x in zip(AT, xs):
                self.assertEqual(got[k][i] is None, x is None, (k, i, got[k][i], x))
                if x is not None:
                    self.assertAlmostEqual(got[k][i], x, places=5, msg=(k, i))


if __name__ == "__main__":
    unittest.main()
