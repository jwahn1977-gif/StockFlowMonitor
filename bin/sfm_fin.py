# -*- coding: utf-8 -*-
"""StockFlowMonitor 재무 보기.

1) 재무 요약 (키 없이): 네이버 금융 모바일 API - 연간 4 년 · 분기 6 개
   매출액 · 영업이익 · 당기순이익 · 이익률 · ROE · 부채비율 · 당좌비율 · 유보율 · EPS · PER · BPS · PBR · 주당배당금
   (금액 단위 억 원, isConsensus = Y 는 증권사 추정치)
2) 전체 재무제표: 금융감독원 DART OpenAPI (사용자가 발급받은 인증키 필요, config\\dart.json 에만 저장)
   단일회사 전체 재무제표 fnlttSinglAcntAll - 재무상태표 · 손익계산서 · 포괄손익계산서 · 현금흐름표 · 자본변동표
"""
import io
import json
import os
import re
import time
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET

import sfm_core as core

NAVER_FIN = "https://m.stock.naver.com/api/stock/%s/finance/%s"
DART = "https://opendart.fss.or.kr/api/"
KEY_PATH = os.path.join(core.ROOT, "config", "dart.json")
CORP_PATH = os.path.join(core.ROOT, "config", "dart_corp.json")
REPRT = {"11011": "사업보고서 (연간)", "11013": "1분기보고서", "11012": "반기보고서", "11014": "3분기보고서"}
SJ = {"BS": "재무상태표", "IS": "손익계산서", "CIS": "포괄손익계산서", "CF": "현금흐름표", "SCE": "자본변동표"}

_cache = {}


