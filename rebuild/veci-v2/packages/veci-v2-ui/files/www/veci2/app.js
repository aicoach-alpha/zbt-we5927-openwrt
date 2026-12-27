'use strict';
/* VeCI v2 engineering UI — no credentials persisted and no implicit writes. */
const ROOT_SID = '00000000000000000000000000000000';
let sid = '';
let verifiedPackage = '';
const el = id => document.getElementById(id);

async function rpc(object, method, args = {}, session = sid, durationMs = 8500) {
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(), durationMs);
  try {
    const response = await fetch('/ubus', {
      method: 'POST', cache: 'no-store', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        jsonrpc: '2.0', id: 1, method: 'call',
        params: [session, object, method, args]
      }), signal: timeout.signal
    });
    if (!response.ok) throw Error('Router API HTTP ' + response.status);
    const payload = await response.json();
    if (!Array.isArray(payload.result) || payload.result[0] !== 0)
      throw Error('Router API denied or unavailable');
    return payload.result[1] || {};
  } finally {
    clearTimeout(timer);
  }
}
function notify(message) { el('message').textContent = message || ''; }
function metric(name, value, kind = '') {
  const card = document.createElement('article');
  card.className = 'metric';
  const title = document.createElement('h3');
  title.textContent = name;
  const text = document.createElement('strong');
  text.className = kind;
  text.textContent = value;
  card.append(title, text);
  return card;
}
function binaryStatus(value, trueLabel = 'Aktif', falseLabel = 'Tidak aktif') {
  if (value === true) return [trueLabel, 'good'];
  if (value === false) return [falseLabel, 'bad'];
  return ['Belum diverifikasi', 'warn'];
}
async function firmwareError(response) {
  const fallback = 'Permintaan firmware gagal (HTTP ' + response.status + ').';
  let code;
  try { code = (await response.json()).error; } catch { return fallback; }
  switch (code) {
    case 'incompatible_image': return 'Board, target, atau partisi flash tidak cocok dengan image.';
    case 'trust_anchor_failed': return 'Kunci tepercaya router tidak tersedia atau berbeda dari kunci rilis.';
    case 'signature_failed': return 'Signature firmware tidak dapat diverifikasi. Periksa sumber image.';
    case 'digest_failed': return 'Byte image berbeda dari SHA-256 yang dipilih. Periksa file dan manifest.';
    case 'sysupgrade_test_failed': return 'Router menolak image saat uji sysupgrade -T.';
    case 'verification_expired_or_replaced': return 'Tiket sudah kedaluwarsa atau diganti. Verifikasi ulang firmware.';
    case 'verification_busy': return 'Router sedang memproses firmware. Tunggu hingga proses selesai.';
    case 'upload_timeout': return 'Transfer image melewati batas waktu. Pilih kembali file untuk mengulang verifikasi.';
    case 'insufficient_tmp_space': return 'Ruang sementara router tidak cukup untuk memeriksa image.';
    case 'release_download_failed': return 'Router gagal mengunduh aset rilis GitHub. Periksa koneksi router.';
    default: return fallback;
  }
}
// Reserve the board's required 1 MiB overlay inside the firmware partition.
const maxFirmwareBytes = 7995392 - 1048576;
const firmwareForm = el('firmware-check');
let installCandidate = null;
const installButton = el('firmware-install');
function clearInstallCandidate() {
  installCandidate = null;
  installButton.hidden = true;
}
function offerInstall(receipt, payload, ota) {
  clearInstallCandidate();
  if (typeof receipt.install_allowed !== 'boolean' || Object.hasOwn(receipt, 'error'))
    throw Error('Respons verifikasi firmware tidak konsisten.');
  if (receipt.install_allowed !== true) return;
  if (typeof receipt.ticket !== 'string' || !/^[0-9a-f]{64}$/.test(receipt.ticket))
    throw Error('Router tidak memberikan tiket instalasi yang valid.');
  installCandidate = {digest: receipt.sha256, ticket: receipt.ticket, payload, ota};
  installButton.hidden = false;
}
installButton.addEventListener('click', async () => {
  const candidate = installCandidate;
  if (!candidate || !window.confirm('Pasang firmware SHA-256 ' + candidate.digest +
      ' dengan mempertahankan konfigurasi? Router akan reboot dan koneksi terputus.')) return;
  const session = sid;
  clearInstallCandidate();
  const status = el('firmware-install-result');
  status.textContent = 'Memeriksa ulang file dan mengirim permintaan instalasi…';
  try {
    const response = await fetch('/cgi-bin/veci2-verify?' + (candidate.ota ? 'stable-apply' : 'apply'), {
      method: 'POST', credentials: 'omit', redirect: 'error', cache: 'no-store',
      body: new Blob([session, candidate.digest, candidate.ticket, candidate.payload], {type:'application/octet-stream'})
    });
    if (sid !== session) return;
    if (response.status !== 202) throw Error(await firmwareError(response));
    const result = await response.json();
    if (result.accepted !== true || result.sha256 !== candidate.digest) throw Error('Respons instalasi tidak cocok.');
    if (sid === session) status.textContent = 'Permintaan diterima. Periksa versi firmware setelah router kembali online.';
  } catch (error) {
    if (sid === session) status.textContent = 'Status instalasi belum terkonfirmasi. Periksa router sebelum mencoba lagi. ' + error.message;
  }
});

let firmwareCheckGeneration = 0;
function resetFirmwareResult() {
  clearInstallCandidate();
  const generation = ++firmwareCheckGeneration;
  verifyRelease.disabled = false;
  firmwareForm.querySelector('output').textContent = '';
  if (stableRelease)
    el('firmware-channel-result').textContent = describeFirmwareChannel(stableRelease);
  return generation;
}
firmwareForm.addEventListener('input', resetFirmwareResult);
firmwareForm.addEventListener('submit', async event => {
  event.preventDefault();
  const generation = resetFirmwareResult();
  const session = sid;
  const file = firmwareForm.elements.image.files[0];
  const expected = firmwareForm.elements.digest.value.trim().toLowerCase();
  const output = firmwareForm.querySelector('output');
  try {
    if (!file || !file.size || file.size > maxFirmwareBytes)
      throw Error('Ukuran file harus antara 1 dan 6.946.816 byte.');
    if (!/^[0-9a-f]{64}$/.test(expected)) throw Error('Periksa SHA-256 dari manifest.');
    if (!globalThis.crypto?.subtle) throw Error('Gunakan halaman HTTPS untuk menghitung SHA-256.');
    output.textContent = 'Menghitung SHA-256 pada perangkat ini…';
    const bytes = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
    const actual = Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, '0')).join('');
    if (actual !== expected) throw Error('SHA-256 file berbeda dari manifest.');
    if (generation !== firmwareCheckGeneration || sid !== session) return;
    output.textContent = 'Mengunggah file untuk pemeriksaan signature dan kompatibilitas di router…';
    const response = await fetch('/cgi-bin/veci2-verify', {
      method: 'POST', credentials: 'omit', redirect: 'error', cache: 'no-store',
      body: new Blob([session, expected, file], {type: 'application/octet-stream'})
    });
    if (!response.ok) throw Error(await firmwareError(response));
    const receipt = await response.json();
    if (receipt.verified !== true || receipt.sha256 !== expected)
      throw Error('Hasil pemeriksaan router tidak cocok dengan file.');
    if (generation !== firmwareCheckGeneration || sid !== session) return;
    offerInstall(receipt, file, false);
    output.textContent = 'Signature dan kompatibilitas file terverifikasi di router. File sementara telah diproses tanpa instalasi.';
  } catch (error) {
    if (generation === firmwareCheckGeneration && sid === session) output.textContent = error.message;
  }
});

