# Termux Aurora user guide

[English README](../README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

[Quick start](#quick-start) · [Coding tools](#coding-tools) · [Codex queue](#headless-codex-queue) · [Display](#display-options) · [Firefox](#firefox-performance-and-network-activity) · [Backups](#back-up-and-update)

Type `aurora` in Termux to open Debian 13 in Termux:X11. The Dock shrinks as the display narrows. Tap the magnifying glass, type `terminal`, and press Enter to open a Linux shell.

The desktop currently uses Japanese menus, Japanese folder names and Tokyo time. The [desktop screenshots](https://github.com/piyonakajima/termux-aurora/actions/runs/52468865454) and [safe mode menu](https://github.com/piyonakajima/termux-aurora/actions/runs/52468865454) come from a virtual X11 display on Debian. The full startup sequence on Galaxy hardware is still under test.

## Project direction

Aurora uses Galaxy Fold as its reference device for a macOS-inspired desktop. The layout follows the X11 viewport, so a different phone or tablet can use the same Debian environment. Folded or unfolded, the desktop and the command line on one device share projects and tools.

An older Android phone can already run a local web app through `aurora shell` without starting X11. The [loopback example](../README.md#local-web-server) serves only the phone itself. A smaller GUI-free install, authenticated home-network access and managed service recovery are future work. Devices do not sync automatically. Android may suspend background work.

## Quick start

Install [Termux](https://github.com/termux/termux-app#installation) and [Termux:X11](https://github.com/termux/termux-x11/releases/tag/nightly) on Android. Choose `termux-x11-default-release.apk` for the X11 app. Allow several GB of free space for Debian, Firefox ESR, fonts and the desktop tools.

Run these commands in Termux.

```bash
pkg update && pkg install -y git &&
cd "$HOME" &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora &&
bash install.sh && aurora
```

On subsequent launches, run `aurora`. Keep Termux in the foreground until the desktop reports `[4/4]`. Aurora then opens Termux:X11. If startup takes longer than 45 seconds, the session keeps running and you can open Termux:X11 yourself once you see `[4/4]`.

To end a session, save your work and choose **ログアウト** (Log out) from the mountain icon at the top left. Closing the X11 app alone can leave Linux running.

## Startup and troubleshooting

Run `bash start.sh` from the checkout to choose normal, safe, developer, YouTube or shell mode. Options 6 and 7 run diagnostics and offline help. Choose 8 for TV mirroring settings or 9 to test HTTPS from Debian. Option 10 checks Firefox text rendering under the system PRoot. If both checks report `FONT` on ARM64 with PRoot 5.1.107.80, choose 11 to start the desktop with a private PRoot or 12 to open YouTube as well. Option 13 opens Codex sign-in in Android Chrome. Option 14 opens the [Codex queue](#headless-codex-queue) and 15 opens the [local GPU benchmark](#local-gpu-benchmark). Option 16 opens [local Qwen chat](#local-qwen-chat) and 17 opens [Aurora Draw](#offline-image-generation). Option 18 opens [Aurora World](world.md#english), the offline dungeon and desktop resident.

Open a second Termux tab and run `aurora doctor` to see the current screen size, window manager and audio output. For symptoms use `aurora help black`, `fold`, `cast`, `browser`, `audio`, `dev`, `server` or `install`. When the launcher is missing, run `bash start.sh help install` from the checkout.

## Desktop controls

<p align="center">
  <a href="search.png"><img src="search.png" width="72%" alt="Searching for the terminal"></a>
  <a href="compact.png"><img src="compact.png" width="23.44%" alt="Lite mode on a 420 × 860 display"></a>
</p>

| Action | Touch or keyboard |
| --- | --- |
| Find an app | Tap the grid in the Dock, or press <kbd>Super</kbd> + <kbd>Space</kbd> or <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Space</kbd> |
| Switch windows | Tap a running app, or right-click its icon to pick a window |
| Open a terminal | Press <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>T</kbd> |
| Change the wallpaper or Dock size | Tap the switches at the top right |
| Toggle the on-screen keyboard | Use Android's Back gesture in Termux:X11 |

When unfolding the phone or hiding the keyboard expands the X11 viewport, Aurora restores floating windows it had moved or shrunk. Moving or resizing a window yourself cancels its restoration.

## Piyo Band Player

<a href="piyo-player.png"><img src="piyo-player.png" width="720" alt="Piyo Band Player on the Aurora desktop, with the selected key in blue"></a>

Tap the yellow waveform beside YouTube and open a MIDI file, or drag one from Thunar. To bring in a song from Android Downloads, run `aurora midi` in another Termux tab. Choose the track by number, then open the copy in `~/ミュージック`. See [installation and offline playback](../README.md#piyo-band-player).

## Local Qwen chat

Log out of Aurora, close Debian shells and run this in 64-bit Termux. After the desktop update, `aurora llm setup` installs `python` and `llama-cpp` if needed, downloads and verifies [Qwen3.5-2B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/blob/802854bfd388ed92748de119df31327962811548/Qwen3.5-2B-Q4_K_M.gguf) (1.28 GB) and tests a reply before the chat window opens.

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only &&
aurora llm setup && aurora llm
```

Next time, run `aurora llm` or choose option 16 (ローカルAI（Qwen）). Chat runs offline on one phone and saves no transcript. For terminal chat, use `aurora llm chat`, `/clear` to reset and `/exit` to quit. Without Debian, run `bash start.sh llm setup` then `bash start.sh llm chat` from the checkout.

Use `aurora llm status` to verify the model’s SHA-256 and `aurora llm bench` to measure generation speed in tokens per second on the CPU (default). To try experimental GPU inference, run `pkg install llama-cpp-backend-vulkan`, then `aurora llm bench --gpu` or `aurora llm chat --gpu`.

## Offline image generation

Aurora Draw turns a short English prompt into an illustration on your phone. Try `mountain lake at sunrise` for a landscape. Once you set it up, you can draw offline.

[Model details, content advisory, GPU setup and speed test](draw.md#english) (1.76 GB model)

Open Aurora Draw from option 17 or run `aurora draw`. Choose a quick 256 × 256 draft or a 512 × 512 image. Both use four steps. For faster 512 × 512 images with less detail, run `aurora draw setup --fast` to time one or two steps on your phone. On supported phones, you can add Vulkan and compare it with the CPU using the same prompt and seed. Termux saves the PNG to `~/Pictures/Aurora/`. Choose **Auroraにも保存** to save a second copy in Debian.

Run `aurora draw status` to verify the model. Without Debian, run `bash start.sh draw setup` then `bash start.sh draw generate "mountain lake at sunrise"` from the checkout.

## Local GPU benchmark

Run `aurora cluster` (startup option 15), choose **クラスタ管理** in the mountain menu or search for `gpu`. Keep the screen on and tap **5秒テスト** for a quick run or **30秒テスト** to compare the first and last intervals. Both run offline. For multiple devices, choose [分散比較](#compare-phones).

In Termux, `aurora cluster probe` checks the GPU and OpenGL ES version. Run `aurora cluster bench` for 5 seconds or `aurora cluster bench 30` for 30 seconds. Use `aurora cluster history` for the last four successful runs stored on the device. These commands run without the desktop. You can also run `bash start.sh cluster bench` from the checkout before installing Aurora. If Termux lacks Python, run `pkg install python` first.

The test requires hardware OpenGL ES 3.1 or newer and skips software renderers. Effective GFLOPS for 512 × 512 FP32 matrix multiplication include result readback and verification. The highest observed interval does not indicate theoretical peak performance or AI inference speed.

### Compare phones

Use the same private Wi-Fi for the main phone and up to seven workers. Each needs hardware OpenGL ES 3.1 or later. On a new worker, run this in Termux. Debian and Termux:X11 are optional on workers.

```bash
cd "$HOME" && pkg install git python openssl-tool &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora && bash start.sh cluster worker
```

For subsequent runs use `cd ~/termux-aurora && git pull --ff-only && bash start.sh cluster worker`. The worker prints its IP and accepts only the built-in GPU workload. Stop it with Ctrl+C.

On a main phone with Aurora installed, log out, close Debian shells and update in Termux.

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only && aurora cluster
```

1. Choose **分散比較** → **端末追加** on the main phone and enter the worker's IP. Tap **接続する**.
2. Type the eight-digit code from the main phone in the worker's Termux session within 60 seconds. Press Enter. Pairing replaces that worker's previous registration.
3. Keep the workers running and tap **比較開始**. Remove any unavailable workers before starting.

Aurora runs the same number of 512 × 512 FP32 matrix products first on the main phone, then on the main phone and workers together. Each device generates the same inputs locally. Timings include dispatch, network waits and verification. They exclude TLS setup and calibration. Speedup equals solo time divided by group time. For example, 8 seconds solo and 5 seconds together gives 1.6×.

The equivalent Termux commands are `aurora cluster pair IP`, `aurora cluster nodes`, `aurora cluster remove N` and `aurora cluster compare`. Replace IP with the worker address and N with its slot from the list. [Japanese guide](guide.md#分散比較)

## Coding tools

If login is slow, close the sign-in window and Codex Login, leaving Aurora running. Open a new Termux session and run `cd ~/termux-aurora && git pull --ff-only && bash start.sh dev phone` (menu item 13). This sends the Codex authorization URL to Chrome on the same phone. Approve the connection in Chrome, wait for Termux to confirm sign-in and tap **再確認** in Aurora Dev. After updating the launcher, `aurora dev phone` also works. If the callback fails, check `aurora dev status` and use device sign-in if needed.

To update Aurora Dev, stop any running queue with `aurora auto stop`, log out of Aurora, close all Debian shells and run this once in Termux. It keeps your Firefox settings and skips package upgrades.

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --dev-only && aurora dev
```

A fresh Aurora installation includes Git, OpenSSH client, ripgrep, Bash and tmux. Run `aurora dev install codex` for Codex alone or `aurora dev install` for both Codex and Claude Code. To add Claude Code later, use `aurora dev install claude`. Legacy cmux TUI is optional and available through `aurora dev install cmux`.

On subsequent launches, run `aurora dev` and open Termux:X11 after `[4/4]`. On a running desktop, choose **AI 開発** from the mountain menu.

Tap **ログイン** to sign in to ChatGPT in Aurora’s Firefox. The dedicated private window closes when Codex confirms sign-in. If you chose a coding task first, Aurora opens it automatically. The desktop uses your saved Firefox compatibility settings. No device code is required for this flow.

If Firefox cannot open, choose **デバイスコードでログイン**. For this fallback, enable [device code sign-in](https://developers.openai.com/codex/auth/) in ChatGPT’s web security settings, then tap **スマホで開く**. If Android stays on the same screen, leave the code visible and tap **Firefox で開く** to open the device page in Aurora. You can also open [OpenAI’s device page](https://auth.openai.com/codex/device) directly. **コピー** copies only that address. Keep your code private and enter it on the official page. From Termux, `aurora dev login` starts device sign-in and `aurora dev status` checks it. Claude Code has its own sign-in.

Pick a project, then tap **Codex × 2** (`aurora dev pair`) for Codex, a read-only Codex review tab and Bash, or **Codex ＋ Claude** (`aurora dev mix`) for Codex, Claude and Bash. Tap the names at the bottom to switch tabs. Each agent waits for your instructions and works in the same directory. For simultaneous edits, launch the individual tools in separate working copies. For a single coordinated task, open Codex and explicitly ask [subagents](https://developers.openai.com/codex/subagents/) to divide the work and report back.

Press `Ctrl+B`, then `d` to detach. Select the same project and pairing to reattach to a running session. Logging out of Aurora or Android terminating a process can end the session. The standalone tmux button still opens the original `aurora` session.

Use `aurora dev doctor` to check CLI versions. Run `aurora dev verify` in Termux to open both CLIs in temporary terminals and test a local file read with `codex sandbox`. Startup can require internet access. This check needs no login and sends no prompts. An exit code of 3 means both requested screens opened but the sandbox read failed. Keep the sandbox enabled. Android may limit command execution under PRoot.

If `codex sandbox` fails but `codex files` passes, select one folder under Debian’s `~/Projects` and tap **Codex ファイル**. The Termux shortcut `aurora dev files` opens `~/Projects/AuroraFiles`. The CLI runs with a read-only sandbox and its shell tool disabled. A local stdio MCP server offers listing, reading and drafting changes. Share only files suitable for AI processing. After `/exit`, inspect each diff and enter `y` to save it. If the original changed, enter `copy` at the conflict prompt to keep the draft as a separate text file in the same folder. Press Enter to discard it. Aurora reports changes it could not apply to the original even if you kept a separate copy. Run tests and Git commands manually. See the [file mode limits](guide.md#codex-ファイルモード).

After signing in to each CLI, `aurora dev live` asks the models to read separate random values from temporary files and compares their answers. Codex uses the read-only file tool for this check. Entering `y` starts real requests that may consume quota or incur charges. Append `claude` or `codex` to either command to check only that tool. Never post login links or credentials.

## Headless Codex queue

Open `aurora auto` (startup option 14) after the Dev update. The menu is in Japanese. Run `aurora auto check` to verify ChatGPT sign-in and quota, then try a single request in a disposable project with an empty queue. This consumes quota and may send project text to Codex. Keep sensitive files out of the project.

```bash
aurora auto add AuroraFiles 'Draft a short hello.py example.'
aurora auto once
aurora auto list
aurora auto review
```

Use `aurora auto start`, `aurora auto status` and `aurora auto stop` for background work. The worker checks for a task on startup and then every five idle minutes. It skips model calls if idle and refuses to start a turn at 90% usage or if it cannot verify quota. A turn already in progress can still consume credits. Interrupted tasks require manual retry. Codex can only propose text changes in the selected Debian project. Review each diff before saving. Run builds, tests and Git operations separately.

Android may stop Termux. Optional features include Termux:Boot, a private Telegram bot and an experimental Hermes scheduler. See the [Japanese operating guide](auto.md). Stop the worker before updating Aurora.

## Display options

<p align="center">
  <a href="safe.png"><img src="safe.png" alt="Aurora menu in safe mode" width="48%"></a>
  <a href="browser.png"><img src="browser.png" alt="Aurora Start in Firefox" width="48%"></a>
</p>

Set **Preferences → Output → Display resolution mode → native** in Termux:X11. Aurora uses the X11 viewport dimensions and aspect ratio to adjust the Dock, touch targets and menu bar. The phone’s hinge sensor is not required.

In the regular desktop, open [Control Center](controls.png) at the top right and enable **ステージ** (Stage). Tap an app card on the left to restore a window. The strip hides on narrow cover displays and comes back when space allows. Click the app name on the menu bar to tile windows side by side or vertically. Both desktops remember your wallpaper and Dock size.

If the desktop looks blurry after unfolding, log out and try `aurora --safe --hidpi`. This saves native resolution and nearest filtering in Termux:X11, including for future sessions. Restore your previous values in Preferences → Output. The default DPI is 144 with `--hidpi` and 110 otherwise. Use `--dpi` to override it.

| Symptom | Restart from Termux with |
| --- | --- |
| Slow rendering | `aurora --lite` to skip GTK 3 OpenGL initialization, transparency and Dock magnification |
| Small text | `aurora --dpi 144` to enlarge text without changing resolution. Valid values range from 90 to 192 |
| Switch apps manually | `aurora --manual` keeps Termux visible. Open Termux:X11 when you see `[4/4]` |
| Startup stalls at `[3/4]` | `aurora --safe` starts a smaller desktop using Tk and Openbox. Wait for `[4/4]` in Termux |
| Black screen with a cursor after `[4/4]` | `aurora --legacy` |
| Red and blue swapped | `aurora --bgra` |

If Xfwm does not register within 12 seconds or the GTK import takes longer than 15 seconds, Aurora tries Openbox and Tk once. This preserves the current X11 server and DPI. An explicit `--safe` launch also enables legacy drawing and manual app switching. Neither choice changes the default desktop for the next launch.

You can combine flags, for example `aurora --lite --dpi 120`. If you only see a cursor, swipe in from the left edge in Termux, tap **New session** and run `aurora doctor`. It checks whether X11 can see the menu bar and Dock. The original session stays occupied while Aurora runs. If you cannot log out through the menu, pressing Ctrl + C in that original session can end the desktop and discard unsaved work.

Both desktops follow the live X11 screen size. If only the left half fills after unfolding, click the mountain icon and select **画面に合わせる** (Fit to screen). If the X11 width is still small, check **Preferences → Output → Display resolution mode → native** in Termux:X11.

By default, the compass opens Firefox ESR. If no browser window appears within 12 seconds, Aurora opens graphical Links2. Tap the compass again while Firefox starts to switch sooner. Firefox's local start page searches Google. Links2 uses [DuckDuckGo Lite](https://lite.duckduckgo.com/lite/), which works without JavaScript. If Google asks you to update Links2, press G and enter `https://lite.duckduckgo.com/lite/`. Links2 cannot play YouTube videos.

Run `aurora net` in another Termux session to check DNS and HTTPS from Debian. It requests only the response headers from YouTube and Wikipedia without using browser cookies or following redirects. The check identifies itself with a fixed User-Agent and the public project URL. A 403 or 429 indicates that the site responded but declined the check. Even a successful response does not test rendering or video playback.

If a tab crashes, open **軽量ブラウザ（Links2）** from the mountain menu in safe mode to read articles without closing Firefox. Select **ウィキペディア** on the start page for Wikipedia, or press G to enter a URL. Aurora does not transfer the contents of the crashed tab.

For sites that need JavaScript, select **Firefox（互換）** from the same menu or right-click the compass on the regular desktop. The separate compatibility profile skips EGL, DMA-BUF and idle web process prelaunch, and uses software video decoding. Aurora updates the original compatibility defaults only if you have left them unchanged. Your regular profile and its tabs stay intact.

### Firefox performance and network activity

Firefox skips GTK OpenGL initialization on Aurora's software display. JavaScript JIT compilation is back on by default in Firefox with the saved private PRoot and in YouTube compatibility mode. Aurora leaves edited `user.js` files alone. If tabs crash after the [update](#back-up-and-update), log out and run `AURORA_FIREFOX_SPEED=0 aurora` in Termux. This restores the previous settings for that session, including disabling JIT in the affected profiles. Your saved PRoot selection stays in place.

The top bar shows current receive (↓) and send (↑) rates in bits per second. Tap the numbers to see the highest receive rate observed in the past 60 seconds. For example, `↓2.50M` means 2.5 Mbps. The meter reads Android's counters for the entire Termux UID about once a second, including downloads in other Termux sessions. It requires no extra APK, records no packets or URLs and downloads no test data.

`…` means sampling has started. If you see `N/A`, the counters are unavailable. Check the `通信速度メーター` line in `aurora doctor` from another Termux session. Firefox still works if Android restricts these counters.

### Watch YouTube inside Aurora

Tap the red play button next to the compass. It opens the official YouTube site in a separate Firefox ESR window on the same X11 desktop. Tap again to return to that window. Its profile in `~/.config/aurora/firefox-youtube` has its own sign-in and history.

To launch straight from Termux, run `aurora youtube` with Aurora stopped. This starts safe mode at 144 DPI. Switch to Termux:X11 after `[4/4]`. Update older installations with `git pull --ff-only && bash install.sh` first. Older versions of the command opened Chrome.

To check Firefox's own resolver, open `about:networking#dnslookuptool`, enter `www.youtube.com` and click Resolve. Check the IPs column. Compare with `aurora net --dns`, which checks Debian's resolver for YouTube, its image host and Wikipedia. Neither covers all streaming hosts.

`aurora net --firefox` renders a fixed `data:` page in two temporary headless profiles, first with the default font list and then with sharing off. It tests pixels in the generated page, without capturing your screen or using your browsing history. A `FONT` failure means Firefox could not use a font even on a page that needs no DNS lookup. If both checks fail with `FONT`, Aurora checks whether Debian can read DejaVu Sans and Noto Sans CJK. A pass does not test X11 or streaming.

If both checks return `FONT` on ARM64 with Termux PRoot 5.1.107.80, log out of Aurora, then run `cd ~/termux-aurora && git pull --ff-only && bash firefox.sh`. To leave the browser closed on startup use `bash firefox.sh --desktop`. For the checks alone use `bash firefox.sh --check`. The first run may need the Termux packages `clang`, `make` and `gawk`. The launcher builds a private PRoot 5.1.107.96 from pinned Termux sources. A patch delivers tagged signals to Firefox’s own handler. The system package stays at 5.1.107.80. On Google Play builds it uses the APK loader and may retrieve the matching official metadata after verification. Both the probe and the desktop use the private PRoot with System V IPC emulation off. Option 11 checks standard rendering. Option 12 checks only the YouTube compatibility settings.

If pages load with option 12, log out of Aurora, close any Debian shells and run `cd ~/termux-aurora && git pull --ff-only && bash firefox.sh --enable && aurora` once. This checks rendering and updates the launcher and browser module. Next time, run `aurora`. The normal desktop waits for a tap. The compass opens the start page in a separate profile, while the red button reuses the YouTube recovery profile. The entire desktop uses the private PRoot without System V IPC emulation, which can affect performance or other apps. This also applies to `aurora dev`. Use `aurora --stock` for a single standard session. Shell and diagnostic commands keep the stock runtime.

If an older build printed `EXIT` twice, stopped at `child-signal=31` or reported `errno=38` on retry, update the checkout and rerun `bash firefox.sh`. The private PRoot rebuilds once. No reinstall is needed. The Play build starts with full PRoot tracing. Other builds try it once after a failed accelerated probe with `SIGSYS`, including a timeout with a child SIGSYS. Full tracing can slow down the desktop. Firefox and Android security settings are unchanged. Once Termux shows `[4/4]`, open Termux:X11 to see the official YouTube site in Debian Firefox.

[Linux ARM64 tests](https://github.com/piyonakajima/termux-aurora/actions/runs/52502095145/job/162426309408) reproduced `errno=38 stage=launch-cwd` when switching into a temporary directory before starting Firefox. The new private build passed the same restricted test. A [separate ARM64 test](https://github.com/piyonakajima/termux-aurora/actions/runs/52506944797/job/162442793186) reproduced `child-signal=31` by restricting `set_robust_list`. The patched build preserved the original ENOSYS denial and passed the rendering test under the same restriction.

If the interactive YouTube probe fails, the `FF2` line summarizes the results locally. No diagnostic uploads occur. Once a fix is available, press Enter at the prompt to fetch and run it. The launcher only fast-forwards a clean main checkout from this repository. Type `q` and press Enter to quit.

A separate [ARM64 X11 check](https://github.com/piyonakajima/termux-aurora/actions/runs/52504037271/job/162432946727) observed the YouTube homepage title in Firefox with full tracing. The test harness stopped the remaining browser session during cleanup. VP9 playback was tested on a local page. YouTube playback and rendering on a physical Fold remain unverified.

Diagnostics report the operation and error number without printing paths or raw Firefox logs. Launch `aurora` normally to use the original PRoot. Do not downgrade other versions.

If YouTube responds with HTTP 200 but its tab crashes, log out and try `aurora youtube --compat`. This uses a separate Firefox profile in `~/.config/aurora/firefox-youtube-compat`, turns off font list sharing and reduces shared memory use without changing the sandbox or site isolation settings. Test a short video while signed out. To retry with JIT disabled, log out and run `AURORA_FIREFOX_SPEED=0 aurora youtube --compat`. If a tab still crashes, share only the lines starting with `Firefox 診断` in Termux. Run `aurora youtube` after logout to return to your original profile.

For the specific error `expected absolute path: "--shm-helper"`, try `aurora youtube --compat --no-sysvipc` after logout. This skips PRoot's System V IPC emulation for the entire session. Some apps need it. Log out and omit the extra flag to restore it.

The installer adds audio and video codecs and Termux PulseAudio. Playback uses a session-specific Unix socket and an Android output module. Run `pactl list short sinks` in Aurora's terminal to check for the `aurora` output. Automated tests use a generated VP9/Opus video and a virtual audio sink. They do not test the live site or phone speakers.

### Mirror the entire screen

Connect the phone and TV to the same Wi-Fi and hide sensitive notifications. In the mountain menu choose **テレビに映す…** or search for `cast`. You can also open Android's cast settings with `aurora cast`. On Galaxy, try Settings → Connected devices → Smart View if the TV doesn't appear. For Google Cast receivers, `aurora cast home` opens Google Home. Touch and hold the TV tile, then select Cast screen.

Choose your TV on Android, select the entire screen if prompted and return to Termux:X11. Disconnect in Smart View or stop mirroring in Google Home when done, even if you have already logged out of Aurora. Receiver support varies.

During both desktop modes, guest processes can request either of those two Android settings or app screens through a fixed one-byte message. Aurora cannot select a receiver or start streaming through this interface. Use the Android controls directly if the OS blocks the launch.

### Optional Android shortcuts

To switch to Android Chrome, start Aurora with `aurora --safe --hidpi --android`. The compass and the Chrome shortcut open Android Chrome. Choose **YouTube（Android）** or run `aurora youtube-android` for the external site. The red Dock button always stays inside Aurora.

While `--android` is active, guest processes can ask Termux to open Google or YouTube. The launcher does not forward URLs or clipboard contents from Debian.

Safe mode uses the same Debian home and includes `--manual` and `--legacy`. The Dock opens xterm for a terminal. Search covers the built-in apps. The regular desktop adds Stage, window tiling and a global search shortcut. To switch back, log out from the mountain menu and run `aurora`.

<details>
<summary><strong>What gets installed?</strong></summary>

The [installer](../install.sh) creates a dedicated [proot-distro](https://github.com/termux/proot-distro) container called `aurora` and installs the launcher at `$PREFIX/bin/aurora`. It stops if an unrelated container or executable already has that name.

The Python and GTK 3 desktop uses Xfwm for window management. It includes Thunar, Firefox ESR, Mousepad, Ristretto and Xfce Terminal. App-specific menus stay in their windows. Apps with custom title bars may look different. Aurora runs Linux software and cannot run macOS apps.

Use `aurora shell` for a regular Debian shell or `aurora root` to manage Debian packages. Neither gives you Android root access. The launcher leaves the Termux home folder and Android shared storage unmounted by default. PRoot offers limited isolation, so run only code you trust.

</details>

## Back up and update

Stop any running queue with `aurora auto stop`, log out and close any Debian shells first. Keep the backup private. It can contain personal files and browser data.

```bash
proot-distro backup aurora --output "$HOME/aurora-$(date +%Y%m%d-%H%M%S).tar.gz"
```

To update Qwen chat, image generation, the GPU benchmark, Firefox settings and network meter, run this in Termux after logging out and closing any Debian shells. It keeps your saved PRoot selection, browser data and installed packages in place.

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only && aurora
```

If the installer asks you to run `bash install.sh` first, or you need a full update including package dependencies, use this command instead. Existing Xfce profile settings are preserved.

```bash
cd "$HOME/termux-aurora" && git pull --ff-only && bash install.sh
```

## Contribute

The meter runs [AuroraTraffic.java](../compat/AuroraTraffic.java) via Android's `app_process`. To verify the bundled DEX, set `ANDROID_HOME` on Linux with JDK 21, Android SDK 35 and Build Tools 35.0.0, then run `bash compat/build-traffic.sh | cmp - compat/traffic.dex.b64` at the repository root.

Testing on a phone or tablet? [Open an issue](https://github.com/piyonakajima/termux-aurora/issues/new) with your device model, Android version, X11 resolution and steps to reproduce the problem. Remove personal details from logs and screenshots before sharing.

To change the look, start with the [Dock layout](../desktop/model.py), [shell styles](../desktop/shell.css) or [window theme](../desktop/theme/build.py). Run `bash tests/host.sh` from the repository root on Linux to test the launcher with simulated Termux commands. The [desktop workflow](../.github/workflows/desktop.yml) also exercises the GUI in a fresh Debian container.
