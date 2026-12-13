({
  data() {
    return {version: '', catalog: 'Status katalog belum diketahui.'};
  },
  created() {
    this.$bus.emit('changeTab', 0);
    this.$req.get('/webapi?op=get_sys_version').then(result => {
      if (result && result.code === '1' && typeof result.sysversion === 'string')
        this.version = result.sysversion;
    }).catch(() => {});
    // The stock transport rejects CGI replies with code -6, including a valid empty catalog.
    const showCatalog = result => {
      const noCatalog = result && (result.code === '-6' || result.code === -6) &&
        result.release_status === 'unverified' && result.install_allowed === false &&
        result.catalog_verified === false && !result.url;
      this.catalog = noCatalog ? 'Belum ada katalog rilis OEM terverifikasi.' :
        'Status katalog rilis OEM tidak dapat dikonfirmasi.';
    };
    this.$req.get('/webapi?op=online_upgrade_check').then(showCatalog, showCatalog);
  },
  render(h) {
    return h('div', {staticClass: 'form-wrap mb20'}, [
      h('h2', 'Firmware OEM Updated'),
      h('p', 'Versi OpenWrt terpasang: ' + (this.version || 'belum diketahui')),
      h('p', this.catalog),
      h('a', {attrs: {href: '/oem-tools/#firmware-image'}}, 'Pilih BIN untuk verifikasi'),
      h('p', 'Pemeriksaan memerlukan login ulang. Instalasi dari halaman ini terkunci.')
    ]);
  }
})
