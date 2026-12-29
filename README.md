# Termux Aurora

Android の Termux から `aurora` と打つと、Debian のデスクトップが開きます。macOS のような半透明の Dock とメニューバー、左上の赤・黄・緑のボタンを、Xfwm と GTK 3 で作りました。Android 端末の root 化は不要です。

![昼の壁紙と Dock、Thunar のホームフォルダー](docs/desktop.png)

[Debian 13 の仮想ディスプレイで撮影](https://github.com/piyonakajima/termux-aurora/actions/runs/52441755754)した画面です。[アプリ検索](docs/search.png) と [縦長の軽量モード](docs/compact.png) も確認できます。Galaxy 実機での起動は未確認です。

## 最初の起動

[Termux](https://github.com/termux/termux-app#installation) と [Termux:X11](https://github.com/termux/termux-x11/releases/tag/nightly) を Android に入れます。すでに Termux を使っている場合はそのまま使ってください。Termux:X11 は `termux-x11-default-release.apk` を選びます。

Termux を開き、次のコマンドを実行します。Debian 本体、日本語フォント、Firefox などをダウンロードするので、初回は Wi-Fi と数 GB の空き容量を用意してください。

```bash
pkg update && pkg install -y git
cd "$HOME" && git clone https://github.com/piyonakajima/termux-aurora.git
cd "$HOME/termux-aurora" && bash install.sh && aurora
```

2 回目からは Termux で `aurora` を実行します。画面が切り替わらなければ、Android のアプリ一覧から Termux:X11 を開きます。終了時はファイルを保存し、左上の山のマークから「ログアウト」を選んでください。

## Fold での操作

内側の画面では、まず Termux:X11 の解像度を横幅 1280〜1440 相当にしてみてください。画面の広さに合わせて Dock のアイコンを縮小し、上部のメニューを一部隠します。Android の開閉で X11 の画面サイズも変わる設定が必要です。外側の画面では右上のスイッチから Dock を小さくできます。

| やりたいこと | 操作 |
| --- | --- |
| アプリを探す | 虫眼鏡、Dock のカラフルな格子、または Super + Space。Ctrl + Alt + Space も使えます |
| ウインドウを切り替える | Dock のアイコンをタップ。複数あるときは右クリックか「ウインドウ」メニュー |
| ターミナルを開く | Dock の黒いアイコン、または Ctrl + Alt + T |
| 壁紙を夜の配色にする | 右上のスイッチをタップし、壁紙を変更 |
| ソフトキーボードを出す | Termux:X11 で Android の戻る操作 |
| 軽量モードで起動する | `aurora --lite` で透明効果とアイコンの拡大をオフ |
| 文字を大きくする | `aurora --dpi 144` で起動。指定範囲は 90〜192、標準は 110 |

ファイル管理アプリ Thunar のメニューは、ウインドウ左上の三本線から開けます。上部の「ファイル」や「移動」は Aurora 共通のメニューです。アプリ固有の操作は各ウインドウに残ります。GTK 4 や独自のタイトルバーを使うアプリでは見た目が異なります。macOS 専用アプリは動きません。

## 何をインストールするか

[proot-distro](https://github.com/termux/proot-distro) で `debian:trixie` を `aurora` という名前で作り、Termux の `$PREFIX/bin/aurora` に起動コマンドを置きます。同名の管理外コンテナやコマンドがある場合は上書きせずに止まります。Debian 内では一般ユーザー `aurora` で起動します。時刻は日本時間です。

Xfwm、xfsettingsd、Python 製のデスクトップを起動します。ファイル管理は Thunar、ブラウザは Firefox ESR、メモは Mousepad、写真は Ristretto です。Termux のホームや Android の共有ストレージは標準でマウントしません。PRoot はセキュリティ上の隔離を保証しません。信頼できるコードだけを実行してください。

`aurora shell` で Debian の一般ユーザー、`aurora root` でパッケージ管理用のシェルを開けます。Android の root 権限は得られません。

## 更新

デスクトップと Debian のシェルを終了し、Termux から実行します。初回のテーマ設定はプロファイルに保存し、次回以降の変更を残します。

```bash
cd "$HOME/termux-aurora" && git pull --ff-only && bash install.sh
```

詳しくは [トラブル対処とカスタマイズ](docs/guide.md) を参照してください。
