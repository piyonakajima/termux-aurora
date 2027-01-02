<p align="center">
  <a name="top"></a><a href="../README.md">English</a> &nbsp;·&nbsp; <a href="README.ja.md">日本語</a> &nbsp;·&nbsp; <strong>简体中文</strong>
</p>

<p align="center">
  <img src="aurora.svg" width="100%" alt="Termux Aurora">
</p>

<p align="center">
  <strong>在 Android 上运行 Debian 桌面，布局随 Galaxy Fold 的内外屏切换。</strong><br>
  在桌面上打开项目，回到 Termux，输入 <code>aurora shell</code> 就能接着写代码。
</p>

<p align="center">
  <a href="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml"><img src="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml/badge.svg?branch=main" alt="桌面测试"></a>
  <a href="#快速上手"><img src="https://img.shields.io/badge/Android-No_root-167353?logo=android&amp;logoColor=white" alt="无需 Android root 权限"></a>
  <a href="#工作原理"><img src="https://img.shields.io/badge/Debian-13-A81D46?logo=debian&amp;logoColor=white" alt="Debian 13"></a>
</p>

<p align="center">
  <a href="#快速上手">安装</a> ·
  <a href="#桌面操作">桌面</a> ·
  <a href="#开发工具">AI 开发</a> ·
  <a href="#常见问题">排查问题</a> ·
  <a href="#更新">更新</a>
</p>

<p align="center">
  <a href="search.png"><img src="search.png" width="72%" alt="在宽屏桌面上搜索终端"></a>
  <a href="cover-search.png"><img src="cover-search.png" width="23.44%" alt="在狭窄的外屏上搜索终端"></a>
  <br>
  <sub>截图来自 <a href="https://github.com/piyonakajima/termux-aurora/actions/runs/52468865454">X11 虚拟显示器</a>，分辨率分别为 1440 × 960 和 420 × 860。点按图片可查看原图。</sub>
</p>

在搜索框里输入 `terminal` 后合上手机。切到外屏时，程序坞会缩小，顶部菜单会收起一部分，刚输入的文字还在。Aurora 根据 Termux:X11 的窗口大小调整布局，普通手机和平板也能用。

在同一台设备上，桌面和命令行共用一个 Debian 13 主目录。菜单和文件夹名默认为日文，时区默认为东京。Galaxy Fold 真机上的完整流程仍在测试中。

## 快速上手

