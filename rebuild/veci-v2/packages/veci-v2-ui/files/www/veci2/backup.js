'use strict';
(() => {
  const button = el('backup-export'), message = el('backup-message');
  // Two-phase configuration restore; never apply before an authenticated
  // archive-inspect response, binding the SHA256 and the current session.
  const restoreFile = el('backup-restore-file');
  const inspectButton = el('backup-restore-check');
  const applyButton = el('backup-restore-apply');
  const restoreMessage = el('backup-restore-message');
  let inspected = null, generation = 0, busy = false;
  const digestOf = async data => Array.from(new Uint8Array(
    await crypto.subtle.digest('SHA-256', data)),
    byte => byte.toString(16).padStart(2,'0')).join('');
  const current = context => sid === context.session &&
    restoreFile.files?.[0] === context.file && generation === context.generation;
  const setBusy = value => {
    busy = value;
    inspectButton.disabled = value;
    applyButton.disabled = value || !inspected || !current(inspected);
  };
  restoreFile.onchange = () => {
    generation++;
    inspected = null;
    applyButton.disabled = true;
    restoreMessage.textContent = '';
  };
  const restoreRequest = async (phase, context) => {
    if (!current(context)) throw Error('Arsip/sesi berubah. Inspeksi ulang diperlukan.');
    const archive = await context.file.arrayBuffer();
    if (!archive.byteLength || archive.byteLength > 2097152) throw Error('Ukuran arsip tidak didukung.');
    const digest = await digestOf(archive);
    if (!current(context) || (phase === 'apply' &&
        (!/^[a-f0-9]{64}$/.test(context.ticket || '') || digest !== context.digest)))
      throw Error('Arsip/sesi berubah. Inspeksi ulang diperlukan.');
    const meta = new TextEncoder().encode(context.session + digest + (context.ticket || ''));
    const body = new Uint8Array(meta.length + archive.byteLength);
    body.set(meta);
    body.set(new Uint8Array(archive), meta.length);
    const response = await fetch('/cgi-bin/veci2-restore?' + phase, {
      method:'POST', credentials:'omit', cache:'no-store', redirect:'error',
      headers:{'Content-Type':'application/octet-stream'}, body
    });
    const result = await response.json();
    if (!current(context)) throw Error('Arsip/sesi berubah. Inspeksi ulang diperlukan.');
    if (!response.ok || !result || result.ok !== true) throw Error(result?.error || ('HTTP ' + response.status));
    return {digest,result};
  };
  inspectButton.onclick = async () => {
    if (busy || inspectButton.disabled || !sid || !restoreFile.files?.[0]) return;
    const context = {session:sid,file:restoreFile.files[0],generation:++generation};
    inspected = null;
    setBusy(true);
    restoreMessage.textContent = 'Memeriksa arsip di router…';
    try {
      const {digest,result} = await restoreRequest('inspect',context);
      if (result.archive_checked !== true || result.requires_confirmation !== true ||
          !/^[a-f0-9]{64}$/.test(result.ticket || '')) throw Error('Receipt inspeksi tidak valid.');
      inspected = {...context,digest,ticket:result.ticket};
      restoreMessage.textContent = 'Arsip lolos inspeksi format dan identitas board. Belum diterapkan.';
    } catch (error) { if (current(context)) restoreMessage.textContent = 'Inspeksi ditolak: ' + error.message; }
    finally {setBusy(false);}
  };
  applyButton.onclick = async () => {
    if (busy || !inspected || applyButton.disabled || !current(inspected)) return;
    if (!window.confirm('RESTORE akan mengganti konfigurasi sistem. Router mungkin kehilangan koneksi dan memerlukan reboot manual. Lanjutkan?')) return;
    const context = inspected;
    inspected = null;
    setBusy(true);
    restoreMessage.textContent = 'Menjalankan restore konfigurasi…';
    try {
      const {result} = await restoreRequest('apply',context);
      if (result.restore_applied !== true || result.reboot_required !== true)
        throw Error('Receipt restore tidak valid.');
      restoreMessage.textContent = 'Konfigurasi dipulihkan. Reboot manual diperlukan; uji konektivitas setelah reboot.';
    } catch (error) {
      if (current(context)) restoreMessage.textContent = 'Restore gagal / belum terkonfirmasi: ' + error.message;
    } finally {setBusy(false);}
  };
  button.onclick = async () => {
    const session = sid;
    if (!session || button.disabled) return;
    button.disabled = true;
    try {
      const result = await fetch('/cgi-bin/veci2-backup', {method:'POST', cache:'no-store', credentials:'omit',
        headers:{'Content-Type':'application/octet-stream'}, body:session});
      if (!result.ok) throw Error('Ekspor gagal (HTTP ' + result.status + ').');
      const data = await result.arrayBuffer();
      const digest = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', data)),
        byte => byte.toString(16).padStart(2, '0')).join('');
      if (digest !== result.headers.get('X-Archive-SHA256')) throw Error('Checksum arsip tidak cocok.');
      if (sid !== session) return;
      const url = URL.createObjectURL(new Blob([data], {type:'application/gzip'}));
      const link = document.createElement('a');
      link.href = url;
      link.download = 'VeCI-WE5927-config.tar.gz';
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
      message.textContent = 'Arsip konfigurasi · SHA-256 ' + digest;
    } catch (error) { if (sid === session) message.textContent = error.message; }
    finally { button.disabled = false; }
  };
})();
