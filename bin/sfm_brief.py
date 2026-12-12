# -*- coding: utf-8 -*-
"""StockFlowMonitor 일자별 브리핑 보고서.

1) 규칙 기반 본문: 그날의 가격 · 거래량 · 투자자별 수급 · 매수평단 · 자금 흐름 지표 · 타점 · 분봉 흐름 · 관찰 포인트.
2) AI 해설 (선택): Claude · Gemini · GPT 중 하나. 키는 config\\ai_keys.json 또는 환경 변수에서 읽는다.
   본문의 숫자만 보내고, 계산은 하지 않게 한다 (숫자는 모두 규칙 기반 본문 값).
보고서는 data\\briefing\\<코드>_<일자>.md 로 저장한다.
"""
import json
import os
import time
import urllib.request

import sfm_core as core

KEY_PATH = os.path.join(core.ROOT, "config", "ai_keys.json")
BRIEF_DIR = os.path.join(core.DATA_DIR, "briefing")
PROVIDERS = {
    "claude": {"env": "ANTHROPIC_API_KEY", "model": "claude-sonnet-5-5", "label": "Claude"},
    "gemini": {"env": "GEMINI_API_KEY", "model": "gemini-2.5-flash", "label": "Gemini"},
    "gpt": {"env": "OPENAI_API_KEY", "model": "gpt-4.1-mini", "label": "GPT"},
}


# ---------------------------------------------------------------- 숫자 표기
def n0(x):
    return "-" if x is None else "{:,.0f}".format(x)


def pct(x, d=2):
    return "-" if x is None else ("{:+.%df}%%" % d).format(x)


def eok(x):
    return "-" if x is None else "{:,.0f} 억 원".format(x / 1e8)


def dfmt(s):
    return "%s-%s-%s" % (s[:4], s[4:6], s[6:8])


def qty(x):
    if x is None:
        return "-"
    s = "순매수" if x > 0 else ("순매도" if x < 0 else "0")
    return "%s %s 주" % (s, "{:,.0f}".format(abs(x)))


# ---------------------------------------------------------------- 분봉 요약
def intraday_summary(code, date):
    """그날 30 분봉 흐름 (최근 약 2 주 안의 날만 받을 수 있다)."""
    try:
        import sfm_live
        bars = [b for b in sfm_live.minute_bars(code, 30, 16)
                if b["t"].startswith(date) and "0900" <= b["t"][8:12] < "1530"]   # 정규장만 (시간외 제외)
    except Exception:
        return None
    if not bars:
        return None
    hi = max(bars, key=lambda b: b["h"])
    lo = min(bars, key=lambda b: b["l"])
    first, last = bars[0], bars[-1]
    am = [b for b in bars if b["t"][8:12] < "1200"]
    pm = [b for b in bars if b["t"][8:12] >= "1200"]
    vol_am = sum(b["v"] for b in am)
    vol_pm = sum(b["v"] for b in pm)
    hhmm = lambda t: "%s:%s" % (t[8:10], t[10:12])
    return {"open": first["o"], "close": last["c"], "high": hi["h"], "high_t": hhmm(hi["t"]),
            "low": lo["l"], "low_t": hhmm(lo["t"]), "bars": len(bars),
            "am_ret": ((am[-1]["c"] / first["o"] - 1) * 100) if am else None,
            "pm_ret": ((pm[-1]["c"] / pm[0]["o"] - 1) * 100) if pm else None,
            "vol_am": vol_am, "vol_pm": vol_pm}


# ---------------------------------------------------------------- 규칙 기반 본문
def facts(res, i):
    S = res["series"]
    R = res["rule"]
    g = lambda k, j=i: S[k][j] if 0 <= j < len(S[k]) else None
    c, pc = g("close"), g("close", i - 1)
    chg = (c / pc - 1) * 100 if pc else None
    fa, fa_prev = g("f_avg"), g("f_avg", i - 1)
    gap = lambda a: (c / a - 1) * 100 if a else None
    lo = max(0, i - R["flow_days"] + 1)
    sum5 = lambda k: sum(S[k][lo:i + 1])
    sig_today = [s for s in res["signals"] if s["i"] == i]
    sig_prev = [s for s in res["signals"] if s["i"] < i]
    ob_up = i > 0 and S["obv"][i] > S["obv"][i - 1]
    return {
        "code": res["code"], "name": res.get("name", res["code"]), "date": S["date"][i],
        "open": g("open"), "high": g("high"), "low": g("low"), "close": c, "prev": pc, "chg": chg,
        "volume": g("volume"), "vma": g("vma"), "vratio": g("vratio"), "value": g("value"),
        "has_flow": g("has_flow"),
        "frgn": g("frgn"), "inst": g("inst"), "indiv": g("indiv"),
        "frgn_amt": (g("frgn") or 0) * c, "inst_amt": (g("inst") or 0) * c, "indiv_amt": (g("indiv") or 0) * c,
        "frgn5": sum5("frgn"), "inst5": sum5("inst"), "indiv5": sum5("indiv"), "flow_days": R["flow_days"],
        "f_flow": g("f_flow"),
        "f_avg": fa, "f_avg_prev": fa_prev, "i_avg": g("i_avg"), "p_avg": g("p_avg"),
        "f_gap": gap(fa), "i_gap": gap(g("i_avg")), "p_gap": gap(g("p_avg")),
        "f_q": g("f_q"), "i_q": g("i_q"), "p_q": g("p_q"),
        "mfi": g("mfi"), "mfi_prev": g("mfi", i - 1), "obv_up": ob_up,
        "signals": sig_today, "last_signal": sig_prev[-1] if sig_prev else None,
    }


