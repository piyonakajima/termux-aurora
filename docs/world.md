# Aurora World

## 日本語

Galaxy Fold 上の Aurora で、AI ダンジョンとデスクトップ住人「ミカ」をひとつのアプリから楽しめます。
Aurora の左上の山メニューの「AI ワールド（ダンジョン・住人）」、起動メニュー18番、または Termux の `aurora world` で開きます。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only && aurora world
```

Aurora と Debian のシェルは先に終了してください。既に Qwen を導入済みなら追加モデルのダウンロードは不要です。未導入の場合のみ、オンラインで `aurora llm setup` を実行してから「AI 再確認」を押してください。

- **AI ダンジョン**：2択で探索し、階を進み、体力・ゴールド・遺物を集めます。確定した結果に対して Qwen が情景を描写します。移動や保存は即時で、画像生成や AI の応答待ちを必要としません。生成中に移動しても前の部屋の文章が上書きされません。
- **AI デスクトップ住人**：ミカに話しかけ、「覚えて」またはダンジョンの「住人に思い出を渡す」で本人が指定した記憶を保存します。次の起動でも確認できます。「常駐」は住人を小さいウインドウで手前に表示します。Aurora の終了・端末のスリープ中に生成を続けるわけではありません。
- モデルを通常の Qwen チャットと同時に読み込みません。AI 生成中も画面は切り替えられますが、1つの生成を終えてから次の質問を送ります。「中止 / 解放」で通常の Qwen に戻れます。
- 初回モデル導入後は端末内だけで動作する設計です。モデルがない・使用中の場合でも定型描写、探索、選んだ記憶は利用できます。AI 出力からコマンドやゲームの値を実行することはありません。

保存先は Debian ホームの `~/.local/share/aurora/world/`（`dungeon.json` と `resident.json`）。通常の会話履歴や Obsidian の内容は読み込みません。会話は保存せず、自分で預けた記憶のみ保存します。「記憶を消す」で消去できます。ゲーム状態と記憶は別々のファイルに保存されます。
実機上の推論速度は機種・モデルに依存します。

## English

Launch **AI World (Dungeon & Resident)** from Aurora’s mountain menu, option 18 of the launcher, or `aurora world`. The update command above works with the existing installation. Run `aurora llm setup` only if Qwen is not already installed.

- Explore a procedural dungeon with two choices per encounter, collect relics, rest, and advance through floors. Local Qwen narrates the result without controlling game state. Movement and saves do not wait for inference.
- Meet Mika, a fictional desktop companion. Explicitly save one memory, share your latest adventure event, or chat privately. Pin the resident in a compact window while Aurora is onscreen. No generation while the desktop is closed or the phone sleeps is promised.
- Both views use the existing local Qwen model and serialize turns. Release the connection to use regular Qwen chat. Exploration, saves and saved memory work even without a model. No automatic image generation or cloud API is required.

Separate local files in `~/.local/share/aurora/world/` store game progress and explicitly saved memory. Conversation text is not saved automatically; the app never reads your notes or prior conversations. Delete the memory from the resident tab.

## 简体中文

从 Aurora 左上角菜单、启动菜单第 18 项或 Termux 命令 `aurora world` 打开 AI 世界。
更新命令如上。如果已经安装 Qwen，无需下载新的模型；未安装时仅首次联网运行 `aurora llm setup`。

- **AI 地牢**：通过两个选项探索、收集遗物、休息及进入下一层。Qwen 在本机生成情景文字，游戏状态由确定性规则处理，移动和保存无需等待生成。
- **桌面住民 Mika**：聊天或明确保存一条记忆，也可将最近的冒险事件交给她，下次启动仍可查看。可以在 Aurora 中置顶小窗口；关机或休眠期间不会保证持续推理。
- 两个界面共用现有 Qwen 模型，一次仅执行一个推理。可释放连接后打开普通 Qwen 聊天。不依赖云端 API 或图像生成；没有模型也能探索及保存记忆。

进度与明确保存的记忆分别存放在 Debian 主目录的 `~/.local/share/aurora/world/`。不会自动保存对话或读取笔记。
