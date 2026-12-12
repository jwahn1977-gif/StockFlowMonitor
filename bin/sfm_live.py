# -*- coding: utf-8 -*-
"""StockFlowMonitor 장중 감시 - 실시간 현재가 · 지수 · 분봉 (5 · 10 · 30 분) · 분봉 추세 / 타점.

자료 출처: 네이버 금융 공개 시세 (증권사 키 없이, 약 7 초 주기로 바뀜). 파이썬 기본 라이브러리만 쓴다.
"""
import json
import time

import sfm_core as core

RT_URL = "https://polling.finance.naver.com/api/realtime/domestic/stock/%s"
IDX_URL = "https://polling.finance.naver.com/api/realtime/domestic/index/KOSPI,KOSDAQ"
MIN_URL = "https://api.stock.naver.com/chart/domestic/item/%s/minute%s?startDateTime=%s&endDateTime=%s"
UNITS = (5, 10, 30)          # 추세 표시에 쓰는 분봉
CHART_UNITS = (1, 3, 5, 10, 30)  # 차트로 고를 수 있는 분봉 (1 분봉 = 주소 끝 숫자 없음)


def _f(x):
    try:
        return float(str(x).replace(",", ""))
    except Exception:
        return None


def quotes(codes):
    """실시간 현재가 목록."""
    if not codes:
        return []
    d = json.loads(core._get(RT_URL % ",".join(codes), 8))
    out = []
    for r in d.get("datas", []):
        out.append({"code": r.get("itemCode"), "name": r.get("stockName"),
                    "price": _f(r.get("closePriceRaw")), "chg": _f(r.get("compareToPreviousClosePriceRaw")),
                    "pct": _f(r.get("fluctuationsRatioRaw")), "open": _f(r.get("openPriceRaw")),
                    "high": _f(r.get("highPriceRaw")), "low": _f(r.get("lowPriceRaw")),
                    "volume": _f(r.get("accumulatedTradingVolumeRaw")),
                    "value": _f(r.get("accumulatedTradingValueRaw")),
                    "status": r.get("marketStatus"), "time": str(r.get("localTradedAt", ""))[11:19],
                    "mkt": (r.get("stockExchangeType") or {}).get("name") or ""})   # KOSPI · KOSDAQ
    return out


def indices():
    d = json.loads(core._get(IDX_URL, 8))
    return [{"code": r.get("itemCode"), "name": r.get("stockName"), "price": _f(r.get("closePriceRaw")),
             "chg": _f(r.get("compareToPreviousClosePriceRaw")), "pct": _f(r.get("fluctuationsRatioRaw")),
             "status": r.get("marketStatus")} for r in d.get("datas", [])]


def minute_bars(code, unit=5, days=6):
    """분봉 [시각, 시가, 고가, 저가, 종가, 거래량] - 최근 days 일."""
    end = time.strftime("%Y%m%d") + "2359"
    start = time.strftime("%Y%m%d", time.localtime(time.time() - days * 86400)) + "0000"
    rows = json.loads(core._get(MIN_URL % (code, "" if int(unit) == 1 else int(unit), start, end), 15))
    return [{"t": r["localDateTime"][:12], "o": r["openPrice"], "h": r["highPrice"], "l": r["lowPrice"],
             "c": r["currentPrice"], "v": r["accumulatedTradingVolume"]} for r in rows]


def _ma(xs, n):
    return core.sma(xs, n)


def trend(bars):
    """분봉 추세 요약: 종가와 이동평균 20, 이동평균 5 와 20 의 위아래, 마지막 교차 시각."""
    if len(bars) < 21:
        return None
    c = [b["c"] for b in bars]
    m5, m20 = _ma(c, 5), _ma(c, 20)
    up = m5[-1] > m20[-1]
    cross = None
    for i in range(len(c) - 1, 20, -1):
        if (m5[i] > m20[i]) != (m5[i - 1] > m20[i - 1]):
            cross = bars[i]["t"]
            break
    return {"close": c[-1], "ma5": round(m5[-1], 1), "ma20": round(m20[-1], 1),
            "above20": c[-1] >= m20[-1], "up": up, "cross": cross}


