'use strict';
(() => {
  const button = document.getElementById('obs-24x7-read');
  const output = document.getElementById('obs-24x7-result');
  if (!button || !output) return;
  let busy = false;
  button.addEventListener('click', async () => {
    if (busy || !sid) return;
    const session = sid;
    busy = true;
    button.disabled = true;
    output.textContent = 'Membaca histori kesehatan sistem…';
    try {
      const [health, history] = await Promise.allSettled([
        rpc('veci.v2.observability','status',{},session),
        rpc('veci.v2.observability','trafficHistory',{},session)
      ]);
      const result = health.status === 'fulfilled' ? health.value : null;
      if (session !== sid) return;
      const t = history.status === 'fulfilled' ? history.value : null;
      const bytes = value => Number.isSafeInteger(value) && value >= 0 ? String(value) + ' B' : '—';
      const duration = value => Number.isSafeInteger(value) && value >= 0 && value <= 86400 ? Math.floor(value / 60) + ' menit' : '—';
      const traffic = t && t.ok === true && t.source === 'kernel_sampled_bytes' && t.persistent === false &&
        t.state === 'observed_partial' && t.window_seconds === 86400
        ? ' Traffic lokal 24 jam (interval teramati, RAM): LTE RX ' + bytes(t.lte_rx_bytes) + ', TX ' + bytes(t.lte_tx_bytes) +
          ' (' + duration(t.lte_observed_seconds) + '); LAN RX ' + bytes(t.lan_rx_bytes) + ', TX ' + bytes(t.lan_tx_bytes) +
          ' (' + duration(t.lan_observed_seconds) + '). Bukan kuota operator.'
        : ' Traffic lokal: data belum cukup atau tidak tersedia.';
      if (!result || result.ok !== true) {
        output.textContent = 'Monitoring kesehatan belum terkonfirmasi.' + traffic;
        return;
      }
      if (session !== sid) return;
      if (!result.ok) throw Error(result.error || 'Health collector unavailable');
      if (result.telemetry !== 'collected' || !result.sample) {
        output.textContent = 'Monitoring: ' + (result.telemetry || 'unavailable') +
          '. Belum ada bukti data yang valid.' + traffic;
        return;
      }
      const sample = result.sample;
      output.textContent = 'Kondisi jalur lokal: ' + (sample.state || 'unknown') +
        ', SIM/LTE carrier: ' + sample.usb0_carrier +
        ', rute LTE: ' + sample.lte_default_route +
        ', memori tersedia: ' + sample.memory_available_kib + ' KiB' +
        ', peringatan: ' + (sample.alert || 'none') +
        '. UAT perangkat fisik: belum dilakukan.' + traffic;
    } catch (error) {
      if (session === sid) output.textContent = 'Monitoring belum terkonfirmasi: ' + error.message;
    } finally {
      busy = false;
      button.disabled = false;
    }
  });
  globalThis.VeciObservability = {reset() {output.textContent = '';button.disabled = false;}};
})();
