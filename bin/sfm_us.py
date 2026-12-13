# -*- coding: utf-8 -*-
"""StockFlowMonitor 미국 시장 · 시장 지도.

- 미국 지수 · 관심 종목 실시간 시세 · 종목 일봉 · 종목 찾기
- 시장 지도 자료: 미국 (NASDAQ · NYSE · AMEX 시가총액 상위, 섹터 · 업종) / 한국 (코스피 · 코스닥, 업종 79 개)
자료 출처: 네이버 금융 공개 시세. 파이썬 기본 라이브러리만 쓴다.
"""
import json
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

import sfm_core as core

US_RT = "https://polling.finance.naver.com/api/realtime/worldstock/stock/%s"
US_IDX = "https://polling.finance.naver.com/api/realtime/worldstock/index/.IXIC,.DJI,.INX,.SOX"
US_DAY = "https://api.stock.naver.com/chart/foreign/item/%s/day?startDateTime=%s0000&endDateTime=%s2359"
US_LIST = "https://api.stock.naver.com/stock/exchange/%s/marketValue?page=%d&pageSize=100"
KR_GROUPS = "https://m.stock.naver.com/api/stocks/industry?page=1&pageSize=100"
KR_GROUP = "https://m.stock.naver.com/api/stocks/industry/%s?page=%d&pageSize=100"
SEARCH = "https://ac.stock.naver.com/ac?q=%s&target=stock"

DEFAULT_WATCH = ["AAPL.O", "NVDA.O", "MSFT.O", "AMZN.O", "GOOGL.O", "META.O", "AVGO.O", "TSLA.O"]
# TRBC 경제 섹터 (업종 코드 앞 두 자리)
SECTOR = {"50": "에너지", "51": "소재", "52": "산업재", "53": "경기소비재", "54": "필수소비재", "55": "금융",
          "56": "헬스케어", "57": "기술", "58": "기술", "59": "유틸리티", "60": "부동산", "61": "정부 기관",
          "62": "교육", "63": "기타"}
SECTOR_EN = {"에너지": "Energy", "소재": "Materials", "산업재": "Industrials", "경기소비재": "Consumer Cyclicals",
             "필수소비재": "Consumer Non-Cyclicals", "금융": "Financials", "헬스케어": "Healthcare", "기술": "Technology",
             "유틸리티": "Utilities", "부동산": "Real Estate", "정부 기관": "Government", "교육": "Academic", "기타": "Other"}
_cache = {}


def _f(x):
    try:
        return float(str(x).replace(",", ""))
    except Exception:
        return None


