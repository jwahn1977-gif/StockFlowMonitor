# -*- coding: utf-8 -*-
"""0.9.15: 전략 타점 (일목 · 볼린저 · 이평) · 조건검색 값 · 타점 알림 · 일정 · CSV (인터넷 없이 만든 자료로)."""
import datetime
import os
import random
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import sfm_alert as al  # noqa: E402
import sfm_app  # noqa: E402
import sfm_core as core  # noqa: E402
import sfm_screen as sc  # noqa: E402


def rows_of(px, frgn=None, start=datetime.date(2026, 1, 5)):
    out, d = [], start
    for i, p in enumerate(px):
        out.append({"date": d.strftime("%Y%m%d"), "open": p, "high": p + 2, "low": p - 2, "close": p, "volume": 1000 + i,
                    "frgn": frgn[i] if frgn else 0, "inst": 0, "indiv": 0, "has_flow": True, "hold": ""})
        d += datetime.timedelta(days=3 if d.weekday() == 4 else 1)
    return out


def walk(n, seed):
    r, p, out = random.Random(seed), 50000, []
    for _ in range(n):
        p = max(1000, p + r.randint(-1500, 1500))
        out.append(p)
    return out


class Strategy(unittest.TestCase):
    def test_ma_cross_day(self):
        px = [100] * 25 + [110] * 5 + [80] * 10
        s = sc.signals(rows_of(px), "ma")
        self.assertEqual([(x["i"], x["type"]) for x in s], [(25, "BUY"), (31, "SELL")])      # 직접 계산: 30 일째 5일합 520 = 20일평균 102.5 위, 31 일째 490 아래

    def test_boll_break(self):
        px = [100, 102] * 15 + [120, 121, 90]
        s = sc.signals(rows_of(px), "boll")
        self.assertEqual([(x["i"], x["type"]) for x in s if x["i"] >= 30], [(30, "BUY"), (32, "SELL")])

    def test_ichimoku_reference(self):
        """정의대로 따로 계산한 조건과 같은가"""
        px = walk(260, 7)
        rows = rows_of(px)
        H, L = [p + 2 for p in px], [p - 2 for p in px]
        m = lambda i, n: (max(H[i - n + 1:i + 1]) + min(L[i - n + 1:i + 1])) / 2.0   # noqa: E731
        buy = {i: px[i] > max((m(i - 26, 9) + m(i - 26, 26)) / 2, m(i - 26, 52)) and m(i, 9) > m(i, 26) and px[i] > m(i, 26) for i in range(77, 260)}
        sell = {i: px[i] < m(i, 26) for i in range(25, 260)}
        want = sorted([(i, "BUY") for i in range(78, 260) if buy[i] and not buy[i - 1]] + [(i, "SELL") for i in range(26, 260) if sell[i] and not sell[i - 1]])
        got = [(x["i"], x["type"]) for x in sc.signals(rows, "ichi")]
        self.assertEqual(got, want)
        self.assertTrue(any(t == "BUY" for _, t in got))

    def test_no_lookahead_and_warm(self):
        rows = rows_of(walk(260, 3))
        for key in ("ichi", "boll", "ma"):
            full = sc.signals(rows, key)
            for cut in (120, 200):
                self.assertEqual(sc.signals(rows[:cut], key), [x for x in full if x["i"] < cut])      # 뒷날 자료를 쓰지 않음
            w = sc.signals(rows[100:], key, rows[10:100])
            self.assertEqual([(x["date"], x["type"]) for x in w], [(x["date"], x["type"]) for x in full if x["i"] >= 100])

    def test_halted_day(self):
        rows = rows_of(walk(120, 5))
        rows[100].update(open=0, high=0, low=0)
        sc.signals(rows, "ichi")
        self.assertGreater(sc.metrics(rows, None)["high"], -100)


class Metrics(unittest.TestCase):
    def test_values(self):
        px = walk(140, 1)
        rows = rows_of(px, [random.Random(i).randint(-500, 500) for i in range(140)])
        m, R = sc.metrics(rows, None), core.analyze(rows)
        self.assertEqual(m["ret5"], round((px[-1] / px[-6] - 1) * 100, 2))
        self.assertEqual(m["score"], len(m["checks"]))
        self.assertEqual(m["sig"]["favg"]["ago"], 139 - R["signals"][-1]["i"])
        self.assertEqual(m["bt"]["total"], R["backtest"]["total"])

    def test_checks_same_as_signal(self):
        rows = rows_of(walk(140, 2), [random.Random(i).randint(-500, 500) for i in range(140)])
        for s in core.analyze(rows)["signals"]:
            self.assertEqual(core.analyze(rows[:s["i"] + 1])["state"]["checks"], s["checks"])

    def test_rsi_edges(self):
        self.assertIsNone(sc.rsi([1] * 14))
        self.assertEqual(sc.rsi(list(range(1, 40))), 100.0)
        self.assertAlmostEqual(sc.rsi(list(range(40, 1, -1))), 0.0)


