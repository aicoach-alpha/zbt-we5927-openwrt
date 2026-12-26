'use strict';
(() => {
  const form = el('interface-form');
  const fields = form.elements;
  const names = ['lan', 'lan_mask', 'wan_mode', 'wan', 'wan_mask', 'gateway'];
  const pppoeOption = document.createElement('option');
  pppoeOption.value = 'pppoe';
  pppoeOption.textContent = 'PPPoE (profil yang sudah ada)';
  pppoeOption.disabled = true;
  fields.wan_mode.append(pppoeOption);
  let revision = '', owner = '', originalMode = '';
  let epoch = 0, pending = false;
  function toggleWan() {
    el('interface-static').disabled = fields.wan_mode.value !== 'static';
  }
  function clear() {
    revision = owner = originalMode = '';
    fields.controls.disabled = true;
    pppoeOption.disabled = true;
    for (const name of names) fields[name].value = '';
    toggleWan();
  }
  function ipv4(s) {
    const parts = s.split('.');
    if (parts.length !== 4 || parts.some(x => !/^(0|[1-9][0-9]{0,2})$/.test(x) || +x > 255)) return -1;
    return parts.reduce((n, x) => n * 256 + +x, 0);
  }
  function prefix(s) {
    if (/^([1-9]|[12][0-9]|30)$/.test(s)) return +s;
    const n = ipv4(s);
    for (let p = 1; p <= 30; p++) if (n === 4294967296 - 2 ** (32-p)) return p;
    return -1;
  }
  function valid(d) {
    return d && d.ok === true && typeof d.revision === 'string' && /^[a-f0-9]{64}$/.test(d.revision || '') &&
      names.every(n => typeof d[n] === 'string') && ['dhcp','static','pppoe'].includes(d.wan_mode) &&
      ipv4(d.lan) >= 0 && prefix(d.lan_mask) > 0 &&
      (d.wan_mode !== 'static' || (ipv4(d.wan) >= 0 && prefix(d.wan_mask) > 0 && ipv4(d.gateway) >= 0));
  }
  function usableHost(ip, size) {
    const first = Math.floor(ip / 16777216);
    const offset = ip % size;
    return first > 0 && first < 224 && first !== 127 && offset > 0 && offset < size - 1;
  }
  function validSubnets(d) {
    const lan = ipv4(d.lan), lanSize = 2 ** (32 - prefix(d.lan_mask));
    if (!usableHost(lan, lanSize)) return false;
    if (d.wan_mode !== 'static') return true;
    const wan = ipv4(d.wan), gateway = ipv4(d.gateway), wanSize = 2 ** (32 - prefix(d.wan_mask));
    const larger = Math.max(lanSize, wanSize);
    return usableHost(wan, wanSize) && usableHost(gateway, wanSize) && wan !== gateway &&
      Math.floor(wan / wanSize) === Math.floor(gateway / wanSize) &&
      Math.floor(lan / larger) !== Math.floor(wan / larger);
  }
  function matches(d, a) {
    return valid(d) && d.lan === a.lan && prefix(d.lan_mask) === prefix(a.lan_mask) &&
      d.wan_mode === a.wan_mode && (a.wan_mode !== 'static' ||
      (d.wan === a.wan && d.gateway === a.gateway && prefix(d.wan_mask) === prefix(a.wan_mask)));
  }
  async function load(save) {
    const session = sid, generation = epoch;
    if (pending || !session) return;
    const active = () => sid === session && epoch === generation;
    const args = {};
    if (save) {
      if (session !== owner || !revision) {
        el('interface-message').textContent = 'Baca konfigurasi terlebih dahulu.';
        return;
      }
      for (const name of names) args[name] = fields[name].value.trim();
      if (!valid({...args, ok:true, revision}) || (args.wan_mode === 'pppoe' && originalMode !== 'pppoe')) {
        el('interface-message').textContent = 'Konfigurasi tidak valid. Gunakan editor PPPoE khusus untuk membuat profil.';
        return;
      }
      if (!validSubnets(args)) {
        el('interface-message').textContent = 'Periksa alamat host LAN dan WAN, pemisahan subnet, serta gateway WAN.';
        return;
      }
      const replacing = originalMode === 'pppoe' && args.wan_mode !== 'pppoe';
      if (!confirm(replacing ? 'Ganti profil PPPoE dengan DHCP atau IPv4 statis pada startup berikutnya? Kredensial PPPoE lama akan dihapus.' :
        'Simpan untuk aktivasi jaringan berikutnya? Catat alamat LAN baru dan pastikan rentang DHCP serta reservasi tetap sesuai.')) return;
      Object.assign(args, {revision, confirm: replacing ? 'REPLACE_PPPOE_NEXT_BOOT' : 'SAVE_NETWORK'});
      if (args.wan_mode !== 'static') args.wan = args.wan_mask = args.gateway = '';
    }
    pending = true;
    clear();
    el('interface-message').textContent = save ? 'Menyimpan konfigurasi…' : 'Membaca konfigurasi…';
    try {
      let data = await rpc('veci.v2.interfaces', save ? 'save' : 'status', args, session);
      if (!active()) return;
      if (!valid(data) || (save && !matches(data,args))) throw Error('Konfigurasi belum terkonfirmasi.');
      if (save) {
        const savedRevision = data.revision;
        data = await rpc('veci.v2.interfaces','status',{},session);
        if (!active()) return;
        if (!matches(data,args) || data.revision !== savedRevision) throw Error('Pembacaan ulang konfigurasi tidak cocok.');
      }
      revision = data.revision; owner = session; originalMode = data.wan_mode;
      pppoeOption.disabled = originalMode !== 'pppoe';
      for (const name of names) fields[name].value = data[name];
      toggleWan();
      fields.controls.disabled = false;
      el('interface-message').textContent = save ? 'Tersimpan dan dibaca ulang. Jaringan aktif tetap berjalan hingga aktivasi berikutnya.' :
        (!validSubnets(data) ? 'Konfigurasi terbaca. Periksa alamat host, subnet LAN/WAN dan gateway sebelum menyimpan.' :
        originalMode === 'pppoe' ? 'Profil PPPoE yang ada dipertahankan kecuali diganti dengan konfirmasi eksplisit.' : '');
    } catch (err) {
      if (active()) {
        clear();
        el('interface-message').textContent = 'Konfigurasi belum terkonfirmasi. Baca ulang sebelum mencoba lagi.';
      }
    } finally { if (active()) pending = false; }
  }
  globalThis.VeciInterfaces = {reset() {
    epoch++; pending = false;
    form.reset(); clear();
    el('interface-message').textContent = '';
  }};
  fields.wan_mode.addEventListener('change', toggleWan);
  el('interface-read').addEventListener('click', () => load(false));
  form.addEventListener('submit', event => { event.preventDefault(); return load(true); });
})();
