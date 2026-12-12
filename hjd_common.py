#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2048 论坛自动签到 - 公共配置
使用 Hy4 flash 模型制作
"""
import platform
from pathlib import Path

BASE = "https://hjd2048.com/2048/"
INN = BASE + "thread.php?fid=287"          # 赚米专区
SIGN = BASE + "hack.php?H_name=qiandao"    # 签到页

HERE = Path(__file__).resolve().parent
STATE = HERE / "state.json"
STATUS_FILE = HERE / "last_status.json"
SHOT = HERE / "_slide_shot.png"

# 站点对 UA 敏感：非浏览器 UA 会被强制登出，请保持此值
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

EMOTIONS = ["kx", "ng", "ym", "wl", "nu", "ch", "fd", "yl", "shuai"]

LAUNCH_ARGS = ["--disable-blink-features=AutomationControlled"]


def find_chrome():
    """探测本机 Chrome/Edge；找不到返回 None（改用 Playwright 自带 Chromium）。"""
    system = platform.system()
    if system == "Windows":
        pf = Path(r"C:\Program Files")
        pf86 = Path(r"C:\Program Files (x86)")
        candidates = [
            pf / r"Google\Chrome\Application\chrome.exe",
            pf86 / r"Google\Chrome\Application\chrome.exe",
            pf / r"Microsoft\Edge\Application\msedge.exe",
            pf86 / r"Microsoft\Edge\Application\msedge.exe",
        ]
    elif system == "Darwin":
        candidates = [
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ]
    else:
        candidates = [
            Path("/usr/bin/google-chrome"),
            Path("/usr/bin/chromium"),
            Path("/usr/bin/chromium-browser"),
        ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def launch_kwargs(headless):
    """生成 Playwright launch 参数：优先系统浏览器，缺失则回退自带内核。"""
    kw = {"headless": headless, "args": LAUNCH_ARGS}
    exe = find_chrome()
    if exe:
        kw["executable_path"] = exe
    return kw