def zone_text(F):
    fa, c = F["f_avg"], F["close"]
    if fa is None:
        return "외인평단 없음 (계산 시작일 뒤로 외국인 순매수가 없음)"
    if c < fa:
        return "종가가 외인평단 아래 - 규칙의 손절 조건 구간"
    if F["f_avg_prev"] is not None and fa > F["f_avg_prev"]:
        return "종가가 외인평단 위 · 외인평단 상승 - 규칙의 보유 조건 구간"
    return "종가가 외인평단 위 · 외인평단 멈춤 - 평단이 다시 오르는지 관찰"


def watch_points(F):
    pts = []
    fa, c = F["f_avg"], F["close"]
    if fa:
        if c < fa:
            pts.append("외인평단 %s 원 회복 여부 (지금보다 %s) - 회복하면 규칙의 매수 조건 '외인평단 상향 돌파'."
                       % (n0(fa), pct((fa / c - 1) * 100)))
        else:
            pts.append("외인평단 %s 원 지지 여부 (지금보다 %s) - 종가가 아래로 내려가면 규칙의 손절 조건."
                       % (n0(fa), pct((fa / c - 1) * 100)))
    if F["has_flow"]:
        if F["frgn"] > 0 and F["f_avg_prev"] is not None and F["f_avg"] > F["f_avg_prev"]:
            pts.append("외국인 순매수로 외인평단이 올라감 - 다음 날도 순매수가 이어지는지.")
        elif F["frgn"] < 0:
            pts.append("외국인 순매도 - 순매도에서는 평단이 그대로이고 보유량만 줄어듦. 순매수 전환 시점이 다음 매수 조건.")
    if F["vratio"] is not None:
        if F["vratio"] >= 1.5:
            pts.append("거래량이 20 일 평균의 %.2f 배 - 가격 움직임에 거래가 실림." % F["vratio"])
        elif F["vratio"] < 0.7:
            pts.append("거래량이 20 일 평균의 %.2f 배 - 거래가 적어 신호의 신뢰도가 낮음." % F["vratio"])
    if F["mfi"] is not None:
        if F["mfi"] >= 80:
            pts.append("MFI %.1f - 과매수 구간 (80 이상)." % F["mfi"])
        elif F["mfi"] <= 20:
            pts.append("MFI %.1f - 과매도 구간 (20 이하)." % F["mfi"])
    return pts


