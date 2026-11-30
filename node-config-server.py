#!/usr/bin/env python3
"""Local node-config helper for the RuView Observatory settings dialog.

Listens on 127.0.0.1:3010 only. Provides:
  GET  /api/config            -> local NVS config for both nodes (password masked)
  GET  /api/status            -> RuView server state + live node status, merged
  POST /api/nvs/preview       -> preview NVS CSV for a node without writing files
  POST /api/nvs/generate      -> generate nvs_node<N>.bin, return flash command
  GET  /api/sop               -> power-off / power-on SOP
  GET  /api/services/status   -> docker + backend service state
  POST /api/services/control  -> start / stop / pause / unpause ruview (whitelisted)

It never executes esptool. Flashing must be done by the user with the board
in download mode. CORS is restricted to the Observatory origin.
"""
import csv
import io
import json
import subprocess
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PY = ROOT / '.venv' / 'bin' / 'python'
TOKEN_FILE = ROOT / '.ruview-api-token'
RUVIEW = 'http://127.0.0.1:3000'
NVS_SIZE = '0x6000'
NVS_ADDR = '0x9000'
PORT = 3010
ALLOWED_ORIGINS = ('http://localhost:3000', 'http://127.0.0.1:3000')
CONTAINER = 'ruview'
# Whitelisted service actions — never accept arbitrary shell from the browser.
SERVICE_ACTIONS = {
    'start':   ['docker', 'start', CONTAINER],
    'stop':    ['docker', 'stop', CONTAINER],
    'pause':   ['docker', 'pause', CONTAINER],
    'unpause': ['docker', 'unpause', CONTAINER],
}

CSV_FILES = {1: ROOT / 'nvs_config_final.csv', 2: ROOT / 'nvs_node2.csv'}
CSV_EXAMPLES = {1: ROOT / 'nvs_config_final.csv.example', 2: ROOT / 'nvs_node2.csv.example'}


def nvs_csv_path(nid):
    """Prefer real config; fall back to the tracked example when absent."""
    real = CSV_FILES.get(nid)
    if real and real.exists():
        return real
    return CSV_EXAMPLES.get(nid)


def token():
    try:
        return TOKEN_FILE.read_text().strip()
    except OSError:
        return ''


def api_get(path, auth=True):
    req = urllib.request.Request(RUVIEW + path, method='GET')
    if auth:
        req.add_header('Authorization', 'Bearer ' + token())
    try:
        with urllib.request.urlopen(req, timeout=4) as r:
            return json.loads(r.read().decode() or '{}'), None
    except urllib.error.HTTPError as e:
        return None, 'HTTP %d' % e.code
    except Exception as e:                      # noqa: BLE001
        return None, str(e)


def read_nvs_csv(path):
    out = {}
    try:
        with open(path, newline='', encoding='utf-8') as f:
            for row in csv.reader(f):
                if not row or len(row) < 2:
                    continue
                if row[1] == 'namespace' or row[0] == 'key':
                    continue
                if len(row) >= 4:
                    out[row[0]] = row[3]
    except OSError:
        return None
    if 'password' in out and out['password']:
        out['password'] = '*' * len(out['password'])
    return out


def build_csv(ssid, password, target_ip, node_id, psk=None):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator='\n')
    w.writerow(['key', 'type', 'encoding', 'value'])
    w.writerow(['csi_cfg', 'namespace', '', ''])
    w.writerow(['ssid', 'data', 'string', ssid])
    w.writerow(['password', 'data', 'string', password])
    w.writerow(['target_ip', 'data', 'string', target_ip])
    w.writerow(['node_id', 'data', 'u8', str(node_id)])
    w.writerow(['tdm_slot', 'data', 'u8', str(node_id - 1)])
    w.writerow(['tdm_nodes', 'data', 'u8', '2'])
    if psk:
        w.writerow(['security', 'namespace', '', ''])
        w.writerow(['ota_psk', 'data', 'string', psk])
    return buf.getvalue()


