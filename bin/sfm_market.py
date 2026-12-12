# -*- coding: utf-8 -*-
"""매매동향 · 시장 동향 — 네이버 증권 모바일 공개 자료 (키 필요 없음).

- stock_flow(code, days)          종목 투자자별 매매동향: 개인 · 외국인 · 기관 순매수 수량, 외국인 보유율,
                                  금액 = 순매수 수량 × 그날 종가 (추정, 억 원)
- market_trend(days)              KOSPI · KOSDAQ: 투자자별 순매수 금액 (억 원) 오늘 + 일별, 프로그램 매매 (차익 · 비차익),
                                  등락 종목 수 (상한 · 상승 · 보합 · 하락 · 하한), 지수
- market_rank(kind, market, n, etf)  상승률 · 하락률 · 거래량 · 거래대금 · 시가총액 상위
- themes(n) · theme_stocks(no, n)    테마별 등락 · 테마 종목
- flow_rank(market, days, n)      시가총액 상위 100 종목 (ETF · ETN 뺌) 의 외국인 · 기관 순매수 상위 · 하위 (추정 금액)
- broker_trades(code, n)          거래원: 증권사별 매도 상위 · 매수 상위 n 곳 (수량) + 외국계 추정 합 (네이버 증권 PC 자료)
- short_sell(code, days)          공매도: 날마다 공매도 수량 · 금액 · 총 거래량 대비 비중 + 순보유 잔고 (한국거래소 KRX 공매도 화면 자료)
- market_funds(days)              증시 자금: 투자자예탁금 · 신용거래융자 잔고 (코스피 · 코스닥) · 위탁매매 미수금 · 반대매매 (금융투자협회 종합통계)

자료는 투자 판단 참고용이며 시세는 늦을 수 있다. 매수 · 매도 추천은 하지 않는다.
"""
import http.cookiejar
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": "Mozilla/5.0"}
BASE = "https://m.stock.naver.com/api"
MARKETS = ("KOSPI", "KOSDAQ")
RANK = {"up": "상승률", "down": "하락률", "quantTop": "거래량", "priceTop": "거래대금", "marketValue": "시가총액"}
_CACHE = {}


def _get(url, ttl=60, timeout=10):
    now = time.time()
    hit = _CACHE.get(url)
    if hit and now - hit[0] < ttl:
        return hit[1]
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    _CACHE[url] = (now, data)
    return data


def _n(s):
    """'+3,409' · '-9,306' · '45.98%' · 182400 → 숫자, 빈 값 · '-' → None"""
    if s is None:
        return None
    t = str(s).replace(",", "").replace("%", "").replace("+", "").strip()
    if t in ("", "-", "N/A"):
        return None
    try:
        return float(t)
    except ValueError:
        return None


def _z(s):
    v = _n(s)
    return 0.0 if v is None else v


def _date(s):
    d = "".join(ch for ch in str(s or "") if ch.isdigit())[:8]
    return "%s-%s-%s" % (d[:4], d[4:6], d[6:8]) if len(d) == 8 else str(s or "")


def _eok(won):
    """원 → 억 원 (소수 1 자리)"""
    return round(won / 1e8, 1)


def _dir(x):
    return (x or {}).get("name", "") if isinstance(x, dict) else ""