class Calendar(unittest.TestCase):
    def test_due(self):
        self.assertEqual([(x["date"], x["name"]) for x in sc.report_due(datetime.date(2026, 12, 24))],
                         [("2027-03-31", "사업보고서 (2026 년)"), ("2027-05-17", "1분기보고서"), ("2027-08-16", "반기보고서")])

    def test_kind(self):
        self.assertEqual(sc.disc_kind("(주) 기업설명회(IR) 개최(안내공시)"), "IR")
        self.assertEqual(sc.disc_kind("연결재무제표기준영업(잠정)실적(공정공시)"), "실적")
        self.assertIsNone(sc.disc_kind("최대주주등소유주식변동신고서"))


class SigAlert(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        for p in (mock.patch.object(core, "ROOT", self.t.name), mock.patch.object(core, "CONFIG_PATH", os.path.join(self.t.name, "config", "settings.json")),
                  mock.patch.object(core, "DATA_DIR", os.path.join(self.t.name, "data")), mock.patch.object(al, "NOTIFY", None)):
            p.start()
            self.addCleanup(p.stop)

    def test_once_per_signal_day(self):
        r = al.rule_save({"code": "ALL", "kind": "sig_buy", "strat": "ma", "repeat": "daily", "order": {"side": "buy", "qty": 1}})
        self.assertEqual((r["strat"], r["order"], r["seen"]), ("ma", None, {}))
        sig = {"i": 9, "date": "20261223", "type": "BUY", "why": "시험", "close": 1000, "score": 0}
        with mock.patch.object(sc, "last_signal", lambda c, s: sig if c == "005930" else None):
            a, b = al.check(part="sig"), al.check(part="sig")
            self.assertEqual(([x["code"] for x in a], b), (["005930"], []))
            self.assertIn("▲ 매수 타점: 삼성전자", a[0]["title"])
            sig["date"] = "20261224"
            self.assertEqual(len(al.check(part="sig")), 1)
            sig.update(date="20261228", type="SELL")
            self.assertEqual(al.check(part="sig"), [])
        self.assertEqual(al.check(part="px"), [])            # 시세 규칙이 없으면 인터넷에 나가지 않음

    def test_all_only_for_signal(self):
        with self.assertRaises(ValueError):
            al.rule_save({"code": "ALL", "kind": "price_ge", "value": 1})

    def test_unconfirmed_day_excluded(self):
        px = [100] * 25 + [110]
        rows = rows_of(px)
        with mock.patch.object(core, "fetch_rows", lambda *a: {"rows": rows}), mock.patch.object(sc, "_warm", lambda *a: []):
            d = rows[-1]["date"]
            self.assertIsNone(sc.last_signal("005930", "ma", d, "1000"))               # 장중 - 오늘 일봉은 아직
            self.assertEqual(sc.last_signal("005930", "ma", d, "1540")["type"], "BUY")
            rows2 = [dict(r, frgn=10) for r in rows]
            rows2[-1]["has_flow"] = False
            with mock.patch.object(core, "fetch_rows", lambda *a: {"rows": rows2}):
                self.assertIsNone(sc.last_signal("005930", "favg", d, "2100"))         # 외국인 순매수가 아직 안 나온 날

    def test_due_hours(self):
        al._sig_at = 0.0
        k = lambda d, h: al.sig_due(datetime.datetime(2026, 12, d, h, 0))   # noqa: E731
        self.assertEqual([k(24, 7), k(24, 8), k(24, 21), k(24, 22), k(26, 10)], [False, True, True, False, False])

    def test_csv(self):
        r = sfm_app.Api().csv_save("타점/목록 005930", "일자,값\n26/12/23,\"1,000\"\n")
        self.assertTrue(r["ok"], r)
        self.assertTrue(os.path.basename(r["path"]).startswith("타점_목록_005930_"))
        with open(r["path"], "rb") as f:
            b = f.read()
        self.assertEqual(b, b"\xef\xbb\xbf" + "일자,값\r\n26/12/23,\"1,000\"\r\n".encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
