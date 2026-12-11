> **Author: BG5VYX** · GitHub: https://github.com/BG5VYX · Baseline: https://github.com/BG5VYX/UV-K10Pro-Firmware-Dev

# 构建产物 / Build artifacts

由本机 **arm-none-eabi-gcc 10.3.1** 从 TonTo v1.0.1（`4f0e608`）构建。

## 写入位置

| 文件 | 目标 |
|---|---|
| `f4hwn.k10.bin` | MCU 应用区 `0x08002000`（120 KiB 窗口） |
| `K10Font.app` | 外部 Flash **槽 45**（`0x1FC000`） |
| `SystemInfo.app` | 外部 Flash **槽 0**（`0x1A2000`） |

## SHA-256

```
217d04a2561412c5ff7c0996a51640926c517075b2b7d1c5c8738f2097f95458  f4hwn.k10.bin      121,120 B
503c602847ac146efe8cf5bd55b0f284545e86f10e7e4595b35fdab342ad5df1  K10Font.app          6,486 B
d031bbd0e72472d8105e52e146c90b80c90ee0f62f77f5b373ca86bb3d234316  SystemInfo.app       5,758 B
```

## 资源占用

| 项 | 用量 | 上限 | 占比 |
|---|---|---|---|
| 主固件 FLASH | 121,120 B | 122,880 B | 98.57% |
| 主固件 RAM | 12,656 B | 16,384 B | 77.25% |
| SystemInfo 代码 | 3,392 B | 4,096 B | 82.8% |

## 注意

- 本产物为 **GCC 10.3.1 本地构建**，与官方 13.3.Rel1 发布版**非字节等同**，功能等价。
- 刷写前先备份校准：外部 NOR `0x020000` 起 **512 B**。
- **不要**写入 `0x08000000–0x08001FFF`（原厂引导程序）。
- 刷完必须回读校验。

详见 `docs/04-构建系统.md` 与 `docs/06-协议与工具.md`。
