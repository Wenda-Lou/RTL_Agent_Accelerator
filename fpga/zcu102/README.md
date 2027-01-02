# ZCU102 上板测试手册（SiliconPilot-V D-09-A4）

本手册用于在 **AMD/Xilinx ZCU102（`xczu9eg-ffvb1156-2-e`）** 上验证冻结版 **`tt_um_wenda_siliconpilot`（D-09-A4，4-lane INT8 点积 + 24-pin 字节桥，`FIFO_DEPTH=4`）** 的真板功能、主机串口协议与随机压力测试。

> **重要声明**：`rtl/*.sv` 与 `asic/rtl/tt_um_wenda_siliconpilot.sv` 在仓库中保持 **100% 字节级冻结未修改**。本目录下的 UART 桥与包装层仅用于 FPGA 实板功能/协议验证，不替代 IHP SG13G2 的 OpenSTA / GLS / DRC / LVS 签核。

---

## 1. 目录与文件说明

| 文件 | 作用 |
| --- | --- |
| `uart_rx.sv` / `uart_tx.sv` | `50 MHz / 115200 8N1` 串口收发模块（RX 含 2 级同步器防亚稳态） |
| `zcu102_siliconpilot_top.sv` | PL UART 命令桥，例化冻结的 `tt_um_wenda_siliconpilot`；使用 UltraScale+ `BUFGCE` 实现零毛刺单周期步进 |
| `zcu102_hw_wrapper.sv` | ZCU102 板级顶层（`IBUFDS` + `MMCME4_BASE`：`300 MHz → 50.000 MHz` + 同步复位） |
| `zcu102_hw.xdc` | 已从 Vivado `zcu102/3.4` 官方板级 XML 核对的引脚约束 |
| `tb_zcu102_siliconpilot.sv` | 自检 XSim 串口 Testbench（**15 PASS, 0 FAIL**） |
| `create_vivado_project.tcl` | 一键建 Vivado 工程并运行 XSim 行为仿真 |
| `build_zcu102_bit_xsa.tcl` | 一键综合、实现、生成 `.bit` / `.xsa` 及报告（注：仅在临时副本中将 `default_nettype none` 改为 `wire` 以规避 Vivado 2026.1 `Synth 8-6735`，零逻辑改动） |
| `host_test_zcu102.py` | PC 端 Python 实板测试脚本（复用 `reference/siliconpilot_ref/model.py` 黄金模型） |

---

## 2. 硬件引脚与 LED 指示（ZCU102 Rev 1.0/1.1 官方 XML 核对）

| 信号 | 引脚 | 电平标准 | 说明 |
| --- | --- | --- | --- |
| `sysclk_300_p` / `sysclk_300_n` | `AL8` / `AL7` | `DIFF_SSTL12` | 板载 `user_si570_sysclk`（300 MHz → MMCM 生成 50.000 MHz） |
| `cpu_reset` | `AM13` | `LVCMOS33` | 板载 `CPU_RESET` 按键（高有效） |
| `uart_rx_i` | `E13` | `LVCMOS33` | 板载 CP2108 USB-UART `uart2_PL_RX` |
| `uart_tx_o` | `F13` | `LVCMOS33` | 板载 CP2108 USB-UART `uart2_PL_TX` |
| `led_o[0]` | `AG14` | `LVCMOS33` | `~sys_rst`（常亮 = MMCM 已锁定且未按复位） |
| `led_o[1]` | `AF13` | `LVCMOS33` | `dut_rst_n`（当前驱动给 DUT 的复位状态） |
| `led_o[2]` | `AE13` | `LVCMOS33` | `dut_ena`（当前驱动给 DUT 的 `ena`） |
| `led_o[3]` | `AJ14` | `LVCMOS33` | `wr_ready`（`uio_out[2]`） |
| `led_o[4]` | `AJ15` | `LVCMOS33` | `rd_valid`（`uio_out[3]`） |
| `led_o[5]` | `AH13` | `LVCMOS33` | `core_in_ready`（`uio_out[6]`） |
| `led_o[6]` | `AH14` | `LVCMOS33` | `in_buf_valid_q`（`uio_out[7]`） |
| `led_o[7]` | `AL12` | `LVCMOS33` | 串口收包心跳灯（每收到一条指令翻转一次） |

---

## 3. UART 协议（固定 3 字节指令 → 3 字节响应，`115200 8N1`）

