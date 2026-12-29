<p align="center">
  <img src="docs/aurora.svg" width="100%" alt="Termux Aurora">
</p>

<p align="center">
  <strong>Android で動く、Mac 風の Linux デスクトップ</strong>
</p>

<p align="center">
  <a href="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml"><img src="https://github.com/piyonakajima/termux-aurora/actions/workflows/desktop.yml/badge.svg?branch=main" alt="Desktop checks"></a>
  <a href="#仕組み"><img src="https://img.shields.io/badge/Debian-13-CE4469" alt="Debian 13"></a>
  <a href="#インストール"><img src="https://img.shields.io/badge/Android-No_root-20765D" alt="Android の root 化は不要"></a>
</p>

<p align="center">
  <a href="#インストール">インストール</a> &nbsp;·&nbsp;
  <a href="#操作">操作</a> &nbsp;·&nbsp;
  <a href="docs/guide.md">ガイド</a> &nbsp;·&nbsp;
  <a href="docs/README.en.md">English</a>
</p>

[![Aurora のデスクトップ。左側のステージ、上部の日本語メニュー、左上に赤・黄・緑のボタンが並ぶ Thunar と半透明の Dock](docs/desktop.png)](docs/desktop.png)

Termux に `aurora` と打つと、Android の画面に Debian 13 が開きます。右上のスイッチから「ステージ」をオンにすると、画面の左端に開いているウインドウが並びます。Galaxy Fold を閉じて縦長の画面に切り替えると、ステージが隠れて作業スペースが広がります。

[デスクトップ](https://github.com/piyonakajima/termux-aurora/actions/runs/52465980476) と [セーフモードのメニュー](https://github.com/piyonakajima/termux-aurora/actions/runs/52465980476) は Debian の仮想ディスプレイで撮影しました。Android 実機での動作は検証中です。

## インストール

Android に [Termux](https://github.com/termux/termux-app#installation) と [Termux:X11](https://github.com/termux/termux-x11/releases/tag/nightly) を入れます。Termux:X11 の配布ページで選ぶファイルは `termux-x11-default-release.apk` です。

初回は Wi-Fi と数 GB の空き容量を用意して、**Termux** で実行してください。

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

## 操作

<p align="center">
  <a href="docs/search.png"><img src="docs/search.png" width="72%" alt="アプリ検索で terminal と入力した画面"></a>
  <a href="docs/compact.png"><img src="docs/compact.png" width="23.44%" alt="横幅 420 ピクセルの軽量モード"></a>
</p>

虫眼鏡をタップして `terminal` と入力し、<kbd>Enter</kbd> を押すとターミナルが開きます。ファイルを開きたいときは `finder` でも検索できます。

| | タッチ操作 | キーボード |
| :---: | --- | --- |
| <img src="desktop/icons/search.svg" width="30" alt="検索"> | Dock の格子でアプリを検索 | <kbd>Super</kbd> + <kbd>Space</kbd> |
| <img src="desktop/icons/files.svg" width="30" alt="ファイル"> | 青い顔をタップしてファイルを開く | <kbd>Super</kbd> + <kbd>E</kbd> |
| <img src="desktop/icons/youtube.svg" width="30" alt="YouTube"> | 赤い再生ボタンで [Aurora 内に YouTube を開く](docs/guide.md#aurora-内で-youtube-を見る) | アプリ検索で `youtube` |
| <img src="desktop/icons/terminal.svg" width="30" alt="ターミナル"> | 黒いアイコンでターミナルを開く | <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>T</kbd> |

Android が Super キーを受け取る場合は、<kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Space</kbd> でも検索できます。画面キーボードは Termux:X11 で Android の「戻る」を使って呼び出します。

<details>
<summary><strong>Dock、壁紙、ウインドウの使い方</strong></summary>

[![右上のコントロールセンターで壁紙、Dock、ステージを変更](docs/controls.png)](docs/controls.png)

Dock の下の点は起動中の印です。通常モードでは、ポインターを近づけるとアイコンが順に拡大します。右クリックでウインドウを選べます。

右上のコントロールセンターで、夜の壁紙や小さい Dock に切り替えられます。通常モードの「ステージ」は初期設定ではオフです。オンにすると、アプリのアイコンとウインドウ名を左側に表示します。青い点は作業中、黄色い線は最小化中の印です。

アプリを2つ並べるには、左上のアプリ名を押し、片方を「左半分に配置」、もう片方を「右半分に配置」にします。作業スペースが縦長のときは上下に分けられます。

上の「ファイル」「移動」などは Aurora 共通のメニューです。Thunar 独自のメニューは、ウインドウ左上の三本線から開きます。

</details>

<details>
<summary><strong>Fold の内側と外側で使うには</strong></summary>

Termux:X11 の「Preferences → Output → Display resolution mode」で `native` を選ぶと、X11 の解像度が画面に追従します。Aurora は X11 の幅と高さを見て、メニューバーや Dock を調整します。画面が欠けたままなら、右上のコントロールセンターで「画面に合わせる」を選んでください。

横幅が狭くなると Aurora は上部のメニューを減らし、9 個の Dock アイコンが入るように縮めます。[検索途中の文字は開閉後も残ります](docs/cover-search.png)。上の縦長の画像は 420 × 860 の軽量モードです。

</details>

<details>
<summary><strong>ブラウザを使う</strong></summary>

<p align="center">
  <a href="docs/safe.png"><img src="docs/safe.png" alt="セーフモードのメニュー" width="48%"></a>
  <a href="docs/browser.png"><img src="docs/browser.png" alt="Firefox の起動画面" width="48%"></a>
</p>

Dock の左から3番目のコンパスは、標準で Debian の Firefox ESR を開きます。タブが落ちる場合は、セーフモードなら左上の山のアイコン、通常モードならコンパスの右クリックから「Firefox（互換）」を試せます。

セーフモードで記事を読みたいときは、左上の山のアイコンから「軽量ブラウザ（Links2）」を選びます。Firefox を閉じずに開けます。ウィキペディアは起動ページから直接選べます。

YouTube はコンパスの右隣の赤い再生ボタンから開きます。普段の Firefox とは別のウインドウと設定で、YouTube 公式サイトを表示します。Termux から直接起動するには、Aurora を終了して `aurora youtube` を実行し、`[4/4]` が出たら Termux:X11 を開いてください。旧版からの [更新](#更新) には音声出力用のパッケージの追加も含まれます。

Android 版 Chrome を使う場合は、ログアウト後に Termux で `aurora --safe --android` を実行します。コンパスと上部の「Chrome」が Android 版 Chrome を開くようになります。赤い再生ボタンは引き続き Aurora 内で開きます。[ブラウザの使い分け](docs/guide.md#ブラウザの起動)

</details>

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

デスクトップと Debian のシェルを終了して、Termux で実行します。既存の Xfce 設定は残ります。

```bash
cd "$HOME/termux-aurora" && git pull --ff-only && bash install.sh
```

## 開発に参加する

見た目を変えるなら、[Dock の並び](desktop/model.py)、[ウインドウのボタン](desktop/theme/build.py)、[壁紙](desktop/coast.svg) から触れます。[カスタマイズガイド](docs/guide.md#見た目を変える) に変更箇所と [テストの実行方法](docs/guide.md#開発用テスト) をまとめました。

実機で試した結果は [Issue](https://github.com/piyonakajima/termux-aurora/issues/new) へ。端末名、Android のバージョン、Termux:X11 の解像度、起動コマンドがあると再現しやすくなります。スクリーンショットやログは個人情報を除いてから添付してください。
