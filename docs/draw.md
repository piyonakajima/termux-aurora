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

[model]: https://huggingface.co/mzwing/Hassaku-LCM-GGUF/blob/dee21bae6ec0886f18244e9562e74a17a8d03bf5/hassakuHentaiModel_v13-LCM.q8_0.gguf
[engine]: https://github.com/leejet/stable-diffusion.cpp/tree/400a53052b71177602590abfb33f8a39829d7d0a