const releaseAsset = /^https:\/\/github\.com\/aicoach-alpha\/zbt-we5927-openwrt\/releases\/download\/([A-Za-z0-9_-][A-Za-z0-9._-]{0,127})\/([A-Za-z0-9_-][A-Za-z0-9._-]{0,127})$/;
let stableRelease = null;
const verifyRelease = el('firmware-channel-verify');
function describeFirmwareChannel(manifest) {
  if (manifest?.schema !== 1 || manifest.channel !== 'stable' ||
      manifest.target !== 'ramips/mt76x8' || manifest.board !== 'zbtlink,zbt-we5927' ||
      !Array.isArray(manifest.supported_devices) ||
      !manifest.supported_devices.includes(manifest.board))
    throw Error('Manifest tidak cocok dengan profil WE5927.');
  if (manifest.available === false) return 'Belum ada firmware yang diterbitkan di kanal stabil.';
  if (manifest.available !== true || !Number.isInteger(manifest.size) ||
      manifest.size < 1 || manifest.size > maxFirmwareBytes ||
      typeof manifest.sha256 !== 'string' || !/^[a-fA-F0-9]{64}$/.test(manifest.sha256) ||
      typeof manifest.firmware_url !== 'string' ||
      !releaseAsset.exec(manifest.firmware_url))
    throw Error('Metadata rilis tidak lengkap atau tidak valid.');
  return 'Kanal stabil mencantumkan firmware ' + manifest.size + ' byte. SHA-256: ' + manifest.sha256;
}
const channelButton = el('firmware-channel-check');
let channelRequest;
channelButton.addEventListener('click', async () => {
  const output = el('firmware-channel-result');
  const request = new AbortController();
  resetFirmwareResult();
  channelRequest = request;
  stableRelease = null;
  verifyRelease.hidden = true;
  const timer = setTimeout(() => request.abort(), 10000);
  channelButton.disabled = true;
  output.textContent = 'Memeriksa kanal stabil…';
  try {
    const response = await fetch('https://raw.githubusercontent.com/aicoach-alpha/zbt-we5927-openwrt/app-feed/channel-stable.json', {
      credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store',
      redirect: 'error', signal: request.signal
    });
    if (!response.ok) throw Error('Kanal GitHub tidak dapat diakses.');
    const manifest = await response.json();
    const message = describeFirmwareChannel(manifest);
    if (channelRequest === request) {
      output.textContent = message;
      stableRelease = manifest.available ? manifest : null;
      verifyRelease.hidden = !stableRelease;
    }
  } catch (error) {
    if (channelRequest === request)
      output.textContent = 'Pemeriksaan kanal gagal. ' + error.message;
  } finally {
    clearTimeout(timer);
    if (channelRequest === request) {
      channelRequest = null;
      channelButton.disabled = false;
    }
  }
});

verifyRelease.addEventListener('click', async () => {
  const manifest = stableRelease;
  if (!manifest || verifyRelease.disabled) return;
  const [, tag, asset] = releaseAsset.exec(manifest.firmware_url);
  const digest = manifest.sha256.toLowerCase();
  const output = el('firmware-channel-result');
  const generation = resetFirmwareResult();
  const session = sid;
  verifyRelease.disabled = true;
  output.textContent = 'Router sedang mengunduh dan memeriksa firmware…';
  try {
    const response = await fetch('/cgi-bin/veci2-verify?stable', {
      method: 'POST', credentials: 'omit', redirect: 'error', cache: 'no-store',
      body: new Blob([session, digest, manifest.size + '\n' + tag + '\n' + asset + '\n'], {type: 'application/octet-stream'})
    });
    if (!response.ok) throw Error(await firmwareError(response));
    const receipt = await response.json();
    if (receipt.verified !== true || receipt.sha256 !== digest) throw Error('SHA-256 hasil verifikasi berbeda.');
    if (generation !== firmwareCheckGeneration || sid !== session) return;
    offerInstall(receipt, [manifest.size, tag, asset, ''].join('\n'), true);
    output.textContent = 'Firmware kanal stabil terverifikasi di router. Instalasi belum dimulai.';
  } catch (error) {
    if (generation === firmwareCheckGeneration && sid === session) output.textContent = error.message;
  } finally {
    if (generation === firmwareCheckGeneration) verifyRelease.disabled = false;
  }
});

