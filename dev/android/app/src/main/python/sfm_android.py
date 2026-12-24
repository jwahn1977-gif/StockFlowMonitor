# -*- coding: utf-8 -*-
"""안드로이드 앱 시작점: 휴대폰 안 (127.0.0.1) 에 StockFlowMonitor 로컬 서버를 띄우고 포트를 돌려준다.

root = 앱 전용 저장소 (설정 · 계좌 기록 · 받은 자료), ui = 앱이 풀어 둔 화면 파일 폴더.
PC 판과 같은 bin 폴더의 sfm_*.py 를 그대로 쓴다 (sfm_core.ROOT · sfm_app.UI_DIR 를 환경 변수로 바꿈).
"""
import os
import threading

_srv = None
_tok = None          # 화면만 아는 API 토큰 (2026-12-12 검토 P1)


def start(root, ui):
    global _srv, _tok
    if _srv is not None:
        return _srv.server_address[1]
    os.environ["SFM_ROOT"] = root
    os.environ["SFM_UI"] = ui
    for d in ("config", "data"):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    import sfm_app
    _tok = sfm_app.new_token()
    # 포트를 고정해야 화면 주소가 매번 같아 화면 설정 (localStorage) 이 남는다. 쓰고 있으면 다음 번호, 끝으로 빈 포트.
    for p in (18765, 18766, 18767, 0):
        try:
            _srv = sfm_app.make_server(p, _tok)
            break
        except OSError:
            continue
    threading.Thread(target=_srv.serve_forever, daemon=True).start()
    sfm_app.start_alerts(_notify)        # 알림 감시 (장중 30 초마다) → 휴대폰 알림
    return _srv.server_address[1]


def token():
    """WebView 가 화면 주소 끝 (#t=...) 에 붙일 토큰. start() 뒤에 부른다."""
    return _tok or ""


def watch_plan():
    """감시 서비스 (WatchService) 시간표: [깨워 둘 초, 다음 알람까지 초]. start() 뒤에 부른다."""
    import sfm_alert
    return list(sfm_alert.watch_plan_now())


def _notify(title, body):
    """휴대폰 알림 (Java Notifier.show). 알림 권한이 없으면 False."""
    try:
        from java import jclass
        return bool(jclass("kr.raonx.stockflow.Notifier").show(str(title), str(body)))
    except Exception:
        return False