def intraday_signals(bars, f_avg):
    """분봉 타점: 이동평균 5 / 20 교차, 종가의 외인평단 상향 돌파 / 하향 이탈."""
    c = [b["c"] for b in bars]
    m5, m20 = _ma(c, 5), _ma(c, 20)
    out = []
    for i in range(1, len(c)):
        if f_avg:
            if c[i - 1] < f_avg <= c[i]:
                out.append({"i": i, "t": bars[i]["t"], "type": "BUY", "why": "외인평단 상향 돌파", "px": c[i]})
            elif c[i - 1] >= f_avg > c[i]:
                out.append({"i": i, "t": bars[i]["t"], "type": "SELL", "why": "외인평단 하향 이탈", "px": c[i]})
        if m20[i] is not None and m20[i - 1] is not None:
            a, b = m5[i] > m20[i], m5[i - 1] > m20[i - 1]
            if a and not b:
                out.append({"i": i, "t": bars[i]["t"], "type": "BUY", "why": "이동평균 5 가 20 을 상향 교차", "px": c[i]})
            elif b and not a:
                out.append({"i": i, "t": bars[i]["t"], "type": "SELL", "why": "이동평균 5 가 20 을 하향 교차", "px": c[i]})
    return out, m5, m20


def _daily(code):
    """일봉 분석 결과 (평단) - 장중에는 바뀌지 않으므로 1 시간 안에 받은 것을 다시 쓴다."""
    s = core.load_settings()
    return core.run(code, s["start"], s["rule"], 3600)


def snapshot():
    """장중 감시 목록: 지수 + 종목별 실시간 현재가 · 외인평단 대비 괴리."""
    s = core.load_settings()
    kr = [x for x in s["stocks"] if core.is_kr(x["code"])]   # 미국 종목은 미국 시장 보기에서
    codes = [x["code"] for x in kr]
    out = {"time": time.strftime("%H:%M:%S"), "indices": [], "quotes": []}
    try:
        out["indices"] = indices()
    except Exception as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
    try:
        qs = {q["code"]: q for q in quotes(codes)}
    except Exception as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
        qs = {}
    for x in kr:
        q = qs.get(x["code"]) or {"code": x["code"], "price": None}
        q["name"] = x["name"]
        try:
            st = _daily(x["code"])["state"]
            q["f_avg"], q["i_avg"], q["p_avg"] = st["f_avg"], st["i_avg"], st["p_avg"]
            if q.get("price") and st["f_avg"]:
                q["gap"] = round((q["price"] / st["f_avg"] - 1.0) * 100.0, 2)
        except Exception:
            pass
        out["quotes"].append(q)
    return out


def chart(code, unit=5):
    """한 종목의 분봉 차트 자료 + 5 · 10 · 30 분 추세 + 분봉 타점."""
    unit = int(unit) if int(unit) in CHART_UNITS else 5
    st = _daily(code)["state"]
    bars = minute_bars(code, unit, 4 if unit == 1 else 6 if unit <= 10 else 14)
    sig, m5, m20 = intraday_signals(bars, st["f_avg"])
    tr = {}
    for u in UNITS:
        try:
            tr[str(u)] = trend(bars if u == unit else minute_bars(code, u, 6 if u <= 10 else 14))
        except Exception:
            tr[str(u)] = None
    rd = lambda xs: [None if x is None else round(x, 1) for x in xs]
    return {"code": code, "unit": unit, "bars": bars, "ma5": rd(m5), "ma20": rd(m20), "signals": sig,
            "trend": tr, "f_avg": st["f_avg"], "i_avg": st["i_avg"], "p_avg": st["p_avg"],
            "time": time.strftime("%H:%M:%S")}


if __name__ == "__main__":
    s = snapshot()
    print(s["time"], s["indices"])
    for q in s["quotes"]:
        print(q["name"], q.get("price"), q.get("pct"), q.get("f_avg"), q.get("gap"), q.get("time"), q.get("status"))
    c = chart("005930", 5)
    print(len(c["bars"]), c["bars"][-1], c["trend"])
    print(c["signals"][-5:])
