# 24時間AI自律稼働

Aurora の Debian に依頼と回答を保存します。スマホを閉じている間に変更案を作り、あとから差分を見て採用できます。起動中もデスクトップやブラウザは不要です。Android が Termux を止めた場合は次の起動まで処理が止まります。

## 最初の1件

[導入済みの Aurora を更新](../README.md#24時間ai自律稼働) したら、Termux で `aurora auto` を開きます。10 でログインと利用枠を確認してください。Codex がなければ 12 で導入し、11 で Android 版 Chrome を開いて、本人の ChatGPT アカウントでログインします。認証リンクやトークンをチャットに貼らないでください。

最初は新しいファイルを1つ提案させてみます。次の例では Debian の `~/Projects/AuroraFiles` を使います。フォルダがなければ Aurora が作ります。実行すると ChatGPT の利用枠を消費します。

```bash
aurora auto add AuroraFiles '現在時刻を表示する短い Python スクリプトを clock.py として提案して'
aurora auto once
aurora auto review
```

表示された依頼番号を選びます。回答や差分を読んで、保存したい変更だけに `y` を入力します。最後に確認済みにすると、結果は残り、同じ案を再度保存する操作はできなくなります。後で見直す場合は Enter で確認待ちに戻します。提案後に元のファイルが変わると上書きできません。必要なら `copy` で別名のテキストに残せます。

## 毎日の操作

| メニュー | Termux での操作 | 動き |
| --- | --- | --- |
| 1 | `aurora auto add` | Debian の `~/Projects` 直下のフォルダを1つ選び、依頼を入力 |
| 2 | `aurora auto start` | 標準の待機を開始。最初の1件をすぐに確認 |
| 3、4 | `aurora auto status` 、 `aurora auto list` | 稼働状態と未処理の依頼、または過去の依頼を表示 |
| 5 | `aurora auto review` | 番号を選び、回答と変更案を確認 |
| 6 | `aurora auto stop` | 待機と実行中の依頼を停止。中断した依頼は保留 |
| 7 | `aurora auto once` | 待機中の先頭1件を実行して終了 |
| 8、9 | `aurora auto cancel` 、 `aurora auto retry` | 待機中や保留中の依頼を取り消す、または保留中の依頼を再登録 |
| 10 | `aurora auto check` | ChatGPT 認証と使用率を確認。プロンプトは送信しない |

1件ずつ処理します。標準モードは作業が終わると5分待ちます。ファイルは `review` で保存するまで変わりません。前の提案が前提になる依頼は、先にその提案を保存してから登録してください。

Aurora は選んだプロジェクトのテキストを Codex に渡します。公開できないコード、秘密鍵や個人情報を入れないでください。依頼をシェルの履歴に残したくないときはメニューで入力します。依頼と結果は Debian の `~/.local/share/aurora-auto` に保存します。バックアップや画面共有には注意してください。

## 利用枠と停止条件

[Codex CLI の ChatGPT ログイン](https://developers.openai.com/codex/auth/) を使います。モデルへの依頼の前に、[Codex が返す利用状況](https://developers.openai.com/codex/app-server/) を確認します。取得した Codex の枠のうち1つでも使用率が90%以上なら開始しません。利用枠を確認できないとき、未ログインのとき、実行に失敗したときも停止します。通信や利用枠が戻ったら 9 で保留を再登録し、2 で再開します。残りの依頼は待機したままです。

API キーでの実行や別モデルへの自動切替、クレジット購入は行いません。実行中の消費や、他の端末からの同時利用までは制御できません。[ChatGPT の利用状況](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits) と、購入済みクレジットや自動購入の設定も確認してください。

Codex の1回の作業は最長15分です。[ファイルモード](guide.md#codex-ファイルモード) を使い、シェルを無効にして読み取りと変更案の作成だけを許可します。1回につき最大16ファイル、1ファイル96 KiBまで。変更案のうち `.py` と `.json` は実行せずに構文を検査し、エラーなら利用枠を再確認して1回だけ作り直します。プロジェクトのテスト、APK ビルド、署名、GitHub への送信は行いません。

## 画面オフと再起動

Galaxy では「設定」のバッテリーにある「バックグラウンドでの使用を制限」から、Termux を「自動的にスリープ状態にしないアプリ」に追加します。機種により表記が異なります。[Samsung の手順](https://www.samsung.com/jp/support/galaxy-battery/optimization/)

まず 2 で待機し、0 でメニューを閉じます。画面を消して10分以上経ったら `aurora auto status` を開き、最終確認時刻が進んだかを見ます。必要なら Termux で `termux-wake-lock` を実行します。電池を消費するので、ほかの作業でも不要になったら `termux-wake-unlock` で解除します。これらは Termux 全体に効きます。Android の強制終了は防ぎきれません。

端末再起動時も開始する場合は、Termux と同じ配布元から [Termux:Boot](https://github.com/termux/termux-boot) を入れ、一度開き、`aurora auto boot-on` を実行します。起動するのは標準モードです。再起動時に通信や認証を確認できなければ止まります。解除は `aurora auto boot-off` 。今動いている待機は別途 `aurora auto stop` で停止します。

## Hermes で待機する場合

通常は 2 の標準モードだけで使えます。Hermes を試すときは待機を停止し、デスクトップと Debian シェルを閉じて、13 で導入、14 で開始します。コマンドでも操作できます。

```bash
aurora auto install-hermes
aurora auto hermes
aurora auto status
```

Hermes との連携は実験版です。初回は Wi-Fi と十分な空き容量を用意してください。Linux の検証環境では導入後に約 1.1 GiB を使いました。Galaxy では容量が異なる場合があります。

Debian に curl がなければ apt で追加します。Aurora は [公式インストーラー](https://github.com/NousResearch/hermes-agent/blob/94ad1bda538da6bf2e58b0865f19103a9dcab420/scripts/install.sh) のハッシュを照合し、同じ版のソースを取得します。専用の `hermes-install` フォルダで Python 環境を用意し、固定された依存パッケージを導入します。使うのは [Hermes Agent の定期実行機能](https://github.com/NousResearch/hermes-agent/blob/94ad1bda538da6bf2e58b0865f19103a9dcab420/cron/scheduler_tick.py) です。Gateway や Web 画面は起動しません。

Hermes は専用の一時プロファイルで [モデルを呼ばない定期実行](https://hermesagent.com/docs/guides/cron-script-only) を担当します。起動時と5分ごとの合図で Aurora が依頼を確認し、実作業は両モードとも Codex CLI に任せます。Hermes への別のログインやモデル設定は不要です。既存の Hermes の記憶、スキル、定期処理は読み込みません。起動に失敗したり、待機中に12分間合図がなければ停止します。依頼は共通なので、`aurora auto status` で停止を確認してから 2 に切り替えられます。

## Telegram から依頼する場合

初期設定では無効です。連携にはこの用途だけの Telegram ボットを使ってください。既存の受信待ちメッセージは登録時に読み飛ばすので、ほかのサービスと共用しないでください。

1. Telegram で [BotFather](https://t.me/BotFather) から専用ボットを作り、本人の個別チャットでボットに `/start` を送ります。
2. 16 または `aurora auto telegram-on` を選び、対象のプロジェクトを1つ指定します。本人の数値ユーザー ID と、ボットのトークンを Termux で入力します。トークンは Debian 内の専用ファイルに保存します。
3. 待機を開始します。本人の個別チャットから `/add READMEの改善案を作って` 、 `/status` 、 `/stop` を送れます。受信は次の確認時です。すぐ止めたい場合は Termux の `aurora auto stop` を使います。

通知は件数や依頼番号、状態だけです。結果や差分は Termux で確認してください。連携をやめるには 17 または `aurora auto telegram-off` を使います。登録済みの依頼は残ります。
