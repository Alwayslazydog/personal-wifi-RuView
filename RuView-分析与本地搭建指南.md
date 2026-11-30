# π RuView 仓库分析与本地搭建指南

> 分析对象：<https://github.com/ruvnet/RuView>
> 分析日期：2026-11-22
> 适用环境：macOS + Docker Desktop
> 说明：本文第五、六、七部分为细化版本；所有命令仅作记录，执行前请确认端口、设备与环境状态。

## 目录

- [一、仓库概览](#一仓库概览)
- [二、核心能力（及官方诚实性声明）](#二核心能力及官方诚实性声明)
- [三、硬件采购清单](#三硬件采购清单)
- [四、本地搭建操作步骤](#四本地搭建操作步骤)
- [五、如何学习与使用（详细版）](#五如何学习与使用详细版)
- [六、技术原理与实现过程（详细版）](#六技术原理与实现过程详细版)
- [七、搭建前必须知道的坑（详细版）](#七搭建前必须知道的坑详细版)
- [附录 A：路线 A 实测记录](#附录路线-a-实测记录2026-11-22macos--docker-desktop-2993)
- [附录 B：自定义家庭户型场景](#附录-b自定义家庭户型场景home_layout)
- [附录 C：2.4GHz vs 5GHz 频段选择](#附录-c24ghz-vs-5ghz-频段选择你的户型)

---

## 一、仓库概览

**一句话定位**：RuView 把普通 WiFi 信号变成"穿墙雷达"——通过 ESP32 读取 WiFi 信道状态信息（CSI），用小型 AI 模型实现无摄像头、无穿戴设备的存在检测、呼吸/心率监测、活动识别和环境感知。

| 项目 | 数据 |
|---|---|
| 定位 | WiFi CSI 空间感知平台（WiFi DensePose） |
| 热度 | 104.8k stars / 13.6k forks / 1675 commits |
| 许可证 | MIT（固件为 MIT OR Apache-2.0） |
| 主要语言 | Rust（核心服务）+ Python（PyO3 wheel）+ TypeScript/WASM |
| 维护方 | ruvnet / cognitum.one |
| 成熟度 | **Beta**，API 与固件仍在快速迭代 |
| 生态 | Home Assistant、Apple Home、Google Home、Alexa、Matter、MCP、Claude Code 插件 |

核心目录：`v2/`（Rust sensing server 与 crates）、`firmware/esp32-csi-node/`（ESP32 固件）、`python/`（PyO3 wheel）、`ui/`（Three.js 前端）、`docs/adr/`（205 篇架构决策记录）、`harness/`（AI 工具箱）、`archive/v1/`（已废弃的旧版）、`examples/`（医疗等示例）。

---

## 二、核心能力（及官方诚实性声明）

RuView 值得称道的一点是主动撤回/标注了夸大指标，评估时务必注意：

| 能力 | 原理 | 官方真实状态 |
|---|---|---|
| 存在检测 | 相位方差 + 训练头 | 已验证，82.3% held-out temporal-triplet 准确率（旧的"100%"已撤回） |
| 呼吸 / 心率 | 0.1–0.5 Hz / 0.8–2.0 Hz 带通 + 过零 BPM | 实验性 DSP heuristic，6–30 / 40–120 BPM，非医疗级 |
| 多人计数 | 自适应 P95 归一化 + 子载波分组 | heuristic，单节点约 3–5 人 |
| 跌倒检测 | 相位加速度阈值 + 去抖 | <200ms，实验性 |
| 17 关键点姿态 | 对比编码器 + pose 头 | **单 ESP32 实时姿态不达标**（PCK@20 仅 3%，运行时为 `confidence=0` stub）；可引用的 82.69% 是 MM-Fi 公开数据集基准，不是实机效果 |
| 环境指纹 | 128 维对比嵌入，8KB int4 量化 | 可用，M4 Pro 上 16.4 万嵌入/秒 |
| 穿墙 | Fresnel 区 + 多径建模 | 约 5m，视信号环境而定 |

> 安全边界：官方明确说这是**研究与原型**，不是医疗设备、不是安全认证系统。生命体征与姿态输出必须在你的具体硬件、房间、人体上独立验证后才能使用。

---

## 三、硬件采购清单

### 档位 0：零硬件体验（$0）
- 现有 Mac 一台（4GB+ 内存，建议 8GB+）
- Docker Desktop
- 用途：模拟数据、熟悉 UI/API/WebSocket、验证信号处理链路

### 档位 1：最小真实感知（约 $18–30 / ¥130–220）

| 物料 | 规格 | 数量 | 参考价 |
|---|---|---|---|
| ESP32-S3 开发板 | ESP32-S3-DevKitC-1 或 XIAO ESP32-S3（8MB Flash + PSRAM） | 1–2 | $8–9/块（¥60–70） |
| USB 数据线 | 能供电+传数据（非仅充电） | 1/板 | ¥10–20 |
| WiFi 路由器 | 2.4GHz、可固定信道（1/6/11） | 1 | 用现有的 |
| 散热 | 小尺寸板持续高负载会烫，建议全尺寸 DevKit | — | — |

> 单节点空间分辨率有限，官方建议至少 2 个节点，推荐 3 个起。

### 档位 2：智能家居推荐（约 $54–70 / ¥400–500）
- 3–6 块 ESP32-S3（3 块约 $54）围房间布置成 mesh
- 一台常开电脑 / 树莓派跑 sensing-server
- 可选固定信道独立路由器

### 档位 3：完整系统（约 $140+ / ¥1000+）
- 3–6 × ESP32-S3
- **Cognitum Seed**（约 $140）：持久化向量存储、kNN、Ed25519 见证链、MCP 代理
- 可选 **MR60BHA2 60GHz mmWave 雷达**（约 $15）做生命体征对照
- 可选 NVIDIA GPU（≥4GB 显存）：姿态微调、OccWorld 世界模型（RTX 5080 约 209ms/帧、3.4GB 显存）

### 特殊档
- **ESP32-C6**（$6–10）：WiFi 6 / 802.15.4 研究，TWT、LP-core 超低功耗；XIAO ESP32-C6 需注意天线 overlay
- **研究网卡** Intel 5300 / Atheros AR9580（$50–100）：3×3 MIMO 完整 CSI，需 Linux + iwlwifi
- **不支持**：ESP32-C3 与初代 ESP32（单核，CSI DSP 算力不足）

---

## 四、本地搭建操作步骤

### 路线 A —— Docker 模拟体验（无硬件）

```bash
docker pull ruvnet/wifi-densepose:latest
export RUVIEW_API_TOKEN=$(openssl rand -hex 32)   # 必须设置，否则容器退出码 64
docker run -p 127.0.0.1:3000:3000 -p 127.0.0.1:3001:3001 \
  -e RUVIEW_API_TOKEN ruvnet/wifi-densepose:latest
```

打开 `http://localhost:3000`，验证：`curl http://localhost:3000/health`。

### 路线 B —— Python 包（算法/数据处理）

```bash
pip install "ruview[client]"        # 或 wifi-densepose，同一个 PyO3 wheel
from ruview import BreathingExtractor, HeartRateExtractor
```

### 路线 C —— 源码编译（研究/改代码）

```bash
git clone https://github.com/ruvnet/RuView.git && cd RuView/v2
cargo build --release
./target/release/sensing-server --source simulate --http-port 3000 \
  --ws-port 3001 --ui-path ../ui
```

### 路线 D —— 接入真实 ESP32-S3

**1. 烧录固件**（下载 Releases 版本化 bundle，勿用 `release_bins/` 历史快照）
- 偏移：`0x0` bootloader、`0x8000` partition-table、`0xf000` ota_data、`0x20000` app
- 8MB DevKitC 源码编译要加 `sdkconfig.defaults.devkitc` overlay，否则 CSI yield 掉到 0 pps

**2. 配置 WiFi**

```bash
printf '%s\n' 'YourPass' > ~/.wifi-pass && chmod 600 ~/.wifi-pass
python firmware/esp32-csi-node/provision.py --port /dev/cu.SLAB_USBtoUART \
  --ssid "YourSSID" --password-file ~/.wifi-pass --target-ip 192.168.1.20
```

**3. 启动服务端**

```bash
cd v2 && cargo run -p wifi-densepose-sensing-server -- --source esp32 \
  --udp-bind 0.0.0.0 --udp-allow 192.168.1.0/24 --http-port 3000
```

**macOS Docker 专属坑**：Docker Desktop / OrbStack 中 UDP 包来源 IP 是 bridge gateway 而非 ESP32 的 LAN IP，直接 allow ESP32 IP 收不到帧：

```bash
GW=$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
docker run -p 127.0.0.1:3000:3000 -p 5005:5005/udp \
  -e RUVIEW_API_TOKEN -e CSI_SOURCE=esp32 -e RUVIEW_UDP_ALLOW="$GW/32" \
  ruvnet/wifi-densepose:latest
curl -H "Authorization: Bearer $RUVIEW_API_TOKEN" localhost:3000/api/v1/nodes
```

**4. 环境校准**：录制 `train_empty_room`、`train_sitting_still`、`train_walking`、`train_active` 各 30–60 秒，然后 `POST /api/v1/adaptive/train`。

**5. 验证**：`curl localhost:3000/api/v1/status`（`source_state` 应为 `live_unverified`）、`/api/v1/vital-signs`、`/api/v1/sensing/latest`。

---

## 五、如何学习与使用（详细版）

### 5.1 前置知识地图

开始动手前，按下面的顺序补齐背景，能少走很多弯路：

| 领域 | 需要理解的概念 | 为什么需要 |
|---|---|---|
| WiFi 物理层 | 2.4/5GHz、信道（1/6/11）、OFDM 子载波、MIMO、CSI vs RSSI、promiscuous 模式 | 理解 ESP32 到底在采什么 |
| 信号处理 | 采样率、FFT、带通滤波、时域/频域、相位解缠、噪声与信噪比 | 理解生命体征如何被提取 |
| 编程 | Python（数据处理）、Rust 基础（核心服务）、命令行与 Docker | 运行、调试、二次开发 |
| 机器学习 | 对比学习、三元组损失、Transformer、LoRA、量化 | 读懂模型与训练流程 |
| 智能家居（可选） | MQTT、Home Assistant、Matter/HAP | 集成到智能家居 |

### 5.2 阶段 0：零成本体验（第 1 天）

**目标**：建立对输出的直觉，不花一分钱判断项目是否值得深入。

1. 按路线 A 启动 Docker 容器，打开 `http://localhost:3000`。
2. 探索 Web UI：
   - Dashboard 面板：3D Body View、Signal Heatmap、Phase Plot、Doppler Bars、Vital Signs、System Stats
   - Observatory（`http://localhost:3000/ui/observatory.html`）快捷键：`1-6` 切换场景、`A` 自动循环、`P` 暂停、`S` 设置、`R` 重置相机
3. 调 API 建立数据感：

```bash
curl http://localhost:3000/health
curl http://localhost:3000/api/v1/info
curl http://localhost:3000/api/v1/sensing/latest
curl http://localhost:3000/api/v1/vital-signs
curl http://localhost:3000/api/v1/pose/current
```

4. 用 WebSocket 订阅实时流：

```python
import asyncio, websockets, json

async def stream():
    async with websockets.connect("ws://localhost:3001/ws/sensing") as ws:
        async for message in ws:
            data = json.loads(message)
            vitals = data.get("vital_signs", {})
            print(f"Persons: {len(data.get('persons', []))}, "
                  f"Breathing: {vitals.get('breathing_bpm', 'N/A')} BPM")

asyncio.run(stream())
```

**验证清单**：能调通 `/health`、UI 有动画、WebSocket 有数据流 → 软件链路正常。

### 5.3 阶段 1：真实 CSI 采集（第 2–3 天）

**目标**：从模拟数据切换到真实无线电信号。

1. 采购 1–3 块 ESP32-S3（见第三节档位 1/2）。
2. 下载 Releases 版本化固件 bundle（推荐 `v0.8.8-esp32` 稳定版），用 `esptool` 烧录；Windows 编译必须走 Docker。
3. 用 `provision.py` 配 WiFi，密码放 `chmod 600` 的 owner-only 文件。
4. 启动 sensing-server，`--udp-bind 0.0.0.0 --udp-allow <node-ip-or-cidr>`；macOS Docker 用 bridge gateway（见 4.4）。
5. 用官方工具箱确认帧到达：

```bash
npx @ruvnet/ruview@0.9.1 doctor
npx @ruvnet/ruview@0.9.1 devices
npx @ruvnet/ruview@0.9.1 esp32 --watch
npx @ruvnet/ruview@0.9.1 esp32 --seconds 45 --analyze
```

**验收标准**：`/api/v1/status` 的 `source_state` 变成 `live_unverified`；raw CSI 达到约 20 packets/s 的硬件接受下限。注意 `ping` 通不代表有 CSI（有些 AP 用不携带 CSI 的 802.11b 速率回包）。

### 5.4 阶段 2：校准与集成（第 3–7 天）

**目标**：让 heuristic 适应你的房间，并接入日常使用。

1. **自适应分类器校准**：录制四类各 30–60 秒

```bash
for id in train_empty_room train_sitting_still train_walking train_active; do
  curl -X POST localhost:3000/api/v1/recording/start \
    -H "Content-Type: application/json" -d "{\"id\":\"$id\"}"
  sleep 45
  curl -X POST localhost:3000/api/v1/recording/stop
done
curl -X POST localhost:3000/api/v1/adaptive/train
curl localhost:3000/api/v1/adaptive/status
```

   文件名必须含关键词：`empty`/`absent` → absent；`still`/`sitting` → present_still；`walking`/`moving` → present_moving；`active`/`exercise` → active。模型保存到 `data/adaptive_model.json`。

2. **参数调优**：理解并调整基线 α=0.003、50 帧预热、Motion α=0.15、Vitals 21 帧 trimmed mean (α=0.02)、4 帧迟滞（约 0.4s）、HR 死区 ±2 BPM、BR 死区 ±0.5 BPM、HR 最大跳变 8 BPM/帧、BR 最大跳变 2 BPM/帧。

3. **智能家居集成**：
   - Home Assistant：`sensing-server --mqtt --mqtt-host <broker>`，MQTT 自动发现，每节点 21 个实体（11 原始信号 + 10 语义状态），附 3 个 Starter Blueprint
   - Apple Home / HomePod：HAP-1.1 bridge；Google Home / Alexa：经同一 HA bridge 或 Matter 端点
   - 隐私模式：`--privacy-mode` 或 `RUVIEW_PRIVACY_MODE`，移除心率/呼吸/姿态关键点，保留存在/运动/人数/区域（**不等同法规合规**）

### 5.5 阶段 3：原理深入（第 2–3 周）

**目标**：从"会用"到"懂为什么"。

1. 必读文档顺序：
   - `docs/user-guide.md` —— 安装、首次运行、API、硬件、训练
   - `docs/build-guide.md` —— Rust / Python 源码构建
   - `docs/calibration-guide.md` —— 校准实际强制的最小帧数、每锚点质量门、空房基线条件
   - `docs/trust-and-engine-errors.md` —— `engine_error_count` 与 `demoted` 的含义、恢复路径
   - `docs/adr/README.md` —— 205 篇 ADR，按硬件/信号处理/ML/平台/基础设施分类
   - `docs/ddd/README.md` —— 8 个 DDD 领域模型（RuvSense、Signal Processing、Training Pipeline 等）

2. 跑确定性验证（Trust Kill Switch）：

```bash
python archive/v1/data/proof/verify.py    # 必须输出 VERDICT: PASS
```

   原理：对参考信号跑完整流水线，把输出 SHA-256 与 `expected_features.sha256` 比对。

### 5.6 阶段 4：研究与二次开发（持续）

**目标**：训练自己的模型、扩展边缘模块。

1. 公开数据集：MM-Fi（NeurIPS 2023，`.npy`，40 人 4 房间）、Wi-Pose（Entropy 2023，`.mat`，12 人 1 房间），放到 `data/`。
2. 训练与导出：

```bash
./target/release/sensing-server --train --dataset data/ \
  --dataset-type mmfi --epochs 100 --save-rvf model.rvf
./target/release/sensing-server --model model.rvf --progressive --source esp32
```

3. 加载 HF 预训练权重：`huggingface-cli download ruvnet/wifi-densepose-pretrained --local-dir models/wifi-densepose-pretrained`（注意第七节格式坑）。
4. WASM cog 开发：按 ADR-100 打包规范，导出 `on_init()` / `on_frame(n_subcarriers)` / `on_timer()`，用 HTTP 上传到 ESP32 的 8032 端口，签名验证默认开启（开发可设 `wasm_verify=0`）。
5. `rvCSI` 独立项目（`github.com/ruvnet/rvcsi`）：Rust 优先的 CSI runtime，支持树莓派 nexmon_csi `.pcap`，9 个 `rvcsi-*` crate + npm 包。

### 5.7 效率工具链

| 工具 | 用途 | 命令 |
|---|---|---|
| MetaHarness | 带源码引用的指导、设备访问、验证、claim-check | `npx @ruvnet/ruview@0.9.1 doctor` / `guidance` / `verify` / `claim-check` |
| Claude Code 插件 | 引导式安装/烧录/感知/训练/验证 | `/plugin marketplace add ruvnet/RuView` → `/plugin install ruview@ruview` |
| 插件命令 | onboarding、烧录、配置、应用、训练、高级、验证 | `/ruview-start`、`/ruview-flash`、`/ruview-provision`、`/ruview-app`、`/ruview-train`、`/ruview-advanced`、`/ruview-verify` |
| MCP Server | 把感知能力接进 AI Agent | `npx @ruvnet/rvagent stdio`（6 个工具：presence.now、vitals.get_*、bfld.*） |
| rvagent | HTTP transport + token 鉴权（只读） | `RUVIEW_MCP_GRANTS=device-access npx @ruvnet/ruview@0.9.1 mcp start --http` |

> 安全默认：Agent 只读；写工作区需 `--allow-write` 且 `--confirm`；硬件读需 `device-access` grant；烧录/校准不走 HTTP transport。

### 5.8 社区与资源

- GitHub Issues / Discussions：项目活跃，issue 编号常作为技术细节的权威来源
- Hugging Face：`ruvnet/wifi-densepose-pretrained`（编码器+存在头）、`ruvnet/wifi-densepose-mmfi-pose`（姿态）
- AetherArena：`huggingface.co/spaces/ruvnet/aether-arena`，可审计的 MM-Fi 榜单
- 在线 Demo：`ruvnet.github.io/RuView/`（Observatory、pose-fusion、pointcloud、three.js）

---

## 六、技术原理与实现过程（详细版）

### 6.1 物理层：CSI 为什么能"看见"人

**WiFi 信号与人体交互**：路由器持续发射 OFDM 无线电波，人移动、呼吸甚至静坐都会改变电波的散射路径。ESP32 在 promiscuous（混杂）模式下捕获 **CSI（Channel State Information，信道状态信息）**——每个子载波的幅度与相位，而不仅仅是 RSSI（接收信号强度）。

| 维度 | RSSI | CSI |
|---|---|---|
| 信息量 | 一个标量（总功率） | 每子载波的复数（幅度+相位），56–192 个子载波 |
| 空间分辨 | 极粗，只能判断"有无明显扰动" | 可区分方向、微动、呼吸/心跳调制 |
| 硬件 | 任意 WiFi 设备 | ESP32-S3/C6 或特定研究网卡（Intel 5300 等） |
| RuView 支持 | `--source wifi`（仅粗粒度 presence/motion） | `--source esp32`（完整能力） |

**Fresnel 区与相位-位移关系**：人体（尤其胸廓）在 Fresnel 区内移动时，反射路径长度变化 Δd 会引起相位变化 Δφ ≈ 2π·Δd/λ。2.4GHz 下 λ≈12.5cm，呼吸的毫米级胸廓位移就足以产生可测的周期性相位调制——这是非接触呼吸/心跳检测的物理基础。

**多径效应**：室内信号经墙壁、家具多次反射到达接收端，形成多径信道。RuView 把多径从"干扰"变成"信息"——用 SpotFi 等算法从多径中估计角度，用多静态融合（N×(N-1) 条链路）从不同视角交叉验证。

### 6.2 系统架构全链路（逐层）

```
WiFi 路由器 → 电波穿过房间 → 人体散射
    ↓  ESP32 mesh（4–6 节点）在信道 1/6/11 上用 TDM 时隙采集 CSI（ADR-029）
    ↓  多频带融合：3 信道 × 56 子载波 = 168 虚拟子载波/链路
    ↓  多静态融合：N×(N-1) 链路 → 注意力加权跨视角嵌入
    ↓  相干门（Coherence Gate）：接受/拒绝测量 → 数天免调参
    ↓  信号处理：Hampel、SpotFi、Fresnel、BVP、spectrogram → 干净特征
    ↓  AI 骨干（RuVector）：注意力、图算法、压缩、场模型
    ↓  信号线协议（CRV）：6 阶段 gestalt → sensory → topology → coherence → search → model
    ↓  神经网络 → 17 关键点 + 生命体征 + 房间模型
    ↓  输出：实时姿态、呼吸、心率、房间指纹、漂移告警
```

关键中间产物：
- **CSI frame**：每子载波 I/Q 值，按 ADR-018 二进制格式，经 UDP 5005 端口发送（约 20Hz）
- **168 虚拟子载波**：三个信道拼接，提升距离/角度分辨率
- **128 维嵌入**：对比编码器输出的房间/活动指纹，可建索引检索（env_fingerprint、activity_pattern、temporal_baseline、person_track）

### 6.3 信号处理算法详解

**生命体征提取链**：

1. **解缠相位**（wrapped phase unwrap）：原始 CSI 相位是 [-π, π] 的绕回值，先解缠成连续相位
2. **带通滤波**：呼吸 0.1–0.5 Hz（6–30 BPM），心跳 0.8–2.0 Hz（40–120 BPM）
3. **循环方差 / 过零检测**：从滤波后波形统计过零点算 BPM
4. **平滑与稳定**：自适应基线 α=0.003（50 帧预热）、EMA（Motion α=0.15）、21 帧 trimmed mean（Vitals α=0.02）、4 帧迟滞去抖、HR 死区 ±2 BPM / BR 死区 ±0.5 BPM、最大跳变限制（HR 8 BPM/帧、BR 2 BPM/帧）

**其他信号组件**：
- **Hampel 滤波**：基于中位数的异常值剔除
- **SpotFi**：超分辨率角度估计，从多径中分辨反射方向
- **Fresnel 区模型**：把相位变化映射为位移/位置
- **BVP（血容量脉冲）**：从相位中提取心跳波形
- **频谱图（spectrogram）**：时频分析用于活动识别
- **运动带功率 + 相位加速度**：跌倒检测（阈值 + 3 帧去抖 + 5 秒冷却）
- **相干门**：评估测量质量，拒绝不稳定帧，实现"数天免调参"

### 6.4 AI 模型实现

**自监督对比编码器**：
- 训练规模：12.2M 步，60K 帧 / 610K 对比三元组
- 输出：128 维 CSI 嵌入；M4 Pro 上 164,183 嵌入/秒
- 量化：`model-q2.bin`（4KB）、`model-q4.bin`（8KB，推荐）、`model-q8.bin`（16KB）、`model.safetensors`（48KB 全量）

**网络架构**：

```
WiFi 信号 [56 子载波] → Transformer (~28K 参数) + 图神经网络
                              ├→ 128 维环境指纹（检索 + 识别）
                              └→ 17 关节姿态（人体跟踪）
```

**环境自适应机制**：
- **MicroLoRA**：每房间 1792 参数（2KB），比全量重训少 93% 数据（ADR-024）
- **EWC++ 正则化**：防止学新房间时遗忘旧知识
- **Hard-negative mining**：聚焦最混淆样本，提升样本效率

**训练流水线 10 阶段**：
1. 数据集加载 → 2. 硬件归一化 → 3. 子载波重采样 → 4. 图 Transformer 构建 → 5. Cross-attention 训练 → 6. 实验性域对抗组件 → 7. 复合损失优化 → 8. SONA 适配 → 9. 稀疏推理优化 → 10. RVF 打包

**姿态模型**：单独的 17 关键点模型发布于 `ruvnet/wifi-densepose-mmfi-pose`，在 MM-Fi `random_split` 协议下 torso-PCK@20 达 82.69%（单模型）/ 83.59%（三模型集成+TTA），超过 MultiFormer（72.25%）与 CSI2Pose（68.41%）。摄像头监督微调用 MediaPipe + ESP32 CSI 配对数据，Candle 框架端到端（RTX 5080 上 400 epoch 约 2.1 秒）。

### 6.5 边缘端实现

**ESP32 固件分层**（Tier 0–2 DSP 流水线）：

| 组件 | SRAM | PSRAM | Flash |
|---|---:|---:|---:|
| 基础固件 Tier 0 | ~12 KB | — | ~820 KB |
| Tier 1–2 DSP | ~10 KB | — | ~33 KB |
| WASM3 解释器 | ~10 KB | — | ~100 KB |
| WASM arenas ×4 | — | 640 KB | — |
| Host API + HTTP | ~3 KB | — | ~23 KB |
| **合计** | **~35 KB** | **640 KB** | **~943 KB** |

剩余：PSRAM 7.36MB、Flash OTA slot 约 6% 余量、SRAM 约 280KB。WiFi 以 modem sleep disabled（`WIFI_PS_NONE`）运行以保证连续 CSI 采集，因此持续高功耗——小板需注意散热。

**WASM 可编程感知**（ADR-040）：
- 模块经 HTTP 上传到 ESP32 的 8032 端口（最大 128KB），默认 Ed25519 签名验证
- 必须导出 `on_init()`、`on_frame(n_subcarriers)`（每 CSI 帧约 20Hz 调用）、`on_timer()`（默认 1 秒）
- Host imports（`csi` namespace）：`csi_get_phase`、`csi_get_amplitude`、`csi_get_variance`、`csi_get_bpm_breathing`、`csi_get_bpm_heartrate`、`csi_get_presence`、`csi_get_motion_energy`、`csi_get_n_persons`、`csi_get_timestamp`、`csi_emit_event`、`csi_log`、`csi_get_phase_history`
- 105 个 cog 目录覆盖健康、安防、建筑、零售、工业、研究、AI、swarm、信号、网络、开发

### 6.6 分布式 Mesh

- **TDM 时隙调度**：多节点分时交错发射/采集，避免互扰（ADR-029）
- **跳信道**：在 1/6/11 三信道间切换，获得 3× 感知带宽
- **多静态融合**：N 个节点形成 N×(N-1) 条链路，注意力加权融合视角
- **时间同步**：ESP-NOW，C6 实测 99.56% 同步匹配；网格时间对齐对跨节点配对增益仅 +0.5pp（在噪声内），而按 802.11 `rx_seq` 选帧能提升 +31.7pp
- **链路**：QUIC/HMAC fallback；UDP 5005 为主数据面

### 6.7 安全与隐私

- **Ed25519 witness chain**：每次测量签名，形成可验证的见证链
- **BFLD（Beamforming Feedback Layer for Detection，ADR-118–123）**：三类类型强制不变量——原始 BFI 绝不离开节点、身份嵌入仅在内存中、跨站点关联因每站点 BLAKE3 keyed hash + 每日轮换而密码学上不可能
- **隐私模式**（`--privacy-mode`）：移除心率、呼吸、姿态关键点；保留存在、运动、人数、区域、粗姿态
- **OTA PSK**：256-bit 随机密钥写入 NVS，HTTP 远程配置需 Bearer token，未配置 PSK 时 fail-closed

---

## 七、搭建前必须知道的坑（详细版）

### 7.1 模型与格式类

| 坑 | 现象 | 规避 |
|---|---|---|
| HF safetensors 头损坏 | `model.safetensors` 被 PyTorch 拒绝（NUL padding，issue #1522） | 改用 `model.rvf.jsonl` 或 `csi-embed-v2.safetensors` |
| RVF magic 不匹配 | sensing-server `--model model.rvf.jsonl` 报 `invalid magic at offset 0: expected 0x52564653, got 0x7974227B` | `--model` 只接受二进制 RVF（RVFS magic）；JSONL 用 Python 侧读取 |
| `--export-rvf` 是占位 demo | 导出的不是训练好的模型 | 真模型用 `--train --save-rvf` |
| 量化权重无读取器 | `model-q*.bin` 加载需要兼容 reader | 推荐 `model-q4.bin`（8KB）配对应 kernel |
| 权重 ≠ 姿态能力 | 加载权重不提供 pose decoder 架构 | 姿态用单独的 mmfi-pose 模型 |
| 单 ESP32 姿态不可用 | PCK@20 仅 3%，运行时 stub | 不要宣传为可用功能，等 ADR-079 P7–P9 完成 |

### 7.2 网络与安全类

- **UDP 数据面未认证**：只绑 loopback 或可信子网，绝不把 5005/udp 暴露公网；`--udp-insecure-lan` 只用于可信网络
- **macOS Docker gateway 坑**：UDP 来源 IP 是 Docker bridge gateway，要 `RUVIEW_UDP_ALLOW="$GW/32"`（见 4.4），但允许 gateway 意味着任何能到达该端口的源都可能被接受
- **API Token 必填**：Docker 容器不设 `RUVIEW_API_TOKEN` 直接退出码 64
- **防火墙**：收不到 UDP frames 时放行 inbound UDP 5005（Windows：`netsh advfirewall firewall add rule ... localport=5005`）
- **凭据保护**：WiFi 密码与 OTA PSK 放 `chmod 600` 文件，不用命令行参数（会进 `ps` 和 shell history）

### 7.3 编译与固件类

- **Windows 编译固件只能用 Docker**：`idf.py` 在 Git Bash/MSYS2 下不可靠（`MSYSTEM` 变量会跳过 `main()`，`doskey` 破坏 ninja linker），命令前加 `MSYS_NO_PATHCONV=1`
- **DevKitC overlay**：无显示屏板卡必须用 `sdkconfig.defaults.devkitc`，否则 panel probe 误判导致 CSI yield = 0 pps
- **S3/C6 镜像严禁混刷**：`esp32-csi-node-firmware-8mb.tar.gz`（S3 display）、`-4mb.tar.gz`（S3 headless）、`-c6-4mb.tar.gz`（C6）严格对应
- **C5 特殊**：bootloader 从 `0x2000` 启动（非 `0x0`），需 ESP-IDF 6.0.2 + esptool ≥5.3，先 `chip-id` 确认，拒绝 preproduction 芯片与 <4MB flash
- **XIAO ESP32-C6 天线**：有 RF switch（GPIO3/GPIO14），只有接了外部 U.FL 天线才用 `xiao-external` overlay，且必须断电接线；boot log 应报告 `internal ceramic` 或 `external U.FL`

### 7.4 硬件与部署类

- **散热**：`WIFI_PS_NONE` + 连续 40Hz LED + 双核 DSP 导致持续大电流；SuperMini/Zero 等小板可能烫手甚至烧 regulator，部署前几分钟用手测温，烫手就断电
- **ping 通 ≠ 有 CSI**：某些 AP 用 802.11b DSSS/CCK 速率发 reply，这些速率不携带 CSI；用 `python scripts/csi-udp-poke.py <node-ip> --hz 50 --seconds 60` 产生流量后对比帧数
- **STBC 帧**：S3 上 STBC 帧可带 192 个 I/Q entries，edge 处理取前 128，raw 保留完整 payload——恢复 DSP 输入但不证明生命体征精度
- **MAC filter**：CSI callback 不触发时检查 `esp_wifi_set_promiscuous(true)`
- **高丢帧**：ring buffer overflow 时降低 `edge_tier` 或增大 `dwell_ms`
- **vitals 不稳定**：等待 60 秒 adaptive threshold 稳定；空房间断电重启可重新 calibration

### 7.5 OTA 与升级类

- 升级前先做完整 flash 备份；检查 `http://DEVICE_IP:8032/ota/status`
- 只有 `running_partition` 为 `ota_0` 且镜像匹配板卡时，写 `0x20000` 才安全
- `ota_state=valid` 才能断电或继续推送；`pending_verify` 表示 first-boot 健康检查未过，复位会回滚
- Full bundle 不含 NVS，四偏移安装会保留 WiFi 与节点配置；但 provisioning 会重写整个 NVS，每次 provision 都要重新传 OTA PSK
- 0.8.14 修复 C6 base-MAC 输入 bug 后，`device_digest` 会变，需重新发现并选择物理板

### 7.6 精度与预期类

- **生命体征非医疗级**：呼吸/心率是 heuristic，需对照参考设备校准；项目明确不是医疗设备
- **姿态别信宣传**：可引用的 82.69% 是 MM-Fi 数据集基准，不是单 ESP32 实机效果；live 17-keypoint 仍是 first-cut
- **身份识别未落地**：WiFi-only 心肺通道上两人不可分（gap ~0.0005），具名身份是 data-gated 研究能力
- **MediaTek CSI 来源是 heuristic**，无 sensing-quality validation
- **Linux 无 RSSI source**：`--source wifi` 在 Linux 会尝试 Windows `netsh` 而失败，用 `--source esp32`
- **跨环境姿态未验证**：MERIDIAN（ADR-027）仍是 Proposed；zero-shot 跨人约 64%，有标签室内校准升到 72.2%

### 7.7 版本兼容类

- `wifi-densepose==1.1.0` FastAPI server 已 EOL；`1.99.0` 是 tombstone（报 ImportError）；用 `>=2.0.0a1` 或改 `ruview`
- 固件版本：`v0.8.8-esp32` 是上一个稳定版；`v0.8.16` 是 prerelease，未做新物理板 qualification
- 不要用 `release_bins/` 历史快照或自动化的 `vNNNN` server releases 当固件 provenance
- CI builds / host tests / QEMU mock 只证明时序与传输稳定，不证明感知精度

### 7.8 排错速查表

| 症状 | 原因 | 修复 |
|---|---|---|
| 无 serial output | 波特率错 | serial monitor 用 115200 |
| Wi-Fi 连不上 | SSID/密码错 | 用正确凭据重跑 provision.py |
| 收不到 UDP frames | 防火墙 / allowlist | 放行 UDP 5005；macOS Docker 用 gateway CIDR |
| CSI callback 不触发 | promiscuous mode | 检查 `esp_wifi_set_promiscuous(true)` |
| WASM upload 被拒 | 签名验证 | 开发时设 `wasm_verify=0`，或 Ed25519 签名 |
| 高丢帧 | ring buffer overflow | 降 `edge_tier` 或增大 `dwell_ms` |
| vitals 抖动 | 校准期未过 | 等 60 秒 |
| OTA 失败 | 镜像太大 | 检查 <1MB（当前约 6% headroom） |
| Docker path error (Windows) | MSYS path 转换 | 命令前加 `MSYS_NO_PATHCONV=1` |
| CSI yield 0 pps | 无屏板卡用错 overlay | 加 `sdkconfig.defaults.devkitc` |

---

## 附：路线 A 实测记录（2026-11-22，macOS + Docker Desktop 29.9.3）

### 执行结果

| 步骤 | 结果 |
|---|---|
| 启动 Docker daemon | 成功（Server/Client 29.9.3） |
| `docker pull ruvnet/wifi-densepose:latest` | 成功，Digest `sha256:bdd15fbb...` |
| 生成 Token 并后台启动容器 | 成功，容器名 `ruview`，ID `87d71b61d1e6...`，映射 `127.0.0.1:3000→3000`、`3001→3001` |
| Token 文件 | `./.ruview-api-token`（权限 600，65 字节） |
| 数据源 | `auto` 未发现真实 CSI，自动回退 **simulated**（UDP 5005 仍绑定，真实帧到达即切 live） |

### 关键 API 实测返回

- `GET /health` → `{"source":"simulated","status":"ok","tick":48}`，`processing.state=live`
- `GET /api/v1/info` → `version 0.3.5`、`backend rust`、pose/ruvector/signal_processing/streaming/wifi_sensing 特性全开
- `GET /api/v1/sensing/latest` → `presence=true`、`motion_level=present_moving`、`estimated_persons=1`，含 56 子载波 amplitude 数组
- `GET /api/v1/vital-signs` → **`authority=abstained`**，`abstention_reason="fresh explicit calibration with exactly one occupant and qualified evidence required"`，所有 BPM 为 `null`
- `GET /api/v1/pose/current` → 1 个 person、17 关键点，但每个关键点 **`confidence=0.0`**（signal-based 骨架）

### 实测印证的两点

1. **生命体征不会凭空给数字**：未完成校准时服务端主动 `abstain`（拒答），而不是编造呼吸/心率值——这正是第二节所述"实验性、需校准"声明的代码级体现。
2. **姿态是 stub**：模拟数据下骨架 17 点全部 `confidence=0.0`，与第六节"live 17-keypoint 仍是 first-cut、运行时 stub"一致。

### 常用运维命令

```bash
docker ps --filter name=ruview                 # 查看状态
docker logs -f ruview                          # 跟踪日志
docker stop ruview && docker start ruview      # 停止/启动
docker rm -f ruview                            # 删除容器
TOKEN=$(cat ./.ruview-api-token)
curl -H "Authorization: Bearer $TOKEN" localhost:3000/api/v1/sensing/latest
```

> 注意：容器内 API 监听 `0.0.0.0` 但只映射到宿主机 `127.0.0.1`，仅本机可访问；`/api/v1/*` 需带 Bearer Token。

---

## 附录 B：自定义家庭户型场景（home_layout）

### 背景：这不是真实感知

Observatory 的演示数据是**前端 `demo-data.js` 里硬编码的场景**（12 个预设），不是 WiFi 在感知你家。你看到的"信号很杂"是可视化特效（信号场 field、波纹 waves、网格 grid），不是真实的 RF 干扰。

### 已完成的定制（2026-11-22）

按你家的描述新增了第 13 个场景 `home_layout`：
- **客厅**：1 人坐沙发（`pose: sitting`）
- **卧室1**：1 人坐床上（`pose: sitting`）
- **卧室2**：1 人站立（`pose: standing`）
- **厨房 / 厕所**：空置，仅保留微弱背景场
- 3 人位置用高斯信号峰表示，`estimated_persons=3`，各区域人数在 `edge_modules.room_occupancy` 输出

俯视坐标（world units，信号网格 `(ix-10)/3 → x`）：
```
BACK   : [卧室2 x=-2.0 z=-2.0]        [卧室1/床 x=2.0 z=-1.5]
FRONT  : [客厅/沙发 x=-1.5 z=1.5]     [厨房 x=2.5 z=2.5] [厕所 x=0.3 z=2.9]
```

### 修改的文件（本地副本 + 容器内均已更新）

| 文件 | 改动 |
|---|---|
| `ruview-custom/ui/observatory/js/demo-data.js` | SCENARIOS 加 `home_layout`；switch 加分支；新增 `_homeLayout(t)` 方法 |
| `ruview-custom/ui/observatory/js/hud-controller.js` | SCENARIO_NAMES / SCENARIO_DESCRIPTIONS 加条目；`DEFAULTS.scenario='home_layout'`；`SETTINGS_VERSION='7'`（强制浏览器刷新旧缓存） |
| `ruview-custom/ui/observatory.html` | 顶部快捷下拉框 + 设置面板下拉框加 `home_layout` 选项 |

**本地修改副本**：`/Users/hoga/Documents/WIFI-behavior-analyse/ruview-custom/ui/`

### 容器重建后如何恢复定制（重要）

当前用 `docker cp` 覆盖了容器内文件，**立即生效但容器重建会丢失**。重建容器后执行：

```bash
cd /Users/hoga/Documents/WIFI-behavior-analyse
docker cp ruview-custom/ui/observatory/js/demo-data.js ruview:/app/ui/observatory/js/demo-data.js
docker cp ruview-custom/ui/observatory/js/hud-controller.js ruview:/app/ui/observatory/js/hud-controller.js
docker cp ruview-custom/ui/observatory.html ruview:/app/ui/observatory.html
```

更彻底的方案是把 `ruview-custom/ui/` 补全为完整 UI 后用卷挂载 `-v $(pwd)/ui:/app/ui`，但 UI 有 244 个文件，一般没必要。

### 想让画面"更干净"

在 Observatory 设置面板（齿轮图标或 `S` 键）里：
- Style Preset 选 **Minimal**（关闭 grain/chromatic、降低 bloom）
- 关掉 **Grid**、**Room** 复选框
- 调低 Signal Field (`field`)、Waves (`waves`) 滑块
- 顶部场景下拉框选 **My Home (3 ppl)**

---

## 附录 C：2.4GHz vs 5GHz 频段选择（你的户型）

### 结论：优先 2.4GHz

对于"客厅 + 2 房间 + 厨房 + 厕所"的多房间户型、且要穿墙感知，**选 2.4GHz**。

### 理由（结合物理原理与官方资料）

| 维度 | 2.4GHz ✅ 推荐 | 5GHz ⚠️ 不推荐 |
|---|---|---|
| 波长 | 约 12.5 cm，更长 | 约 6 cm，更短 |
| 穿墙能力 | 强，绕射好，适合多房间/穿墙（官方穿墙感知靠 2.4GHz） | 弱，衰减快，隔墙后 CSI 质量骤降 |
| 覆盖范围 | 大，单节点可覆盖多房间 | 小，需每房间布点 |
| CSI 子载波 | ESP32-S3 在 2.4GHz 提供 56–192 子载波（官方 CSI 采集主力） | ESP32-C5 的 5GHz 支持仍在实验阶段，未启用 |
| 干扰 | 较多（微波炉、蓝牙、邻居路由器） | 较少 |
| 官方支持度 | ESP32-S3/C6 固件默认 2.4GHz，成熟稳定 | mesh 有 2.4/5GHz band cycling 做融合，但 5GHz 非主力；C5 profile 明确"不启用 5GHz" |

### 针对你家的部署建议（ESP32 到货后）

1. **路由器设为 2.4GHz、固定信道 1/6/11 之一**（避免自动信道跳变干扰 CSI 稳定性）。带宽设为 20MHz（CSI 子载波更稳定）。
2. **节点数量**：你家约 5 个功能区、需穿墙，建议 **3–4 块 ESP32-S3**（3 块约 $54）。布置：
   - 客厅 1 块（覆盖沙发区）
   - 两个卧室各 1 块（覆盖床/站立区）
   - 厨房+厕所可共用 1 块（隔墙信号弱，主要做存在检测）
3. **provision 时**用 `--target-ip` 指向运行 sensing-server 的主机，`--node-id` 依次 1/2/3/4。
4. **校准**：每个房间分别录制 `train_empty_room` / `train_sitting_still` 等 30–60 秒，执行 `/api/v1/adaptive/train`。静坐（沙发、床上）场景正好能测呼吸。
5. **启动**：`sensing-server --source esp32 --udp-bind 0.0.0.0 --udp-allow <你的局域网CIDR>`，macOS Docker 注意 bridge gateway 的 UDP 来源问题（见第四节）。

### 华为路由器兼容性结论（2026-11-22）

**结论：华为家用 WiFi 路由器完全支持，不需要另买路由器。**

原因：RuView 的 CSI 由 **ESP32 节点自己采集**——ESP32 处于混杂模式，直接"听"空中的 2.4GHz WiFi 帧并提取 CSI。路由器只是被动地提供 2.4GHz 无线电波（官方文档称其为 "CSI source"）。因此：
- **不挑品牌**：华为、TP-Link、小米、运营商光猫自带 WiFi 都行，只要能发射稳定的 2.4GHz 信号
- **不需要刷固件**：只有走"MediaTek 路由器 CSI"那条实验路线才需要 OpenWrt + 厂商 CSI 补丁，ESP32 路线完全不涉及
- **不需要特殊功能**：不需要路由器支持 WiFi 6/7、MU-MIMO 或任何"感知"特性

**需要在华为路由器上做的设置**（用 Web 管理界面，浏览器打开 `192.168.3.1`）：
1. 关闭"双频优选 / 双频合一"，让 2.4GHz 和 5GHz 成为两个独立 SSID（这样 ESP32 provision 时明确连 2.4GHz 那个）
2. 进入 `更多功能 > Wi-Fi 设置 > Wi-Fi 高级`：关闭"自动优化信道"，把 2.4G 信道固定为 **1 / 6 / 11** 之一
3. 2.4G 频宽设为 **20MHz**（信道更干净、CSI 子载波更稳定；禁用 40MHz）
4. 若家里是华为路由器智联组网（子路由桥接），注意子路由会同步上行参数、无法单独配置——感知用的 2.4GHz 建议由主路由发射，或暂时关闭智联开关单独配置

**唯一需要考虑另买 AP 的情况**：如果你的华为路由器 2.4GHz 无法固定信道 / 无法关闭双频合一 / 已被运营商锁死管理权限，才考虑花几十元买一个可配置的普通 2.4GHz AP 专供感知。一般家用华为路由器都能改上述设置，不必另购。

**真正要买的只有 ESP32-S3 节点**（两天后到货），路由器用现有的即可。

---

## 附录 D：ESP32 采购清单与 Mac mini 烧录指南

### D.1 买几块？最低 1 块能跑，但强烈建议 3 块

| 数量 | 能做什么 | 评价 |
|---|---|---|
| 1 块 | 单条 RF 链路的存在/运动检测，粗粒度呼吸 | 能跑通流程，但**空间分辨率有限**，无法做房间级定位 |
| **3 块（推荐）** | 三边/多静态融合，房间级存在检测、穿墙追踪 | 官方最低推荐，约 $24 / ¥180 |
| 3–6 块 | mesh 覆盖大户型，最佳穿墙与多视角融合 | 你家 5 个功能区，3 块起步合适 |

官方明确："Single ESP32 deployments have limited spatial resolution — use 2+ nodes"。你家有客厅+2 卧室+厨房+厕所、3 个人、需要穿墙，**单块基本只能判断"有没有人在动"，做不到"客厅沙发/床上"的房间级区分**。

### D.2 买什么型号

- **首选 ESP32-S3-DevKitC-1（8MB Flash）**：全尺寸板散热好（Wi-Fi 持续工作 + DSP 很烫），板载 CP210x USB-UART
- 备选 XIAO ESP32-S3（8MB），但小板散热差，需注意
- **务必确认 8MB Flash**（4MB 是 headless 配置，功能受限）
- **USB 数据线**：必须是能传数据的（不是只能充电的）；DevKitC-1 新款用 USB-C，老款用 Micro-USB，按板子接口买
- 不建议买 ESP32-C3 / 初代 ESP32（官方明确不支持）

### D.3 Mac mini M2 Pro 可以烧录吗？——完全可以

- **架构无关**：固件是烧进 ESP32 的 Xtensa 芯片，与 Mac 是 Apple Silicon (arm64) 还是 Intel 无关，esptool 只是通过 USB 传字节
- **不需要 Docker 编译**：直接用官方 release 预编译固件 + esptool 即可；Docker 只在"从源码编译固件"时才需要（且 Windows 才强制，Mac 可直接跑 ESP-IDF）
- **当前 Docker sensing-server 也是 arm64 原生**：之前拉取的镜像支持 multi-arch，M2 Pro 无兼容问题
- **串口名**：macOS 上是 `/dev/cu.SLAB_USBtoUART`（CP210x）或 `/dev/cu.usbmodem*`（原生 USB）

### D.4 烧录步骤（预编译固件，无需编译）

```bash
# 1. 安装 esptool（需要 Python 3.10+，Mac mini 自带或用 homebrew）
python3 -m pip install esptool

# 2. 从 GitHub Releases 下载 8MB bundle（v0.8.8-esp32 稳定版）
#    解压后用 SHA256SUMS.txt 校验，得到以下 4 个文件：
#    bootloader.bin / partition-table.bin / ota_data_initial.bin / esp32-csi-node.bin

# 3. 查串口（插上板子后）
ls /dev/cu.*

# 4. 烧录（把 PORT 换成实际串口）
python3 -m esptool --chip esp32s3 --port /dev/cu.SLAB_USBtoUART --baud 460800 \
  write_flash --flash_mode dio --flash_size 8MB \
  0x0     bootloader.bin \
  0x8000  partition-table.bin \
  0xf000  ota_data_initial.bin \
  0x20000 esp32-csi-node.bin
```

> 偏移地址是固定的，不能改。**绝不把 4MB 的 S3 镜像或 C6/C5 镜像刷到 8MB S3 板上。**

### D.5 烧录之后（还没结束）

1. **provision WiFi**：密码放 owner-only 文件，不要写命令行
   ```bash
   printf '%s\n' 'Your2.4G密码' > ~/.wifi-pass && chmod 600 ~/.wifi-pass
   python firmware/esp32-csi-node/provision.py --port /dev/cu.SLAB_USBtoUART \
     --ssid "你家2.4G的SSID" --password-file ~/.wifi-pass --target-ip <Macmini的局域网IP>
   ```
   `--target-ip` 必须指向运行 sensing-server 的机器（你的 Mac mini）
2. **重启当前 Docker 容器为能接收 ESP32 帧的模式**（见第四节 macOS bridge gateway 坑）：
   ```bash
   GW=$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
   docker rm -f ruview
   docker run -d --name ruview \
     -p 127.0.0.1:3000:3000 -p 127.0.0.1:3001:3001 -p 5005:5005/udp \
     -e RUVIEW_API_TOKEN="$(cat ./.ruview-api-token)" \
     -e CSI_SOURCE=esp32 -e RUVIEW_UDP_ALLOW="$GW/32" \
     ruvnet/wifi-densepose:latest
   ```
3. **验证真实帧到达**：`/health` 里 `udp.datagrams > 0`、`source` 变 `esp32`、UI 角标从 DEMO 变 LIVE

### D.6 采购清单总结（ESP32 到货前准备）

| 物料 | 数量 | 参考价 | 备注 |
|---|---|---|---|
| ESP32-S3-DevKitC-1（8MB Flash） | 3 块 | $8×3 ≈ ¥180 | 官方推荐，散热好 |
| USB 数据线（能传数据） | 3 根 | ¥10–20/根 | 按板子接口 USB-C / Micro-USB |
| 华为路由器（现有） | 1 | ¥0 | 按附录 C 设置：2.4G 固定信道 1/6/11、20MHz、关双频合一 |
| Mac mini M2 Pro（现有） | 1 | ¥0 | 烧录 + 跑 sensing-server |
| 固件 / esptool | — | 免费 | GitHub Releases + pip |

**总计新增采购约 ¥210 左右**，不需要买新路由器、不需要买 USB-TTL 转换器（板载 CP210x）、不需要买散热片（全尺寸板足够）。

---

## 附录 E：真实 ESP32 部署实战记录（2026-11-26，已成功）

### E.1 最终成果

一块 ESP32-S3-DevKitC-1 已成功接入，服务端收到**真实 CSI 数据**：
- `source: esp32`、`source_state: live_unverified`、`state: live`
- `datagrams` 持续增长、`dropped: 0`、`last_age_ms` 约 20ms
- **192 个子载波**、RSSI -43dBm、`presence: true`、`estimated_persons: 1`
- UI 角标从 DEMO 变 **LIVE**，展示真实信号

### E.2 实际硬件信息

| 项目 | 实测值 |
|---|---|
| 芯片 | ESP32-S3 (QFN56, rev v0.2), 240MHz, 8MB 嵌入式 PSRAM |
| Flash | 物理 16MB（固件按 8MB 配置，用 8mb bundle） |
| MAC | `xx:xx:xx:xx:xx:xx`（已脱敏） |
| USB 口 | **原生 USB/JTAG**（VID 0x303A / PID 0x4001），端口 `/dev/cu.usbmodem8301` |
| 固件 | v0.8.8，ELF SHA256 `bedf2053f...` |

### E.3 踩坑与解决（重要经验）

1. **esptool 连不上**：原生 USB/JTAG 口必须手动进下载模式——**按住 BOOT → 短按 EN → 松开 EN → 保持 BOOT 2 秒 → 松开 BOOT**。进下载模式后端口名可能从 `usbmodem1234561` 变成 `usbmodem8301`（设备枚举为 "USB JTAG/serial debug unit"）。
2. **烧录后卡 bootloader**：hard-reset / DTR-RTS 对 JTAG stub 无效，必须**物理按 EN** 才能启动应用。判断方法：esptool 能 `read_mac` = 还在 bootloader；不能连 = 在跑应用。
3. **Homebrew Python 的 PEP 668**：`pip install` 被拒，用 `python3 -m venv .venv` 建虚拟环境装 esptool + esp-idf-nvs-partition-gen。
4. **provision.py 静默失败**：它用 `read_mac` 读 MAC 但 JTAG 口在应用模式连不上 → 静默退出 1。**绕过方法**：手动写 NVS——
   ```bash
   # 用 dry-run 生成 nvs_config.csv，改好后转成 bin
   .venv/bin/python -m esp_idf_nvs_partition_gen generate nvs_config.csv nvs.bin 0x6000
   # 在 download 模式写入 0x9000
   .venv/bin/python -m esptool --chip esp32s3 --port $PORT --before no-reset --after no-reset write_flash 0x9000 nvs.bin
   ```
   NVS 分区在 `0x9000`，大小 `0x6000`（从 partition-table.bin 解析得到）。
5. **WiFi 认证失败 reason=2**：初次用家用 2.4G SSID + 双频合一认证失败，重试几次后自动连上（BSSID 已脱敏, ch6, BW20）。若持续失败，关闭双频合一或改用 WPA2-PSK。
6. **跨网段 UDP 不通**：板子曾拿到 `192.168.1.96` 而 Mac 在 `192.168.3.95`，跨网段 UDP 被丢。**解决**：把 Mac 切到同一 WiFi/网段（本例 Mac 变 `192.168.1.98`），并把 NVS 的 `target_ip` 改成 Mac 新 IP。
7. **allowlist 丢包**：服务端 `dropped_by_allowlist` 持续增长时，临时用 `RUVIEW_UDP_INSECURE_LAN=1` 绕过（仅本机 5005 端口，无 allowlist）。稳定后可用精确 allowlist。

### E.4 最终工作配置

**ESP32 NVS** (`nvs_config_final.csv`)：
```
ssid=<你的2.4G WiFi>, password=<你的WiFi密码>, target_ip=<本机IP>, node_id=1
```

**Docker 容器**（关键 env）：
```bash
docker run -d --name ruview \
  -p 127.0.0.1:3000:3000 -p 127.0.0.1:3001:3001 -p 5005:5005/udp \
  -e RUVIEW_API_TOKEN="$(cat .ruview-api-token)" \
  -e CSI_SOURCE=esp32 -e RUVIEW_UDP_INSECURE_LAN=1 \
  ruvnet/wifi-densepose:latest
```

**UI 数据源**：`hud-controller.js` 的 `DEFAULTS.dataSource='ws'`、`wsUrl='ws://localhost:3000/ws/sensing'`、`SETTINGS_VERSION='8'`（已部署到容器）。

### E.5 常用诊断命令

```bash
# 读板子应用日志（真实模式串口 115200）
.venv/bin/python -c "
import serial,time
s=serial.Serial('/dev/cu.usbmodem8301',115200,timeout=0.3)
s.reset_input_buffer(); out=b''; st=time.time()
while time.time()-st<10:
    if s.in_waiting: out+=s.read(s.in_waiting)
    time.sleep(0.05)
s.close(); print(out.decode('utf-8','replace'))
"
# 检查帧接收
TOKEN=$(cat .ruview-api-token)
curl -s -H "Authorization: Bearer $TOKEN" localhost:3000/health
curl -s -H "Authorization: Bearer $TOKEN" localhost:3000/api/v1/sensing/latest
```

### E.6 下一步（可选）

- **校准**：录制 `train_empty_room` / `train_sitting_still` 等各 30-60 秒，执行 `/api/v1/adaptive/train`，让生命体征从 `abstain` 变成可用
- **加节点**：再买 2 块 ESP32-S3，provision 时 `--node-id 2/3` + 不同 `--tdm-slot`，做多静态融合提升房间级定位
- **智能家居**：`--mqtt` 接入 Home Assistant（21 实体/节点）

### E.7 第二节点 + 显式校准实战（2026-11-30）

**第二块板烧录**：接上后端口是 `/dev/cu.usbserial-A5069RR4`（FT232R USB-UART，与第一块的原生 USB/JTAG 不同），esptool 能自动控制 DTR/RTS 直接进下载模式，无需手动按 BOOT/EN。确认芯片为 ESP32-S3 rev v0.2、物理 flash 16MB（比第一块 8MB 还大）。烧录同套 `firmware/s3-8mb/*.bin` 四个偏移，NVS 用 `nvs_node2.csv`（`node_id=2`、`target_ip=192.168.1.98`、同 SSID/密码）生成 `nvs_node2.bin` 写到 `0x9000`。原 NVS 备份为 `nvs_node2_backup.bin`。启动日志确认 `CSI streaming active → 192.168.1.98:5005`、`sync-pkt node=2`。

**双节点状态**：服务端 `/api/v1/sensing/latest` 同时出现 node 1 和 node 2，node 2 是 `is_leader=true`、offset -9us（正常），但 node 1 的 `offset_us` 从 -26 万us 恶化到 -15 亿us（约 -26 分钟）且持续漂移——第一块板的 ESP-NOW 时钟同步失效，导致校准会话反复 `sequence_fault_node_ids:[1]` 无法结束。第一块板当前无 USB 数据口连接（只有电源），需重新插 USB 诊断/重烧。

**显式校准 API 实测**（无 openapi.json，端点靠探测）：
- `POST /api/v1/calibration/start`，必填 `binding_digest`（小写 SHA-256）、`source_node_ids`（排序去重的 1-16 个节点 ID）
- `POST /api/v1/calibration/stop` / `cancel`，需完整身份四件套：`boot_epoch` + `session_id` + `binding_digest` + `source_node_ids`，从 `GET /api/v1/calibration/status` 取
- stop 若遇 `calibration_sequence_discontinuity`（断电重启导致 seq 归零）必须用 `cancel`
- min_duration_s=600、min_frames=1000；达到后**不会自动完成**，必须手动 stop
- `stop` 成功返回 `model_receipt`，`status` 变 `fresh`，但 `bootstrap_baseline.stored` 仍为 false

**生命体征仍未解禁的根因（重要）**：完成空房基线 + 单人录制 + adaptive/train 后，`/api/v1/vital-signs` 仍 `abstained`。查 `/api/v1/sensing/latest` 发现两节点都只有 `amplitude`(56)、`phase=None`；`/api/v1/status` 的 `trust.phase_fusion` 是 `amplitude_only / phase_unavailable`。生命体征靠相位变化检测，只有幅度时服务端设计上诚实拒答。**不是校准或参数问题，是固件没有把 I/Q 相位送到服务端**（README §CSI Frame 0xC5110001 协议本身支持 Raw I/Q per subcarrier，S3 的 STBC 帧可带 192 个 I/Q entries）。要让 BPM/RPM 出数，需解决相位传输链路。

**录制注意**：`POST /api/v1/recording/start` 的 `label` 参数不起作用，数据始终写入 `data/recordings/rec_<epoch>.jsonl`；而 `POST /api/v1/adaptive/train` 固定读 `recordings/train_sitting_still.jsonl`。要让新数据进入训练，需手动 `cp rec_*.jsonl → train_sitting_still.jsonl`（旧文件先备份）。实测新录 895 帧替换后训练出 390 样本（`accuracy=1.0`）。

### 必须降低的预期（官方诚实性声明）

- 生理体征（呼吸/心率）是 heuristic，**非医疗级**，未校准时会 `abstain` 拒答
- 单 ESP32 实时 17 关键点姿态**不达标**（PCK@20 仅 3%），别指望精确姿态
- 多人计数单节点约 3–5 人，穿墙约 5m，视信号环境而定
- 先当"存在/运动/房间占用"传感器用，别当医疗或安防认证设备

---
