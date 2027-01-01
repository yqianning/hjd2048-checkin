#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""邮件通知模块：填自己的邮箱授权码即可，纯 SMTP，不依赖任何平台连接器。"""
import json
import smtplib
from email.header import Header
from email.mime.text import MIMEText

from hjd_common import MAIL_CONFIG as CONFIG


def load_config():
    if not CONFIG.exists():
        return None
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return None


def send_email(cfg, subject, body):
    """SMTP 邮件。QQ 邮箱用 smtp.qq.com:465(SSL)，授权码不是登录密码。"""
    c = cfg.get("smtp", {})
    if not c.get("enabled"):
        return None
    try:
        host = c["host"]
        port = int(c.get("port", 465))
        user = c["user"]
        pwd = c["password"]
        to = c.get("to") or user
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = Header(subject, "utf-8")
        msg["From"] = user
        msg["To"] = to
        if c.get("ssl", True):
            server = smtplib.SMTP_SSL(host, port, timeout=20)
        else:
            server = smtplib.SMTP(host, port, timeout=20)
            server.starttls()
        server.login(user, pwd)
        server.sendmail(user, [to], msg.as_string())
        server.quit()
        return f"邮件已发送 → {to}"
    except Exception as e:
        return f"邮件发送失败: {type(e).__name__}: {e}"


def notify(subject, body):
    """按配置发邮件，返回说明。未配置则给出提示。"""
    cfg = load_config()
    if not cfg:
        return "未启用邮件通知"
    r = send_email(cfg, subject, body)
    return r if r else "邮件通知未启用"


if __name__ == "__main__":
    print(notify("2048 通知测试", "这是一条来自 2048 签到工具的测试消息。"))
