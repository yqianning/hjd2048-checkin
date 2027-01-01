#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""腾讯云滑块验证码识别与人类化拖动（仅依赖 pillow + numpy）。"""
import random
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image

from hjd_common import SHOT


def get_slider_frame(pg):
    """查找验证码 iframe（签到页/登录页通用）。"""
    for _ in range(40):
        pg.wait_for_timeout(400)
        fs = [f for f in pg.frames if "captcha" in f.url.lower() or "gtimg" in f.url.lower()]
        if fs:
            return fs[0]
    return None


def detect_blocks(shot):
    """检测滑块拼图块与缺口边界（成对垂直边缘）。"""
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
    """模拟人手拖动：缓出 + 微抖动。"""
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


def solve_iframe_slider(pg, shot=SHOT, log=print):
    """签到页/登录页 iframe 滑块：截图识别边缘并拖动。"""
    tc = get_slider_frame(pg)
    if not tc:
        log("  未捕获滑块 iframe")
        return False
    tc.wait_for_timeout(1800)
    ib = pg.locator("#tcaptcha_iframe_dy").bounding_box()
    if not ib:
        log("  未定位 #tcaptcha_iframe_dy")
        return False
    pg.screenshot(path=str(shot), clip=ib)
    edges = detect_blocks(shot)
    log(f"  滑块边缘: {edges}")
    if len(edges) < 4:
        log("  缺口识别失败")
        return False
    dx = edges[2] - edges[0]
    if dx <= 0 or dx > 320:
        log(f"  位移异常 dx={dx}")
        return False
    slider = tc.locator("[class*=slider]").first
    sb = slider.bounding_box()
    if not sb:
        log("  未定位滑块手柄")
        return False
    human_drag(pg, sb["x"] + sb["width"] / 2, sb["y"] + sb["height"] / 2, dx)
    pg.wait_for_timeout(2500)
    return True


def _bg_url(val):
    m = re.search(r'url\(["\']?(.*?)["\']?\)', val or "")
    return m.group(1) if m else ""


def _captcha_state(pg):
    return pg.evaluate("""() => {
        const p = document.getElementById('tCaptchaDyContent');
        const bg = document.querySelector('.tencent-captcha-dy__verify-bg-img');
        const fg = document.querySelector('.tencent-captcha-dy__fg-item');
        const img = (e) => e ? (getComputedStyle(e).backgroundImage || '') : '';
        const r = p ? p.getBoundingClientRect() : null;
        return {
            panel: !!(p && getComputedStyle(p).visibility === 'visible' && r.width > 0 && r.top > -5000),
            bg: img(bg), fg: img(fg)
        };
    }""")


def _find_gap_np(bg_img, fg_img):
    """纯 numpy 模板匹配找缺口左边缘（显示坐标基准 326）；失败回退暗带检测。"""
    bg = np.asarray(bg_img.convert("RGB")).astype(np.float32)
    if fg_img.mode == "RGBA":
        alpha = np.asarray(fg_img.getchannel("A"))
        ys, xs = np.where(alpha > 200)
        if len(xs) == 0:
            return None
        fg = np.asarray(fg_img.convert("RGB"))[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    else:
        fg = np.asarray(fg_img.convert("RGB"))
    h, w = bg.shape[:2]
    fh, fw = fg.shape[:2]
    if fh > h or fw > w:
        return None
    bg_g = bg.mean(axis=2)
    fg_g = fg.mean(axis=2)
    # 在背景上滑动，取归一化互相关最大处
    best_val, best_x = -1e9, 0
    for x in range(0, w - fw + 1, 2):
        patch = bg_g[:fh, x:x + fw]
        a = patch - patch.mean()
        b = fg_g - fg_g.mean()
        den = np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6
        val = float((a * b).sum() / den)
        if val > best_val:
            best_val, best_x = val, x
    if best_val < 0.35:
        return None
    return best_x * (326.0 / w)


def solve_dynamic_slider(pg, log=print):
    """登录页动态拼图滑块（.tencent-captcha-dy__image-area）。"""
    st = _captcha_state(pg)
    bg_url, fg_url = _bg_url(st["bg"]), _bg_url(st["fg"])
    for _ in range(15):
        st = _captcha_state(pg)
        bg_url, fg_url = _bg_url(st["bg"]), _bg_url(st["fg"])
        if bg_url.startswith("http") and fg_url.startswith("http"):
            break
        time.sleep(0.3)
    if not (bg_url.startswith("http") and fg_url.startswith("http")):
        log("  动态拼图图片 URL 未就绪")
        return False
    from io import BytesIO
    bg_img = Image.open(BytesIO(pg.context.request.get(bg_url).body()))
    fg_img = Image.open(BytesIO(pg.context.request.get(fg_url).body()))
    gap_x = _find_gap_np(bg_img, fg_img)
    if gap_x is None:
        log("  动态拼图缺口识别失败")
        return False
    area = pg.locator(".tencent-captcha-dy__image-area").first.bounding_box()
    fg_el = pg.locator(".tencent-captcha-dy__fg-item").first.bounding_box()
    slider = pg.locator(".tencent-captcha-dy__slider-block").first.bounding_box()
    if not (area and fg_el and slider):
        return False
    fg_start = fg_el["x"] - area["x"]
    dist = gap_x - fg_start
    sx = slider["x"] + slider["width"] * 0.55
    sy = slider["y"] + slider["height"] * 0.5
    log(f"  动态滑块 gap={gap_x:.1f} fg={fg_start:.1f} dist={dist:.1f}")
    human_drag(pg, sx, sy, max(1.0, dist))
    pg.wait_for_timeout(1800)
    return True


def click_robot_check(pg, log=print):
    """点击「我是人类」复选框，触发滑块面板。"""
    cb = pg.locator("#tencent-captcha-dy__robot_checkBox_id")
    if cb.count() and cb.first.is_visible():
        rc = cb.first.evaluate("e => e.getBoundingClientRect().toJSON()")
        px = rc["x"] + rc["width"] / 2 + random.uniform(-3, 3)
        py = rc["y"] + rc["height"] / 2 + random.uniform(-3, 3)
        pg.mouse.move(px - 12, py - 8, steps=4)
        pg.wait_for_timeout(random.randint(80, 160))
        pg.mouse.click(px, py)
        for _ in range(10):
            pg.wait_for_timeout(300)
            if _captcha_state(pg)["panel"] or pg.locator("#tcaptcha_iframe_dy").count():
                return True
    return False