def validate(body):
    errs = []
    ssid = body.get('ssid', '')
    password = body.get('password', '')
    target_ip = body.get('target_ip', '')
    node_id = body.get('node_id')
    psk = body.get('psk', '')
    if not isinstance(ssid, str) or not ssid.strip():
        errs.append('ssid is required')
    if not isinstance(password, str) or not password:
        errs.append('password is required')
    parts = str(target_ip).split('.')
    if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        errs.append('target_ip must be a valid IPv4 address')
    try:
        node_id = int(node_id)
        if not 1 <= node_id <= 255:
            raise ValueError
    except (TypeError, ValueError):
        errs.append('node_id must be an integer 1..255')
    if psk and (len(psk) != 64 or any(c not in '0123456789abcdefABCDEF' for c in psk)):
        errs.append('psk must be 64 hex characters')
    return errs, (ssid.strip(), password, str(target_ip).strip(), node_id, psk.strip())


def services_status():
    def run(args):
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=8)
            return r.stdout.strip() if r.returncode == 0 else ''
        except Exception:                        # noqa: BLE001
            return ''
    inspect = run(['docker', 'inspect', '--format', '{{.State.Status}}', CONTAINER])
    ports = run(['docker', 'ps', '--filter', 'name=' + CONTAINER,
                 '--format', '{{.Status}}'])
    return {
        'container': inspect or 'not_found',
        'container_display': ports or 'not_found',
        'backend': 'running',
        'actions': list(SERVICE_ACTIONS),
    }


def control_service(action):
    if action not in SERVICE_ACTIONS:
        return None, 'unknown action: %s' % action
    try:
        r = subprocess.run(SERVICE_ACTIONS[action], capture_output=True,
                           text=True, timeout=30)
        if r.returncode != 0:
            return None, (r.stderr or r.stdout or 'command failed').strip()
        return {'action': action, 'output': r.stdout.strip()}, None
    except Exception as e:                        # noqa: BLE001
        return None, str(e)


def status_payload():
    health, h_err = api_get('/health', auth=False)
    latest, l_err = api_get('/api/v1/sensing/latest')
    srv, s_err = api_get('/api/v1/status')
    cal, c_err = api_get('/api/v1/calibration/status')

    nodes = []
    seen = set()
    for n in (latest or {}).get('nodes', []):
        nid = n.get('node_id')
        seen.add(nid)
        sync = n.get('sync') or {}
        nodes.append({
            'node_id': nid,
            'present': True,
            'fps': round(sync.get('csi_fps_ema') or 0, 1),
            'is_leader': sync.get('is_leader'),
            'offset_us': sync.get('offset_us'),
            'stale_ms': sync.get('staleness_ms'),
            'rssi': n.get('rssi_dbm'),
            'local_config': read_nvs_csv(nvs_csv_path(nid)),
        })
    for nid, path in CSV_FILES.items():
        if nid not in seen:
            nodes.append({
                'node_id': nid, 'present': False,
                'local_config': read_nvs_csv(nvs_csv_path(nid)),
            })
    nodes.sort(key=lambda n: n['node_id'])

    udp = ((health or {}).get('processing') or {}).get('udp') or {}
    return {
        'server': {
            'reachable': health is not None,
            'error': h_err or l_err or s_err or c_err,
            'state': (health or {}).get('processing', {}).get('state'),
            'source': (health or {}).get('source'),
            'datagrams': udp.get('datagrams'),
            'dropped': udp.get('dropped_by_allowlist'),
            'last_datagram_age_ms': udp.get('last_datagram_age_ms'),
            'source_state': (srv or {}).get('source_state'),
            'phase_fusion': ((srv or {}).get('trust') or {}).get('phase_fusion'),
            'estimated_persons': (latest or {}).get('estimated_persons'),
            'calibration_status': (cal or {}).get('status'),
            'calibration_nodes': (cal or {}).get('observed_source_node_ids'),
        },
        'nodes': nodes,
    }


