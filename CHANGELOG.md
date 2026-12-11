> **Author: BG5VYX** · GitHub: https://github.com/BG5VYX · Baseline: https://github.com/BG5VYX/UV-K10Pro-Firmware-Dev

# CHANGELOG

## v1.0.0 · 2026-12-11

首个开发基线。基于 **TonTo v1.0.1** (`4f0e608`) 建立，含本机实测验证。

### 新增

- `docs/01-生态与版本.md` — 8 个上下游仓库关系、版本钉选、三条技术路线
- `docs/02-硬件引脚与总线.md` — **三来源交叉核对的完整引脚表**、SWD 引脚、硬件坑
- `docs/03-存储地图.md` — 片内 Flash / 外部 NOR / 校准区 / App 槽 / SRAM 布局
- `docs/04-构建系统.md` — 工具链、构建命令、**4 个 Windows 构建坑**及修复
- `docs/05-App开发指南.md` — Overlay App 模型、模板、API 速查、打包、错误码
- `docs/06-协议与工具.md` — 帧格式、消息 ID、**0x2C1 块头事故复盘**、工具用法
- `docs/07-救砖与恢复.md` — SWD 救砖完整流程、失败方法记录、决策树
- `docs/08-工作流与验收.md` — 开发流程、验收清单、风险分级
- `skill/uvk10-firmware-dev/SKILL.md` — 可加载的开发技能
- `tools/` — 实测可用工具：`fw.py` `k10flash.py` `k10serial.py` `factory_cpu_flash.py` `dap.py` `backup_eeprom.py` `dump_config.py`

### 实测数据

**主固件构建**（`K10-ZH` 预设，arm-gcc 10.3.1）

| 项 | 值 |
|---|---|
| 产物 | `f4hwn.k10.bin` **121,120 B** |
| SHA-256 | `217d04a2561412c5ff7c0996a51640926c517075b2b7d1c5c8738f2097f95458` |
| FLASH | 121,120 / 122,880 B = **98.57%** |
| RAM | 12,656 / 16,384 B = **77.25%** |
| 字库 | `K10Font.app` 6,486 B，SHA-256 `503c602847ac146efe8cf5bd55b0f284545e86f10e7e4595b35fdab342ad5df1` |

**App 构建**（SystemInfo 1.3，中文）

| 项 | 值 |
|---|---|
| 产物 | `SystemInfo.app` **5,758 B** |
| SHA-256 | `d031bbd0e72472d8105e52e146c90b80c90ee0f62f77f5b373ca86bb3d234316` |
| 代码 | 3,392 / 4,096 B（82.8%） |
| 资源 | 2,302 / 3,840 B |
| 头部 | `FAP1`, abi=1, api>=3, caps=0x00000388, vma=0x20000280 |

**设备实测**

| 项 | 值 |
|---|---|
| 引导程序 | 8.01.10；`0x08000000=0x20002D80`；`0x08000004=0x080000D5` |
| 原厂应用 | 中文 8.01.49，120,812 B，MSP `0x20003F20`，复位 `0x080020D5` |
| 校准区 | 外部 NOR `0x020000`，512 B（已定位并解码结构） |
| 串口可读窗口 | `[0, 0x1FF000)` = 2,093,056 B |
| SWD 整片 | 128 KiB 可读 |

### 修复（相对上游的本地构建补丁）

1. `App/driver/eeprom_compat.c` — `label:` 后加空语句（GCC < 13 兼容）
2. `CMakeLists.txt` — `--no-warn-rwx-segment` 改为链接器能力探测
3. `CMakeLists.txt` — `-flto=auto` 改为可配置的 `-flto`（避开 Windows 上 `make` 失败）

> 使用官方 Arm GNU Toolchain 13.3.Rel1 时，以上 3 个补丁都不需要。

### 已知未确认项

- BK1080 与 Si4732 是否同机装配、天线切换方式
- 4 MiB NOR 的后 2 MiB 用途
- 外部 NOR `0x1FF000` 处 104 B 的语义
- APRS 空口双向、手机端 BLE 写频的实机验收
- 射频指标（功率/频偏/谐波）未用仪表测量

### 事故复盘

本机曾因自研刷机工具 `0x2C1` 块头漏 2 字节 reserved 字段，导致应用镜像整体左移 2 字节，设备白屏、USB 不枚举。
经 SWD 整片 dump 对比定位根因，改用「CPU 执行原厂 Bootloader 擦写函数」成功恢复。
详见 `docs/06` §6.4 与 `docs/07` §7.4/§7.5。