# ------------------------------------------------------------ 종목 매매동향
def stock_flow(code, days=20):
    """최근 days 일 (1 ~ 60) 투자자별 순매수. rows = 최신부터."""
    code = str(code).strip().upper()
    days = max(1, min(60, int(days)))
    raw = _get("%s/stock/%s/trend?pageSize=%d" % (BASE, code, days), ttl=120)[:days]
    rows = []
    for r in raw:
        px = _z(r.get("closePrice"))
        chg = _z(r.get("compareToPreviousClosePrice"))
        prev = px - chg
        f, i, p = _z(r.get("foreignerPureBuyQuant")), _z(r.get("organPureBuyQuant")), _z(r.get("individualPureBuyQuant"))
        rows.append({"date": _date(r.get("bizdate")), "close": px, "chg": chg,
                     "ratio": round(chg / prev * 100, 2) if prev else None, "dir": _dir(r.get("compareToPreviousPrice")),
                     "vol": _z(r.get("accumulatedTradingVolume")), "hold": _n(r.get("foreignerHoldRatio")),
                     "f": f, "i": i, "p": p, "fa": _eok(f * px), "ia": _eok(i * px), "pa": _eok(p * px)})
    s = {k: sum(x[k] for x in rows) for k in ("f", "i", "p")}
    s.update({k: round(sum(x[k] for x in rows), 1) for k in ("fa", "ia", "pa")})
    hold = [x["hold"] for x in rows if x["hold"] is not None]
    s["hold"] = hold[0] if hold else None
    s["hold_chg"] = round(hold[0] - hold[-1], 2) if len(hold) > 1 else None
    return {"code": code, "days": len(rows), "rows": rows, "sum": s,
            "from": rows[-1]["date"] if rows else "", "to": rows[0]["date"] if rows else ""}


# ------------------------------------------------------------ 시장 동향 (KOSPI · KOSDAQ)
def _deal(d):
    return {"date": _date((d or {}).get("bizdate")), "p": _z((d or {}).get("personalValue")),
            "f": _z((d or {}).get("foreignValue")), "i": _z((d or {}).get("institutionalValue"))}


def _one_market(m, days, today):
    integ = _get("%s/index/%s/integration" % (BASE, m), ttl=30)
    basic = _get("%s/index/%s/basic" % (BASE, m), ttl=15)
    prices = _get("%s/index/%s/price?pageSize=%d&page=1" % (BASE, m, days), ttl=120)
    pg = integ.get("programTrendInfo") or {}
    ud = integ.get("upDownStockInfo") or {}

    def daily(pr):
        d = str(pr.get("localTradedAt", ""))[:10].replace("-", "")
        # 지난 날은 바뀌지 않으므로 오래 둔다. 오늘은 장중에 바뀐다.
        t = _get("%s/index/%s/trend?bizdate=%s" % (BASE, m, d), ttl=60 if d >= today else 86400)
        x = _deal(t)
        x.update({"date": _date(d), "close": _n(pr.get("closePrice")), "ratio": _n(pr.get("fluctuationsRatio")),
                  "dir": _dir(pr.get("compareToPreviousPrice"))})
        return x
    with ThreadPoolExecutor(max_workers=8) as ex:
        rows = list(ex.map(daily, prices[:days]))
    return {"name": m, "index": {"price": _n(basic.get("closePrice")), "chg": _n(basic.get("compareToPreviousClosePrice")),
                                 "ratio": _n(basic.get("fluctuationsRatio")), "dir": _dir(basic.get("compareToPreviousPrice")),
                                 "status": basic.get("marketStatus", ""), "time": str(basic.get("localTradedAt", ""))[:16].replace("T", " ")},
            "deal": _deal(integ.get("dealTrendInfo")),
            "program": {"date": _date(pg.get("bizdate")), "arb": _z(pg.get("indexDifferenceReal")),
                        "nonarb": _z(pg.get("indexBiDifferenceReal")), "total": _z(pg.get("indexTotalReal"))},
            "updown": {k: int(_z(ud.get(s))) for k, s in (("upper", "upperCount"), ("rise", "riseCount"), ("steady", "steadyCount"),
                                                           ("fall", "fallCount"), ("lower", "lowerCount"))},
            "daily": rows}


def market_trend(days=20):
    """두 시장의 오늘 · 일별 매매동향. 금액 단위 = 억 원 (네이버 표기 그대로)."""
    days = max(1, min(25, int(days)))
    today = time.strftime("%Y%m%d", time.gmtime(time.time() + 9 * 3600))       # 한국 날짜 (휴대폰 시간대와 무관)
    with ThreadPoolExecutor(max_workers=2) as ex:
        res = dict(zip(MARKETS, ex.map(lambda m: _one_market(m, days, today), MARKETS)))
    return {"time": time.strftime("%H:%M:%S"), "unit": "억 원", "markets": res}


