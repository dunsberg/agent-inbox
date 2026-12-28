# Agent通知（Agent Inbox）

[English](README.md) · **[简体中文](README.zh-CN.md)** · [Deutsch](README.de.md)

[下载 Windows x64 版](https://github.com/dunsberg/agent-inbox/releases/latest/download/AgentInbox.exe) · [界面截图](#界面截图) · [MITNC-1.0](LICENSE)

<a href="docs/screenshots/zh-CN-expanded.png"><img align="right" width="32%" src="docs/screenshots/zh-CN-expanded.png" alt="简体中文展开面板，显示五个应用的回复和三条未读消息"></a>

Agent Inbox 在一个 Windows 桌面面板中集中显示 **GPT（Codex 桌面版）、Antigravity、Claude Code、ZCode、Kimi 桌面版、Hermes Agent 和 Grok Bot** 已完成的回复。

**展开面板**后，每个应用的最新回复排在最上方。未读消息会闪动，不会抢占键盘焦点。点击一条消息即可尝试打开原对话。

**折叠面板**后，只显示放大的图标。小圆点和闪动表示有未读消息，悬停可查看名称和未读数。点击顶栏的箭头即可切换视图。

<a href="docs/screenshots/zh-CN-compact.png"><img width="58%" src="docs/screenshots/zh-CN-compact.png" alt="简体中文折叠栏，GPT、Claude Code 和 Kimi 各有一条未读消息"></a>

[对比简体中文、英文和德语的两种视图](#界面截图)

## 在 Windows 上运行

1. [下载 AgentInbox.exe](https://github.com/dunsberg/agent-inbox/releases/latest/download/AgentInbox.exe)，放在准备长期使用的文件夹中。这个独立文件已包含 Python、界面组件、七种提示音和对话跳转工具，已在 Windows 11 x64 上测试。
2. 如果旧版仍在运行，请先从系统托盘退出。双击新版 EXE 即可启动，已有设置和已读记录会保留。
3. 首次启动默认使用英文。点击 **⋯ → Notification settings**，在 **Language** 中选择 **简体中文**，然后点击 **保存**。也可右键点击托盘图标打开设置。升级后保留已保存的语言。

<br clear="right">

### 切换语言

在 **⋯ → 提醒设置 → 语言** 中选择 **简体中文**、**English** 或 **Deutsch**。设置窗口会预览所选语言。点击 **保存** 后，展开面板、折叠栏和托盘菜单立即生效，重启后仍保留选择。点击 **取消** 可保留原设置。对话标题和回复始终保留原文。

### 界面截图

上排是折叠栏，下排是展开面板。三种语言的示例都使用模拟对话，展示相同的三条未读消息。点击任一截图可查看原图。

| 简体中文 | English | Deutsch |
| :---: | :---: | :---: |
| [![简体中文折叠栏](docs/screenshots/zh-CN-compact.png)](docs/screenshots/zh-CN-compact.png) | [![英文折叠栏](docs/screenshots/en-compact.png)](docs/screenshots/en-compact.png) | [![德文折叠栏](docs/screenshots/de-compact.png)](docs/screenshots/de-compact.png) |
| [![简体中文展开面板](docs/screenshots/zh-CN-expanded.png)](docs/screenshots/zh-CN-expanded.png) | [![英文展开面板](docs/screenshots/en-expanded.png)](docs/screenshots/en-expanded.png) | [![德文展开面板](docs/screenshots/de-expanded.png)](docs/screenshots/de-expanded.png) |

### 验证下载文件

当前 EXE 尚未添加数字签名，Windows 可能提示发布者未知。在 PowerShell 中运行 `Get-FileHash .\AgentInbox.exe`，将结果与发布页提供的 SHA-256 校验文件进行比较。

### GPT 选择题

Codex 弹出选择框时，GPT 分组会显示带有 **请选择** 的通知和问题摘要。它与普通回复共用颜色、未读数和提示音。点击通知即可标为已读并打开原对话，具体选项仍需在 Codex 中选择。任务完成后，最终回复会单独提醒。

程序只从正在进行的本地 Codex 会话文件中识别结构化提问，忽略普通进度消息。开启已读同步后，程序通过 Windows UI 自动化检查前台 Codex 窗口中是否有唯一且完全匹配的问题文字，不会代替你选择。如果无法识别，可点击通知标为已读。提交选择或该轮对话结束时也会清除相应未读状态。两次检查之间已关闭的选择框可能不会触发通知。

### 同步已读状态

直接在原应用中查看对话后，本程序会在检测到查看记录时停止相应消息的闪动、更新未读数并保留历史。其他对话的状态独立计算。程序约每 2.5 秒检查一次。如果只想手动标记，请在 **提醒设置** 中取消勾选 **在原应用查看对话后，自动标为已读**。

同步是单向的，本程序不会修改原应用的已读状态。GPT 使用 Codex 的已读回执，Antigravity 使用最后查看时间，Claude 桌面版使用对话获得焦点的时间。如果回复到达时你已停留在该对话中，程序还会核对前台窗口标题。只有标题与本地会话唯一匹配时，才会按此方式自动标为已读。ZCode 和 Kimi 根据对话完成状态和未读标记推断，可能有延迟或误差。在 Claude 对话中发送消息后，此前的回复也会标为已读。纯终端中的 Claude Code 会话只有这一个依据，如果之后没有再发消息，仍需手动点击。缺少查看记录的对话也一样。

### 选择显示的应用

在 **提醒设置** 中勾选要显示的应用，然后点击 **保存**。默认显示全部七个应用。隐藏的应用仍在本地记录历史，但不会响铃或计入未读总数。重新显示后可查看剩余未读消息。即使全部隐藏，也能点击面板上的按钮重新选择。屏幕高度不足时，面板会自动减少每组显示的行数。把鼠标移到对应分组上，滚动滚轮即可浏览历史。如果仍放不下所有分组，可在应用标题上滚动滚轮查看其余分组。

### 提示音和登录启动

| 应用 | 默认提示音 |
| --- | --- |
| GPT | 木鱼双击 |
| Antigravity | 水滴上滑 |
| Claude Code | 三拍拨弦 |
| ZCode | 低音鼓点 |
| Kimi | 玻璃风铃 |
| Hermes | 双音短笛 |
| Grok | 电子脉冲 |

升级后会保留原来的音效选择，包括重复的音效和静音设置。如果想给七个应用分别设置不同的声音，在 **提醒设置** 中点击 **恢复默认音效**，再点击 **保存**。这只会重置七个应用的音效分配。

每个应用都可以从七种提示音中任选一种，也可以选择 **静音**。点击 **试听** 可预听效果。**新回复提示音** 默认开启，**提示音量** 只影响本程序。启动时不会为旧消息补响。每次检查时，每个应用最多响一次，折叠或隐藏到托盘时也能提醒。

**登录 Windows 后自动启动** 默认关闭。开启后，程序会在当前用户登录时启动，并在 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 下添加 `AgentInbox` 项。移动 EXE 后请从新位置打开并重新保存设置。删除程序前请关闭自动启动。

### 从源代码运行（可选）

测试环境为 64 位 Windows 11 和 64 位 CPython 3.14。安装 [Python for Windows](https://www.python.org/downloads/windows/) 时，请一并安装 Python 启动器，或将 Python 加入 PATH。

1. 下载源代码 ZIP 文件并解压到可写目录。
2. 双击 **Start.cmd**。首次运行时会创建本地虚拟环境 `.venv`，并下载 `requirements.txt` 中列出的依赖。请保留完整的目录结构。
3. 保持面板打开，在任一支持的应用中完成一轮对话。程序约每 2.5 秒检查一次本地记录。首次连接时，每个应用会从最近七天的回复中取最新的三条作为已读历史，不足三条则全部显示。

也可以在解压目录中打开 PowerShell，手动运行以下命令。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe -B inbox.pyw
```

### 在 macOS 上从源代码运行（测试版）

测试环境为 Apple 芯片、macOS 26 和 CPython 3.14。其他系统版本和 Intel Mac 尚未测试，目前也没有打包好的应用。安装 [Python for macOS](https://www.python.org/downloads/macos/)，下载源代码 ZIP 文件并解压，在终端中进入解压目录，运行以下命令。

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B inbox.pyw
```

面板的图标在菜单栏，不在程序坞。要停止运行，请在图标菜单中选择 **退出**。关闭终端窗口也会停止运行。如果不想每次打开终端，请在 **提醒设置** 中勾选 **登录后自动启动**，下次登录时生效。

目前有以下不同。

- Codex 和 Claude 桌面版的对话可以直接打开。点击 Antigravity、ZCode、Kimi 和 Hermes 的消息只会切换到对应的应用。
- 已读状态根据各应用保存的记录同步，暂时无法判断最前面的窗口是哪个对话。因此部分回复和 GPT 选择题会保持未读，直到你点击它们，或应用记录了你的查看。
- 提示音如果 10 秒内没有播放完就会跳过，Mac 非常繁忙时可能出现。这时面板会提示检查音频输出设备，即使设备正常。消息本身照常显示。

历史记录和设置保存在 `~/Library/Application Support/AgentInbox`。

## 操作

Agent通知运行时，图标位于 Windows 右下角的系统托盘，不占用任务栏中间的位置。单击图标可唤回面板，右键菜单可打开设置或选择 **退出**。再次双击 EXE 也能唤回面板。

**让图标一直显示。** 点击时钟附近的 **∧**，将三条彩色横线的图标拖到系统托盘的可见区域。如果 Windows 11 没有显示箭头，请在 **设置 → 个性化 → 任务栏 → 其他系统托盘图标** 中开启 **Agent Inbox for Windows**。

| 操作 | 效果 |
| --- | --- |
| 点击一条消息 | 仅将该条标为已读，并尝试打开原对话。 |
| 点击应用图标或分组标题 | 将整组标为已读，打开最新未读消息对应的对话。没有未读消息时打开最近一条。 |
| 悬停、滚动或右键点击 | 查看较长的摘要、浏览分组历史或复制对话标题。 |
| 拖动顶栏，点击图钉或箭头 | 移动、置顶或折叠面板。 |
| 点击 × | 隐藏到系统托盘并继续监听。要停止监听，请在托盘菜单中选择 **退出**。 |

## 支持范围与限制

程序读取本地应用记录，无需 API 密钥或 Windows 通知历史记录权限。七个来源独立运行。找不到应用或本地数据格式不兼容时，对应分组可能显示 **读取异常**。

| 来源 | 何时提醒 | 如何打开对话 |
| --- | --- | --- |
| GPT | Codex 在进行中的对话里提出选项，或完成一轮回复 | 通过已注册的 Codex 链接打开对话。暂不支持 ChatGPT Classic 和浏览器聊天。 |
| Antigravity | 主对话回到空闲状态，最终回复已建立索引 | 通过 PowerShell 和 Windows UI 自动化点击侧栏中对应的链接。请保持侧栏展开。本程序关闭期间，同一对话的多条回复可能合并成一条。 |
| Claude Code | 项目记录中出现带 `end_turn` 的助手文本 | 桌面会话通过 Claude 链接打开。纯终端会话可右键复制恢复命令，在原项目目录中运行。 |
| ZCode | 本地 CLI 数据库中出现已完成的交互式桌面会话回复 | 打开 ZCode，尝试按唯一标题选择侧栏中的对话。 |
| Kimi | Kimi 桌面版本地索引中的 Kimi Code 主助手完成一轮回复 | 打开 Kimi，尝试按唯一标题选择侧栏中的对话。暂不支持浏览器聊天和独立的 Kimi CLI。 |
| Hermes | 本地桌面会话的最终回复。有查看时间记录时自动同步已读。 | 通过 `hermes://open/` 和会话编号打开对话。 |
| Grok | Grok Bot 桌面版中 bot 发来的新消息，标题是 bot 的名字，旁边显示它的头像。同一次检查内的多条消息只显示最新一条。在 Grok 里静音或隐藏的 bot 不会提醒。只读取 Grok Bot 当前登录的账号。切换账号后，之前的消息仍保留在历史中。已读状态按 bot 的最后查看时间同步。 | 通过 `grokbot://app/v1/agent` 打开对应的 bot。不包含 Grok 命令行、grok.com 网页和 Cursor 编辑器。目前只在 macOS 上测试过。 |

应用图标保存在 %LOCALAPPDATA%\AgentInbox\icons。替换同名文件（GPT.ico, Antigravity.ico, Claude.ico, ZCode.ico, Kimi.ico, Hermes.ico, Grok.ico）并重启即可更换图标。缺少图标时，程序会尝试从已安装的应用中提取。

如需自定义面板及运行中的商店版 Hermes 窗口和任务栏图标，请将 ICO 文件放在 `%LOCALAPPDATA%\AgentInbox\icons\Hermes.ico` 并重启 Agent通知。此操作不会修改安装包。

使用 ZCode 和 Kimi 时请保持侧栏展开。标题重复或缺失时，Windows UI 自动化工具会跳过选择。应用版本和本地文件格式可能影响读取与跳转。点击通知即标为已读，即使只切换到了应用窗口。跳转失败时可按标题查找对话。本项目由社区独立维护。

## 隐私与卸载

程序读取以下本地位置。

- `~\.codex`
- `~\.gemini\antigravity`
- `~\.claude\projects`
- `%APPDATA%\Claude\claude-code-sessions`
- `%LOCALAPPDATA%\hermes\state.db`
- `%APPDATA%\Grok Bot\sand-client-persistence`
- `%APPDATA%\Grok Bot\roster-avatars`
- `~\.zcode\cli\db`
- `~\.zcode\v2\tasks-index.sqlite`
- `%APPDATA%\kimi-desktop\daimon-share\daimon`
- `%APPDATA%\kimi-desktop\kimi-agent`

对话编号、标题、最多 220 个字符的摘要、时间和已读状态以**明文**保存在 `%LOCALAPPDATA%\AgentInbox\inbox.sqlite`。通常每个应用保留最近 100 条消息及更早的未读消息。有权访问此 Windows 用户配置文件的人也可能看到这些数据。本程序不会上传对话。请勿在公开问题报告中附上数据库、对话记录或含私人信息的截图。

要重置历史，请先退出程序，再仅删除 `inbox.sqlite`。要卸载，请先关闭自动启动并退出，然后删除 EXE 或解压后的源代码目录。本地数据目录中的设置和历史会保留，直到另行删除。

## 代码签名策略

当前 Windows 版本尚未签名。SHA-256 校验值可以验证文件完整性，无法证明发布者身份。[dunsberg](https://github.com/dunsberg) 维护仓库并审核发布版本。[Windows 构建流程](.github/workflows/windows.yml) 在 GitHub 托管的 Windows 运行器上生成可下载的文件，目前不会申请或使用证书。数据处理方式见[隐私与卸载](#隐私与卸载)。

## 开发

运行 `python -B -m unittest -v`，使用模拟数据测试消息读取、已读同步、语言切换和设置保存。在 Windows 上运行 `.\Start.cmd --check` 可检查安装和模块导入，不会打开面板。实际数据库读取和对话跳转需要单独手动验证。

要构建 Windows x64 可执行文件，请在全新的 64 位 Python 环境中安装指定版本的依赖。项目已在 CPython 3.14.2 上测试。

```powershell
python -m pip install pyinstaller==6.22.3
python -B build_windows.py
```

输出文件为 `dist\AgentInbox.exe`。详见[第三方声明与依赖源代码](THIRD_PARTY.md)。

本项目采用 [MITNC-1.0](LICENSE)。各依赖保留原有许可证。应用图标在运行时从本机安装的程序中读取。
