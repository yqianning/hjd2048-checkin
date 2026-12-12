#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2048 论坛（人人为我论坛）自动签到 - 完整流程
1. 赚米专区(fid=287)最新主题回帖一句：感谢大佬无私分享_<当天日期>（勾选『回帖仅楼主可见』）
2. 签到页 hack.php?H_name=qiandao 选心情、过腾讯云滑块、提交签到
3. 输出 CHECKIN_RESULT:{json} 供邮件/通知推送使用（可选）

依赖：playwright, pillow, numpy；复用 login_once.py 保存的 state.json
用法：python checkin.py
署名：使用 Hy4 flash 模型制作
"""
import json
import random
import re
import sys
import time
from datetime import date, datetime

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

from hjd_common import (INN, SIGN, STATE, STATUS_FILE, SHOT, UA,
                        EMOTIONS, find_chrome, launch_kwargs)
from notify import notify

TODAY = date.today().isoformat()


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def emit(status, result, **extra):
    data = {"status": status, "result": result,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "date": TODAY}
    data.update(extra)
    STATUS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("CHECKIN_RESULT:" + json.dumps(data, ensure_ascii=False), flush=True)


def is_logged(pg):
    try:
        return "退出" in pg.locator("div.header_up_sign").first.inner_text(timeout=4000)
    except Exception:
        return False


def safe_goto(pg, url, tries=3):
    """带重试的跳转：post.php 等页面可能有残留导航，首次 goto 会被 ERR_ABORTED 打断"""
    for i in range(tries):
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=40000)
            return True
        except Exception as e:
            log(f"  跳转失败({i+1}/{tries}): {type(e).__name__}: {str(e)[:80]}")
            pg.wait_for_timeout(800)
    return False


def reply_latest(pg):
    """在赚米专区最新主题回帖：感谢大佬无私分享_<日期>，并勾选『仅楼主可见』"""
    content = f"感谢大佬无私分享_{TODAY}"
    pg.goto(INN, wait_until="domcontentloaded", timeout=40000)
    if not is_logged(pg):
        return False, "赚米专区未检测到登录态，跳过回帖"
    # 取“最新主题”：跳过置顶帖（日期是几个月前），取日期标记为近期的普通主题
    candidates = []
    seen = set()
    for tr in pg.locator("tr").all():
        html = tr.evaluate("e=>e.outerHTML") or ""
        tids = re.findall(r"tid=(\d+)", html)
        if not tids:
            continue
        row_text = tr.inner_text().strip().replace("\n", " ")
        m = re.search(r"\[(\d{2})-(\d{2})\]", row_text)
        if not m:
            continue
        md = f"{m.group(1)}-{m.group(2)}"
        cur_month = date.today().month
        if int(m.group(1)) != cur_month and int(m.group(1)) != (cur_month - 1 if cur_month > 1 else 12):
            continue
        for a in tr.locator("a[href*='read.php?tid=']").all():
            href = a.get_attribute("href") or ""
            title = (a.inner_text() or "").strip()
            if "page=" in href or not title or len(title) < 4 or href in seen:
                continue
            seen.add(href)
            candidates.append((href, title, md))
            break
    if not candidates:
        return False, "未找到可回帖主题"
    candidates.sort(key=lambda x: x[2], reverse=True)
    log(f"候选最新主题: {[(c[1][:20], c[2]) for c in candidates[:3]]}")
    from hjd_common import BASE
    for href, title, _ in candidates[:12]:
        url = BASE + href.replace("/2048/", "").lstrip("/")
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=30000)
        except Exception:
            continue
        if not is_logged(pg):
            continue
        ta = pg.locator("textarea#textarea")
        if ta.count() == 0:
            continue
        ta.fill(content)
        # 勾选「回帖仅楼主可见」——回复只对楼主和自己可见，保护隐私
        try:
            cb = pg.locator("#go_lastpage")
            if cb.count() and not cb.is_checked():
                cb.check(timeout=5000)
            if cb.count() and cb.is_checked():
                log("  已勾选『回帖仅楼主可见』")
            else:
                log("  未找到『回帖仅楼主可见』勾选框（仍继续提交）")
        except Exception as e:
            log(f"  勾选『仅楼主可见』异常: {type(e).__name__}: {e}")
        submit = pg.locator("input.btn.fpbtn")
        if submit.count() == 0:
            continue
        submit.click(timeout=10000)
        pg.wait_for_load_state("domcontentloaded", timeout=20000)
        time.sleep(1)
        # 不做末页核实：可能有别人的同内容回帖导致误判。
        # 只检查当前页明确错误提示；真正生效由后续签到结果反证（论坛要求今日先回帖才能签到）。
        err_keywords = ["验证码错误", "验证码不正确", "发帖失败", "发表失败", "重复发帖",
                        "灌水", "请先登录", "不允许发表", "内容太短", "操作失败"]
        page_text = pg.locator("body").inner_text()
        hit = [k for k in err_keywords if k in page_text]
        if hit:
            log(f"  回帖被拒: {hit}")
            continue
        return True, f"已提交回帖（仅楼主可见）：{content}"
    return False, "前 12 个主题均无回帖框，回帖跳过"


def get_tc(pg):
    for _ in range(40):
        pg.wait_for_timeout(400)
        fs = [f for f in pg.frames if "captcha" in f.url.lower() or "gtimg" in f.url.lower()]
        if fs:
            return fs[0]
    return None


def detect_blocks(shot):
    """检测滑块的拼图块与缺口边界（成对垂直边缘）"""
    a = np.asarray(Image.open(shot).convert("RGB")).astype(float)
    gray = a.mean(axis=2)
    gx = np.abs(np.diff(gray, axis=1))
    h, w = gray.shape
    sub = gx[int(h * 0.28):int(h * 0.78), 10:w - 5]
    col = (sub > 40).sum(axis=0)
    strong = [i + 10 for i, v in enumerate(col) if v > 25]
    groups = []
    for x in strong:
        if groups and x - groups[-1][-1] <= 3:
            groups[-1].append(x)
        else:
            groups.append([x])
    return [int(np.mean(g)) for g in groups if len(g) <= 6 and np.mean(g) < w - 20]


def human_drag(pg, sx, sy, dx, steps=60):
    pg.mouse.move(sx, sy)
    pg.mouse.down()
    pg.wait_for_timeout(random.randint(100, 180))
    for i in range(steps):
        p = (i + 1) / steps
        eased = 1 - (1 - p) ** 2.0
        nx = sx + dx * eased + random.uniform(-0.6, 0.6)
        ny = sy + random.uniform(-1.0, 1.0)
        pg.mouse.move(nx, ny)
        pg.wait_for_timeout(random.randint(9, 18))
    pg.wait_for_timeout(random.randint(150, 250))
    pg.mouse.up()


def do_signin(pg):
    """签到：选心情 + 过滑块 + 提交，返回 (是否已签到, 说明)"""
    if not safe_goto(pg, SIGN):
        return False, "fail|签到页跳转失败（网络或站点拦截）"
    body = pg.locator("body").inner_text()
    if "【今天已签到】" in body:
        return True, "already|今天已签到（无需重复）"
    if not is_logged(pg):
        return False, "fail|签到页未检测到登录态，请重新运行 login_once.py"

    for attempt in range(1, 4):
        log(f"签到尝试 {attempt}/3")
        try:
            emotion = random.choice(EMOTIONS)
            pg.locator(f'div.pc_sign input[name="qdxq"][value="{emotion}"]').check(timeout=5000)
            pg.locator("#submit_bbb").click(timeout=10000)
            tc = get_tc(pg)
            if not tc:
                log("  未捕获滑块，重试")
                safe_goto(pg, SIGN)
                continue
            tc.wait_for_timeout(1800)
            ib = pg.locator("#tcaptcha_iframe_dy").bounding_box()
            pg.screenshot(path=str(SHOT), clip=ib)
            edges = detect_blocks(SHOT)
            log(f"  滑块边缘: {edges}")
            if len(edges) < 4:
                log("  缺口识别失败，重试")
                safe_goto(pg, SIGN)
                continue
            block_left, gap_left = edges[0], edges[2]
            dx = gap_left - block_left
            if dx <= 0 or dx > 320:
                log(f"  位移异常 dx={dx}，重试")
                safe_goto(pg, SIGN)
                continue
            slider = tc.locator("[class*=slider]").first
            sb = slider.bounding_box()
            sx = sb["x"] + sb["width"] / 2
            sy = sb["y"] + sb["height"] / 2
            human_drag(pg, sx, sy, dx)
            pg.wait_for_timeout(3000)
            body = pg.locator("body").inner_text()
            if "【今天已签到】" in body or pg.locator("#tcaptcha_iframe_dy").count() == 0:
                safe_goto(pg, SIGN)
                final = pg.locator("body").inner_text()
                if "【今天已签到】" in final:
                    return True, f"success|签到成功（心情: {emotion}，第 {attempt} 次尝试）"
        except Exception as e:
            log(f"  尝试异常: {type(e).__name__}: {e}")
            try:
                safe_goto(pg, SIGN)
            except Exception:
                pass
    return False, "fail|滑块验证 3 次均未通过，签到失败"


def main():
    if find_chrome() is None:
        log("提示：未检测到本机 Chrome/Edge，将使用 Playwright 自带浏览器")
        log("提示：若报缺少浏览器请先运行 python -m playwright install chromium")
    if not STATE.exists():
        emit("failed", "未找到登录态 state.json，请先运行 login_once.py 手动登录一次")
        sys.exit(1)
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs(headless=True))
        ctx = browser.new_context(storage_state=str(STATE),
                                  viewport={"width": 1366, "height": 1000}, user_agent=UA)
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.accept())
        try:
            log("开始回帖...")
            reply_ok, reply_msg = reply_latest(pg)
            log(f"回帖结果: {reply_msg}")
            log("开始签到...")
            signed, sign_msg = do_signin(pg)
            flag, _, detail = sign_msg.partition("|")
            # 论坛要求「今日先回帖才能签到」，签到结果可反证回帖是否生效
            if reply_ok and flag == "success":
                reply_msg += "；签到成功已反证回帖生效"
            elif reply_ok and flag == "fail":
                reply_msg += "；签到失败，回帖可能未成功（需检查）"
            elif reply_ok and flag == "already":
                reply_msg += "；今日已签到（回帖已由论坛前置校验保证）"
            try:
                ctx.storage_state(path=str(STATE))
            except Exception:
                pass
            if signed:
                final_status = "success" if flag == "success" else "already"
                final_result = f"{detail}；回帖：{reply_msg}"
            else:
                final_status = "failed"
                final_result = f"{detail}；回帖：{reply_msg}"
            emit(final_status, final_result, reply=reply_msg)
            # 邮件推送（可选）：主题统一以「2048」开头，未配置则自动跳过
            subject_map = {"success": "签到成功", "already": "今日已签到", "failed": "签到失败"}
            mail_subject = f"2048 {subject_map.get(final_status, final_status)} {TODAY}"
            mail_body = (f"2048 论坛签到状态推送\n\n时间：{datetime.now():%Y-%m-%d %H:%M:%S}\n"
                         f"状态：{final_status}\n详情：{detail}\n回帖：{reply_msg}\n")
            log("邮件通知：" + notify(mail_subject, mail_body))
            browser.close()
        except Exception as e:
            emit("failed", f"运行异常: {type(e).__name__}: {e}")
            browser.close()
            sys.exit(1)


if __name__ == "__main__":
    main()
