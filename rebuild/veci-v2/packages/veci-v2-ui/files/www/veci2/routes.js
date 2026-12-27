'use strict';
(() => {
  const form = el('route-form'), fields = el('route-fields'), list = el('route-list'), message = el('route-message');
  let revision = '', revisionSession = '', sequence = 0;
  const keys = ['name','kind','prefix','table','interface','gateway','priority'];
  async function request(method, args = {}) {
    const session = sid;
    if (!session || el('route-read').disabled || (method !== 'status' && !revision)) return;
    if (method !== 'status' && revisionSession !== session) {
      globalThis.VeciRoutes.reset();
      message.textContent = 'Sesi berubah. Baca ulang konfigurasi rute.';
      return;
    }
    const current = ++sequence, expectedRevision = revision;
    revision = '';
    fields.disabled = true;
    el('route-read').disabled = true;
    list.replaceChildren();
    message.textContent = method === 'status' ? 'Membaca konfigurasi rute…' :
      method === 'remove' ? 'Menghapus rute…' : 'Menyimpan rute…';
    try {
      const data = await rpc('veci.v2.routes', method, method === 'status' ? {} : {...args, revision:expectedRevision}, session);
      if (session !== sid || current !== sequence) return;
      if (data?.ok !== true) throw Error(data?.error || 'Status rute tidak tersedia.');
      if (typeof data.revision !== 'string' || !/^[0-9a-f]{64}$/.test(data.revision) ||
          !Array.isArray(data.entries)) throw Error('Respons rute tidak valid.');
      if (data.entries.some(row => row?.editable === true &&
          (typeof row.section !== 'string' || !/^veci2_route_[a-zA-Z0-9_]{1,24}$/.test(row.section)))) {
        throw Error('Identitas rute yang dapat diedit tidak valid.');
      }
      for (const row of data.entries) {
        const item = document.createElement('li');
        item.textContent = [row.section, row.kind, row.target || row.src, row.dest, row.gateway, row.interface,
          'tabel ' + (row.table || row.lookup || 'default'), row.priority].filter(Boolean).join(' · ');
        if (row.editable === true) {
          const name = row.section.slice('veci2_route_'.length);
          const edit = document.createElement('button'), remove = document.createElement('button');
          edit.type = remove.type = 'button';
          edit.textContent = 'Edit';
          edit.onclick = () => {
            const values = {...row, name, prefix:row.target || row.src, table:row.table || row.lookup};
            for (const key of keys) form.elements[key].value = values[key] || '';
          };
          remove.textContent = 'Hapus';
          remove.onclick = () => { if (window.confirm('Hapus ' + name + ' untuk startup berikutnya?')) request('remove', {name}); };
          item.append(edit,remove);
        }
        list.append(item);
      }
      revisionSession = session;
      revision = data.revision;
      fields.disabled = false;
      message.textContent = method === 'status' ? '' : 'Tersimpan untuk startup berikutnya.';
    } catch (error) {
      if (session === sid && current === sequence) {
        list.replaceChildren();
        message.textContent = error.message;
      }
    } finally {
      if (current === sequence) {
        if (session !== sid) globalThis.VeciRoutes.reset();
        else el('route-read').disabled = false;
      }
    }
  }
  el('route-read').onclick = () => request('status');
  form.onsubmit = event => {
    event.preventDefault();
    if (fields.disabled || !revision) return;
    const name = form.elements.name.value.trim();
    if (!/^[a-zA-Z0-9_]{1,24}$/.test(name)) {
      message.textContent = 'Gunakan 1–24 huruf Latin, angka, atau garis bawah untuk nama rute.';
      return;
    }
    if (window.confirm('Simpan preferensi routing untuk startup berikutnya?')) {
      request('save', Object.fromEntries(keys.map(key => [key, form.elements[key].value.trim()])));
    }
  };
  globalThis.VeciRoutes = {reset() {
    ++sequence; revision = ''; form.reset(); fields.disabled = true; list.replaceChildren();
    message.textContent = ''; el('route-read').disabled = false;
  }};
})();
