# RuView 节点配置窗口 & 断电 SOP

Observatory 设置弹窗新增了 **Nodes** 标签页（`http://localhost:3000/ui/observatory.html` → ⚙ → Nodes）。

## 组件

| 文件 | 作用 |
|---|---|
| `node-config-server.py` | 本地后端，监听 `127.0.0.1:3010`，提供状态汇总、NVS 生成、SOP |
| `ruview-custom/ui/observatory/js/node-config.js` | 前端 Nodes 标签页逻辑 |
| `ruview-custom/ui/observatory/css/node-config.css` | 样式（沿用 Observatory 配色） |
| `ruview-custom/ui/observatory.html` | 新增 tab 按钮 + 容器 + 引入 |

三个 UI 文件已 `docker cp` 部署到容器 `/app/ui/`。

## 启动配置窗口

```bash
cd /Users/hoga/Documents/WIFI-behavior-analyse
nohup ./.venv/bin/python node-config-server.py > node-config-server.log 2>&1 &
```

停掉：`kill $(lsof -ti:3010)`

> 容器重建后需重新部署三个 UI 文件：
> ```bash
> docker cp ruview-custom/ui/observatory.html ruview:/app/ui/observatory.html
> docker cp ruview-custom/ui/observatory/js/node-config.js ruview:/app/ui/observatory/js/node-config.js
> docker cp ruview-custom/ui/observatory/css/node-config.css ruview:/app/ui/observatory/css/node-config.css
> ```

## Nodes 标签页功能

1. **Server / Node 状态**：从 RuView API 读 UDP 状态 + 每个节点的 fps/RSSI/时钟偏移/角色，并结合本地 NVS CSV 显示 SSID/IP/node_id，综合判断就绪。
2. **WiFi / NVS 配置**：填 SSID/密码/target_ip/node_id → Preview CSV 或 Generate NVS `.bin`；生成的烧录命令可直接复制到终端执行。
   - 注意：当前固件 v0.8.8 **没有远程配置端点**（8032 返回 404），改 WiFi 只能 USB 重烧 NVS。
   - 可选填 OTA PSK（64 hex）：如果以后换成支持远程配置的固件，就能远程下发 WiFi（带失败自动回滚）。
3. **断电/上电 SOP**：内置在操作界面里。

## 断电 / 上电 SOP

### 关机（电脑断电前）
1. `docker stop ruview` —— 先停服务再断电，避免录制/校准数据写坏。
2. 确认无进行中的校准：`GET /api/v1/calibration/status` 的 `active` 应为 `false`；为 `true` 就 `POST /api/v1/calibration/cancel`。
3. 服务端停了以后板子仍发 UDP，但没人接收，不会损坏板子。

### 板子断电
1. 直接拔 USB/电源即可，NVS 已固化不会丢配置。
2. 但断电会让 CSI 序列号归零；若当时有校准会话，下次会话会 `sequence_fault`，必须先 cancel 旧会话。
3. 两块板不要只断其中一块后继续校准——另一块会变成唯一节点，融合结果不同。

### 下次使用
1. 电脑开机 → `docker start ruview` → 等约 10 秒。
2. 板子通电 → 等 5~10 秒连 WiFi，确认指示灯稳定。
3. 打开 Nodes 标签页点 **Refresh**，确认两块板 `ONLINE`、`offset_us` 接近 0（|offset| < 100000）。
4. 若 node 1 的 `offset_us` 异常（几十万以上），需重新插 USB 数据线复位/重烧——它的 ESP-NOW 时钟同步可能没恢复。
5. 从零校准顺序：先空房 10 分钟采基线 → 再单人静坐录制，顺序不能反。

### 切 WiFi
1. 两块板必须烧同一个 SSID/密码/target_ip，只有 `node_id`（1/2）和 `tdm_slot`（0/1）不同。
2. 用 Nodes 标签页生成 NVS `.bin`，把板子进入下载模式后按生成的命令烧到 `0x9000`。
3. 电脑要切到同一 SSID，否则 UDP 发不到本机（`192.168.1.98`）。
