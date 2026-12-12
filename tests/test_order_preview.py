# -*- coding: utf-8 -*-
"""주문 계산 칸 [미리계산] (sfm_portfolio.order_preview) - 임시 포트폴리오 파일로 시험 (실제 config\\portfolio.json 은 건드리지 않음).
계산만 하고 주문은 내지 않는다."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import sfm_portfolio as pf  # noqa: E402


class OrderPreviewTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = pf.PF_PATH
        pf.PF_PATH = os.path.join(self.dir, "portfolio.json")
        with open(pf.PF_PATH, "w", encoding="utf-8") as f:
            json.dump({"accounts": [{"id": "a1", "name": "시험", "broker": "", "kr_rate": 0.015, "us_rate": 0, "us_min": 0}],
                       "trades": [{"id": "t1", "account": "a1", "code": "005930", "name": "삼성전자", "market": "KR",
                                   "date": "20261201", "side": "BUY", "qty": 10, "price": 200000, "fee": 300, "tax": 0, "memo": ""}]},
                      f, ensure_ascii=False)

    def tearDown(self):
        pf.PF_PATH = self.old
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_buy_average_down(self):
        r = pf.order_preview("a1", "005930", "BUY", 10, 180000)
        self.assertEqual(r["amount"], 1800000)
        self.assertEqual(r["fee"], 270)                  # floor(1,800,000 × 0.015 %)
        self.assertEqual(r["tax"], 0)
        self.assertEqual(r["net"], 1800270)
        self.assertEqual(r["hold_before"], 10)
        self.assertAlmostEqual(r["avg_before"], 200030)  # (2,000,000 + 300) / 10
        self.assertEqual(r["hold_after"], 20)
        self.assertAlmostEqual(r["avg_after"], (2000300 + 1800270) / 20)
        self.assertIsNone(r["realized"])

    def test_sell_tax_and_realized(self):
        r = pf.order_preview("a1", "005930", "SELL", 4, 210000)
        self.assertEqual(r["fee"], 126)                  # floor(840,000 × 0.015 %)
        self.assertEqual(r["tax"], 1680)                 # floor(840,000 × 0.20 %) 코스피 거래세
        self.assertEqual(r["net"], 840000 - 126 - 1680)
        self.assertEqual(r["hold_after"], 6)
        self.assertAlmostEqual(r["realized"], (210000 - 200030) * 4 - 126 - 1680)
        self.assertFalse(r["over"])

    def test_sell_over_holding(self):
        r = pf.order_preview("a1", "005930", "SELL", 15, 210000)
        self.assertTrue(r["over"])
        self.assertEqual(r["hold_after"], 0)

    def test_unknown_account_uses_first(self):
        self.assertEqual(pf.order_preview("zz", "005930", "BUY", 1, 1000)["account"], "a1")
        self.assertEqual([a["id"] for a in pf.accounts()], ["a1"])


    def test_no_account_default(self):
        # 계좌가 없으면 load() 가 '기본 계좌' (수수료율 0) 를 둔다 → 금액만 계산
        with open(pf.PF_PATH, "w", encoding="utf-8") as f:
            json.dump({"accounts": [], "trades": []}, f)
        r = pf.order_preview("", "005930", "BUY", 3, 187400)
        self.assertEqual(r["account"], "main")
        self.assertEqual((r["amount"], r["fee"], r["tax"], r["net"]), (562200, 0, 0, 562200))


if __name__ == "__main__":
    unittest.main()
