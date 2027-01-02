<p align="center">
  <a name="top"></a><strong>English</strong> &nbsp;·&nbsp; <a href="docs/README.ja.md">日本語</a> &nbsp;·&nbsp; <a href="docs/README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <img src="docs/aurora.svg" width="100%" alt="Termux Aurora">
</p>

<p align="center">
  <strong>A Debian desktop for Android, built for the Galaxy Fold.</strong><br>
  Edit in a window. Continue in Termux with <code>aurora shell</code>.
</p>

<p align="center">
  <a href="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml"><img src="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml/badge.svg?branch=main" alt="Desktop checks"></a>
  <a href="#quick-start"><img src="https://img.shields.io/badge/Android-No_root-167353?logo=android&amp;logoColor=white" alt="Android without root"></a>
  <a href="#under-the-hood"><img src="https://img.shields.io/badge/Debian-13-A81D46?logo=debian&amp;logoColor=white" alt="Debian 13"></a>
</p>

<p align="center">
  <a href="#quick-start">Install</a> ·
  <a href="#desktop">Desktop</a> ·
  <a href="#coding-tools">AI tools</a> ·
  <a href="#troubleshooting">Help</a> ·
  <a href="#updates">Update</a>
</p>

<p align="center">
  <a href="docs/search.png"><img src="docs/search.png" width="72%" alt="Search for terminal in the wide layout"></a>
  <a href="docs/cover-search.png"><img src="docs/cover-search.png" width="23.44%" alt="Searching for the terminal on a narrow cover display"></a>
  <br>
  <sub>1440 × 960 and 420 × 860 on a <a href="https://github.com/piyonakajima/termux-aurora/actions/runs/52468865454">virtual X11 display</a>. Tap either image to enlarge.</sub>
</p>

Type `terminal` into search, then fold the phone. The Dock shrinks, the menu bar shortens, and the search text stays put. Aurora follows the size of the Termux:X11 window, so you can also use it on a regular phone or tablet.

The desktop and shell share one Debian 13 home directory on the device. Menus and folder names default to Japanese, and the clock uses Tokyo time. End-to-end testing on a physical Fold is still in progress.

<a name="インストール"></a>

## Quick start