# ------------------------------------------------------------ 순위 · 테마
def _stock(x):
    return {"code": x.get("itemCode", ""), "name": x.get("stockName", ""), "etf": x.get("stockEndType", "stock") != "stock",
            "price": _n(x.get("closePriceRaw") or x.get("closePrice")), "chg": _n(x.get("compareToPreviousClosePriceRaw") or x.get("compareToPreviousClosePrice")),
            "ratio": _n(x.get("fluctuationsRatio")), "dir": _dir(x.get("compareToPreviousPrice")),
            "vol": _n(x.get("accumulatedTradingVolumeRaw") or x.get("accumulatedTradingVolume")),
            "value": _eok(_z(x.get("accumulatedTradingValueRaw"))), "mcap": _eok(_z(x.get("marketValueRaw")))}


def market_rank(kind="up", market="KOSPI", n=30, etf=False):
    """kind = up · down · quantTop · priceTop · marketValue. etf=False 면 ETF · ETN 을 뺀다."""
    if kind not in RANK:
        raise ValueError("순위 종류: " + ", ".join(RANK))
    market = market if market in MARKETS else "KOSPI"
    n = max(5, min(100, int(n)))
    j = _get("%s/stocks/%s/%s?page=1&pageSize=%d" % (BASE, kind, market, 100 if not etf else n), ttl=20)
    items = [_stock(x) for x in j.get("stocks", [])]
    if not etf:
        items = [x for x in items if not x["etf"]]
    return {"kind": kind, "title": RANK[kind], "market": market, "items": items[:n],
            "status": j.get("marketStatus", ""), "time": time.strftime("%H:%M:%S")}


def themes(n=60):
    n = max(5, min(100, int(n)))
    j = _get("%s/stocks/theme?page=1&pageSize=%d" % (BASE, n), ttl=60)
    return {"total": j.get("totalCount"), "time": time.strftime("%H:%M:%S"),
            "items": [{"no": g.get("no"), "name": g.get("name", ""), "ratio": _n(g.get("changeRate")),
                       "rise": int(_z(g.get("riseCount"))), "fall": int(_z(g.get("fallCount"))),
                       "steady": int(_z(g.get("steadyCount"))), "count": int(_z(g.get("totalCount")))} for g in j.get("groups", [])]}


def theme_stocks(no, n=40):
    n = max(5, min(100, int(n)))
    j = _get("%s/stocks/theme/%d?page=1&pageSize=%d" % (BASE, int(no), n), ttl=30)
    gi = j.get("groupInfo") or {}
    desc = j.get("themeDescription")
    if isinstance(desc, dict):
        desc = desc.get("description") or desc.get("content") or ""
    why = j.get("themeItemInfoMap") or {}                     # 종목마다 테마에 들어간 까닭 (편입 사유)
    items = []
    for x in j.get("stocks", []):
        s = _stock(x)
        s["why"] = str(why.get(s["code"], "") or "").strip()[:240]
        items.append(s)
    return {"no": int(no), "name": gi.get("name", ""), "ratio": _n(gi.get("changeRate")), "desc": str(desc or "")[:400],
            "items": items, "time": time.strftime("%H:%M:%S")}


# ------------------------------------------------------------ 외국인 · 기관 순매수 상위 (시가총액 상위 100 종목 기준)
_FLOW = {}


