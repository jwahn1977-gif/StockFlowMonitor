# -*- coding: utf-8 -*-
"""호가 단위 · 상한가 · 하한가 계산 (sfm_news.tick_size · price_limits).
기대값 = 2026-12-11 다음 금융 상한가 · 하한가 (기준가 = 전일 종가) 와 대조해 같은 값."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import sfm_news as n  # noqa: E402


class TickTest(unittest.TestCase):
    def test_stock_ticks(self):
        # KRX 2023-01-25 개편 호가 단위 (유가증권 · 코스닥 같음)
        for price, t in ((1999, 1), (2000, 5), (4995, 5), (5000, 10), (19990, 10), (20000, 50), (49950, 50),
                         (50000, 100), (199900, 100), (200000, 500), (499500, 500), (500000, 1000), (1229000, 1000)):
            self.assertEqual(n.tick_size(price), t, price)

    def test_etf_ticks(self):
        self.assertEqual(n.tick_size(1258, etf=True), 1)
        self.assertEqual(n.tick_size(82025, etf=True), 5)


class LimitTest(unittest.TestCase):
    def test_daum_match(self):
        cases = [(182400, False, 237000, 127700),     # 삼성전자
                 (1229000, False, 1597000, 861000),   # SK하이닉스
                 (49850, False, 64800, 34900),        # 두산에너빌리티
                 (149000, False, 193700, 104300),     # LG전자
                 (97400, False, 126600, 68200),       # 에코프로비엠 (코스닥)
                 (1571, False, 2040, 1100),           # 흥아해운 (단위가 바뀌는 가격대)
                 (8890, False, 11550, 6230),          # 우리기술 (코스닥)
                 (82025, True, 106630, 57420),        # KODEX 200
                 (1258, True, 1635, 881)]             # KODEX 인버스
        for prev, etf, up, dn in cases:
            self.assertEqual(n.price_limits(prev, etf), (up, dn), prev)

    def test_empty(self):
        self.assertEqual(n.price_limits(0), (None, None))
        self.assertEqual(n.price_limits(None), (None, None))


if __name__ == "__main__":
    unittest.main()
