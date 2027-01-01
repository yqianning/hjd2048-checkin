#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打包生成单文件 exe：2048一键签到.exe（供维护者使用，普通用户无需运行）。"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIST = HERE / "dist"
TARGET = HERE.parent / "2048一键签到.exe"

cmd = [
    sys.executable, "-m", "PyInstaller",
    "--onefile", "--windowed", "--clean", "--noconfirm",
    "--name", "hjd2048_checkin",
    "--collect-all", "playwright",
    "--hidden-import", "playwright.sync_api",
    "--exclude-module", "tkinter.test",
    str(HERE / "app.py"),
]
print("BUILD:", " ".join(cmd), flush=True)
rc = subprocess.call(cmd, cwd=str(HERE))
if rc != 0:
    sys.exit(rc)
built = DIST / "hjd2048_checkin.exe"
if not built.exists():
    raise SystemExit("未找到打包产物 " + str(built))
shutil.copy2(built, TARGET)
print("OK:", TARGET, TARGET.stat().st_size, "bytes", flush=True)
