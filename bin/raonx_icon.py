# -*- coding: utf-8 -*-
# (사본: RAONX_Launcher/dev/icons/raonx_icon.py 를 2026-12-10 StockFlowMonitor 세션이 복사 - 프로그램 독립 실행용)
"""RAONX 창 아이콘 — 이 프로그램이 만든 창의 아이콘을 프로그램 폴더의 .ico 로 바꾼다.

까닭: pywebview 6.1 의 Windows(WinForms) 백엔드는 창 아이콘으로 **실행 파일(pythonw.exe)의
아이콘**을 쓰고(`platforms\\winforms.py` 의 `ExtractIconW(sys.executable)`), `webview.start(icon=...)`
는 Windows 에서 쓰이지 않는다. 그래서 창이 뜬 뒤 Win32 `WM_SETICON` 으로 바꾼다.
Qt 프로그램은 `QApplication.setWindowIcon()` 이면 되므로 이 모듈이 필요 없다.

쓰는 법 — `webview.create_window(...)` 직전에 한 번:

    import raonx_icon
    raonx_icon.apply()                      # 이 파일 위쪽 폴더에서 app.ico 를 찾는다
    raonx_icon.apply(("am2bdf.ico",))       # 찾을 이름을 직접 줄 때

창을 기다리는 일은 데몬 스레드가 맡으므로 프로그램을 붙잡지 않고, 어떤 오류가 나도 조용히 지나간다.
2026-12-09 RAONX_Launcher 세션이 넣음 (RAONX Hub 아이콘 통일 작업).
"""
import ctypes
import os
import sys
import threading
import time

__all__ = ["apply", "find_ico"]

_IMAGE_ICON = 1
_LR_LOADFROMFILE = 0x00000010
_WM_SETICON = 0x0080
_ICON_SMALL, _ICON_BIG = 0, 1


def find_ico(names=("app.ico",), start=None, up=6):
    """이 파일(또는 start)이 있는 폴더에서 위로 올라가며 .ico 를 찾는다"""
    d = os.path.dirname(os.path.abspath(start or __file__))
    for _ in range(up):
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
        nd = os.path.dirname(d)
        if nd == d:
            break
        d = nd
    return ""


def _own_windows():
    """이 프로세스가 만든 보이는 최상위 창들"""
    try:
        from ctypes import wintypes
    except Exception:
        return []
    out = []
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    me = k.GetCurrentProcessId()
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == me and u.IsWindowVisible(hwnd) and u.GetWindow(hwnd, 4) == 0:
            out.append(hwnd)                       # GW_OWNER == 4 : 주 창만
        return True

    u.EnumWindows(proto(cb), 0)
    return out


def apply(names=("app.ico",), start=None, timeout=120.0, period=0.8):
    """창이 뜨면 그 아이콘을 바꾼다. 반환: 찾은 .ico 경로 (없으면 빈 글자)"""
    if os.name != "nt":
        return ""
    ico = find_ico(names, start)
    if not ico:
        return ""

    def work():
        try:
            u = ctypes.windll.user32
            big = u.LoadImageW(None, ico, _IMAGE_ICON, 0, 0, _LR_LOADFROMFILE)
            small = u.LoadImageW(None, ico, _IMAGE_ICON,
                                 u.GetSystemMetrics(49), u.GetSystemMetrics(50),
                                 _LR_LOADFROMFILE)        # SM_CXSMICON · SM_CYSMICON
            if not big:
                return
            done, end = set(), time.time() + timeout
            while time.time() < end:
                for h in _own_windows():
                    if h in done:
                        continue
                    u.SendMessageW(h, _WM_SETICON, _ICON_BIG, big)
                    u.SendMessageW(h, _WM_SETICON, _ICON_SMALL, small or big)
                    done.add(h)
                time.sleep(period)
        except Exception:
            pass

    t = threading.Thread(target=work, name="raonx_icon", daemon=True)
    t.start()
    return ico


if __name__ == "__main__":                              # 혼자 돌리면 찾은 .ico 만 알려 준다
    print(find_ico(tuple(sys.argv[1:]) or ("app.ico",)) or "(.ico 를 못 찾음)")
