({
  data() { return { status: 'Status konfigurasi belum diketahui.', runtime: 'Observasi AP tidak tersedia.' }; },
  created() {
    this.$bus.emit('changeTab', 2);
    this.$req.get('/webapi?op=get_wifi_guest').then(x => {
      if (!x || String(x.code) !== '1') return;
      if (x.configured === 'false' && x.guest_enabled === '0') {
        this.status = 'Profil belum dikonfigurasi; Guest Wi-Fi nonaktif.';
      } else if (x.configured === 'true' && ['0','1'].includes(x.guest_enabled)) {
        this.status = 'Startup: ' + (x.guest_enabled === '1' ? 'aktif' : 'nonaktif') + '. Status AP dan isolasi runtime belum terverifikasi.';
        if (x.guest_ap_runtime === 'ap_running_unverified') {
          this.runtime = 'AP teramati aktif; konektivitas dan isolasi belum terverifikasi.';
        } else if (x.guest_ap_runtime === 'not_observed') {
          this.runtime = 'AP tidak teramati pada pemeriksaan ini.';
        }

      }
    }).catch(() => {});
  },
  render(h) {
    return h('div', {staticClass:'form-wrap mb20'}, [
      h('h2','Guest Wi-Fi 2.4 GHz'),
      h('p','Opsional. Profil baru disiapkan nonaktif; aktivasi hanya melalui konfigurasi manual.'),
      h('p', {attrs:{role:'status'}}, this.status),
      h('p', this.runtime),
      h('a', {attrs:{href:'/oem-tools/#guest-status-read'}}, 'Buka pengaturan Guest Wi-Fi native'),
      h('p','Login ulang diperlukan. Tidak ada reboot otomatis.')
    ]);
  }
})