在 Android 上安装 [Termux](https://github.com/termux/termux-app#installation) 和 [Termux:X11](https://github.com/termux/termux-x11/releases/tag/nightly)。X11 请选择 [termux-x11-default-release.apk](https://github.com/termux/termux-x11/releases/download/nightly/termux-x11-default-release.apk)。Aurora 的安装脚本会在 Termux 里装好配套软件包。

预留几 GB 的存储空间，连上 Wi-Fi，首次安装时将整段命令粘贴到 **Termux** 里运行。已经装过的话，直接看[更新步骤](#更新)。

```bash
pkg update && pkg install -y git &&
cd "$HOME" &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora &&
bash install.sh && aurora
```

让 Termux 保持在前台，等到出现 `[4/4]`。如果画面没有自动切换，手动打开 Termux:X11。点按放大镜，输入 `terminal` 并按 <kbd>Enter</kbd>，就能打开 Debian 终端。

退出前先保存文件，再点左上角的山形图标，选择「ログアウト」（注销）。下次在 Termux 里运行 `aurora` 即可。

> [!TIP]
> 只用命令行的话，可以跳过 X11 的 APK，把最后一行改成 `bash install.sh && aurora shell`。安装脚本仍会下载桌面软件包。

## 从 Termux 启动

| 命令 | 用途 |
| --- | --- |
| [`aurora`](#桌面操作) | 打开桌面，内置 Firefox ESR、Thunar 和 Mousepad |
| [`aurora shell`](#本地网页服务器) | 直接进入 Debian 命令行，无需启动 X11 |
| [`aurora dev`](#开发工具) | 在安全模式下选择项目和开发工具 |
| [`aurora auto`](#codex-任务队列) | 让 Codex 按顺序生成修改草稿，无需打开桌面 |
| [`aurora cluster`](#本机-gpu-测试) | 测试本机 GPU 性能，对比单机和多机耗时 |
| [`aurora llm`](#本地-qwen-对话) | 在本机与 Qwen 离线对话 |
| [`aurora draw`](#离线生成图片) | 用 Aurora Draw 离线绘制插画 |
| [`aurora world`](world.md#简体中文) | 离线 AI 地牢和桌面住民 |

<details>
<summary>查看全部 18 个启动选项，包括 Firefox 兼容模式和电视投屏</summary>

在 Termux 里运行这条命令，输入编号选择功能。输入 0 退出菜单。

```bash
cd "$HOME/termux-aurora" && bash start.sh
```

| 编号 | 菜单功能 | 在仓库目录中直接执行 |
| --- | --- | --- |
| 1 | 普通桌面 | `aurora` |
| 2 | 安全模式 | `aurora --safe --dpi 144` |
| 3 | 开发环境 | `aurora dev` |
| 4 | 在 Firefox 中打开 YouTube | `aurora youtube` |
| 5 | Debian 命令行 | `aurora shell` |
| 6 | 环境诊断 | `aurora doctor` |
| 7 | 离线帮助 | `aurora help` |
| 8 | 投屏设置 | `aurora cast` |
| 9 | 网络连接测试 | `aurora net` |
| 10 | Firefox 文字渲染测试 | `aurora net --firefox` |
| 11 | 用 Firefox 专用版 PRoot 启动桌面 | `bash firefox.sh --desktop` |
| 12 | 同上，同时打开 YouTube | `bash firefox.sh` |
| 13 | 通过 Android 版 Chrome 登录 Codex | `bash start.sh dev phone` |
| 14 | Codex 任务队列 | `aurora auto` |
| 15 | [GPU 测试和集群管理](#本机-gpu-测试) | `aurora cluster` |
| 16 | [本地 Qwen 对话](#本地-qwen-对话) | `aurora llm` |
| 17 | [Aurora Draw（生成图片）](#离线生成图片) | `aurora draw` |
| 18 | [AI 世界](world.md#简体中文) | `aurora world` |

选择 2、3、4、11 或 12 时，等到出现 `[4/4]` 再手动切换到 Termux:X11。使用 11 或 12 前，先查看 [Firefox 故障排查](#常见问题)。

</details>

## 桌面操作

<p align="center">
  <a href="desktop.png"><img src="desktop.png" width="48%" alt="宽屏桌面上的 Thunar 文件管理器、左侧窗口切换栏和底部程序坞"></a>
  <a href="controls.png"><img src="controls.png" width="48%" alt="控制中心里的壁纸、程序坞和窗口切换栏设置"></a>
</p>

在 Termux:X11 中打开 **Preferences → Output → Display resolution mode**，选择 `native`。在普通桌面上，点按顶部的应用名称就能平铺两个窗口。打开右上角的控制中心，启用「ステージ」（窗口切换栏），就能从左侧切换窗口。屏幕变窄时，切换栏会自动隐藏。

| | 操作 | 快捷键 |
| :---: | --- | --- |
| <img src="../desktop/icons/search.svg" width="28" alt="搜索"> | 点按九宫格，输入 `finder` 或 `terminal` | <kbd>Super</kbd> + <kbd>Space</kbd> |
| <img src="../desktop/icons/files.svg" width="28" alt="文件"> | 用 Thunar 浏览 Debian 主目录 | <kbd>Super</kbd> + <kbd>E</kbd> |
| <img src="../desktop/icons/terminal.svg" width="28" alt="终端"> | 打开终端窗口 | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>T</kbd> |
| <img src="../desktop/icons/youtube.svg" width="28" alt="YouTube"> | 用独立的 Firefox 配置打开 YouTube | 搜索 `youtube` |
| <img src="../desktop/icons/piyoband.svg" width="28" alt="Piyo Band Player"> | 用 [Piyo Band Player](#piyo-band-player) 播放 MIDI 文件 | 搜索 `midi` |

含 Super 键的快捷键适用于普通桌面。如果 Android 拦截了 Super 键，可以按 <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Space</kbd> 打开搜索。在 Termux:X11 里，用 Android 的返回手势调出或收起屏幕键盘。

<details>
<summary>Firefox、视频和实时网速</summary>

[![Firefox ESR 中的 Aurora 起始页](browser.png)](browser.png)

点按指南针打开 Firefox ESR。红色播放按钮会打开 YouTube 官网，登录状态和浏览记录单独保存。要从 Termux 直接打开 YouTube，先注销桌面，再运行 `aurora youtube`。看文章时，也可以从安全模式菜单里打开轻量浏览器 Links2。它无法播放 YouTube 视频。

顶栏的 ↓ 和 ↑ 分别表示整个 Termux 的下载和上传速率，其他标签页下载软件包也会计入。点按数字可查看过去 60 秒的下载峰值。比如 `↓2.50M` 表示下载速率为 2.5 Mbps。

[Firefox 设置（英文）](README.en.md#firefox-performance-and-network-activity) · [YouTube 兼容模式（英文）](README.en.md#watch-youtube-inside-aurora) · [电视投屏（英文）](README.en.md#mirror-the-entire-screen)

</details>

## Piyo Band Player

<a href="piyo-player.png"><img src="piyo-player.png" width="720" alt="在 Aurora 桌面播放 MIDI，Dock 中 YouTube 右侧为播放器图标"></a>

点击 Dock 上 YouTube 右侧的黄色波形图标。把 `.mid` 或 `.midi` 文件拖到播放器，或点 **Open MIDI** 选择文件，即可开始播放。窄屏下也可以点底部的 **Open**。

要从 Android 导入歌曲，在另一个 Termux 标签页运行 `aurora midi`，输入下载目录中歌曲的编号，然后在播放器里打开 `~/ミュージック` 中的副本。首次访问共享存储时请先运行 `termux-setup-storage`。

安装 Aurora 或运行 `bash install.sh --desktop-only` 更新时，会从 [Piyo Band](https://github.com/piyonakajima/piyoguitar/tree/2c23202d6cc84f3d59c9394f460ae12c8fc7ec92/downloads) 下载对应 ARM64 或 x86_64 的播放器和 VST3 音源 0.3.0。校验 SHA-256 后即可离线播放。运行 `aurora midi check` 可重试下载并检查音源和界面。

## 本地网页服务器

试试在命令行里启动服务，再从桌面修改网页。新开一个 Termux 标签页，运行 `aurora shell` 后，将下面的命令粘贴到 **Debian 终端** 里执行。

```bash
mkdir -p "$HOME/Projects" &&
demo=$(mktemp -d "$HOME/Projects/aurora.XXXXXX") &&
printf '%s\n' '<h1>Hello from Aurora</h1>' > "$demo/index.html" &&
printf '%s\n' "$demo/index.html" &&
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$demo"
```

用 Firefox 或 Android 浏览器打开 [127.0.0.1:8080](http://127.0.0.1:8080/)。按照终端里显示的路径，在桌面上用 Mousepad 打开 `index.html` 文件。改一下标题并保存，再刷新网页看看。回到终端，按 <kbd>Ctrl</kbd> + <kbd>C</kbd> 停止服务，输入 `exit` 退出。

这个示例只允许本机访问。想在闲置手机上运行，先把项目复制过去，再在那台手机上启动。Aurora 不会自动在设备间同步文件，也不会把服务发布到家庭局域网。

## 开发工具

Aurora 自带 Git、Bash、ripgrep 和 tmux。Codex 和 Claude Code 可以按需安装。要安装 Codex，先注销桌面，关闭所有 Debian 终端。如果后台有任务队列在运行，用 `aurora auto stop` 停止它。然后在 Termux 里运行这条命令。

```bash
aurora dev install codex && aurora dev
```

想同时安装两个工具，把前半段的 `aurora dev install codex` 换成 `aurora dev install` 即可。

看到 `[4/4]` 后打开 Termux:X11，点「ログイン」（登录），通过 Firefox 登录 Codex。如果 Firefox 太慢，关闭登录窗口，在另一个 Termux 标签页运行 `aurora dev phone`。在 Android 版 Chrome 中授权后，回到 Aurora Dev 点「再確認」（重新检查）。Claude Code 需要单独登录。

以后用 `aurora dev` 启动即可。如果桌面已经打开，点山形图标，选择「AI 開発」（AI 开发）。在 Debian 的 `~/Projects` 下选择项目。「Codex × 2」会打开两个 tmux 标签页，一个用来写代码，另一个只读，用来审查改动。「Codex ＋ Claude」会为两个工具各开一个标签页。两种布局都带有 Bash 标签页。你可以分别给每个工具下指令。如果两个工具要同时改代码，建议各用一份工作副本。

<details>
<summary>项目选择器、tmux 和 Codex 无法启动 Shell 时的处理方法</summary>

<p align="center">
  <a href="dev.png"><img src="dev.png" width="42%" alt="Aurora Dev 项目选择器"></a>
  <a href="dev-tmux.png"><img src="dev-tmux.png" width="42%" alt="tmux 会话中并排的两个终端窗格"></a>
</p>

无需登录就能运行 `aurora dev verify codex`。如果沙箱检查失败，但 `codex files` 检查通过，试试 `aurora dev files`。这个模式会禁用 Shell，Codex 仍能读取 `~/Projects/AuroraFiles` 下的文件并起草修改。输入 `/exit` 退出后，逐项查看差异，只对想保存的改动输入 `y`。[开发工具指南（英文）](README.en.md#coding-tools)

</details>

## Codex 任务队列

在 Termux 里运行 `aurora auto` 就能给 Codex 安排任务，无需启动 X11。在菜单中输入 10 检查登录状态和剩余额度。如果还没安装 Codex，先选 12 安装，再选 11 登录。登录后，输入 0 关闭菜单。先确认后台处理已停止，队列为空，再试着提交一个任务。

> [!IMPORTANT]
> 执行任务会消耗 ChatGPT 额度，也可能将所选项目中的文本发送给 Codex。请勿在项目目录中存放密钥等敏感信息。队列会生成修改草稿，并检查 Python 和 JSON 语法。你需要自己审核差异、保存改动、运行测试并推送到 GitHub。

```bash
aurora auto check &&
aurora auto add AuroraFiles '请写一个简短的 Python 脚本 clock.py，输出当前时间。' &&
aurora auto once &&
aurora auto review
```

选择任务编号，查看差异，只对想保留的修改输入 `y`。用 `aurora auto start` 启动后台处理，`aurora auto status` 查看状态，`aurora auto stop` 停止处理。熄屏后，Android 可能会终止 Termux 进程。

<details>
<summary>什么时候会消耗额度？</summary>

后台进程启动时会立即检查队列，空闲时每 5 分钟检查一次。没有任务就不会调用模型。如果任一时段的额度使用率达到 90%，或 Aurora 无法确认剩余额度，就不会开始新任务。已经开始的任务仍可能消耗额度。用 `aurora auto retry` 重新提交搁置的任务，再启动后台进程。

[队列命令（英文）](README.en.md#headless-codex-queue) · [Termux:Boot、Hermes 和 Telegram（日文）](auto.md)

</details>

## 本地 Qwen 对话

退出 Aurora，关闭 Debian 终端，然后在 64 位 Termux 中运行以下命令，更新并打开聊天窗口。首次运行 `aurora llm setup` 时，Termux 会补装缺少的 `python` 和 `llama-cpp`，下载并校验 [Qwen3.5-2B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/blob/802854bfd388ed92748de119df31327962811548/Qwen3.5-2B-Q4_K_M.gguf)（约 1.28 GB），然后测试一次回复。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only &&
aurora llm setup && aurora llm
```

以后运行 `aurora llm` 或选择启动菜单第 16 项「ローカルAI（Qwen）」即可。模型只在本机离线运行，不保存聊天记录。用 `aurora llm chat` 在终端对话，输入 `/clear` 重置对话，`/exit` 退出。未安装 Debian 时，可在仓库目录中依次运行 `bash start.sh llm setup` 和 `bash start.sh llm chat`。

运行 `aurora llm status` 校验模型的 SHA-256，运行 `aurora llm bench` 测量默认 CPU 模式下的生成速度（token/秒）。如需试用实验性的 GPU 推理，先运行 `pkg install llama-cpp-backend-vulkan`，再运行 `aurora llm bench --gpu` 或 `aurora llm chat --gpu`。

## Aurora World

**[Aurora World](world.md#简体中文)** — 在本机探索地牢，并将冒险记忆交给桌面住民 Mika。共用现有 Qwen 模型。

## 离线生成图片

Aurora Draw 是可选的本地插画工具。输入 `mountain lake at sunrise`，就能画出日出时分的山间湖泊。首次设置完成后，手机离线也能生成图片。

[模型说明、使用须知、GPU 安装和速度对比](draw.md#简体中文)（首次下载约 1.76 GB）

运行 `aurora draw` 或选择启动菜单第 17 项。可选择 256 × 256 快速预览或 512 × 512 标准图，均为 4 步。运行 `aurora draw setup --fast` 可添加仅需 1 至 2 步的「高速 512」模式，速度更快，但细节会减少。支持 Vulkan 的手机还可以安装 GPU 版本，在相同条件下与 CPU 比较速度。图片自动以 PNG 格式保存到 Termux 的 `~/Pictures/Aurora/`。点击「Auroraにも保存」即可另存一份到 Debian。

运行 `aurora draw status` 可重新校验模型。没有安装 Debian 时，在仓库目录中依次运行 `bash start.sh draw setup` 和 `bash start.sh draw generate "mountain lake at sunrise"`。

## 本机 GPU 测试

连续运算 30 秒后，手机的 GPU 还能保持最初的速度吗？运行 `aurora cluster`，或在桌面上搜索 `gpu`。保持屏幕常亮，点「30秒テスト」对比开始和结束时的速度。只想快速看一下平均速度，可以选「5秒テスト」。

克隆仓库后，无需安装桌面就能在 Termux 中运行 5 秒测试。如果还没有 Python，先运行 `pkg install python`。

```bash
cd "$HOME/termux-aurora" && bash start.sh cluster bench
```

每台设备都需要支持 OpenGL ES 3.1 或以上版本的 GPU。5 秒和 30 秒测试在本机离线执行单精度（FP32）矩阵乘法并校验结果。测得的数值不能代表 AI 推理速度。安装 Aurora 后，可用 `aurora cluster history` 查看最近 4 次成功的记录。[如何解读结果（英文）](README.en.md#local-gpu-benchmark)

### 对比单机和多机耗时

将主机和工作节点连到同一个私人 Wi-Fi 网络。工作节点无需安装 Debian，首次使用时在节点的 Termux 中运行以下命令。

```bash
cd "$HOME" && pkg install git python openssl-tool &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora && bash start.sh cluster worker
```

在主机上退出 Aurora，关闭所有 Debian 终端，然后在 Termux 中更新。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only && aurora cluster
```

在主机上选择「分散比較」→「端末追加」，输入工作节点的 IP 地址，点「接続する」。请在 60 秒内将主机显示的 8 位验证码输入节点的 Termux，然后按回车。保持节点运行，在主机上点「比較開始」。节点只接受内置的 GPU 计算任务，按 Ctrl+C 可停止运行。

Aurora 先用主机单独计算，再由主机和工作节点共同完成相同数量的矩阵乘法。计时包含任务分配、网络等待和结果校验，不含 TLS 连接和预先测速。加速比低于 1 倍表示单机更快。

在 Termux 中可用 `aurora cluster pair IP` 添加节点，`aurora cluster nodes` 查看列表，`aurora cluster remove N` 移除编号为 N 的节点，`aurora cluster compare` 开始对比。[详细步骤（英文）](README.en.md#compare-phones)

## 常见问题

从 Termux 左边缘向右滑，点 **New session** 新开一个标签页，保留原来的会话，在新标签页里运行 `aurora doctor`。重启前请先保存文件。

| 现象 | 先试试这个方法 |
| --- | --- |
| 提示 `aurora: command not found` | 进入 `~/termux-aurora` 目录，运行 `bash start.sh doctor` 或 `bash start.sh help install`。 |
| 卡在 `[3/4]` 或黑屏只剩一个 × | 回到 Termux 看是否已到 `[4/4]`。下次用 `aurora --safe --dpi 144` 启动。 |
| 展开手机后只显示半屏 | 点山形图标，选择「画面に合わせる」（适应屏幕）。检查 X11 的分辨率模式是否为 `native`。 |
| Firefox 标签页崩溃 | 用 `aurora net` 检查网络连接，再用 `aurora net --firefox` 测试本地文字渲染。 |
| Codex 无法启动 | 先运行 `aurora dev doctor`，再运行 `aurora dev verify codex`。 |

<details>
<summary>两项 Firefox 渲染测试都显示 FONT 时怎么办？</summary>

如果设备是 ARM64 架构，且 Termux 的 PRoot 版本为 5.1.107.80，先注销桌面，再从[启动菜单](#从-termux-启动)中选择 11 或 12。首次运行会单独编译 PRoot 5.1.107.96，保留原来的系统版本。选项 12 还会打开 YouTube。确认能正常打开后，注销桌面、关闭所有 Debian 终端并停止后台队列，再运行下面的命令保存设置。此设置对整个桌面生效。

```bash
cd "$HOME/termux-aurora" && bash firefox.sh --enable && aurora
```

只想临时切回系统版 PRoot，可以用 `aurora --stock` 启动。如果启用 Firefox 新的加速设置后出现崩溃，试试 `AURORA_FIREFOX_SPEED=0 aurora`。[详细排查步骤（英文）](README.en.md#watch-youtube-inside-aurora)

</details>

<details>
<summary>显示设置和离线帮助</summary>

| 下次启动时运行 | 效果 |
| --- | --- |
| `aurora --lite` | 关闭半透明效果和程序坞图标放大效果 |
| `aurora --dpi 144` | 放大文字和图标，DPI 可选范围为 90 至 192 |
| `aurora --hidpi` | 将 X11 的分辨率和缩放过滤方式设为 `native` 和 `nearest`，注销后仍保留 |
| `aurora --manual` | 出现 `[4/4]` 后手动切换到 X11 |
| `aurora --legacy --lite` | 如果到 `[4/4]` 仍然黑屏，尝试另一种绘制方式 |
| `aurora --bgra` | 修正红蓝两色互换的问题 |

用 `aurora help` 查看离线帮助。也可以按症状运行 `aurora help black`、`aurora help fold`、`aurora help browser`、`aurora help audio` 或 `aurora help cast`。[显示选项（英文）](README.en.md#display-options)

</details>

## 更新

如果后台队列正在运行，先用 `aurora auto stop` 停止它。保存文件，注销桌面，关闭所有 Debian 终端。完整更新之前建议先[备份数据（英文）](README.en.md#back-up-and-update)，然后在 Termux 里运行下面的命令。

```bash
cd "$HOME/termux-aurora" && git pull --ff-only && bash install.sh
```

只更新桌面、本地 Qwen 对话、图片生成、GPU 测试和 Firefox 设置，在命令末尾加上 `--desktop-only`。只更新开发环境和任务队列，加上 `--dev-only`。两种方式都会跳过软件包升级。如果 Aurora 提示需要完整安装，直接运行上面的原始命令。

## 工作原理

[安装脚本](../install.sh) 通过 [proot-distro](https://github.com/termux/proot-distro) 创建名为 `aurora` 的 Debian 13 环境，并将[启动脚本](../bin/aurora) 安装到 `$PREFIX/bin/aurora`。桌面用 [Python 和 GTK 3](../desktop/shell.py) 绘制程序坞和菜单栏，由 Xfwm 管理窗口。安全模式使用 Tk 和 Openbox。

`aurora root` 用于在 Debian 内管理软件包，不会获取 Android 的 root 权限。默认情况下，Aurora 不挂载 Termux 主目录或 Android 共享存储。PRoot 无法保证安全隔离，请只运行你信任的代码。

## 参与开发

如果你在真机上试过 Aurora，欢迎[提交 Issue](https://github.com/piyonakajima/termux-aurora/issues/new)。请附上设备型号、Android 版本、X11 分辨率、启动命令和启动时最后显示的步骤。分享日志和截图之前，记得隐去个人信息和登录链接。

想改桌面外观，可以从[程序坞](../desktop/model.py)、[主题](../desktop/theme/build.py)或[壁纸](../desktop/coast.svg)入手。在 Linux 下进入仓库根目录，运行启动脚本的测试。

```bash
bash tests/start.sh && bash tests/host.sh
```

[英文指南](README.en.md) · [日文指南](guide.md) · [桌面测试](../.github/workflows/desktop.yml) · [返回顶部](#top)
