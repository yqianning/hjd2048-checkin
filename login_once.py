#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
第一步：一次性登录脚本。
打开有头浏览器，你在页面里手动登录网站（含安全问题验证），
脚本检测到登录成功后自动把登录态（cookies）保存到 state.json。
之后 checkin.py 直接复用这份登录态，无需再输入账号密码。

用法：python login_once.py
署名：使用 Tencent Hunyuan Hy 制作
"""
import json
import sys
import time

from playwright.sync_api import sync_playwright

from hjd_common import BASE, STATE, UA, find_chrome, launch_kwargs

TIMEOUT_SEC = 300   # 最多等待手动登录 5 分钟
POLL_INTERVAL = 2


def header_text(page):
    try:
        loc = page.locator("div.header_up_sign").first
        return loc.inner_text(timeout=2000) or ""
    except Exception:
        return ""


def main():
    print("[登录] 即将打开浏览器，请在页面中手动完成登录（包括安全问题）。")
    if find_chrome() is None:
        print("[提示] 未检测到本机 Chrome/Edge，将使用 Playwright 自带浏览器。")
        print("[提示] 若报错缺少浏览器，请先运行：python -m playwright install chromium")
    print(f"[登录] 每 {POLL_INTERVAL} 秒检测一次登录状态，最长等待 {TIMEOUT_SEC} 秒。")
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs(headless=False))
        ctx = browser.new_context(viewport={"width": 1366, "height": 900}, user_agent=UA)
        page = ctx.new_page()
        page.goto(BASE, wait_until="domcontentloaded", timeout=60000)
        print("[登录] 浏览器已打开：", page.url)

        deadline = time.time() + TIMEOUT_SEC
        ok = False
        while time.time() < deadline:
            if "退出" in header_text(page):
                ok = True
                break
            time.sleep(POLL_INTERVAL)

        if not ok:
            print("[登录] 超时：未检测到登录成功，登录态未保存。", flush=True)
            browser.close()
            sys.exit(2)

        time.sleep(1)  # 等待 cookie 同步
        ctx.storage_state(path=str(STATE))
        info = {
            "status": "login_saved",
            "state_file": str(STATE),
            "header": header_text(page).strip(),
            "cookies": len(ctx.cookies()),
        }
        print("[登录] 登录态已保存：" + json.dumps(info, ensure_ascii=False), flush=True)
        print("[登录] 现在可以关闭浏览器窗口了。", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