Install [Termux](https://github.com/termux/termux-app#installation) and [Termux:X11](https://github.com/termux/termux-x11/releases/tag/nightly) on Android. For X11, choose [termux-x11-default-release.apk](https://github.com/termux/termux-x11/releases/download/nightly/termux-x11-default-release.apk). The installer handles its companion package inside Termux.

Allow several GB of free space. Connect to Wi-Fi and paste this into **Termux** once. Already installed? [Update your copy](#updates).

```bash
pkg update && pkg install -y git &&
cd "$HOME" &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora &&
bash install.sh && aurora
```

Keep Termux in the foreground until you see `[4/4]`. If the screen doesn't switch, open Termux:X11 yourself. Tap the magnifying glass, type `terminal` and press <kbd>Enter</kbd> to open a Debian terminal.

Save your work and choose **ログアウト** (Log out) from the mountain menu at the top left. Next time, just run `aurora` in Termux.

> [!TIP]
> Only need the command line? Skip the X11 APK and use `bash install.sh && aurora shell` as the last line. The installer still downloads the desktop packages.

<a name="起動メニュー"></a>

## Launch from Termux

| Command | What opens |
| --- | --- |
| [`aurora`](#desktop) | Desktop with Firefox ESR, Thunar and Mousepad |
| [`aurora shell`](#local-web-server) | Debian shell without X11 |
| [`aurora dev`](#coding-tools) | Project picker and coding tools in safe mode |
| [`aurora auto`](#codex-queue) | A queue for Codex drafts, no desktop required |
| [`aurora cluster`](#local-gpu-benchmark) | GPU tests and [multi-phone comparisons](#compare-phones) |
| [`aurora llm`](#local-qwen-chat) | Offline Qwen chat on this phone |
| [`aurora draw`](#offline-image-generation) | Offline illustration with Aurora Draw |
| [`aurora world`](docs/world.md#english) | Offline AI dungeon and desktop resident |

<details>
<summary>All 18 launch options, including Firefox recovery and TV mirroring</summary>

Run this in Termux and enter a number. Enter 0 to quit.

```bash
cd "$HOME/termux-aurora" && bash start.sh
```

| # | Menu item | Equivalent command in the checkout |
| --- | --- | --- |
| 1 | Desktop | `aurora` |
| 2 | Safe mode | `aurora --safe --dpi 144` |
| 3 | Developer desktop | `aurora dev` |
| 4 | YouTube in Firefox | `aurora youtube` |
| 5 | Debian shell | `aurora shell` |
| 6 | Diagnostics | `aurora doctor` |
| 7 | Offline help | `aurora help` |
| 8 | Screen mirroring settings | `aurora cast` |
| 9 | Network check | `aurora net` |
| 10 | Firefox rendering check | `aurora net --firefox` |
| 11 | Desktop with private PRoot | `bash firefox.sh --desktop` |
| 12 | Same, with YouTube | `bash firefox.sh` |
| 13 | Codex sign-in via Android Chrome | `bash start.sh dev phone` |
| 14 | Codex queue | `aurora auto` |
| 15 | [GPU tests and cluster management](#local-gpu-benchmark) | `aurora cluster` |
| 16 | [Local Qwen chat](#local-qwen-chat) | `aurora llm` |
| 17 | [Aurora Draw (image generation)](#offline-image-generation) | `aurora draw` |
| 18 | [AI World](docs/world.md#english) | `aurora world` |

For 2, 3, 4, 11 and 12, switch to Termux:X11 yourself after `[4/4]`. See [Firefox recovery](#troubleshooting) before using 11 or 12.

</details>

<a name="操作"></a>

## Desktop

<p align="center">
  <a href="docs/desktop.png"><img src="docs/desktop.png" width="48%" alt="Wide layout with Thunar, the Stage window switcher and the Dock"></a>
  <a href="docs/controls.png"><img src="docs/controls.png" width="48%" alt="Control Center with wallpaper, Dock and Stage switches"></a>
</p>

In Termux:X11, set **Preferences → Output → Display resolution mode** to `native`. On the regular desktop, tap the app name at the top to tile two windows. Open Control Center at the top right and turn on **ステージ** (Stage) to switch windows from the left edge. Stage hides when space gets tight.

| | Try it | Shortcut |
| :---: | --- | --- |
| <img src="desktop/icons/search.svg" width="28" alt="Search"> | Tap the grid and type `finder` or `terminal` | <kbd>Super</kbd> + <kbd>Space</kbd> |
| <img src="desktop/icons/files.svg" width="28" alt="Files"> | Browse your Debian home in Thunar | <kbd>Super</kbd> + <kbd>E</kbd> |
| <img src="desktop/icons/terminal.svg" width="28" alt="Terminal"> | Open a terminal in a window | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>T</kbd> |
| <img src="desktop/icons/youtube.svg" width="28" alt="YouTube"> | Open YouTube in a separate Firefox profile | Search for `youtube` |
| <img src="desktop/icons/piyoband.svg" width="28" alt="Piyo Band Player"> | Play MIDI files with [Piyo Band Player](#piyo-band-player) | Search for `midi` |

Super shortcuts use the regular desktop. If Android intercepts Super, try <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Space</kbd> for search. Use Android’s Back gesture in Termux:X11 to toggle the on-screen keyboard.

<details>
<summary>Firefox, video and the network meter</summary>

[![Aurora Start in Firefox ESR](docs/browser.png)](docs/browser.png)

The compass opens Firefox ESR. The red play button opens the official YouTube site with its own history and sign-in. From Termux, log out of the desktop first and run `aurora youtube`. For text-heavy sites, try Links2 from the safe mode menu. Links2 cannot play YouTube videos.

The top bar shows download ↓ and upload ↑ rates across all of Termux. Tap the meter for the highest download rate in the last 60 seconds. `↓2.50M` means 2.5 Mbps. Another tab downloading packages counts too.

[Firefox settings](docs/README.en.md#firefox-performance-and-network-activity) · [YouTube compatibility](docs/README.en.md#watch-youtube-inside-aurora) · [TV mirroring](docs/README.en.md#mirror-the-entire-screen)

</details>

<a name="自宅サーバー"></a>

## Piyo Band Player

<a href="docs/piyo-player.png"><img src="docs/piyo-player.png" width="720" alt="Piyo Band Player playing a test note on the Aurora desktop"></a>

Tap the yellow waveform next to YouTube. Drop a `.mid` or `.midi` file from Thunar onto the player or choose **Open MIDI**. The player starts playback using Piyo Band VST3 0.3.0. Use the larger **Open** button on narrow screens.

To copy a song from Android, run `aurora midi` in another Termux tab and select its number in Downloads. Run `termux-setup-storage` first if Termux needs permission. Find the copy in `~/ミュージック` inside Aurora. Existing files are preserved.

The installer and `bash install.sh --desktop-only` fetch the matching player and instrument from [Piyo Band](https://github.com/piyonakajima/piyoguitar/tree/2c23202d6cc84f3d59c9394f460ae12c8fc7ec92/downloads) on ARM64 and x86_64. Aurora checks the SHA-256 digest before use. Once downloaded, playback is offline. Run `aurora midi check` to retry a failed download and test the plug-in and display.

## Local web server

See how the desktop and shell share files. Run `aurora shell` in a new Termux tab, then paste this into the **Debian shell**.

```bash
mkdir -p "$HOME/Projects" &&
demo=$(mktemp -d "$HOME/Projects/aurora.XXXXXX") &&
printf '%s\n' '<h1>Hello from Aurora</h1>' > "$demo/index.html" &&
printf '%s\n' "$demo/index.html" &&
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$demo"
```

Open [127.0.0.1:8080](http://127.0.0.1:8080/) in Firefox or your Android browser. On the desktop, open the printed path in Mousepad, change the heading, save the file and refresh the page. Press <kbd>Ctrl</kbd> + <kbd>C</kbd> in the shell to stop the server, then type `exit`.

Only this device can reach the demo. To run it on a spare phone, copy your project there and start it locally. Aurora doesn't sync devices or publish a service on your home network.

<a name="ai-開発"></a>

## Coding tools

Git, Bash, ripgrep and tmux come with Aurora. Codex and Claude Code are optional. To add Codex, log out of the desktop, close Debian shells and stop any running queue with `aurora auto stop`. Then run this in Termux.

```bash
aurora dev install codex && aurora dev
```

To install both tools, use `aurora dev install` in place of `aurora dev install codex`.

At `[4/4]`, open Termux:X11. Tap **ログイン** to sign in to Codex via Firefox. If Firefox is slow, close the login windows and run `aurora dev phone` in another Termux tab. Approve in Android Chrome, then tap **再確認** in Aurora Dev. Claude Code has its own sign-in.

On later launches, run `aurora dev` or select **AI 開発** in the mountain menu. Choose a project under Debian’s `~/Projects`. **Codex × 2** opens a coding tab and a read-only review tab in tmux. **Codex ＋ Claude** opens a tab for each tool. Both layouts include Bash. Give each tab its own instructions. Use separate working copies for simultaneous edits.

<details>
<summary>Project picker, tmux and devices where the Codex shell fails</summary>

<p align="center">
  <a href="docs/dev.png"><img src="docs/dev.png" width="42%" alt="Aurora Dev project picker"></a>
  <a href="docs/dev-tmux.png"><img src="docs/dev-tmux.png" width="42%" alt="A tmux session with two shell panes"></a>
</p>

Run `aurora dev verify codex` without signing in. If the sandbox check fails but `codex files` passes, use `aurora dev files`. Codex can read files and draft changes in `~/Projects/AuroraFiles` with shell access disabled. After `/exit`, review each diff and type `y` to save it. [More on coding tools](docs/README.en.md#coding-tools)

</details>

<a name="24時間ai自律稼働"></a>

## Codex queue

Run `aurora auto` in Termux to queue drafts with X11 closed. In the menu, 10 checks sign-in and quota. If needed, install Codex with 12 and sign in with 11. Once signed in, choose 0 to close the menu. With the worker stopped and the queue empty, try one task.

> [!IMPORTANT]
> Running a task uses your ChatGPT allowance and can send text from the selected project to Codex. Keep secrets out of the folder. The queue proposes edits and checks Python and JSON syntax. You review the diff, save changes, run tests and push to GitHub yourself.

```bash
aurora auto check &&
aurora auto add AuroraFiles 'Draft a short Python script called clock.py that prints the current time.' &&
aurora auto once &&
aurora auto review
```

Pick the task number, read the diff and type `y` only for edits you want. Use `aurora auto start`, `aurora auto status` and `aurora auto stop` for background work. Android may stop Termux while the screen is off.

<details>
<summary>When does the queue use quota?</summary>

The worker checks for a task on startup and at five-minute intervals while idle. An empty queue makes no model calls. A new task waits if usage reaches 90% in any reported window or Aurora can't verify quota. Work already in progress can still consume credits. Use `aurora auto retry` for a held task, then restart the worker.

[Queue commands](docs/README.en.md#headless-codex-queue) · [Termux:Boot, Hermes and Telegram (Japanese)](docs/auto.md)

</details>

## Local Qwen chat

Log out of Aurora, close Debian shells and run this in 64-bit Termux. After the desktop update, `aurora llm setup` installs `python` and `llama-cpp` if needed, downloads and verifies [Qwen3.5-2B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/blob/802854bfd388ed92748de119df31327962811548/Qwen3.5-2B-Q4_K_M.gguf) (1.28 GB) and tests a reply before the chat window opens.

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only &&
aurora llm setup && aurora llm
```

Next time, run `aurora llm` or choose option 16 (ローカルAI（Qwen）). Chat runs offline on one phone and saves no transcript. For terminal chat, use `aurora llm chat`, `/clear` to reset and `/exit` to quit. Without Debian, run `bash start.sh llm setup` then `bash start.sh llm chat` from the checkout.

Use `aurora llm status` to verify the model’s SHA-256 and `aurora llm bench` to measure generation speed in tokens per second on the CPU (default). To try experimental GPU inference, run `pkg install llama-cpp-backend-vulkan`, then `aurora llm bench --gpu` or `aurora llm chat --gpu`.

## Aurora World

**[Aurora World](docs/world.md#english)** — explore an offline dungeon and meet Mika, a resident who remembers the adventures you explicitly share. Uses your existing Qwen model.

## Offline image generation

Aurora Draw turns a short English prompt into an illustration on your phone. Try `mountain lake at sunrise` for a landscape. Once you set it up, you can draw offline.

[Model details, content advisory, GPU setup and speed test](docs/draw.md#english) (1.76 GB model)

Open Aurora Draw from option 17 or run `aurora draw`. Choose a quick 256 × 256 draft or a 512 × 512 image. Both use four steps. For faster 512 × 512 images with less detail, run `aurora draw setup --fast` to time one or two steps on your phone. On supported phones, you can add Vulkan and compare it with the CPU using the same prompt and seed. Termux saves the PNG to `~/Pictures/Aurora/`. Choose **Auroraにも保存** to save a second copy in Debian.

Run `aurora draw status` to verify the model. Without Debian, run `bash start.sh draw setup` then `bash start.sh draw generate "mountain lake at sunrise"` from the checkout.

<a name="クラスタ管理"></a>

## Local GPU benchmark

How much GPU performance does your phone sustain for 30 seconds? Open `aurora cluster`, or search for `gpu` on the desktop. Keep the screen on and tap **30秒テスト** to compare the first and last intervals. The **5秒テスト** button runs a shorter check.

You can try the five-second test before installing the desktop. Clone the repository and run this in Termux. If Python is missing, run `pkg install python` first.

```bash
cd "$HOME/termux-aurora" && bash start.sh cluster bench
```

Both tests run offline and require hardware OpenGL ES 3.1 or later. They measure FP32 matrix multiplication. AI inference speed depends on the model and runtime. After installation, `aurora cluster history` shows the last four successful runs. [Reading the results](docs/README.en.md#local-gpu-benchmark)

### Compare phones

Connect the phones to the same private Wi-Fi. On each extra phone, run this once in Termux. Workers need no Debian desktop.

```bash
cd "$HOME" && pkg install git python openssl-tool &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora && bash start.sh cluster worker
```

On the main phone, log out of Aurora and close Debian shells before updating in Termux.

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only && aurora cluster
```

Choose **分散比較** → **端末追加** and enter the worker's IP. Tap **接続する**. Type the main phone's eight-digit code in the worker's Termux session. Leave it open and tap **比較開始** on the main phone. Workers accept only fixed GPU jobs. Press Ctrl+C on a worker to stop it.

Aurora runs the same FP32 workload twice, first on the main phone alone, then across all phones. Timings include dispatch, network waits and verification, excluding TLS setup and calibration. A speedup below 1× means the main phone finished faster alone.

In Termux, use `aurora cluster pair IP` to add a worker, `aurora cluster nodes` to list workers, `aurora cluster remove N` to remove slot N and `aurora cluster compare` to run the comparison. [Setup details](docs/README.en.md#compare-phones)

<a name="困ったとき"></a>

## Troubleshooting

Swipe in from the left edge of Termux, tap **New session** and run `aurora doctor` while the first tab stays open. Save your work before restarting.

| Symptom | First thing to try |
| --- | --- |
| `aurora: command not found` | In `~/termux-aurora`, run `bash start.sh doctor` or `bash start.sh help install`. |
| Stuck at `[3/4]` or a black screen with an × | Check Termux for `[4/4]`. Next launch, try `aurora --safe --dpi 144`. |
| Half a screen after unfolding | Mountain menu → **画面に合わせる** (Fit to screen). Check X11 is set to `native`. |
| Firefox tab crashes | Run `aurora net` for connectivity and `aurora net --firefox` for local text rendering. |
| Codex won't start | Run `aurora dev doctor`, then `aurora dev verify codex`. |

<details>
<summary>Firefox recovery when both checks say FONT</summary>

On ARM64 with Termux PRoot 5.1.107.80, log out and select option 11 or 12 in the [launch menu](#launch-from-termux). The first run builds a separate PRoot 5.1.107.96 and keeps the system version. Option 12 also opens YouTube. If that works, log out and close Debian shells and stop any running queue before saving the setting.

```bash
cd "$HOME/termux-aurora" && bash firefox.sh --enable && aurora
```

The saved setting affects the whole desktop. Use `aurora --stock` to return to the system PRoot for one session. If the new Firefox speed settings cause crashes, try `AURORA_FIREFOX_SPEED=0 aurora`. [Detailed recovery steps](docs/README.en.md#watch-youtube-inside-aurora)

</details>

<a name="端末に合わせる"></a>

<details>
<summary>Display tuning and offline help</summary>

| Next launch | Effect |
| --- | --- |
| `aurora --lite` | Skip transparency and Dock magnification |
| `aurora --dpi 144` | Enlarge text and icons. Valid range is 90 to 192. |
| `aurora --hidpi` | Save `native` and `nearest` in X11. These settings persist after logout. |
| `aurora --manual` | Switch to X11 yourself after `[4/4]` |
| `aurora --legacy --lite` | Try a different drawing path for a black screen after `[4/4]` |
| `aurora --bgra` | Correct swapped red and blue channels |

Use `aurora help` offline. For a specific problem, try `aurora help black`, `aurora help fold`, `aurora help browser`, `aurora help audio` or `aurora help cast`. [Display options](docs/README.en.md#display-options)

</details>

<a name="更新"></a>

## Updates

Stop any running queue with `aurora auto stop`. Save your work, log out and close Debian shells. [Back up](docs/README.en.md#back-up-and-update) before a full update. Run the update in Termux.

```bash
cd "$HOME/termux-aurora" && git pull --ff-only && bash install.sh
```

For a smaller update, append `--desktop-only` for the desktop, Qwen chat, image generation, GPU benchmark and Firefox settings or `--dev-only` for Aurora Dev and the queue. Both skip package upgrades. If Aurora asks for a full install, use the command above.

<a name="仕組み"></a>

## Under the hood

[install.sh](install.sh) creates a Debian 13 environment named `aurora` using [proot-distro](https://github.com/termux/proot-distro). The [launcher](bin/aurora) lives at `$PREFIX/bin/aurora`. [Python and GTK 3](desktop/shell.py) draw the Dock and menu bar. Xfwm manages windows. Safe mode uses Tk and Openbox.

`aurora root` manages packages inside Debian. Android stays unrooted. Termux home and shared storage aren't mounted by default. PRoot provides limited isolation. Run only code you trust.

<a name="開発に参加する"></a>

## Contributing

Tried Aurora on a device? [Open an issue](https://github.com/piyonakajima/termux-aurora/issues/new) with the model, Android version, X11 resolution, launch command and last startup step. Redact personal information and login links.

To work on the desktop, start with the [Dock](desktop/model.py), [theme](desktop/theme/build.py) or [wallpaper](desktop/coast.svg). Run the launcher tests from the repository root on Linux.

```bash
bash tests/start.sh && bash tests/host.sh
```

[English guide](docs/README.en.md) · [日本語ガイド](docs/guide.md) · [Desktop checks](.github/workflows/desktop.yml) · [Back to top](#top)
