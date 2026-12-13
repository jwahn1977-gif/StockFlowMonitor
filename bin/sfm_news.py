# -*- coding: utf-8 -*-
"""뉴스 · 시황 뉴스 · 공시 · 현재가 (호가 5 단계 · 당일 시세) — 네이버 금융 모바일 자료, 키 필요 없음.

화면에는 제목 · 언론사 · 시각 · 짧은 요약만 보이고, 본문은 원문 주소 (네이버 뉴스) 를 열어 본다.
공시 본문은 KOSCOM 공시 HTML 을 그대로 받아, 화면에서 스크립트를 막은 틀 (iframe sandbox) 안에 보인다.
"""
import json
import re
import time
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0"}
BASE = "https://m.stock.naver.com/api"
_CACHE = {}
MARKET_CATS = {"mainnews": "주요 뉴스", "flashnews": "속보", "ranknews": "많이 본 뉴스"}


def _get(url, ttl=60, timeout=12, headers=None):          # headers = 덧붙일 머리글 (다음 금융 Referer 등, 2026-12-12)
    now = time.time()
    hit = _CACHE.get(url)
    if hit and now - hit[0] < ttl:
        return hit[1]
    req = urllib.request.Request(url, headers=dict(UA, **(headers or {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    _CACHE[url] = (now, data)
    return data


def _dt(s):
    """'202612100038' · '20261210003614' · '2026-12-09T07:55:37' → '2026-12-10 00:38'"""
    d = re.sub(r"\D", "", str(s or ""))
    if len(d) < 12:
        return str(s or "")
    return "%s-%s-%s %s:%s" % (d[0:4], d[4:6], d[6:8], d[8:10], d[10:12])


def _short(t, n=110):
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(t or ""))).strip()
    return t if len(t) <= n else t[:n].rstrip() + "…"


def stock_news(code, page=1, size=20):
    """종목 뉴스 (국내 6 자리 코드)"""
    q = urllib.parse.urlencode({"pageSize": size, "page": page})
    raw = _get("%s/news/stock/%s?%s" % (BASE, urllib.parse.quote(code), q), ttl=120)
    out = []
    for grp in raw or []:
        for it in grp.get("items") or []:
            out.append({"title": _short(it.get("titleFull") or it.get("title"), 200), "office": it.get("officeName", ""),
                        "time": _dt(it.get("datetime")), "summary": _short(it.get("body")),
                        "url": it.get("mobileNewsUrl") or "https://n.news.naver.com/mnews/article/%s/%s"
                        % (it.get("officeId", ""), it.get("articleId", ""))})
    return {"code": code, "items": out}


def market_news(cat="mainnews", page=1, size=20):
    """시황 뉴스: mainnews = 주요 뉴스, flashnews = 속보, ranknews = 많이 본 뉴스"""
    if cat not in MARKET_CATS:
        cat = "mainnews"
    q = urllib.parse.urlencode({"category": cat, "pageSize": size, "page": page})
    raw = _get("%s/news/list?%s" % (BASE, q), ttl=90)
    out = [{"title": _short(it.get("tit"), 200), "office": it.get("ohnm", ""), "time": _dt(it.get("dt")),
            "summary": _short(it.get("subcontent")),
            "url": "https://n.news.naver.com/mnews/article/%s/%s" % (it.get("oid", ""), it.get("aid", ""))}
           for it in raw or []]
    return {"cat": cat, "name": MARKET_CATS[cat], "cats": MARKET_CATS, "items": out}


def disclosures(code, page=1, size=20):
    """공시 목록 (국내)"""
    q = urllib.parse.urlencode({"pageSize": size, "page": page})
    raw = _get("%s/stock/%s/disclosure?%s" % (BASE, urllib.parse.quote(code), q), ttl=300)
    return {"code": code, "items": [{"id": it.get("disclosureId"), "title": it.get("title", ""),
                                     "time": _dt(it.get("datetime")), "by": it.get("author", "")}
                                    for it in raw or []]}


def disclosure_body(code, did):
    """공시 본문 HTML (스크립트 · 이벤트 속성은 지움 — 화면에서도 sandbox 틀 안에 보인다)"""
    raw = _get("%s/stock/%s/disclosure/%s" % (BASE, urllib.parse.quote(code), int(did)), ttl=3600)
    html = ((raw or {}).get("disclosure") or {}).get("contents") or ""
    html = re.sub(r"(?is)<script.*?</script>", "", html)
    html = re.sub(r"(?is)<iframe\b.*?</iframe\s*>|<object\b.*?</object\s*>", "", html)   # meta refresh · 틀 · 개체도 지움 (2026-12-13 검토 P14)
    html = re.sub(r"(?i)</?(?:meta|iframe|object|embed|base)\b[^>]*>", "", html)
    html = re.sub(r"(?i)\son\w+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", html)
    return {"code": code, "id": did, "html": html}


def tick_size(price, etf=False):
    """KRX 호가 가격 단위 (2023-01-25 개편, 유가증권 · 코스닥 같음). ETF · ETN 은 5 원 (2,000 원 미만 1 원)."""
    p = int(price)
    if etf:
        return 1 if p < 2000 else 5
    for lim, t in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if p < lim:
            return t
    return 1000


def price_limits(prev, etf=False):
    """상한가 · 하한가 = 기준가 (전일 종가) ± 30 %, 상한가는 호가 단위 미만 버림 · 하한가는 올림 (정수 계산)."""
    prev = int(prev or 0)
    if prev <= 0:
        return None, None
    t = tick_size(prev * 13 // 10, etf)
    up = prev * 13 // (10 * t) * t
    t = tick_size(-(-prev * 7 // 10), etf)
    dn = -(-prev * 7 // (10 * t)) * t
    return up, dn


def _int(x):
    try:
        return int(float(str(x).replace(",", "")))
    except (TypeError, ValueError):
        return 0


def quote_board(code):
    """현재가 창: 당일 시세 (전일 · 시가 · 고가 · 저가 · 거래량 · 대금 · 시총 · 외인소진율 · 52 주) + 호가 (네이버 공개 = 매도 · 매수 각 5 단계)
    + 상한가 · 하한가 (계산) · 호가 단위 · KRX 체결가 · NXT 체결가 (넥스트레이드 대상 종목만) · 중간가."""
    c = urllib.parse.quote(code)
    integ = _get("%s/stock/%s/integration" % (BASE, c), ttl=10)
    ask = _get("%s/stock/%s/askingPrice" % (BASE, c), ttl=5)
    info = [{"key": t.get("key", ""), "value": t.get("value", ""),
             "dir": ((t.get("compareToPreviousPrice") or {}).get("name") or "")}
            for t in (integ or {}).get("totalInfos") or []]

    def lv(rows):
        return [{"price": r.get("price", ""), "qty": r.get("count", ""), "rate": r.get("rate", 0),
                 "p": _int(r.get("price")), "q": _int(r.get("count"))} for r in rows or []]
    try:                                      # 실시간 현재가 · 등락 · 장 상태 (네이버 polling)
        rt = (_get("https://polling.finance.naver.com/api/realtime/domestic/stock/%s" % c, ttl=4).get("datas") or [{}])[0]
    except Exception:
        rt = {}
    return {"code": code, "name": (integ or {}).get("stockName", ""), "info": info,
            "price": rt.get("closePrice", ""), "change": rt.get("compareToPreviousClosePrice", ""),
            "ratio": rt.get("fluctuationsRatio", ""), "dir": ((rt.get("compareToPreviousPrice") or {}).get("name") or ""),
            "market": rt.get("marketStatus", ""),
            "sell": lv((ask or {}).get("sellInfo")), "buy": lv((ask or {}).get("buyInfos")),
            "total_sell": (ask or {}).get("totalSell", ""), "total_buy": (ask or {}).get("totalBuy", ""),
            "prev": (ask or {}).get("lastClosePrice"), "time": time.strftime("%H:%M:%S"),
            **_board_extra(c, integ, ask, rt)}


def _board_extra(c, integ, ask, rt):
    """상한가 · 하한가 · 호가 단위 · KRX / NXT 체결가 · 중간가 (자료가 없으면 None)."""
    etf = str((integ or {}).get("stockEndType", "")).lower() in ("etf", "etn")
    prev = _int((ask or {}).get("lastClosePrice"))
    up, dn = price_limits(prev, etf)
    if etf and re.search(r"2X|3X|레버리지", str((integ or {}).get("stockName", ""))):
        up = dn = None                        # 레버리지 · 2 배 인버스 ETF 는 제한폭이 배율만큼 넓어 (다음 금융 값과 다름, 2026-12-11 대조) 표시 안 함
    krx = {"price": _int(rt.get("closePrice")), "vol": _int(rt.get("accumulatedTradingVolume")),
           "status": rt.get("marketStatus", "")} if rt.get("closePrice") else None
    nxt = None
    try:                                      # 넥스트레이드 (NXT) 체결가 · 거래량 - 대상 종목이 아니면 자료 없음
        n = (_get("https://polling.finance.naver.com/api/realtime/domestic/NXT/stock/%s" % c, ttl=4).get("datas") or [{}])[0]
        if n.get("closePrice"):
            nxt = {"price": _int(n.get("closePrice")), "vol": _int(n.get("accumulatedTradingVolume")), "status": n.get("marketStatus", "")}
    except Exception:
        nxt = None
    mi = (ask or {}).get("middleInfo") or {}
    mid = {"price": _int(mi.get("price")), "sell": _int(mi.get("sellCount")), "buy": _int(mi.get("buyCount"))} if mi.get("price") else None
    return {"upper": up, "lower": dn, "tick": tick_size(krx["price"] if krx else prev or 1, etf), "etf": etf,
            "krx": krx, "nxt": nxt, "mid": mid, "levels": max(len((ask or {}).get("sellInfo") or []), len((ask or {}).get("buyInfos") or []))}


# ---- 1 분 단위 체결 (2026-12-12 v0.9.10) - 건별 (틱) 체결은 공개 출처가 없어 (2026-12-11 조사: 네이버 · 다음 404 · 410) 1 분 단위만
DAUM_TIMES = "https://finance.daum.net/api/quote/A%s/times?symbolCode=A%s&page=1&perPage=%d&pagination=true"


def _flt(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return 0.0


def _hm(s):
    """'19:59:00' · '2026-12-11 19:59:00' → '19:59' (없으면 '')"""
    m = re.search(r"(\d{1,2}):(\d{2})", str(s or ""))
    return "%02d:%s" % (int(m.group(1)), m.group(2)) if m else ""


def quote_more(code):
    """호가창 정보 칸 2 쪽 · 1 분 선 그림 (2026-12-13 v0.9.12, 화면은 처음 · 60 초마다 부름 - 7 초 갱신 quote_board 는 가볍게 둠):
    52 주 최고 · 최저와 그 날짜 (다음 금융) · 5 · 20 거래일 고가 · 저가 (네이버 일봉, 오늘 포함) ·
    최근 두 거래일 정규장 (09:00 ~ 15:30) 1 분 종가 (네이버 1 분봉). 받지 못한 자료는 None · 빈 목록 (Rust news.rs quote_more 와 같음)."""
    import sfm_core as core
    import sfm_live as live
    c = urllib.parse.quote(code)
    try:
        d = _get("https://finance.daum.net/api/quotes/A%s?summary=false&changeStatistics=true" % c, ttl=60,
                 headers={"Referer": "https://finance.daum.net/quotes/A%s" % c}) or {}
    except Exception:
        d = {}
    out = {"code": code, "hi52": _int(d.get("high52wPrice")) or None, "hi52d": str(d.get("high52wDate") or ""),
           "lo52": _int(d.get("low52wPrice")) or None, "lo52d": str(d.get("low52wDate") or "")}
    try:
        rows = [v for _, v in sorted(core.fetch_ohlcv(code, core.kst(days_ago=45), core.kst()).items())]
    except Exception:
        rows = []
    for n in (5, 20):
        r = rows[-n:]
        out["hi%d" % n] = max(x["high"] for x in r) if r else None
        out["lo%d" % n] = min(x["low"] for x in r) if r else None
    try:
        bars = live.minute_bars(code, 1, 6)
    except Exception:
        bars = []
    days = {}
    for b in bars:
        t = str(b.get("t") or "")
        hm = _int(t[8:12]) if len(t) >= 12 else 0
        if 900 <= hm <= 1530:
            g = days.setdefault(t[:8], {"date": t[:8], "t": [], "c": []})
            g["t"].append(hm)
            g["c"].append(_int(b.get("c")))
    out["days"] = [days[k] for k in sorted(days)[-2:]]
    out["time"] = time.strftime("%H:%M:%S")
    return out


def trades_1m(code, n=30):
    """1 분 단위 체결 (다음 금융 공개 자료, 키 필요 없음, 최근 것이 먼저): 시각 · 그 분 마지막 체결가 · 전일 대비 (원 · %) ·
    그 1 분 거래량 · 거래대금 · 누적 거래량. 09:00 ~ 15:30 밖의 시각은 NXT (넥스트레이드) 시간대라 nxt = True."""
    c = urllib.parse.quote(code)
    n = max(1, min(_int(n) or 30, 100))
    raw = _get(DAUM_TIMES % (c, c, n), ttl=15, headers={"Referer": "https://finance.daum.net/quotes/A%s" % c})
    rows = []
    for r in (raw or {}).get("data") or []:
        t = _hm(r.get("tradeTime") or r.get("date"))
        hm = _int(t.replace(":", ""))
        rows.append({"time": t, "date": str(r.get("date") or "")[:10], "price": _int(r.get("tradePrice")),
                     "change": _int(r.get("changePrice")), "rate": _flt(r.get("changeRate")) * 100, "dir": str(r.get("change") or ""),
                     "vol": _int(r.get("periodTradeVolume")), "amt": _int(r.get("periodTradePrice")),
                     "acc": _int(r.get("accTradeVolume")), "nxt": bool(t) and not 900 <= hm <= 1530})
    return {"code": code, "items": rows, "total": _int((raw or {}).get("totalCount")), "time": time.strftime("%H:%M:%S")}