def _cached(key, sec, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < sec:
        return hit[1]
    v = fn()
    _cache[key] = (time.time(), v)
    return v


def _raw(r, k):
    v = r.get(k + "Raw")
    return _f(v if v is not None else r.get(k))


# ---------------------------------------------------------------- 미국 시세
def us_watch_list():
    s = core.load_settings()
    return s.get("us_watch") or list(DEFAULT_WATCH)


def us_quotes(codes):
    if not codes:
        return []
    d = json.loads(core._get(US_RT % ",".join(codes), 10))
    out = []
    for r in d.get("datas", []):
        ex = r.get("stockExchangeType") or {}
        out.append({"code": r.get("reutersCode"), "symbol": r.get("symbolCode"), "name": r.get("stockName"),
                    "price": _raw(r, "closePrice"), "chg": _raw(r, "compareToPreviousClosePrice"),
                    "pct": _raw(r, "fluctuationsRatio"), "open": _raw(r, "openPrice"),
                    "high": _raw(r, "highPrice"), "low": _raw(r, "lowPrice"),
                    "volume": _raw(r, "accumulatedTradingVolume"), "status": r.get("marketStatus"),
                    "exchange": ex.get("name"), "time": str(r.get("localTradedAt", ""))[:19].replace("T", " "),
                    "over": _over(r.get("overMarketPriceInfo"))})
    return out


def _over(o):
    """시간외 (프리마켓 · 애프터마켓) 가격."""
    if not isinstance(o, dict) or not o.get("overPrice"):
        return None
    return {"type": o.get("tradingSessionType", {}).get("text") if isinstance(o.get("tradingSessionType"), dict) else o.get("tradingSessionType"),
            "price": _f(o.get("overPrice")), "pct": _f(o.get("fluctuationsRatio")),
            "time": str(o.get("localTradedAt", ""))[:19].replace("T", " ")}


def us_indices():
    d = json.loads(core._get(US_IDX, 10))
    return [{"code": r.get("reutersCode"), "name": r.get("indexName"), "price": _raw(r, "closePrice"),
             "chg": _raw(r, "compareToPreviousClosePrice"), "pct": _raw(r, "fluctuationsRatio"),
             "status": r.get("marketStatus")} for r in d.get("datas", [])]


def us_snapshot():
    out = {"time": time.strftime("%H:%M:%S"), "indices": [], "quotes": [], "watch": us_watch_list()}
    try:
        out["indices"] = us_indices()
    except Exception as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
    try:
        q = {x["code"]: x for x in us_quotes(out["watch"])}
        out["quotes"] = [q[c] for c in out["watch"] if c in q]
    except Exception as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
    return out


def us_chart(code, days=365):
    days = max(1, min(int(days), 3650))   # Rust 판 us_chart 와 같게 (2026-12-13 검토 R10)
    end = core.kst()
    start = core.kst(days_ago=days)

    def load():
        rows = json.loads(core._get(US_DAY % (urllib.parse.quote(code), start, end), 15))
        return [{"t": r["localDate"], "o": r["openPrice"], "h": r["highPrice"], "l": r["lowPrice"],
                 "c": r["closePrice"], "v": r["accumulatedTradingVolume"]} for r in rows]
    bars = _cached("day:%s:%s" % (code, days), 300, load)
    c = [b["c"] for b in bars]
    rd = lambda xs: [None if x is None else round(x, 3) for x in xs]
    return {"code": code, "bars": bars, "ma20": rd(core.sma(c, 20)), "ma60": rd(core.sma(c, 60))}


def us_search(q):
    q = str(q).strip()
    if not q:
        return []
    d = json.loads(core._get(SEARCH % urllib.parse.quote(q), 10))
    return [{"code": it.get("reutersCode"), "symbol": it.get("code"), "name": it.get("name"),
             "market": it.get("typeName"), "nation": it.get("nationCode")}
            for it in d.get("items", []) if it.get("category") == "stock"][:12]


def us_watch_set(codes):
    s = core.load_settings()
    s["us_watch"] = [c for c in dict.fromkeys(codes) if c]
    core.save_settings(s)
    return s["us_watch"]


# ---------------------------------------------------------------- 시장 지도
def _us_list(n):
    def page(arg):
        ex, p = arg
        try:
            return json.loads(core._get(US_LIST % (ex, p), 15)).get("stocks", [])
        except Exception:
            return []
    pages = max(1, (n + 99) // 100)
    jobs = [(ex, p) for ex in ("NASDAQ", "NYSE") for p in range(1, pages + 1)] + [("AMEX", 1)]
    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = [r for lst in ex.map(page, jobs) for r in lst]
    seen, out = set(), []
    for r in rows:
        code = r.get("reutersCode")
        cap = _f(r.get("marketValueRaw"))
        if not code or code in seen or not cap:
            continue
        seen.add(code)
        ind = r.get("industryCodeType") or {}
        sec = SECTOR.get(str(ind.get("code") or r.get("reutersIndustryCode") or "")[:2], "기타")
        out.append({"code": code, "symbol": r.get("symbolCode"), "name": r.get("stockName"),
                    "cap": cap, "pct": _raw(r, "fluctuationsRatio"), "price": _raw(r, "closePrice"), "value": _f(r.get("accumulatedTradingValueRaw")),
                    "group": sec, "group_en": SECTOR_EN.get(sec, sec), "sub": ind.get("industryGroupKor") or "",
                    "time": str(r.get("localTradedAt", ""))[:16].replace("T", " "), "status": r.get("marketStatus")})
    out.sort(key=lambda x: -x["cap"])
    return out[:n]


def _kr_list(market, n):
    groups = json.loads(core._get(KR_GROUPS, 15)).get("groups", [])
    jobs = []
    for g in groups:
        for p in range(1, (int(g.get("totalCount") or 0) + 99) // 100 + 1):
            jobs.append((g["no"], g["name"], p))

    def page(arg):
        no, name, p = arg
        try:
            rows = json.loads(core._get(KR_GROUP % (no, p), 15)).get("stocks", [])
        except Exception:
            rows = []
        return [(name, r) for r in rows]
    with ThreadPoolExecutor(max_workers=12) as ex:
        rows = [x for lst in ex.map(page, jobs) for x in lst]
    want = {"kospi": ("0",), "kosdaq": ("1",)}.get(market, ("0", "1"))
    seen, out = set(), []
    for name, r in rows:
        code = r.get("itemCode")
        if not code or code in seen or str(r.get("sosok")) not in want or r.get("stockEndType", "stock") != "stock":
            continue
        cap = _f(r.get("marketValueRaw") or r.get("marketValue"))
        if not cap:
            continue
        seen.add(code)
        out.append({"code": code, "symbol": code, "name": r.get("stockName"), "cap": cap * (1 if r.get("marketValueRaw") else 1e8),
                    "pct": _raw(r, "fluctuationsRatio"), "price": _raw(r, "closePrice"), "value": _f(r.get("accumulatedTradingValueRaw")),
                    "group": name, "group_en": name, "sub": "코스피" if str(r.get("sosok")) == "0" else "코스닥",
                    "time": str(r.get("localTradedAt", ""))[11:16], "status": r.get("marketStatus")})
    out.sort(key=lambda x: -x["cap"])
    return out[:n]


def market_map(market="us", n=200):
    """시장 지도 자료: 묶음 (섹터 · 업종) 마다 종목 [시가총액, 등락률]."""
    n = max(30, min(500, int(n)))
    market = market if market in ("us", "kospi", "kosdaq", "kr") else "us"
    stocks = _cached("map:%s:%d" % (market, n), 50,
                     lambda: _us_list(n) if market == "us" else _kr_list(market, n))
    groups = {}
    for s in stocks:
        g = groups.setdefault(s["group"], {"name": s["group"], "name_en": s["group_en"], "cap": 0.0, "stocks": []})
        g["cap"] += s["cap"]
        g["value"] = g.get("value", 0.0) + (s.get("value") or 0.0)
        g["stocks"].append(s)
    gl = sorted(groups.values(), key=lambda g: -g["cap"])
    for g in gl:
        w = sum((x["pct"] or 0) * x["cap"] for x in g["stocks"])
        g["pct"] = round(w / g["cap"], 2) if g["cap"] else None
    tot = sum(s["cap"] for s in stocks) or 1
    up = sum(1 for s in stocks if (s["pct"] or 0) > 0)
    down = sum(1 for s in stocks if (s["pct"] or 0) < 0)
    return {"market": market, "time": time.strftime("%H:%M:%S"), "count": len(stocks), "groups": gl,
            "up": up, "down": down, "pct": round(sum((s["pct"] or 0) * s["cap"] for s in stocks) / tot, 2)}


KR_TREND = "https://m.stock.naver.com/api/stock/%s/trend?pageSize=%d"


def sector_flow(codes, days=5):
    """업종 수급: 국내 종목들의 최근 days 일 외국인 · 기관 · 개인 순매수 금액 (순매수 수량 x 그날 종가, 원) 합계."""
    days = max(1, min(20, int(days)))
    codes = [c for c in codes if core.is_kr(c)][:20]

    def one(code):
        try:
            rows = json.loads(core._get(KR_TREND % (code, days), 10))[:days]
        except Exception as e:
            return code, {"error": str(e)}
        f = i = p = 0.0
        for r in rows:
            px = _f(r.get("closePrice")) or 0.0
            f += (_f(r.get("foreignerPureBuyQuant")) or 0.0) * px
            i += (_f(r.get("organPureBuyQuant")) or 0.0) * px
            p += (_f(r.get("individualPureBuyQuant")) or 0.0) * px
        return code, {"f": f, "i": i, "p": p, "from": rows[-1]["bizdate"] if rows else "", "to": rows[0]["bizdate"] if rows else ""}
    with ThreadPoolExecutor(max_workers=8) as ex:
        per = dict(ex.map(one, codes))
    ok = [v for v in per.values() if "f" in v]
    tot = {k: sum(v[k] for v in ok) for k in ("f", "i", "p")}
    return {"days": days, "per": per, "total": tot, "n": len(ok),
            "from": min((v["from"] for v in ok if v["from"]), default=""), "to": max((v["to"] for v in ok if v["to"]), default="")}


def sector_fav(names=None):
    """관심 업종 (고정) 목록 읽기 · 저장."""
    s = core.load_settings()
    if names is not None:
        s["fav_sectors"] = [str(x)[:40] for x in dict.fromkeys(names)][:50]
        core.save_settings(s)
    return s.get("fav_sectors", [])


if __name__ == "__main__":
    s = us_snapshot()
    print(s["indices"])
    for q in s["quotes"]:
        print(q["code"], q["name"], q["price"], q["pct"], q["status"], q["time"], q["over"])
    print(len(us_chart("NVDA.O", 365)["bars"]))
    print(us_search("tesla")[:2])
    for m in ("us", "kr"):
        t0 = time.time()
        d = market_map(m, 200)
        print(m, d["count"], len(d["groups"]), d["pct"], round(time.time() - t0, 1), "s")
        for g in d["groups"][:4]:
            print("  ", g["name"], len(g["stocks"]), g["pct"], [x["name"] for x in g["stocks"][:3]])
