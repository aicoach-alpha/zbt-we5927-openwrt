'use strict';
(() => {
  const button = document.getElementById('guest-status-read');
  const status = document.getElementById('guest-status-result');
  if (!button || !status) return;
  let loading = false;
  button.addEventListener('click', async () => {
    if (!sid || loading) return;
    loading = true; button.disabled = true;
    const session = sid;
    status.textContent = 'Memeriksa konfigurasi guest…';
    try {
      const result = await rpc('veci.v2.guest', 'status', {}, session);
      if (session !== sid) return;
      if (!result || result.ok !== true) throw Error(result && result.error || 'Data belum tersedia');
      const labels = {
        not_installed: 'Addon guest belum terpasang',
        not_configured: 'Guest belum dikonfigurasi',
        configuration_needs_audit: 'Konfigurasi guest memerlukan audit',
        configuration_separation_present: 'Pemisahan konfigurasi ada, runtime belum diuji'
      };
      const runtime = {
        unavailable: 'Tidak dapat diperiksa',
        not_observed: 'AP belum teramati aktif',
        ap_running_unverified: 'Hostapd dan radio AP aktif (koneksi klien belum diuji)'
      };
      const startup = typeof result.enabled_configured === 'boolean'
        ? (result.enabled_configured ? 'aktif' : 'nonaktif')
        : 'belum diketahui';
      status.textContent = (labels[result.configuration_state] || 'Status tidak diketahui') +
        ' · Konfigurasi startup guest: ' + startup +
        ' · Status AP: ' + (runtime[result.guest_ap_runtime] || 'Belum dapat diverifikasi') +
        ' · Isolasi klien: belum diuji';
    } catch (error) {
      if (session === sid) status.textContent = error.message;
    } finally { loading = false; button.disabled = !sid; }
  });
  globalThis.VeciGuestCheck = {reset() { status.textContent = ''; button.disabled = false; }};
})();
