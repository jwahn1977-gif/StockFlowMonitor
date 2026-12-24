# -*- mode: python ; coding: utf-8 -*-
# StockFlowMonitor PC exe (PyInstaller, 창 프로그램 - 콘솔 없음). 경로는 이 파일 위치 기준.
# 만들기 (저장소 맨 위에서): python -m PyInstaller --noconfirm --distpath release --workpath work\pyi_build dev\StockFlowMonitor.spec
# 결과: release\StockFlowMonitor\StockFlowMonitor.exe. sfm_*.py 는 함수 안에서 늦게 읽는 것이 있어 모두 hiddenimports 에 넣는다 (새 모듈도 저절로).
import glob, os, shutil
ROOT = os.path.dirname(SPECPATH)
BIN = os.path.join(ROOT, "bin")
mods = [os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(BIN, "sfm_*.py"))]

a = Analysis([os.path.join(BIN, "sfm_app.py")], pathex=[BIN],
             datas=[(os.path.join(BIN, "ui"), "ui"), (os.path.join(ROOT, "library"), "library")],
             hiddenimports=["raonx_icon"] + [m for m in mods if m not in ("sfm_app", "sfm_android")],
             excludes=["tkinter", "setuptools", "pip", "pytest", "numpy", "pandas", "PIL", "matplotlib", "PyQt5", "PyQt6", "PySide2", "PySide6"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="StockFlowMonitor", console=False, upx=False, icon=os.path.join(ROOT, "app.ico"))
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="StockFlowMonitor")
shutil.copy2(os.path.join(ROOT, "app.ico"), os.path.join(DISTPATH, "StockFlowMonitor", "app.ico"))   # 바로 가기 · 창 아이콘 (설치판이 {app}\app.ico 를 씀)
