#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2048 一键签到配置器（Windows 单文件 exe）。

双击运行 → 填论坛账号密码 → 可选填邮箱 → 点「一键完成」：
  自动登录、配置邮件通知、注册 Windows 每日计划任务，并立即跑一次签到验证。
命令行：
  --scheduled   由 Windows 计划任务静默调用，直接执行签到，不弹窗口
"""
import json
import os
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, scrolledtext, ttk

if getattr(sys, "frozen", False) and sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if getattr(sys, "frozen", False) and sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import checkin
import login_auto
from hjd_common import ACCOUNT, HERE, LOG_FILE, MAIL_CONFIG, STATE
from notify import notify

TASKS = [("2048一键签到_每天", "06:13"), ("2048一键签到_补跑", "08:13")]
PRESETS = {
    "QQ 邮箱": ("smtp.qq.com", 465, True),
    "163 邮箱": ("smtp.163.com", 465, True),
    "Gmail": ("smtp.gmail.com", 587, False),
    "Outlook / Hotmail": ("smtp.office365.com", 587, False),
    "自定义 SMTP": ("", 465, True),
}


def task_command():
    """计划任务启动命令：exe 模式直接调自身 --scheduled，无黑窗口。"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --scheduled'
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pyw}" "{HERE / "checkin.py"}"'


def run_schtasks(*args):
    cmd = ["schtasks", *args]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="gbk", errors="replace",
                           creationflags=0x08000000, timeout=30)
        return p.returncode, (p.stdout + p.stderr).strip()
    except Exception as e:
        return -1, f"{type(e).__name__}: {e}"


def register_tasks():
    cmd = task_command()
    results = []
    for name, at in TASKS:
        code, out = run_schtasks("/Create", "/TN", name, "/TR", cmd, "/SC", "DAILY", "/ST", at, "/F")
        results.append(f"定时任务 {name}（每天 {at}）：{'成功' if code == 0 else '失败 ' + out[:120]}")
        if code != 0:
            return False, results
    return True, results


def remove_tasks():
    results = []
    for name, _ in TASKS:
        code, out = run_schtasks("/Delete", "/TN", name, "/F")
        results.append(f"已移除 {name}" if code == 0 else f"{name} 不存在或移除失败")
    return results