| Opcode | 请求 `[b0, b1, b2]` | 响应 `[r0, r1, r2]` | 作用 |
| --- | --- | --- | --- |
| `0x01` | `[0x01, ui_in, uio_in]` | `[0x01, uo_out, uio_out]` | `STEP`：锁存输入并给 DUT 打 1 个干净时钟上升沿 |
| `0x02` | `[0x02, ctrl, 0x00]` | `[0xA2, uo_out, uio_out]` | `SET_CTRL`：`ctrl[0]=rst_n`，`ctrl[1]=ena`（不打时钟，等 1 拍回读组合输出） |
| `0x03` | `[0x03, 0x00, 0x00]` | `[0x5A, uio_oe, {6'd0, ena, rst_n}]` | `PING`：确认链路正常及常量 `uio_oe == 0xFC` |
| `0x04` | `[0x04, n_cyc, 0x00]` | `[0xA4, uo_out, uio_out]` | `RESET_PULSE`：拉低 `rst_n` 连续 `n_cyc` 拍（0 默认为 4 拍）后释放 |

---

## 4. 复现仿真与生成 Bitstream / XSA

在仓库根目录执行（替换为你的 Vivado 路径）：

```powershell
# 1. 创建工程并跑 XSim 行为仿真（预期：15 PASS, 0 FAIL）
E:\2026.1\Vivado\bin\vivado.bat -mode batch -nojournal -nolog -source fpga/zcu102/create_vivado_project.tcl

# 2. 综合 + 实现 + 导出 .bit / .xsa 与时序/资源报告
E:\2026.1\Vivado\bin\vivado.bat -mode batch -nojournal -nolog -source fpga/zcu102/build_zcu102_bit_xsa.tcl
```

已实测的 **Vivado 2026.1** 构建结果（`50.000 MHz`）：
- **时序**：WNS **`+17.561 ns`** / TNS `0.000 ns`，WHS **`+0.016 ns`** / THS `0.000 ns`（0 违例）
- **资源**：CLB LUTs `499 / 274,080` (**0.18%**)，FFs `352 / 548,160` (**0.06%**)，BRAM/DSP `0/0`，MMCM `1/4`
- **输出**：`fpga/zcu102/out/zcu102_siliconpilot.bit` 与 `fpga/zcu102/out/zcu102_siliconpilot.xsa`（注：纯 PL 工程无 PS Block Design，导出 `.xsa` 时 `No IPI block design` 提示属正常现象）

---

## 5. 上板烧录与测试步骤

### 第 1 步：接线与上电
1. 用 **JTAG USB 线** 连接 ZCU102 的 JTAG 口（`J2`），用 **USB-UART 线** 连接板载 CP2108 口（`J83`）。
2. 检查启动模式开关设为 **JTAG 模式**，上电。

### 第 2 步：烧录 Bitstream
打开 Vivado → **Open Hardware Manager** → **Open Target → Auto Connect** → 右键 `xczu9eg_0` → **Program Device**，选择：
`fpga/zcu102/out/zcu102_siliconpilot.bit`

烧录完成后检查 LED：
- `led_o[0]`（`AG14`）**常亮**：说明 300 MHz → 50 MHz MMCM 已锁定且未按复位。

### 第 3 步：确认串口号
在 Windows **设备管理器 → 端口 (COM 和 LPT)** 中会看到 Silicon Labs CP2108 的多个 COM 口（通常为 4 个：Interface 0/1/2/3）。
- ZCU102 的 PL `uart2_pl`（`E13`/`F13`）一般对应 **第 3 个或最后一个 COM 口**（可通过下面的 `PING` 快速确认，无需猜错重试损坏任何东西）。

### 第 4 步：安装依赖并运行测试脚本

```powershell
pip install pyserial
python fpga/zcu102/host_test_zcu102.py --port COM5 --baud 115200 --random-frames 1000
```

预期输出包含以下全部 PASS：
1. `[1/5] PING & constant uio_oe == 0xFC`
2. `[2/5] Reset + arithmetic extremes`（`+65536` / `-65024` / `-128` / `0`）
3. `[3/5] Mid-frame synchronous reset (1..7 bytes)`
4. `[4/5] ena == 0 isolation`
5. `[5/5] Six-frame saturation & 7th-frame refusal`
6. `[RAND] Running 1000 random frames ... PASS`
7. **`ALL ZCU102 HARDWARE TESTS PASSED!`**

同时肉眼应能看到 `led_o[7]`（`AL12`）在测试期间持续闪烁，`led_o[3]`/`led_o[4]` 随握手动态变化。

---

## 6. 常见问题排查

| 现象 | 排查方式 |
| --- | --- |
| `UART timeout` | 换 CP2108 对应的另一个 COM 口重试；确认波特率 `115200`、未打开 PuTTY/串口助手占用该端口 |
| `led_o[0]` 不亮 | 确认没有按住 `CPU_RESET`（`AM13`），确认 `bit` 已成功烧录、板卡供电正常 |
| 某次中途 Ctrl+C 导致 FSM 卡在半条指令 | 按一下板载 **`CPU_RESET`（`AM13`）** 复位桥接 FSM，重新运行脚本即可 |
| 找不到 `pyserial` | 运行 `python -m pip install pyserial` |
