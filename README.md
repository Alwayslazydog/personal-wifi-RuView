# RuView WiFi Sensing — 本地 ESP32-S3 多节点部署与配置窗口

> **来源 / Attribution**
> 本项目基于上游开源项目 **[ruvnet/RuView](https://github.com/ruvnet/RuView)**（原名 `ruvnet/wifi-densepose`）进行本地化部署与二次开发。上游项目采用其自有开源许可，本仓库仅添加部署记录、配置窗口（Observatory Nodes 标签页）与操作文档，不代表上游官方。固件包与 Docker 镜像版权归原作者所有。

本仓库记录并实现了 RuView 在本机的 **真实 ESP32-S3 CSI 节点** 部署，包含两块节点的烧录配置、一个内嵌在 Observatory 里的 **Nodes 配置窗口**，以及断电/上电 SOP。

> 定位：把 ESP32-S3 变成 CSI 采集节点，让 RuView 服务端从 DEMO 数据切到真实 LIVE 数据，并提供 presence/motion/人数估计与显式校准流程。
> 安全声明：RuView 官方明确本项目为研究与原型，生命体征是 heuristic、非医疗级，未校准时会主动 `abstain` 拒答。

---

## 目录

- [1. 架构](#1-架构)
- [2. 硬件与前置条件](#2-硬件与前置条件)
- [3. 快速开始](#3-快速开始)
- [3.1 日常使用说明（启动 / 暂停 / 停止 / 关闭 / 断电 / 复用）](#31-日常使用说明)
- [4. 节点烧录与 WiFi 配置](#4-节点烧录与-wifi-配置)
- [4.4 切换 WiFi 操作手册（电脑 / 板子）](#44-切换-wifi-操作手册)
- [5. Nodes 配置窗口使用说明](#5-nodes-配置窗口使用说明)
- [6. 断电 / 上电 SOP](#6-断电--上电-sop)
- [7. 显式校准流程](#7-显式校准流程)
- [8. 服务端 API 速查](#8-服务端-api-速查)
- [9. 已知限制与故障排查](#9-已知限制与故障排查)
- [10. 文件结构与迭代路线](#10-文件结构与迭代路线)

---

## 1. 架构

```
┌───────────────────────────────────────────────────────────────────┐
│                         Mac (宿主机 192.168.1.98)                  │
│                                                                   │
│  ┌─────────────────┐        WS/HTTP        ┌────────────────────┐  │
│  │ Browser         │◄──── 127.0.0.1:3000 ──►│ RuView Docker      │  │
│  │ Observatory UI  │                        │ sensing-server     │  │
│  │  └─ Nodes tab   │──── fetch :3010 ──────►│  UDP :5005 接收 CSI │  │
│  └─────────────────┘                        └─────────▲──────────┘  │
│                                                       │ UDP 5005    │
│  ┌─────────────────┐  127.0.0.1:3010                  │             │
│  │ node-config-    │  GET /api/status ────────────────┘ (API 聚合) │
│  │ server.py       │  GET /api/config /api/sop                     │
│  │ (本地 Python)   │  POST /api/nvs/preview|generate               │
│  └────────┬────────┘                                               │
│           │ 读取本地 NVS CSV / 生成 bin                             │
└───────────┼───────────────────────────────────────────────────────┘
            │ USB 烧录 (esptool)
     ┌──────▼───────┐          ┌──────────────┐
     │ ESP32-S3 #1  │          │ ESP32-S3 #2  │
     │ node_id=1    │          │ node_id=2    │
     │ tdm_slot=0   │          │ tdm_slot=1   │
     │ WiFi Air-2.4 │          │ WiFi Air-2.4 │
     └──────┬───────┘          └──────┬───────┘
            └──────── UDP ────────────┘ → 192.168.1.98:5005
```

**数据流**：板子采集 CSI → UDP 5005 → RuView `sensing-server` → WS `/ws/sensing` → Observatory；配置后端旁路读取服务端 API + 本地 NVS 配置，供 Nodes 标签页聚合展示。

**关键设计决策**：
- 配置后端只监听 `127.0.0.1:3010`，CORS 仅允许 `localhost:3000`，不执行烧录（烧录需用户手动让板子进下载模式）。
- 当前固件 v0.8.8 **无远程配置端点**，改 WiFi 只能 USB 重烧 NVS；后端预留 OTA PSK 字段，供将来换支持远程配置的固件使用。
- 两块板用不同 `node_id` + `tdm_slot` 做空间分集；时钟同步依赖 ESP-NOW TDM 参数。

---

## 2. 硬件与前置条件

- **2 × ESP32-S3**（8MB+ flash，本实测一块 8MB、一块 16MB，均兼容 `s3-8mb` 固件包）
- Mac 与板子在同一 Wi-Fi（实测 `Air-2.4`），Mac IP 记为 `192.168.1.98`
- Docker（实测 29.9.3），镜像 `ruvnet/wifi-densepose:latest`
- Python 3 + 项目内 `.venv`（已装 `esptool` 5.7.0、`esp-idf-nvs-partition-gen` 0.4.0、`pyserial`）

### 容器内工具
```bash
./.venv/bin/esptool --version
./.venv/bin/python -m esp_idf_nvs_partition_gen.nvs_partition_gen --help
```

---

## 3. 快速开始

```bash
cd /Users/hoga/Documents/WIFI-behavior-analyse

# 1) 启动 RuView 容器（若未运行）
docker start ruview   # 或按“附录：首次启动命令”新建

# 2) 启动配置窗口后端
nohup ./.venv/bin/python node-config-server.py > node-config-server.log 2>&1 &

# 3) 打开 Observatory → ⚙ → Nodes
open http://localhost:3000/ui/observatory.html
```

在 Nodes 标签页点 **Refresh**，确认：
- Server state = `live`，source = `esp32`，dropped ≈ 0
- 每个节点 `ONLINE`，`offset_us` 接近 0（|offset| < 100000）
- Local NVS 显示正确的 SSID / target_ip / node_id

---

## 3.1 日常使用说明

本节把「启动 / 暂停 / 停止 / 关闭 / 断电 / 再次使用」按场景拆开，给出每一步该做什么、哪些操作是安全的、哪些会破坏数据。

### 场景 A — 每天开始使用（启动）

```bash
cd /Users/hoga/Documents/WIFI-behavior-analyse

# 1. 启动 RuView 服务端容器
docker start ruview                 # 若已运行会直接返回容器名

# 2. 给两块板子通电（插 USB/电源），等 5~10 秒让它们连上 Wi-Fi

# 3. 启动配置窗口后端
nohup ./.venv/bin/python node-config-server.py > node-config-server.log 2>&1 &

# 4. 打开 Observatory，确认 LIVE
open http://localhost:3000/ui/observatory.html
```

验收：右上角角标为 **LIVE**（不是 DEMO），Observatory → ⚙ → **Nodes** → Refresh，看到 2 块板 ONLINE、node2 `offset_us≈0`。

### 场景 B — 临时暂停观察（不拆设备）

| 想达到的效果 | 操作 | 影响 |
|---|---|---|
| 冻结画面、停止动画 | 页面按 **[Space]** Pause | 只停前端渲染，服务端仍在收数据 |
| 停止录制 | `POST /api/v1/recording/stop` | 录制文件落盘，不影响收包 |
| 停止校准采集 | `POST /api/v1/calibration/stop`（若报错用 `cancel`） | 结束会话，生成 receipt |
| 让板子不再发帧但保持供电 | 暂不需要特别操作，直接断电见场景 D | — |

> 注意：**暂停前端 ≠ 暂停服务端**。只要容器和板子都在跑，UDP 就一直在收，`datagrams` 持续增长。

### 场景 C — 用完一天，正常停止（不断电）

```bash
# 1. 若有录制/校准会话，先结束
curl -s -X POST -H "Authorization: Bearer $(cat .ruview-api-token)" \
  -H 'Content-Type: application/json' -d '{}' \
  http://localhost:3000/api/v1/recording/stop
# 校准 stop/cancel 见第 7 节

# 2. 停配置后端（可选，不停也只占一个本地端口）
kill $(lsof -ti:3010)

# 3. 停 RuView 容器
docker stop ruview
```

板子可以继续通电空转（只是没人收 UDP，不会损坏）；也可以按场景 D 断电。

### 场景 D — 正确给板子断电

1. 若正处于校准会话，**先 cancel**（否则下次会话会 `sequence_fault`）
2. 直接拔掉板子的 USB/电源即可——NVS 已固化，不会丢 WiFi/node_id 配置
3. 两块板建议**同时断电或同时上电**；只断一块会让另一块变成唯一节点，融合结果不同
4. 断电会让 CSI 序列号归零，这是正常的；重新上电后服务端能继续收帧

### 场景 E — 电脑需要彻底关机 / 断电

```bash
docker stop ruview        # 先停容器，避免录制/校准数据写坏
kill $(lsof -ti:3010)     # 停配置后端
# 然后正常关机
```

服务端停了以后板子仍发 UDP，但没人接收，不会损坏板子；关机前不必特意给板子断电（除非长期不用）。

### 场景 F — 断电后再次使用（复用流程）

1. 电脑开机 → `docker start ruview` → 等约 10 秒
2. 板子通电 → 等 5~10 秒连 Wi-Fi
3. `nohup ./.venv/bin/python node-config-server.py > node-config-server.log 2>&1 &`
4. 打开 Observatory → ⚙ → **Nodes** → Refresh，逐项核对：
   - 2 块板都 ONLINE
   - `offset_us` 接近 0（|offset| < 100000）；若某块几十万以上，见第 9 节排障
   - Local NVS 的 SSID/IP/node_id 正确
5. 需要重新校准时：**先空房 10 分钟采基线 → 再单人静坐录制**（顺序不能反）

### 操作安全性速查

| 操作 | 是否丢配置 | 是否影响下次使用 |
|---|---|---|
| 暂停前端 [Space] | 否 | 否 |
| 停容器 `docker stop` | 否 | 否（下次 start 即可） |
| 板子断电（未在校准中） | 否（NVS 固化） | 否（seq 归零正常） |
| 板子断电（校准中） | 否 | **是**：会话作废需 cancel 重开 |
| 重烧 NVS | 是（覆盖旧配置） | 是：两块板必须同 SSID/IP、不同 node_id/slot |
| 容器 `docker rm -f` | 否（数据在挂载卷） | 是：定制 UI 文件丢失，需重新 `docker cp`（见附录） |

---

## 4. 节点烧录与 WiFi 配置

### 4.1 烧录固件（首次或固件升级）

```bash
cd /Users/hoga/Documents/WIFI-behavior-analyse
PORT=/dev/cu.usbserial-A5069RR4   # 换成实际端口
./.venv/bin/esptool --chip esp32s3 --port $PORT --baud 460800 \
  --before default_reset --after hard_reset write_flash \
  0x0000 firmware/s3-8mb/bootloader.bin \
  0x8000 firmware/s3-8mb/partition-table.bin \
  0xf000 firmware/s3-8mb/ota_data_initial.bin \
  0x20000 firmware/s3-8mb/esp32-csi-node.bin
```

> FT232R USB-UART 板（如 node2 的 `/dev/cu.usbserial-A5069RR4`）esptool 能自动控制 DTR/RTS，**无需按键**；原生 USB/JTAG 板（如 node1）若失败，按 BOOT → 短按 EN → 松开 BOOT。

### 4.2 写 NVS 配置（WiFi / node_id / target_ip）

用 Nodes 标签页的 **WiFi / NVS Provisioning** 填表 → **Generate NVS .bin**，复制生成的命令执行：

```bash
./.venv/bin/esptool --chip esp32s3 --port $PORT --baud 460800 \
  --before default_reset --after hard_reset write_flash 0x9000 nvs_node<N>_new.bin
```

**关键约束**：
- 两块板 **必须同 SSID / 密码 / target_ip**，只有 `node_id`（1/2）和 `tdm_slot`（0/1）不同
- `tdm_nodes=2` 告诉固件总共有两个节点，参与 ESP-NOW 时钟同步
- 本地 NVS CSV：`nvs_config_final.csv`（node1）、`nvs_node2.csv`（node2）
- 改完 NVS 后电脑要切到同一 Wi-Fi，否则 UDP 发不到 `192.168.1.98`

### 4.3 为什么不能远程下发 WiFi

实测 v0.8.8 固件的 8032 端口对 `/config` 返回 404，二进制里也没有 `/config` / `requires_trial` 路由。`config_push.py` 是给更新版固件准备的，当前用不了。所以改 WiFi 只能 USB 重烧 NVS。

### 4.4 切换 WiFi 操作手册（电脑 / 板子）

分三种情况，按需选用。**核心原则**：板子发的 UDP 目标 IP（`target_ip`）必须等于电脑当前 IP，且电脑与板子在同一 Wi-Fi 网段，否则服务端收不到帧。

#### 情况 1 — 只换电脑的 Wi-Fi（板子不变）

适用于：板子已连某个 Wi-Fi，你把电脑切到**同一个** Wi-Fi。

```bash
# macOS：查看 Wi-Fi 接口名（本例是 en1）
networksetup -listallhardwareports | grep -A2 'Wi-Fi'

# 切到板子所在的 SSID
networksetup -setairportnetwork en1 "你的SSID" "你的WiFi密码"

# 确认电脑新 IP
ipconfig getifaddr en1
```

- 若新 IP **等于**板子 NVS 里的 `target_ip`（Observatory → Nodes → Local NVS 可见），到此结束，刷新 Nodes 确认 2 块板 ONLINE
- 若新 IP **不等于** `target_ip`，板子仍往旧 IP 发 UDP → 收不到。此时必须走情况 2 重烧 NVS 的 `target_ip`

#### 情况 2 — 换板子的 Wi-Fi（SSID/密码变了）

适用于：换了路由器 / 换了网络，**两块板都要重烧 NVS**，且电脑也要切到同一 Wi-Fi。

**步骤**：

1. **先把电脑切到新 Wi-Fi**（用情况 1 的命令），并记下电脑新 IP，例如 `192.168.1.98`
2. 打开 Observatory → ⚙ → **Nodes**，确认配置后端（`:3010`）在跑
3. 对 **node1**：在 WiFi / NVS Provisioning 填新 SSID、密码、`target_ip=电脑新IP`、`node_id=1`、串口（node1 的原生 USB/JTAG 口）→ **Generate NVS .bin** → 复制生成的烧录命令执行
4. 对 **node2**：同样填新 SSID、密码、`target_ip=电脑新IP`、`node_id=2`、串口 `/dev/cu.usbserial-A5069RR4` → Generate → 烧录
5. 两块板重启（烧录命令已带 `--after hard_reset`），等 5~10 秒连上新 Wi-Fi
6. 回到 Nodes 点 **Refresh**，确认 2 块板 ONLINE、Local NVS 显示新 SSID/IP

> 原生 USB/JTAG 板（node1）若烧录失败：按住 BOOT → 短按 EN → 松开 BOOT，再执行烧录命令。
> 两块板**必须**用同一个 SSID / 密码 / target_ip，只有 `node_id`（1/2）和 `tdm_slot`（0/1）不同。

#### 情况 3 — 只改电脑 IP（SSID 不变）

适用于：路由器给电脑换了 IP（DHCP 变了），板子还往旧 `target_ip` 发。

- 最好在路由器里给电脑留**静态 DHCP**，避免 IP 漂移
- 若 IP 已变，只能走情况 2 重烧两块板的 `target_ip`（v0.8.8 无远程配置端点）

#### 验证是否切换成功

```bash
# 1) 服务端在收帧
curl -s http://localhost:3000/health | python3 -m json.tool
#    state=live, dropped≈0, last_datagram_age_ms 几百 ms 内

# 2) 两块板都在线
TOKEN=$(cat .ruview-api-token)
curl -s -H "Authorization: Bearer $TOKEN" http://localhost:3000/api/v1/sensing/latest | python3 -c "
import sys,json
d=json.load(sys.stdin)
for n in d.get('nodes',[]): print('node', n['node_id'], 'rssi', n.get('rssi_dbm'))
"
# 或直接看 Observatory → ⚙ → Nodes → Refresh
```

#### 常见坑

| 现象 | 原因 | 处理 |
|---|---|---|
| 切完 WiFi 收不到帧 | 电脑与板子不同网段，或 `target_ip` 还是旧 IP | 确认电脑新 IP == 板子 `target_ip`，必要时重烧 NVS |
| 板子连不上新 Wi-Fi | SSID/密码填错，或双频合一认证问题 | 用 2.4G 独立 SSID、WPA2-PSK，重试或关闭双频合一 |
| 只一块板在线 | 两块板 NVS 不一致（SSID/IP 不同） | 两块板都重烧，确保只有 node_id/slot 不同 |
| 想远程改 WiFi 但 8032 返回 404 | v0.8.8 固件无远程配置端点 | 只能 USB 重烧 NVS |

---

## 5. Nodes 配置窗口使用说明

入口：`http://localhost:3000/ui/observatory.html` → 右上角 ⚙ → **Nodes** 标签页。

### 5.1 Node Status（节点状态）
点 **Refresh**，聚合展示：

| 字段 | 来源 | 含义 |
|---|---|---|
| Server / UDP state | `/health` | `live` 表示正在收帧 |
| Datagrams / Dropped / Last frame | `/health` | 收包计数、allowlist 丢包、最后包龄 |
| 每个节点 ONLINE/OFFLINE | `/api/v1/sensing/latest` | 服务端是否收到该节点帧 |
| FPS / RSSI / Role | 同上 | 帧率、信号强度、leader/follower |
| Clock offset | `sync.offset_us` | 时钟同步质量，**|offset| 应 < 100000** |
| Local NVS | 本地 CSV | 板子烧录的 SSID / IP / node_id |
| OTA PSK | 本地 CSV | `absent` 表示无法远程配置（当前正常） |

### 5.2 WiFi / NVS Provisioning
1. 选择 Node（1 或 2）
2. 填 SSID、密码、Target IP、串口、可选 OTA PSK
3. **Preview CSV**（脱敏预览）或 **Generate NVS .bin**（生成文件 + 烧录命令）
4. 手动烧录（见 4.2）

### 5.3 Service Control（一键控制服务）
Nodes 标签页顶部有 **Start / Pause / Resume / Stop** 四个按钮，直接控制 RuView Docker 容器：
- 后端只放行白名单命令（`docker start|stop|pause|unpause ruview`），不接受任意 shell
- 按钮上方显示容器状态（`running` / `paused` / `exited`），操作后自动刷新节点状态
- 注意：这里控制的是**容器**；配置后端自身（`:3010`）需命令行启动/停止（见 3.1 场景 C），因为停掉后端后就没有 UI 可以再点按钮了
- 暂停（pause）只是冻结容器进程，板子发的 UDP 会在 Docker 缓冲；恢复（unpause）后继续处理

### 5.4 Power On / Off SOP
标签页底部内置完整断电/上电步骤（见第 6 节）。

---

## 6. 断电 / 上电 SOP

### 关机（电脑断电前）
1. `docker stop ruview` —— 先停服务再断电，避免录制/校准数据写坏
2. 确认无进行中的校准：`GET /api/v1/calibration/status` 的 `active` 应为 `false`；为 `true` 就 `POST /api/v1/calibration/cancel`
3. 服务端停了板子仍发 UDP，但没人接收，不会损坏板子

### 板子断电
1. 直接拔 USB/电源即可，NVS 已固化不会丢配置
2. 断电会让 CSI 序列号归零；若当时有校准会话，下次会话会 `sequence_fault`，必须先 cancel 旧会话
3. 两块板不要只断其中一块后继续校准——另一块会变成唯一节点，融合结果不同

### 下次使用
1. 电脑开机 → `docker start ruview` → 等约 10 秒
2. 板子通电 → 等 5~10 秒连 Wi-Fi
3. `node-config-server.py` 启动 → 打开 Nodes 标签页点 Refresh
4. 若某节点 `offset_us` 异常（几十万以上），检查它是否以**数据口**接上电脑；node1 早期 NVS 缺 `tdm_slot`/`tdm_nodes`，可尝试按 4.2 补烧（根因待确认，若无效需重烧固件）
5. 从零校准顺序：先空房 10 分钟采基线 → 再单人静坐录制，顺序不能反

---

## 7. 显式校准流程

校准 API 无 openapi.json，端点靠探测确认：

```bash
TOKEN=$(cat .ruview-api-token)
AUTH="Authorization: Bearer $TOKEN"

# 1) 启动（绑定双节点；binding_digest 为小写 SHA-256）
curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"binding_digest":"<64位小写hex>","source_node_ids":[1,2]}' \
  http://localhost:3000/api/v1/calibration/start

# 2) 查看状态（取 boot_epoch/session_id/binding_digest/source_node_ids 备用）
curl -s -H "$AUTH" http://localhost:3000/api/v1/calibration/status

# 3) 房间空置 ≥600 秒且 ≥1000 帧后，带完整身份结束
curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"boot_epoch":"...","session_id":"...","binding_digest":"...","source_node_ids":[1,2]}' \
  http://localhost:3000/api/v1/calibration/stop
```

**坑位**：
- 达到时长/帧数**不会自动完成**，必须手动 stop
- 若报 `calibration_sequence_discontinuity`（断电重启导致 seq 归零），改用 `/calibration/cancel`
- 单人录制：`POST /api/v1/recording/start` → 等 40 秒 → `POST /api/v1/recording/stop`
- `adaptive/train` 固定读 `recordings/train_sitting_still.jsonl`，新录制数据需手动 `cp rec_*.jsonl → train_sitting_still.jsonl`（旧文件先备份）才会进入训练

---

## 8. 服务端 API 速查

| 端点 | 认证 | 用途 |
|---|---|---|
| `GET /health` | 否 | UDP 收包统计、state、source |
| `GET /api/v1/sensing/latest` | 是 | 每节点 fps/rssi/sync、人数、CSI amplitude |
| `GET /api/v1/status` | 是 | source_state、trust.phase_fusion |
| `GET /api/v1/vital-signs` | 是 | BPM/RPM（未校准时 abstained） |
| `GET /api/v1/calibration/status` | 是 | 校准会话状态 |
| `POST /api/v1/calibration/start\|stop\|cancel` | 是 | 校准会话生命周期 |
| `GET /api/v1/recording/list` | 是 | 录制列表 |
| `POST /api/v1/recording/start\|stop` | 是 | 录制会话 |
| `POST /api/v1/adaptive/train` | 是 | 训练自适应分类器 |

配置窗口后端（本地 `127.0.0.1:3010`）：
`GET /api/config`、`GET /api/status`、`GET /api/sop`、`POST /api/nvs/preview`、`POST /api/nvs/generate`。

---

## 9. 已知限制与故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| BPM/RPM 一直为空 | `phase_fusion = amplitude_only / phase_unavailable`，CSI 只有 amplitude 无 phase | 生命体征靠相位检测，需固件送 I/Q 相位；非校准问题 |
| 人数在 1/2 间跳 | 双节点空间分集提升 presence，但不足以稳定数人 | 需 3 节点以上；降低预期 |
| node1 `offset_us` 几十万以上 | ESP-NOW 时钟同步失效（根因待确认；早期 NVS 缺 TDM 参数只是怀疑之一） | 先确认以**数据口**接上电脑；可尝试补烧 `tdm_slot=0`/`tdm_nodes=2`（见 4.2），若仍异常需重烧固件 |
| 校准 stop 报 sequence 断层 | 断电重启 seq 归零 | 用 `/calibration/cancel` |
| UI 显示 DEMO 而非 LIVE | WS 401 或自定义文件丢失 | 容器加 `RUVIEW_ALLOW_UNAUTHENTICATED=1`；重建后重新 `docker cp` UI 文件 |
| 收不到 UDP | allowlist 或不同网段 | 容器加 `RUVIEW_UDP_INSECURE_LAN=1`；确认电脑与板子同 Wi-Fi |
| 8032 改配置 404 | v0.8.8 无远程配置路由 | USB 重烧 NVS |
| NODES 标签页空白 | inline module 的 import 路径缺少 `./` 或 `/ui/` 前缀，浏览器拒绝解析 | 已修复为 `/ui/observatory/js/node-config.js`；容器重建后需重新 `docker cp` HTML |
| 识别不出人形 / 肢体动作 | 项目当前能力天花板（见下方 §9.1） | 不是配置问题；当前固件/服务端只做 presence/motion/粗粒度人数 |

### 9.1 关于人形 / 肢体动作识别的诚实边界

Observatory 界面上有「Human Pose Estimation」「17 关键点」等展示，但实测与官方声明都表明：

- 姿态输出是 **signal-based 的 first-cut / stub**，关键点 `confidence` 经常为 0；官方基准 PCK@20 仅约 3%，**不达可用标准**。
- WiFi-only 信道无法可靠区分两个人（官方原文：心肺通道上两人 gap ~0.0005），具名身份是 data-gated 研究能力，未落地。
- 当前 `phase_fusion = amplitude_only`，连相位都没有，更谈不上从相位变化反推肢体动作。
- 截图里姿态图有人形轮廓，但那主要是可视化渲染（demo/scene 的图形），**不代表真实检测到了骨架**。

**结论**：以目前的硬件（2 块 ESP32-S3 CSI）和固件（v0.8.8），能稳定做到的是 presence / motion / 粗略人数与房间占用；**人形骨架与肢体动作识别做不到**，这不是参数或校准能解决的。

### 9.2 上游 RuView 仓库更新检查（2026-11-30）

- 上游仓库已由 `ruvnet/wifi-densepose` 更名为 **`ruvnet/RuView`**。
- 最近提交到 **2026-11-25**（commit `20fba4d`，release `v3853`），本地 Docker 镜像构建于 **2026-11-21**（`sha256:bdd15fbb`），相差约 4 天。
- 近期变更集中在：依赖安全修复（cookie/url、quinn、ZIP/libz、Wasmtime）、CI（QEMU runner）、认证刷新竞态修复、bounded spatial research controls、RSSI provenance 修正。
- **没有任何关于 CSI 相位/IQ、姿态精度、人形识别或肢体动作的实质更新**。
- 结论：升级镜像只能拿到安全/稳定性修复，**不会解锁人形或肢体动作识别**。若想突破，需要上游在相位链路或姿态模型上有新进展，或换用 mmWave 雷达（如 MR60BHA2）等专用传感器做生命体征对照。

---

## 10. 文件结构与迭代路线

```
.
├── README.md                       # 本文档（总览 / 使用 / 架构 / 路线）
├── NODE_CONFIG_README.md           # 配置窗口快速说明
├── RuView-分析与本地搭建指南.md     # 完整实战记录（附录 E 含烧录/校准细节）
├── .gitignore                      # 排除 token / 密码 / NVS / .venv / log
├── .ruview-api-token.example       # API token 样例（复制为 .ruview-api-token）
├── .wifi-pass.example              # Wi-Fi 密码样例
├── node-config-server.py           # 本地配置后端 (:3010)
├── node-config-server.log          # 后端日志（运行时生成，已 gitignore）
├── nvs_config_final.csv.example    # node1 NVS 样例（复制到真实 .csv 后填密码）
├── nvs_node2.csv.example           # node2 NVS 样例
├── nvs_config_final.csv / .bin     # node1 NVS（含真实密码，已 gitignore）
├── nvs_node2.csv / .bin            # node2 NVS（含真实密码，已 gitignore）
├── nvs_node*_new.csv / .bin        # 配置窗口生成的新 NVS（已 gitignore）
├── firmware/                       # 固件包 + provision.py / config_push.py
└── ruview-custom/ui/               # Observatory 定制（已部署到容器 /app/ui/）
    ├── observatory.html            #   新增 Nodes tab + 引入脚本
    └── observatory/
        ├── js/node-config.js       #   Nodes 标签页逻辑
        └── css/node-config.css     #   样式
```

### 迭代路线（Roadmap）

- [ ] **修 node1 时钟同步**：接数据口，尝试补烧 `tdm_slot=0`/`tdm_nodes=2`，验证 offset 是否收敛；若不收敛则重烧固件并抓串口日志定位
- [ ] **相位/IQ 链路**：查固件是否可将 Raw I/Q（0xC5110001，STBC 192 entries）送服务端，解锁 BPM/RPM
- [ ] **第三节点**：加 node3（`tdm_slot=2`）做三点融合，提升多人定位稳定性
- [ ] **远程配置**：换支持 8032 `/config` 的新固件，烧入 OTA PSK，实现 WiFi 远程下发（带失败回滚）
- [ ] **配置窗口增强**：一键校准确认、校准进度可视化、历史会话查看
- [ ] **启动脚本**：`start.sh` 一键拉起容器 + 后端 + 部署 UI，容器重建后免手动 `docker cp`

---

## 附录：RuView 容器首次启动命令

```bash
docker run -d --name ruview \
  -p 127.0.0.1:3000:3000 -p 127.0.0.1:3001:3001 \
  -p 5005:5005/udp \
  -e CSI_SOURCE=esp32 \
  -e RUVIEW_UDP_INSECURE_LAN=1 \
  -e RUVIEW_ALLOW_UNAUTHENTICATED=1 \
  ruvnet/wifi-densepose:latest
```

> HTTP/WS 只映射到宿主机 `127.0.0.1`；UDP 5005 发布到所有接口供板子发送。Token 见 `.ruview-api-token`（权限 600）。

---

## 附录：容器重建后恢复定制 UI

```bash
cd /Users/hoga/Documents/WIFI-behavior-analyse
docker cp ruview-custom/ui/observatory.html ruview:/app/ui/observatory.html
docker cp ruview-custom/ui/observatory/js/node-config.js ruview:/app/ui/observatory/js/node-config.js
docker cp ruview-custom/ui/observatory/css/node-config.css ruview:/app/ui/observatory/css/node-config.css
```
