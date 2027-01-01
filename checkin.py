#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2048 论坛（人人为我论坛）自动签到 - Windows 稳定版
1. 签到前置回帖 1 条：仅在赚米专区(fid=287)最新未回普通主题中回帖
   （全历史 tid 去重，一贴只回一次；固定文案「感谢分享，膜拜大神」，
   勾选『回帖仅楼主可见』）。
2. 签到页 hack.php?H_name=qiandao 选心情、自动过腾讯云滑块、提交签到。
3. 登录态失效时，若本机有 account.json 自动尝试账号密码重新登录。
4. 输出 CHECKIN_RESULT:{json} 供邮件推送使用（可选）。

用法：python checkin.py
"""
import json
import random
import re
import sys
import time
from datetime import date, datetime

from playwright.sync_api import sync_playwright

from hjd_common import (
    BASE, INN, SIGN, STATE, STATUS_FILE, DAILY_REPLY_FILE, ALL_REPLIED_FILE,
    SHOT, UA, REPLY_CONTENT, EMOTIONS, launch_kwargs, dismiss_overlays,
)
from captcha import solve_iframe_slider
from notify import notify

TODAY = date.today().isoformat()
REPLY_LIMIT = 1

_ERR_KEYWORDS = [
    "验证码错误", "验证码不正确", "发帖失败", "发表失败", "重复发帖",
    "灌水", "请先登录", "不允许发表", "内容太短", "操作失败",
    "用户组权限", "锁定", "不允许回复",
]


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def _subject_for(status):
    return {
        "success": f"2048 签到成功 {TODAY}",
        "already": f"2048 今日已签到 {TODAY}",
        "failed": f"2048 签到失败 {TODAY}",
    }.get(status, f"2048 签到状态 {TODAY}")


def _today_fail_count():
    if not STATUS_FILE.exists():
        return 0
    try:
        prev = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        if prev.get("date") == TODAY:
            return int(prev.get("fail_count", 0) or 0)
    except Exception:
        pass
    return 0


def _already_notified_today(status):
    """成功/已完成当天只通知一次；失败每次都通知（首跑 + 补跑各一封）。"""
    if status == "failed" or not STATUS_FILE.exists():
        return False
    try:
        prev = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return False
    if prev.get("date") != TODAY or not prev.get("_mailed"):
        return False
    prev_status = prev.get("status")
    if status in ("success", "already") and prev_status in ("success", "already"):
        return True
    return prev_status == status


def emit(status, result, **extra):
    fail_count = _today_fail_count() + 1 if status == "failed" else 0
    data = {"status": status, "result": result,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "date": TODAY, "fail_count": fail_count}
    data.update(extra)
    if not _already_notified_today(status):
        note = ""
        if status == "failed":
            note = ("\n\n这是今天第 %d 次失败。" % fail_count +
                    ("将在 2 小时后自动补跑一次。" if fail_count == 1
                     else "今日两次自动尝试均失败，本任务今天不再重试，请排查。"))
        mailed = notify(_subject_for(status),
                        f"2048 论坛签到状态推送\n\n签到时间：{data['time']}\n状态：{status}\n"
                        f"详情：{result}\n回帖：{extra.get('reply', '见详情')}{note}")
        data["_mailed"] = mailed
        log(f"邮件推送: {mailed}")
    else:
        data["_mailed"] = "当天同状态已发过，跳过"
    STATUS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("CHECKIN_RESULT:" + json.dumps({k: v for k, v in data.items() if k != "_mailed"},
                                         ensure_ascii=False), flush=True)


def is_logged(pg):
    try:
        return "退出" in pg.locator("div.header_up_sign").first.inner_text(timeout=4000)
    except Exception:
        return False


def safe_goto(pg, url, tries=3):
    """带重试的跳转：post.php 等页面可能有残留导航，首次 goto 会被 ERR_ABORTED 打断。"""
    for i in range(tries):
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=40000)
            return True
        except Exception as e:
            log(f"  跳转失败({i+1}/{tries}): {type(e).__name__}: {str(e)[:80]}")
            pg.wait_for_timeout(800)
    return False


def _load_replied_tids():
    if not DAILY_REPLY_FILE.exists():
        return set()
    try:
        data = json.loads(DAILY_REPLY_FILE.read_text(encoding="utf-8"))
        if data.get("date") != TODAY:
            return set()
        return {int(x) for x in data.get("tids", [])}
    except Exception:
        return set()


def _save_replied_tid(tid):
    tids = _load_replied_tids()
    tids.add(int(tid))
    DAILY_REPLY_FILE.write_text(
        json.dumps({"date": TODAY, "tids": sorted(tids)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _load_all_replied_tids():
    if not ALL_REPLIED_FILE.exists():
        return set()
    try:
        data = json.loads(ALL_REPLIED_FILE.read_text(encoding="utf-8"))
        return {int(x) for x in data.get("tids", [])}
    except Exception:
        return set()


def _save_all_replied_tid(tid, board, content):
    history = []
    if ALL_REPLIED_FILE.exists():
        try:
            history = json.loads(ALL_REPLIED_FILE.read_text(encoding="utf-8")).get("history", [])
        except Exception:
            history = []
    tids = _load_all_replied_tids()
    tids.add(int(tid))
    history.append({"date": TODAY, "tid": int(tid), "board": board, "content": content})
    ALL_REPLIED_FILE.write_text(
        json.dumps({"tids": sorted(tids), "history": history}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _latest_reply_candidates(pg, limit=15):
    """按赚米专区列表顺序取最新普通主题；靠 headtopic_* 图标排除置顶/公告。"""
    candidates = []
    seen_tids = set()
    for tr in pg.locator("tr").all():
        html = tr.evaluate("e=>e.outerHTML") or ""
        if "headtopic_" in html:
            continue
        tids = re.findall(r"tid=(\d+)", html)
        if not tids:
            continue
        tid = int(tids[0])
        if tid in seen_tids:
            continue
        row_text = tr.inner_text().strip().replace("\n", " ")
        md_match = re.search(r"\[(\d{2})-(\d{2})\]", row_text)
        md = md_match.group(0)[1:-1] if md_match else ""
        title = row_text[:50]
        href = ""
        for a in tr.locator("a[href*='read.php?tid=']").all():
            h = a.get_attribute("href") or ""
            t = (a.inner_text() or "").strip()
            if re.search(rf"tid={tid}(?:&|$)", h) and len(t) >= 4 and "page=" not in h:
                href, title = h, t
                break
        if not href:
            continue
        seen_tids.add(tid)
        candidates.append((href, title, tid, md))
        if len(candidates) >= limit:
            break
    return candidates


def _post_one_reply(pg, tid, content):
    """单帖提交：勾选『仅楼主可见』，且必须回执 + 末页正文双确认。"""
    url = BASE + f"read.php?tid={tid}"
    try:
        if not safe_goto(pg, url):
            return False, "打开失败"
        if not is_logged(pg):
            return False, "登录态失效"
        dismiss_overlays(pg)
        ta = pg.locator("textarea#textarea")
        cb = pg.locator("#go_lastpage")
        btn = pg.locator("input.btn.fpbtn")
        if not ta.count() or not cb.count() or not btn.count():
            return False, "表单元素缺失"
        ta.fill(content)
        cb.check(timeout=5000)
        if not cb.is_checked():
            return False, "仅楼主可见未勾选"
        btn.click(timeout=10000)
        try:
            pg.wait_for_load_state("domcontentloaded", timeout=20000)
        except Exception:
            pass
        time.sleep(1)
        page_text = pg.locator("body").inner_text()
        if "用户组权限" in page_text:
            return False, "用户组权限拦截"
        if "发帖完毕" not in page_text:
            hit = [k for k in _ERR_KEYWORDS if k in page_text]
            return False, ("拒绝:" + ",".join(hit)) if hit else "无明确回执:" + pg.url
        if not safe_goto(pg, BASE + f"read.php?tid={tid}&page=e&a"):
            return False, "回执后末页复核失败"
        if content not in pg.locator("body").inner_text():
            return False, "发帖完毕但末页未见正文"
        return True, "发帖完毕"
    except Exception as e:
        return False, f"异常 {type(e).__name__}: {str(e)[:80]}"


def reply_latest(pg):
    """签到前置回帖 1 条：赚米专区最新未回普通主题，全历史 tid 去重，固定文案。"""
    content = REPLY_CONTENT
    used = _load_all_replied_tids() | _load_replied_tids()
    if not safe_goto(pg, INN):
        return False, "赚米专区打开失败（多次重试仍超时）"
    if not is_logged(pg):
        return False, "未检测到登录态，跳过回帖"
    cands = [r for r in _latest_reply_candidates(pg, 15) if r[2] not in used]
    log(f"赚米专区候选中未回 {len(cands)} 个: {[(x[2], x[1][:18]) for x in cands[:5]]}")
    for href, title, tid, md in cands[:8]:
        ok, detail = _post_one_reply(pg, tid, content)
        if ok:
            _save_replied_tid(tid)
            _save_all_replied_tid(tid, "赚米专区", content)
            log(f"  赚米专区已提交 tid={tid}: {content}")
            return True, f"赚米专区回帖成功 tid={tid}：{content}；仅楼主可见"
        log(f"  赚米专区 tid={tid} 未成功: {detail}")
        time.sleep(random.randint(3, 5))
    return False, "赚米专区无可用回帖主题"


def do_signin(pg):
    """签到：选心情 + 过滑块 + 提交，返回 (是否已签到, 说明)。"""
    if not safe_goto(pg, SIGN):
        return False, "fail|签到页跳转失败（网络或站点拦截）"
    body = pg.locator("body").inner_text()
    if "【今天已签到】" in body:
        return True, "already|今天已签到（无需重复）"
    if not is_logged(pg):
        return False, "fail|签到页未检测到登录态"

    for attempt in range(1, 4):
        log(f"签到尝试 {attempt}/3")
        try:
            emotion = random.choice(EMOTIONS)
            pg.locator(f'div.pc_sign input[name="qdxq"][value="{emotion}"]').check(timeout=5000)
            pg.locator("#submit_bbb").click(timeout=10000)
            if not solve_iframe_slider(pg, shot=SHOT, log=log):
                safe_goto(pg, SIGN)
                continue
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


def _all_done_today():
    """当天已签到且已回至少 1 帖才跳过；只签到但没回帖时继续补前置回帖。"""
    if not STATUS_FILE.exists():
        return False
    try:
        prev = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        signed = prev.get("date") == TODAY and prev.get("status") in ("success", "already")
        return signed and len(_load_replied_tids()) >= REPLY_LIMIT
    except Exception:
        return False


def _ensure_login(pg):
    """登录态失效时，若配置了 account.json 则自动账号密码重新登录。"""
    from hjd_common import ACCOUNT
    if not ACCOUNT.exists():
        return False
    try:
        from login_auto import load_account, submit_and_pass
        acc = load_account()
        if not acc["username"] or not acc["password"]:
            return False
        log("检测到登录态失效，尝试用 account.json 自动重新登录...")
        safe_goto(pg, BASE + "login.php")
        if submit_and_pass(pg, acc):
            return True
    except Exception as e:
        log(f"自动重新登录失败: {type(e).__name__}: {e}")
    return False


def main():
    if not STATE.exists():
        emit("failed", "未找到登录态 state.json，请先运行 setup.bat 输入账号密码登录")
        sys.exit(1)
    if _all_done_today():
        emit("already", "当天已完成签到前置回帖和签到，跳过重复执行",
             reply="当天已完成 1 条前置回帖和签到")
        log("当天回帖和签到均已完成，跳过")
        return
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs(headless=True))
        ctx = browser.new_context(storage_state=str(STATE),
                                  viewport={"width": 1366, "height": 1000}, user_agent=UA)
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.accept())
        try:
            log("签到前置回帖...")
            reply_ok, reply_msg = reply_latest(pg)
            if not is_logged(pg) and _ensure_login(pg):
                log("自动重新登录成功，重试回帖...")
                reply_ok, reply_msg = reply_latest(pg)
            log(f"回帖结果: {reply_msg}")
            log("开始签到...")
            signed, sign_msg = do_signin(pg)
            flag, _, detail = sign_msg.partition("|")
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
            final_status = ("success" if flag == "success" else "already") if signed else "failed"
            final_result = f"{detail}；回帖：{reply_msg}"
            emit(final_status, final_result, reply=reply_msg)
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
