<p align="center">
  <img src="docs/aurora.svg" width="100%" alt="Termux Aurora">
</p>

<p align="center">
  <strong>Galaxy Fold で作ったものを、家にある Android で動かす。</strong>
</p>

<p align="center">
  <a href="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml"><img src="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml/badge.svg?branch=main" alt="Desktop checks"></a>
  <a href="#仕組み"><img src="https://img.shields.io/badge/Debian-13-CE4469" alt="Debian 13"></a>
  <a href="#インストール"><img src="https://img.shields.io/badge/Android-No_root-20765D" alt="Android の root 化は不要"></a>
</p>

<p align="center">
  <a href="#インストール">インストール</a> &nbsp;·&nbsp;
  <a href="#起動メニュー">起動メニュー</a> &nbsp;·&nbsp;
  <a href="#ai-開発">AI 開発</a> &nbsp;·&nbsp;
  <a href="#24時間ai自律稼働">24時間AI自律稼働</a> &nbsp;·&nbsp;
  <a href="#クラスタ管理">クラスタ管理</a> &nbsp;·&nbsp;
  <a href="#自宅サーバー">自宅サーバー</a> &nbsp;·&nbsp;
  <a href="#困ったとき">困ったとき</a> &nbsp;·&nbsp;
  <a href="docs/guide.md">ガイド</a> &nbsp;·&nbsp;
  <a href="docs/README.en.md">English</a>
</p>

[![Aurora のデスクトップ。左側のステージ、上部の日本語メニュー、左上に赤・黄・緑のボタンが並ぶ Thunar と半透明の Dock](docs/desktop.png)](docs/desktop.png)

Aurora（オーロラ）は、Android の Termux 上で動く Debian 13 の開発環境です。Mac 風のデスクトップと、画面を開かずに使えるシェルで、同じファイルと開発ツールを使えます。

たとえば、Galaxy Fold を開いて片側にエディター、もう片側に AI エージェントを並べ、家族用の予定表を作る。帰宅したら、機種変更で余った Android にその予定表を置いて、家の中から見られるようにする。Aurora が目指しているのは、こういう使い方です。

| 使い方 | 今できること | これから取り組むこと |
| --- | --- | --- |
| Galaxy Fold で開発 | 開閉に応じて Dock を調整。通常モードではステージと分割したウインドウも再配置。タッチ操作でプロジェクトと開発ツールを選択 | 開閉中のタッチ操作やソフトキーボード表示時の作業領域を実機で調整 |
| ほかの Android を自宅サーバーに | X11 を起動せずに Debian シェルや tmux を使い、端末内で Web アプリを試す | GUI を省いた軽量インストール、家庭内からの認証付き接続、起動・停止・復旧とバックアップの管理 |

デスクトップの操作性は Galaxy Fold を基準にします。X11 の画面サイズと縦横比からレイアウトを決めます。スマートフォンやタブレットで共通のコマンドを使えるよう、開発ツールは画面の有無にかかわらず Debian 側に置きます。

<details>
<summary>名前の由来</summary>

最初に公開用の仮名として付けた `termux-aurora` がそのままリポジトリ名になり、プロジェクト名は Termux Aurora、起動コマンドは `aurora` になりました。なぜ Aurora という単語を選んだかは、当時の記録には残っていません。

</details>

