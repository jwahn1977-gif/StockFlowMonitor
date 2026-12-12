# -*- coding: utf-8 -*-
"""평단 식 검증 - 기준 엑셀 화면(삼성전자평단 시트, 11/30 ~ 12/09 행)의 값과 대조."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import sfm_core as c

PX = [191100, 194800, 195700, 200500, 190900, 186100, 181500, 182400]
FR = [5325042, 3194658, 1058446, 1966214, -2262327, -1204146, -92000, -137000]
IN = [-1050190, -259984, 505683, 1541220, 1753183, -174871, 144000, -107000]
PE = [-4172339, -2788603, -1497907, -3312609, 714660, 1264431, 0, 0]
F_REF = [186476, 188692, 189260, 190731, 190731, 190731, 190731, 190731]
I_REF = [211956, 211956, 211517, 210679, 209103, 209103, 208922, 208922]
P_REF = [238333, 238333, 238333, 238333, 237888, 237041, 237041, 237041]


def seeded(avg_after_first, q_after_first, px, nets):
    """첫 행 뒤의 (평단, Q) 를 알고 있을 때 나머지 행을 같은 식으로 잇는다."""
    avg, q, out = float(avg_after_first), float(q_after_first), [avg_after_first]
    for p, n in zip(px[1:], nets[1:]):
        if n > 0:
            avg = (avg * q + p * n) / (q + n)
            q += n
        else:
            q = max(0.0, q + n)
        out.append(avg)
    return out


class TestAvg(unittest.TestCase):
    def check(self, got, ref, tol=3e-4):
        # 기관 · 개인은 첫 행의 보유량 Q 를 화면 값(원 단위 반올림)에서 거꾸로 구해 0.03 % 까지 허용
        for g, r in zip(got, ref):
            self.assertLessEqual(abs(g - r) / r, tol, (got, ref))

    def test_foreign(self):
        self.check(seeded(186476, 8805492, PX, FR), F_REF, 1e-5)

    def test_inst(self):
        self.check(seeded(211956, 18219563 + 259984, PX, IN), I_REF)      # 12/01 순매도분을 더한 값

    def test_indiv(self):
        self.check(seeded(238333, 75460000 + 7599119, PX, PE), P_REF)     # 12/01 ~ 12/03 순매도분을 더한 값

    def test_series_same_formula(self):
        a, q = c.avg_cost_series([100, 110, 120, 90, 80], [10, 10, -5, 0, 15])
        self.assertEqual(a[0], 100)
        self.assertAlmostEqual(a[1], 105)
        self.assertAlmostEqual(a[2], 105)
        self.assertAlmostEqual(a[4], (105 * 15 + 80 * 15) / 30)
        self.assertEqual(q, [10, 20, 15, 15, 30])

    def test_reset(self):
        a, q = c.avg_cost_series([100, 110, 90], [10, -20, 5])
        self.assertEqual(q[1], 0)
        self.assertEqual(a[2], 90)

    def test_signals(self):
        rows = []
        px = [100, 100, 101, 104, 106, 103, 98, 97]
        fr = [10, 0, 0, 5, 5, 0, -3, 0]
        for i, (p, f) in enumerate(zip(px, fr)):
            rows.append({"date": "202601%02d" % (i + 1), "open": p, "high": p + 1, "low": p - 1, "close": p,
                         "volume": 1000, "frgn": f, "inst": 0, "indiv": -f})
        r = c.analyze(rows)
        kinds = [(s["date"], s["type"]) for s in r["signals"]]
        self.assertIn(("20260104", "BUY"), kinds)
        self.assertIn(("20260107", "SELL"), kinds)


if __name__ == "__main__":
    unittest.main()
