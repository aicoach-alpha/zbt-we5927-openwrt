'use strict';
(() => {
  const button = document.getElementById('watchdog-read');
  const output = document.getElementById('watchdog-result');
  if (!button || !output) return;
  let pending = null;
  button.addEventListener('click', async () => {
    if (pending || !sid) return;
    const request = {};
    pending = request; button.disabled = true;
    const session = sid;
    output.textContent = 'Memeriksa status watchdog kernel…';
    try {
      const result = await rpc('veci.v2.watchdog', 'status', {}, session);
      if (pending !== request || session !== sid) return;
      if (result?.ok !== true) throw Error(result?.error || 'Status tidak tersedia');
      if (result.proof !== 'kernel_sysfs_read_only' ||
          (result.registration !== 'registered' && result.kernel_state !== 'unknown') ||
          !['registered', 'unconfirmed', 'ambiguous'].includes(result.registration) ||
          !['active', 'inactive', 'unknown'].includes(result.kernel_state)) {
        throw Error('Respons status watchdog tidak valid');
      }
      output.textContent = 'GPIO37: ' + result.registration + ' · Kernel: ' + result.kernel_state +
        ' (baca status, bukan uji watchdog fisik)';
    } catch (error) {
      if (pending === request && session === sid) output.textContent = error.message;
    } finally {
      if (pending === request) { pending = null; button.disabled = !sid; }
    }
  });
  globalThis.VeciWatchdog = {reset() { pending = null; output.textContent = ''; button.disabled = false; }};
})();
