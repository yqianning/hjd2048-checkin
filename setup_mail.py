#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
快速邮件配置向导：选邮箱服务商 → 填邮箱和授权码 → 自动写 notify_config.json → 立即发测试邮件。
用法：python setup_mail.py  或双击 setup_mail.bat
notify_config.json 含邮箱授权码，已在 .gitignore 中忽略，切勿外传。
"""
import getpass
import json
import sys

from hjd_common import HERE
from notify import notify

CONFIG = HERE / "notify_config.json"

PRESETS = {
    "1": ("QQ 邮箱", "smtp.qq.com", 465, True),
    "2": ("163 邮箱", "smtp.163.com", 465, True),
    "3": ("Gmail", "smtp.gmail.com", 587, False),
    "4": ("Outlook / Hotmail", "smtp.office365.com", 587, False),
}


def log(msg):
    print(msg, flush=True)


def setup_mail():
    log("=" * 50)
    log("  2048 签到工具 - 快速邮件通知配置")
    log("=" * 50)
    log("请选择邮箱服务商（用于接收签到结果）：")
    for k, (name, host, port, ssl) in PRESETS.items():
        log(f"  {k}. {name}  ({host}:{port})")
    log("  5. 自定义 SMTP")
    choice = input("输入序号 [默认 1]：").strip() or "1"
    if choice in PRESETS:
        _, host, port, ssl = PRESETS[choice]
    elif choice == "5":
        host = input("SMTP 服务器：").strip()
        port = int(input("端口 [465]：").strip() or "465")
        ssl = input("是否 SSL (y/n) [y]：").strip().lower() != "n"
    else:
        log("[错误] 无效选择")
        return False

    user = input("发件邮箱地址：").strip()
    pwd = getpass.getpass("邮箱授权码（不是登录密码，输入不显示）：").strip()
    to = input("收件邮箱（回车表示同发件邮箱）：").strip() or user
    if not user or not pwd:
        log("[错误] 邮箱地址或授权码为空")
        return False

    cfg = {
        "_说明": "本文件含邮箱授权码，属私密凭据，切勿上传或发给别人。",
        "smtp": {
            "enabled": True,
            "host": host,
            "port": port,
            "ssl": ssl,
            "user": user,
            "password": pwd,
            "to": to,
        },
    }
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        CONFIG.chmod(0o600)
    except Exception:
        pass
    log(f"[配置] 已保存：{CONFIG.name}")
    log("[测试] 正在发送测试邮件...")
    result = notify("2048 通知通道测试", "这是一条来自 2048 签到工具的测试邮件。\n收到即表示邮件通知配置成功。")
    log("[结果] " + result)
    if "成功" in result or "已发送" in result:
        log("[完成] 以后签到成功/失败都会自动发邮件提醒你。")
        return True
    log("[提示] 配置已保存，但测试发信失败。请检查：QQ/163 邮箱是否已开启 SMTP 服务、授权码是否正确、端口与 SSL 是否匹配。")
    return False


if __name__ == "__main__":
    sys.exit(0 if setup_mail() else 1)
