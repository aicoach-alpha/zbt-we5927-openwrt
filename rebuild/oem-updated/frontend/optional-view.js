(function(kind) {
  const profiles = {
    ddns: {title: 'DDNS', reads: ['get_ddns', 'get_ddns_stat'], anchor: 'optional-refresh', detail: 'Profil native yang sudah tersedia; pembaruan penyedia tidak terverifikasi.'},
    sqm: {title: 'SQM / QoS', reads: ['get_qos', 'get_qos_status'], anchor: 'optional-refresh', detail: 'Antrean per-interface, bukan pembatasan IP legacy. Konfigurasi tidak membuktikan shaping aktif.'},
    openvpn: {title: 'OpenVPN', reads: ['get_openvpn_msg', 'get_openvpn_status'], anchor: 'vpn-refresh', detail: 'Profil sertifikat native; tidak ada impor kredensial atau bukti tunnel aktif.'}
  };
  const spec=profiles[kind];
  if(!spec) throw Error('Unsupported optional service');
  return {
    data() { return {state:'unknown', process:'unknown', busy:false, log:'', logBusy:false}; },
    created() { this.refresh(); },
    methods: {
      refreshLog() {
        if(kind!=='ddns'||this.logBusy) return;
        this.logBusy=true; this.log='';
        return this.$req.get('/webapi?op=get_ddns_log').then(x=>{
          if(!x||x.code!=='1'||typeof x.ddns_log!=='string'||x.ddns_log.length>1024||
             !x.ddns_log.split('\n').every(line=>/^(DDNS (error|warning|start|stop|activity)|No DDNS events in recent system log)$/.test(line))) throw Error('Invalid log');
          this.log=x.ddns_log;
        }).catch(()=>{this.log='Log tidak tersedia.';}).finally(()=>{this.logBusy=false;});
      },
      refresh() {
        if(this.busy) return;
        this.busy=true; this.state='unknown'; this.process='unknown';
        return Promise.all(spec.reads.map(op=>this.$req.get('/webapi?op='+op))).then(rows=>{
          if(rows.length!==spec.reads.length || rows.some(x=>!x||x.code!=='1')) throw Error('Status unavailable');
          const config=kind==='openvpn'?[rows[0]]:rows;
          if(config.some(x=>!['absent','unconfigured','disabled','enabled'].includes(x.state)||x.state!==config[0].state)) throw Error('Invalid configuration');
          if(kind==='openvpn'){
            const observed=rows[1];
            if(!['0','1'].includes(observed.openvpn_status)||observed.tunnel_verified!=='false') throw Error('Invalid process observation');
            this.process=observed.openvpn_status==='1'?'running':'not running';
          }
          if(kind==='ddns' && rows.some(x=>x.update_success!=='unknown')) throw Error('Unexpected DDNS status');
          if(kind==='sqm' && rows.some(x=>x.runtime!=='unknown'||x.scope!=='interface_sqm')) throw Error('Unexpected SQM status');
          this.state=rows[0].state;
        }).catch(()=>{this.state='unknown';this.process='unknown';}).finally(()=>{this.busy=false;});
      }
    },
    render(h) {
      return h('div',{staticClass:'form-wrap mb20'},[
        h('h2',spec.title),h('p',spec.detail),
        h('p',{attrs:{role:'status'}},'Status konfigurasi: '+this.state),
        ...(kind==='openvpn'?[h('p',{attrs:{role:'status'}},'Proses OpenVPN: '+this.process+'; tunnel tidak terverifikasi.')]:[]),
        h('button',{attrs:{type:'button',disabled:this.busy},on:{click:this.refresh}},'Refresh'),
        h('a',{attrs:{href:'/oem-tools/#'+spec.anchor}},'Buka pengaturan native'),
        ...(kind==='ddns'?[h('button',{attrs:{type:'button',disabled:this.logBusy},on:{click:this.refreshLog}},'Baca log DDNS'),h('pre',this.log)]:[]),
        h('p','Perubahan memerlukan sesi HTTPS dan konfirmasi terpisah.')
      ]);
    }
  };
})
