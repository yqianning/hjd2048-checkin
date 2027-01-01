#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一步登录：只需输入论坛账号密码，自动填表 + 自动过人机验证 + 保存登录态 state.json。
登录态可长期复用（Cookie 有效期一年），之后每天只跑 checkin.bat，无需再输密码。

用法：
    python login_auto.py --setup     交互式输入账号密码并保存 account.json（推荐首次使用）
    python login_auto.py             用 account.json 自动登录并保存 state.json
    python login_auto.py --manual    打开浏览器并预填账号密码，你只需手动点一下验证
    python login_auto.py --dry-run   只检查表单能否定位与填充，不提交登录

account.json 是私密凭据，已在 .gitignore 中忽略，切勿上传或发给别人。
"""
import argparse
import getpass
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from hjd_common import BASE, LOGIN, STATE, ACCOUNT, UA, launch_kwargs, dismiss_overlays
from captcha import click_robot_check, solve_dynamic_slider, solve_iframe_slider, _captcha_state


def log(msg):
    print(msg, flush=True)


def is_logged(pg):
    try:
        return "退出" in pg.locator("div.header_up_sign").first.inner_text(timeout=4000)
    except Exception:
        return False


def load_account():
    """优先环境变量，其次 account.json，最后交互式输入。"""
    cfg = {}
    if ACCOUNT.exists():
        try:
            cfg = json.loads(ACCOUNT.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    user = cfg.get("username") or ""
    pwd = cfg.get("password") or ""
    if not user:
        user = input("论坛用户名：").strip()
    if not pwd:
        pwd = getpass.getpass("论坛密码（输入不显示）：").strip()
    return {
        "username": user,
        "password": pwd,
        "question": int(cfg.get("question", 0) or 0),
        "answer": cfg.get("answer", "") or "",
        "cktime": str(cfg.get("cktime", 31536000)),
    }


def save_account(acc):
    ACCOUNT.write_text(json.dumps(acc, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        ACCOUNT.chmod(0o600)
    except Exception:
        pass
    log(f"[账号] 已保存到 {ACCOUNT.name}（私密文件，切勿上传）")


def fill_form(pg, acc):
    dismiss_overlays(pg)
    f = pg.locator('form[name="login"]')
    if not f.count():
        return False
    f.locator('input[name="pwuser"]').fill(acc["username"])
    f.locator('input[name="pwpwd"]').fill(acc["password"])
    if acc.get("question", 0):
        f.locator('select[name="question"]').select_option(str(acc["question"]))
        f.locator('input[name="answer"]').fill(acc.get("answer", ""))
    ck = f.locator(f'input[name="cktime"][value="{acc["cktime"]}"]')
    if ck.count():
        ck.check()
    return True


def submit_and_pass(pg, acc, log_cb=log):
    """提交一次登录表单并尝试通过人机验证；返回是否登录成功。"""
    f = pg.locator('form[name="login"]')
    if not fill_form(pg, acc):
        log_cb("  未找到登录表单 form[name=login]")
        return False
    btn = f.locator('input[type="submit"]')
    if not btn.count():
        return False
    btn.click(timeout=15000)
    pg.wait_for_timeout(1800)
    if is_logged(pg):
        return True

    # 腾讯云人机验证：先点「我是人类」，再识别滑块
    clicked = click_robot_check(pg, log_cb)
    if clicked or _captcha_state(pg)["panel"] or pg.locator("#tcaptcha_iframe_dy").count():
        for _ in range(3):
            ok = False
            if _captcha_state(pg)["panel"]:
                ok = solve_dynamic_slider(pg, log_cb)
            elif pg.locator("#tcaptcha_iframe_dy").count():
                ok = solve_iframe_slider(pg, log=log_cb)
            if ok:
                pg.wait_for_timeout(1500)
                if is_logged(pg):
                    return True
                # 验证码票据已写入隐藏域，重提表单完成登录
                if btn.count() and btn.is_enabled():
                    btn.click(timeout=15000)
                    pg.wait_for_timeout(1800)
                    if is_logged(pg):
                        return True
            if not click_robot_check(pg, log_cb):
                break
    return is_logged(pg)


def do_login(acc, manual=False, dry_run=False, max_try=4):
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs(headless=not manual))
        ctx = browser.new_context(viewport={"width": 1366, "height": 1000}, user_agent=UA)
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.accept())
        try:
            pg.goto(LOGIN, wait_until="domcontentloaded", timeout=45000)
            if is_logged(pg):
                log("[登录] 已是登录态，直接保存 state.json")
                ctx.storage_state(path=str(STATE))
                return True
            if dry_run:
                ok = fill_form(pg, acc)
                log(f"[检查] 表单定位与填充: {'成功' if ok else '失败'}（未提交登录）")
                return ok
            if manual:
                fill_form(pg, acc)
                log("[登录] 浏览器已打开并预填账号密码，请手动完成人机验证并点登录（最长等待 3 分钟）...")
                deadline = time.time() + 180
                while time.time() < deadline:
                    if is_logged(pg):
                        break
                    time.sleep(2)
                ok = is_logged(pg)
            else:
                ok = False
                for attempt in range(1, max_try + 1):
                    log(f"[登录] 自动尝试 {attempt}/{max_try} ...")
                    try:
                        pg.goto(LOGIN, wait_until="domcontentloaded", timeout=45000)
                        if is_logged(pg):
                            ok = True
                            break
                        if submit_and_pass(pg, acc):
                            ok = True
                            break
                    except Exception as e:
                        log(f"  异常 {type(e).__name__}: {str(e)[:100]}")
                    time.sleep(1.5)
            if ok:
                ctx.storage_state(path=str(STATE))
                log(f"[登录] 成功，登录态已保存：{STATE}")
                return True
            log("[登录] 自动验证未通过。请运行 login_auto.py --manual（浏览器预填账号密码，手点一次验证），"
                "或运行 login_once.py 手动登录。")
            return False
        finally:
            try:
                browser.close()
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--setup", action="store_true", help="交互式输入账号密码并保存到 account.json")
    ap.add_argument("--manual", action="store_true", help="有头浏览器预填账号密码，人工点一次验证")
    ap.add_argument("--dry-run", action="store_true", help="只验证表单填充，不提交登录")
    args = ap.parse_args()

    acc = load_account()
    if not acc["username"] or not acc["password"]:
        log("[错误] 用户名或密码为空")
        return 2
    if args.setup:
        save_account(acc)
    log(f"[账号] {acc['username']}（密码已隐藏）")
    ok = do_login(acc, manual=args.manual, dry_run=args.dry_run)
    if args.setup and ok and not args.dry_run:
        try:
            ans = input("是否顺便配置邮件通知（选邮箱、填授权码、自动发测试信）？(y/N)：").strip().lower()
            if ans in ("y", "yes"):
                from setup_mail import setup_mail
                setup_mail()
        except Exception:
            pass
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