def _cached(key, sec, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < sec:
        return hit[1]
    v = fn()
    _cache[key] = (time.time(), v)
    return v


def _num(x):
    s = str(x if x is not None else "").replace(",", "").strip()
    if s in ("", "-", "N/A", "None"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


# ---------------------------------------------------------------- 1) 네이버 재무 요약
def summary(code):
    code = str(code).upper()
    if not core.is_kr(code):
        raise ValueError("재무 보기는 국내 종목만 됩니다 (미국 종목은 공개 재무 자료를 받지 않음)")

    def one(kind):
        d = json.loads(core._get(NAVER_FIN % (code, kind), 10))
        fi = d.get("financeInfo") or {}
        per = [{"key": t["key"], "title": t["title"].rstrip("."), "est": t.get("isConsensus") == "Y"} for t in fi.get("trTitleList", [])]
        rows = [{"title": r["title"], "values": {k: _num((v or {}).get("value")) for k, v in (r.get("columns") or {}).items()}}
                for r in fi.get("rowList", [])]
        return {"periods": per, "rows": rows, "about": [v for k, v in sorted((d.get("corporationSummary") or {}).items()) if v]}

    out = _cached("sum:" + code, 1800, lambda: {"annual": one("annual"), "quarter": one("quarter")})
    return dict(out, code=code)


# ---------------------------------------------------------------- 2) DART 인증키
def _key():
    if os.path.exists(KEY_PATH):
        try:
            with open(KEY_PATH, encoding="utf-8") as f:
                return (json.load(f).get("key") or "").strip()
        except Exception:
            return ""
    return ""


def key_status():
    k = _key()
    return {"set": bool(k), "masked": (k[:4] + "…" + k[-4:]) if len(k) >= 12 else ("설정됨" if k else ""), "path": KEY_PATH}


def key_set(key):
    key = re.sub(r"[^0-9A-Za-z]", "", str(key or ""))
    os.makedirs(os.path.dirname(KEY_PATH), exist_ok=True)
    if not key:
        if os.path.exists(KEY_PATH):
            os.remove(KEY_PATH)
        return key_status()
    if len(key) != 40:
        raise ValueError("DART 인증키는 영문 · 숫자 40 자입니다 (지금 %d 자)" % len(key))
    with open(KEY_PATH, "w", encoding="utf-8") as f:
        json.dump({"key": key}, f)
    if os.path.exists(CORP_PATH):            # 키를 바꾸면 회사 코드 목록도 다시 받음
        os.remove(CORP_PATH)
    return key_status()


def _dart(api, **params):
    k = _key()
    if not k:
        raise ValueError("DART 인증키가 없습니다. [재무] 화면의 'DART 인증키' 칸에 넣어 주세요")
    params["crtfc_key"] = k
    return DART + api + "?" + urllib.parse.urlencode(params)


def _dart_json(api, **params):
    d = json.loads(core._get(_dart(api, **params), 20))
    st = str(d.get("status", ""))
    if st == "000":
        return d
    if st == "013":
        return {"status": "013", "list": []}
    msg = {"010": "등록되지 않은 인증키입니다", "011": "사용할 수 없는 인증키입니다", "012": "접근할 수 없는 IP 입니다",
           "020": "오늘 요청 한도 (2 만 건) 를 넘었습니다", "100": "필드 값이 맞지 않습니다", "800": "DART 시스템 점검 중입니다"}.get(st, d.get("message", ""))
    raise ValueError("DART 응답 %s: %s" % (st, msg))


def corp_code(code):
    """종목 코드 (6 자리) → DART 고유번호 (8 자리). 회사 목록 (corpCode.xml, zip) 은 처음 한 번 받아 config 에 둔다."""
    code = str(code).upper()
    m = None
    if os.path.exists(CORP_PATH) and time.time() - os.path.getmtime(CORP_PATH) < 30 * 86400:
        with open(CORP_PATH, encoding="utf-8") as f:
            m = json.load(f)
    if m is None:
        import urllib.request
        req = urllib.request.Request(_dart("corpCode.xml"), headers=core.UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
        if raw[:2] != b"PK":
            try:
                d = json.loads(raw.decode("utf-8", "replace"))
                raise ValueError("DART 응답 %s: %s" % (d.get("status"), d.get("message")))
            except json.JSONDecodeError:
                raise ValueError("DART 회사 목록을 받지 못했습니다")
        z = zipfile.ZipFile(io.BytesIO(raw))
        root = ET.fromstring(z.read(z.namelist()[0]))
        m = {}
        for it in root.iter("list"):
            sc = (it.findtext("stock_code") or "").strip()
            if sc:
                m[sc] = [it.findtext("corp_code"), it.findtext("corp_name")]
        os.makedirs(os.path.dirname(CORP_PATH), exist_ok=True)
        with open(CORP_PATH, "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False)
    if code not in m:
        raise ValueError("DART 에서 종목 %s 의 회사를 찾지 못했습니다" % code)
    return m[code][0], m[code][1]


# 주요 계정 (account_id 우선, 없으면 이름으로)
KEYS = [
    ("rev", "매출액", "IS", ["ifrs-full_Revenue"], ["매출액", "수익(매출액)", "영업수익", "매출"]),
    ("cogs", "매출원가", "IS", ["ifrs-full_CostOfSales"], ["매출원가", "영업비용"]),
    ("gp", "매출총이익", "IS", ["ifrs-full_GrossProfit"], ["매출총이익"]),
    ("sga", "판매비와관리비", "IS", ["dart_TotalSellingGeneralAdministrativeExpenses"], ["판매비와관리비", "판매비와 관리비"]),
    ("op", "영업이익", "IS", ["dart_OperatingIncomeLoss"], ["영업이익", "영업이익(손실)"]),
    ("fin_inc", "금융수익", "IS", ["ifrs-full_FinanceIncome"], ["금융수익"]),
    ("fin_cost", "금융비용", "IS", ["ifrs-full_FinanceCosts"], ["금융비용", "금융원가"]),
    ("pbt", "법인세비용차감전순이익 (옛 경상이익 자리)", "IS", ["ifrs-full_ProfitLossBeforeTax"], ["법인세비용차감전순이익", "법인세비용차감전순이익(손실)"]),
    ("tax", "법인세비용", "IS", ["ifrs-full_IncomeTaxExpenseContinuingOperations"], ["법인세비용"]),
    ("ni", "당기순이익", "IS", ["ifrs-full_ProfitLoss"], ["당기순이익", "당기순이익(손실)"]),
    ("cfo", "영업활동 현금흐름", "CF", ["ifrs-full_CashFlowsFromUsedInOperatingActivities"], ["영업활동현금흐름", "영업활동으로 인한 현금흐름"]),
    ("cfi", "투자활동 현금흐름", "CF", ["ifrs-full_CashFlowsFromUsedInInvestingActivities"], ["투자활동현금흐름", "투자활동으로 인한 현금흐름"]),
    ("cff", "재무활동 현금흐름", "CF", ["ifrs-full_CashFlowsFromUsedInFinancingActivities"], ["재무활동현금흐름", "재무활동으로 인한 현금흐름"]),
    ("assets", "자산총계", "BS", ["ifrs-full_Assets"], ["자산총계"]),
    ("liab", "부채총계", "BS", ["ifrs-full_Liabilities"], ["부채총계"]),
    ("equity", "자본총계", "BS", ["ifrs-full_Equity"], ["자본총계"]),
    ("re", "이익잉여금", "BS", ["ifrs-full_RetainedEarnings"], ["이익잉여금", "이익잉여금(결손금)"]),
    ("prov", "충당부채 (유동 + 비유동)", "BS", ["ifrs-full_CurrentProvisions", "ifrs-full_NoncurrentProvisions"], ["유동충당부채", "비유동충당부채", "충당부채"]),
]


def _norm(s):
    return re.sub(r"[\s()]", "", str(s or ""))


def statements(code, year=None, reprt="11011", fs_div="CFS"):
    """DART 단일회사 전체 재무제표. year 가 없으면 가장 최근 사업보고서를 찾는다. 금액 단위 원."""
    reprt = str(reprt) if str(reprt) in REPRT else "11011"
    fs_div = "OFS" if str(fs_div).upper() == "OFS" else "CFS"
    cc, cname = corp_code(code)
    years = [int(year)] if year else [time.localtime().tm_year - k for k in range(0, 3)]
    for y in years:
        def load():
            return _dart_json("fnlttSinglAcntAll.json", corp_code=cc, bsns_year=str(y), reprt_code=reprt, fs_div=fs_div).get("list", [])
        lst = _cached("fs:%s:%s:%s:%s" % (cc, y, reprt, fs_div), 3600, load)
        if lst:
            break
    if not lst:
        if fs_div == "CFS":                    # 연결 재무제표가 없는 회사는 별도 재무제표로
            return statements(code, year, reprt, "OFS")
        raise ValueError("%s 의 %s 재무제표가 DART 에 없습니다 (아직 공시 전일 수 있음)" % (cname, REPRT[reprt]))
    r0 = lst[0]
    cols = [("th", r0.get("thstrm_nm") or "당기"), ("fr", r0.get("frmtrm_nm") or "전기")]
    if reprt == "11011" and r0.get("bfefrmtrm_nm"):
        cols.append(("bf", r0.get("bfefrmtrm_nm")))
    if reprt != "11011":
        cols.append(("th_add", (r0.get("thstrm_nm") or "당기") + " 누적"))
    groups = {}
    for r in lst:
        sj = r.get("sj_div")
        groups.setdefault(sj, []).append({
            "id": r.get("account_id"), "name": (r.get("account_nm") or "").strip(), "detail": r.get("account_detail") or "",
            "th": _num(r.get("thstrm_amount")), "fr": _num(r.get("frmtrm_amount")), "bf": _num(r.get("bfefrmtrm_amount")),
            "th_add": _num(r.get("thstrm_add_amount")), "ord": int(r.get("ord") or 0)})
    for v in groups.values():
        v.sort(key=lambda x: x["ord"])
    if "IS" not in groups and "CIS" in groups:   # 손익계산서를 포괄손익계산서 하나로 낸 회사
        groups["IS"] = groups["CIS"]
    keys = []
    for k, label, sj, ids, names in KEYS:
        rows = [x for x in groups.get(sj, []) if x["id"] in ids and x["detail"] in ("", "-")]
        if not rows:
            nn = [_norm(n) for n in names]
            rows = [x for x in groups.get(sj, []) if _norm(x["name"]) in nn and x["detail"] in ("", "-")][:1 if k != "prov" else 2]
        if not rows:
            continue
        val = {}
        for c, _ in cols:
            vs = [x[c] for x in rows if x[c] is not None]
            val[c] = sum(vs) if vs else None
        keys.append({"k": k, "label": label, "sj": sj, "values": val})
    return {"corp": cname, "corp_code": cc, "year": y, "reprt": reprt, "reprt_name": REPRT[reprt], "fs_div": fs_div,
            "fs_name": "연결" if fs_div == "CFS" else "별도", "cols": [{"k": c, "name": n} for c, n in cols],
            "groups": [{"sj": s, "name": SJ.get(s, s), "rows": groups[s]} for s in ("IS", "CF", "BS", "CIS", "SCE") if s in groups],
            "keys": keys, "currency": r0.get("currency") or "KRW"}


if __name__ == "__main__":
    s = summary("005930")
    print([p["title"] for p in s["annual"]["periods"]], [r["title"] for r in s["annual"]["rows"]][:5])
    print(key_status())