function closeMobileNav() {
  document.body.classList.remove('veci-nav-open');
  const toggle = el('mobile-nav-toggle');
  if (toggle) toggle.setAttribute('aria-expanded', 'false');
}
function updateShellStatus(id, label, tone = '') {
  const node = el(id);
  if (!node) return;
  node.textContent = label;
  node.className = tone ? 'state-' + tone : '';
}
function updateShortcutSelection(activePage) {
  for (const button of document.querySelectorAll('.nav-shortcut')) {
    const current = activePage === button.dataset.targetPage &&
      document.querySelector('#' + activePage + ' .subnav .subtab.active')?.dataset.group ===
        button.dataset.targetGroup;
    button.classList.toggle('active', current);
    if (current) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  }
}
function navigateShortcut(button) {
  if (!sid) return;
  const target = button.dataset.targetPage;
  const group = button.dataset.targetGroup;
  if (!['overview', 'network', 'sms', 'settings'].includes(target)) return;
  const exists = document.querySelector('#' + target + ' .subnav .subtab[data-group="' + group + '"]');
  if (!exists) return;
  showPage(target);
  setSubgroup(target, group);
  if (target === 'overview' && group === 'health') void refreshHealth();
  if (target === 'overview' && group === 'dashboard') void sampleTraffic();
  if (target === 'network' && group === 'sim') {
    void refreshLtePolicy();
    void refreshLtePathStatus();
  }
  closeMobileNav();
  window.scrollTo?.({top: 0, behavior: 'instant'});
}
function showWorkspace() {
  document.body.classList.add('veci-authenticated');
  globalThis.VeciSmsCenter.activate();
  el('login').hidden = true;
  el('workspace').hidden = false;
  el('logout').hidden = false;
}
function showLogin() {
  closeMobileNav();
  document.body.classList.remove('veci-authenticated');
  updateShellStatus('shell-lte-status', 'Belum diverifikasi');
  updateShellStatus('shell-wifi-status', 'Belum diperiksa');
  updateShellStatus('shell-router-status', 'Belum diperiksa');
  el('lte-apn').value = '';
  el('lte-apn').disabled = true;
  el('lte-apn-save').disabled = true;
  el('lte-connection-enable').disabled = true;
  el('lte-reconnect').disabled = true;
  el('lte-connection-status').textContent = '';
  el('lte-action-result').textContent = '';
  el('firmware-install-result').textContent = '';
  stableRelease = null;
  verifyRelease.hidden = true;
  ltePolicyRequest++;
  lteSaving = false;
  el('lte-policy-change').disabled = true;
  el('lte-policy-status').textContent = '';
  el('wifi-channel-auto').disabled = true;
  el('wifi-name').value = '';
  el('wifi-name').disabled = true;
  el('wifi-name-save').disabled = true;
  visibilityRequest++;
  configuredVisible = null;
  savingVisibility = false;
  el('wifi-visibility-change').disabled = true;
  el('wifi-visibility-status').textContent = '';
  channelRequest?.abort();
  channelRequest = null;
  channelButton.disabled = false;
  el('firmware-channel-result').textContent = '';
  resetFirmwareResult();
  firmwareForm.reset();
  const archiveInput = el('backup-restore-file');
  archiveInput.value = '';
  archiveInput.onchange?.();
  el('backup-message').textContent = '';
  globalThis.VeciInterfaces?.reset();
  globalThis.VeciRoutes?.reset();
  globalThis.VeciAccess?.reset();
  globalThis.VeciRa?.reset?.();
  globalThis.VeciWifiControls?.reset?.();
  ++wifiActivationGeneration;
  wifiActivationBusy = false;
  el('wifi-activate-ap').disabled = true;
  el('wifi-activate-status').textContent = 'Login diperlukan.';
  globalThis.VeciCron?.reset?.();
  globalThis.VeciWatchdog?.reset?.();
  globalThis.VeciGuestCheck?.reset?.();
  globalThis.VeciMonitor?.reset?.();
  globalThis.VeciAddonProfiles?.reset?.();
  globalThis.VeciUpdatePolicy?.reset?.();
  globalThis.VeciSimLock?.reset?.();
  trafficLast=null; trafficSeries=[]; trafficBusy=false;
  healthSeries = []; healthBusy = false;
  el('health-grid').replaceChildren();
  el('health-banner').className = 'health-banner';
  el('health-banner').textContent = 'Belum ada pemeriksaan kesehatan.';
  el('health-note').textContent = 'Belum ada data.';
  globalThis.VeciSmsCenter.logout();
  globalThis.VeciDnsSettings?.logout?.();
  globalThis.VeciOwnerControls?.logout?.();
  globalThis.VeciServices?.reset?.();
  sid = '';
  verifiedPackage = '';
  el('logout').hidden = true;
  el('login').hidden = false;
  el('workspace').hidden = true;
  el('password').value = '';
}
function setSubgroup(scope, group) {
  if (scope === 'settings' && group !== 'system') globalThis.VeciWatchdog?.reset?.();
  const page = el(scope);
  if (!page) return;
  for (const button of (page.querySelectorAll?.('.subnav .subtab') || [])) {
    const selected = button.dataset.group === group;
    button.classList.toggle('active', selected);
    button.setAttribute('aria-pressed', selected ? 'true' : 'false');
  }
  for (const panel of (page.querySelectorAll?.(':scope > article[data-group]') || []))
    panel.hidden = panel.dataset.group !== group;
  if (!page.hidden) updateShortcutSelection(scope);
}
function showPage(id) {
  if (id !== 'settings') globalThis.VeciWatchdog?.reset?.();
  for (const page of document.querySelectorAll('.page'))
    page.hidden = page.id !== id;
  for (const tab of document.querySelectorAll('.tab')) {
    const selected = tab.dataset.page === id || (id === 'apps' && tab.dataset.page === 'settings');
    tab.classList.toggle('active', selected);
    tab.setAttribute('aria-current', selected ? 'page' : 'false');
  }
  if (id === 'overview') setSubgroup('overview',
    document.querySelector?.('#overview .subtab.active')?.dataset.group || 'dashboard');
  if (id === 'network') setSubgroup('network',
    document.querySelector?.('#network .subtab.active')?.dataset.group || 'overview');
  if (id === 'sms') setSubgroup('sms',
    document.querySelector?.('#sms .subtab.active')?.dataset.group || 'messages');
  if (id === 'settings') setSubgroup('settings',
    document.querySelector?.('#settings .subtab.active')?.dataset.group || 'system');
  const titles = {
    overview: ['Beranda','Status internet, router, Wi-Fi, dan trafik langsung.'],
    network: ['Koneksi','Atur LTE, SIM, Wi-Fi, LAN, dan perangkat dari satu tempat.'],
    sms: ['SMS Center','Baca dan kirim SMS melalui modem, dengan konfirmasi.'],
    settings: ['Pengaturan','Kelola keamanan, DNS, sistem, firmware, dan aplikasi.'],
    apps: ['Pengaturan','Aplikasi tambahan dan paket yang terverifikasi.']
  };
  const [title,summary] = titles[id] || titles.overview;
  el('page-title').textContent = title;
  el('page-summary').textContent = summary;
  updateShortcutSelection(id);
  closeMobileNav();
  if (id === 'overview' && document.querySelector?.('#overview .subtab.active')?.dataset.group === 'health')
    void refreshHealth();
  if (id === 'network') {
    void refreshWifiActivation();
    globalThis.VeciOwnerControls?.refreshNetwork?.();
    refreshNetwork();
    refreshEthernet();
    refreshVisibility();
    refreshLtePolicy();
    refreshLtePathStatus();
  }
  if (id === 'sms') refreshSMS();
  if (id === 'settings') { refreshIPv6(); globalThis.VeciDnsSettings?.refresh?.(); globalThis.VeciOwnerControls?.refreshSettings?.(); }
  if (id === 'apps') refreshPackages();
}
function primaryApStatus(data) {
  if (data.wifi_ap_enabled === true) return ['Hostapd aktif, beacon belum diuji', 'warn'];
  if (data.wifi_ap_configured === false) return ['Dinonaktifkan di konfigurasi', ''];
  if (data.wifi_ap_configured !== true || data.wifi_radio_config_up == null)
    return ['Status AP belum terverifikasi', 'warn'];
  return ['AP utama belum aktif', 'bad'];
}
async function refreshOverview() {
  const data = await rpc('veci.v2', 'status');
  const cards = [];
  let state = binaryStatus(data.board_supported, 'Board sesuai', 'Board tidak sesuai');
  cards.push(metric('Identitas board', state[0], state[1]));
  state = binaryStatus(data.openwrt_supported, 'Versi sesuai', 'Versi tidak sesuai');
  cards.push(metric('OpenWrt 25.12.6', state[0], state[1]));
  const lteLink = typeof data.lte_ipv4 === 'boolean' && typeof data.lte_default_route === 'boolean'
    ? data.lte_ipv4 && data.lte_default_route : null;
  state = binaryStatus(lteLink, 'IP dan gateway tersedia', 'Belum lengkap');
  cards.push(metric('LTE RNDIS', state[0], state[1]));
  cards.push(metric('Internet LTE (router)', 'Memeriksa HTTPS...', 'warn'));
  cards.push(metric('Wi-Fi AP', ...primaryApStatus(data)));
  if (data.wifi_ap_missing === true)
    cards.push(metric('Wi-Fi radio/AP mismatch', 'Radio UP, AP hilang', 'bad'));
  cards.push(metric('Proses netifd', String(data.netifd_count || 0) +
    (data.netifd_count === 1 ? ' normal' : ' — perlu audit'),
    data.netifd_count === 1 ? 'good' : 'bad'));
  cards.push(metric('Overlay tersedia',
    Number.isFinite(data.overlay_free_kb) ? data.overlay_free_kb + ' KiB' : 'Unknown'));
  cards.push(metric('RAM tersedia',
    Number.isFinite(data.memory_available_kb) ?
      Math.round(data.memory_available_kb / 1024) + ' MiB' : 'Unknown'));
  el('status-grid').replaceChildren(...cards);
  updateShellStatus('shell-lte-status', lteLink === true ?
    'Jalur modem tersedia · cek HTTPS' : 'Jalur LTE belum siap', lteLink === true ? 'warn' : 'bad');
  updateShellStatus('shell-wifi-status', data.wifi_ap_enabled === true ?
    'AP aktif · klien belum diuji' : data.wifi_ap_configured === false ?
    'AP dinonaktifkan' : 'AP belum terverifikasi',
    data.wifi_ap_enabled === true ? 'good' : data.wifi_ap_configured === false ? '' : 'warn');
  updateShellStatus('shell-router-status', data.netifd_count === 1 ?
    'Netifd normal' : 'Perlu pemeriksaan netifd',
    data.netifd_count === 1 ? 'good' : 'warn');
  el('path-modem').textContent = data.lte_usb_state === 'carrier_up' ? 'USB modem terhubung' :
    data.lte_usb_state === 'modem_missing' ? 'Modem belum terdeteksi' : 'Status modem perlu diperiksa';
  el('path-router').textContent = lteLink === true ? 'IP dan rute tersedia, internet belum diuji' :
    lteLink === false ? 'Belum mendapat IP dan rute lengkap' : 'Status rute belum diketahui';
  el('path-clients').textContent = data.wifi_ap_enabled === true ?
    'Wi-Fi aktif, koneksi klien belum diuji' : 'Wi-Fi dan klien belum terverifikasi';
  void verifyInternetLive();
  void refreshSmsReadiness();
  void sampleTraffic();
}

// SMS readiness is about declared dependencies, NOT successful delivery.
// No modem AT commands, no sending and no private message contents here.
async function refreshSmsReadiness() {
  const session = sid;
  if (!session) return;
  updateShellStatus('shell-sms-status','Memeriksa layanan…','warn');
  try {
    const result = await rpc('veci.v2','smsDiagnostics',{},session,8500);
    if (sid !== session) return;
    if (result.source !== 'live_read_only') throw Error('Untrusted readiness source');
    const available = result.provider_registered === true &&
      result.modem_at_port_present === true && result.config_present === true;
    updateShellStatus('shell-sms-status', available ?
      'Layanan tersedia · kirim/terima belum diuji' :
      'Layanan belum lengkap · perlu diperiksa',
      available ? 'warn' : 'bad');
  } catch (error) {
    if (sid === session) updateShellStatus('shell-sms-status','Status SMS tidak terbaca','warn');
  }
}

