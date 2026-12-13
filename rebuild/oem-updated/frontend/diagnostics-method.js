handle_submit:function(){
  if(this._diagnosticRequest)return;
  const tool=this.selected.net_tool;
  if(!['ping','traceroute','nslookup','wget'].includes(tool))return;
  let url='/webapi?op=test_'+tool;
  if(tool!=='wget'){
    const host=this.enterHost.trim(),version=this.selected.protocol_type;
    if(!/^[a-zA-Z0-9:][a-zA-Z0-9.:\-]{0,252}$/.test(host)||!['4','6'].includes(version)){
      this.log_info=['Enter a hostname or IP address.'];return;
    }
    url+='&host='+host+'&ipversion='+version;
  }
  const request={};
  this._diagnosticRequest=request;
  this.log_info=['Running diagnostic…'];
  return Promise.resolve().then(()=>{
    if(this._diagnosticRequest===request)return this.$req.get(url);
  }).then(result=>{
    if(this._diagnosticRequest!==request)return;
    if(!result||result.code!=='1'||typeof result.data!=='string')throw Error();
    if(tool==='wget'){
      if(result.source!=='usb0_https'||typeof result.verified!=='boolean'||result.arbitrary_url_supported!==false)throw Error();
      const explanations={
        verified_public_https_and_dns:'DNS dan HTTPS publik melalui LTE berhasil.',
        hostname_dns_or_endpoint_unavailable:'HTTPS lewat alamat IP berhasil. Pemeriksaan nama host atau endpoint belum berhasil.',
        modem_connected_public_unavailable:'Modem merespons secara lokal. HTTPS publik belum berhasil. Periksa kuota atau layanan data operator.',
        public_and_modem_unavailable:'Modem lokal dan HTTPS publik belum dapat dikonfirmasi.',
        lte_interface_unavailable:'Antarmuka LTE belum tersedia.'
      };
      if(!Object.prototype.hasOwnProperty.call(explanations,result.reason) ||
          result.verified !== (result.reason==='verified_public_https_and_dns'))throw Error();
      this.log_info=[explanations[result.reason]];
    }else{
      if(!Number.isInteger(result.exit_code)||result.exit_code<0||result.exit_code>255)throw Error();
      this.log_info=['Exit code: '+result.exit_code,...result.data.split('\n')];
    }
  }).catch(()=>{if(this._diagnosticRequest===request)this.log_info=['Diagnostic unavailable.'];})
    .finally(()=>{if(this._diagnosticRequest===request)this._diagnosticRequest=null;});
}
