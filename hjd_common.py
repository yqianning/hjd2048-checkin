#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2048 论坛自动签到 - 公共配置（跨平台）。"""
import platform
from pathlib import Path

BASE = "https://hjd2048.com/2048/"
LOGIN = BASE + "login.php"
INN = BASE + "thread.php?fid=287"          # 赚米专区（唯一前置回帖板块）
SIGN = BASE + "hack.php?H_name=qiandao"    # 签到页

HERE = Path(__file__).resolve().parent
STATE = HERE / "state.json"                       # 登录态（私密，勿外传）
ACCOUNT = HERE / "account.json"                   # 账号密码（私密，勿外传）
STATUS_FILE = HERE / "last_status.json"
DAILY_REPLY_FILE = HERE / "daily_replies.json"
ALL_REPLIED_FILE = HERE / "all_replied_tids.json"
SHOT = HERE / "_slide_shot.png"
LOG_FILE = HERE / "checkin_cron.log"

# 固定回帖文案（去掉日期变量，所有用户保持一致）
REPLY_CONTENT = "感谢分享，膜拜大神"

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


def dismiss_overlays(pg):
    """关闭站点公告遮罩与版规提示弹窗，避免拦截点击。"""
    try:
        pg.evaluate("() => { const m=document.querySelector('#pwDomainNoticeMask'); if(m) m.remove(); }")
    except Exception:
        pass
    for _ in range(3):
        try:
            btn = pg.locator(".layui-layer-btn0")
            if btn.count() and btn.first.is_visible():
                btn.first.click()
                pg.wait_for_timeout(350)
            else:
                break
        except Exception:
            break
