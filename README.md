# MarsCar · 火星车视觉导航与抓取

MarsCar 是一台由 **MaixCAM 和 ESP32 协同控制**的教学火星车。MaixCAM 看赛道、读二维码、定位白纸和九宫格，决定下一步动作；ESP32 管理手柄与自动模式，执行底盘、相机和机械臂动作。

**目标路线**：沿绿线行驶 → 停车读码 → 冲坡与转弯 → 对准白纸 → 识别九宫格 → 按任务抓取 → 后退转向 → 通过石头路 → 终点停车。

[选对版本](#选对版本) · [电脑测试](#电脑测试) · [上板与启动](#上板与启动) · [七项任务分工](#七项任务分工) · [读懂状态机](#读懂状态机) · [抓取示例](#抓取示例) · [串口排查](#串口排查)

## 选对版本

调实车时，选择 **A1 同一版本**下的 `maix/` 和 `esp32/`。想先看完整路线如何运行，用独立的电脑仿真版。两版的分辨率、启动握手和路线阶段不同，不要跨版本替换同名文件。

| 目的 | 整理版目录 | 原工程位置 |
| --- | --- | --- |
| 实车开发与现场调参 | `rover/` | `a1/` |
| 电脑跑完整路线 | `simulation/` | `a1/电脑端跑通修改附件/` |
| 对照旧版本、七任务调试与手柄实验 | `variants/a2/`、`variants/legacy/`、`variants/qr/` | `a2/`、`vision/Vison/`、`qr/` |
| 对照队友的绿线算法与文本指令 | `variants/teammate-line/` | 独立附件 `hardline.py` 和 `main.py` |
| 集成板与上位机联调 | `firmware/integration-board/` | `IC/integration_firmware/` |
| 查旧版文件或历史快照 | `archive/` | 修改前副本、压缩包中的差异源码和设计记录 |

下文按整理版写路径。如果拿到的是原工程，把 `rover/` 和 `simulation/` 分别换成表中对应目录即可。`tools/check.py` 和 `archive/SOURCE_MAP.tsv` 是整理版提供的测试入口和文件索引。

## 电脑测试

在整理版根目录打开终端，使用 Python 3 运行。无需连接相机、手柄或串口。不要在电脑上直接运行板端 `main.py`。

```sh
# 先跑独立仿真
python tools/check.py

# 只验证 A1 的串口收发和模拟底盘调用
python rover/maix/tests/test_uart_contract.py

# 检查 A1 的全部电脑测试
python tools/check.py rover
```

只想看一趟路线，可以直接运行 `python simulation/test_full_route.py`，对照脚本里的模拟观测值和每一步的回执。

**已验证的范围**：独立仿真通过 7/7 个脚本；A1 通过 5/9 个脚本，其中串口测试通过，整程测试仍停在 `APPROACH_PAPER`。旧测试没有提供该阶段需要的 `paper_entry_ready`。电脑测试不验证真实图像、电机位移或抓取精度。其他版本的失败点见整理版 `TESTS.md`。

## 上板与启动

| 设备 | 首次上传 | 参数入口 |
| --- | --- | --- |
| MaixCAM · MaixPy | 用 MaixVision 打开 `rover/maix/`，按 `app.yaml` 部署 `main.py`、`config.py`、`perception.py`、`simple_workflow.py`、`serial_link.py` 及清单 | `config.py`：图像阈值、识别区域、稳定帧数、串口超时 |
| ESP32 · MicroPython | 把 `rover/esp32/` 第一层的 14 个运行用 `.py` 放到板上根目录，确保 `boot.py` 和 `main.py` 在根目录 | `robot_config.py`：引脚与设备编号；`auto_config.py`：速度、步长和时间；`arm_pick_profiles.py`：抓取姿态 |

不上传 `tests/`、`examples/`、`docs/` 或带 `_before_` 的备份。初次部署要配齐依赖，后续只改参数时，更新对应板上的配置文件并重启即可。

<details>
<summary>展开核对 ESP32 的 14 个运行文件</summary>

| 用途 | 文件 |
| --- | --- |
| 启动和硬件配置 | `boot.py`、`main.py`、`robot_config.py` |
| 自动控制与动作参数 | `auto_control.py`、`auto_config.py` |
| 手柄与分阶段控制 | `ps2_lib.py`、`ps2_control.py`、`ps2_debug.py` |
| 底盘与电机 | `chassis_control.py`、`motor_lib.py` |
| 机械臂、夹爪与舵机 | `arm_control.py`、`arm_pick_profiles.py`、`servo_control.py`、`servo_lib.py` |

</details>

1. **接线**：两端默认 115200。MaixCAM 使用 `/dev/ttyS0`，TX 接 ESP32 GPIO6（RX），RX 接 GPIO5（TX），两端共地。ESP32 与相机通信用 UART1，不是舵机 UART2。
2. **上电**：先架空车轮，留出机械臂活动空间，准备独立断电。保持 `RUN_MODE = "ps2"`，默认进入手柄模式。当前代码的 `idle` 分支含前进示例，不能当作静止模式。
3. **启动**：两端程序就绪后只按 **L1 + L2** 进入 AUTO。先看是否完成 `EVENT,START` 和 `SESSION_RESET` 握手，再观察运动指令。
4. **退出**：AUTO 中按 **R1** 请求停车并返回手柄。长动作可能延后处理按键。再次进入 AUTO 不代表视觉端已重置任务，复测整条路线前需确认两端回到初始状态。

> **手柄模式注意**：`R1 + R2` 会触发 0 至 3 格抓取。不要按旧文档同时按下四个肩键，程序会优先判断抓取组合；单按方向键上也会触发机械臂示例。

## 七项任务分工

以下路径以 A1 为起点。`maix/` 负责识别和决策，`esp32/` 负责动作和标定。

| 任务 | 从哪里改 | 调试时观察什么 |
| --- | --- | --- |
| ① 绿线、调平、循迹与转弯 | `maix/perception.py` 的 `_green()`；`maix/config.py` 的 `GREEN_*` | 画面里的 `TH`、`RHO`、`ACT`、`CORNER`；纠偏速度在车端 `auto_config.py` |
| ② 二维码与任务锁定 | `_read_qr()`、`parse_qr_task()`；`simple_workflow.py` 的 `READ_QR` 分支 | `TASK` 是否从 `NONE` 变成颜色和数量 |
| ③ 白纸定位 | `_paper_horizontal()`、`_paper_entry()`、`_grid_row_center()`；`PAPER_*` | 用绿色参考线调平，依据白纸下边缘靠近，再让中间色块对准画面中心 |
| ④ 九宫格 | `_grid()`、`GridVoteAccumulator`；`COLOR_LABS` | 默认收集 4 帧完整矩阵逐格投票，查看 `[GRID MATRIX]` |
| ⑤ 抓取顺序与姿态 | `maix/simple_workflow.py` 的 `build_pick_queue()`；`esp32/arm_pick_profiles.py` 的 `CELL_0` 至 `CELL_8` | 先看 `[PICK QUEUE]`，再核对实际格位和夹爪动作 |
| ⑥ 石头路 | `TO_ROCK_MARKER` 和 `ROCK_STRAIGHT`；车端 `ROCK_SPEED_RAD_S`、`ROCK_DURATION_MS` | A1 识别标志后定时直行，区别于早期用循迹代替的方案 |
| ⑦ 停止与结束 | `esp32/auto_control.py` 的 `stop_and_center()` | `STOP` 停车并回正，仍在 AUTO；`MISSION_FINISHED` 停车后返回手柄 |

## 读懂状态机

看不懂所有分支时，先记下画面上的 **`STATE` 和 `PHASE`**。前者是当前业务，后者是这项业务里的具体步骤。例如同样是 `FOLLOW_LINE`，`TO_QR` 在找二维码，`TO_FINISH` 在找终点标志。

1. **看到了什么？** `maix/main.py` 每帧调用 `Perception.observe()`。在 `perception.py` 里找到当前阶段，检查它返回的 `observation`。
2. **为什么发这条指令？** 在 `maix/simple_workflow.py` 的 `step()` 搜索当前 `PHASE`，看哪个条件触发了 `_send(动作, 数值, 标签)`。
3. **车执行了什么？** `maix/serial_link.py` 发帧。`esp32/auto_control.py` 的 `handle_line()` 校验指令，`_execute()` 调用底盘或机械臂。
4. **何时进入下一步？** 回到 `on_uart_event()`，搜索第 2 步的标签。`ACK` 只确认收到；通常要等 `DONE` 才推进。

**例：卡在 `APPROACH_PAPER`。** A1 默认画面为 320×240。`_paper_entry()` 要求白纸下边缘连续 2 帧达到 `y ≥ 125`，才会给出 `paper_entry_ready`。视觉端随后发 `STOP`，收到完成回执后才切到 `SEARCH_GRID_ROW`。如果现场需要改变靠近距离，先检查白纸识别框，再调 `PAPER_ENTRY_CENTER_Y` 和 `PAPER_ENTRY_MARGIN_PX`。

想新增“看到路边色块才转弯”，可参考 `_green_block()`：先在感知层输出稳定标志，再在对应 `PHASE` 的分支判断。复用已有转弯指令时，不需要修改车端协议。

## 抓取示例

假设二维码是 `red 2 green 1`，要求先取两个红色，再取一个绿色。视觉端将九宫格按画面从左到右、从上到下编号：

| 左列 | 中列 | 右列 |
| :---: | :---: | :---: |
| 0 红 | 1 绿 | 2 蓝 |
| 3 蓝 | 4 红 | 5 黄 |
| 6 紫 | 7 黄 | 8 蓝 |

`build_pick_queue()` 得到 `[0, 4, 1]`。MaixCAM 按顺序发送三个 `ARM_PICK_CELL`，每次只传一个格号，不把整条二维码交给 ESP32。比如 `CMD,12,ARM_PICK_CELL,4` 中，`12` 是串口序号，`4` 才是中心格。

取错格，先查矩阵和队列；格号正确但抓偏，再查该格的四阶段姿态。`dispatch_pick_task()` 负责选格，`execute_pick_sequence()` 负责动作顺序，`GRIPPER_*` 负责夹爪参数。

## 串口排查

A1 使用换行结尾的文本帧 `CMD,序号,动作,整数值`。队友实验版使用的 `go`、`turn left` 等纯文本指令不能直接发送给 A1。下面是电脑串口测试中的握手与停车片段，箭头表示传输方向，不属于报文：

```text
ESP32   → MaixCAM   EVENT,START
MaixCAM → ESP32     CMD,0,SESSION_RESET,88
ESP32   → MaixCAM   ACK,0
ESP32   → MaixCAM   DONE,0
MaixCAM → ESP32     CMD,1,STOP,0
ESP32   → MaixCAM   ACK,1
ESP32   → MaixCAM   DONE,1
```

| 看到的现象 | 下一步检查 |
| --- | --- |
| 没有 `EVENT,START` | ESP32 是否已经进入 AUTO；双方串口、波特率和接线是否匹配 |
| 序号递增，一直是 `STOP → ACK → DONE` | 这些停车帧已往返。`TO_QR` 看 `ACT` 和绿线识别框；`READ_QR` 看 `TASK` 是否为空 |
| 同一个序号反复出现 | 看回执是否丢失或超时。重发会沿用原序号，车端可直接返回缓存结果 |
| 收到 `TRACK_FORWARD` 但车不走 | 查电机使能、`drive()` 和 `[AUTO WATCHDOG]`。默认连续循迹超过 250 ms 未刷新会触发停车检查，直行分支没有固定的 `[AUTO DRIVE]` 日志 |
| 收到 `ERROR` | 记录序号和原因。`BAD_VALUE` 先查取值范围，`NOT_CALIBRATED` 先查对应格位与夹爪配置 |

整理版的详细操作表在 `rover/UART.md`。反馈问题时，请附上**使用的版本、画面上的 STATE / PHASE / ACT、最后几组收发帧和车辆实际动作**，方便分别排查视觉、串口和执行端。