// The live Internet probe confirms the exact USB0 HTTPS and DNS path rather
// than treating any modem DHCP lease as evidence of Internet connectivity.
async function verifyInternetLive() {
  const session = sid;
  const badge = el('internet-indicator');
  const detail = el('internet-detail');
  const grid = el('status-grid');
  const card = grid && grid.children ? [...grid.children].find(node =>
    node.querySelector('h3')?.textContent === 'Internet LTE (router)') : null;
  if (!session || !card) return;
  badge.className = 'indicator';
  badge.textContent = 'Memeriksa koneksi...';
  detail.textContent = 'Memeriksa HTTPS dan DNS melalui LTE';
  try {
    const result = await rpc('veci.v2','internetCheck',{},session,18000);
    if (sid !== session) return;
    const verified = result.verified === true && result.https_code === 200 &&
      result.dns_verified === true && result.source === 'usb0_https';
    const publicWithoutDns = result.source === 'usb0_https' &&
      result.reason === 'hostname_dns_or_endpoint_unavailable' &&
      result.public_https_verified === true;
    const modemButNoInternet = result.source === 'usb0_https' &&
      result.reason === 'modem_connected_public_unavailable_check_quota' &&
      result.modem_http_verified === true;
    updateShellStatus('shell-lte-status', verified ? 'Online · HTTPS & DNS PASS' :
      publicWithoutDns ? 'HTTPS aktif · DNS perlu dicek' :
      modemButNoInternet ? 'Modem aktif · internet gagal' :
      'Internet belum terverifikasi',
      verified ? 'good' : 'warn');
    badge.className = verified ? 'indicator good' : 'indicator';
    badge.textContent = verified ? 'Internet LTE aktif' :
      modemButNoInternet ? 'Modem aktif, internet publik gagal' :
      publicWithoutDns ? 'HTTPS langsung aktif, DNS perlu diperiksa' :
      'Internet belum terverifikasi';
    detail.textContent = verified ? 'HTTPS 200 · DNS berhasil · via USB0' :
      modemButNoInternet ?
        'Modem terhubung tetapi koneksi publik belum berhasil. Periksa kuota/paket data atau gangguan operator sebelum merestart modem.' :
      publicWithoutDns ?
        'HTTPS publik tanpa DNS berhasil. Periksa DNS atau endpoint; jaringan LTE tidak perlu langsung direset.' :
        'Belum ada akses publik HTTPS yang terkonfirmasi. Bukan bukti modem atau kuota rusak.';
    const text = card.querySelector('strong');
    text.className = verified ? 'good' : 'warn';
    text.textContent = verified ? 'HTTPS & DNS berhasil' :
      modemButNoInternet ? 'Modem aktif, internet belum tersedia' :
      publicWithoutDns ? 'HTTPS langsung berhasil' : 'Belum terverifikasi';
  } catch (error) {
    if (sid !== session) return;
    updateShellStatus('shell-lte-status', 'Pemeriksaan LTE gagal', 'warn');
    badge.textContent = 'Belum terverifikasi';
    detail.textContent = 'Pemeriksaan gagal: ' + String(error.message || 'Unknown');
    const text = card.querySelector('strong');
    text.className = 'warn';
    text.textContent = 'Pemeriksaan tidak berhasil';
  }
}

// Lightweight real-time kernel counter visualization; strictly NO fake samples.
let trafficLast = null;
let trafficSeries = [];
let trafficBusy = false;
function drawTraffic() {
  const canvas = el('traffic-chart');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const width = canvas.width, height = canvas.height;
  ctx.clearRect(0,0,width,height);
  const left=57, right=20, top=18, bottom=31;
  const plotW=width-left-right, plotH=height-top-bottom;
  const high = Math.max(8,...trafficSeries.flatMap(s => [s.down,s.up]));
  ctx.font='12px system-ui, sans-serif';
  ctx.textAlign='right';
  for (let n=0;n<=4;n++) {
    const y=top+n*plotH/4;
    ctx.strokeStyle='#e6edf5'; ctx.lineWidth=1;
    ctx.beginPath(); ctx.moveTo(left,y); ctx.lineTo(width-right,y); ctx.stroke();
    ctx.fillStyle='#7891a6'; ctx.fillText((high*(4-n)/4).toFixed(0),left-10,y+4);
  }
  ctx.textAlign='left';ctx.fillText('KiB/s',7,12);
  if (trafficSeries.length < 2) {
    ctx.fillStyle='#7b90a4';ctx.font='14px system-ui, sans-serif';
    ctx.textAlign='center';ctx.fillText('Mengumpulkan sampel trafik jaringan...',width/2,height/2);
    return;
  }
  const draw=(key,color) => {
    ctx.beginPath();ctx.lineWidth=3;ctx.lineJoin='round';
    ctx.strokeStyle=color;
    trafficSeries.forEach((point,i) => {
      const x=left+plotW*i/Math.max(trafficSeries.length-1,1);
      const y=top+plotH-(point[key]/high)*plotH;
      if (i===0)ctx.moveTo(x,y); else ctx.lineTo(x,y);
    });
    ctx.stroke();
  };
  draw('down','#2785ca');draw('up','#26b99d');
}
async function sampleTraffic() {
  if (!sid || trafficBusy || el('overview').hidden ||
      typeof el('traffic-chart')?.getContext !== 'function') return;
  trafficBusy=true;
  const session=sid;
  try {
    const counter=await rpc('veci.v2','traffic',{},session,7500);
    if (session!==sid || counter.source!=='kernel_interface_counters' ||
        counter.interface!=='usb0' ||
        !Number.isSafeInteger(counter.rx_bytes) ||
        !Number.isSafeInteger(counter.tx_bytes)) throw Error('Counter belum tersedia');
    const now=performance.now();
    if (trafficLast && now>trafficLast.when &&
        counter.rx_bytes>=trafficLast.rx && counter.tx_bytes>=trafficLast.tx) {
      const seconds=(now-trafficLast.when)/1000;
      const down=(counter.rx_bytes-trafficLast.rx)/seconds/1024;
      const up=(counter.tx_bytes-trafficLast.tx)/seconds/1024;
      if (Number.isFinite(down) && Number.isFinite(up)) {
        trafficSeries.push({down,up});
        if (trafficSeries.length>45) trafficSeries.shift();
        el('traffic-rx').textContent='Unduh: '+down.toFixed(1)+' KiB/s';
        el('traffic-tx').textContent='Unggah: '+up.toFixed(1)+' KiB/s';
        el('traffic-note').textContent='Sampel nyata dari kernel usb0; bukan estimasi kecepatan maksimum.';
      }
    }
    trafficLast={rx:counter.rx_bytes,tx:counter.tx_bytes,when:now};
    drawTraffic();
  } catch (error) {
    if (session===sid) {
      el('traffic-note').textContent='Statistik belum tersedia: '+String(error.message || 'unknown');
      drawTraffic();
    }
  } finally { trafficBusy=false; }
}


