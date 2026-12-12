# -*- coding: utf-8 -*-
"""주봉 · 월봉 (v0.9.7): 일봉을 주 · 달로 묶는 규칙과, 네이버 주 · 월봉이 일봉 묶음과 같은지.
네트워크 시험은 접속이 안 되면 건너뜀 (SFM_OFFLINE=1 이면 항상 건너뜀)."""
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import sfm_core as core  # noqa: E402


def R(d, o, h, l, c, v):
    return {"date": d, "open": o, "high": h, "low": l, "close": c, "volume": v}


class AggregateTest(unittest.TestCase):
    def test_week_key_monday(self):
        self.assertEqual(core.period_key("20261210", "week"), "20261207")   # 목 → 그 주 월요일
        self.assertEqual(core.period_key("20261207", "week"), "20261207")
        self.assertEqual(core.period_key("20261213", "week"), "20261207")   # 일요일도 같은 주
        self.assertEqual(core.period_key("20261210", "month"), "202612")

    def test_week_ohlcv(self):
        rows = [R("20261207", 100, 110, 95, 105, 10), R("20261208", 105, 120, 101, 118, 20),
                R("20261211", 118, 119, 90, 92, 30), R("20261214", 93, 99, 91, 98, 5)]
        w = core.aggregate_rows(rows, "week")
        self.assertEqual(len(w), 2)
        self.assertEqual(w[0], R("20261211", 100, 120, 90, 92, 60))   # 시가 = 첫날, 고 · 저 = 최대 · 최소, 종가 = 마지막 날, 거래량 = 합
        self.assertEqual(w[1], R("20261214", 93, 99, 91, 98, 5))

    def test_halt_day_zero_prices(self):
        # 거래 정지일 (시가 · 고가 · 저가 0, 종가만) 은 저가를 0 으로 만들지 않는다
        rows = [R("20180427", 53380, 53639, 52440, 53000, 100), R("20180430", 0, 0, 0, 53000, 0),
                R("20180502", 0, 0, 0, 53000, 0), R("20180504", 53000, 53900, 51800, 51900, 50)]
        w = core.aggregate_rows(rows, "week")
        self.assertEqual(w[1]["low"], 51800)
        self.assertEqual(w[1]["open"], 53000)
        m = core.aggregate_rows(rows, "month")
        self.assertEqual([x["low"] for x in m], [52440, 51800])

    def test_month(self):
        rows = [R("20261130", 10, 12, 9, 11, 1), R("20261201", 11, 15, 10, 14, 2), R("20261231", 14, 14, 8, 9, 3)]
        m = core.aggregate_rows(rows, "month")
        self.assertEqual(m, [R("20261130", 10, 12, 9, 11, 1), R("20261231", 11, 15, 8, 9, 5)])


@unittest.skipIf(os.environ.get("SFM_OFFLINE"), "SFM_OFFLINE")
class NaverPeriodTest(unittest.TestCase):
    """네이버 주 · 월봉 = 같은 기간 일봉을 묶은 값 (시가 · 고가 · 저가 · 종가 · 거래량 모두)."""

    def _get(self, unit):
        end = time.strftime("%Y%m%d")
        try:
            day = core.fetch_ohlcv("005930", "20230101", end)
            per = core.fetch_period("005930", unit, "20230101", end)
        except Exception as e:   # 접속 안 됨
            self.skipTest("network: %s" % e)
        return list(day.values()), per

    def test_week_matches_daily(self):
        day, wk = self._get("week")
        agg = {x["date"]: x for x in core.aggregate_rows(day, "week")}
        last = wk[-52:]
        self.assertGreaterEqual(len(last), 50)
        diff = [r for r in last if agg.get(r["date"]) != r]
        self.assertEqual(diff, [])

    def test_month_matches_daily(self):
        day, mo = self._get("month")
        agg = {x["date"]: x for x in core.aggregate_rows(day, "month")}
        last = mo[-24:-1] if len(mo) > 24 else mo[1:-1]   # 첫 달은 2023-01-02 부터라 빠지는 날 없음
        diff = [r for r in last if agg.get(r["date"]) != r]
        self.assertEqual(diff, [])


if __name__ == "__main__":
    unittest.main()
