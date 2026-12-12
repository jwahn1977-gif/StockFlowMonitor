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


if __name__ == "__main__":
    unittest.main()
