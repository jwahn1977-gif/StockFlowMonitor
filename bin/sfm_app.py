# -*- coding: utf-8 -*-
"""StockFlowMonitor - 수급 평단 · 타점 분석 (단독 창).

실행:  pythonw sfm_app.py            단독 창 (pywebview)
       python  sfm_app.py --serve 8765   창 없이 로컬 서버만 (시험 · 캡처용, 시작할 때 찍히는 주소 http://127.0.0.1:8765/index.html#t=<토큰>)
"""
import hmac
import json
import os
import secrets
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sfm_core as core

VERSION = "0.9.17"
UI_DIR = os.environ.get("SFM_UI") or os.path.join(HERE, "ui")   # 안드로이드는 앱이 풀어 둔 화면 폴더 (SFM_UI)
_lock = threading.Lock()


class Api:
    """화면에서 부르는 기능. 돌려주는 값은 모두 JSON 으로 바꿀 수 있는 꼴."""

    def info(self):
        s = core.load_settings()
        return {"version": VERSION, "settings": s}

    def analyze(self, code, refresh=False, name=None):
        try:
            s = core.load_settings()
            r = core.run(code, s["start"], s["rule"], 0 if refresh else 600)
            r["name"] = next((x["name"] for x in s["stocks"] if x["code"] == code), name or code)
            return {"ok": True, "result": r}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def overview(self, refresh=False):
        """관심 종목 목록: 국내 = 평단 분석 상태, 미국 = 현재가 · 등락률. 그룹도 함께."""
        s = core.load_settings()

        def one(st):
            try:
                r = core.run(st["code"], s["start"], s["rule"], 0 if refresh else 600)
                return {"code": st["code"], "name": st["name"], "market": "KR", "state": r["state"],
                        "bt": {k: v for k, v in r["backtest"].items() if k != "trades"},
                        "fetched": r["fetched"], "stale": r["stale"]}
            except Exception as e:
                return {"code": st["code"], "name": st["name"], "market": "KR", "error": "%s: %s" % (type(e).__name__, e)}

        kr = [x for x in s["stocks"] if core.is_kr(x["code"])]
        us = [x for x in s["stocks"] if not core.is_kr(x["code"])]
        with ThreadPoolExecutor(max_workers=4) as ex:
            res = {o["code"]: o for o in ex.map(one, kr)}
        if kr:   # 목록 줄의 당일 시세 (시가 · 고가 · 저가 · 현재가 · 등락 · 거래량 · 시장) - 한 번에 받음
            try:
                import sfm_live
                for q in sfm_live.quotes([x["code"] for x in kr]):
                    if q.get("code") in res:
                        res[q["code"]]["q"] = q
            except Exception:
                pass
        if us:
            try:
                import sfm_us
                q = {x["code"]: x for x in sfm_us.us_quotes([x["code"] for x in us])}
            except Exception:
                q = {}
            for x in us:
                y = q.get(x["code"]) or {}
                res[x["code"]] = {"code": x["code"], "name": x["name"], "market": "US", "price": y.get("price"),
                                  "pct": y.get("pct"), "symbol": y.get("symbol") or x["code"].split(".")[0]}
        return {"stocks": [res[x["code"]] for x in s["stocks"] if x["code"] in res], "groups": s.get("groups", []),
                "recent": s.get("recent", []), "ui": s.get("ui", {}), "favs": s.get("favs", [])}

    def fav_toggle(self, code):
        """즐겨찾기 넣기 · 빼기 (config 의 favs)"""
        code = str(code or "").strip().upper()[:20]
        with _lock:
            s = core.load_settings()
            f = s.get("favs", [])
            f = [c for c in f if c != code] if code in f else f + ([code] if code else [])
            s["favs"] = f
            core.save_settings(s)
        return {"ok": True, "favs": f}

    # ---- 화면 설정 (목록 순서 · 보이는 종목 수 · 머리글에 보일 메뉴 · 머리글 접기 · PC 종목 칸 접기) · 최근 조회 종목
    #      — config 에 저장 (PC · 안드로이드 같게)
    def prefs_set(self, key, value):
        if key not in ("list_sort", "list_show", "us_show", "menu_hide", "hdr_fold", "left_hide", "hidden_codes", "show_hidden"):
            return {"ok": False, "error": "알 수 없는 설정: %s" % key}
        if key == "menu_hide":   # 머리글에서 뺀 메뉴 (보기 이름 목록) - 빠진 메뉴는 [더보기] 안에 남음
            value = [str(v)[:12] for v in (value if isinstance(value, list) else []) if isinstance(v, str)][:20]
        elif key == "hidden_codes":   # 관심 종목 목록에서 숨긴 종목 (지우지 않음 - '숨긴 종목 보기' 로 다시 보임)
            value = [str(v)[:20] for v in (value if isinstance(value, list) else []) if isinstance(v, str)][:500]
        elif key == "show_hidden":
            value = bool(value)
        elif key in ("hdr_fold", "left_hide"):
            value = bool(value)
        with _lock:
            s = core.load_settings()
            s.setdefault("ui", {})[key] = value
            core.save_settings(s)
        return {"ok": True}

    def recent_touch(self, code):
        code = str(code or "").strip().upper()[:20]
        with _lock:
            s = core.load_settings()
            r = [c for c in s.get("recent", []) if c != code]
            if code:
                r.insert(0, code)
            s["recent"] = r[:200]
            core.save_settings(s)
        return {"ok": True, "recent": s["recent"]}

    def add_stock(self, code, name=None, group=None):
        """국내 6 자리 코드 또는 미국 코드 (AAPL.O) 를 목록에 넣는다. group 이름을 주면 그 그룹에도 넣는다."""
        raw = str(code).strip().upper()
        if core.is_kr(raw) or (len(raw) <= 6 and raw.isalnum() and raw[:1].isdigit()):
            code = "".join(ch for ch in raw if ch.isalnum())[:6]
            if len(code) != 6:
                return {"ok": False, "error": "국내 종목 코드는 6 자리입니다 (예: 005930)."}
            if not name:
                try:
                    d = json.loads(core._get("https://m.stock.naver.com/api/stock/%s/basic" % code))
                    name = d.get("stockName") or code
                except Exception:
                    return {"ok": False, "error": "종목 코드 %s 을(를) 찾지 못했습니다." % code}
        else:
            code = raw
            if not name:
                return {"ok": False, "error": "미국 종목은 이름 · 기호로 [찾기] 한 뒤 골라 주세요."}
        with _lock:
            s = core.load_settings()
            if not any(x["code"] == code for x in s["stocks"]):
                s["stocks"].append({"code": code, "name": name})
            if group:
                for g in s.setdefault("groups", []):
                    if g["name"] == group and code not in g["codes"]:
                        g["codes"].append(code)
            core.save_settings(s)
        return {"ok": True, "code": code, "name": name}

    def remove_stock(self, code, group=None):
        """group 을 주면 그 그룹에서만 빼고, 아니면 목록 · 모든 그룹에서 뺀다."""
        with _lock:
            s = core.load_settings()
            gs = s.setdefault("groups", [])
            if group:
                for g in gs:
                    if g["name"] == group:
                        g["codes"] = [c for c in g["codes"] if c != code]
            else:
                s["stocks"] = [x for x in s["stocks"] if x["code"] != code]
                for g in gs:
                    g["codes"] = [c for c in g["codes"] if c != code]
            core.save_settings(s)
        return {"ok": True}

    def groups_set(self, groups):
        """그룹 목록 [{name, codes}] 를 통째로 저장 (이름 · 순서 · 구성)."""
        with _lock:
            s = core.load_settings()
            known = {x["code"] for x in s["stocks"]}
            out, seen = [], set()
            for g in groups or []:
                nm = str(g.get("name", "")).strip()[:30]
                if not nm or nm in seen:
                    continue
                seen.add(nm)
                out.append({"name": nm, "codes": [c for c in dict.fromkeys(g.get("codes") or []) if c in known]})
            s["groups"] = out
            core.save_settings(s)
        return {"ok": True, "groups": out}

    def stocks_order(self, codes):
        """전체 목록의 순서를 바꾼다 (codes 에 없는 종목은 뒤에 그대로)."""
        with _lock:
            s = core.load_settings()
            pos = {c: i for i, c in enumerate(codes or [])}
            s["stocks"].sort(key=lambda x: pos.get(x["code"], 10 ** 6))
            core.save_settings(s)
        return {"ok": True}

    # ---------------- 일자별 브리핑 · AI
    def briefing(self, code, date=None, use_ai=False):
        try:
            import sfm_brief
            return sfm_brief.make(code, date, bool(use_ai))
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def ai_status(self):
        import sfm_brief
        return sfm_brief.ai_status()

    def ai_save(self, provider, model, key):
        import sfm_brief
        if provider not in sfm_brief.PROVIDERS:
            return {"ok": False}
        return sfm_brief.save_ai(provider, model, key)

    def open_path(self, path):
        """보고서 파일 · 폴더를 탐색기로 연다 (프로그램 data 폴더 안만)."""
        p, d = os.path.realpath(path), os.path.realpath(core.DATA_DIR)   # 실제 경로로 비교 - 옆 폴더 data_x · .. 가 지나가지 않게 (2026-12-13 검토 R4 와 같음)
        try:
            inside = os.path.commonpath([p, d]) == d
        except ValueError:                    # 드라이브가 다름
            inside = False
        if not inside or not os.path.exists(p):
            return {"ok": False}
        import subprocess
        subprocess.Popen(["explorer.exe", "/select,", p], creationflags=0x08000000)
        return {"ok": True}

    def csv_save(self, name, text):
        """표를 CSV 로 data\\export 에 저장 (엑셀이 한글을 바로 읽게 BOM · CRLF). 반환 {"path"}"""
        try:
            nm = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(name or "table"))[:60] or "table"
            d = os.path.join(core.DATA_DIR, "export")
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, "%s_%s.csv" % (nm, core.kst("%Y%m%d_%H%M%S")))
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write(str(text or "").replace("\r\n", "\n").replace("\n", "\r\n"))
            return {"ok": True, "path": path}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    # ---------------- 장중 감시
    def live_snapshot(self):
        try:
            import sfm_live
            return {"ok": True, "result": sfm_live.snapshot()}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def chart_period(self, code, unit="week"):
        """일봉 (3 년, 일반 차트) · 주봉 · 월봉 시세: {"ok", "result": {"code", "unit", "rows": [{date, open, high, low, close, volume}], "fetched", "stale"}}.
        date = 그 주 · 달의 마지막 거래일 (YYYYMMDD). 평단 · 수급은 화면이 일봉 분석 결과를 같은 주 · 달로 묶어 쓴다."""
        try:
            if unit not in core.PERIOD_YEARS:
                return {"ok": False, "error": "unit 은 day · week · month 만 됩니다: %s" % unit}
            d = core.period_rows(code, unit)
            return {"ok": True, "result": {"code": code, "unit": unit, "rows": d["rows"], "fetched": d["fetched"],
                                           "stale": d.get("stale", False)}}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def index_quote(self):
        """화면 아래 지수 띠: {"ok", "result": [{code: KOSPI · KOSDAQ, name, price, chg, pct, status}]}."""
        try:
            import sfm_live
            return {"ok": True, "result": sfm_live.indices()}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def quotes(self, codes):
        """국내 종목 지금 시세 (관심 종목 줄 · 종목 머리 20 초마다): {"ok", "result": {code: {price, chg, pct, open, high, low,
        volume, value, status, time, mkt}}}. 국내 6 자리 코드만, 한 번에 200 개까지."""
        try:
            import sfm_live
            cs = [str(c) for c in (codes or []) if isinstance(c, str) and len(c) == 6][:200]
            if not cs:
                return {"ok": True, "result": {}}
            return {"ok": True, "result": {q["code"]: q for q in sfm_live.quotes(cs) if q.get("code")}}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def live_chart(self, code, unit=5):
        try:
            import sfm_live
            return {"ok": True, "result": sfm_live.chart(code, unit)}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    # ---------------- 미국 시장 · 시장 지도
    def _us(self, fn, *a):
        try:
            import sfm_us
            return {"ok": True, "result": getattr(sfm_us, fn)(*a)}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def us_snapshot(self):
        return self._us("us_snapshot")

    def us_chart(self, code, days=365):
        return self._us("us_chart", code, days)

    def us_search(self, q):
        return self._us("us_search", q)

    def us_watch_set(self, codes):
        with _lock:
            return self._us("us_watch_set", list(codes or []))

    def market_map(self, market="us", n=200):
        return self._us("market_map", market, n)

    def sector_flow(self, codes, days=5):
        return self._us("sector_flow", list(codes or []), days)

    def sector_fav(self, names=None):
        with _lock:
            return self._us("sector_fav", names)

    # ---------------- 계좌 평단 · 차트 그림
    def _pf(self, fn, *a):
        try:
            import sfm_portfolio
            with _lock:
                return {"ok": True, "result": getattr(sfm_portfolio, fn)(*a)}
        except Exception as e:
            return {"ok": False, "error": str(e) if isinstance(e, ValueError) else "%s: %s" % (type(e).__name__, e)}

    def portfolio(self, acc_id=None):
        # 시세를 받는 동안 (최대 10 초) 잠금을 쥐지 않는다 (2026-12-12 검토 P3). 계좌 파일은 .tmp + os.replace 로 저장되어 읽기만은 안전.
        return self._pf_free("summary", acc_id or None)

    def _pf_free(self, fn, *a):            # 네트워크로 오래 걸리는 계산은 잠금 없이
        try:
            import sfm_portfolio
            return {"ok": True, "result": getattr(sfm_portfolio, fn)(*a)}
        except Exception as e:
            return {"ok": False, "error": str(e) if isinstance(e, ValueError) else "%s: %s" % (type(e).__name__, e)}

    # ---------------- 재무 (네이버 요약 · DART 전체 재무제표)
    def _fin(self, fn, *a):
        try:
            import sfm_fin
            return {"ok": True, "result": getattr(sfm_fin, fn)(*a)}
        except Exception as e:
            return {"ok": False, "error": str(e) if isinstance(e, ValueError) else "%s: %s" % (type(e).__name__, e)}

    def fin_summary(self, code):
        return self._fin("summary", code)

    # ---- 뉴스 · 시황 뉴스 · 공시 · 현재가 (sfm_news, 키 필요 없음)
    def _news(self, fn, *a):
        try:
            import sfm_news
            return {"ok": True, "result": getattr(sfm_news, fn)(*a)}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def news_stock(self, code, page=1):
        return self._news("stock_news", code, page)

    def news_market(self, cat="mainnews", page=1):
        return self._news("market_news", cat, page)

    def disclosures(self, code, page=1):
        return self._news("disclosures", code, page)

    def disclosure_body(self, code, did):
        return self._news("disclosure_body", code, did)

    def quote_board(self, code):
        return self._news("quote_board", code)

    def quote_more(self, code):                             # 호가창 정보 칸 2 쪽 · 1 분 선 그림 (v0.9.12, 처음 · 60 초마다)
        return self._news("quote_more", code)

    def trades_1m(self, code, n=30):                       # 1 분 단위 체결 (다음 금융, 2026-12-12)
        return self._news("trades_1m", code, n)

    # ---- 타점 전략 · 조건검색 · 목표가 / 리포트 · 일정 (sfm_screen, v0.9.15)
    def _sc(self, fn, *a):
        try:
            import sfm_screen
            return {"ok": True, "result": getattr(sfm_screen, fn)(*a)}
        except Exception as e:
            return {"ok": False, "error": str(e) if isinstance(e, ValueError) else "%s: %s" % (type(e).__name__, e)}

    def strategies(self, code):
        return self._sc("strategies", code)

    def screen(self, market="KOSPI", n=100):
        return self._sc("screen", market, n)

    def stock_info(self, code):
        return self._sc("stock_info", code)

    def calendar(self):
        return self._sc("calendar")

    # ---- 전투력 상황판 (sfm_power, v0.9.17)
    def _pw(self, fn, *a):
        try:
            import sfm_power
            return {"ok": True, "result": getattr(sfm_power, fn)(*a)}
        except Exception as e:
            return {"ok": False, "error": str(e) if isinstance(e, ValueError) else "%s: %s" % (type(e).__name__, e)}

    def power_base(self, extra=None):
        return self._pw("base", extra)

    def power_rows(self, items=None):
        return self._pw("rows", items)

    # ---- 매매동향 · 시장 동향 (sfm_market: 네이버 증권 공개 자료)
    def _mk(self, fn, *a):
        try:
            import sfm_market
            return {"ok": True, "result": getattr(sfm_market, fn)(*a)}
        except Exception as e:
            msg = str(e)                                   # sfm_market 이 일부러 낸 한국어 안내는 그대로, 그 밖은 오류 종류를 붙임
            return {"ok": False, "error": msg if any("가" <= ch <= "힣" for ch in msg) else "%s: %s" % (type(e).__name__, e)}

    def stock_flow(self, code, days=20):
        return self._mk("stock_flow", code, days)

    def market_trend(self, days=20):
        return self._mk("market_trend", days)

    def market_rank(self, kind="up", market="KOSPI", n=30, etf=False):
        return self._mk("market_rank", kind, market, n, bool(etf))

    def market_themes(self, n=60):
        return self._mk("themes", n)

    def theme_stocks(self, no, n=40):
        return self._mk("theme_stocks", no, n)

    def flow_rank(self, market="KOSPI", days=5, n=15):
        return self._mk("flow_rank", market, days, n)

    def broker_trades(self, code, n=5):                    # 거래원 (증권사별 매도 · 매수 상위)
        return self._mk("broker_trades", code, n)

    def short_sell(self, code, days=20):                   # 공매도 (KRX)
        return self._mk("short_sell", code, days)

    def market_funds(self, days=20):                       # 증시 자금 (금융투자협회)
        return self._mk("market_funds", days)

    # ---- 알림 · 예약 매매 (sfm_alert: 조건이 맞으면 알림만, 실제 주문은 하지 않음)
    def _alert(self, fn, *a):
        try:
            import sfm_alert
            return {"ok": True, "result": getattr(sfm_alert, fn)(*a)}
        except Exception as e:
            return {"ok": False, "error": str(e) if isinstance(e, ValueError) else "%s: %s" % (type(e).__name__, e)}

    def alert_status(self):
        return self._alert("status")

    def alert_save(self, rule):
        return self._alert("rule_save", rule or {})

    def alert_del(self, rid):
        return self._alert("rule_del", rid)

    def alert_toggle(self, rid, on):
        return self._alert("rule_toggle", rid, bool(on))

    def alert_enable(self, on):
        return self._alert("set_enabled", bool(on))

    def alert_check(self):
        return self._alert("check", True)

    def alert_test(self):
        try:
            import sfm_alert
            ok = False
            if sfm_alert.NOTIFY:                         # False 를 돌려주면 못 띄운 것 (휴대폰 알림 권한 없음, 0.9.16). PC 판은 돌려주는 값이 없음
                ok = sfm_alert.NOTIFY("StockFlowMonitor 알림 시험", "알림이 이렇게 보입니다. 조건이 맞으면 같은 꼴로 알려 줍니다.") is not False
            return {"ok": True, "result": ok}
        except Exception as e:
            return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}

    def dart_status(self):
        return self._fin("key_status")

    def dart_key(self, key):
        with _lock:
            return self._fin("key_set", key)

    def fin_statements(self, code, year=None, reprt="11011", fs_div="CFS"):
        return self._fin("statements", code, year or None, reprt, fs_div)

    def pf_history(self, acc_id=None):
        return self._pf_free("history", acc_id or None)

    def pf_price(self, code, date=None):
        return self._pf_free("price_at", code, date)

    def pf_fee(self, acc_id, code, side, qty, price):
        return self._pf_free("fee_quote", acc_id, code, side, qty, price)

    def account_save(self, acc):
        return self._pf("account_save", dict(acc or {}))

    def account_del(self, acc_id):
        return self._pf("account_del", acc_id)

    def portfolio_add(self, trade):
        return self._pf("add", dict(trade or {}))

    def portfolio_del(self, tid):
        return self._pf("remove", tid)

    def pf_accounts(self):                                  # 계좌 목록만 (주문 계산 칸)
        return self._pf("accounts")

    def order_preview(self, acc_id, code, side, qty, price):  # 주문 계산 칸 [미리계산] - 계산만, 주문은 내지 않음
        return self._pf("order_preview", acc_id, code, side, qty, price)

    def my_trades(self, code):
        return self._pf("trades_of", code)

    def drawings_get(self, key):
        return self._pf("drawings_get", key)

    def drawings_set(self, key, items):
        return self._pf("drawings_set", key, items)

    def set_options(self, start, rule):
        with _lock:
            s = core.load_settings()
            start = "".join(ch for ch in str(start) if ch.isdigit())
            if len(start) == 8:
                s["start"] = start
            s["rule"] = core.clean_rule(dict(s["rule"], **{k: v for k, v in (rule or {}).items()
                                                            if k in core.DEFAULT_SETTINGS["rule"]}))   # 범위 검사 (검토 P5)
            core.save_settings(s)
        return {"ok": True, "settings": s}