def save_account_cfg(username, password, question=0, answer=""):
    acc = {"username": username, "password": password,
           "question": int(question or 0), "answer": answer or "", "cktime": "31536000"}
    ACCOUNT.write_text(json.dumps(acc, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        ACCOUNT.chmod(0o600)
    except Exception:
        pass
    return acc


def save_mail_cfg(provider, user, pwd, to, custom_host="", custom_port=465, custom_ssl=True):
    host, port, ssl = PRESETS.get(provider, ("", 465, True))
    if provider == "自定义 SMTP":
        host, port, ssl = custom_host.strip(), int(custom_port or 465), custom_ssl
    cfg = {"_说明": "本文件含邮箱授权码，属私密凭据，切勿上传或发给别人。",
           "smtp": {"enabled": True, "host": host, "port": port, "ssl": ssl,
                    "user": user, "password": pwd, "to": to or user}}
    MAIL_CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        MAIL_CONFIG.chmod(0o600)
    except Exception:
        pass
    return cfg


def run_scheduled():
    """计划任务静默入口：日志写 checkin_cron.log，不弹任何窗口。"""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(f"\n===== scheduled run {stamp} =====\n")
        f.flush()
        checkin.LOG_CB = lambda line: (f.write(line + "\n"), f.flush())
        try:
            status = checkin.run_checkin()
            f.write(f"EXIT_STATUS={status}\n")
        except Exception as e:
            f.write(f"LAUNCH ERROR: {type(e).__name__}: {e}\n")


class App:
    def __init__(self, root):
        self.root = root
        self.busy = False
        root.title("2048 一键签到配置器")
        root.geometry("660x760")
        root.resizable(False, False)
        self._build_ui()
        self._load_existing()

    def _build_ui(self):
        style = ttk.Style()
        try:
            style.theme_use("vista")
        except Exception:
            pass

        top = tk.Frame(self.root, padx=18, pady=14)
        top.pack(fill="x")
        tk.Label(top, text="2048 论坛自动签到 · 一键配置", font=("Microsoft YaHei UI", 16, "bold")).pack(anchor="w")
        tk.Label(top, text="填一次账号密码，自动登录 + 配置邮件 + 注册每日定时任务；之后全自动运行。",
                 font=("Microsoft YaHei UI", 9), fg="#555").pack(anchor="w", pady=(4, 0))

        # 论坛账号
        f1 = ttk.LabelFrame(self.root, text=" 1. 论坛账号密码 ", padding=12)
        f1.pack(fill="x", padx=18, pady=6)
        row = ttk.Frame(f1)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="用户名", width=10).pack(side="left")
        self.user_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.user_var, width=42).pack(side="left")

        row = ttk.Frame(f1)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="密码", width=10).pack(side="left")
        self.pwd_var = tk.StringVar()
        self.pwd_entry = ttk.Entry(row, textvariable=self.pwd_var, show="*", width=42)
        self.pwd_entry.pack(side="left")
        self.show_var = tk.BooleanVar()
        ttk.Checkbutton(row, text="显示", variable=self.show_var, command=self._toggle_pwd).pack(side="left", padx=6)

        adv = ttk.Frame(f1)
        adv.pack(fill="x", pady=(4, 0))
        self.adv_var = tk.BooleanVar()
        ttk.Checkbutton(adv, text="如设置过登录安全问题，点此展开", variable=self.adv_var,
                        command=self._toggle_adv).pack(side="left")
        self.adv_row = ttk.Frame(f1)
        ttk.Label(self.adv_row, text="问题序号", width=10).pack(side="left")
        self.q_var = tk.StringVar(value="0")
        ttk.Combobox(self.adv_row, textvariable=self.q_var, width=6,
                     values=["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"],
                     state="normal").pack(side="left")
        ttk.Label(self.adv_row, text="答案").pack(side="left", padx=(10, 4))
        self.answer_var = tk.StringVar()
        ttk.Entry(self.adv_row, textvariable=self.answer_var, width=24).pack(side="left")
        self.adv_row.pack_forget()

        # 邮件通知
        f2 = ttk.LabelFrame(self.root, text=" 2. 邮件通知（可选，不填也能用） ", padding=12)
        f2.pack(fill="x", padx=18, pady=6)
        self.mail_on = tk.BooleanVar()
        ttk.Checkbutton(f2, text="开启签到结果邮件提醒（推荐，失败能及时知道）",
                        variable=self.mail_on, command=self._toggle_mail).pack(anchor="w", pady=(0, 6))
        self.mail_box = ttk.Frame(f2)
        self.mail_box.pack(fill="x")

        r = ttk.Frame(self.mail_box)
        r.pack(fill="x", pady=2)
        ttk.Label(r, text="服务商", width=10).pack(side="left")
        self.provider = tk.StringVar(value="QQ 邮箱")
        ttk.Combobox(r, textvariable=self.provider, width=32,
                     values=list(PRESETS.keys()), state="readonly").pack(side="left")

        r = ttk.Frame(self.mail_box)
        r.pack(fill="x", pady=2)
        ttk.Label(r, text="发件邮箱", width=10).pack(side="left")
        self.mail_user = tk.StringVar()
        ttk.Entry(r, textvariable=self.mail_user, width=42).pack(side="left")

        r = ttk.Frame(self.mail_box)
        r.pack(fill="x", pady=2)
        ttk.Label(r, text="邮箱授权码", width=10).pack(side="left")
        self.mail_pwd = tk.StringVar()
        ttk.Entry(r, textvariable=self.mail_pwd, show="*", width=42).pack(side="left")

        r = ttk.Frame(self.mail_box)
        r.pack(fill="x", pady=2)
        ttk.Label(r, text="收件邮箱", width=10).pack(side="left")
        self.mail_to = tk.StringVar()
        ttk.Entry(r, textvariable=self.mail_to, width=42).pack(side="left")
        tk.Label(self.mail_box, text="提示：QQ/163 邮箱需在网页版开启 SMTP 服务后获取「授权码」，不是登录密码。",
                 font=("Microsoft YaHei UI", 8), fg="#777").pack(anchor="w", pady=(3, 0))
        self._toggle_mail()

        # 主按钮
        bar = ttk.Frame(self.root, padding=(18, 8))
        bar.pack(fill="x")
        self.main_btn = tk.Button(bar, text="一键完成配置并立即签到", command=lambda: self._start("setup"),
                                  font=("Microsoft YaHei UI", 11, "bold"), bg="#1677ff", fg="white",
                                  activebackground="#0e5fd8", activeforeground="white",
                                  relief="flat", height=2, cursor="hand2")
        self.main_btn.pack(fill="x")

        tools = ttk.Frame(self.root, padding=(18, 0))
        tools.pack(fill="x")
        ttk.Button(tools, text="仅测试登录", command=lambda: self._start("login")).pack(side="left", padx=(0, 6))
        ttk.Button(tools, text="测试邮件", command=lambda: self._start("mail")).pack(side="left", padx=6)
        ttk.Button(tools, text="立即签到一次", command=lambda: self._start("checkin")).pack(side="left", padx=6)
        ttk.Button(tools, text="卸载定时任务", command=self._uninstall).pack(side="left", padx=6)

        # 日志
        lf = ttk.LabelFrame(self.root, text=" 运行日志 ", padding=6)
        lf.pack(fill="both", expand=True, padx=18, pady=(10, 12))
        self.log_text = scrolledtext.ScrolledText(lf, height=12, font=("Consolas", 9), state="disabled")
        self.log_text.pack(fill="both", expand=True)

        self.status = tk.StringVar(value="就绪：填写账号密码后点上方蓝色按钮")
        tk.Label(self.root, textvariable=self.status, anchor="w", padx=18, pady=6,
                 font=("Microsoft YaHei UI", 9), fg="#1677ff").pack(fill="x")

    def _toggle_pwd(self):
        self.pwd_entry.config(show="" if self.show_var.get() else "*")

    def _toggle_adv(self):
        self.adv_row.pack(fill="x", pady=(4, 0)) if self.adv_var.get() else self.adv_row.pack_forget()

    def _toggle_mail(self):
        state = "normal" if self.mail_on.get() else "disabled"
        for row in self.mail_box.winfo_children():
            for c in row.winfo_children():
                try:
                    c.configure(state=state)
                except Exception:
                    pass
        for c in self.mail_box.winfo_children():
            if isinstance(c, tk.Label):
                c.configure(state=state)

    def _load_existing(self):
        if ACCOUNT.exists():
            try:
                a = json.loads(ACCOUNT.read_text(encoding="utf-8"))
                self.user_var.set(a.get("username", ""))
                self.pwd_var.set(a.get("password", ""))
                if a.get("question"):
                    self.adv_var.set(True)
                    self.q_var.set(str(a.get("question", 0)))
                    self.answer_var.set(a.get("answer", ""))
                    self._toggle_adv()
            except Exception:
                pass
        if MAIL_CONFIG.exists():
            try:
                s = json.loads(MAIL_CONFIG.read_text(encoding="utf-8")).get("smtp", {})
                self.mail_on.set(bool(s.get("enabled")))
                self.mail_user.set(s.get("user", ""))
                self.mail_pwd.set(s.get("password", ""))
                self.mail_to.set(s.get("to", ""))
                host = s.get("host", "")
                self.provider.set(next((k for k, v in PRESETS.items() if v[0] == host), "QQ 邮箱"))
                self._toggle_mail()
            except Exception:
                pass

    def log(self, line):
        def append():
            self.log_text.config(state="normal")
            self.log_text.insert("end", str(line) + "\n")
            self.log_text.see("end")
            self.log_text.config(state="disabled")
        self.root.after(0, append)

    def _set_busy(self, busy):
        self.busy = busy
        try:
            self.main_btn.config(state="disabled" if busy else "normal",
                                 text="正在执行，请稍候..." if busy else "一键完成配置并立即签到")
        except Exception:
            pass

    def _start(self, mode):
        if self.busy:
            return
        self._set_busy(True)
        threading.Thread(target=self._worker, args=(mode,), daemon=True).start()

    def _uninstall(self):
        if not messagebox.askyesno("确认", "确定卸载已注册的每日定时任务吗？\n（不会删除账号和登录态）"):
            return
        for line in remove_tasks():
            self.log("[任务] " + line)
        self.status.set("定时任务已卸载")

    def _collect(self, require_account=True):
        user, pwd = self.user_var.get().strip(), self.pwd_var.get().strip()
        if require_account and (not user or not pwd):
            raise ValueError("请先填写论坛用户名和密码")
        acc = {"username": user, "password": pwd,
               "question": int(self.q_var.get() or 0) if self.adv_var.get() else 0,
               "answer": self.answer_var.get().strip() if self.adv_var.get() else "",
               "cktime": "31536000"}
        mail = None
        if self.mail_on.get():
            mu, mp = self.mail_user.get().strip(), self.mail_pwd.get().strip()
            if not mu or not mp:
                raise ValueError("已勾选邮件通知，请填写发件邮箱和邮箱授权码")
            mail = (self.provider.get(), mu, mp, self.mail_to.get().strip() or mu)
        return acc, mail

    def _worker(self, mode):
        try:
            acc, mail = self._collect(require_account=(mode in ("setup", "login")))
            if mode in ("setup", "login"):
                ACCOUNT.write_text(json.dumps(acc, ensure_ascii=False, indent=2), encoding="utf-8")
                try:
                    ACCOUNT.chmod(0o600)
                except Exception:
                    pass
                self.log("[配置] 账号密码已保存到本机 account.json")
                ok = login_auto.do_login(acc, manual=False, log_cb=self.log)
                if not ok:
                    self.log("[提示] 自动验证未通过，正在打开浏览器（已预填账号密码），请手动点一次验证...")
                    ok = login_auto.do_login(acc, manual=True, log_cb=self.log)
                if not ok:
                    self.status.set("登录未完成，请按窗口提示手动通过验证后重试")
                    messagebox.showwarning("登录未完成", "自动与手动验证均未成功。\n请检查账号密码后重试。")
                    return
            if mode in ("setup", "mail"):
                if not mail:
                    if mode == "mail":
                        raise ValueError("请先勾选「开启签到结果邮件提醒」并填写邮箱信息")
                    self.log("[邮件] 未启用邮件通知，已跳过")
                else:
                    save_mail_cfg(*mail)
                    self.log("[配置] 邮件设置已保存到本机 notify_config.json")
                    r = notify("2048 通知通道测试",
                               "收到这封邮件，说明 2048 签到工具的邮件提醒已经配置成功。")
                    self.log("[邮件] " + str(r))
            if mode == "setup":
                ok, lines = register_tasks()
                for ln in lines:
                    self.log("[任务] " + ln)
                if not ok:
                    messagebox.showwarning("定时任务注册失败", "登录已完成，但计划任务注册失败。\n请查看日志中的 schtasks 返回信息。")
                self.log("[签到] 立即执行一次签到验证...")
                checkin.LOG_CB = self.log
                status = checkin.run_checkin()
                self.log(f"[完成] 首次验证状态：{status}")
                msg = ("配置全部完成！\n\n已注册每天 06:13、08:13 的定时任务，之后无需再打开本程序。\n"
                       f"首次签到结果：{status}\n账号信息与登录态只保存在本文件夹，切勿外传。")
                self.status.set("配置完成！每天 06:13 / 08:13 自动签到")
                messagebox.showinfo("一键配置完成", msg)
            elif mode == "login":
                self.status.set("登录成功，登录态已保存")
                messagebox.showinfo("登录成功", "登录态已保存到本机 state.json。\n接下来点「一键完成配置并立即签到」即可。")
            elif mode == "mail":
                self.status.set("邮件配置已保存并测试")
                messagebox.showinfo("邮件配置", "配置已保存，测试结果见运行日志。")
            elif mode == "checkin":
                checkin.LOG_CB = self.log
                status = checkin.run_checkin()
                self.status.set(f"签到完成：{status}")
                messagebox.showinfo("签到完成", f"本次结果：{status}\n详情见运行日志。")
        except Exception as e:
            self.log(f"[错误] {type(e).__name__}: {e}")
            self.status.set("出错：" + str(e))
            if mode == "setup":
                messagebox.showerror("配置失败", str(e))
        finally:
            self._set_busy(False)


def main():
    try:
        if "--scheduled" in sys.argv:
            run_scheduled()
            return
        root = tk.Tk()
        App(root)
        root.mainloop()
    except Exception:
        import traceback
        (HERE / "crash.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise


if __name__ == "__main__":
    main()
