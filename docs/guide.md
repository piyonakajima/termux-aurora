# トラブル対処とカスタマイズ

## どこから調べるか

Termux で `cd "$HOME/termux-aurora" && bash start.sh` を実行すると、[起動メニュー](README.ja.md#起動メニュー) が表示されます。別の場所に clone した場合はそのフォルダーを指定してください。環境診断は 6、対処手順は 7、テレビへの画面共有は 8、ネット接続の検査は 9 です。Firefox のタブが落ちる場合は 10 で文字描画を調べます。

`bash start.sh` はインストール済みの起動コマンドが手元の版と一致するか調べます。デスクトップ側だけの変更は検出できないため、`git pull --ff-only` の後は [更新手順](README.ja.md#更新) に沿ってインストーラーを実行してください。導入済みなら、メニューの 9 から 12 は更新直後でも試せます。未導入でも `bash start.sh help` を読めます。

インストールが止まったら、最後に表示された工程とエラーを確認します。Termux のパッケージ取得に失敗した場合は、通信と空き容量を確認し、`pkg update` を済ませて再実行します。同名の管理外ファイルや Debian 環境がある場合は、削除せずに内容を確認してください。新しいデスクトップの検査が失敗した場合は旧版のコードを残します。パッケージの更新まで元に戻す機能はありません。

## 黒い画面にカーソルだけ出る

まず Termux に戻って、起動したタブの最後の行を見ます。Termux が裏に回ると [Android が CPU 時間を減らすことがあります](https://github.com/termux/termux-x11#avoiding-slowdowns)。Termux を手前に出すか、Termux:X11 と分割表示にして、起動ログが進むか確認してください。

通常起動では、壁紙、メニューバー、Dock を作成してから Termux:X11 を開きます。Debian の起動を始めてから 45 秒以内に準備完了の通知が届かない場合は、自動切り替えだけを中止します。そのまま起動が進んで `[4/4]` が出たら、手動で Termux:X11 を開いてください。

| 起動ログ | 次に試すこと |
| --- | --- |
| `[1/4]` | Debian から X11 に接続中です。接続エラーが出たら Termux:X11 を開けるか確認します。 |
| `[2/4]` | X11 に接続済みです。12 秒以内に Xfwm の起動を確認できない場合は、Openbox に切り替えます。 |
| `[3/4]` | GTK の接続に 15 秒、接続後のデスクトップ作成に 25 秒を超えると、その回だけセーフモードに切り替えます。 |
| `[4/4]` | Termux:X11 に切り替えます。黒いままなら、下の手順でウインドウの有無を確認します。 |

「セーフモードに切り替えます」と出たら、Termux を手前に出したまま `[4/4]` を待ちます。自動切り替えは一度だけで、今の X11 と DPI を引き継ぎます。次回も最初からセーフモードを使いたい場合は `aurora --safe --dpi 144` のように起動します。明示的な `--safe` では X11 の互換描画も有効になり、自分で Termux:X11 を開く必要があります。

### 起動したまま確認する

Termux の左端から右へスワイプして「New session」を開き、 `aurora doctor` を実行します。デスクトップを起動したタブは起動中にコマンドを受け付けません。

「メニューバーと Dock は揃っていません」と出た場合、X11 に接続できてもデスクトップの準備が終わっていません。 `Successfully activated service 'org.xfce.Xfconf'` は設定サービスの起動通知です。`[4/4]` が出ると起動用のタイマーは解除されます。

「メニューバーと Dock があります」と出たら、X11 上に両方のウインドウが存在します。黒い画面が続く場合は、次回の起動時に [Termux:X11 の互換描画](https://github.com/termux/termux-x11#running-graphical-applications) を指定します。

```bash
aurora --legacy --lite
```

`--lite` は通常モードでウインドウの合成とアイコンの拡大を止め、GTK 3 の OpenGL 初期化を省きます。自動で画面を切り替えたくない場合は `--manual` を追加します。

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

![セーフモードのメニュー。Firefox と軽量ブラウザを選べる](safe.png)

[Debian の仮想ディスプレイで撮影した起動画面](https://github.com/piyonakajima/termux-aurora/actions/runs/52468865454) です。画面の幅によってアイコンの大きさが変わります。

セーフモードでは Openbox と Tk が画面を作ります。Xfwm、GTK、セッション D-Bus の初期化を待たずに起動し、 `--legacy` と `--manual` を含みます。検索の対象は Dock のアプリと「AI 開発」です。通常版のキーボード操作の一部は使えません。右上のコントロールセンターと、起動中のアプリを示す Dock の点も使えます。ステージとウインドウの二分割は通常モード専用です。通常版に戻すには、左上からログアウトして `aurora` を実行します。

### Fold を開くと右側が黒い

どちらのモードでも X11 に画面の実寸を問い合わせます。開閉中の一瞬のサイズに反応しないよう、同じ値を続けて読み取ってから画面を描き直します。画面外に残った通常のウインドウも、表示範囲に収まるように移動・縮小します。アプリが最小サイズを指定していると、横幅を縮めきれないことがあります。

Fold を開いたりキーボードを閉じたりして X11 が広がると、Aurora が移動・縮小したウインドウを元の位置とサイズに戻します。途中で自分で移動したり、アプリ側でサイズが変わったりしたものは、現在の位置とサイズを基準にします。

<p align="center">
  <a href="controls.png"><img src="controls.png" width="51%" alt="通常モードのコントロールセンター"></a>
  <a href="safe-controls.png"><img src="safe-controls.png" width="47.81%" alt="セーフモードのコントロールセンター"></a>
</p>

右上のスイッチを押すと、コントロールセンターに現在の表示モードと解像度が出ます。モードは X11 の縦横比と画面サイズから決めています。ヒンジの角度は読み取りません。通常モードでは、カバー画面のような縦長の表示でも左上のアプリ名からウインドウ操作を選べます。

左上の山のアイコンから「画面に合わせる」を押すと、X11 が認識している幅と高さが表示されます。狭い幅のままなら、Termux:X11 の「Preferences → Output → Display resolution mode」を [`native` に設定](https://github.com/termux/termux-x11/blob/master/lorie/src/main/res/xml/preferences.xml) します。通常の起動では Termux:X11 の設定は変更しません。

### 文字やアイコンがぼやける

Fold を開いた状態で、左上の山のアイコンからログアウトします。セーフモードで画面をくっきり表示したい場合は Termux で次を実行してください。

```bash
aurora --safe --hidpi
```

`--hidpi` は [Termux:X11 の設定コマンド](https://github.com/termux/termux-x11#changing-dumping-and-restoring-preferences-from-commandline) で、解像度を `native` に、拡大縮小時のフィルターを `nearest` に変更します。設定はほかの X11 セッションでも有効です。元に戻すには Termux:X11 の「Preferences → Output」で以前の値を選び直してください。設定を確認できないと表示されたら、同じ画面で「Display resolution mode」を `native` にしてください。

アプリの文字が小さければ、次の起動時に `aurora --safe --hidpi --dpi 168` と指定します。 `--dpi` は文字の大きさを変えます。解像度を変えずに文字を大きくするには `aurora --safe --dpi 144` を使います。

### ステージと二分割

通常モードで右上のスイッチを押し、「ステージ」をオンにしてからアプリを開きます。左側のカードを選ぶと、そのウインドウが手前に出ます。カードにはアプリのアイコンとタイトルを使います。ウインドウの中身を撮影したり、画像を保存したりする処理はありません。

ステージは横幅800ピクセル以上、高さ480ピクセル以上で、カバー画面と判定されないときに表示されます。狭くすると自動で隠れ、広げると戻ります。画面に残すアプリを左右または上下に並べるには、左上のアプリ名を押して配置を選んでください。通常モードで左に配置したアプリはカバー画面では上に、右に配置したアプリは下に移ります。画面を広げると作業領域の縦横比に合わせて再配置します。手で移動やリサイズをすると、自動配置から外れます。

夜の壁紙、小さい Dock、ステージの設定を Debian の `~/.config/aurora` に保存します。夜の壁紙と Dock の設定はセーフモードと共有します。

### ブラウザの起動

標準では、Dock の左から3番目のコンパスを押すと Firefox ESR が起動します。すでに開いている場合は、そのウインドウを手前に出します。

`--android` を付けたセーフモードでは、コンパスと上部の「Chrome」から Android 版 Chrome が開きます。Debian 側の Firefox は左上の山のアイコンか検索から開けます。

コンパスを押して Firefox の起動を待っている間に、もう一度押すと軽量ブラウザの Links2 が開きます。通常モードはコンパスの右クリックから「軽量ブラウザで開く」を選べます。セーフモードでは右クリックですぐに開きます。Firefox が途中で終了した場合や、12秒たってもウインドウが見つからない場合も、Links2 を開きます。起動中の Firefox は強制終了しないため、あとから開くことがあります。

![Firefox で開いた Aurora Start と検索欄](browser.png)

どちらも起動ページは端末内にあります。検索すると、Firefox は Google に、Links2 は [DuckDuckGo Lite](https://lite.duckduckgo.com/lite/) に検索語を送ります。Lite は [JavaScript がなくても使える検索ページ](https://duckduckgo.com/duckduckgo-help-pages/features/non-javascript) です。検索結果から開くサイトでは JavaScript が必要な場合があります。

Links2 で Google に「ブラウザを更新してください」と表示されたら、少なくとも Google からは応答が届いています。入力欄の外で <kbd>G</kbd> を押し、`https://lite.duckduckgo.com/lite/` を入力して <kbd>Enter</kbd> を押してください。古い検索欄が残っていたら、更新後に Links2 を閉じて開き直します。DuckDuckGo で画像認証が出ることがあります。通信の確認だけなら、起動ページの「ウィキペディア」を選ぶと検索を経由せずに済みます。

### Firefox の速度と通信量

Aurora を終了し、Debian のシェルも閉じてから Termux で実行します。パッケージを更新せず、保存済みの PRoot 設定やブラウザのデータを残したまま適用できます。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only && aurora
```

右上の ↓ は受信、↑ は送信です。たとえば `↓2.50M` は毎秒 2.5 メガビットの受信を表します。数字をタップすると、直近60秒に観測した最大受信速度も表示します。回線の上限を測るためのダウンロードは行いません。

約1秒ごとに Android が集計した Termux のユーザー ID（UID）全体の通信量を読みます。Firefox のほか、別の Termux タブで実行したダウンロードも含みます。パケットや接続先は記録しません。追加の APK は不要です。

`…` は計測中、`N/A` は取得できない状態です。通信が止まっているときは `0` と表示します。`N/A` が続く場合は Termux の別タブで `aurora doctor` の「通信速度メーター」を確認してください。Android の制限で取得できない場合も Firefox は使えます。

Aurora から開く Firefox では、ソフトウェア描画時に GTK が OpenGL を初期化する処理を省きます。専用版の PRoot で開く Firefox と YouTube の互換モードでは、JavaScript の JIT（実行時コンパイル）も有効にしました。自分で編集した `user.js` は上書きしません。

更新後にタブが落ちる場合はログアウトし、Termux で `AURORA_FIREFOX_SPEED=0 aurora` を実行してください。専用版の PRoot はそのままで、上記の互換設定では JIT が無効になります。次回は `aurora` で元に戻ります。

### Firefox のタブが落ちるとき

Termux の別タブで `aurora net` を実行します。Debian から YouTube と Wikipedia に直接接続し、DNS と HTTPS の結果、Firefox ESR のバージョン、共有メモリの書き込み権限を表示します。ブラウザの履歴や Cookie は使いません。検査用の HEAD リクエストには [Wikimedia の方針](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_User-Agent_Policy) に合わせて Aurora の検査ツール名と公開リポジトリの URL を付けます。

| 表示 | 分かること |
| --- | --- |
| 両方とも `OK` | 両サイトから成功または転送の応答があります。転送先の表示や動画再生は検査していません |
| 応答あり HTTP 403 / 429 | サイトに到達しています。検査用のリクエストをサイト側が拒否または制限しました。ブラウザでの表示結果は異なる場合があります |
| DNS エラー、証明書エラー | Android でも同じページを開き、端末の日時や回線を確認します |

YouTube が `HTTP 200` 、Wikipedia が `HTTP 403` の組み合わせでも、検査時点で Debian は両サイトの名前を解決し、HTTPS で応答を受け取っています。次に [Firefox で名前解決と文字描画を別々に試します](#名前解決と文字描画を別々に試す)。

「Gah. Your tab just crashed.」と出ても、Firefox のウインドウが残っていれば Aurora は別のブラウザを自動で開きません。記事を読む場合はセーフモードの左上の山のアイコンから「軽量ブラウザ（Links2）」を選びます。通常モードではコンパスを右クリックして「軽量ブラウザで開く」を選んでください。Firefox のタブを閉じる必要はありません。

閲覧中の URL は自動転送しません。別の記事を開くときは G キーで URL を入力します。Links2 は YouTube の動画再生には対応していません。

Aurora の画面内で試すなら「Firefox（互換）」を選びます。セーフモードでは左上の山のアイコン、通常モードではコンパスの右クリックから開けます。通常の Firefox とは別のプロファイルを使うため、履歴やログイン情報は引き継ぎません。普段のプロファイルや開いているタブはそのまま残ります。

「Firefox（互換）」や YouTube 専用ウインドウでも落ちる場合は、Firefox 内の ≡ → ヘルプ → [トラブルシューティングモード](https://support.mozilla.org/ja/kb/diagnose-firefox-issues-using-troubleshoot-mode) → 再起動 →「開く」で同じページを試します。「Firefox をリフレッシュ」は設定を初期化するので、ここでは選びません。

互換モードではソフトウェア描画と動画のソフトウェアデコードを使い、サイトごとのプロセス数を抑えます。EGL と DMA-BUF による描画や画面データの共有、待機用のコンテンツプロセスの先行起動も止めます。動画の動きが重くなる場合があります。

専用の設定ファイルは Debian の `~/.config/aurora/firefox-compat/user.js` です。旧版の初期設定のままなら、次に「Firefox（互換）」を起動するときに追加設定を書き込みます。自分で編集した設定は変更しません。通常版と互換版のどちらも [PRoot-Distro の共有メモリ対策](https://github.com/termux/proot-distro/releases/tag/v5.10.3) を使い、Firefox のサンドボックスとサイト分離を維持します。

### Aurora 内で YouTube を見る

通常モードでもセーフモードでも、Dock の左から 4 番目の赤い再生ボタンを押します。YouTube 公式サイトが開いたら、検索欄で動画を探して再生してください。もう一度ボタンを押すと、最小化したウインドウを手前に戻せます。アプリ検索に `youtube` と入力しても開けます。

旧版から更新する場合は、作業を保存して Aurora からログアウトし、Debian のシェルも終了してから Termux で実行します。

```bash
cd "$HOME/termux-aurora" &&
git pull --ff-only &&
bash install.sh &&
aurora youtube
```

次回からは `aurora youtube` だけで 144 DPI のセーフモードと YouTube を一緒に起動します。`[4/4]` が出たら手動で Termux:X11 を開いてください。旧版の同名コマンドは Android 版 Chrome を開くため、先に更新してください。

専用ウインドウには Debian の Firefox ESR を使います。履歴やログイン状態は `~/.config/aurora/firefox-youtube` に保存し、通常版や互換版の Firefox とは共有しません。ソフトウェアで動画を再生するため、映像が途切れるときは YouTube の画質を 360p か 480p に下げてみてください。

音声は Termux の PulseAudio から端末に出力します。起動ログに `音声出力  PulseAudio (aaudio)` または `(sles)` が出るか確認してください。専用の Unix ソケットを使い、ネットワークへの音声公開やマイク入力は有効にしません。Aurora を終了すると専用の音声サーバーも終了します。

動画を再生しながら Termux の別タブで `aurora doctor` を実行すると、現在の画面サイズ、ウインドウマネージャー、音声ドライバー、再生中か待機中かを確認できます。「再生中」でも実際のスピーカー音量までは分かりません。

音が出ない場合は Android のメディア音量とプレーヤーのミュートを確認してください。Aurora の Dock からターミナルを開いて `pactl list short sinks` を実行すると、接続できていれば `aurora` という出力先が表示されます。接続できなければ Termux 側の起動ログを確認してください。

### 名前解決と文字描画を別々に試す

YouTube を開いた Firefox で新しいタブを作り、アドレス欄に `about:networking#dnslookuptool` と入力します。[DNS Lookup](https://github.com/mozilla-firefox/firefox/blob/esr153/toolkit/content/aboutNetworking.js#L388-L420) の入力欄に `www.youtube.com` を入れて「Resolve」を押します。上の「IPs」欄にアドレスが出たら、その時点では Firefox もその名前を解決できています。下の HTTPS レコードの欄とは別です。この画面も落ちる場合、名前解決の成否は分かりません。

Termux の別タブで次の 2 つを実行すると、Debian の名前解決と Firefox の描画を比べられます。

```bash
aurora net --dns
aurora net --firefox
```

`--dns` は Debian で `www.youtube.com` 、画像用の `i.ytimg.com` 、`www.wikipedia.org` を各 5 秒まで調べます。ページを取得せず、IP アドレスは表示しません。動画ごとに変わる配信先は検査対象外です。Debian だけ成功する場合は Firefox の「設定」で DNS over HTTPS の状態を確認してください。検査で端末の DNS 設定は変わりません。

`--firefox` は一時プロファイルを 2 つ作り、フォント一覧の共有設定を変えて試します。Firefox が `data:` 形式のテストページに描いた「Aurora 日本語」の画像を調べ、検査後に画像と一時プロファイルを削除します。端末の画面や閲覧履歴は使いません。ページ自体は名前解決不要ですが、Firefox 独自のバックグラウンド通信はあり得ます。

| 描画結果 | 次に確認すること |
| --- | --- |
| 両方 `OK` | テスト文字を描けています。Termux:X11 での表示や動画再生は別途確認してください |
| 標準で `FONT` 、共有なしで `OK` | [YouTube の互換モード](#youtube-のタブが落ちるとき) でフォント一覧の共有を止めて試します |
| 両方 `FONT` | 名前解決不要のページでも [Firefox が使えるフォントを見つけられません](https://github.com/mozilla-firefox/firefox/blob/esr153/gfx/thebes/gfxTextRun.cpp#L2164-L2238)。次の行で Debian が欧文と日本語のフォントを読めたか確認します |
| `EXIT` | Firefox が異常終了しました。直前の「Firefox 診断」で終了コードか信号番号とテスト画像の有無を確認します |
| `SIGSYS` | Firefox 本体か子プロセスがシステム呼び出しに関係する信号で終了し、描画検査に失敗しました。[専用版の対処手順](#child-signal31-が出たとき) を確認してください |
| `TIMEOUT_SIGSYS` | 子プロセスの `SIGSYS` が記録され、描画の確認も時間切れになりました |
| `NO_IMAGE` | Firefox は終了コード 0 を返しましたが、検査用の画像がありません |
| `TIMEOUT` | 1 回の制限時間を超えました。単独の描画検査は 70 秒、2 種類を比較するときは各 38 秒です |
| `ERROR` | 検査に失敗しました。`errno=38` が出た場合は、[専用版の更新手順](#再検査で-errno38-が出たとき) を確認してください |
| `BLANK` | 画像は作成されましたが、テスト文字を確認できませんでした |

両方とも `FONT` の場合、診断は Debian の DejaVu Sans と Noto Sans CJK も調べます。標準フォントが足りなければ、ログアウト後にリポジトリ内で `bash install.sh` を実行します。Debian が両方を読めた場合は [専用の起動方法](#描画検査で両方とも-font-になる場合) を試してください。

インストール済みの Aurora で、最新版の診断だけ先に試す場合は次の手順を使います。更新で止まった場合は、先に Git のメッセージを確認します。

```bash
cd ~/termux-aurora && git pull --ff-only && {
    bash start.sh net --dns
    bash start.sh net --firefox
}
```

### 描画検査で両方とも FONT になる場合

Galaxy Fold で `aurora net --firefox` が 2 回とも `FONT` になったケースを、Linux ARM64 上で再現しました。対象は ARM64 の Termux で PRoot 5.1.107.80 を使っている場合です。ほかの版を使っている場合はダウングレードしないでください。

作業を保存して Aurora からログアウトし、Termux で起動メニューを開きます。この検査と起動だけなら既存の Aurora を再インストールする必要はありません。

```bash
cd ~/termux-aurora && git pull --ff-only && bash start.sh
```

| 目的 | 番号 | リポジトリ内で直接実行する場合 |
| --- | --- | --- |
| 専用版でデスクトップだけを開く | 11 | `bash firefox.sh --desktop` |
| 専用版で YouTube も開く | 12 | `bash firefox.sh` |
| 専用版の文字描画だけを調べる | コマンドで実行 | `bash firefox.sh --check` |

初回はビルドに必要な `clang` 、`make` 、`gawk` が足りなければ Termux のパッケージ管理画面に進みます。追加されるパッケージと容量を確認してください。

スクリプトは [Termux 公式の PRoot 5.1.107.96](https://github.com/termux/proot/tree/a179d3e8a4e045aaa1fb8cc3284f23509d96d353) に [Firefox のシグナル処理](../compat/termux-proot.patch) と [スレッド作成時の修正](../compat/thread-registration.patch) を適用し、専用版を `$PREFIX/libexec/aurora-firefox-…` に作ります。標準の PRoot 5.1.107.80 と Google Play 版のアプリに同梱されたローダーは変更しません。ビルド情報が必要な場合、[公式の 5.1.107.80 用ローダー](https://github.com/termux-play-store/termux-packages/releases/tag/proot-2026.06.21-r1) を取得してハッシュと実行コードの一致を確認します。

11 は標準の描画、12 は [YouTube 互換モード](#youtube-のタブが落ちるとき) の描画を検査します。選んだ設定が `OK` ならセーフモードで起動します。Termux に `[4/4]` が出たら Termux:X11 を開きます。11 では必要なときに Dock からブラウザを開いてください。12 は Aurora 内の Firefox で YouTube 公式サイトを開きます。`bash firefox.sh --check` は両方の設定を検査して終了します。

専用の PRoot と `--no-sysvipc` は、起動前の検査とデスクトップの両方に適用されます。メニューの 11 と 12 は次回の起動設定を変更しません。メニューの 10 と `aurora net --firefox` は標準の PRoot を検査するため、専用版が動いていても `FONT` と出る場合があります。

#### 通常起動で専用版を使う

メニューの 12 でページが表示できたら、Aurora からログアウトし、開いている Debian シェルも終了します。Termux で一度だけ実行してください。

```bash
cd ~/termux-aurora && git pull --ff-only && bash firefox.sh --enable && aurora
```

`--enable` はメニューの 12 と同じ描画検査を行います。成功したら起動コマンドとブラウザの起動処理を更新し、検査を通った専用版と追跡設定を保存します。既存のビルドが一致すればそのまま使います。Debian の再インストールは不要です。

次回は `aurora` だけで通常のデスクトップが開きます。起動ログに「Firefox 互換設定を使います」と表示されます。ブラウザは自動で開きません。コンパスを押すとスタートページが開き、履歴を `~/.config/aurora/firefox-desktop-compat` に保存します。赤い再生ボタンはメニューの 12 と同じ `~/.config/aurora/firefox-youtube-compat` を使います。以前の Firefox の履歴やログイン状態はそのまま残ります。

`aurora --safe` 、`aurora youtube` 、`aurora dev` でも保存した設定を使います。専用版ではデスクトップ全体で PRoot の共有メモリ補助機能を止めるため、他のアプリに影響したり動作が遅くなったりする場合があります。今回だけ標準版に戻すには `aurora --stock` を使います。専用版やローダーが変わって検証できない場合も標準版で起動します。`aurora shell` や診断は標準版のままです。

#### 再検査で errno=38 が出たとき

メニューの 12 で `child-signal=31` 、`TIMEOUT` と `child-signal=31` の組み合わせ、または `errno=38` が出たら、起動スクリプトを更新してください。以前の版で `EXIT` が 2 回出た場合も同じです。作業を保存してログアウトし、Termux で次のコマンドを実行します。デスクトップの再インストールは不要です。

```bash
cd ~/termux-aurora && git pull --ff-only && bash firefox.sh
```

更新後の初回に専用版を作り直します。Google Play 版では「Google Play 版用の設定でスレッドの作成と描画を確認します」と出れば更新済みです。`errno=38` はシステム呼び出しが未実装と報告されたことを示します。5.1.107.96 には、PRoot が処理済みの結果をこのエラーで上書きする場合の [修正](https://github.com/termux/proot/commit/6b2b7ccc9e4d06593a9e3785cd16021cf917b34f) が入っています。

#### child-signal=31 が出たとき

`code=0` は Firefox 本体の終了コードです。子プロセスが `SIGSYS` で終了すると、本体が正常に終了してもテスト画像が残らないことがあります。旧版を使っている場合は上のコマンドで更新してください。

Google Play 版では [PRoot の追跡の高速化](https://github.com/termux/proot/blob/a179d3e8a4e045aaa1fb8cc3284f23509d96d353/src/tracee/event.c#L136-L139) を最初から切ります。他の配布版では高速化を使った検査で `SIGSYS` または `TIMEOUT_SIGSYS` が出た場合に限り、高速化を切って 1 回だけ再検査します。検査が通った設定で起動します。動作が遅くなる場合があります。

メニューの 12 または `bash firefox.sh` で描画に失敗したら、`FF2` から始まる結果を確認します。`fast` は高速化あり、`full` は高速化なし、`TIMEOUT31` は子プロセスの終了と時間切れが両方起きた場合です。結果を自動送信する機能はありません。

端末に更新の案内が出たら、修正版が公開された後に Enter を押します。元のリポジトリの `main` を使い、手元の変更がなく、履歴を分岐させずに更新できる場合だけ新しい版を取り込んで再検査します。新しい版がないときは次の入力を待ちます。`q` と Enter で終了します。

再び止まったら、直前の `Firefox 診断` と `Firefox 描画` を確認します。`stage=launch-cwd` は Firefox 起動直前の作業フォルダー変更、`stage=image` は画像の確認、`stage=cleanup` は一時ファイルの削除で失敗したことを示します。

`PNG=なし` はテスト画像が作られなかった場合、`PNG=描画済み` は文字を描けたものの正常に終了しなかった場合です。`SIGNAL` は Firefox 本体、`child-signal` は子プロセスが受けた信号の番号です。検査結果に URL やブラウザの生ログは含めません。デスクトップだけ使う場合は `aurora --safe --dpi 144` で起動できます。

Firefox はファイルを開く際、別のプロセスにアクセス許可を問い合わせます。Termux 版 PRoot がこのときの信号を先に処理する [既知の問題](https://github.com/termux/proot/issues/139) があり、フォント一覧を取得できても文字を描けないことがあります。パッチは Firefox が処理する番号付きの信号をアプリ側に届けます。Firefox のサンドボックスとサイト分離の設定は変えません。

[Linux ARM64 での比較](https://github.com/piyonakajima/termux-aurora/actions/runs/52502095145/job/162426309408) では、Firefox ESR 153.9 でシステム呼び出しを一部制限し、PRoot の高速化を切って検査しました。旧専用版の 5.1.107.80 は `errno=38 stage=launch-cwd` で止まり、5.1.107.96 は同じ条件で `OK` になりました。

[スレッド作成の制限を加えた ARM64 テスト](https://github.com/piyonakajima/termux-aurora/actions/runs/52506944797/job/162442793186) では、`set_robust_list` を制限すると旧版で `code=0 PNG=なし child-signal=31` が再現しました。専用版は、PRoot がこの呼び出しに未実装のエラーを返した場合、その後の同じ要求に対しても同じエラーを返します。Firefox のサンドボックスや Android の設定は変えません。修正後は同じ制限下で文字の描画に成功し、他の制限を加えた仮想画面でもローカルの VP9 動画を再生できました。

[仮想 X11 での検査](https://github.com/piyonakajima/termux-aurora/actions/runs/52504037271/job/162432946727) では、高速化を切って YouTube 公式トップにアクセスし、Firefox のウィンドウに「YouTube」と表示されてから 6 秒後もタイトルを確認しました。文字の描画、JavaScript と VP9 動画の再生にはローカルのテストページを使いました。検査後にウィンドウが残ったため、テスト環境でプロセスを終了しました。Fold 実機での表示と YouTube の動画再生は未確認です。

### YouTube のタブが落ちるとき

作業を保存して Aurora からログアウトし、Termux で実行します。

```bash
aurora youtube --compat
```

`[4/4]` が出たら Termux:X11 を開き、ログインせずに短い動画で試します。履歴やログイン状態は専用の `~/.config/aurora/firefox-youtube-compat` に保存します。前のウインドウに戻すには、一度ログアウトして `aurora youtube` で起動します。

このモードでは、JavaScript エンジン内部の共有メモリの利用を抑え、Firefox のフォント一覧の共有を止めます。サンドボックスやサイト分離の設定は変えません。以前の設定で試すには、ログアウトして `AURORA_FIREFOX_SPEED=0 aurora youtube --compat` を実行し、[JIT を切って起動](#firefox-の速度と通信量) します。

Termux に `expected absolute path: "--shm-helper"` が出る場合に限り、ログアウトして `aurora youtube --compat --no-sysvipc` を試せます。[PRoot が起動する補助プロセス](https://github.com/termux/proot/blob/v5.1.107.80/src/extension/sysvipc/sysvipc_shm.c#L148-L158) を使わず、このセッション全体で System V 方式のプロセス間通信のエミュレーションを止めます。必要とするアプリが起動しない場合は、ログアウトしてオプションを外してください。フォントのエラーとの因果関係は未確認です。

再び落ちたら、起動した Termux に戻って「Firefox 診断」で始まる行を確認します。`FONT` はフォントの利用失敗、`SHM` は共有メモリ、`IPC` はプロセス間通信、`SECCOMP` はシステム呼び出しの拒否、`SIGNAL` はプロセスの終了信号です。問い合わせには診断行と再生前後のどちらで落ちたかだけを添えてください。

### Android 版 Chrome で YouTube を開く

外部アプリを使いたい場合だけ、Termux の「New session」で `aurora youtube-android` を実行します。デスクトップのメニューにも追加したい場合は、ログアウト後に次のコマンドを使ってください。

```bash
aurora --safe --hidpi --android
```

<p align="center">
  <a href="hidpi.png"><img src="hidpi.png" width="76%" alt="高精細表示の Aurora メニューで YouTube（Android）を選択"></a><br>
  <sub><a href="https://github.com/piyonakajima/termux-aurora/actions/runs/52468865454">Debian の仮想ディスプレイで撮影</a>（2048 × 1800、144 DPI）</sub>
</p>

Termux に `[4/4]` が出たら Termux:X11 を開き、左上の山のアイコンから「Chrome（Android）」か「YouTube（Android）」を選んでください。Android 側の別アプリに切り替わります。「YouTube（Aurora 内）」と Dock の赤い再生ボタンはこの設定でも Aurora 内で開きます。

`--android` はセーフモード専用です。このときだけ Debian 内のプログラムが Chrome に Google か YouTube を開くよう Termux に要求できます。閲覧中の URL やクリップボードの内容は渡しません。

### テレビに画面全体を映す

![テレビに映すを選んだ画面。キャスト設定と Google Home のどちらかを開けます](cast.png)

テレビとスマホを同じ Wi-Fi につなぎ、通知や認証コードなど見せたくない内容を隠してください。左上の山から「テレビに映す…」を選ぶか、アプリ検索に `cast` と入力します。Termux の別タブからも開けます。

1. Galaxy なら `aurora cast` でキャスト設定を開きます。テレビが出なければ、端末の「設定 → 接続デバイス → [Smart View](https://www.samsung.com/jp/support/mobile-devices/how-do-i-use-screen-sharing-for-galaxy/)」で自分のテレビを選び「開始」を押してください。
2. Google Cast 対応のテレビなら `aurora cast home` で [Google Home](https://support.google.com/chromecast/answer/6059461?hl=ja) を開き、テレビのタイルを長押しして「画面をキャスト」を選びます。
3. 共有範囲を聞かれたら「画面全体」を選んで Termux:X11 に戻ります。終了は Smart View の「接続を解除」か Google Home の「ミラーリングを停止」です。Aurora を終了しても共有が続く場合があります。

Android 側で画面が開かないときは、端末から直接操作してください。テレビ側でミラーリング用の入力を選ぶ機種もあります。どちらにも表示されなければテレビの対応方式を確認してください。

Aurora の起動中、Debian 内のプログラムはキャスト設定または Google Home を開くよう Termux に要求できます。要求は決められた宛先を選ぶ 1 文字だけです。Aurora はテレビを選択せず、画面の取得や送信も行いません。接続と停止は Android 側で操作します。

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

## Qwen と端末内で会話する

初回は Wi-Fi と 2 GB 以上の空き容量をおすすめします。すでに Aurora を使っている場合はログアウトし、Debian シェルを閉じてから 64 ビット版の Termux で実行します。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only &&
aurora llm setup && aurora llm
```

`setup` は Termux 側に Python と llama.cpp を用意し、[Qwen3.5-2B の4ビット版](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/blob/802854bfd388ed92748de119df31327962811548/Qwen3.5-2B-Q4_K_M.gguf)（約1.28 GB）をダウンロードします。SHA-256 を照合し、端末で短い質問に回答できるか確認します。途中で通信が切れたら `aurora llm setup` をもう一度実行してください。モデルは `~/.local/share/aurora/models/` に保存します。通常のデスクトップ更新でモデルを取得することはありません。

次からは `aurora llm`、起動メニューの16番、またはデスクトップ左上の山から「ローカルAI（Qwen）」を選びます。初回の質問でモデルを読み込みます。Enter で送信、Shift と Enter で改行します。「中止」で回答を止め、「新しい会話」で履歴を消せます。画面を閉じたときも履歴を消します。5分間操作がないとデスクトップ側のモデルを解放し、次の質問で読み込み直します。

日常の質問や短い文章の要約を試せます。質問は1回につき UTF-8 で 3,072 バイト（日本語で約1,000文字）、回答は最大512トークンです。文脈には直近の最大8往復から長さに収まる分を使います。会話はテキストだけで、ファイル操作やコマンド実行、クラスタへの送信は行いません。llama.cpp は端末内のループバックだけで待ち受け、起動ごとに認証キーを変更します。

### Termux だけで使う

`aurora llm chat` で会話を開始し、`/clear` で履歴を消し、`/exit` で終了します。Debian の導入前でもリポジトリ内で `bash start.sh llm setup` と `bash start.sh llm chat` を実行できます。モデルを二重に読み込まないよう、会話と測定は同時に1つまでです。

`aurora llm status` は保存したファイルを再検証します。検証に失敗した場合、表示されたファイルを別名に移動してから `aurora llm setup` を実行してください。

### CPU と GPU の生成速度を比べる

チャットを閉じて Termux で実行します。最初のコマンドは CPU で固定の質問を処理します。残りの2行は Vulkan に対応した端末で GPU を試す場合だけ実行してください。

```bash
aurora llm bench
pkg install llama-cpp-backend-vulkan
aurora llm bench --gpu
```

比較するのは回答の生成速度（トークン/秒）です。計測時間にはモデルの起動時間を含みません。GPU の指定は実験用で、計算の一部が CPU に残る場合があります。検出できないときは `llama-server --list-devices` を確認してください。GPU で会話を試すコマンドは `aurora llm chat --gpu` です。デスクトップでは CPU を使います。

## Aurora Draw でイラストを描く

英語で描きたい風景を入力すると、CPU または Vulkan 対応の GPU で 256 × 256 の下描きか 512 × 512 のイラストを生成します。初回の準備が済めば、通信のない場所でも使えます。API キーや Qwen は不要です。

### 初回の準備

[使用するモデルと注意事項](draw.md#日本語)を確認してください。追加で取得する Hassaku LCM Q8 は成人向けの表現を生成する場合があります。

Aurora からログアウトし、Debian のシェルを閉じます。空き容量はビルド用の一時ファイルを含めて 5 GB 以上を推奨します。Wi-Fi に接続し、64 ビット版の Termux で実行してください。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only &&
aurora draw setup && aurora draw
```

1. Termux が必要なパッケージを導入し、[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp/tree/400a53052b71177602590abfb33f8a39829d7d0a) をビルドします。初回は時間がかかります。Termux を開いたままお待ちください。
2. [Hassaku LCM Q8](https://huggingface.co/mzwing/Hassaku-LCM-GGUF/blob/dee21bae6ec0886f18244e9562e74a17a8d03bf5/hassakuHentaiModel_v13-LCM.q8_0.gguf)（約1.76 GB）を取得し、SHA-256 を照合します。保存先は Termux の `~/.local/share/aurora/models/` です。途中で通信が切れたら `aurora draw setup` を再実行してください。
3. 動作確認用に朝の湖を描き、所要時間と PNG の保存先を表示します。デスクトップの画面では次に描く絵の説明を編集できます。

### 高速 512 の追加

`aurora draw setup --fast` で [高速 512](draw.md#高速-512) を追加できます。初回は約 9.8 MB の復元モデルを取得し、端末で所要時間を測ります。512 × 512 のまま描画を 1〜2 ステップに減らすため、細部が粗くなる場合があります。

### GPU での生成と比較

[GPU の準備と速度比較](draw.md#gpu-で下描きと速度比較)は追加機能です。既存の CPU 版とモデルを残して `aurora draw setup --gpu` を実行します。動作確認後、`aurora draw bench --preview` で短い比較を試し、`aurora draw bench` で標準サイズを測れます。デスクトップでは「速度比較」を選んでください。

### オフラインで使う

次回は `aurora draw`、`bash start.sh` の17番、または左上の山の「Aurora Draw（画像生成）」から開きます。英語で短く説明し、「画像を生成」か Ctrl と Enter で開始します。実行中は「中止」で止められます。

画像は Termux の `~/Pictures/Aurora/` に自動保存します。Android の共有アルバムには書き込みません。「Auroraにも保存」を押すと、Debian 側の `~/Pictures/Aurora/` にも同じファイルを保存します。入力した文章は PNG のメタデータに書き込みません。

Termux だけで試す場合は次のように実行します。Debian の導入前はリポジトリで `bash start.sh draw setup` を実行し、各コマンドの `aurora` を `bash start.sh` に置き換えます。

```bash
aurora draw status
aurora draw generate "blue ocean, lighthouse, golden sunset, anime landscape"
```

`status` は保存済みモデルのハッシュを検証します。生成中に端末のメモリが足りなくなる場合は、Qwen やブラウザを閉じてからもう一度試してください。端末の処理速度は「クラスタ管理」の行列積スコアからはわかりません。画像に表示される秒数にはモデルの読み込みも含みます。GPU の確認に失敗したときは、画面で「CPU」を選ぶと CPU 版で続けられます。

## この端末の GPU を測る

Termux で `aurora cluster` を実行するか、Aurora 左上の山から「クラスタ管理」を選びます。メニューにない場合は [デスクトップを更新](README.ja.md#更新) してください。5秒・30秒の単体テストはオフラインで実行できます。

画面を点けたまま「5秒テスト」を押します。速度が続くか調べるには「30秒テスト」で「序盤」と「終盤」を比べます。端末に保存するのは成功した直近4件だけです。「中止」を押した場合や測定に失敗した場合は履歴に残りません。

デスクトップを起動せずに Termux からも実行できます。

| コマンド | 動作 |
| --- | --- |
| `aurora cluster probe` | GPU 名と OpenGL ES のバージョンを確認 |
| `aurora cluster bench` | 5秒間測定。`aurora cluster bench 5` でも同じ |
| `aurora cluster bench 30` | 30秒間測定 |
| `aurora cluster history` | 成功した測定のうち、直近4件を表示 |

Termux に Python があれば、Aurora のインストール前でもリポジトリのルートで `bash start.sh cluster bench` を実行できます。`--desktop-only` で更新して Python がない場合は Termux で `pkg install python` を実行してください。Android 側で OpenGL ES 3.1 以上が必要です。ソフトウェア描画を検出した場合は測定を止めます。

GFLOPS は1秒あたりの演算回数を10億回単位で表します。512 × 512 の単精度浮動小数点（FP32）行列を掛け、GPU から結果を読み出して検算する時間も含めた実測値です。「最大」は測定中に最も速かった区間の値です。GPU の理論性能や AI の推論速度は分かりません。

## 分散比較

「古いスマホを1台足すと、同じ計算が何秒早く終わるか」を測ります。親機も計算に参加します。子機は1〜7台。各端末で Termux の Python と、OpenGL ES 3.1 以上の実機 GPU が必要です。単体テストに成功した端末でも、分散比較用の検算に失敗すると結果は出ません。

### 子機で待ち受ける

全端末を同じ自宅 Wi-Fi に接続します。初めて使う子機は Termux で次を実行します。Debian や Termux:X11 は不要です。

```bash
cd "$HOME" && pkg install git python openssl-tool &&
git clone https://github.com/piyonakajima/termux-aurora.git &&
cd termux-aurora && bash start.sh cluster worker
```

すでにリポジトリがある子機では、必要なパッケージだけ追加し、次を実行してください。

```bash
cd ~/termux-aurora && git pull --ff-only && bash start.sh cluster worker
```

子機に IP アドレスが出たら、そのまま待機します。自動検出できないときは Android の Wi-Fi 詳細にある子機の IPv4 アドレスを指定します。たとえば `bash start.sh cluster worker 192.168.1.8` です。ゲスト Wi-Fi など端末間の通信を禁止する設定では接続できません。

### 親機で比較する

1. 親機の「クラスタ管理」から「分散比較」→「端末追加」を開き、子機の IP を入れて「接続する」を押します。
2. 親機に出た8桁の番号を、60秒以内にその子機の Termux に入力して Enter を押します。子機を増やす場合は1台ずつ繰り返します。
3. 全端末の画面を点けたまま「比較開始」を押します。親機単体の時間、全台で分担した時間、倍率、各端末が処理した回数が出ます。子機を止めるには子機の Termux で Ctrl+C を押します。

倍率は「親機単体の秒数 ÷ 全台の秒数」です。たとえば単体8秒、分散5秒なら1.60倍で、3秒の短縮です。1倍を下回れば単体のほうが早く終わっています。端末の温度や Wi-Fi の混み具合でも変わるため、差が小さい場合は何度か比べてください。

### 何を測っているか

親機の事前測定から単体で約8秒になる仕事量を決め、同じ番号の FP32 行列積（512 × 512）を単体、分散の順に実行します。分散時は最初に全台に32回ずつ割り当て、終わった端末が次の32回を受け取ります。各組の最後の行列を全要素検算し、単体と分散で組ごとの結果が一致することを確認します。

各端末は同じ入力を手元で生成します。ネットワークを流れるのは作業範囲と検算用の値などです。計測には割り振り、通信待ち、GPU の同期、読み戻し、検算を含み、接続や初期化、事前測定は含みません。大きな画像や AI モデルを転送したときの速度は別途測定が必要です。端末一覧の GFLOPS は事前測定時の通信込みの値なので、単体画面の値とは測定条件が異なります。

### 登録を管理する

| 親機の Termux で実行するコマンド | 動作 |
| --- | --- |
| `aurora cluster pair 192.168.1.8` | 指定した IP の子機を登録。IP が変わったときも再登録 |
| `aurora cluster nodes` | 登録済みの子機と直近の比較結果を表示 |
| `aurora cluster remove 1` | 登録番号1の子機を外す |
| `aurora cluster compare` | 親機と登録中の全子機で比較 |

登録した子機が不在なら、その端末で待ち受けを再開するか、親機で「解除」を押します。切断、中止、検算エラーでは新しい倍率を保存しません。子機の構成を変更すると前回の比較結果は消えます。5秒・30秒テストの履歴は別に残ります。

子機は明示的に起動した間だけ、指定したプライベート IPv4 アドレスの TCP 48821 で待ち受けます。登録後は TLS 証明書と端末ごとの認証情報を確認し、専用の行列計算だけを受け付けます。転送設定やインターネットへの公開は不要です。別の親機を承認すると以前の親機は使えません。子機側から登録を無効にするには待ち受けを止め、`bash start.sh cluster worker --reset` で再開します。認証情報が含まれるので両端末の `~/.local/state/aurora` は共有しないでください。

## AI 開発

### 導入と起動

すでに Aurora と Codex がある場合は、自動処理が動いていれば `aurora auto stop` で停止します。デスクトップからログアウトし、Debian シェルもすべて閉じてから Termux で実行します。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --dev-only && aurora dev
```

`--dev-only` は開発モードを更新します。パッケージの更新や Firefox の再設定はありません。次回からは `aurora dev` だけで起動します。

初めてなら [Aurora のインストール](README.ja.md#インストール) で Git、SSH、ripgrep、tmux と Bash が入ります。AI ツールの導入時も Aurora と Debian シェルを閉じておきます。

| 使いたいツール | Termux で実行するコマンド |
| --- | --- |
| [Codex CLI](https://github.com/openai/codex) のみ | `aurora dev install codex` |
| [Claude Code](https://code.claude.com/docs/en/setup) のみ | `aurora dev install claude` |
| 両方 | `aurora dev install` |

導入時に Debian の Node.js、npm、bubblewrap などを用意し、一般ユーザーの `~/.local` に各 CLI をインストールします。ツールの更新にも同じコマンドを使えます。以前の [cmux TUI](https://cmux.com/docs/tui) を使い続ける場合だけ、`aurora dev install cmux` で導入し、`aurora dev cmux` で起動します。

`aurora dev` はセーフモードを 144 DPI で起動します。`[4/4]` が表示されたら Termux:X11 を開きます。すでにデスクトップを開いている場合は、左上の山から「AI 開発」を選べます。

### 作業フォルダを決める

最初は Debian の `~/Projects` が開きます。Termux 側のファイルや Git 設定は自動共有しません。例として「Bash」を押し、次を実行すると、Aurora 自身のソースを Debian 内で編集できます。

```bash
cd ~/Projects
git clone https://github.com/piyonakajima/termux-aurora.git
```

「作業フォルダ」を押して `~/Projects/termux-aurora` を選びます。Claude Code や Codex をタップするとその場所に専用の端末が開きます。変更はこのコピーに残ります。Termux 側で使用中のデスクトップや GitHub への反映は自動では行いません。

### ログインと並行作業

#### Galaxy の Chrome で認証する

Aurora 内の Firefox が重いときは、認証用 Firefox と「Codex Login」を閉じます。Termux で左端から右にスワイプし、NEW SESSION を押してください。デスクトップも作業中のタブも終了する必要はありません。

```bash
cd ~/termux-aurora && git pull --ff-only && bash start.sh dev phone
```

スマホの Chrome が開くまで Termux を手前に置いてください。ChatGPT にログインして接続を許可します。Termux に「Codex ログイン済み」と出たら、Aurora Dev の「再確認」を押します。すでにログイン済みなら Chrome の起動は省略します。開発モードを更新済みなら `aurora dev phone` でも同じ操作ができます。

この方法では、Codex が発行した認証 URL を Android 版 Chrome に渡します。Chrome で使用中のアカウントを確認してください。認証完了の通知は同じスマホの Debian 内で動く Codex が受け取ります。認証 URL は端末に表示せず、クリップボードにもコピーしません。

Chrome が開かないときや、認証後に localhost に接続できないときは Termux で Ctrl+C を押し、`aurora dev status` で状態を確認します。未ログインなら `aurora dev login` で下記のデバイスコードを使えます。

#### Aurora 内の Firefox で認証する

Aurora Dev の「ログイン」か、使いたい Codex のボタンを押してください。未ログインなら Aurora 内の Firefox で OpenAI の認証ページが開きます。ChatGPT にログインして接続を許可すると、認証用の窓が閉じます。Aurora は Codex のログイン状態を再確認してから、先に選んだ作業を開始します。通常のログインにデバイスコードの設定は不要です。

認証には [Codex のブラウザログイン](https://developers.openai.com/codex/app-server/) と Firefox の一時プロファイルを使います。既存のタブや保存済みの Cookie は読み込みません。認証結果は同じ Debian 内の Codex が受け取ります。ログイン URL を Android に転送したり、クリップボードにコピーしたりする必要はありません。ログイン専用の窓は認証後に閉じるので、ほかの作業には使わないでください。

`aurora dev` でも [通常起動で保存した Firefox の互換設定](#通常起動で専用版を使う) を使います。`bash firefox.sh` でのみ Firefox が動く端末では、いったん終了してリポジトリ内で `bash firefox.sh --enable` を実行してください。

Firefox が開かなければ「やり直す」を押すか、次の手順で [デバイスコード認証](https://developers.openai.com/codex/auth/) に切り替えます。

1. ブラウザ版 ChatGPT の「設定」→「セキュリティ」でデバイスコードによるログインを有効にします。組織のワークスペースでは管理者の許可が必要な場合があります。
2. Aurora のログイン画面で「デバイスコードでログイン」を押し、端末にコードが出るのを待ちます。
3. 「スマホで開く」を押すと Android にブラウザの起動を依頼します。画面が切り替わらない場合は、コードの画面を閉じずに「Firefox で開く」を押してください。同じコードで Aurora 内の Firefox から認証できます。

どちらも開かない場合は、スマホのブラウザで [OpenAI の認証ページ](https://auth.openai.com/codex/device) を直接開きます。画面下の「コピー」で認証ページの URL だけをコピーできます。Android 側に貼り付けられない場合は、ブラウザに URL を入力してください。自分で開始したログインのコードをそのページに入力し、Termux:X11 に戻って「ログイン済み」を確認します。

ログイン URL やコードはスクリーンショットや Issue に載せないでください。Claude Code は初回に [Claude の案内](https://code.claude.com/docs/en/authentication) に従って別にログインします。

| 操作 | Termux から起動 | 内容 |
| --- | --- | --- |
| Codex の状態確認 | `aurora dev status` | アカウント情報を表示せず、ログイン状態を確認 |
| Chrome でログイン | `aurora dev phone` | Firefox と X11 を起動せずに認証 |
| 端末だけでログイン | `aurora dev login` | デバイスコードで認証。ログイン済みなら再認証せずに終了 |
| Codex × 2 | `aurora dev pair` | Codex、Review、Bash の 3 タブ。Review は Codex の読み取り専用モード |
| Codex ＋ Claude | `aurora dev mix` | Codex、Claude、Bash の 3 タブ |

作業フォルダを選ぶと、どのタブも同じフォルダで起動します。画面下のタブ名を押すと切り替わります。例えば Codex に「検索ボタンの不具合を直して」と頼み、変更後に Review に「差分を読んで、テストが足りない箇所を教えて」と頼みます。依頼や回答は他のタブに転送されません。

両方の AI に編集を頼むなら、作業コピーを 2 つ用意し、別々のフォルダを選んで「Codex」と「Claude Code」を個別に開いてください。

1 回の指示で調査を分担させたいときは、単独の「Codex」で「サブエージェントを 2 人使い、片方は実装、もう片方はテストを読んで、原因の候補をまとめて」と頼めます。[Codex のサブエージェント](https://developers.openai.com/codex/subagents/) は親の権限設定を引き継ぎます。利用枠や料金は各サービスの契約によります。

`Ctrl+B` を押して離し、`d` を押すと tmux から離れます。同じ作業フォルダで同じ組み合わせを選ぶと、セッションが動いている間は再接続できます。Aurora からのログアウトや Android によるプロセス終了をまたぐ復元は保証できません。

手動で分割する場合は単独の「tmux」を押します。`Ctrl+B` の後に `%` で左右、`"` で上下に分割できます。こちらは従来の `aurora` セッションに接続します。

### Fold での動作確認

インストール後に Termux で実行します。Codex だけを使う場合は `aurora dev verify codex` で確認できます。デスクトップは閉じたままで構いません。

```bash
aurora dev verify
```

一時的なホームと仮想端末で、初回起動の画面まで進むか確認します。起動時に通信する場合がありますが、ログインやモデルへの依頼は行いません。普段のログイン状態にかかわらず、テーマやログイン方法の選択画面が出れば正常です。

| 表示 | 確認できたこと |
| --- | --- |
| `Debian  aarch64` | PRoot が Debian を起動しました。`page` はメモリのページサイズです。 |
| `claude  OK` と `codex  OK` | 両方の初期画面を確認しました。 |
| `codex sandbox  OK` | Codex の保護機能を有効にしたまま、コマンドで一時ファイルを読み取れました。 |
| `codex files  OK` | Codex がファイルモードで一時ファイルの中身を正しく取得しました。 |

`codex sandbox  NG` で `codex files  OK` なら、[ファイルモード](#codex-ファイルモード) を使えます。通常のシェルは動かないため、検査の終了コードは 3 のままです。`codex files  NG` なら、Termux で `aurora dev install codex` を実行してから `aurora dev verify codex` で再確認してください。

「AI 開発」と `aurora dev codex` は、共有バックグラウンドサーバーを使わずに `codex --no-daemon` を起動します。古い Codex でこのオプションが認識されない場合は `aurora dev install codex` で更新します。

次に `aurora dev claude` と `aurora dev codex` を一つずつ起動します。それぞれログイン後に `/exit` で Termux に戻ります。両方のアカウントで実際に読み取りを試す場合だけ、次を実行してください。

```bash
aurora dev live
```

`y` と入力すると利用枠を消費し、料金が発生する場合があります。Aurora はツールごとに新しい一時フォルダを用意し、モデルに `probe.txt` を読ませます。Claude Code には Read だけを、Codex にはファイルモードの読み取り用ツールを渡します。ファイル内の乱数は質問文に含めません。返答が一致したときだけ `OK` を表示します。各ツールの制限時間は 120 秒です。編集や GitHub への書き込みは試しません。

読み取れなければ同じ依頼内の足し算に答えるよう指定しています。計算だけ正しい場合は、モデルが応答できてもファイルを読めなかったと判定し、`NG` を表示します。

片方だけなら `aurora dev live claude` または `aurora dev live codex` を使います。Debian ユーザーのログインを使い、シェルの API キーは引き継ぎません。相談時は判定行だけ共有し、ログイン画面は送らないでください。

### Codex ファイルモード

Galaxy Fold の PRoot では Codex の初期画面が開いても、コマンドの実行前に「マウントを隔離できません」と出ることがあります。[Codex 側の報告](https://github.com/openai/codex/issues/47402) と同じ症状です。ファイルモードは Codex の [MCP 連携](https://developers.openai.com/codex/mcp/) を使い、シェルを起動せずにファイルをやり取りします。

1. 「AI 開発」で Debian の `~/Projects` 以下にあるプロジェクトを一つ選び、「Codex ファイル」を押します。Termux から `aurora dev files` を実行するか、フォルダが未選択の場合は、専用の `~/Projects/AuroraFiles` が開きます。
2. 初回は Codex にログインし、画面のパスを確認して `y` で開始します。空のフォルダなら「project_propose で hello.py に、今日の日付を表示する Python プログラムを新規提案して」と頼んでみてください。
3. `/exit` で Codex を終了すると、Aurora がファイルごとに差分を表示します。`y` を入力したファイルだけ保存します。Enter で見送った案や、異常終了した回の案は残りません。実行やテストには「Bash」を使います。

保存時に元のファイルが変わっていた場合は、上書きせずに別名で残すか確認します。表示された保存先を確認して `copy` と入力すると、同じフォルダに `aurora-draft-` で始まるテキストファイルとして変更案を残せます。Enter だけなら破棄します。別名で保存しても、元のファイルには反映していないため、終了時に件数を表示します。

このモードでは Codex のシェルを無効にして読み取り専用のサンドボックスを指定します。Aurora は標準入出力でローカルのファイルツールと接続します。待ち受けポートを開いたり、Codex の設定ファイルを書き換えたりしません。選択したフォルダの内容は AI に送られ得るので、共有できるファイルだけを入れてください。

ファイルツールは UTF-8 のテキストを 1 ファイル 96 KiB まで扱います。隠しファイル、シンボリックリンク、複数のハードリンクを持つファイル、代表的な鍵ファイルは対象外です。変更案は一度に 16 ファイルまでです。既存の実行ファイルや、提案後に更新されたファイルの上書きは拒否します。新規ファイルは既存フォルダ内に作れます。シェルでのテスト実行や Git 操作は自動化しません。

### うまく動かないとき

Termux の `aurora dev doctor` は Node.js、npm、tmux、Claude Code、Codex の起動とバージョンを確認します。省略したツールも未導入と表示します。アカウントや推論はテストしません。Codex のログイン状態だけを確認するには `aurora dev status` を使います。

Android の PRoot では Linux の名前空間やサンドボックスが使えず、起動後にエージェントのコマンド実行が失敗する場合があります。Aurora は各ツールの承認や保護設定を変更しません。必要な機能が使えない場合は、Aurora の Bash から自分の Linux 開発機に SSH で接続して実行する方法もあります。

### 終了コードの見方

| 表示 | 対処 |
| --- | --- |
| `127` または `command not found` | Termux なら `bash start.sh doctor` 、Debian の開発ツールなら `aurora-dev doctor` でインストール状態を調べます。 |
| `137` | プロセスが強制終了されました。ほかのアプリを閉じて再試行し、Android の省電力設定を確認します。この数字だけでは原因は絞れません。 |
| `135` や `139` 、`signal 11` | `aurora shell` が開かなければ、Aurora を閉じ、Termux で `pkg update && pkg install proot proot-distro` を実行して再確認します。シェルが開く場合は `exit` で戻り、`aurora dev verify claude` などで切り分けます。 |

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
| Fold の表示判定とウインドウの位置 | [layout.py](../desktop/layout.py) ・ [xscreen.py](../desktop/xscreen.py) |
| ステージとコントロールセンター | [stage.py](../desktop/stage.py) ・ [controls.py](../desktop/controls.py) |
| 壁紙の曲線 | [coast.svg](../desktop/coast.svg) |
| 夜の配色、Dock の並びとサイズ | [model.py](../desktop/model.py) |
| パネル、検索画面、Dock のスタイル | [shell.css](../desktop/shell.css) |
| ウインドウのボタンと枠 | [theme/build.py](../desktop/theme/build.py) |
| アプリの配色やサイドバー | [theme/gtk.css](../desktop/theme/gtk.css) |
| フォルダーの絵 | [folders/build.py](../desktop/folders/build.py) |
| 初回の Xfce 設定 | [defaults.py](../desktop/defaults.py) |

編集後はログアウトしてから Termux で `bash install.sh` を実行します。既存の Xfce 設定ファイルは初期化しません。デスクトップでテーマを変えた場合は「外観」と「ウィンドウマネージャー」の両方で Aurora を選び直してください。

## 開発用テスト

通信速度メーターは Android の `app_process` で [AuroraTraffic.java](../compat/AuroraTraffic.java) のコンパイル済みコードを実行します。同梱のファイルと照合するには、Linux で JDK 21、Android SDK 35、Build Tools 35.0.0 を用意し、`ANDROID_HOME` に SDK の場所を指定してリポジトリのルートで実行します。

```bash
bash compat/build-traffic.sh | cmp - compat/traffic.dex.b64
```

`bash tests/start.sh` は仮想端末で番号メニューの全項目と管理外コマンドの起動拒否を検証します。`bash tests/host.sh` は Termux と PRoot のコマンドを模擬し、再インストール、起動引数、競合の検出、終了処理を確認します。`python3 tests/preview.py` は [デザインの参考図](preview.svg)を生成します。README の画像は仮想ディスプレイ上で撮影しています。

[画像生成の実モデルテスト](../tests/draw-live.sh) は使い捨ての Linux 環境でモデルを取得し、ネットワークを遮断してから風景画を生成します。Android 向けには [NDK でのビルド](../.github/workflows/draw-android.yml) を別途確認します。

[Qwen の実モデルテスト](../tests/qwen-live.sh) は Linux ARM64 の一時ディレクトリに約1.3 GB をダウンロードし、モデルの検証と日本語での応答を試します。通常の単体テストと画面操作テストでは模擬応答を使います。

[開発ツールのテスト](../tests/agents-smoke.sh) は Linux ARM64 で PRoot 5.5.0 をビルドします。PRoot 内の一般ユーザーで Bash の起動、公開パッケージの導入、バージョン表示、Claude Code と Codex の初期画面を検査します。途中で失敗するとテストは通りません。Codex の App Server からファイルツールを呼び出し、一時ファイルの値が一致することも必須です。Docker が Codex のサンドボックス起動を制限した場合は、コマンド実行の未確認を警告として記録します。スマホでは Termux が配布する PRoot を使います。Android 実機とログイン後の動作は [Fold での動作確認](#fold-での動作確認) で確かめます。

このテストの最後に [Firefox](../tests/firefox-arm64.sh) で新旧の設定を比較します。ローカルの JSON 6,000 件を読み込み、絞り込みと並べ替えをして上位60件のレイアウトが決まるまでを測ります。各回の表示内容を照合し、最初の2回を除く7回の処理時間と中央値を出力します。通信や画面への描画時間は含みません。

[更新テスト](../tests/upgrade.sh) は事前検査や切り替えの失敗を模擬して旧版を確認します。

[仮想画面の操作テスト](../tests/x11.sh) では、1440 × 960 から 420 × 860 への切り替え、セーフモードの再配置、Firefox と Links2 の起動を確認します。高解像度のテストは 2208 × 1768 と 1080 × 2400 を往復します。いずれもテスト用の画面サイズです。テレビ共有は操作画面からボタンを押し、対応する起動要求が届くところまでを検査します。Android 実機の画面とテレビの映像はテスト対象に含みません。

[ARM64 のテスト](../tests/termux-firefox.sh) は Linux 上で Termux の PRoot をビルドし、システム呼び出しを一部制限して描画を検査します。高速化を使う場合と切った場合の両方で [仮想 X11 の Firefox](../tests/firefox-arm64.sh) も起動します。

通常はローカルのページを使います。使い捨ての ARM64 テストコンテナで `TEST_YOUTUBE=1` を指定した場合だけ、高速化を切った Firefox で YouTube 公式トップにアクセスし、ウィンドウのタイトルを確認します。ログインや動画の選択はしません。この結果は自動テストの合否に含めません。Android と Termux:X11 での動作は実機で確認してください。

[Firefox のテスト](../tests/page.py) はローカルの HTTP サーバーからページを読み込み、通常版と互換版で短い VP9 動画を再生します。[YouTube 専用ウインドウのテスト](../tests/av.py) では起動先の URL を確認した後、テスト用に生成した動画に切り替え、映像の色と PulseAudio の仮想出力に届いた 997 Hz の音を調べます。この動画テストでは YouTube への接続や端末のスピーカー出力は検証しません。

```bash
docker run --rm -v "$PWD:/src:ro" debian:trixie bash /src/tests/debian.sh
```

## 設計の参考にしたプロジェクト

[mac-desktop](https://github.com/Robxmai/mac-desktop) のウインドウ切り替え、[MacDesk-X11](https://github.com/Jorgeprdz/MacDesk-X11) の画面変更への対応、[Foldiux](https://github.com/Ezmanw/Foldiux) の画面に合わせた操作配置を参考に、Aurora の GTK と Tk で実装しています。[PrimeBook](https://github.com/bhuvan0x/Termux-Debian-XFCE-X11) と [UbuntuX](https://github.com/techydude-ubuntux/UbuntuX) の Dock やテーマの切り替えも比較しました。これらのインストールは不要です。

## バックアップと削除

自動処理を使っていれば `aurora auto stop` で止めます。作業を保存してログアウトし、Debian シェルを閉じてから Termux でバックアップを作れます。バックアップには個人ファイル、ブラウザのデータ、AI ツールの認証情報や SSH 鍵が含まれる場合があります。公開リポジトリには置かないでください。

```bash
cd "$HOME"
proot-distro backup aurora --output "aurora-$(date +%Y%m%d-%H%M%S).tar.gz"
```

環境を削除する場合のみ、バックアップ先と内容を確認してから次を実行します。Debian 内で作成したファイルも消えます。Termux と Termux:X11、取得済みのソースは残ります。

```bash
proot-distro remove aurora && rm -f "$PREFIX/bin/aurora"
```