// Source-backed local system health — no simulated telemetry and no automatic repair.
let healthSeries = [];
let healthBusy = false;
function renderHealthChart() {
  const canvas = el('health-chart');
  if (!canvas || typeof canvas.getContext !== 'function') return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const w = canvas.width, h = canvas.height;
  const left = 54, top = 18, right = 20, bottom = 31;
  const pw = w - left - right, ph = h - top - bottom;
  ctx.clearRect(0,0,w,h);
  const high = Math.max(8, ...healthSeries.map(p => p.available));
  ctx.font = '12px system-ui,sans-serif'; ctx.textAlign = 'right';
  for (let t=0; t<=4; t++) {
    const y = top + t*ph/4;
    ctx.strokeStyle='#e9eff5'; ctx.lineWidth=1;
    ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(w-right,y);ctx.stroke();
    ctx.fillStyle='#7790a5';
    ctx.fillText((high*(4-t)/4).toFixed(0),left-9,y+4);
  }
  ctx.textAlign='left';ctx.fillText('MiB',5,13);
  if (healthSeries.length < 2) {
    ctx.fillStyle='#7d91a5';ctx.font='13px system-ui,sans-serif';ctx.textAlign='center';
    ctx.fillText('Menunggu setidaknya dua pembacaan nyata...',w/2,h/2);
    return;
  }
  ctx.lineWidth=3;ctx.strokeStyle='#1181ab';ctx.lineJoin='round';
  ctx.beginPath();
  healthSeries.forEach((sample,i)=>{
    const x=left+pw*i/Math.max(1,healthSeries.length-1);
    const y=top+ph-(sample.available/high)*ph;
    if (i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
  });
  ctx.stroke();
}
function describeUptime(seconds) {
  if (!Number.isSafeInteger(seconds) || seconds < 0) return 'Belum diketahui';
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return (days ? days+' hari ' : '') + hours+' jam '+minutes+' menit';
}
async function refreshHealth() {
  if (!sid || healthBusy || el('overview').hidden ||
      document.querySelector?.('#overview .subtab.active')?.dataset.group !== 'health') return;
  healthBusy = true;
  const session = sid;
  const banner = el('health-banner');
  banner.textContent='Membaca kondisi router yang sebenarnya…';
  try {
    const data = await rpc('veci.v2','networkHealth',{},session,8500);
    if (session !== sid) return;
    if (data.source !== 'live_procfs_procd_kernel' || data.schema !== 1)
      throw Error('Sumber status router tidak dapat dikonfirmasi.');
    const ownerOk = data.procd_netifd_owner_confirmed === true;
    const extra = Number.isSafeInteger(data.unmanaged_netifd_count) ?
      data.unmanaged_netifd_count : null;
    const orphan = extra !== null && extra > 0;
    const ownerBlocked = data.procd_netifd_state === 'D';
    banner.className = 'health-banner ' +
      ((orphan || ownerBlocked) ? 'bad' : ownerOk && extra === 0 ? 'good' : 'warn');
    banner.textContent = orphan
      ? 'Peringatan: '+extra+' proses netifd di luar pengelolaan procd. Jangan menjalankan ulang daemon atau mengubah jaringan sembarangan.'
      : ownerBlocked
        ? 'Peringatan: netifd resmi menunggu operasi kernel (status D). Jangan memaksa restart jaringan.'
        : ownerOk && extra === 0
          ? 'Pengelola jaringan resmi terverifikasi. Tidak ada netifd tambahan pada sampel ini.'
          : 'Kepemilikan proses jaringan belum dapat diverifikasi; tidak disimpulkan normal atau gagal.';
    const cards = [
      metric('Netifd resmi',ownerOk ? 'procd PID '+data.procd_netifd_pid : 'Belum terverifikasi',ownerOk?'good':'warn'),
      metric('Kondisi netifd',typeof data.procd_netifd_state === 'string' ?
        data.procd_netifd_state === 'S' ? 'Normal (sleeping)' : 'Status '+data.procd_netifd_state :
        'Tidak diketahui',ownerBlocked?'bad':ownerOk?'good':'warn'),
      metric('Proses netifd tambahan',extra===null?'Belum diketahui':String(extra),
        orphan?'bad':extra===0?'good':'warn'),
      metric('Klien DHCP sistem',Number.isSafeInteger(data.udhcpc_process_count) ?
        String(data.udhcpc_process_count) : 'Belum diketahui'),
      metric('RAM tersedia',Number.isSafeInteger(data.memory_available_kb)?
        (data.memory_available_kb/1024).toFixed(1)+' MiB':'Belum diketahui'),
      metric('Uptime',describeUptime(data.uptime_seconds)),
      metric('Beban CPU (1 menit)',Number.isFinite(data.load1) ?
        data.load1.toFixed(2) : 'Belum diketahui'),
      metric('IP dan route LTE',data.lte_ipv4 === true && data.lte_default_route === true ?
        'Tersedia (bukan bukti internet)' : 'Belum lengkap',
        data.lte_ipv4 === true && data.lte_default_route === true ? 'good' : 'warn')
    ];
    el('health-grid').replaceChildren(...cards);
    if (Number.isFinite(data.memory_available_kb) && data.memory_available_kb >= 0) {
      healthSeries.push({available:data.memory_available_kb/1024});
      if (healthSeries.length>45) healthSeries.shift();
      el('health-note').textContent='RAM dari /proc/meminfo · '+healthSeries.length+
        ' sampel pada sesi ini · pembaruan '+new Date().toLocaleTimeString('id-ID');
    } else {
      el('health-note').textContent='RAM tidak tersedia dari router.';
    }
    renderHealthChart();
  } catch (error) {
    if (sid !== session) return;
    banner.className='health-banner warn';
    banner.textContent='Pemeriksaan gagal, bukan bukti jaringan normal: '+String(error.message || 'Unknown');
  } finally { healthBusy=false; }
}

// A single opt-in activation path. Credential saves never reload radio.
// Source-only until on-router and browser UAT; never promise external beacon.
let wifiActivationBusy = false;
let wifiActivationGeneration = 0;
async function refreshWifiActivation() {
  if (!sid || wifiActivationBusy) return;
  const generation = ++wifiActivationGeneration;
  const current = sid;
  const button = el('wifi-activate-ap');
  const status = el('wifi-activate-status');
  button.disabled = true;
  try {
    const data = await rpc('veci.v2.wifi','activationStatus',{},current,8500);
    if (sid !== current || generation !== wifiActivationGeneration) return;
    if (data.ok !== true) throw Error(data.error || 'Status aktivasi tidak tersedia');
    const phase = typeof data.phase === 'string' ? data.phase : '';
    const eligible = phase === 'idle' && data.eligible === true;
    if (phase === 'prepared_next_reboot') {
      status.textContent = 'WPA2 AP tersimpan untuk boot berikutnya. Reboot MANUAL lewat LAN diperlukan; belum ada bukti AP berfungsi.';
    } else if (phase === 'enabled_unverified') {
      status.textContent = 'Konfigurasi AP aktif. Periksa hostapd, SSID dari HP, DHCP, dan internet; status belum terverifikasi.';
    } else if (phase.startsWith('failed:')) {
      status.textContent = 'Aktivasi gagal: ' + phase.slice(7).replace(/_/g, ' ') +
        '. Konfigurasi dipulihkan; jangan mengulangi tanpa pemeriksaan driver.';
    } else if (['preflight','saving'].includes(phase)) {
      status.textContent = 'Aktivasi masih diperiksa: ' + phase +
        '. Jangan reload radio atau jaringan.';
    } else if (phase !== 'idle') {
      status.textContent = 'Status aktivasi tidak dikenali. Periksa kembali kesiapan AP.';
    } else if (eligible) {
      status.textContent = 'SSID dan WPA2 siap. Menyimpan konfigurasi untuk reboot manual memerlukan konfirmasi.';
    } else {
      status.textContent = 'AP sudah disiapkan atau WPA2 belum siap. Simpan keamanan lalu periksa status; jangan memaksa reload.';
    }
    button.disabled = !eligible;
  } catch (error) {
    if (sid === current && generation === wifiActivationGeneration) status.textContent = 'Status aktivasi gagal dibaca: ' +
      String(error.message || 'unknown') + '. Jangan jalankan ulang otomatis.';
  }
}
globalThis.VeciWifiActivation = {refresh:refreshWifiActivation};
async function requestWifiActivation() {
  if (!sid || wifiActivationBusy) return;
  const button = el('wifi-activate-ap');
  if (button.disabled) return;
  if (!window.confirm(
    'Siapkan WPA2 AP untuk boot berikutnya? Tidak ada network reload, ' +
    'radio restart atau reboot otomatis. ' +
    'Reboot manual terpisah lewat kabel LAN diperlukan sesudahnya.'
  )) return;
  const generation = ++wifiActivationGeneration;
  wifiActivationBusy = true;
  button.disabled = true;
  const current = sid;
  const status = el('wifi-activate-status');
  status.textContent = 'Menyimpan konfigurasi AP untuk reboot manual...';
  try {
    const response = await rpc('veci.v2.wifi','activateAp',
      {confirmation:'PREPARE_WPA2_AP_NEXT_BOOT'},current,10000);
    if (sid !== current || generation !== wifiActivationGeneration) return;
    if (response.ok !== true || response.queued !== true)
      throw Error(response.error || 'Permintaan ditolak');
    status.textContent = 'Permintaan diterima. Tidak ada aktivasi radio otomatis; memeriksa hasil simpan...';
    for (let attempt = 0; attempt < 5; attempt++) {
      await new Promise(resolve => setTimeout(resolve, 1000));
      if (sid !== current || generation !== wifiActivationGeneration) return;
      let outcome;
      try { outcome = await rpc('veci.v2.wifi','activationStatus',{},current,8500); }
      catch (error) {
        if (sid !== current || generation !== wifiActivationGeneration) return;
        status.textContent = 'Koneksi GUI terputus saat aktivasi. Jangan mengulangi perintah; periksa router lewat kabel LAN.';
        return;
      }
      if (sid !== current || generation !== wifiActivationGeneration) return;
      if (outcome.ok !== true) throw Error(outcome.error || 'Status tidak tersedia');
      const phase = String(outcome.phase || 'idle');
      if (phase === 'prepared_next_reboot') {
        status.textContent = 'Konfigurasi AP tersimpan. Reboot MANUAL diperlukan. Setelah itu uji SSID, WPA2, DHCP, DNS dan internet.';
        return;
      }
      if (phase.startsWith('failed:')) {
        status.textContent = 'Aktivasi gagal: ' + phase.slice(7).replace(/_/g, ' ') +
          '. Jangan coba ulang; periksa driver dan koneksi LAN secara manual.';
        return;
      }
      status.textContent = 'Persiapan: ' + phase + ' — tidak ada reload atau reboot otomatis.';
    }
    status.textContent = 'Hasil penyimpanan belum terkonfirmasi. Jangan kirim permintaan kedua.';
  } catch (error) {
    if (sid === current && generation === wifiActivationGeneration) status.textContent = 'Aktivasi tidak terkonfirmasi: ' +
      String(error.message || 'unknown') + '. Periksa status sebelum bertindak lagi.';
  } finally {
    if (generation === wifiActivationGeneration) {
      wifiActivationBusy = false;
      if (sid === current) void refreshWifiActivation();
    }
  }
}

let visibilityRequest = 0;
let configuredVisible = null;
let savingVisibility = false;
async function refreshVisibility(method = 'status', params = {}) {
  if (savingVisibility) return;
  const sequence = ++visibilityRequest;
  const session = sid;
  const button = el('wifi-visibility-change');
  const status = el('wifi-visibility-status');
  const name = el('wifi-name');
  const saveName = el('wifi-name-save');
  const autoChannel = el('wifi-channel-auto');
  autoChannel.disabled = true;
  name.disabled = true;
  saveName.disabled = true;
  button.disabled = true;
  configuredVisible = null;
  savingVisibility = method !== 'status';
  status.textContent = savingVisibility ? 'Menyimpan konfigurasi…' : 'Membaca konfigurasi…';
  try {
    const data = await rpc('veci.v2.wifi', method, params, session);
    if (sequence !== visibilityRequest || sid !== session) return;
    if (!data.ok || typeof data.configured_visible !== 'boolean')
      throw Error(data.error || 'Status tidak tersedia');
    configuredVisible = data.configured_visible;
    status.textContent = (configuredVisible ? 'Konfigurasi: SSID ditampilkan.' : 'Konfigurasi: SSID disembunyikan.') +
      ' Perubahan berlaku saat Wi-Fi berikutnya dimulai. Beacon perlu diperiksa dari perangkat klien.';
    if (/^(?:auto|[1-9]|1[0-4])$/.test(data.configured_channel)) {
      status.textContent += ' Kanal tersimpan: ' + (data.configured_channel === 'auto' ? 'otomatis' : data.configured_channel) + '.';
      autoChannel.disabled = data.configured_channel === 'auto';
    }
    button.textContent = configuredVisible ? 'Sembunyikan SSID' : 'Tampilkan SSID';
    // Prefer JSON-escaped SSID; no optional hexdump binary is needed.
    // Accept legacy hex output from older images for rolling upgrades.
    if (typeof data.ssid === 'string' ||
        (typeof data.ssid_hex === 'string' && /^(?:[0-9a-f]{2}){0,32}$/.test(data.ssid_hex))) {
      try {
        const stored = typeof data.ssid === 'string' ? data.ssid :
          new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(
            Uint8Array.from(data.ssid_hex.match(/../g) || [], byte => parseInt(byte, 16)));
        const bytes = new TextEncoder().encode(stored);
        if (!bytes.length || bytes.length > 32 ||
            bytes.some(byte => byte < 32 || byte === 127)) throw Error();
        name.value = stored;
        name.disabled = false;
        saveName.disabled = false;
      } catch {
        name.value = '';
        status.textContent += ' Nama Wi-Fi tidak valid untuk diedit.';
      }
    }
    button.disabled = false;
  } catch (error) {
    if (sequence === visibilityRequest && sid === session) status.textContent = error.message;
  } finally {
    if (sequence === visibilityRequest) savingVisibility = false;
  }
}
async function refreshLtePathStatus() {
  if (!sid) return;
  const session=sid, output=el('lte-connection-status'), button=el('lte-reconnect');
  button.disabled=true;
  output.textContent='Memeriksa registrasi dan sesi data seluler…';
  try {
    const [router, modem]=await Promise.all([
      rpc('veci.v2','status',{},session,8500),
      rpc('veci.v2.lte','status',{},session,8500)
    ]);
    if (sid!==session) return;
    if (modem.ok===false) throw Error(modem.error||'Status modem tidak tersedia');
    const describe=v=>v===true?'tersedia':v===false?'tidak tersedia':'belum diketahui';
    const packet=modem.packet_status || 'belum terverifikasi';
    const registration=modem.registration_status || 'belum terverifikasi';
    const phase=modem.modem_phase || 'belum terverifikasi';
    const usb=router.lte_usb_state || 'belum terverifikasi';
    output.textContent='RNDIS: '+usb+
      ' · IPv4: '+describe(router.lte_ipv4)+
      ' · Gateway: '+describe(router.lte_default_route)+
      ' · Registrasi: '+registration+
      ' · Sesi paket data: '+packet+
      ' · Modem: '+phase+
      ' · Internet: perlu uji HTTPS terpisah';
    button.disabled=false;
  }catch(error) {
    if(sid===session) output.textContent='Status modem belum terbaca: '+String(error.message||'unknown');
  }
}
let ltePolicyRequest = 0;
let lteSaving = false;
async function refreshLtePolicy(action, apn) {
  if (lteSaving) return;
  const sequence = ++ltePolicyRequest;
  const session = sid;
  const status = el('lte-policy-status');
  const button = el('lte-policy-change');
  button.disabled = true;
  el('lte-apn').disabled = true;
  el('lte-apn-save').disabled = true;
  el('lte-connection-enable').disabled = true;
  lteSaving = Boolean(action);
  status.textContent = action ? 'Menyimpan pilihan…' : 'Membaca pilihan…';
  try {
    const method = action === 'setApn' ? 'setApn' :
      action === 'ENABLE_CONNECTION' ? 'enableConnection' :
      action ? 'setFailover' : 'status';
    const args = method === 'setApn' ? {apn} : action ? {action} : {};
    const data = await rpc('veci.v2.lte', method, args, session);
    if (sequence !== ltePolicyRequest || sid !== session) return;
    if (data.ok !== true || typeof data.auto_failover !== 'boolean')
      throw Error(data.error || 'Pilihan failover tidak tersedia.');
    const configured=data.connection_enabled;
    el('lte-connection-enable').disabled = configured !== false;
    if (data.activation_requested === true)
      el('lte-action-result').textContent='Pengelola LTE mulai diaktifkan. Status paket data dan internet harus dicek ulang.';
    const slot = [1, 2].includes(data.configured_slot) ? 'SIM ' + data.configured_slot : 'belum diketahui';
    status.textContent = 'Slot tersimpan: ' + slot + '. Failover otomatis ' + (data.auto_failover ? 'aktif.' : 'nonaktif.');
    const selector = [1, 2].includes(data.selector_slot) ? 'SIM ' + data.selector_slot : 'belum terbaca';
    status.textContent += ' Posisi selektor: ' + selector + '.';
    button.textContent = data.auto_failover ? 'Nonaktifkan failover' : 'Aktifkan failover';
    button.dataset.action = data.auto_failover ? 'DISABLE_FAILOVER' : 'ENABLE_FAILOVER';
    el('lte-apn').value = data.configured_apn || '';
    el('lte-apn').disabled = false;
    el('lte-apn-save').disabled = false;
    if (method === 'setApn') status.textContent += ' APN tersimpan untuk konfigurasi modem berikutnya.';
    button.disabled = false;
  } catch (error) {
    if (sequence === ltePolicyRequest && sid === session) status.textContent = error.message;
  } finally {
    if (sequence === ltePolicyRequest) lteSaving = false;
  }
}
async function refreshEthernet() {
  const root = el('ethernet-status');
  try {
    const data = await rpc('veci.v2', 'ethernetPorts');
    if (!data.available || !Array.isArray(data.ports)) throw Error();
    root.replaceChildren(...data.ports.map(({port, link}) => {
      const role = port === 4 ? 'WAN' : 'LAN';
      const label = link === 'up' ? 'Link aktif' : link === 'down' ? 'Tanpa link' : 'Belum terbaca';
      return metric(role + ' · port switch ' + port, label, link === 'up' ? 'good' : '');
    }));
  } catch {
    root.textContent = 'Status switch belum terbaca.';
  }
}
const lteMonitorLabels = new Map([
  ['healthy', 'Koneksi terdeteksi'], ['checking', 'Memeriksa koneksi'],
  ['upstream_degraded', 'Gateway merespons, akses luar terganggu'],
  ['icmp_degraded_https_ok', 'HTTPS berhasil, ping gagal'],
  ['dhcp_renew', 'Memperbarui DHCP'], ['recovered_dhcp', 'Pulih setelah pembaruan DHCP'],
  ['dhcp_cooldown', 'Menunggu percobaan DHCP berikutnya'],
  ['interface_recovery', 'Memulihkan interface'], ['recovered_interface', 'Interface pulih'],
  ['interface_cooldown', 'Menunggu percobaan pemulihan interface'],
  ['modem_soft_reconnect', 'Menyambungkan ulang modem'], ['recovered_soft', 'Modem tersambung kembali'],
  ['last_resort_power_cycle', 'Mengulang daya modem'], ['power_cycle_failed', 'Pengulangan daya modem gagal'],
  ['power_cycle_cooldown', 'Menunggu percobaan pemulihan modem'],
  ['opt_in_sim_failover', 'Mencoba SIM cadangan'], ['sim_failover_failed', 'Percobaan SIM cadangan gagal']
]);
async function refreshNetwork() {
  const root = el('network-status');
  root.replaceChildren(metric('Koneksi', 'Memeriksa...', 'warn'));
  try {
    const data = await rpc('veci.v2', 'status');
    const ipv4 = binaryStatus(data.lte_ipv4, 'Alamat tersedia', 'Belum mendapat alamat');
    const gateway = binaryStatus(data.lte_default_route, 'Rute tersedia', 'Belum ada rute default');
    root.replaceChildren(
      metric('LTE / IPv4', ...ipv4),
      metric('LTE / Gateway', ...gateway),
      metric('Observasi terakhir monitor LTE', lteMonitorLabels.get(data.lte_monitor_stage) || 'Belum tersedia'),
      metric('Wi-Fi AP', ...primaryApStatus(data)),
      metric('Kanal AP utama', Number.isInteger(data.wifi_ap_channel)
        ? String(data.wifi_ap_channel) : 'Belum terbaca'),
      metric('Netifd', data.netifd_count === 1 ? 'Satu proses normal' : 'Perlu pemeriksaan',
        data.netifd_count === 1 ? 'good' : 'warn')
    );
  } catch (error) {
    root.replaceChildren(metric('Koneksi', 'Status belum tersedia: ' + error.message, 'warn'));
  }
}
let savedIPv6 = null;
async function refreshIPv6() {
  const toggle = el('ipv6-enabled');
  const save = el('ipv6-save');
  toggle.disabled = true;
  save.disabled = true;
  savedIPv6 = null;
  el('ipv6-status').textContent = 'Memeriksa mode IPv6 router...';
  try {
    const data = await rpc('veci.v2.ipv6', 'status');
    if (data.ok !== true || typeof data.enabled !== 'boolean')
      throw Error(String(data.error || 'mode IPv6 tidak dikenal'));
    savedIPv6 = data.enabled;
    toggle.checked = savedIPv6;
    toggle.disabled = false;
    const live = data.runtime_enabled === true ? 'On' :
      data.runtime_enabled === false ? 'Off' : 'Belum terverifikasi';
    el('ipv6-status').textContent = 'Konfigurasi: ' +
      (savedIPv6 ? 'On' : 'Off') + ' · Mode kernel saat ini: ' + live +
      (data.reboot_required === true ? ' · Reboot diperlukan' : '');
  } catch (error) {
    el('ipv6-status').textContent = 'IPv6 tidak dapat diubah: ' + error.message;
  }
}
async function saveIPv6() {
  const toggle = el('ipv6-enabled');
  const button = el('ipv6-save');
  if (savedIPv6 === null || toggle.disabled || toggle.checked === savedIPv6) return;
  const desired = toggle.checked;
  const confirmation = window.confirm(
    (desired ? 'Aktifkan' : 'Nonaktifkan') +
    ' IPv6? Pilihan hanya disimpan. Tidak ada network reload, dan perubahan baru berlaku setelah reboot router manual.'
  );
  if (!confirmation) {
    toggle.checked = savedIPv6;
    button.disabled = true;
    return;
  }
  button.disabled = true;
  toggle.disabled = true;
  try {
    const result = await rpc('veci.v2.ipv6', 'save', {
      enabled: desired,
      confirm: desired ? 'IPV6_ENABLE' : 'IPV6_DISABLE'
    });
    if (result.ok !== true) throw Error(String(result.error || 'Gagal menyimpan IPv6'));
    await refreshIPv6();
  } catch (error) {
    el('ipv6-status').textContent = 'Pilihan belum disimpan: ' + error.message;
    await refreshIPv6();
  }
}
async function refreshSMS() {
  await globalThis.VeciSmsCenter.refresh();
}
async function refreshPackages() {
  el('package-install').hidden = true;
  verifiedPackage = '';
  const out = el('apk-status');
  out.textContent = 'Memeriksa feed dan penyimpanan...';
  try {
    const status = await rpc('veci.v2.pkg', 'status');
    out.textContent = 'Router: ' + (status.board_ready ? 'sesuai' : 'tidak cocok') +
      ' · Feed: ' + (status.repositories_trusted ? 'terverifikasi' : 'belum terverifikasi') +
      ' · Kapasitas: ' + (status.resources_sufficient ? 'cukup' : 'tidak cukup');
  } catch (error) { out.textContent = 'Package manager belum siap: ' + error.message; }
}
async function onPackagePreflight(event) {
  event.preventDefault();
  verifiedPackage = '';
  el('package-install').hidden = true;
  const name = el('package-name').value.trim();
  const out = el('package-result');
  out.textContent = 'Memvalidasi paket...';
  if (!/^[A-Za-z0-9][A-Za-z0-9+_.-]{0,63}$/.test(name)) {
    out.textContent = 'Format nama paket tidak valid.';
    return;
  }
  try {
    const result = await rpc('veci.v2.pkg', 'preflight', {name});
    if (result.ok !== true) {
      out.textContent = 'Tidak dapat dipasang: ' + String(result.error || 'unknown');
      return;
    }
    verifiedPackage = name;
    out.textContent = 'Prasyarat terpenuhi untuk paket ' + name +
      '. Instalasi dapat memulai ulang layanan; lakukan hanya jika diperlukan.';
    el('package-install').hidden = false;
  } catch (error) { out.textContent = error.message; }
}
async function onPackageInstall() {
  const name = verifiedPackage;
  if (!name) return;
  const accepted = window.confirm('Pasang ' + name +
    '? Instalasi APK dapat mengubah layanan berjalan dan memakai flash. Lanjutkan?');
  if (!accepted) return;
  const button = el('package-install');
  button.disabled = true;
  try {
    const result = await rpc('veci.v2.pkg', 'install',
      {name, confirm: 'INSTALL:' + name});
    if (result.ok !== true) throw Error(String(result.error || 'instalasi gagal'));
    el('package-result').textContent = 'Paket terpasang: ' + name;
    button.hidden = true;
    verifiedPackage = '';
  } catch (error) { el('package-result').textContent = error.message; }
  finally { button.disabled = false; }
}
document.addEventListener('DOMContentLoaded', () => {
  globalThis.VeciOwnerControls?.init?.((object, method, args = {}, ms = 8500) => rpc(object, method, args, sid, ms), () => Boolean(sid));
  globalThis.VeciDnsSettings?.init?.((object, method, args = {}) => rpc(object, method, args, sid), () => Boolean(sid));
  globalThis.VeciSmsCenter.init((object, method, args = {}) => {
    const duration = method === 'sendMessage' ? 46000 :
      method === 'listMessages' ? 13000 : 8500;
    return rpc(object, method, args, sid, duration);
  });
  let authenticating = false;
  let signingOut = false;
  el('login-form').addEventListener('submit', async event => {
    event.preventDefault();
    notify('');
    if (location.protocol !== 'https:' && location.hostname !== 'localhost') {
      notify('Login hanya diizinkan melalui HTTPS. Buka https://alamat-router/veci2/.');
      return;
    }
    const username = el('username').value.trim();
    const password = el('password').value;
    if (!username || !password || authenticating || signingOut || sid) return;
    authenticating = true;
    try {
      const answer = await rpc('session', 'login', {username, password}, ROOT_SID);
      const token = answer.ubus_rpc_session;
      if (typeof token !== 'string' || token === ROOT_SID ||
          !/^[0-9a-f]{32}$/.test(token)) throw Error('Login ditolak');
      sid = token;
      const scopes = answer.acls && answer.acls['access-group'];
      const groups = scopes && typeof scopes === 'object' ? Object.entries(scopes) : [];
      const rights = groups.filter(([group, modes]) => group.startsWith('veci-v2-') &&
        Array.isArray(modes)).map(([group, modes]) => {
          const labels = [];
          if (modes.includes('read')) labels.push('baca');
          if (modes.includes('write')) labels.push('tulis');
          return labels.length ? group + ' (' + labels.join(', ') + ')' : '';
        }).filter(Boolean).sort();
      el('session-permissions').textContent = rights.length ? rights.join(' · ') :
        'Rincian grup VeCI tidak tersedia.';
      el('session-account').textContent = username;
      showPage('overview');
      showWorkspace();
      await refreshOverview();
    } catch (error) { notify(error.message || 'Login gagal'); }
    finally { authenticating = false; el('password').value = ''; }
  });
  el('logout').addEventListener('click', async () => {
    if (!sid || signingOut) return;
    signingOut = true;
    const old = sid;
    showLogin();
    el('session-permissions').textContent = '';
    el('session-account').textContent = '';
    try { await rpc('session', 'destroy', {}, old); }
    catch { window.alert('Anda sudah keluar di browser. Router belum mengonfirmasi penutupan sesi.'); }
    finally { location.reload(); }
  });
  el('refresh').addEventListener('click', async () => {
    notify('');
    try {
      if (!el('overview').hidden &&
          document.querySelector?.('#overview .subtab.active')?.dataset.group === 'health')
        await refreshHealth();
      else
        await refreshOverview();
    } catch (error) { notify(error.message); }
  });
  el('wifi-activate-ap').addEventListener('click', () => void requestWifiActivation());
  for (const tab of document.querySelectorAll('.tab'))
    tab.addEventListener('click', () => showPage(tab.dataset.page));
  for (const shortcut of document.querySelectorAll('[data-target-page][data-target-group]'))
    shortcut.addEventListener('click', () => navigateShortcut(shortcut));
  el('mobile-nav-toggle').addEventListener('click', () => {
    if (!sid) return;
    const opened = document.body.classList.toggle('veci-nav-open');
    el('mobile-nav-toggle').setAttribute('aria-expanded', opened ? 'true' : 'false');
  });
  el('mobile-nav-dismiss').addEventListener('click', closeMobileNav);
  el('mobile-nav-backdrop').addEventListener('click', closeMobileNav);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && document.body.classList.contains('veci-nav-open')) {
      closeMobileNav();
      el('mobile-nav-toggle').focus();
    }
  });
  for (const groupButton of document.querySelectorAll('.subnav .subtab'))
    groupButton.addEventListener('click', () => {
      if (!sid) return;
      const scope = groupButton.closest('.subnav')?.dataset.scope;
      if (['overview','network','sms','settings'].includes(scope))
        setSubgroup(scope, groupButton.dataset.group);
      if (scope === 'overview' && groupButton.dataset.group === 'health')
        void refreshHealth();
      else if (scope === 'overview' && groupButton.dataset.group === 'dashboard')
        void sampleTraffic();
      else if (scope === 'network' && groupButton.dataset.group === 'sim') {
        void refreshLtePolicy();
        void refreshLtePathStatus();
      }
    });
  el('sms-retry').addEventListener('click', () => {
    if (!sid) return;
    el('sms-diagnostics-status').textContent = 'Memeriksa kembali layanan SMS...';
    void refreshSMS().then(() => {
      if (sid) el('sms-diagnostics-status').textContent =
        'Pemeriksaan selesai. Status detail ditampilkan pada SMS Center.';
    }).catch(error => {
      if (sid) el('sms-diagnostics-status').textContent =
        'Pemeriksaan tidak selesai: '+String(error.message || 'unknown');
    });
  });
  el('sms-diagnostics').addEventListener('click', async () => {
    if (!sid) return;
    const session=sid, output=el('sms-diagnostics-status');
    output.textContent='Membaca kesiapan layanan secara aman...';
    try {
      const result=await rpc('veci.v2','smsDiagnostics',{},session,8000);
      if (sid!==session) return;
      const status=[];
      status.push('RPCD SMS: '+(result.provider_registered===true ? 'terdaftar' : 'tidak terdaftar'));
      status.push('Port AT: '+(result.modem_at_port_present===true ? 'terdeteksi' : 'tidak tersedia'));
      status.push('Konfigurasi: '+(result.config_present===true ? 'ada' : 'tidak tersedia'));
      status.push('Pengiriman/penerimaan fisik: belum diverifikasi');
      output.textContent=status.join(' · ');
    } catch (error) {
      if (sid===session) output.textContent='Diagnostik tidak tersedia: '+String(error.message || 'unknown');
    }
  });
  el('health-refresh').addEventListener('click', () => {
    if (sid) void refreshHealth();
  });
  if (typeof window.setInterval === 'function') {
    window.setInterval(() => {
      if (sid && !el('overview').hidden &&
          document.querySelector?.('#overview .subtab.active')?.dataset.group === 'dashboard')
        void sampleTraffic();
    },6000);
    window.setInterval(() => {
      if (sid && !el('overview').hidden &&
          document.querySelector?.('#overview .subtab.active')?.dataset.group === 'health')
        void refreshHealth();
    },15000);
  }

  el('ipv6-enabled').addEventListener('change', () => {
    el('ipv6-save').disabled = savedIPv6 === null ||
      el('ipv6-enabled').checked === savedIPv6;
  });
  el('lte-apn-form').addEventListener('submit', event => {
    event.preventDefault();
    const input = el('lte-apn');
    if (input.disabled || lteSaving) return;
    if (!/^[A-Za-z0-9._-]{1,100}$/.test(input.value)) {
      el('lte-policy-status').textContent = 'APN hanya boleh berisi huruf, angka, titik, garis bawah, atau tanda hubung.';
      return;
    }
    if (window.confirm('Simpan APN ' + input.value + ' untuk konfigurasi modem berikutnya?'))
      refreshLtePolicy('setApn', input.value);
  });
  el('lte-open-controls').addEventListener('click', () => {
    if(!sid) return;
    showPage('network');
    setSubgroup('network','sim');
  });
  el('lte-status-refresh').addEventListener('click', () => {
    if(!sid) return;
    void refreshLtePolicy();
    void refreshLtePathStatus();
  });
  el('lte-connection-enable').addEventListener('click', () => {
    if(!sid || lteSaving || el('lte-connection-enable').disabled) return;
    if(window.confirm('Aktifkan pengelola LTE yang nonaktif? Ini belum menjamin data seluler terhubung. LAN dan SSH tidak akan diubah.'))
      void refreshLtePolicy('ENABLE_CONNECTION');
  });
  el('lte-reconnect').addEventListener('click', async () => {
    const button=el('lte-reconnect');
    if(!sid || button.disabled) return;
    if(!window.confirm('Coba reconnect LTE? Ini bisa memutus internet seluler sementara; LAN dan SSH tetap berjalan.')) return;
    const session=sid, resultText=el('lte-action-result');
    button.disabled=true;
    resultText.textContent='Mengirim perintah pemulihan LTE bertahap…';
    try {
      const result=await rpc('veci.v2.lte','reconnect',{},session,8500);
      if(sid!==session) return;
      if(result.ok!==true || result.queued!==true) throw Error(result.error||'Permintaan tidak diterima');
      resultText.textContent='Permintaan reconnect diterima, belum berarti data seluler sudah aktif. Periksa kembali status setelah proses selesai.';
    } catch(error) {
      if(sid===session) resultText.textContent='Reconnect tidak diterima: '+String(error.message||'unknown');
    } finally {
      if(sid===session) button.disabled=false;
    }
  });
  el('lte-policy-change').addEventListener('click', event => {
    const button = event.currentTarget;
    if (button.disabled) return;
    const message = button.dataset.action === 'ENABLE_FAILOVER' ?
      'Izinkan modem mencoba SIM lain saat koneksi gagal? Perpindahan dapat memutus LTE sementara.' :
      'Nonaktifkan perpindahan SIM otomatis berikutnya?';
    if (window.confirm(message)) refreshLtePolicy(button.dataset.action);
  });
  el('wifi-channel-auto').addEventListener('click', () => {
    if (!savingVisibility && window.confirm('Simpan pemilihan kanal otomatis untuk Wi-Fi 2,4 GHz saat radio berikutnya dimulai?'))
      refreshVisibility('setAutoChannel', {action: 'AUTO_CHANNEL_2G'});
  });
  el('wifi-name-form').addEventListener('submit', event => {
    event.preventDefault();
    const input = el('wifi-name');
    if (savingVisibility || input.disabled) return;
    const bytes = new TextEncoder().encode(input.value);
    if (!bytes.length || bytes.length > 32 || bytes.some(byte => byte < 32 || byte === 127)) {
      el('wifi-visibility-status').textContent = 'Gunakan 1–32 byte tanpa karakter kontrol.';
      return;
    }
    if (window.confirm('Simpan nama Wi-Fi utama? Nama baru berlaku saat Wi-Fi berikutnya dimulai.')) {
      const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
      refreshVisibility('setSsid', {ssid_hex: hex});
    }
  });
  el('wifi-visibility-change').addEventListener('click', () => {
    if (configuredVisible === null || savingVisibility) return;
    const label = configuredVisible ? 'Sembunyikan' : 'Tampilkan';
    if (window.confirm(label + ' SSID utama pada konfigurasi tersimpan? Radio tetap berjalan.'))
      refreshVisibility('setVisibility', {action: configuredVisible ? 'HIDE_SSID' : 'SHOW_SSID'});
  });
  el('ipv6-save').addEventListener('click', saveIPv6);
  el('open-addons').addEventListener('click', () => showPage('apps'));
  el('back-settings').addEventListener('click', () => showPage('settings'));
  el('package-form').addEventListener('submit', onPackagePreflight);
  el('package-install').addEventListener('click', onPackageInstall);
});
