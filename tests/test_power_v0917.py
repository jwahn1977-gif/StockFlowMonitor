# -*- coding: utf-8 -*-
"""0.9.17: 전투력 상황판 - 능력치 식 · 대상 고르기 · 화면이 부르는 API 이름 (인터넷 없이 만든 자료로)."""
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
sys.path.insert(0, HERE)
import sfm_app  # noqa: E402
import sfm_market as market  # noqa: E402
import sfm_power as pw  # noqa: E402
import sfm_us as us  # noqa: E402
from test_screen_v0915 import rows_of  # noqa: E402


def fin(op, roe=10.0, opm=10.0, debt=120.0):
    def t(title, vals):
        return {"title": title, "values": vals}
    a = [{"key": "202412", "title": "", "est": False}, {"key": "202512", "title": "", "est": False}, {"key": "202612", "title": "", "est": True}]
    q = [{"key": k, "title": "", "est": False} for k in op]
    return {"annual": {"periods": a, "rows": [t("ROE", {"202412": 1.0, "202512": roe, "202612": 99.0}), t("영업이익률", {"202512": opm}), t("부채비율", {"202512": debt, "202612": None})]},
            "quarter": {"periods": q, "rows": [t("영업이익", op)]}}


class PowerTest(unittest.TestCase):
    def test_lin_wavg(self):
        self.assertEqual([pw.lin(x, 0, 20) for x in (-5, 0, 5, 20, 30)], [0, 0, 25, 100, 100])
        self.assertEqual([pw.lin(x, 200, 40) for x in (300, 200, 120, 40, 0)], [0, 0, 50, 100, 100])
        self.assertIsNone(pw.lin(None, 0, 1))
        self.assertEqual(pw.wavg([(100, 30), (None, 50), (0, 10)]), 75)
        self.assertIsNone(pw.wavg([(None, 1)]))

    def test_price_stats(self):
        rows = rows_of([10000] * 70, [100] * 70)                       # 값이 그대로이고 외국인이 날마다 산다
        ps = pw.price_stats(rows)
        self.assertEqual([i for i, p in enumerate(ps) if p][0], 59)    # 60 일이 찬 날부터
        tr, fl, en, st, r = ps[-1]
        self.assertAlmostEqual(tr, 50.0)                               # 평균과 같고 범위 한가운데
        self.assertAlmostEqual(st, 100.0)                              # 변동성 0 · 최고가 그대로
        self.assertAlmostEqual(r["r20"], 100 * 20 / sum(x["volume"] for x in rows[-20:]))
        self.assertIsNone(r["us"])                                     # 오른 날 · 내린 날이 없음
        up = pw.price_stats(rows_of([10000 + 50 * i for i in range(70)]))[-1]
        dn = pw.price_stats(rows_of([10000 - 50 * i for i in range(70)]))[-1]
        self.assertTrue(up[0] > 50 > dn[0] and up[3] > dn[3])
        self.assertEqual((up[4]["us"], dn[4]["us"]), (1.0, 0.0))

    def test_halted(self):
        rows = rows_of([10000] * 65)
        for r in rows[-25:]:
            r.update(open=0, high=0, low=0, volume=0)                  # 거래 정지: 고가 · 저가 · 거래량 0
        p = pw.price_stats(rows)[-1]
        self.assertIsNone(p[4]["r20"])
        self.assertGreater(p[4]["pos60"], 0.4)                         # 저가 0 이 범위에 들어가지 않음

    def test_quality(self):
        q, r = pw.quality(fin({"202509": 100.0, "202609": 150.0}), False)
        self.assertEqual((r["roe"], r["debt"], r["g"], r["gt"]), (10.0, 120.0, 0.5, None))      # 추정치 (99) 는 안 씀
        self.assertAlmostEqual(q, (50 * 30 + 50 * 25 + 50 * 20 + 100 * 25) / 100)
        self.assertIsNone(pw.quality(fin({"202609": 1.0}), True)[1]["debt"])                       # 금융업은 부채비율을 안 봄
        got = [pw.quality(fin({"202509": a, "202609": b}), False)[1] for a, b in ((-5.0, 3.0), (-5.0, -3.0), (5.0, -3.0))]
        self.assertEqual([(x["g"], x["gt"]) for x in got], [(1.0, "up"), (-1.0, "loss"), (-1.6, "down")])

    def test_value(self):
        def info(target=None, **k):
            return {"totalInfos": [{"key": a, "value": b} for a, b in k.items()], "consensusInfo": {"priceTargetMean": target} if target else None}
        v, r = pw.value(info("15,000", PER="20.00배", 추정PER="18.00배", PBR="0.50배", 배당수익률="2.50%"), 10000)
        self.assertEqual((r["per"], r["pbr"], r["div"], r["up"], r["loss"]), (18.0, 0.5, 2.5, 0.5, False))
        self.assertAlmostEqual(v, (50 * 35 + 100 * 25 + 100 * 25 + 50 * 15) / 100)
        v, r = pw.value(info(PER="N/A", EPS="-1,200원", PBR="4.00배"), 10000)
        self.assertTrue(r["loss"])
        self.assertEqual(v, 0.0)
        self.assertIsNone(pw.value({}, 10000)[0])

    def test_base(self):
        def st(i, sub):
            return {"code": "%05d0" % i, "name": "종목%d" % i, "cap": (1000 - i) * 1e8, "pct": 0.0, "price": 1.0, "group": "조선", "sub": sub}
        every = [st(i, "코스피" if i % 2 else "코스닥") for i in range(1, 400)]
        with mock.patch.object(us, "_cached", lambda k, s, f: every), mock.patch.object(market, "market_trend", lambda n: {"markets": {}}):
            b = pw.base(["003990", "000010", "AAPL.O", "069500", "069500"])
        self.assertEqual([sum(x["m"] == m for x in b["stocks"]) for m in ("KOSPI", "KOSDAQ")], [101, 50])        # 003990 은 코스피 100 위 밖 → 더함
        self.assertEqual(b["skipped"], ["069500"])
        self.assertEqual(len({x["c"] for x in b["stocks"]}), 151)

    def test_rows_failure(self):
        with mock.patch.object(pw, "one", side_effect=[{"c": "005930"}, None, OSError("끊김")]), mock.patch.object(pw, "ThreadPoolExecutor", lambda max_workers: _Seq()):
            r = pw.rows([["005930", ""], ["000660", ""], ["035420", ""], ["AAPL.O", ""]])
        self.assertEqual((len(r["rows"]), r["short"], r["failed"]), (1, ["000660"], ["035420"]))

    def test_screen_calls(self):
        for f in ("power.js", "screen.js"):
            with open(os.path.join(HERE, "..", "bin", "ui", f), encoding="utf-8") as h:
                names = set(re.findall(r'call\(\s*"([a-z_0-9]+)"', h.read()))
            self.assertTrue(names)
            self.assertEqual([n for n in names if not callable(getattr(sfm_app.Api, n, None))], [], f)


class _Seq:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def map(self, f, xs):
        return [f(x) for x in xs]


if __name__ == "__main__":
    unittest.main()
