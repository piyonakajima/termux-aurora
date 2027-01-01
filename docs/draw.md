# Aurora Draw

[English](#english) · [日本語](#日本語) · [简体中文](#简体中文)

## English

Aurora Draw is optional. The standard desktop installation skips the image model. Running `aurora draw setup` installs [Hassaku LCM Q8][model] (1.76 GB), an illustration model intended for adults. It may produce sexually explicit content, even when the prompt does not request it.

Log out of Aurora and close Debian shells. In 64-bit Termux, use Wi-Fi and allow about 5 GB of free space for the build and download. If you have already updated the desktop, run only the last line.

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only &&
aurora draw setup && aurora draw
```

Setup builds [stable-diffusion.cpp][engine], verifies the model and renders a landscape to measure the time per image. Keep Termux open. After setup, you can turn off the network and try a different scene.

```bash
aurora draw generate "lighthouse on a rocky coast, evening light"
```

Termux saves each PNG to `~/Pictures/Aurora/`. Use `aurora draw status` to check the model and storage paths. [Back to the desktop guide](../README.md#offline-image-generation)

### Fast 512

After the regular setup, run `aurora draw setup --fast && aurora draw`. This fetches the [TAESD decoder][taesd] once (9.8 MB) and verifies its SHA-256. It uses the existing engine and checkpoint. Aurora renders the same landscape on the CPU and, if available, also tests Vulkan for decoding. Test pictures are discarded. The desktop opens with the faster successful method. Rerun setup to measure again.

**高速 512** renders at 512 × 512 with one LCM step. If the timing leaves room, setup tries two steps and keeps them only if they finish within 29 seconds. Fine details may be softer than **標準 512**. Single-image timing includes the device check, loading, generation and saving. The 30-second target depends on the phone, temperature and prompt. A slow render still finishes.

Use `aurora draw generate --fast "morning mist over a lake"` for CPU, add `--gpu` for Vulkan decoding, or run `aurora draw bench --fast` to compare. All three work offline after setup.

### Vulkan and quick drafts

Keep the CPU installation. Run `aurora draw setup --gpu` in Termux to add the optional Vulkan engine and test a 256 × 256 landscape. The first build may take a while. Aurora reuses the verified model. When the GPU is ready, select **GPU** and **プレビュー 256** to try a composition. Use **貼り付け** to replace the whole prompt from the clipboard. **標準 512** starts a fresh render at 512 × 512.

On Adreno 840, Aurora submits smaller batches of GPU work in sequence. If the setup render exits with code 1, Aurora retries once with text encoding and image decoding on the CPU. The four denoising steps still use Vulkan. A successful retry saves this choice for that adapter and labels it **GPU＋CPU**. Repeat setup to retest the preferred 256 × 256 path.

In standard 512 × 512 mode on Adreno 840, Aurora also requests block-level denoising and Flash Attention. If Vulkan reports `DEVICE_LOST` before the image decoding stage, a normal GPU render retries once in a new process with the same prompt, seed and resolution. **CPU描画＋GPU復元** means that the CPU ran all four denoising steps and Vulkan decoded the image in tiles. Only a verified success saves this choice for 512 × 512. The preview setting is independent. Try normal generation first. Benchmarks use the saved mode without any retry and identify the accelerated stage.

Choose **速度比較** and **比較開始** to measure one CPU run followed by one GPU run. Each includes loading the model, the selected steps and PNG encoding. Both runs share the same prompt, image size and seed. The displayed speed ratio divides CPU time by GPU time. A value below 1 means the CPU finished first. Only the GPU image is saved. Aurora declines to report a ratio if it cannot verify Vulkan computation. Some operations can still run on the CPU.

Progress follows completed stages. Time remaining is an estimate based on the previous run at that size on that backend or on the sampling steps just completed. In Termux, run `aurora draw bench --preview` or `aurora draw bench`. Use `aurora draw status` to see the most recent successful result.

## 日本語

Aurora Draw は追加機能です。通常のデスクトップ導入時には画像生成モデルを取得しません。`aurora draw setup` を実行すると、成人向けのイラストモデル [Hassaku LCM Q8][model]（約 1.76 GB）を取得します。意図しなくても性的な表現が含まれる場合があります。

Aurora からログアウトし、Debian シェルを閉じます。Wi-Fi に接続し、ビルド用の一時ファイルを含めて 5 GB ほど空きを確保してください。64 ビット版の Termux で実行します。デスクトップを更新済みなら最後の行だけで始められます。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only &&
aurora draw setup && aurora draw
```

初回は Termux を開いたままにしてください。[stable-diffusion.cpp][engine] をビルドし、モデルを検証してから、朝の湖を描いて所要時間を表示します。準備が済んだら、機内モードで別の風景も試せます。

```bash
aurora draw generate "lighthouse on a rocky coast, evening light"
```

画像は Termux の `~/Pictures/Aurora/` に PNG で保存します。`aurora draw status` でモデルの検証と保存先の確認ができます。[操作方法とトラブル対処](guide.md#aurora-draw-でイラストを描く)

### 高速 512

通常の準備が済んだ端末で、Termux から実行します。

```bash
aurora draw setup --fast && aurora draw
```

初回だけ軽量な画像復元モデル [TAESD][taesd]（約 9.8 MB）を追加し、SHA-256 を照合します。生成エンジンと Hassaku はそのまま使います。CPU で朝の湖を描き、Vulkan 版があれば復元に GPU を使った場合も測ります。テスト画像は残りません。次回から「高速 512」と実測で速かった方式を選んだ状態で開きます。再計測には同じコマンドを使えます。

最初から 512 × 512 で描きます。描画は原則 1 ステップです。時間に余裕がある場合は 2 ステップも試し、実測で 29 秒以内なら採用します。細部が粗く感じたら「標準 512」に戻してください。通常の高速生成では機器の確認、モデル読み込み、生成、保存を含む時間を表示します。端末の発熱や入力内容で 30 秒を超えても、最後まで生成します。

準備後はオフラインで使えます。Termux では `aurora draw generate --fast "morning mist over a lake"` で CPU 生成、`--gpu` の追加で GPU 復元、`aurora draw bench --fast` で両者を比較できます。

### GPU で下描きと速度比較

CPU 版を残したまま、Termux で `aurora draw setup --gpu` を実行します。既存のモデルを再利用し、Vulkan 版の動作を 256 × 256 の風景画で確認します。端末でビルドする場合は時間がかかります。

Adreno 840 では GPU に渡す処理を小分けにします。セットアップ中の描画が終了コード 1 で止まった場合は、文章解析と画像復元を CPU に任せて一度だけ再試行します。描画の 4 ステップには Vulkan を使います。再試行に成功すると、その GPU 用に設定を保存し、次回から「GPU＋CPU」と表示します。セットアップをやり直すと、256 × 256 では最初の設定から試します。

Adreno 840 の「標準 512」では、描画の計算をさらに分割し、対応していれば Flash Attention を使います。まず「GPU」で 1 枚生成してください。画像復元に入る前に `DEVICE_LOST` が発生した場合、同じ英文、シード、解像度を使って別のプロセスで一度だけ再試行します。「CPU描画＋GPU復元」は CPU が 4 ステップの描画を行い、GPU が小分けに画像を復元する方式です。GPU での復元と出力を確認できた場合だけ「標準 512」用に設定を保存します。「プレビュー 256」の設定は変わりません。速度比較では保存した方式を使い、途中で失敗しても自動では再試行しません。

「貼り付け」で入力欄をコピーした英文に置き換えます。端末と共有できない場合は Termux:X11 のクリップボード同期を確認してください。構図を試すなら「プレビュー 256」、大きく描き直すなら「標準 512」を選びます。通常の生成では毎回シードが変わるので、下描きと同じ構図になるとは限りません。

「速度比較」からサイズを選び、「比較開始」を押します。CPU、GPU の順に同じ英文・サイズ・シードで各1回生成します。計測はモデルの読み込みから指定したステップ数の描画、PNG の書き出しと確認までです。倍率は CPU の秒数を GPU の秒数で割った値です。1倍を下回ると CPU の方が速いことを示します。GPU 側の画像だけを保存します。

進捗率は完了した処理段階から求めた目安です。残り時間には同じサイズと処理方式での前回の所要時間や、今回の各描画ステップの実測値を使います。初回は最初のステップが終わるまで時間を表示できないことがあります。

```bash
aurora draw bench --preview
aurora draw bench
aurora draw status
```

1行目は 256 × 256、2行目は 512 × 512 の比較です。どちらも朝の湖の例文を使います。最後の行で直近の成功結果を確認できます。Vulkan が担当する描画または画像復元の実行を確認できない場合、倍率を出しません。一部の処理には CPU も使います。発熱や初回のシェーダー準備で所要時間は変わります。

## 简体中文

Aurora Draw 是可选功能。安装桌面时不会下载图像模型。运行 `aurora draw setup` 会下载面向成年人的插画模型 [Hassaku LCM Q8][model]（约 1.76 GB）。即使提示词没有相关要求，也可能生成露骨的色情内容。

退出 Aurora 并关闭 Debian 终端。连接 Wi-Fi，预留约 5 GB 可用空间，然后在 64 位 Termux 中运行以下命令。如果桌面已更新，只需运行最后一行。

```bash
cd ~/termux-aurora && git pull --ff-only && bash install.sh --desktop-only &&
aurora draw setup && aurora draw
```

首次设置时请保持 Termux 在前台。安装程序会编译 [stable-diffusion.cpp][engine]，校验模型，绘制一张清晨的湖景并显示耗时。之后可以断开网络，试着画另一幅风景。

```bash
aurora draw generate "lighthouse on a rocky coast, evening light"
```

图片以 PNG 格式保存在 Termux 的 `~/Pictures/Aurora/`。运行 `aurora draw status` 可校验模型并查看保存路径。[返回桌面指南](README.zh-CN.md#离线生成图片)

### 快速生成 512

完成普通安装后，运行 `aurora draw setup --fast && aurora draw`。首次只需额外下载约 9.8 MB 的 [TAESD 解码器][taesd] 并校验 SHA-256。程序用相同的风景图测试 CPU。如已安装 Vulkan 版本，还会测试 GPU 解码。测试图片会自动删除，桌面默认选择速度较快的方案。

「高速 512」直接以 512 × 512 生成，默认采样一步。时间充裕时会测试两步，实测不超过 29 秒才采用。细节可能较粗糙，需要更多细节时可切回「標準 512」。耗时包括设备检查、加载、生成和保存。30 秒是目标，实际耗时取决于设备、温度和提示词。超过 30 秒仍会继续生成。

安装后支持离线运行。`aurora draw generate --fast "morning mist over a lake"` 使用 CPU，加 `--gpu` 可用 GPU 解码，`aurora draw bench --fast` 可比较两种方式。

### Vulkan 加速和速度对比

在 Termux 中运行 `aurora draw setup --gpu` 添加 Vulkan 引擎，保留 CPU 版本并复用已校验的模型。首次编译可能需要一些时间。程序会生成一张 256 × 256 的风景图来验证 GPU。点击「貼り付け」可将输入框内容替换为复制的英文。用「プレビュー 256」试构图，或选「標準 512」重新绘制大图。

在 Adreno 840 上，Aurora 将 GPU 任务分成小批次依次提交。如果安装测试以代码 1 退出，程序会重试一次，改由 CPU 处理文本编码和图像解码，四步去噪仍使用 Vulkan。重试成功后，程序会为该 GPU 保存设置并显示「GPU＋CPU」。再次运行安装测试可重试 256 × 256 首选配置。

在 Adreno 840 上，标准 512 × 512 模式会分块计算，并在支持时使用 Flash Attention。请先用 GPU 生成一张图。如果在解码前出现 `DEVICE_LOST`，程序会在新进程中使用相同的提示词、种子和分辨率重试一次。「CPU描画＋GPU復元」表示 CPU 负责四步去噪，GPU 分块解码。仅在确认 GPU 已完成解码且输出成功后，程序才会单独保存此 512 × 512 配置。速度对比使用已保存的配置，不会自动重试。

选择「速度比較」和「比較開始」，使用相同的提示词、尺寸和随机种子，依次在 CPU 和 GPU 上各生成一次。计时包含模型加载、所选步数的绘制和 PNG 编码。速度比等于 CPU 耗时除以 GPU 耗时，小于 1 表示 CPU 更快。只保存 GPU 图片。无法确认 Vulkan 实际参与去噪或解码时，不显示速度比。部分运算仍可能使用 CPU。

进度取决于已完成的阶段。剩余时间根据同一设备和尺寸上次的耗时或本次已完成的采样步骤估算。在 Termux 中运行 `aurora draw bench --preview` 或 `aurora draw bench`，通过 `aurora draw status` 查看最近一次成功的结果。

[taesd]: https://huggingface.co/madebyollin/taesd/tree/9565f9356505d7c3537d0e15c558520ed95142ee
[model]: https://huggingface.co/mzwing/Hassaku-LCM-GGUF/blob/dee21bae6ec0886f18244e9562e74a17a8d03bf5/hassakuHentaiModel_v13-LCM.q8_0.gguf
[engine]: https://github.com/leejet/stable-diffusion.cpp/tree/400a53052b71177602590abfb33f8a39829d7d0a
