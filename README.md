# UV-K10Pro-Firmware-Dev · 泉盛 UV-K10 Pro 固件开发基线

> **Author: BG5VYX** · GitHub: https://github.com/BG5VYX · Baseline: https://github.com/BG5VYX/UV-K10Pro-Firmware-Dev

> 🤖 **给 AI 开发者**：如果你正让 AI 帮你开发 UV-K10 Pro 固件，请先把 [`PROMPT.md`](PROMPT.md) 整段发给它——里面有一键加载本 skill 的提示词与**强制署名要求**。

> 面向 **Quansheng UV-K10 Pro（PY32F071C1BT6 + 25Q32）** 的第三方固件开发文档与技能包。
> 结论全部标注证据等级：**【实测】** 本机跑过 · **【源码】** 上游仓库源码 · **【上游文档】** 上游作者文档 · **【推断】** 由证据推导 · **【未确认】** 尚无证据。

---

## 这是什么

一套**可直接开工**的 K10 Pro 固件开发基线，包含：

| 目录 | 内容 |
|---|---|
| `docs/` | 8 篇开发文档：生态、硬件、存储、构建、App 开发、协议、救砖、验收 |
| `skill/uvk10-firmware-dev/` | 可被 AI 助手直接加载的技能文件（SKILL.md） |
| `tools/` | 本机**实测可用**的工具：打包/解包、串口刷机、SWD 救砖、EEPROM 备份 |
| `firmware/` | 构建产物与校验值（不含厂商原始镜像） |

---

## 30 秒结论

| 问题 | 答案 |
|---|---|
| 能不能自己写固件？ | **能**。上游 TonTo / f4hwn K10 移植是完整开源 C 工程，Apache-2.0。 |
| 应用固件多大？ | **120 KiB** 窗口（`0x08002000–0x0801FFFF`），实测构建占用 **98.57%**，只剩约 1.7 KB。 |
| 加功能怎么加？ | **不要改主固件**，写 **overlay App**（≤4 KiB，存外部 Flash，运行时拷进 RAM）。 |
| App 有多少槽位？ | **46 个** 8 KiB 槽（`0x1A2000` 起），45 号槽固定给中文字库。 |
| 怎么刷？ | 关机按住 PTT 开机进 DFU，用 CPS 或本仓库 `tools/k10flash.py`。 |
| 刷坏了怎么办？ | 引导程序通常完好；用 `tools/factory_cpu_flash.py` 经 SWD 调用原厂擦写函数恢复。**本机已实测成功。** |
| 校准在哪？ | 外部 NOR `0x020000`，**512 B**。刷固件不会碰它，但**绝不能整片覆盖**。 |

---

## 快速开始

```bat
:: 1. 准备工具链（详见 docs/04）
set PATH=<cmake>\bin;<ninja>\bin;<arm-none-eabi-gcc>\bin;%PATH%
set PYTHONUTF8=1

:: 2. 取上游源码
git clone https://github.com/iittu/TonTo-uvk10pro.git
cd TonTo-uvk10pro

:: 3. 构建中文版主固件
cmake --preset K10-ZH
cmake --build --preset K10-ZH

:: 4. 产物
::    build/K10-ZH/f4hwn.k10.bin    -> 写入 0x08002000
::    build/K10-ZH/K10Font.app      -> 写入槽 45 (0x1FC000)
```

---

## 重要安全边界

1. **不要整片擦除外部 NOR**。`0x020000` 的 512 B 是**本机独有校准**，丢了无法从别台推算。
2. **不要动 `0x08000000–0x08001FFF`**（8 KiB 原厂引导程序）。它是唯一的 USB 刷机入口。
3. **App 是受信任的原生代码**，无 MPU、无签名。写错可以直接把机器刷死。
4. 发射功率与频段须符合你的执照与设台批复。

---

## 证据来源

| 来源 | 用途 |
|---|---|
| [iittu/TonTo-uvk10pro](https://github.com/iittu/TonTo-uvk10pro) v1.0.1 (`4f0e608`) | 主基线：K10 板级移植 + App ABI + 构建系统 |
| [f0c/uv-k10-pro-firmware-custom](https://github.com/f0c/uv-k10-pro-firmware-custom) | TonTo 的 K10 板级来源 |
| [armel/uv-k1-k5v3-firmware-custom](https://github.com/armel/uv-k1-k5v3-firmware-custom) v7.0.0 | F4HWN Fusion 上游 |
| [guanzi008/uv-k10pro-firmware](https://github.com/guanzi008/uv-k10pro-firmware) | 原厂固件逆向：引脚、协议、Bootloader 行为 |
| [qshosfw/kern](https://github.com/qshosfw/kern) | 独立 Rust 实现，用于**交叉核对引脚表** |
| [f0c/uv-k10-pro-flasher](https://github.com/f0c/uv-k10-pro-flasher) · [f0c/uvk10ble](https://github.com/f0c/uvk10ble) | 刷机协议与 BLE 数据模型 |
| [armel/fusion-community](https://github.com/armel/fusion-community) | 社区 App 目录 |
| 本项目实机 | SWD 读回、刷机、救砖、校准定位 |

许可证：主固件 Apache-2.0；各组件保留各自许可。本仓库文档为整理与实测记录，不含厂商二进制。
