# 2048 论坛自动签到工具

人人为我论坛（2048 核基地，`hjd2048.com/2048`）每日自动签到：先在赚米专区最新主题回帖，再去签到页选心情、自动过滑块完成签到。

> 使用 Hy4 flash 模型制作

## 它能做什么

每天运行一次，自动完成两步（这两步是站点的签到前置规则）：

1. **回帖**：在「赚米专区」最新主题下回复一句 `感谢大佬无私分享_<当天日期>`，并勾选「回帖仅楼主可见」保护隐私。日期每天自动变化，避免被判重复灌水。
2. **签到**：打开签到页，随机选一个心情，遇到腾讯云滑块时自动识别缺口并模拟拖动，最后提交签到。已签到则跳过，不重复提交。

脚本最后会输出一行 `CHECKIN_RESULT:{...}` 的 JSON，包含 `status`（`success` / `already` / `failed`）、时间和详情。运行结果也会写入 `last_status.json`。

**邮件通知（可选）**：签到后自动发邮件告诉你成功还是失败，主题统一以「2048」开头（`2048 签到成功 <日期>` / `2048 今日已签到 <日期>` / `2048 签到失败 <日期>`）。无需任何 AI 平台或连接器，填自己的邮箱即可，见下方「邮件通知设置」。

## 重要说明（先看这里）

- **登录态不会、也不能分发**。这个仓库**不含**任何账号、密码、cookie。每个人都必须自己手动登录一次（见下方步骤二），登录态保存在你自己电脑上的 `state.json`。
- **`state.json` 是你的私密登录凭证，绝对不要上传到 GitHub、发给别人或提交到任何地方**。本项目 `.gitignore` 已默认忽略它。
- **这是会失效的脚本**。站点域名、签到机制、滑块都会变。今天能用不代表明天能用，坏了属于正常现象。
- 请合理使用，遵守目标网站规则。

## 一、环境要求

- Python 3.9 及以上（安装时勾选 “Add Python to PATH”）：https://www.python.org/downloads/
- 本机装有 Chrome 或 Edge（推荐）。没有也没关系，脚本会自动用 Playwright 自带浏览器。

## 二、安装（Windows 一键）

下载本仓库全部文件到一个文件夹，双击运行：

1. `install.bat` — 自动安装 Python 依赖和浏览器内核（只需一次）
2. `login_once.bat` — 打开浏览器，**你自己手动登录网站**（用户名、密码、安全问题都要填），脚本检测到登录成功后会自动保存 `state.json`，然后可关闭浏览器
3. `checkin.bat` — 之后每天双击它即可自动回帖 + 签到

> 第 2 步只需做一次。以后登录态失效（脚本提示未登录）时，重新跑一次 `login_once.bat` 即可。

## 三、安装（macOS / Linux / 喜欢命令行）

```bash
# 1. 安装依赖
python -m pip install -r requirements.txt
python -m playwright install chromium

# 2. 手动登录一次（会弹出浏览器）
python login_once.py

# 3. 之后每天签到
python checkin.py
```

## 四、定时自动运行（可选）

不想每天手动双击，可以设成定时任务。

**Windows（任务计划程序）**：创建基本任务，触发器选“每天”，操作选“启动程序”，程序填 `python.exe`，参数填脚本绝对路径 `checkin.py`，起始位置填本文件夹。

**Linux / macOS（crontab）**：`crontab -e` 加入一行（改成你的实际路径）：

```
0 8 * * * cd /path/to/hjd2048-checkin && python checkin.py >> run.log 2>&1
```

## 五、邮件通知设置（可选）

不配也能用，只是没有邮件提醒。要开启：

1. 把 `notify_config.example.json` 复制一份，改名为 `notify_config.json`
2. 用文本编辑器打开，把 `enabled` 改成 `true`，填入你的邮箱信息：

| 字段 | 说明 |
|---|---|
| `host` | SMTP 服务器，如 QQ 邮箱 `smtp.qq.com`、163 `smtp.163.com`、Gmail `smtp.gmail.com` |
| `port` | 一般 `465`（SSL）；Gmail 用 `587` |
| `ssl` | port 为 465 时填 `true`，587 时填 `false` |
| `user` | 发件邮箱地址 |
| `password` | **邮箱授权码，不是登录密码**（QQ 邮箱在设置→账户→POP3/SMTP 服务里开启后获取） |
| `to` | 收件邮箱，可与 `user` 相同 |

3. 保存后再运行 `checkin.py` 就会发信。测试发信：`python notify.py`

> `notify_config.json` 含你的邮箱授权码，是私密信息。已在 `.gitignore` 中忽略，**千万不要上传到 GitHub 或发给别人**。

## 六、常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 提示未找到 `state.json` | 没登录过。先运行 `login_once.py` / `login_once.bat` |
| 提示未检测到登录态 | cookie 过期。重新运行一次登录脚本 |
| 站点 UA 相关、登录后又被登出 | 脚本已固定浏览器 UA，请勿修改 `hjd_common.py` 里的 `UA` |
| 滑块多次不过 | 站点滑块会升级，属正常失效；可重跑几次，仍不行则需更新识别逻辑 |
| POST 页报 `ERR_ABORTED` | 已内置 3 次重试自动处理 |
| `python` 不是内部命令 | 装 Python 时没勾 “Add Python to PATH”，重装并勾选 |

## 七、文件结构

| 文件 | 作用 |
|---|---|
| `hjd_common.py` | 公共配置：站点地址、UA、浏览器自动探测 |
| `login_once.py` | 一次性手动登录，保存 `state.json` |
| `checkin.py` | 自动回帖 + 签到主脚本 |
| `notify.py` | 邮件通知模块（可选，无需连接器） |
| `notify_config.example.json` | 邮箱配置模板，复制为 `notify_config.json` 填写 |
| `requirements.txt` | Python 依赖清单 |
| `install.bat` / `login_once.bat` / `checkin.bat` | Windows 一键脚本 |
| `state.json` | 运行后生成，**你的私密登录态，切勿外传** |
| `notify_config.json` | 运行后生成，**你的邮箱授权码，切勿外传** |
| `last_status.json` | 最近一次运行结果 |

## 免责声明

仅供个人学习与自用。请遵守目标网站的用户协议和相关规则。作者不对使用本工具产生的任何后果负责。
