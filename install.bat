@echo off
chcp 65001 >nul
title 2048 签到工具 - 安装依赖

echo ============================================
echo   2048 论坛自动签到工具 - 依赖安装
echo   使用 Tencent Hunyuan Hy 制作
echo ============================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.9+：https://www.python.org/downloads/
    echo        安装时务必勾选 "Add Python to PATH"
    pause
    exit /b 1
)

echo [1/3] 安装 Python 依赖...
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [错误] 依赖安装失败，可尝试换镜像：
    echo        python -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
    pause
    exit /b 1
)

echo [2/3] 安装 Playwright 浏览器内核...
python -m playwright install chromium

echo [3/3] 完成！
echo.
echo 下一步：双击 setup.bat，输入账号密码完成一次登录；之后每天运行 checkin.bat 签到。
pause
