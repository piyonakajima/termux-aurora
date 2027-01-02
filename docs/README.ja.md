<p align="center">
  <a name="top"></a><a href="../README.md">English</a> &nbsp;·&nbsp; <strong>日本語</strong> &nbsp;·&nbsp; <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <img src="aurora.svg" width="100%" alt="Termux Aurora">
</p>

<p align="center">
  <strong>Galaxy Fold を開いても閉じても、同じ Debian デスクトップ。</strong><br>
  Termux の <code>aurora shell</code> からも同じファイルを編集できます。
</p>

<p align="center">
  <a href="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml"><img src="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml/badge.svg?branch=main" alt="デスクトップのテスト"></a>
  <a href="#インストール"><img src="https://img.shields.io/badge/Android-No_root-167353?logo=android&amp;logoColor=white" alt="Android の root 化は不要"></a>
  <a href="#仕組み"><img src="https://img.shields.io/badge/Debian-13-A81D46?logo=debian&amp;logoColor=white" alt="Debian 13"></a>
</p>

<p align="center">
  <a href="#インストール">導入</a> ·
  <a href="#操作">操作</a> ·
  <a href="#ai-開発">AI 開発</a> ·
  <a href="#困ったとき">困ったとき</a> ·
  <a href="#更新">更新</a>
</p>

<p align="center">
  <a href="search.png"><img src="search.png" width="72%" alt="アプリ検索で terminal と入力したところ"></a>
  <a href="cover-search.png"><img src="cover-search.png" width="23.44%" alt="縦長の画面に切り替えた後も検索欄には terminal が残る"></a>
  <br>
  <sub><a href="https://github.com/piyonakajima/termux-aurora/actions/runs/52468865454">仮想ディスプレイで撮影</a>した 1440 × 960 と 420 × 860 の画面。タップで拡大できます。</sub>
</p>

アプリ検索に `terminal` と入力して、スマホを閉じてみてください。画面の幅に合わせて Dock が縮み、上のメニューが減っても、検索欄にはさっきの文字が残ります。Aurora が見ているのは Termux:X11 の画面サイズです。折りたたみ式以外のスマホやタブレットでも使えます。

デスクトップもシェルも、同じ端末にある Debian 13 のホームフォルダーを開きます。メニューとフォルダー名は日本語、時計は日本時間が標準です。Galaxy Fold 実機での起動から終了までの一連の動作は検証中です。

## インストール

