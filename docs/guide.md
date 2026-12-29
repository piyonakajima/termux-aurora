# トラブル対処とカスタマイズ

## 黒い画面にカーソルだけ出る

まず Termux に戻って、起動したタブの最後の行を見ます。Termux が裏に回ると [Android が CPU 時間を減らすことがあります](https://github.com/termux/termux-x11#avoiding-slowdowns)。Termux を手前に出すか、Termux:X11 と分割表示にして、起動ログが進むか確認してください。

| 起動ログ | 次に試すこと |
| --- | --- |
| `[1/4]` | Debian から X11 に接続中です。接続エラーが出たら Termux:X11 を開けるか確認します。 |
| `[2/4]` | X11 に接続済みです。ウインドウマネージャーの起動を待ちます。 |
| `[3/4]` | メニューバーと Dock の準備中です。Termux を手前に出しても進まない場合は、下のセーフモードを試します。 |
| `[4/4]` | Termux:X11 に切り替えます。黒いままなら、下の手順でウインドウの有無を確認します。 |

### 起動したまま確認する

Termux の左端から右へスワイプして「New session」を開き、 `aurora doctor` を実行します。デスクトップを起動したタブは起動中にコマンドを受け付けません。

「メニューバーと Dock は揃っていません」と出た場合、X11 に接続できてもデスクトップの準備が終わっていません。 `Successfully activated service 'org.xfce.Xfconf'` は設定サービスの起動通知です。通常モードで `[3/4]` の後に時間がかかると、処理中の Python ファイル名と行番号が一度表示されます。

「メニューバーと Dock があります」と出たら、X11 上に両方のウインドウが存在します。黒い画面が続く場合は、次回の起動時に [Termux:X11 の互換描画](https://github.com/termux/termux-x11#running-graphical-applications) を指定します。

```bash
aurora --legacy --lite
```

`--lite` はウインドウの合成とアイコンの拡大を止めます。Termux を手前に出すと起動が進む機種では、 `aurora --manual` で起動して `[4/4]` の後に Termux:X11 を開けます。

### セーフモードで起動する

作業を保存して、左上の山のアイコンからログアウトします。操作できないときに限り、未保存の作業が失われる可能性を確認して、**起動したタブ**で Ctrl + C を一度押します。入力待ちに戻ったら実行します。

```bash
aurora --safe
```

旧版から更新する場合は、デスクトップと Debian のシェルを終了してから次を実行します。インストーラーは既存の Debian とホームを引き継ぎます。

```bash
cd "$HOME/termux-aurora" &&
git pull --ff-only &&
bash install.sh &&
aurora --safe
```

Termux で `[4/4]` を確認してから、自分で Termux:X11 を開きます。青い背景と文字が先に現れ、壁紙とアイコンが続きます。Dock の黒い端末アイコンで xterm が開けば、Linux のシェルを使えます。

![セーフモードのメニュー。Firefox と「画面に合わせる」を選べる](safe.png)

[Debian の仮想ディスプレイで撮影した起動画面](https://github.com/piyonakajima/termux-aurora/actions/runs/52448857271) です。画面の幅によってアイコンの大きさが変わります。

セーフモードでは Openbox と Tk が画面を作ります。Xfwm、GTK、セッション D-Bus の初期化を待たずに起動し、 `--legacy` と `--manual` を含みます。検索の対象は Dock のアプリです。通常版のキーボード操作の一部は使えません。通常版に戻すには、左上からログアウトして `aurora` を実行します。

### Fold を開くと右側が黒い

セーフモードでは X11 に現在の画面サイズを問い合わせます。サイズが変わると、壁紙とメニューバーを描き直し、Dock を中央に移します。

左上の山のアイコンから「画面に合わせる」を押すと、X11 が認識している幅と高さが表示されます。狭い幅のままなら、Termux:X11 の「Preferences → Output → Display resolution mode」を [`native` に設定](https://github.com/termux/termux-x11/blob/master/lorie/src/main/res/xml/preferences.xml) します。通常の起動では Termux:X11 の解像度設定を変更しません。

### 文字やアイコンがぼやける

Fold を開いた状態で、左上の山のアイコンからログアウトします。セーフモードで画面をくっきり表示したい場合は Termux で次を実行してください。

```bash
aurora --safe --hidpi
```

`--hidpi` は [Termux:X11 の設定コマンド](https://github.com/termux/termux-x11#changing-dumping-and-restoring-preferences-from-commandline) で、解像度を `native` に、拡大縮小時のフィルターを `nearest` に変更します。設定はほかの X11 セッションでも有効です。元に戻すには Termux:X11 の「Preferences → Output」で以前の値を選び直してください。設定を確認できないと表示されたら、同じ画面で「Display resolution mode」を `native` にしてください。

アプリの文字が小さければ、次の起動時に `aurora --safe --hidpi --dpi 168` と指定します。 `--dpi` は文字の大きさを変えます。解像度を変えずに文字を大きくするには `aurora --safe --dpi 144` を使います。

### ブラウザの起動

セーフモードでは、Dock の左から3番目のコンパスを押すと Firefox ESR が起動します。すでに開いている場合は、そのウインドウを手前に出します。

Firefox の画面が出る前にコンパスをもう一度押すか、右クリックすると、軽量ブラウザの Links2 が開きます。Firefox の終了や起動の遅れで12秒たってもウインドウが見つからない場合も、Links2 を開きます。起動中の Firefox は強制終了しないため、あとから開くことがあります。

![Firefox で開いた Aurora Start と検索欄](browser.png)

どちらも最初にローカルの「Aurora Start」を表示します。検索ボタンを押すと入力した語句を Google に送ります。Links2 で URL を指定するには G キーを押してください。JavaScript を必要とするサイトには Firefox を使ってください。

### Firefox のタブが落ちるとき

「Gah. Your tab just crashed.」は Firefox のタブが異常終了したときの表示です。Aurora は [PRoot-Distro 5.10.3 の共有メモリ対策](https://github.com/termux/proot-distro/releases/tag/v5.10.3) を古い環境でも使えるよう、起動時に `MOZ_SHM_NO_SEALS=1` を設定します。タブだけが落ちた場合は Links2 へ自動で切り替わりません。Links2 は YouTube の動画再生には向きません。

Android 版 Chrome が入っていれば、次の起動時に専用のメニューを追加できます。

```bash
aurora --safe --hidpi --android
```

<p align="center">
  <a href="hidpi.png"><img src="hidpi.png" width="76%" alt="高精細表示の Aurora メニューで YouTube（Android）を選択"></a><br>
  <sub><a href="https://github.com/piyonakajima/termux-aurora/actions/runs/52452707680">Debian の仮想ディスプレイで撮影</a>（2048 × 1800、144 DPI）</sub>
</p>

Termux に `[4/4]` が出たら Termux:X11 を開き、左上の山のアイコンから「Chrome（Android）」か「YouTube（Android）」を選んでください。Android 側の別アプリに切り替わります。開かない場合は Termux の左端からスワイプし、「New session」で `aurora youtube` または `aurora chrome` を実行してください。

`--android` はセーフモード専用です。このセッション中は Debian 内のプログラムからも Chrome の起動を要求できます。Termux が受け取るのは Google か YouTube を選ぶ1文字だけです。閲覧中の URL やクリップボードの内容は渡しません。

## 起動で困ったら

Termux で `aurora doctor` を実行すると、Debian 側の依存パッケージやテーマ、X11 のソケットを確認します。Android の制限でアプリを検出できない場合もあります。まず Termux:X11 を直接開いてみてください。

| 症状 | 試すこと |
| --- | --- |
| 黒い画面にポインターだけ見える | [起動ログを確認](#黒い画面にカーソルだけ出る)してモードを選ぶ |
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

Docker がある Linux マシンでは、Debian の仮想ディスプレイで画面サイズの切り替えや 2048 × 1800 のメニュー操作をテストできます。[Firefox のテスト](../tests/page.py) はローカルの HTTP サーバーから新しいタブにページを読み込み、JavaScript で描いたピクセルの色を確認します。Android 版 Chrome の起動と YouTube の動画再生は実機で確認してください。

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
