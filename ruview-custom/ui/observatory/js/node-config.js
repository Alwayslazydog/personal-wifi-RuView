/**
 * NodeConfigPanel — hardware / node settings tab for the Observatory dialog.
 * Talks to the local node-config-server on 127.0.0.1:3010.
 */

const BASE = 'http://127.0.0.1:3010';

async function get(path) {
  const r = await fetch(BASE + path, { cache: 'no-store' });
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}

async function post(path, body) {
  const r = await fetch(BASE + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || 'HTTP ' + r.status);
  return data;
}

function esc(v) {
  return String(v == null ? '-' : v).replace(/[&<>"]/g, c => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]
  ));
}

export function mountNodeConfig() {
  const root = document.getElementById('stab-nodes');
  if (!root || root.dataset.mounted) return;
  root.dataset.mounted = '1';

  root.innerHTML = `
    <div class="node-cfg">
      <div class="node-cfg-head">
        <span class="node-cfg-title">Node Status</span>
        <button class="settings-btn node-refresh" id="nc-refresh">Refresh</button>
      </div>
      <div id="nc-server" class="nc-server">Loading...</div>
      <div id="nc-nodes"></div>

      <div class="node-cfg-head" style="margin-top:16px">
        <span class="node-cfg-title">Service Control</span>
        <span id="nc-service-state" class="nc-badge bad">checking...</span>
      </div>
      <div id="nc-service-display" class="nc-server"></div>
      <div class="nc-actions">
        <button class="settings-btn" data-svc="start">Start</button>
        <button class="settings-btn" data-svc="pause">Pause</button>
        <button class="settings-btn" data-svc="unpause">Resume</button>
        <button class="settings-btn" data-svc="stop">Stop</button>
      </div>
      <div id="nc-service-msg" class="nc-hint"></div>

      <div class="node-cfg-head" style="margin-top:16px">
        <span class="node-cfg-title">WiFi / NVS Provisioning</span>
      </div>
      <div class="nc-hint">v0.8.8 firmware has no remote config endpoint — WiFi changes require USB re-flash of NVS.</div>
      <div class="nc-form">
        <label>Node <select id="nc-node"><option value="1">1</option><option value="2">2</option></select></label>
        <label>SSID <input type="text" id="nc-ssid" placeholder="Air-2.4"></label>
        <label>Password <input type="password" id="nc-pass"></label>
        <label>Target IP <input type="text" id="nc-ip" placeholder="192.168.1.98"></label>
        <label>Serial port <input type="text" id="nc-port" value="/dev/cu.usbserial-A5069RR4"></label>
        <label>OTA PSK <input type="text" id="nc-psk" placeholder="optional 64-hex, enables remote config on newer firmware"></label>
      </div>
      <div class="nc-actions">
        <button class="settings-btn" id="nc-preview">Preview CSV</button>
        <button class="settings-btn" id="nc-generate">Generate NVS .bin</button>
      </div>
      <pre id="nc-output" class="nc-output">Ready.</pre>

      <div class="node-cfg-head" style="margin-top:16px">
        <span class="node-cfg-title">Power On / Off SOP</span>
      </div>
      <div id="nc-sop" class="nc-sop"><div class="nc-hint">Loading...</div></div>
    </div>
  `;

  const $ = id => document.getElementById(id);
  const out = $('nc-output');

  $('nc-refresh').addEventListener('click', () => { refresh(); loadServices(); });

  document.querySelectorAll('[data-svc]').forEach(btn => {
    btn.addEventListener('click', async () => {
      const action = btn.dataset.svc;
      const msg = $('nc-service-msg');
      msg.textContent = 'Executing ' + action + '...';
      try {
        const r = await post('/api/services/control', { action });
        msg.textContent = (r.output || action + ' done').replace(/\n/g, ' ');
        await loadServices();
        await refresh();
      } catch (e) {
        msg.textContent = 'Error: ' + e.message;
      }
    });
  });

  async function loadServices() {
    try {
      const s = await get('/api/services/status');
      const state = s.container;
      const badge = $('nc-service-state');
      badge.textContent = state;
      badge.className = 'nc-badge ' + (state === 'running' ? 'ok' : 'bad');
      $('nc-service-display').innerHTML =
        '<div class="nc-kv"><span>Container</span><b>' + esc(s.container_display) + '</b></div>' +
        '<div class="nc-kv"><span>Config backend</span><b class="ok">' + esc(s.backend) + '</b></div>';
    } catch (e) {
      $('nc-service-state').textContent = 'error';
      $('nc-service-display').textContent = 'Cannot read service status: ' + e.message;
    }
  }

  $('nc-preview').addEventListener('click', async () => {
    try {
      const data = await post('/api/nvs/preview', readForm());
      out.textContent = data.csv;
    } catch (e) { out.textContent = 'Error: ' + e.message; }
  });
  $('nc-generate').addEventListener('click', async () => {
    try {
      const body = readForm();
      body.port = $('nc-port').value.trim();
      const data = await post('/api/nvs/generate', body);
      out.textContent = 'Generated: ' + data.bin_file + '\n\n' + data.command + '\n\n' + data.note;
    } catch (e) { out.textContent = 'Error: ' + e.message; }
  });

  function readForm() {
    return {
      ssid: $('nc-ssid').value.trim(),
      password: $('nc-pass').value,
      target_ip: $('nc-ip').value.trim(),
      node_id: Number($('nc-node').value),
      psk: $('nc-psk').value.trim(),
    };
  }

  async function refresh() {
    $('nc-server').textContent = 'Loading...';
    $('nc-nodes').innerHTML = '';
    try {
      const s = await get('/api/status');
      const sv = s.server;
      $('nc-server').innerHTML = `
        <div class="nc-kv"><span>Server</span><b class="${sv.reachable ? 'ok' : 'bad'}">${sv.reachable ? 'reachable' : 'down'}</b></div>
        <div class="nc-kv"><span>UDP state</span><b>${esc(sv.state)}</b></div>
        <div class="nc-kv"><span>Source</span><b>${esc(sv.source)}</b></div>
        <div class="nc-kv"><span>Datagrams</span><b>${esc(sv.datagrams)}</b></div>
        <div class="nc-kv"><span>Dropped</span><b>${esc(sv.dropped)}</b></div>
        <div class="nc-kv"><span>Last frame</span><b>${esc(sv.last_datagram_age_ms)} ms</b></div>
        <div class="nc-kv"><span>Persons</span><b>${esc(sv.estimated_persons)}</b></div>
        <div class="nc-kv"><span>Phase</span><b>${esc((sv.phase_fusion || {}).mode)}</b></div>
        <div class="nc-kv"><span>Calibration</span><b>${esc(sv.calibration_status)}</b></div>
      `;
      $('nc-nodes').innerHTML = s.nodes.map(n => {
        const c = n.local_config || {};
        const ok = n.present && Math.abs(n.offset_us || 0) < 100000;
        return `
          <div class="nc-node ${ok ? 'ok' : 'bad'}">
            <div class="nc-node-head">Node ${esc(n.node_id)}
              <span class="nc-badge ${n.present ? 'ok' : 'bad'}">${n.present ? 'ONLINE' : 'OFFLINE'}</span>
            </div>
            <div class="nc-kv"><span>FPS</span><b>${esc(n.fps || 0)}</b></div>
            <div class="nc-kv"><span>RSSI</span><b>${esc(n.rssi)} dBm</b></div>
            <div class="nc-kv"><span>Role</span><b>${n.is_leader ? 'leader' : 'follower'}</b></div>
            <div class="nc-kv"><span>Clock offset</span><b class="${Math.abs(n.offset_us || 0) < 100000 ? 'ok' : 'bad'}">${esc(n.offset_us)} us</b></div>
            <div class="nc-kv"><span>Local NVS</span><b>SSID ${esc(c.ssid)} / IP ${esc(c.target_ip)} / node ${esc(c.node_id)}</b></div>
            <div class="nc-kv"><span>OTA PSK</span><b>${c.ota_psk ? 'set' : 'absent (remote config unavailable)'}</b></div>
          </div>
        `;
      }).join('');
    } catch (e) {
      $('nc-server').innerHTML = '<b class="bad">Cannot reach local config server (is node-config-server.py running?)</b> ' + esc(e.message);
    }
  }

  async function loadSop() {
    try {
      const sop = await get('/api/sop');
      const group = (title, items) => `<div class="nc-sop-group"><b>${title}</b><ol>${items.map(i => `<li>${esc(i)}</li>`).join('')}</ol></div>`;
      $('nc-sop').innerHTML =
        group('Shutdown / PC power off', sop.shutdown) +
        group('Board power off', sop.board_power_off) +
        group('Next use', sop.next_use) +
        group('Changing WiFi', sop.wifi_change);
    } catch (e) {
      $('nc-sop').textContent = 'Error: ' + e.message;
    }
  }

  const origToggle = window.__hudToggle;
  refresh();
  loadServices();
  loadSop();
}