Android に [Termux](https://github.com/termux/termux-app#installation) と [Termux:X11](https://github.com/termux/termux-x11/releases/tag/nightly) を入れます。X11 の配布ページで選ぶのは [termux-x11-default-release.apk](https://github.com/termux/termux-x11/releases/download/nightly/termux-x11-default-release.apk) です。Termux 側の X11 パッケージはインストーラーが用意します。

初回は Wi-Fi と数 GB の空き容量を用意して、**Termux** に次のコマンドをまとめて貼り付けます。すでにインストールした人は [更新](#更新) に進んでください。

```bash
pkg update && pkg install -y git &&
cd "$HOME" &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora &&
bash install.sh && aurora
```

Termux を手前に出したまま `[4/4]` を待ちます。画面が切り替わらなければ、アプリ一覧から Termux:X11 を開いてください。虫眼鏡をタップして `terminal` と入力し、<kbd>Enter</kbd> を押すと Debian のターミナルが開きます。

終了するときは作業を保存して、左上の山のマークから「ログアウト」を選びます。次回は Termux で `aurora` を実行するだけです。

> [!TIP]
> シェルだけ使うなら、X11 の APK は不要です。最後の行を `bash install.sh && aurora shell` に変えてください。デスクトップ用のパッケージもダウンロードするので、空き容量は必要です。

## 起動メニュー

| Termux で実行 | 開くもの |
| --- | --- |
| [`aurora`](#操作) | Firefox ESR、Thunar、Mousepad が入ったデスクトップ |
| [`aurora shell`](#自宅サーバー) | X11 を使わない Debian シェル |
| [`aurora dev`](#ai-開発) | セーフモードで作業フォルダーと開発ツールを選ぶ画面 |
| [`aurora auto`](#24時間ai自律稼働) | デスクトップを開かずに Codex に依頼するメニュー |
| [`aurora cluster`](#クラスタ管理) | GPU の測定と複数台での分散比較 |
| [`aurora llm`](#ローカルaiで会話する) | Qwen とのオフラインチャット |
| [`aurora draw`](#オフラインで画像を生成する) | Aurora Draw でオフライン画像生成 |
| [`aurora world`](world.md#日本語) | AI ダンジョンとデスクトップ住人 |

<details>
<summary>起動メニューの全18項目。Firefox の復旧、テレビへの画面共有など</summary>

Termux で次を実行して番号を入力します。0 で終了します。

```bash
cd "$HOME/termux-aurora" && bash start.sh
```

| 番号 | メニュー | リポジトリのフォルダーで直接実行する場合 |
| --- | --- | --- |
| 1 | 通常起動 | `aurora` |
| 2 | セーフモード | `aurora --safe --dpi 144` |
| 3 | 開発環境 | `aurora dev` |
| 4 | Firefox で YouTube を開く | `aurora youtube` |
| 5 | Debian シェル | `aurora shell` |
| 6 | 診断 | `aurora doctor` |
| 7 | 困ったとき | `aurora help` |
| 8 | テレビに映す | `aurora cast` |
| 9 | ネット接続検査 | `aurora net` |
| 10 | Firefox 描画検査 | `aurora net --firefox` |
| 11 | Firefox 専用の PRoot で起動 | `bash firefox.sh --desktop` |
| 12 | 11 と同じ環境で YouTube も開く | `bash firefox.sh` |
| 13 | Android 版 Chrome で Codex にログイン | `bash start.sh dev phone` |
| 14 | 24時間AI自律稼働 | `aurora auto` |
| 15 | [クラスタ管理](#クラスタ管理) | `aurora cluster` |
| 16 | [ローカルAI（Qwen）](#ローカルaiで会話する) | `aurora llm` |
| 17 | [Aurora Draw（画像生成）](#オフラインで画像を生成する) | `aurora draw` |
| 18 | [AI ワールド](world.md#日本語) | `aurora world` |

2、3、4、11、12 では `[4/4]` が出たら自分で Termux:X11 を開きます。11 と 12 は [Firefox の描画検査](#困ったとき) で問題が出た場合に使います。

</details>

## 操作

<p align="center">
  <a href="desktop.png"><img src="desktop.png" width="48%" alt="横長の画面。左にステージ、中央にファイルマネージャー、下に Dock"></a>
  <a href="controls.png"><img src="controls.png" width="48%" alt="壁紙、Dock、ステージを変更するコントロールセンター"></a>
</p>

まず Termux:X11 の「Preferences → Output → Display resolution mode」で `native` を選びます。通常モードでは上部のアプリ名を押すと、ウインドウを左右や上下に並べられます。右上のコントロールセンターで「ステージ」をオンにすると、左端にウインドウの一覧が現れます。画面が狭くなると一覧は自動で隠れます。

| | タッチ操作 | キーボード |
| :---: | --- | --- |
| <img src="../desktop/icons/search.svg" width="28" alt="検索"> | 格子のアイコンをタップして `finder` や `terminal` を検索 | <kbd>Super</kbd> + <kbd>Space</kbd> |
| <img src="../desktop/icons/files.svg" width="28" alt="ファイル"> | 青い顔を押して Debian のホームを開く | <kbd>Super</kbd> + <kbd>E</kbd> |
| <img src="../desktop/icons/terminal.svg" width="28" alt="ターミナル"> | 黒いアイコンでターミナルを開く | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>T</kbd> |
| <img src="../desktop/icons/youtube.svg" width="28" alt="YouTube"> | 赤い再生ボタンで YouTube 専用の Firefox を開く | `youtube` を検索 |
| <img src="../desktop/icons/piyoband.svg" width="28" alt="Piyo Band Player"> | [Piyo Band Player](#piyo-band-player) で MIDI ファイルを再生する | `midi` を検索 |

Super を使うショートカットは通常モード用です。Android がキー操作を受け取ってしまうときは <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Space</kbd> でも検索できます。画面キーボードの表示と非表示は Termux:X11 で Android の「戻る」を使います。[日本語入力の設定](guide.md#日本語入力) · [ウインドウを並べる](guide.md#ステージと二分割)

<details>
<summary>Firefox、YouTube、右上の通信速度メーター</summary>

[![Firefox ESR で Aurora Start を開いたところ](browser.png)](browser.png)

コンパスで普段使いの Firefox ESR、赤い再生ボタンで YouTube 公式サイトが開きます。履歴とログイン状態はそれぞれ別に保存します。Termux から直接開くには、ログアウト後に `aurora youtube` を実行します。記事を読むだけならセーフモードの「軽量ブラウザ（Links2）」も使えます。Links2 では動画を再生できません。

右上の ↓ は受信、↑ は送信です。 `↓2.50M` なら受信速度は 2.5 Mbps。別のタブでダウンロードしているパッケージも含めて、Termux 全体の通信速度を表示します。数字をタップすると直近60秒の最大受信速度が分かります。

[Firefox の速度と通信量](guide.md#firefox-の速度と通信量) · [YouTube の互換設定](guide.md#youtube-のタブが落ちるとき) · [テレビに映す](guide.md#テレビに画面全体を映す)

</details>

## Piyo Band Player

<a href="piyo-player.png"><img src="piyo-player.png" width="720" alt="Aurora で MIDI を再生中。YouTube の右に黄色い波形のアイコンが並びます"></a>

Dock の YouTube の右にある黄色い波形を押します。ファイルマネージャーから `.mid` や `.midi` をプレイヤーにドロップすると再生が始まります。画面の **Open MIDI** からも曲を選べます。画面幅が狭いときは下の **Open** が便利です。

Android の「ダウンロード」にある曲を聴くには、Termux の別タブで `aurora midi` を実行し、曲の番号を入力します。共有ストレージの許可がまだなら、先に `termux-setup-storage` を実行してください。選んだ曲だけを Aurora 内の「ミュージック」にコピーします。同名のファイルがあるときは連番を付けます。

既存の Aurora には、ログアウトして Debian シェルを閉じてから Termux で次を実行してください。

```bash
cd "$HOME/termux-aurora" && git pull --ff-only && bash install.sh --desktop-only && aurora
```

新規インストールでも上の更新でも、[Piyo Band の配布元](https://github.com/piyonakajima/piyoguitar/tree/2c23202d6cc84f3d59c9394f460ae12c8fc7ec92/downloads) から ARM64 または x86_64 用のプレイヤーと VST3 音源 0.3.0 をまとめて取得し、SHA-256 を照合します。取得後はオフラインで再生できます。途中で通信が切れたら、Dock から開き直すか `aurora midi check` で再取得と音源の読み込み、画面描画を確認してください。音が出ないときは Aurora を起動したまま別タブで `aurora doctor` を実行します。

## 自宅サーバー

まずはスマホの中で小さな Web ページを動かしてみます。Termux の別タブで `aurora shell` を実行し、**Debian のシェル**に次のコマンドを貼り付けます。

```bash
mkdir -p "$HOME/Projects" &&
demo=$(mktemp -d "$HOME/Projects/aurora.XXXXXX") &&
printf '%s\n' '<h1>Hello from Aurora</h1>' > "$demo/index.html" &&
printf '%s\n' "$demo/index.html" &&
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$demo"
```

Firefox か Android のブラウザで [127.0.0.1:8080](http://127.0.0.1:8080/) を開きます。「Hello from Aurora」が見えたら、シェルに表示されたファイルをデスクトップの Mousepad で開き、見出しを変えて保存してください。ブラウザを再読み込みすると、書き換えた文字が見えます。停止はシェルで <kbd>Ctrl</kbd> + <kbd>C</kbd>、Debian の終了は `exit` です。

このページにアクセスできるのは同じ端末だけです。機種変更で余った Android を使う場合は、Git などでプロジェクトを移して、そちらで起動します。端末間の自動同期や、家庭内 LAN への公開は行いません。

## AI 開発

Git、Bash、ripgrep、tmux は最初から入っています。Codex と Claude Code は必要に応じて追加します。デスクトップからログアウトし、Debian シェルを閉じてください。自動処理を使っている場合は `aurora auto stop` で停止します。Codex だけを入れて開発画面を起動するには、Termux で次を実行します。

```bash
aurora dev install codex && aurora dev
```

両方入れる場合は、前半の `aurora dev install codex` を `aurora dev install` に変えます。 `[4/4]` が出たら Termux:X11 を開き、「ログイン」を押して Firefox で Codex の接続を許可します。

Firefox が重いときは、認証画面と「Codex Login」を閉じて、Termux の別タブで `aurora dev phone` を実行します。Android 版 Chrome で接続を許可し、Termux に「Codex ログイン済み」と出たら、Aurora Dev の「再確認」を押してください。Claude Code のログインは別に行います。

次回からは `aurora dev` で起動します。デスクトップを使っているときは左上の山から「AI 開発」を開きます。

Debian の `~/Projects` から作業フォルダーを選んでください。「Codex × 2」なら実装用と読み取り専用のレビュー用、「Codex ＋ Claude」ならそれぞれのツールが別のタブで開きます。どちらにも Bash のタブが付きます。タブごとに指示を出してください。同時に編集を頼むなら作業フォルダーを分けておきます。

<details>
<summary>開発画面の例と、Codex のシェルが使えないときの対処</summary>

<p align="center">
  <a href="dev.png"><img src="dev.png" width="42%" alt="Aurora Dev で作業フォルダーとツールを選ぶ画面"></a>
  <a href="dev-tmux.png"><img src="dev-tmux.png" width="42%" alt="tmux で左右に分割したターミナル"></a>
</p>

ログイン前でも `aurora dev verify codex` で動作を確認できます。「マウントを隔離できません」と出ても `codex files` が `OK` なら、Termux で `aurora dev files` を試してください。シェルを使わずに `~/Projects/AuroraFiles` のファイルを読み、変更案を作ります。 `/exit` で終了後、差分を見て保存するものだけに `y` を入力します。

[ログインと並行作業](guide.md#ログインと並行作業) · [Codex ファイルモード](guide.md#codex-ファイルモード) · [Fold での動作確認](guide.md#fold-での動作確認)

</details>

## 24時間AI自律稼働

寝る前に依頼を入れて、朝になったら差分を読む。Termux の `aurora auto` で、デスクトップを開かずに Codex に変更案を頼めます。まずは 10 でログインと利用枠を確認してください。Codex の導入は 12、Chrome でのログインは 11 です。

> [!IMPORTANT]
> 実行すると ChatGPT の利用枠を消費し、選んだフォルダーのテキストが Codex に渡ります。機密情報は入れないでください。自動で進むのは変更案の作成と Python、JSON の構文検査までです。差分を確認して保存し、テストや GitHub への push は自分で行います。

初回は待機を開始せず、0 でメニューを閉じます。ほかに依頼がない状態で次の1件を試してください。

```bash
aurora auto check &&
aurora auto add AuroraFiles '現在時刻を表示する短い Python スクリプトを clock.py として提案して' &&
aurora auto once &&
aurora auto review
```

依頼番号を選び、差分を見て、保存したい変更だけに `y` を入力します。続けて使うなら `aurora auto start` で待機、 `aurora auto status` で状況確認、 `aurora auto stop` で停止します。画面を消すと Android が Termux を止める場合があります。

<details>
<summary>待機中も ChatGPT の利用枠を使う？</summary>

起動直後と待機中の5分ごとに依頼を確認し、依頼がなければモデルを呼びません。どれかの利用枠が使用率90%以上の場合や、利用枠を確認できない場合は、新しい仕事を始めません。実行中の消費は制限できません。保留した依頼は `aurora auto retry` で再登録してから待機を再開します。

[画面オフでの確認、Termux:Boot、Hermes、Telegram の設定](auto.md)

</details>

## ローカルAIで会話する

Aurora からログアウトし、Debian のシェルを閉じてから、64 ビット版の Termux で実行します。更新後、`aurora llm setup` が必要に応じて `python` と `llama-cpp` をインストールし、[Qwen3.5-2B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/blob/802854bfd388ed92748de119df31327962811548/Qwen3.5-2B-Q4_K_M.gguf)（約1.28 GB）をダウンロードします。モデルを検証し、応答をテストしてからチャット画面を開きます。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only &&
aurora llm setup && aurora llm
```

次回からは `aurora llm` か起動メニューの「16 ローカルAI（Qwen）」で開けます。推論に使うのはこの端末1台だけです。オフラインで会話でき、履歴は保存しません。

Termux で話すには `aurora llm chat` を使います。 `/clear` で会話をリセットし、 `/exit` で終了します。Debian を入れずに使う場合は、リポジトリ内で `bash start.sh llm setup` に続けて `bash start.sh llm chat` を実行します。

`aurora llm status` でモデルの SHA-256 を検証し、`aurora llm bench` で生成速度（トークン/秒）を測れます。標準では CPU を使います。GPU 推論を試すには、 `pkg install llama-cpp-backend-vulkan` の後に `aurora llm bench --gpu` または `aurora llm chat --gpu` を実行します（試験対応）。

## Aurora World

**[Aurora World](world.md#日本語)** — 端末内でダンジョンを探索し、冒険の思い出を住人ミカに渡せます。既存の Qwen を共用します。

## オフラインで画像を生成する

Aurora Draw は、スマホだけでイラストを描ける追加機能です。たとえば `mountain lake at sunrise` と入力すると、朝日を浴びる山あいの湖を描きます。初回の準備が済めば、オフラインで使えます。

[使用するモデルと注意事項、GPU の準備と速度比較](draw.md#日本語)（初回約 1.76 GB）

起動メニューの17番か `aurora draw` で開きます。構図を試すときは「プレビュー 256」、仕上げは「標準 512」を選びます。どちらも4ステップです。細部より速度を優先したいときは `aurora draw setup --fast` で 1〜2 ステップの「高速 512」を追加できます。Vulkan 対応端末では GPU を追加して、同じ条件で CPU と速度を比較できます。画像は Termux の `~/Pictures/Aurora/` に PNG で保存します。「Auroraにも保存」を押すと Debian 側にもコピーできます。

`aurora draw status` でモデルを再検証できます。Debian を入れずに試す場合は、リポジトリ内で `bash start.sh draw setup` に続けて `bash start.sh draw generate "mountain lake at sunrise"` を実行します。

## クラスタ管理

スマホの GPU は、30秒後も同じ速さで計算できるのか。Termux で `aurora cluster` を実行するか、デスクトップで `gpu` を検索します。画面を点けたまま「30秒テスト」を押すと、序盤と終盤の速度を比べられます。まず平均速度だけ知りたいなら「5秒テスト」を選んでください。

リポジトリを取得してあれば、デスクトップをインストールする前でも Termux から5秒間の測定を試せます。Python がなければ先に `pkg install python` を実行してください。

```bash
cd "$HOME/termux-aurora" && bash start.sh cluster bench
```

各端末に OpenGL ES 3.1 以上に対応した GPU が必要です。5秒・30秒テストでは、単精度（FP32）の行列積をオフラインで計算し、検算までの時間を測ります。AI の推論速度は測れません。導入後は `aurora cluster history` で直近4件の成功結果を確認できます。[測定値の読み方](guide.md#この端末の-gpu-を測る)

### 1台と複数台で比べる

親機と子機を自宅の同じ Wi-Fi に接続します。子機に Debian は不要です。初回は子機の Termux で次のコマンドを実行してください。

```bash
cd "$HOME" && pkg install git python openssl-tool &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora && bash start.sh cluster worker
```

親機は Aurora からログアウトし、Debian シェルも閉じてから Termux で更新します。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only && aurora cluster
```

親機で「分散比較」→「端末追加」を選び、子機の IP アドレスを入力して「接続する」を押します。親機に出た8桁の番号を60秒以内に子機の Termux に入力して Enter を押します。子機はそのまま待機させ、親機で「比較開始」を押してください。子機が受け付けるのは専用の GPU 計算だけです。待機は Ctrl+C で終了します。

親機1台と全端末で同じ数の行列積を計算します。計測時間には仕事の割り振り、通信待ち、検算を含め、TLS 接続と事前の速度測定は除きます。倍率が1倍未満なら親機だけのほうが速かったという意味です。

Termux では `aurora cluster pair IP` で子機を登録し、 `aurora cluster nodes` で一覧を確認します。番号 N の子機を外すには `aurora cluster remove N` 、比較を始めるには `aurora cluster compare` を実行します。[分散比較の手順](guide.md#分散比較)

## 困ったとき

起動中のタブはそのままにして、Termux の左端から右にスワイプします。「New session」を開き、 `aurora doctor` を実行してください。再起動の前には作業を保存します。

| 症状 | まず試すこと |
| --- | --- |
| `aurora: command not found` | `~/termux-aurora` で `bash start.sh doctor` または `bash start.sh help install` |
| `[3/4]` で止まる、黒い画面に × だけ | Termux に戻って [起動ログ](guide.md#黒い画面にカーソルだけ出る) の `[4/4]` を確認。次回は `aurora --safe --dpi 144` |
| Fold を開いても画面が半分 | 左上の山から「画面に合わせる」を選び、X11 の設定が `native` か確認 |
| Firefox のタブが落ちる | `aurora net` で回線、 `aurora net --firefox` で文字描画を [別々に検査](guide.md#名前解決と文字描画を別々に試す) |
| Codex が起動しない | `aurora dev doctor` で導入状況を確認してから `aurora dev verify codex` |

<details>
<summary>Firefox の描画検査で両方とも FONT になった場合</summary>

ARM64 端末で Termux 標準の PRoot が 5.1.107.80 なら、ログアウトして [起動メニュー](#起動メニュー) の 11 か 12 を選びます。初回は Firefox 専用の PRoot 5.1.107.96 をビルドします。標準版は残ります。12 では YouTube も開きます。表示できたら、ログアウトして Debian シェルと自動処理を終了してください。Termux で次を実行すると、通常起動時にもデスクトップ全体で専用版を使います。

```bash
cd "$HOME/termux-aurora" && bash firefox.sh --enable && aurora
```

今回だけ標準の PRoot に戻すには `aurora --stock` を使います。Firefox の高速化後にタブが落ちるようになった場合は `AURORA_FIREFOX_SPEED=0 aurora` を試してください。[専用版の詳しい手順](guide.md#描画検査で両方とも-font-になる場合) · [child-signal=31 が出たとき](guide.md#child-signal31-が出たとき)

</details>

<a name="端末に合わせる"></a>

<details>
<summary>表示を端末に合わせる。オフラインでヘルプを読む</summary>

| 次回の起動コマンド | 効果 |
| --- | --- |
| `aurora --lite` | 半透明の描画と Dock の拡大を省く |
| `aurora --dpi 144` | 文字やアイコンを大きくする。90〜192 の範囲で指定 |
| `aurora --hidpi` | X11 に `native` と `nearest` を保存。終了後も設定は残る |
| `aurora --manual` | `[4/4]` を待って自分で X11 に切り替える |
| `aurora --legacy --lite` | `[4/4]` が出ても画面が黒いときに描画方式を変える |
| `aurora --bgra` | 赤と青の入れ替わりを直す |

ネットが使えなくても `aurora help` で手順を読めます。症状別に `aurora help black` 、 `aurora help fold` 、 `aurora help browser` 、 `aurora help audio` 、 `aurora help cast` も使えます。[文字やアイコンがぼやけるとき](guide.md#文字やアイコンがぼやける)

</details>

## 更新

自動処理を使っていれば `aurora auto stop` で停止します。作業を保存してログアウトし、Debian シェルも閉じてください。[バックアップ](guide.md#バックアップと削除) を取ってから、Termux で次を実行します。

```bash
cd "$HOME/termux-aurora" && git pull --ff-only && bash install.sh
```

デスクトップ、ローカルAI、画像生成、GPU 測定、Firefox の設定だけなら末尾に `--desktop-only` 、AI 開発と依頼メニューなら `--dev-only` を付けます。どちらもパッケージの更新を省きます。「先に bash install.sh を実行してください」と出たら、上のコマンドをそのまま使ってください。

## 仕組み

[インストーラー](../install.sh) が [proot-distro](https://github.com/termux/proot-distro) で `aurora` という Debian 13 環境を作り、[起動コマンド](../bin/aurora) を `$PREFIX/bin/aurora` に置きます。[Python と GTK 3](../desktop/shell.py) が Dock とメニューバーを描き、Xfwm がウインドウを管理します。セーフモードでは Tk と Openbox を使います。

`aurora root` は Debian のパッケージ管理用です。Android の root 権限は得られません。標準では Termux のホームと Android の共有ストレージをマウントしません。PRoot はセキュリティ上の隔離を保証しないので、信頼できるコードだけを実行してください。

## 開発に参加する

実機で試した結果は [Issue](https://github.com/piyonakajima/termux-aurora/issues/new) へ。端末名、Android のバージョン、X11 の解像度、起動コマンド、最後に出た起動ログがあると再現しやすくなります。個人情報や認証リンクは伏せてください。

見た目を変えるなら [Dock の並び](../desktop/model.py)、[ウインドウのボタン](../desktop/theme/build.py)、[壁紙](../desktop/coast.svg) から。起動まわりのテストは Linux でリポジトリのルートから実行できます。

```bash
bash tests/start.sh && bash tests/host.sh
```

[カスタマイズ](guide.md#見た目を変える) · [テストの内容](guide.md#開発用テスト) · [GitHub Actions](../.github/workflows/desktop.yml) · [先頭へ](#top)
