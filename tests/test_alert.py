# -*- coding: utf-8 -*-
"""sfm_alert: 조건 판정 · 한 번 / 하루 한 번 · 외인평단 돌파 · 예약 매매 문구 (네트워크 없이)"""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import sfm_core as core  # noqa: E402
import sfm_alert as A  # noqa: E402


class AlertTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._root, core.ROOT = core.ROOT, self.tmp
        self.Q = {"005930": {"price": 182400.0, "ratio": -2.46, "vol": 30000000.0, "market": "OPEN", "name": "삼성전자"}}
        self._q, self._d = A.quotes, A._daily
        A.quotes = lambda codes: {c: self.Q[c] for c in codes if c in self.Q}
        A._daily = lambda code: (190000.0, 15000000.0)
        self.sent = []
        A.NOTIFY = lambda t, b: self.sent.append((t, b))

    def tearDown(self):
        core.ROOT, A.quotes, A._daily, A.NOTIFY = self._root, self._q, self._d, None

    def test_price_once(self):
        A.rule_save({"code": "005930", "name": "삼성전자", "kind": "price_le", "value": "183,000"})
        self.assertEqual(len(A.check()), 1)
        self.assertEqual(len(A.check()), 0)                       # 한 번 알리면 끔
        self.assertFalse(A.load()["rules"][0]["enabled"])
        self.assertEqual(len(self.sent), 1)

    def test_no_hit_and_validation(self):
        A.rule_save({"code": "005930", "kind": "price_ge", "value": 200000})
        self.assertEqual(A.check(), [])
        with self.assertRaises(ValueError):
            A.rule_save({"code": "NVDA", "kind": "price_ge", "value": 1})
        with self.assertRaises(ValueError):
            A.rule_save({"code": "005930", "kind": "price_ge", "value": ""})

    def test_daily_repeat_and_volume(self):
        A.rule_save({"code": "005930", "kind": "vol_ge", "value": 1.5, "repeat": "daily"})
        self.assertEqual(len(A.check()), 1)                       # 3000 만 ÷ 1500 만 = 2 배
        self.assertEqual(len(A.check()), 0)                       # 오늘은 다시 안 울림
        self.assertTrue(A.load()["rules"][0]["enabled"])

    def test_favg_cross(self):
        A.rule_save({"code": "005930", "kind": "favg_up"})
        self.assertEqual(A.check(), [])                          # 처음은 위치만 기억 (아래)
        self.Q["005930"]["price"] = 191000.0
        ev = A.check()
        self.assertEqual(len(ev), 1)
        self.assertIn("외인평단 위로 돌파", ev[0]["body"])

    def test_order_text(self):
        A.rule_save({"code": "005930", "name": "삼성전자", "kind": "price_le", "value": 183000,
                     "order": {"side": "buy", "qty": 10, "price": 182000}})
        ev = A.check()[0]
        self.assertTrue(ev["order"])
        self.assertIn("예약 매수 조건 도달", ev["title"])
        self.assertIn("10주 매수", ev["body"])
        self.assertIn("직접 주문", ev["body"])

    def test_disabled_all(self):
        A.rule_save({"code": "005930", "kind": "price_le", "value": 999999})
        A.set_enabled(False)
        self.assertEqual(A.check(), [])
        self.assertEqual(len(A.check(force=True)), 1)

    def test_watch_plan(self):
        """0.9.16 휴대폰 감시 시간표 - Rust 판 tests/core_test.rs watch_plan_times 와 같은 값"""
        import datetime
        def at(d, h, m):
            return datetime.datetime(2026, 12, d, h, m)          # 24 일 = 목요일
        p = A.watch_plan
        self.assertEqual(p(at(24, 10, 0), False, False), (0, 0))
        self.assertEqual(p(at(24, 10, 0), True, False)[0], 5 * 3600 + 31 * 60)
        self.assertEqual(p(at(24, 10, 0), True, True)[1], 1800)
        self.assertEqual(p(at(24, 16, 0), False, True), (240, 1800))
        self.assertEqual(p(at(24, 16, 0), True, False)[0], 0)
        self.assertEqual(p(at(26, 10, 0), True, True)[0], 0)     # 토요일
        self.assertEqual(p(at(24, 8, 50), True, False), (0, 300))
        t, n = at(25, 22, 30), 0                                 # 알람이 가장 늦게 와도 월요일 09:00 전에 깨어 있는가
        while True:
            hold, nxt = p(t, True, False)
            if hold:
                break
            t += datetime.timedelta(seconds=nxt + (0 if nxt <= 600 else min(nxt * 3 // 4, 3600)))
            n += 1
            self.assertLess(n, 80)
        self.assertTrue(at(28, 8, 55) <= t < at(28, 9, 0), t)

    def test_watch_plan_now(self):
        self.assertEqual(A.watch_plan_now(), (0, 0))             # 조건 없음 = 깨우지 않음
        r = A.rule_save({"code": "005930", "kind": "price_le", "value": 1})
        self.assertGreater(A.watch_plan_now()[1], 0)
        A.rule_toggle(r["id"], False)
        self.assertEqual(A.watch_plan_now(), (0, 0))
        A.rule_save({"code": "ALL", "kind": "sig_buy"})
        self.assertGreater(A.watch_plan_now()[1], 0)
        A.set_enabled(False)
        self.assertEqual(A.watch_plan_now(), (0, 0))


if __name__ == "__main__":
    unittest.main()