def flow_rank(market="KOSPI", days=5, n=15):
    """시가총액 상위 100 종목 (ETF · ETN 뺌) 의 최근 days 일 순매수 금액 (날마다 수량 × 그날 종가 합, 추정 억 원)."""
    market = market if market in MARKETS else "KOSPI"
    days = max(1, min(20, int(days)))
    n = max(5, min(50, int(n)))
    key = (market, days)
    hit = _FLOW.get(key)
    if hit and time.time() - hit[0] < 300:
        res = hit[1]
    else:
        big = []
        for page in (1, 2):
            j = _get("%s/stocks/marketValue/%s?page=%d&pageSize=100" % (BASE, market, page), ttl=600)
            big += [x for x in j.get("stocks", []) if x.get("stockEndType", "stock") == "stock"]
            if len(big) >= 100:
                break
        big = big[:100]

        def one(x):
            code = x.get("itemCode", "")
            try:
                rows = _get("%s/stock/%s/trend?pageSize=%d" % (BASE, code, days), ttl=300)[:days]
            except Exception:
                return None
            fa = ia = pa = fq = iq = 0.0
            for r in rows:
                px = _z(r.get("closePrice"))
                f, i, p = _z(r.get("foreignerPureBuyQuant")), _z(r.get("organPureBuyQuant")), _z(r.get("individualPureBuyQuant"))
                fa, ia, pa, fq, iq = fa + f * px, ia + i * px, pa + p * px, fq + f, iq + i
            s = _stock(x)
            s.update({"fa": _eok(fa), "ia": _eok(ia), "pa": _eok(pa), "fq": fq, "iq": iq,
                      "from": _date(rows[-1]["bizdate"]) if rows else "", "to": _date(rows[0]["bizdate"]) if rows else ""})
            return s
        with ThreadPoolExecutor(max_workers=12) as ex:
            res = [x for x in ex.map(one, big) if x]
        _FLOW[key] = (time.time(), res)
    by = lambda k, rev: sorted(res, key=lambda x: x[k], reverse=rev)[:n]   # noqa: E731
    return {"market": market, "days": days, "count": len(res), "time": time.strftime("%H:%M:%S"),
            "from": min((x["from"] for x in res if x["from"]), default=""), "to": max((x["to"] for x in res if x["to"]), default=""),
            "f_buy": by("fa", True), "f_sell": by("fa", False), "i_buy": by("ia", True), "i_sell": by("ia", False)}


# ------------------------------------------------------------ 거래원 (네이버 증권 PC 새 화면 자료)
PC_API = "https://stock.naver.com/api"


def broker_trades(code, n=5):
    """가장 최근 거래일 거래원. 매도 상위 · 매수 상위 = 그쪽 수량이 0 보다 큰 증권사를 많은 순으로 n 곳
    (네이버 화면과 같은 방식 — 자료의 0 은 '그쪽 상위에 들지 않음'). 외국계 추정 = 외국계 증권사 창구 합."""
    code = str(code).strip().upper()
    j = _get("%s/stockSecurity/items/v2/domestic/%s/broker-trades" % (PC_API, code), ttl=60)
    rows = [{"name": x.get("brokerDisplayName") or x.get("brokerName") or str(x.get("brokerNo", "")),
             "sell": _z(x.get("askVolume")), "buy": _z(x.get("bidVolume"))} for x in (j.get("items") or [])]
    n = max(1, min(10, int(n)))
    top = lambda k: [{"name": r["name"], "qty": r[k]} for r in sorted((r for r in rows if r[k] > 0), key=lambda r: -r[k])[:n]]  # noqa: E731
    fe = j.get("foreignEstimate") or {}
    fs, fb = _z(fe.get("askVolume")), _z(fe.get("bidVolume"))
    net = _n(fe.get("netVolume"))
    return {"code": code, "date": _date(j.get("tradingDateKst")), "sell": top("sell"), "buy": top("buy"),
            "foreign": {"sell": fs, "buy": fb, "net": fb - fs if net is None else net} if fe else None,
            "time": time.strftime("%H:%M:%S")}


# ------------------------------------------------------------ 공매도 (한국거래소 KRX 공매도 화면 자료, 로그인 필요 없음)
KRX = "https://data.krx.co.kr"
KRX_PAGE = KRX + "/comm/srt/srtLoader/index.cmd?screenId=%s&isuCd=%s"
KRX_JSON = KRX + "/comm/bldAttendant/getJsonData.cmd"
KRX_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"
_KRX = {"op": None, "t": 0.0}
_ISIN = {}


