# 2048 论坛自动签到工具（Windows）

人人为我论坛（`hjd2048.com/2048`）每日自动签到：**只需输入一次账号密码**，之后每天双击一下（或设成定时任务）即可自动完成「前置回帖 + 签到」。

> 使用 Hy4 flash 模型制作

## 特点

- **一步登录**：首次运行 `setup.bat` 输入论坛用户名和密码，自动填表、自动过人机验证并保存登录态（`state.json`，Cookie 有效期一年）。登录态失效且本机保存了账号密码时，签到脚本还会自动重新登录。
- **固定回帖**：在「赚米专区」最新未回主题回复固定文案 **`感谢分享，膜拜大神`**，勾选「回帖仅楼主可见」，全历史 tid 去重、一帖只回一次，绝不重复刷帖。
- **自动过滑块**：签到页选随机心情，自动识别腾讯云滑块缺口并模拟拖动；已签到则跳过。
- **静默定时**：附 `run_scheduled.py`，配合 Windows 任务计划程序用 `pythonw.exe` 启动，无黑窗口，日志写入 `checkin_cron.log`。
- **邮件通知（可选）**：纯 SMTP，无需任何平台连接器，主题统一以「2048」开头。
- 当前仅提供 **Windows 版**；若聚友客栈发帖后有人需要 macOS 版，后续再补。

## 三步上手

### 1. 安装环境（只做一次）

安装 Python 3.9+（https://www.python.org/downloads/ ，**务必勾选 “Add Python to PATH”**），然后双击：

`install.bat` —— 自动安装 `playwright / pillow / numpy` 和浏览器内核。

### 2. 输入账号密码登录（只做一次）

双击 `setup.bat`，按提示输入论坛用户名和密码（如设置过安全问题，把 `account.example.json` 复制为 `account.json` 并填 `question` / `answer`）。

脚本会自动填表、尝试过人机验证，成功后保存 `state.json`；最后还会问你要不要**顺便配置邮件通知**（选 y 即进入快速邮件向导，约 20 秒完成并发一封测试信）。

> 若人机验证多次自动过不了，运行 `python login_auto.py --manual`：浏览器会自动打开并**预填好账号密码**，你只需手动点一下「我是人类」/拖一下滑块即可，不用再手打密码。也可以直接运行 `login_once.py` 完全手动登录。

### 3. 每天签到

双击 `checkin.bat` 即可。运行结束会输出一行 `CHECKIN_RESULT:{...}`，状态为 `success` / `already` / `failed`。

## 每天自动运行（Windows 任务计划程序）

不用每天双击：打开「任务计划程序」→ 创建基本任务 → 触发器选「每天」（建议 06:13，失败可再建一个 08:13 补跑）→ 操作选「启动程序」：

- 程序：`C:\...\pythonw.exe`（你的 Python 安装目录下的 `pythonw.exe`）
- 参数：`"本文件夹绝对路径\run_scheduled.py"`
- 起始位置：本文件夹

`run_scheduled.py` 用 `pythonw.exe` 静默运行，不弹控制台窗口，完整输出追加到 `checkin_cron.log`。

## 快速邮件配置（可选，约 20 秒）

不配也能用。要开启，双击 `setup_mail.bat`（或在 `setup.bat` 登录成功后选 y）：

1. 选邮箱服务商（QQ / 163 / Gmail / Outlook / 自定义，自动填好服务器、端口、SSL）
2. 填发件邮箱
3. 填**邮箱授权码**（不是登录密码，QQ 邮箱在「设置 → 账户 → POP3/SMTP 服务」开启后获取）
4. 填收件邮箱（回车=同发件邮箱）

向导会自动生成 `notify_config.json` 并**立即发一封测试邮件**，收到即配置成功。以后主题统一为 `2048 签到成功 <日期>` / `2048 今日已签到 <日期>` / `2048 签到失败 <日期>`；成功/已完成当天只发一次，失败每次都发。

## 隐私与安全（重要）

- 本仓库**不含**任何账号、密码、cookie、邮箱授权码。
- `account.json`（账号密码）、`state.json`（登录态）、`notify_config.json`（邮箱授权码）均已写入 `.gitignore`，**只保存在你自己电脑，切勿上传 GitHub 或发给别人**。
- `account.json` 也可不保存：直接用 `python login_auto.py` 运行时交互输入密码，登录态照样可用一年。

## 常见问题

| 现象 | 处理 |
|---|---|
| 提示未找到 `state.json` | 先双击 `setup.bat` 登录一次 |
| 提示未检测到登录态 | Cookie 过期。删掉 `state.json`，重跑 `setup.bat`；若账号密码已存 `account.json`，签到时会自动重登 |
| 自动人机验证过不了 | 运行 `python login_auto.py --manual`，浏览器预填账号密码后手点一次验证 |
| 滑块多次不过 | 站点滑块会升级，属正常失效；重跑几次或更新 `captcha.py` 识别逻辑 |
| `python` 不是内部命令 | 重装 Python 并勾选 “Add Python to PATH” |
| 依赖安装慢 | `python -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/` |

## 文件结构

| 文件 | 作用 |
|---|---|
| `install.bat` | 一键安装依赖与浏览器内核 |
| `setup.bat` / `login_auto.py` | 输入账号密码一步登录、自动过人机验证、保存 `state.json` |
| `setup_mail.bat` / `setup_mail.py` | 快速邮件配置向导（选服务商 + 填授权码 + 自动发测试信） |
| `login_once.bat` / `login_once.py` | 完全手动登录兜底 |
| `checkin.bat` / `checkin.py` | 每日前置回帖 + 签到主脚本 |
| `captcha.py` | 腾讯云滑块识别与人类化拖动 |
| `hjd_common.py` | 公共配置与固定回帖文案 |
| `run_scheduled.py` | Windows 静默定时入口（无黑窗口） |
| `notify.py` / `notify_config.example.json` | 可选 SMTP 邮件通知模块与模板 |
| `account.example.json` | 账号密码配置模板（复制为 `account.json` 填写） |
| `requirements.txt` | Python 依赖清单 |

## 免责声明

仅供个人学习自用。请遵守目标网站的用户协议和相关规则；作者不对使用本工具产生的任何后果负责。