def to_markdown(F, intra, ai_text=None, ai_label=None):
    L = []
    L.append("# %s (%s) 일자별 브리핑 - %s" % (F["name"], F["code"], dfmt(F["date"])))
    L.append("")
    L.append("**요약**: 종가 %s 원 (%s) · %s." % (n0(F["close"]), pct(F["chg"]), zone_text(F)))
    if F["signals"]:
        L.append("")
        for s in F["signals"]:
            L.append("**오늘 타점**: %s - %s (확인 조건 %d 개: %s)"
                     % ("▲ 매수" if s["type"] == "BUY" else "▼ 손절", s["why"], s["score"],
                        " · ".join(s["checks"]) or "없음"))
    L.append("")
    L.append("## 1. 가격 · 거래량")
    L.append("")
    L.append("| 항목 | 값 |")
    L.append("|---|---|")
    L.append("| 시가 · 고가 · 저가 · 종가 | %s · %s · %s · %s |" % (n0(F["open"]), n0(F["high"]), n0(F["low"]), n0(F["close"])))
    L.append("| 전일 대비 | %s (전일 종가 %s) |" % (pct(F["chg"]), n0(F["prev"])))
    L.append("| 거래량 | %s 주 (20 일 평균의 %s 배) |" % (n0(F["volume"]), "-" if F["vratio"] is None else "%.2f" % F["vratio"]))
    L.append("| 거래대금 (추정) | %s |" % eok(F["value"]))
    if intra:
        L.append("| 장중 고가 / 저가 시각 | %s (%s) / %s (%s) |" % (n0(intra["high"]), intra["high_t"], n0(intra["low"]), intra["low_t"]))
        L.append("| 오전 / 오후 등락 (30 분봉) | %s / %s |" % (pct(intra["am_ret"]), pct(intra["pm_ret"])))
        tot = (intra["vol_am"] + intra["vol_pm"]) or 1
        L.append("| 오전 / 오후 거래량 비중 | %.0f%% / %.0f%% |" % (100.0 * intra["vol_am"] / tot, 100.0 * intra["vol_pm"] / tot))
    L.append("")
    L.append("## 2. 투자자별 수급")
    L.append("")
    if not F["has_flow"]:
        L.append("이날 투자자별 수급은 아직 없습니다 (장 마감 뒤 반영).")
    else:
        L.append("| 투자자 | 이날 | 금액 (추정) | 최근 %d 일 누적 |" % F["flow_days"])
        L.append("|---|---|---|---|")
        for nm, k in (("외국인", "frgn"), ("기관", "inst"), ("개인", "indiv")):
            L.append("| %s | %s | %s | %s |" % (nm, qty(F[k]), eok(F[k + "_amt"]), qty(F[k + "5"])))
    L.append("")
    L.append("## 3. 투자자별 매수평단")
    L.append("")
    L.append("| 투자자 | 매수평단 | 종가 대비 | 누적 보유량 (계산 시작일부터) |")
    L.append("|---|---|---|---|")
    for nm, a, gp, q in (("외국인", "f_avg", "f_gap", "f_q"), ("기관", "i_avg", "i_gap", "i_q"), ("개인", "p_avg", "p_gap", "p_q")):
        L.append("| %s | %s | %s | %s 주 |" % (nm, n0(F[a]), pct(F[gp]), n0(F[q])))
    if F["f_avg"] is not None and F["f_avg_prev"] is not None:
        d = F["f_avg"] - F["f_avg_prev"]
        L.append("")
        L.append("외인평단 변화: %s → %s (%s 원)." % (n0(F["f_avg_prev"]), n0(F["f_avg"]), "{:+,.0f}".format(d)))
    L.append("")
    L.append("## 4. 자금 흐름 지표")
    L.append("")
    L.append("| 지표 | 값 |")
    L.append("|---|---|")
    L.append("| 외국인 %d 일 순매수 금액 | %s |" % (F["flow_days"], eok(F["f_flow"])))
    L.append("| MFI (자금 흐름 지수) | %s (전일 %s) |" % ("-" if F["mfi"] is None else F["mfi"], "-" if F["mfi_prev"] is None else F["mfi_prev"]))
    L.append("| OBV | %s |" % ("상승" if F["obv_up"] else "하락 · 보합"))
    L.append("")
    L.append("## 5. 타점")
    L.append("")
    if F["signals"]:
        for s in F["signals"]:
            L.append("- %s: %s. 종가 %s · 외인평단 %s · 괴리 %s · 확인 조건 %s"
                     % ("▲ 매수" if s["type"] == "BUY" else "▼ 손절", s["why"], n0(s["close"]), n0(s["avg"]),
                        pct(s["gap"]), " · ".join(s["checks"]) or "없음"))
    else:
        L.append("- 이날 타점 없음.")
    ls = F["last_signal"]
    if ls:
        L.append("- 직전 타점: %s %s - %s (종가 %s)" % (dfmt(ls["date"]), "▲ 매수" if ls["type"] == "BUY" else "▼ 손절", ls["why"], n0(ls["close"])))
    L.append("")
    L.append("## 6. 관찰 포인트")
    L.append("")
    for p in watch_points(F) or ["특이 사항 없음."]:
        L.append("- " + p)
    if ai_text:
        L.append("")
        L.append("## 7. AI 해설 (%s)" % ai_label)
        L.append("")
        L.append(ai_text.strip())
    L.append("")
    L.append("---")
    L.append("평단 · 금액은 순매수량 × 종가로 만든 추정값입니다. 자료: 네이버 금융. 투자 판단 참고용이며 투자 권유가 아닙니다. "
             "만든 시각 %s." % time.strftime("%Y-%m-%d %H:%M"))
    return "\n".join(L)


