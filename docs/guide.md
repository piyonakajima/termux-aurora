# トラブル対処とカスタマイズ

## 黒い画面にカーソルだけ出る

黒い画面の中央に「×」が出ている場合は、X11 のカーソルまでは描画できています。Aurora の準備が済んでいるかを確認してから、描画方式を変えてみてください。

1. Android のアプリ一覧から **Termux** に戻ります。デスクトップを起動しているタブでは入力を待ち受けません。画面の左端から右へスワイプして「New session」を開きます。
2. 新しいタブで `aurora doctor` を実行します。「メニューバーと Dock があります」と出たら、X11 上には Aurora のウインドウがあります。見えない場合は [Termux:X11 が案内している互換描画](https://github.com/termux/termux-x11#running-graphical-applications) を試します。
3. 作業を保存して、左上の山のマークからログアウトします。操作できない場合に限り、未保存の作業が失われる可能性を確認してから、起動したタブで Ctrl + C を一度押します。入力待ちに戻ったら次を実行します。

```bash
aurora --legacy --lite
```

`--legacy` は Termux:X11 の描画方式を切り替えます。`--lite` はウインドウの合成とアイコンの拡大を止めます。画面が出たら、次回は `aurora --legacy` だけで半透明の Dock を試せます。

### 起動ログの見方

| 最後の表示 | どこまで進んだか |
| --- | --- |
| `[1/4]` | Debian 内から X11 への接続を開始 |
| `[2/4]` | X11 に接続し、ウインドウ管理の起動を開始 |
| `[3/4]` | 壁紙と Dock の読み込みを開始 |
| `[4/4]` | Aurora がデスクトップを作成。Termux:X11 で実際の表示を確認 |

旧版には番号がありません。`Successfully activated service 'org.xfce.Xfconf'` は設定サービスが起動したという通知です。デスクトップの表示完了までは確認できません。

旧版で Ctrl + C を押しても終了せず、ほかに動かしている Termux の作業がない場合は、Android の「設定」から「アプリ」を開き、Termux と Termux:X11 をそれぞれ「強制停止」してから Termux を開き直します。**強制停止するとほかのセッションも終了します。** ストレージやデータを消去する必要はありません。更新するには次を実行します。

```bash
cd "$HOME/termux-aurora" &&
git pull --ff-only &&
bash install.sh &&
aurora --legacy --lite
```

## 起動で困ったら

Termux で `aurora doctor` を実行すると、Debian 側の依存パッケージやテーマ、X11 のソケットを確認します。Android の制限でアプリを検出できない場合もあります。まず Termux:X11 を直接開いてみてください。

| 症状 | 試すこと |
| --- | --- |
| 黒い画面にポインターだけ見える | いったん終了して `aurora --legacy` |
| 赤と青が逆に見える | `aurora --bgra` |
| 動きが重い | `aurora --lite` で再起動し、Termux:X11 の解像度も下げる |
| 突然終了する | Android がバックグラウンドのプロセスを停止した可能性があります。同時に開くアプリとブラウザのタブを減らしてください |
| `--shared-x11` が見つからない | Termux 側で `pkg update && pkg upgrade` を実行し、`bash install.sh` を再実行 |
| `:1` が使用中 | すでに開いた Termux:X11 を確認。別の X11 サーバーを使っていれば、そちらで作業を保存してから終了 |
| 途中でインストールが止まった | 同じディレクトリで `bash install.sh` を再実行。dpkg の修復を求められた場合だけ `proot-distro login aurora --isolated -- dpkg --configure -a` を実行してから再試行 |

`aurora --lite --legacy --dpi 120` のように引数をまとめても使えます。Android で Termux:X11 だけ閉じると、Linux 側のプロセスが残ることがあります。基本は Aurora のログアウトを使ってください。反応がない場合は、未保存の変更が失われる可能性を確認して、起動した Termux で Ctrl + C を押します。

## 日本語入力

標準で日本語フォントと日本語表示を入れています。物理キーボードから Linux 側でかな漢字変換を使いたい場合は、追加で Fcitx 5 と Mozc を設定できます。端末によって Android 側がキーを先に受け取るため、実機での確認が必要です。

Termux で `aurora root` を開き、Debian の管理用シェルで実行します。

```bash
apt-get update
apt-get install -y fcitx5 fcitx5-mozc fcitx5-config-qt fcitx5-frontend-gtk3
exit
```

次に Termux で `aurora shell` を開き、一般ユーザーで自動起動を有効にします。

```bash
mkdir -p ~/.config/aurora
touch ~/.config/aurora/ime
exit
```

デスクトップを開き直し、ターミナルから `fcitx5-configtool` を起動して Mozc を追加します。自動起動を止めるには、一般ユーザーのシェルで `rm -f ~/.config/aurora/ime` を実行します。

## 見た目を変える

| 変更箇所 | ソース |
| --- | --- |
| 壁紙の曲線 | [coast.svg](../desktop/coast.svg) |
| 夜の配色、Dock の並びとサイズ | [model.py](../desktop/model.py) |
| パネル、検索画面、Dock のスタイル | [shell.css](../desktop/shell.css) |
| ウインドウのボタンと枠 | [theme/build.py](../desktop/theme/build.py) |
| アプリの配色やサイドバー | [theme/gtk.css](../desktop/theme/gtk.css) |
| フォルダーの絵 | [folders/build.py](../desktop/folders/build.py) |
| 初回の Xfce 設定 | [defaults.py](../desktop/defaults.py) |

編集後はログアウトしてから Termux で `bash install.sh` を実行します。既存の Xfce 設定ファイルは初期化しません。デスクトップでテーマを変えた場合は「外観」と「ウィンドウマネージャー」の両方で Aurora を選び直してください。

## 開発用テスト

`bash tests/host.sh` は Termux と PRoot のコマンドを模擬し、再インストール、起動引数、競合の検出、終了処理を確認します。`python3 tests/preview.py` は [デザインの参考図](preview.svg)を生成します。README の画像は仮想ディスプレイ上で撮影しています。

Docker がある Linux マシンでは、使い捨ての Debian でパッケージの導入から仮想 X サーバー上の起動と操作までテストできます。Android 上の PRoot や端末の描画ドライバーのテストは別に必要です。

```bash
docker run --rm -v "$PWD:/src:ro" debian:trixie bash /src/tests/debian.sh
```

## バックアップと削除

作業を保存してログアウトし、Termux でバックアップを作れます。バックアップには個人ファイルやブラウザのデータが含まれるので、公開リポジトリには置かないでください。

```bash
cd "$HOME"
proot-distro backup aurora --output "aurora-$(date +%Y%m%d-%H%M%S).tar.gz"
```

環境を削除する場合のみ、バックアップ先と内容を確認してから次を実行します。Debian 内で作成したファイルも消えます。Termux と Termux:X11、取得済みのソースは残ります。

```bash
proot-distro remove aurora && rm -f "$PREFIX/bin/aurora"
```
