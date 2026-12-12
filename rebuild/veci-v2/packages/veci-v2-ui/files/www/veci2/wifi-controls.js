'use strict';
(() => {
  const panel = el('wifi-extra'), controls = el('wifi-controls'), status = el('wifi-extra-status');
  const access = el('station-acl').elements, security = el('wifi-auth').elements, fixed = el('wifi-fixed').elements;
  let generation = 0;
  function render(data) {
    access.mode.value = data.access || '';
    access.addresses.value = (data.addresses || []).join('\n');
    security.mode.value = data.encryption || '';
    fixed.channel.replaceChildren();
    for (const channel of data.channels || []) fixed.channel.add(new Option(String(channel), String(channel)));
    fixed.channel.selectedIndex = -1;
    const observed = data.client_observation || {};
    const stationList = el('station-list');
    const clients = data.clients;
    const count = observed.iw_count;
    const consistent = Number.isSafeInteger(count) && count >= 0 &&
      count === observed.hostapd_count && Array.isArray(clients) && clients.length === count &&
      clients.every(mac => typeof mac === 'string' && /^[0-9a-f][02468ace](:[0-9a-f]{2}){5}$/i.test(mac) &&
        mac !== '00:00:00:00:00:00') && new Set(clients.map(mac => mac.toLowerCase())).size === count;
    let state = observed.state;
    if ((state === 'observed' && (!consistent || !count)) ||
        (state === 'zero_observed' && (!consistent || count !== 0))) state = 'unavailable';
    switch (state) {
      case 'observed':
        stationList.textContent = clients.join(', ');
        break;
      case 'zero_observed':
        stationList.textContent = '0 klien terdeteksi saat pemeriksaan (iw dan hostapd). ' +
          'Jika perangkat tetap online, periksa BSSID AP yang digunakan.';
        break;
      case 'mismatch':
        stationList.textContent = 'Peringatan: jumlah klien berbeda antara driver dan hostapd. ' +
          'Status asosiasi perlu diperiksa.';
        break;
      default:
        stationList.textContent = 'Status asosiasi belum dapat diverifikasi (iw/hostapd).';
    }
    const snapshot = data.ap_snapshot || {};
    const details = [];
    if (snapshot.interface) details.push('AP: ' + snapshot.interface);
    if (snapshot.bssid) details.push('BSSID: ' + snapshot.bssid);
    if (/^[0-9]+$/.test(snapshot.rx_bytes || '') && /^[0-9]+$/.test(snapshot.tx_bytes || '')) {
      details.push('RX/TX kumulatif: ' + snapshot.rx_bytes + ' / ' + snapshot.tx_bytes + ' byte');
    }
    if (details.length) stationList.textContent += '\n' + details.join(' · ') +
      '\nCounter RX/TX mencakup broadcast; bukan bukti klien aktif atau internet berhasil.';
  }
  async function run(method = 'info', args = {}) {
    const session = sid;
    if (!session) return;
    const gen = ++generation;
    controls.disabled = true;
    status.textContent = 'Memproses…';
    const output = el(method === 'survey' ? 'scan-results' : 'station-list');
    output.textContent = '';
    try {
      async function call(name, params) {
        const data = await rpc('veci.v2.wifi', name, params, session, name === 'survey' ? 16000 : 8500);
        if (!data.ok) throw Error(data.error || 'Permintaan gagal');
        return data;
      }
      const data = await call(method, args);
      if (method === 'setAuth' && sid === session) void globalThis.VeciWifiActivation?.refresh?.();
      if (gen !== generation || sid !== session) return;
      if (method === 'survey') {
        el('scan-results').textContent = data.networks.map(n => (n.ssid || '(tersembunyi)') + ' · ' +
          n.bssid + ' · ' + n.frequency_mhz + ' MHz · ' + (n.signal_dbm ?? '?') + ' dBm').join('\n') || 'Tidak ada jaringan terdeteksi.';
      } else {
        const info = method === 'info' ? data : await call('info', {});
        if (gen !== generation || sid !== session) return;
        render(info);
      }
      status.textContent = method.startsWith('set') ? 'Tersimpan untuk Wi-Fi berikutnya dimulai.' : '';
    } catch (error) {
      if (gen === generation && sid === session) {
        output.textContent = '';
        status.textContent = error.message;
      }
    } finally {
      if (gen === generation && sid === session) controls.disabled = false;
    }
  }
  panel.addEventListener('toggle', () => {
    if (panel.open) run();
    else clearPanel();
  });
  el('stations-refresh').addEventListener('click', () => run());
  el('station-acl').addEventListener('submit', event => {
    event.preventDefault();
    if (window.confirm('Simpan filter klien? Perangkat di luar daftar izin bisa kehilangan akses saat radio dimulai kembali.'))
      run('setAccess', {mode: access.mode.value, addresses: access.addresses.value.trim().replace(/\s+/g, ' ')});
  });
  el('wifi-auth').addEventListener('submit', event => {
    event.preventDefault();
    if (!/^[ -~]{8,63}$/.test(security.key.value)) { status.textContent = 'Gunakan 8–63 karakter ASCII cetak.'; return; }
    if (!window.confirm('Simpan pengamanan baru untuk Wi-Fi utama?')) return;
    const hex = Array.from(new TextEncoder().encode(security.key.value), b => b.toString(16).padStart(2, '0')).join('');
    security.key.value = '';
    run('setAuth', {mode: security.mode.value, key_hex: hex});
  });
  el('wifi-fixed').addEventListener('submit', event => {
    event.preventDefault();
    if (window.confirm('Simpan kanal tetap?')) run('setChannel', {channel: fixed.channel.value});
  });
  el('wifi-scan').addEventListener('click', () => {
    if (window.confirm('Mulai survei pasif? Radio dapat meninggalkan kanal sebentar.')) run('survey');
  });
  function clearPanel() {
    ++generation;
    controls.disabled = true;
    access.addresses.value = security.key.value = '';
    for (const id of ['station-list', 'scan-results', 'wifi-extra-status']) el(id).textContent = '';
  }
  globalThis.VeciWifiControls = {reset() {
    panel.open = false;
    clearPanel();
  }};
})();