def _krx_open(fresh=False):
    """KRX 화면을 한 번 열어 세션 쿠키 (JSESSIONID) 를 받는다. 10 분 동안 다시 씀."""
    now = time.time()
    if fresh or _KRX["op"] is None or now - _KRX["t"] > 600:
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        for sid in ("MDCSTAT301", "MDCSTAT305"):
            op.open(urllib.request.Request(KRX_PAGE % (sid, "005930"), headers={"User-Agent": KRX_UA}), timeout=12).read()
        _KRX.update(op=op, t=now)
    return _KRX["op"]


def _krx_post(screen, data, ttl=300):
    """KRX getJsonData (화면 screen 의 bld). 세션이 끊겨 HTML 이 오면 한 번 새 세션으로 다시."""
    key = "krx|%s|%s" % (screen, json.dumps(data, sort_keys=True))
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    body = urllib.parse.urlencode(dict(data, locale="ko_KR", csvxls_isNo="false")).encode()
    hdr = {"User-Agent": KRX_UA, "Referer": KRX_PAGE % (screen, "005930"), "X-Requested-With": "XMLHttpRequest",
           "Accept": "application/json, text/javascript, */*; q=0.01", "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}
    raw = ""
    for fresh in (False, True):
        try:
            raw = _krx_open(fresh).open(urllib.request.Request(KRX_JSON, body, hdr), timeout=15).read().decode("utf-8", "replace")
        except Exception:
            raw = ""
        if raw.lstrip().startswith("{"):
            break
    if not raw.lstrip().startswith("{"):
        raise RuntimeError("한국거래소 (KRX) 자료를 받지 못했습니다 (점검 중이거나 접속 제한)")
    j = json.loads(raw)
    _CACHE[key] = (time.time(), j)
    return j


def _isin(code):
    """6 자리 종목 코드 → 표준 코드 (KR7…). KRX 공매도 종목 찾기 자료."""
    if code not in _ISIN:
        j = _krx_post("MDCSTAT301", {"bld": "dbms/comm/finder/finder_srtisu", "mktsel": "ALL", "searchText": code}, ttl=86400)
        hit = [b for b in j.get("block1", []) if b.get("short_code") == code]
        if not hit:
            raise ValueError("한국거래소 공매도 종목 찾기에 없는 종목입니다: %s" % code)
        _ISIN[code] = hit[0]["full_code"]
    return _ISIN[code]


def _kst_ymd(back=0):
    return time.strftime("%Y%m%d", time.gmtime(time.time() + 9 * 3600 - back * 86400))


def short_sell(code, days=20):
    """최근 days 거래일 (5 ~ 60) 공매도. rows = 최신부터:
    date · qty (공매도 수량) · amt (금액, 억 원) · vol (총 거래량) · ratio (거래량 대비 비중 %, KRX 값) · excpt (업틱룰 예외 수량)
    · bal · bal_amt (억 원) · bal_ratio (상장주식 대비 %) — 순보유 잔고는 보고 의무 때문에 2 거래일쯤 늦게 나옴 (없으면 None)."""
    code = str(code).strip().upper()
    days = max(5, min(60, int(days)))
    isin = _isin(code)
    rng = {"isuCd": isin, "isuCd2": code, "strtDd": _kst_ymd(int(days * 1.6) + 14), "endDd": _kst_ymd(0), "share": "1", "money": "1"}
    tr = _krx_post("MDCSTAT301", dict(rng, bld="dbms/MDC_OUT/STAT/srt/MDCSTAT30102_OUT", searchType="2"), ttl=300).get("OutBlock_1", [])
    bl = _krx_post("MDCSTAT305", dict(rng, bld="dbms/MDC_OUT/STAT/srt/MDCSTAT30502_OUT", searchType="2", mktTpCd="1"), ttl=600).get("OutBlock_1", [])
    bal = {_date(b.get("RPT_DUTY_OCCR_DD")): b for b in bl}
    rows = []
    for r in tr:
        vol = _z(r.get("ACC_TRDVOL"))
        if vol <= 0:                                   # 장 시작 전 · 쉬는 날 (모두 0)
            continue
        d = _date(r.get("TRD_DD"))
        b = bal.get(d) or {}
        rows.append({"date": d, "qty": _z(r.get("CVSRTSELL_TRDVOL")), "amt": _eok(_z(r.get("CVSRTSELL_TRDVAL"))), "vol": vol,
                     "ratio": _n(r.get("TRDVOL_WT")), "excpt": _z(r.get("UPTICKRULE_EXCPT_TRDVOL")),
                     "bal": _n(b.get("BAL_QTY")), "bal_amt": _eok(_z(b.get("BAL_AMT"))) if b.get("BAL_AMT") else None,
                     "bal_ratio": _n(b.get("BAL_RTO"))})
    rows.sort(key=lambda r: r["date"], reverse=True)
    rows = rows[:days]
    last = next((r for r in rows if r["bal"] is not None), None)
    if last is None and bl:                            # 잔고가 거래 자료 기간 밖에만 있을 때
        b = max(bl, key=lambda b: _date(b.get("RPT_DUTY_OCCR_DD")))
        last = {"date": _date(b.get("RPT_DUTY_OCCR_DD")), "bal": _n(b.get("BAL_QTY")), "bal_amt": _eok(_z(b.get("BAL_AMT"))), "bal_ratio": _n(b.get("BAL_RTO"))}
    qty = sum(r["qty"] for r in rows)
    vol = sum(r["vol"] for r in rows)
    return {"code": code, "isin": isin, "days": len(rows), "rows": rows,
            "from": rows[-1]["date"] if rows else "", "to": rows[0]["date"] if rows else "",
            "sum": {"qty": qty, "amt": round(sum(r["amt"] for r in rows), 1), "ratio": round(qty / vol * 100, 2) if vol else None,
                    "bal": last and last["bal"], "bal_amt": last and last["bal_amt"], "bal_ratio": last and last["bal_ratio"],
                    "bal_date": last and last["date"]},
            "time": time.strftime("%H:%M:%S")}


# ------------------------------------------------------------ 증시 자금 (금융투자협회 종합통계 freesis, 하루 늦게 나옴)
KOFIA = "https://freesis.kofia.or.kr/meta/getMetaDataList.do"
# 칸 이름은 금융투자협회 공식 화면 (증시자금추이 STATSCU0100000060 · 신용공여 잔고 추이 STATSCU0100000070) 과 값을 대조해 확인 (2026-12-10)
FUND_COLS = {"STATSCU0100000060BO": {"TMPV2": "deposit", "TMPV3": "deriv", "TMPV4": "rp", "TMPV5": "misu", "TMPV6": "bandae", "TMPV7": "bandae_ratio"},
             "STATSCU0100000070BO": {"TMPV2": "credit", "TMPV3": "credit_kospi", "TMPV4": "credit_kosdaq", "TMPV5": "lend",
                                     "TMPV6": "lend_kospi", "TMPV7": "lend_kosdaq", "TMPV8": "ipo_loan", "TMPV9": "stock_loan"}}


def _kofia(obj, days, ttl=1800):
    """금융투자협회 통계 하나 (일간). 값 단위 백만 원 (비중은 %)."""
    q = {"tmpV40": "1000000", "tmpV41": "1", "tmpV1": "D", "tmpV45": _kst_ymd(int(days * 1.6) + 14), "tmpV46": _kst_ymd(0), "OBJ_NM": obj}
    key = "kofia|" + json.dumps(q, sort_keys=True)
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    req = urllib.request.Request(KOFIA, json.dumps({"dmSearch": q}).encode(),
                                 {"User-Agent": KRX_UA, "Content-Type": "application/json; charset=UTF-8", "Referer": "https://freesis.kofia.or.kr/",
                                  "Accept": "application/json"})
    try:
        raw = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
        ds = json.loads(raw).get("ds1") or []
    except Exception:
        raise RuntimeError("금융투자협회 자료를 받지 못했습니다 (점검 중이거나 접속 제한)")
    _CACHE[key] = (time.time(), ds)
    return ds


def market_funds(days=20):
    """최근 days 일 (5 ~ 60) 증시 자금. 금액은 억 원 (백만 원 ÷ 100), bandae_ratio 는 %. rows = 최신부터.
    deposit 투자자예탁금 (장내파생상품 거래예수금 제외) · deriv 장내파생상품 거래예수금 · rp 대고객 RP 매도잔고 · misu 위탁매매 미수금
    · bandae 미수금 대비 실제 반대매매금액 · credit 신용거래융자 (전체 · kospi 유가증권 · kosdaq 코스닥) · lend 신용거래대주 · stock_loan 예탁증권 담보융자"""
    days = max(5, min(60, int(days)))
    by = {}
    for obj, cols in FUND_COLS.items():
        for r in _kofia(obj, days):
            d = _date(r.get("TMPV1"))
            if len(d) != 10:
                continue
            row = by.setdefault(d, {"date": d})
            for k, name in cols.items():
                v = _n(r.get(k))
                row[name] = v if v is None or name == "bandae_ratio" else round(v / 100, 1)
    names = [n for c in FUND_COLS.values() for n in c.values()]
    rows = [dict({n: None for n in names}, **by[d]) for d in sorted(by, reverse=True)[:days]]
    chg = {}
    if len(rows) >= 2:
        for k in ("deposit", "credit", "credit_kospi", "credit_kosdaq", "misu"):
            a, b, c = rows[0][k], rows[1][k], rows[-1][k]
            chg[k] = {"day": None if a is None or b is None else round(a - b, 1), "period": None if a is None or c is None else round(a - c, 1)}
    return {"unit": "억 원", "days": len(rows), "rows": rows, "chg": chg,
            "from": rows[-1]["date"] if rows else "", "to": rows[0]["date"] if rows else "", "time": time.strftime("%H:%M:%S")}


if __name__ == "__main__":
    t0 = time.time()
    f = market_funds(20)
    print("funds", f["from"], f["to"], f["rows"][0], f["chg"], round(time.time() - t0, 2), "s")
    t0 = time.time()
    b = broker_trades("005930")
    print("broker", b["date"], b["sell"][:2], b["buy"][:2], b["foreign"], round(time.time() - t0, 2), "s")
    t0 = time.time()
    s = short_sell("005930", 20)
    print("short", s["isin"], s["from"], s["to"], s["sum"], s["rows"][:2], round(time.time() - t0, 2), "s")
    t0 = time.time()
    f = stock_flow("005930", 5)
    print("flow", f["from"], f["to"], f["sum"], round(time.time() - t0, 2), "s")
    t0 = time.time()
    m = market_trend(20)
    for k, v in m["markets"].items():
        print(k, v["index"], v["deal"], v["program"], v["updown"], len(v["daily"]), v["daily"][0])
    print("trend", round(time.time() - t0, 2), "s")
    for k in RANK:
        r = market_rank(k, "KOSPI", 5)
        print(k, [(x["name"], x["ratio"], x["value"]) for x in r["items"]])
    t = themes(5)
    print("themes", [(x["name"], x["ratio"]) for x in t["items"]])
    print("theme stocks", theme_stocks(t["items"][0]["no"], 5)["items"][0])
    t0 = time.time()
    fr = flow_rank("KOSPI", 5, 5)
    print("flow_rank", fr["count"], fr["from"], fr["to"], [(x["name"], x["fa"]) for x in fr["f_buy"]], round(time.time() - t0, 2), "s")