# ---------------------------------------------------------------- AI 해설
def load_keys():
    try:
        with open(KEY_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_ai(provider, model, key):
    d = load_keys()
    d["provider"] = provider
    if model:
        d.setdefault("models", {})[provider] = model
    if key:
        d.setdefault("keys", {})[provider] = key.strip()
    os.makedirs(os.path.dirname(KEY_PATH), exist_ok=True)
    with open(KEY_PATH, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return ai_status()


def _key(p):
    return (load_keys().get("keys", {}).get(p) or os.environ.get(PROVIDERS[p]["env"]) or "").strip()


def ai_status():
    d = load_keys()
    prov = d.get("provider", "claude")
    out = {"provider": prov, "providers": {}}
    for p, v in PROVIDERS.items():
        k = _key(p)
        out["providers"][p] = {"label": v["label"], "model": d.get("models", {}).get(p, v["model"]),
                               "has_key": bool(k), "env": v["env"],
                               "key_hint": ("…" + k[-4:]) if len(k) > 8 else ""}
    return out


def _post(url, body, headers, timeout=90):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers=dict({"Content-Type": "application/json"}, **headers), method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


SYSTEM = ("너는 한국 주식 시장의 수급 분석 보조자다. 주어진 브리핑 숫자만 근거로 한국어로 해설한다. "
          "숫자를 새로 계산하거나 지어내지 않는다. 매수 · 매도를 권하지 않고, 규칙상 어떤 조건 구간인지와 "
          "가격 · 거래량 · 투자자 수급 · 외인평단의 관계를 설명한다. 문단 3 ~ 5 개, 각 2 ~ 3 문장. "
          "마지막에 '확인할 것' 목록 3 개 이하.")


def ai_comment(report_md):
    st = ai_status()
    p = st["provider"]
    key = _key(p)
    if not key:
        raise RuntimeError("%s API 키가 없습니다 (AI 설정에 넣거나 환경 변수 %s)." % (PROVIDERS[p]["label"], PROVIDERS[p]["env"]))
    model = st["providers"][p]["model"]
    prompt = "다음 일자별 브리핑을 해설해 줘.\n\n" + report_md
    if p == "claude":
        r = _post("https://api.anthropic.com/v1/messages",
                  {"model": model, "max_tokens": 1500, "system": SYSTEM,
                   "messages": [{"role": "user", "content": prompt}]},
                  {"x-api-key": key, "anthropic-version": "2023-06-01"})
        text = "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text")
    elif p == "gemini":
        r = _post("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model,
                  {"systemInstruction": {"parts": [{"text": SYSTEM}]},
                   "contents": [{"role": "user", "parts": [{"text": prompt}]}]},
                  {"x-goog-api-key": key})
        text = "".join(pt.get("text", "") for c in r.get("candidates", []) for pt in c.get("content", {}).get("parts", []))
    else:
        r = _post("https://api.openai.com/v1/chat/completions",
                  {"model": model, "messages": [{"role": "system", "content": SYSTEM},
                                                {"role": "user", "content": prompt}]},
                  {"Authorization": "Bearer " + key})
        text = r["choices"][0]["message"]["content"]
    return text, "%s · %s" % (PROVIDERS[p]["label"], model)


# ---------------------------------------------------------------- 만들기
def make(code, date=None, use_ai=False):
    s = core.load_settings()
    res = core.run(code, s["start"], s["rule"], 600)
    res["name"] = next((x["name"] for x in s["stocks"] if x["code"] == code), code)
    dates = res["series"]["date"]
    i = dates.index(date) if date in dates else len(dates) - 1
    F = facts(res, i)
    intra = intraday_summary(code, F["date"])
    md = to_markdown(F, intra)
    ai_err = None
    if use_ai:
        try:
            text, label = ai_comment(md)
            md = to_markdown(F, intra, text, label)
        except Exception as e:
            ai_err = "%s: %s" % (type(e).__name__, str(e)[:300])
    os.makedirs(BRIEF_DIR, exist_ok=True)
    path = os.path.join(BRIEF_DIR, "%s_%s.md" % (code, F["date"]))
    with open(path, "w", encoding="utf-8") as f:
        f.write(md)
    return {"ok": True, "markdown": md, "path": path, "date": F["date"], "dates": dates[::-1], "ai_error": ai_err}


if __name__ == "__main__":
    import sys
    r = make(sys.argv[1] if len(sys.argv) > 1 else "005930", sys.argv[2] if len(sys.argv) > 2 else None)
    print(r["markdown"])
    print(r["path"])
