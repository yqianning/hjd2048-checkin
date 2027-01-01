#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Windows 计划任务静默入口（用 pythonw.exe 启动，无黑窗口）。
调用 checkin.py 并把完整输出追加到 checkin_cron.log，便于事后排查。
"""
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = Path(sys.executable).with_name("python.exe")
LOG = HERE / "checkin_cron.log"


def main():
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"  # 计划任务环境默认 cp936，统一 UTF-8 避免日志乱码
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"\n===== scheduled run {stamp} =====\n")
        f.flush()
        try:
            proc = subprocess.run(
                [str(PY), str(HERE / "checkin.py")],
                cwd=str(HERE),
                env=env,
                stdout=f,
                stderr=subprocess.STDOUT,
                creationflags=0x08000000,  # CREATE_NO_WINDOW：不弹 conhost 窗口
                timeout=600,
            )
            code = proc.returncode
        except subprocess.TimeoutExpired:
            f.write("TIMEOUT: checkin.py 超过 600 秒未完成\n")
            code = -1
        except Exception as e:
            f.write(f"LAUNCH ERROR: {type(e).__name__}: {e}\n")
            code = -2
        f.write(f"EXIT={code}\n")
    sys.exit(code)


if __name__ == "__main__":
    main()
