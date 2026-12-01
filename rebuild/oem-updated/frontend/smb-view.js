({
  render(h) {
    return h('div',{staticClass:'form-wrap mb20'},[
      h('h2','SMB — layanan opsional'),
      h('p','Pembuatan dan perubahan share tidak didukung oleh firmware ini.'),
      h('a',{attrs:{href:'/oem-tools/#smb-refresh'}},'Buka inventaris SMB native'),
      h('p','Status paket atau proses bukan bukti bahwa share dapat diakses.')
    ]);
  }
})