def start_alerts(notify=None):
    """알림 감시 스레드를 켠다 (PC 창 · 시험 서버 · 안드로이드 앱 공통). notify = 알림 보내는 함수 (title, body)."""
    try:
        import sfm_alert
        if notify is not None:
            sfm_alert.NOTIFY = notify
        sfm_alert.start()
    except Exception:
        pass


def new_token():
    """로컬 서버 접근 토큰 (2026-12-12 검토 P1: 같은 기기의 다른 앱 · 웹 페이지가 API 를 부르지 못하게)."""
    return secrets.token_urlsafe(24)


def serve(port):
    """창 없이 같은 화면을 브라우저로 여는 로컬 서버 (127.0.0.1 만). 토큰이 붙은 주소로만 API 를 쓸 수 있다."""
    start_alerts()
    tok = new_token()
    srv = make_server(port, tok)
    print("StockFlowMonitor: http://127.0.0.1:%d/index.html#t=%s" % (srv.server_address[1], tok), flush=True)
    srv.serve_forever()


def make_server(port, token=None):
    """로컬 서버 객체 (port 0 = 빈 포트를 고름, 안드로이드 앱이 씀).
    token 을 주면 API (POST) 는 머리글 X-SFM-Token 이 같을 때만 답하고, 아니면 403.
    화면 파일 (GET) 은 비밀이 없어 토큰 없이 준다."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    api = Api()
    types = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
             ".css": "text/css; charset=utf-8"}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            name = self.path.split("?")[0].lstrip("/") or "index.html"
            path = os.path.normpath(os.path.join(UI_DIR, name))
            if not path.startswith(UI_DIR) or not os.path.isfile(path):
                return self._send(404, b"not found", "text/plain")
            with open(path, "rb") as f:
                self._send(200, f.read(), types.get(os.path.splitext(path)[1], "application/octet-stream"))

        def do_POST(self):
            if token and not hmac.compare_digest(self.headers.get("X-SFM-Token") or "", token):
                return self._send(403, b'{"ok": false, "error": "forbidden"}', "application/json")
            name = self.path.strip("/").split("/")[-1]
            n = int(self.headers.get("Content-Length") or 0)
            args = json.loads(self.rfile.read(n) or b"[]")
            fn = getattr(api, name, None)
            if name.startswith("_") or not callable(fn):
                return self._send(404, b"{}", "application/json")
            out = json.dumps(fn(*args), ensure_ascii=False).encode("utf-8")
            self._send(200, out, "application/json; charset=utf-8")

    return ThreadingHTTPServer(("127.0.0.1", port), H)


def main():
    if "--serve" in sys.argv:
        i = sys.argv.index("--serve")
        return serve(int(sys.argv[i + 1]) if len(sys.argv) > i + 1 else 8765)
    import webview
    if "--selftest" in sys.argv:          # 창을 띄워 화면이 그려졌는지 읽고 결과를 파일에 쓴 뒤 닫는다
        out_path = sys.argv[sys.argv.index("--selftest") + 1]
        w = webview.create_window("StockFlowMonitor selftest", os.path.join(UI_DIR, "index.html"),
                                  js_api=Api(), width=1300, height=850)

        def probe(win):
            import time
            js = ("JSON.stringify({stocks:document.querySelectorAll('.st').length,"
                  "ver:document.getElementById('ver').textContent,msg:document.getElementById('msg').textContent,"
                  "signals:(window.CUR&&CUR.signals.length)||0,api:!!(window.pywebview&&window.pywebview.api),"
                  "engine:(window.DAYC&&DAYC.D&&DAYC.D.n)||0,menu:document.querySelectorAll('.indpop label').length,"
                  "state:document.getElementById('state').innerText.slice(0,60)})")
            res = {"error": "no answer"}
            for _ in range(40):
                time.sleep(1)
                try:
                    res = json.loads(win.evaluate_js(js))
                except Exception as e:
                    res = {"error": repr(e)}
                    continue
                if res.get("stocks") and res.get("signals"):
                    break
            # 장중 감시 · 브리핑 기능도 창 안에서 불러 본다
            try:
                win.evaluate_js("window.__t=null;Promise.all([call('live_snapshot'),call('live_chart',CODE,1),call('briefing',CODE),"
                                "call('us_snapshot'),call('us_chart','NVDA.O',365),call('market_map','us',200),call('market_map','kospi',200),call('portfolio'),call('drawings_get','005930_day'),call('sector_flow',['005930','000660'],5),call('overview',false),call('pf_price','005930'),call('pf_history'),call('fin_summary','005930'),call('dart_status')])"
                                ".then(function(r){window.__t=JSON.stringify({live:r[0].ok,quotes:r[0].ok&&r[0].result.quotes.length,"
                                "bars:r[1].ok&&r[1].result.bars.length,brief:r[2].ok,brief_len:(r[2].markdown||'').length,"
                                "us_quotes:r[3].ok&&r[3].result.quotes.length,us_bars:r[4].ok&&r[4].result.bars.length,"
                                "map_us:r[5].ok&&r[5].result.count,map_kospi:r[6].ok&&r[6].result.count,pf:r[7].ok,draw:r[8].ok,sec_flow:r[9].ok&&r[9].result.n,watch:r[10].stocks&&r[10].stocks.length,pf_price:r[11].ok&&r[11].result.price,pf_hist:r[12].ok,fees:(r[7].ok&&r[7].result.fees.brokers.length),fin_rows:r[13].ok&&r[13].result.annual.rows.length,dart:r[14].ok,flow_panes:(window.DAYC&&DAYC.D&&DAYC.D.panes.length)||0,tools:document.querySelectorAll('.drt').length,"
                                "err:r[0].error||r[1].error||r[2].error||r[3].error||r[4].error||r[5].error||r[6].error||''})}).catch(function(e){window.__t=JSON.stringify({err:String(e)})});0")
                for _ in range(40):
                    time.sleep(1)
                    t = win.evaluate_js("window.__t")
                    if t:
                        res["features"] = json.loads(t)
                        break
            except Exception as e:
                res["features"] = {"err": repr(e)}
            res["ui_dir"] = UI_DIR
            res["root"] = core.ROOT
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(res, f, ensure_ascii=False)
            win.destroy()

        webview.start(probe, w)
        return
    try:                                  # 창 제목줄 · 작업 표시줄 아이콘 = 프로그램 폴더의 app.ico (RAONX 아이콘)
        import raonx_icon
        raonx_icon.apply(("app.ico",), start=sys.executable if getattr(sys, "frozen", False) else None)
    except Exception:
        pass
    try:                                  # 알림 감시 (장중 30 초마다) → Windows 알림
        import sfm_notify
        start_alerts(sfm_notify.notify)
    except Exception:
        pass
    webview.create_window("StockFlowMonitor v%s - 수급 평단 · 타점 분석" % VERSION,
                          os.path.join(UI_DIR, "index.html"), js_api=Api(),
                          width=1500, height=950, min_size=(900, 600))
    webview.start()


if __name__ == "__main__":
    main()