SOP = {
    'shutdown': [
        '停 RuView 服务：docker stop ruview（先停再断电，避免录制/校准数据写坏）',
        '确认无进行中的校准：GET /api/v1/calibration/status 的 active 应为 false；若为 true 先 POST /calibration/cancel',
        '电脑关机前记住：服务端停了以后板子仍会发 UDP，但没人接收，不会损坏板子',
    ],
    'board_power_off': [
        '板子可直接拔 USB/电源，NVS 已固化，不会丢配置',
        '但断电会让 CSI 序列号归零；若当时有校准会话，下次会话会 sequence_fault，必须先 cancel 旧会话',
        '两块板不要只断其中一块后继续校准——另一块会变成唯一节点，融合结果不同',
    ],
    'next_use': [
        '电脑开机 → docker start ruview → 等约 10 秒',
        '板子通电 → 等 5~10 秒连上 WiFi，确认指示灯稳定',
        '在本窗口点「刷新状态」，确认两块板 present=true、offset_us 接近 0（|offset| < 100000）',
        '若 node 1 的 offset_us 异常（几十万以上），需重新插 USB 数据线复位/重烧，它的 ESP-NOW 时钟同步可能没恢复',
        '需要从零校准时：先空房 10 分钟采基线，再单人静坐录制，顺序不能反',
    ],
    'wifi_change': [
        '当前固件 v0.8.8 没有远程配置端点（8032 返回 404），改 WiFi 只能 USB 重烧 NVS',
        '在下方填新 SSID/密码，点「生成 NVS」，把生成的 bin 烧到板子 0x9000',
        '两块板必须烧同一个 SSID/密码/target_ip，只有 node_id 和 tdm_slot 不同',
        '电脑要切到同一 SSID，否则 UDP 发不到本机 192.168.1.98',
    ],
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _cors(self):
        origin = self.headers.get('Origin', '')
        if origin in ALLOWED_ORIGINS:
            self.send_header('Access-Control-Allow-Origin', origin)
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Cache-Control', 'no-store')

    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path == '/api/config':
            self._send(200, {'nodes': {
                str(n): read_nvs_csv(nvs_csv_path(n)) for n in CSV_FILES
            }})
        elif self.path == '/api/status':
            self._send(200, status_payload())
        elif self.path == '/api/sop':
            self._send(200, SOP)
        elif self.path == '/api/services/status':
            self._send(200, services_status())
        else:
            self._send(404, {'error': 'not found'})

    def do_POST(self):
        if self.path not in ('/api/nvs/preview', '/api/nvs/generate',
                             '/api/services/control'):
            self._send(404, {'error': 'not found'})
            return
        try:
            length = int(self.headers.get('Content-Length', 0))
            body = json.loads(self.rfile.read(length) or b'{}')
        except (ValueError, TypeError):
            self._send(400, {'error': 'invalid JSON body'})
            return
        if self.path == '/api/services/control':
            result, err = control_service(body.get('action', ''))
            if err:
                self._send(400, {'error': err})
            else:
                self._send(200, result)
            return
        errs, (ssid, password, ip, nid, psk) = validate(body)
        if errs:
            self._send(400, {'error': '; '.join(errs)})
            return
        csv_text = build_csv(ssid, password, ip, nid, psk)
        preview = csv_text.replace(password, '*' * len(password))
        if self.path == '/api/nvs/preview':
            self._send(200, {'csv': preview, 'node_id': nid})
            return

        csv_path = ROOT / ('nvs_node%s_new.csv' % nid)
        bin_path = ROOT / ('nvs_node%s_new.bin' % nid)
        try:
            csv_path.write_text(csv_text, encoding='utf-8')
            subprocess.run(
                [str(VENV_PY), '-m', 'esp_idf_nvs_partition_gen.nvs_partition_gen',
                 'generate', str(csv_path), str(bin_path), NVS_SIZE],
                check=True, capture_output=True, timeout=60,
            )
        except Exception as e:                  # noqa: BLE001
            self._send(500, {'error': 'generate failed: %s' % e})
            return
        port = body.get('port', '/dev/cu.usbserial-A5069RR4')
        command = (
            'esptool --chip esp32s3 --port %s --baud 460800 '
            '--before default_reset --after hard_reset write_flash %s %s'
            % (port, NVS_ADDR, bin_path.name)
        )
        self._send(200, {
            'csv': preview, 'csv_file': csv_path.name, 'bin_file': bin_path.name,
            'command': command, 'node_id': nid,
            'note': 'Power board in download mode, then run the command in the workspace directory.',
        })


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()