[デスクトップ](https://github.com/piyonakajima/termux-aurora/actions/runs/52468865454) と [セーフモードのメニュー](https://github.com/piyonakajima/termux-aurora/actions/runs/52468865454) は Debian の仮想ディスプレイで撮影しました。Galaxy Fold 実機での一連の動作は未確認です。

## インストール

デスクトップを使うには、Android に [Termux](https://github.com/termux/termux-app#installation) と [Termux:X11](https://github.com/termux/termux-x11/releases/tag/nightly) を入れます。Termux:X11 の配布ページで選ぶファイルは `termux-x11-default-release.apk` です。

初回は Wi-Fi と数 GB の空き容量を用意して、Termux で実行してください。すでにインストールした人は [更新](#更新) に進めます。

```bash
pkg update && pkg install -y git &&
cd "$HOME" &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora &&
bash install.sh && aurora
```

Termux を手前に出したまま待ちます。デスクトップの準備が終わると `[4/4]` が表示され、Termux:X11 に切り替わります。`[4/4]` が出ても切り替わらない場合は、Android のアプリ一覧から Termux:X11 を開いてください。ログアウトするまで、このタブは起動コマンドを実行し続けます。

> [!TIP]
> Xfwm の起動や GTK の画面接続に時間がかかると、Aurora はその回だけセーフモードに切り替えます。黒い画面に「×」だけ出たら、Termux に戻って [起動ログを確認](docs/guide.md#黒い画面にカーソルだけ出る) してください。

次回からは Termux でこのコマンドを実行します。

```bash
aurora
```

終了するときはファイルを保存して、左上の山のマークから「ログアウト」を選びます。

## 起動メニュー

Termux で次を実行すると、番号で起動方法を選べます。

```bash
cd "$HOME/termux-aurora" && bash start.sh
```

| 番号 | 開くもの | 直接実行する場合 |
| --- | --- | --- |
| 1 | 通常のデスクトップ | `aurora` |
| 2 | セーフモード。黒い画面で止まるときに使います | `aurora --safe --dpi 144` |
| 3 | [AI 開発](#ai-開発) | `aurora dev` |
| 4 | Aurora 内の YouTube | `aurora youtube` |
| 5 | 画面を使わない Debian シェル | `aurora shell` |
| 6 | インストールと動作状況の診断 | `aurora doctor` |
| 7 | [症状別の対処手順](#困ったとき) | `aurora help` |
| 8 | [テレビに画面全体を映す](docs/guide.md#テレビに画面全体を映す) | `aurora cast` |
| 9 | Debian から YouTube と Wikipedia への接続を検査 | `aurora net` |
| 10 | 標準の PRoot で Firefox の文字描画を検査 | `aurora net --firefox` |
| 11 | Firefox 対応デスクトップだけを起動 | `bash firefox.sh --desktop` |
| 12 | Firefox 対応デスクトップで YouTube も開く | `bash firefox.sh` |
| 13 | Android 版 Chrome で Codex にログイン | `bash start.sh dev phone` |
| 14 | [24時間AI自律稼働](#24時間ai自律稼働) | `aurora auto` |
| 15 | [クラスタ管理](#クラスタ管理) でこの端末の GPU を測定 | `aurora cluster` |

11 と 12 は描画検査が両方とも `FONT` になる ARM64 端末向けです。Termux 標準の PRoot が 5.1.107.80 の場合に、端末上で [Firefox 専用の PRoot 5.1.107.96](docs/guide.md#描画検査で両方とも-font-になる場合) をビルドします。

2、3、4、11、12 はセーフモードで起動します。Termux に `[4/4]` と出たら自分で Termux:X11 を開いてください。メニューを閉じるには 0 を入力します。

## 操作

<p align="center">
  <a href="docs/search.png"><img src="docs/search.png" width="72%" alt="アプリ検索で terminal と入力した画面"></a>
  <a href="docs/compact.png"><img src="docs/compact.png" width="23.44%" alt="横幅 420 ピクセルの軽量モード"></a>
</p>

虫眼鏡をタップして `terminal` と入力し、<kbd>Enter</kbd> を押すとターミナルが開きます。ファイルを開きたいときは `finder` でも検索できます。結果はスクロールできます。通常モードでは Page Up と Page Down にも対応しています。

右上の ↓ は受信、↑ は送信です。Termux 全体の通信速度を毎秒更新します。数字をタップすると直近60秒の最大受信速度も分かります。[表示の読み方と Firefox の速度設定](docs/guide.md#firefox-の速度と通信量)

| | タッチ操作 | キーボード |
| :---: | --- | --- |
| <img src="desktop/icons/search.svg" width="30" alt="検索"> | Dock の格子でアプリを検索 | <kbd>Super</kbd> + <kbd>Space</kbd> |
| <img src="desktop/icons/files.svg" width="30" alt="ファイル"> | 青い顔をタップしてファイルを開く | <kbd>Super</kbd> + <kbd>E</kbd> |
| <img src="desktop/icons/youtube.svg" width="30" alt="YouTube"> | 赤い再生ボタンで [Aurora 内に YouTube を開く](docs/guide.md#aurora-内で-youtube-を見る) | アプリ検索で `youtube` |
| <img src="desktop/icons/cast.svg" width="30" alt="テレビ"> | 左上の山から [テレビに映す…](docs/guide.md#テレビに画面全体を映す) を選ぶ | アプリ検索で `cast` |
| <img src="desktop/icons/terminal.svg" width="30" alt="ターミナル"> | 黒いアイコンでターミナルを開く | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>T</kbd> |

表の Super キーを使うショートカットは通常モード用です。Android が Super キーを受け取る場合は、<kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Space</kbd> でも検索できます。画面キーボードは Termux:X11 で Android の「戻る」を使って呼び出します。

<details>
<summary><strong>Dock、壁紙、ウインドウの使い方</strong></summary>

[![右上のコントロールセンターで壁紙、Dock、ステージを変更](docs/controls.png)](docs/controls.png)

Dock の下の点は起動中の印です。通常モードでは、ポインターを近づけるとアイコンが順に拡大します。右クリックでウインドウを選べます。

右上のコントロールセンターで、夜の壁紙や小さい Dock に切り替えられます。通常モードの「ステージ」は初期設定ではオフです。オンにすると、アプリのアイコンとウインドウ名を左側に表示します。青い点は作業中、黄色い線は最小化中の印です。

通常モードでアプリを2つ並べるには、左上のアプリ名を押し、片方を「左半分に配置」、もう片方を「右半分に配置」にします。作業スペースが縦長のときは上下に分けられます。

上の「ファイル」「移動」などは Aurora 共通のメニューです。Thunar 独自のメニューは、ウインドウ左上の三本線から開きます。

</details>

<details>
<summary><strong>Fold の内側と外側で使うには</strong></summary>

Termux:X11 の「Preferences → Output → Display resolution mode」で `native` を選ぶと、X11 の解像度が画面に追従します。Aurora は X11 の幅と高さを見て、メニューバーや Dock を調整します。画面が欠けたままなら、右上のコントロールセンターで「画面に合わせる」を選んでください。

Fold を開いたりキーボードを閉じたりして画面が広がると、Aurora が縮めたウインドウを元の大きさに戻します。自分で位置やサイズを変えた場合は、その操作を優先します。

横幅が狭くなると Aurora は上部のメニューを減らし、Dock のアイコンがすべて入るように縮めます。[検索途中の文字は開閉後も残ります](docs/cover-search.png)。上の縦長の画像は 420 × 860 の軽量モードです。

</details>

<details>
<summary><strong>ブラウザを使う</strong></summary>

<p align="center">
  <a href="docs/safe.png"><img src="docs/safe.png" alt="セーフモードのメニュー" width="48%"></a>
  <a href="docs/browser.png"><img src="docs/browser.png" alt="Firefox の起動画面" width="48%"></a>
</p>

Dock の左から3番目のコンパスは、標準で Debian の Firefox ESR を開きます。タブが落ちる場合は、セーフモードなら左上の山のアイコン、通常モードならコンパスの右クリックから「Firefox（互換）」を試せます。

専用版の PRoot で使う Firefox と YouTube の互換モードでは、JavaScript の JIT（実行時コンパイル）を有効にしました。更新後にタブが落ちる場合は、ログアウトして Termux で `AURORA_FIREFOX_SPEED=0 aurora` を実行すると、今回だけ以前の設定に戻せます。

セーフモードで記事を読みたいときは、左上の山から「軽量ブラウザ（Links2）」を選びます。検索欄には JavaScript が不要な DuckDuckGo Lite を使います。Google で更新を求められたら、<kbd>G</kbd> キーで `https://lite.duckduckgo.com/lite/` を開いてください。Links2 では YouTube の動画を再生できません。

YouTube はコンパスの右隣の赤い再生ボタンから開きます。普段の Firefox とは別のウインドウと設定で、YouTube 公式サイトを表示します。Termux から直接起動するには、Aurora を終了して `aurora youtube` を実行し、`[4/4]` が出たら Termux:X11 を開いてください。旧版に音声出力用のパッケージを追加するには [通常の更新](#更新) が必要です。

`aurora net` で YouTube が `HTTP 200` でもタブが落ちる場合は、[Firefox の名前解決と文字描画を個別に確認](docs/guide.md#名前解決と文字描画を別々に試す) できます。Termux の別タブで `aurora net --firefox` を実行すると、外部のページを開かずにテスト文字を描きます。

両方とも `FONT` になる ARM64 端末で PRoot 5.1.107.80 を使っている場合は、[Firefox 用の起動スクリプト](docs/guide.md#描画検査で両方とも-font-になる場合) を試せます。起動メニューの 11 ならデスクトップだけ、12 なら YouTube も開きます。Termux 標準の PRoot はそのまま残ります。

メニューの 12 で `child-signal=31` や再検査の `errno=38` が出た場合は、Aurora を終了して Termux で次のコマンドを実行してください。以前の版で `EXIT` が 2 回出た場合も同じです。

```bash
cd ~/termux-aurora && git pull --ff-only && bash firefox.sh
```

更新後の初回に専用版を作り直します。Google Play 版では最初から [スレッド作成時のエラーに対応した設定](docs/guide.md#child-signal31-が出たとき) で検査します。`[4/4]` が出たら Termux:X11 を開いてください。Aurora 内の Firefox で YouTube 公式サイトを開きます。

検査に失敗したら、問い合わせには `FF2` で始まる結果を使えます。修正版が出たら、その画面で Enter を押すと GitHub から更新を取得して再検査します。終了するには `q` を入力して Enter を押します。

`bash firefox.sh` でページが表示できたら、[通常起動にも同じ設定を保存](docs/guide.md#通常起動で専用版を使う) できます。Aurora からログアウトし、Debian シェルも閉じてから Termux で一度だけ実行します。

```bash
cd ~/termux-aurora && git pull --ff-only && bash firefox.sh --enable && aurora
```

次回からは `aurora` だけで起動します。コンパスはスタートページ、赤い再生ボタンは YouTube を開きます。2 つのウインドウは同じ互換設定を使い、履歴とログイン状態は別々に保存します。今回だけ標準の PRoot と元の Firefox の設定で開くには `aurora --stock` を使います。

ログアウト後に `aurora youtube --compat` で [YouTube の互換モード](docs/guide.md#youtube-のタブが落ちるとき) を試せます。以前の履歴やログイン状態は引き継ぎません。

ブラウザや YouTube のために Android アプリを追加する必要はありません。起動メニューの 4、11、12 で Firefox が失敗しても、Android 版 Chrome には切り替わりません。[ブラウザの使い分け](docs/guide.md#ブラウザの起動)

</details>

## AI 開発

Firefox の認証画面が重いときは、Galaxy の Chrome で Codex にログインできます。開いている認証用の窓と「Codex Login」を閉じ、Termux の新しいセッションで次を実行してください。Aurora は起動したままで構いません。

```bash
cd ~/termux-aurora && git pull --ff-only && bash start.sh dev phone
```

Chrome で ChatGPT にログインして接続を許可します。Termux に「Codex ログイン済み」と出たら、Aurora Dev 右上の「再確認」を押してください。[Chrome が開かないときの対処](docs/guide.md#ログインと並行作業)

Aurora に Codex を入れてある場合は、Aurora からログアウトして Debian のシェルも閉じ、Termux で次の 1 行を実行します。Firefox の設定を残したまま開発モードを更新します。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --dev-only && aurora dev
```

初めて使う場合は [Aurora をインストール](#インストール) し、ログアウトしてから Termux で `aurora dev install codex` を実行します。Claude Code も使うなら `aurora dev install` で両方入ります。tmux は標準で入っているので、cmux は不要です。

起動ログに `[4/4]` が出たら Termux:X11 を開きます。次回からは `aurora dev` だけで起動します。デスクトップを開いているときは左上の山から「AI 開発」を選びます。

初回は Aurora Dev の「ログイン」を押します。Aurora 内の Firefox が自動で開くので、ChatGPT にログインして Codex への接続を許可してください。認証が済むと Aurora Dev に戻ります。「Codex × 2」などから始めた場合はそのまま作業用の端末が開きます。Firefox が使えないときは [デバイスコードに切り替える](docs/guide.md#ログインと並行作業) こともできます。

作業フォルダを選んで、次のどちらかを押します。

| ボタン | 画面下のタブ | 使い方の例 |
| --- | --- | --- |
| Codex × 2 | Codex、Review、Bash | Codex に実装を頼み、読み取り専用の Review に差分を確認してもらう |
| Codex ＋ Claude | Codex、Claude、Bash | Codex に不具合の修正を、Claude に再現条件の調査を頼む |

タブ名をタップして切り替え、それぞれに指示します。起動しただけでは AI 同士は会話しません。1 回の依頼で分担から結果の取りまとめまで任せるなら、単独の「Codex」で [サブエージェント](https://developers.openai.com/codex/subagents/) を使うように頼めます。

Codex の動作を確かめるには、Termux で `aurora dev verify codex` を実行します。初期画面、Codex のシェル、ファイルモードを個別に検査します。ログインは不要です。

**「マウントを隔離できません」と出たら**、その下の `codex files` を見てください。`OK` なら「AI 開発」で作業フォルダを選び「Codex ファイル」を押します。Termux では `aurora dev files` で Debian の `~/Projects/AuroraFiles` を開けます。シェルを使わずにコードを読み、変更案を作れます。`/exit` で終了後、差分を確認して保存するファイルだけ `y` を入力します。[ファイルモードの使い方と制限](docs/guide.md#codex-ファイルモード)

ログイン後は `aurora dev live codex` で一時ファイルを読ませ、返答が中身と一致するか試せます。`y` で開始すると利用枠を消費し、料金が発生する場合があります。

[Fold での動作確認と失敗した場合の対処](docs/guide.md#fold-での動作確認) · [個別インストール、プロジェクトの準備と並行作業](docs/guide.md#ai-開発)

## 24時間AI自律稼働

寝る前に依頼を登録しておくと、Aurora が順番に Codex を呼び、翌朝に差分を確認できます。Firefox と Termux:X11 は閉じたままで構いません。画面を消した後も Android が処理を続けるかどうかは端末によります。

既存の Aurora はデスクトップと Debian シェルを閉じてから、Termux で次を実行します。次回は `aurora auto` だけで開けます。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --dev-only && aurora auto
```

まず **10** で ChatGPT のログインと利用枠を確認します。未導入なら 12 で Codex を入れ、11 でログインしてください。1 で依頼を登録し、7 で1件だけ試します。5 で結果と差分を確認し、保存する変更だけに `y` を入力してください。

常駐は 2 で開始、3 で状況確認、6 で停止します。メニューを 0 で閉じても待機は続きます。起動直後と待機中の5分ごとに依頼を確認します。依頼がなければモデルを呼びません。使用率が90%以上、または枠を確認できない場合、新しい作業を始めません。実行中の消費には上限を設定できません。

[画面オフでの確認、Hermes の導入、Telegram からの依頼、再起動の設定](docs/auto.md)

## クラスタ管理

まずは手元の Android 1台で GPU の演算速度を測れます。Termux で `aurora cluster` を実行してください。Aurora の起動中は左上の山から「クラスタ管理」を選ぶか、`gpu` で検索します。「5秒テスト」で平均速度を確認し、「30秒テスト」で序盤と終盤を比較できます。

Termux に Python があれば、Aurora をインストールせずに測定だけ試せます。Python がない場合は `pkg install python` で追加してから、最新版のリポジトリで実行してください。

```bash
cd ~/termux-aurora && bash start.sh cluster bench
```

測定には OpenGL ES 3.1 以上が必要です。ほかの端末への接続や結果の送信は行いません。[測定値の読み方と履歴](docs/guide.md#この端末の-gpu-を測る)

## 自宅サーバー

デスクトップを開かずにサービスを試すには、[インストール](#インストール) の最後の `bash install.sh && aurora` を `bash install.sh && aurora shell` に変えてください。シェルだけなら Termux:X11 の APK は不要です。現時点のインストーラーは Debian の GUI パッケージも導入します。

インストール済みなら Termux で `aurora shell` を実行します。Debian のプロンプトが出たら、次の例でテスト用のページを配信できます。

```bash
demo=$(mktemp -d) &&
printf '%s\n' 'Hello from Aurora' > "$demo/index.html" &&
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$demo"
```

同じ Android のブラウザで [http://127.0.0.1:8080/](http://127.0.0.1:8080/) を開き、`Hello from Aurora` と表示されたら成功です。停止は Ctrl+C、Debian の終了は `exit` です。

この例は端末内での動作確認用です。家庭内 LAN やインターネットには公開しません。別の端末で動かす場合は、Git などでコードを移して手動で起動します。ファイル同期と再起動後の自動復旧は今後の課題です。[Android の省電力機能](https://developer.android.com/training/monitoring-device-state/doze-standby) やプロセス終了の影響があるため、無人での連続稼働は検証中です。

## 困ったとき

起動中なら Termux の左端から右へスワイプし、「New session」で別タブを開いて `aurora doctor` を実行します。どの症状でも、作業を保存してからログアウトや再起動をしてください。

| 症状 | 最初に確認すること | オフラインの手順 |
| --- | --- | --- |
| `aurora: command not found` | clone 先で `bash start.sh doctor` 。未導入なら `bash install.sh` | `bash start.sh help install` |
| 黒い画面に × だけ | Termux に戻り `[4/4]` を確認。次回はメニューの 2 を選択 | `aurora help black` |
| Fold を開いても画面が半分 | 左上の山から「画面に合わせる」を選択 | `aurora help fold` |
| Firefox のタブが落ちる | 別タブで `aurora net` を実行し、[回線とブラウザの問題を切り分ける](docs/guide.md#firefox-のタブが落ちるとき) | `aurora help browser` |
| テレビが見つからない | Galaxy の Smart View を開く。Google Cast 対応機なら `aurora cast home` も試す | `aurora help cast` |
| 動画が無音 | 動画の再生中に別タブで `aurora doctor` を実行 | `aurora help audio` |
| 開発ツールが見つからない | `aurora dev doctor` で起動できるツールを確認 | `aurora help dev` |

`aurora` コマンドが使えないときは、clone 先で `bash start.sh help black` のように実行できます。診断やヘルプは再インストールや設定の初期化を行いません。[起動ログの読み方と詳しい手順](docs/guide.md#黒い画面にカーソルだけ出る)

## 端末に合わせる

いったんログアウトして、Termux から起動し直してください。

| こんなとき | 起動コマンド |
| --- | --- |
| アイコンの拡大や半透明の描画が重い | `aurora --lite` |
| 文字やアイコンがぼやける | [高精細表示](docs/guide.md#文字やアイコンがぼやける) を使う `aurora --hidpi` |
| 文字を大きくしたい | `aurora --dpi 144` |
| 自分で Termux:X11 に切り替えたい | `aurora --manual` で起動して `[4/4]` を待つ |
| `[3/4]` から先に進まない | `aurora --safe` で簡易版の Dock とターミナルを使う |
| `[4/4]` まで進んだのにカーソルしか見えない | `aurora --legacy --lite` |
| 赤と青が入れ替わっている | `aurora --bgra` |

`--hidpi` を付けると Termux:X11 に `native` と `nearest` を保存します。この設定は終了後も残ります。DPI の標準は通常 110、高精細表示では 144 です。 `--dpi` で 90〜192 を指定できます。起動できないときは `aurora doctor` で確認できます。

[日本語入力の設定](docs/guide.md#日本語入力) · [トラブル対処](docs/guide.md#起動で困ったら) · [バックアップと削除](docs/guide.md#バックアップと削除)

## 仕組み

[インストーラー](install.sh) が [proot-distro](https://github.com/termux/proot-distro) で `aurora` という名前の Debian 環境を作り、Termux の `$PREFIX/bin/aurora` に起動コマンドを置きます。管理外の同名環境やコマンドを見つけたら、上書きせずに止まります。

[Python と GTK 3 で書いたデスクトップ](desktop/shell.py) が Dock と上部メニューを描き、Xfwm がウインドウを管理します。日本語表示と日本時間を標準にして、Thunar、Firefox ESR、Mousepad、Ristretto、Xfce Terminal をインストールします。

<details>
<summary><strong>Debian のシェル、ファイル共有、互換性</strong></summary>

`aurora shell` で一般ユーザーのシェル、`aurora root` で Debian のパッケージ管理用シェルを開けます。Android の root 権限は得られません。

標準では Termux のホームや Android の共有ストレージをマウントしません。PRoot はセキュリティ上の隔離を保証しないため、信頼できるコードだけを実行してください。

Aurora で動くのは Linux アプリです。macOS 専用アプリは動きません。GTK 4 や独自のタイトルバーを使うアプリでは、ボタンの配置や配色が異なる場合があります。

</details>

## 更新

クラスタ管理、Firefox の起動設定、通信速度メーターを更新するには、Aurora からログアウトし、Debian のシェルも閉じてから Termux で実行します。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only && aurora
```

`--desktop-only` は Termux と Debian のパッケージを更新しません。保存済みの PRoot 設定や Firefox の履歴、ログイン状態は残ります。追加の APK は不要です。

「先に bash install.sh を実行してください」と表示された場合や、必要なパッケージも含めて更新する場合は、次を実行します。既存の Xfce 設定は残ります。インストーラーは別の場所で新しいデスクトップを組み立て、検査に通ってから切り替えます。

```bash
cd "$HOME/termux-aurora" && git pull --ff-only && bash install.sh
```

## 開発に参加する

見た目を変えるなら、[Dock の並び](desktop/model.py)、[ウインドウのボタン](desktop/theme/build.py)、[壁紙](desktop/coast.svg) から触れます。[カスタマイズガイド](docs/guide.md#見た目を変える) に変更箇所と [テストの実行方法](docs/guide.md#開発用テスト) をまとめました。

実機で試した結果は [Issue](https://github.com/piyonakajima/termux-aurora/issues/new) へ。端末名、Android のバージョン、Termux:X11 の解像度、起動コマンドがあると再現しやすくなります。スクリーンショットやログは個人情報を除いてから添付してください。
