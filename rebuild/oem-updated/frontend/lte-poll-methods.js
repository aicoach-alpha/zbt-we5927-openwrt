get_signal:function(){
  return this.pollLteRead('get_module_signal','netSignal',row=>{
    if(!['SIM1','SIM2'].includes(row.module_sim)||typeof row.signal!=='string')throw Error('Invalid modem signal');
    return {...row,signal:/^-[0-9]{1,3}$/.test(row.signal)?this.transferSignal(row.signal):'--'};
  });
},
get_status:function(){
  return this.pollLteRead('get_module_status','netStatus',row=>{
    if(row.ifname!=='usb0'||typeof row.host!=='string'||!['txall','rxall','uptime'].every(k=>typeof row[k]==='string'&&/^[0-9]+$/.test(row[k])))throw Error('Invalid modem state');
    return {...row,host:row.ifname+'/'+row.host,macaddr:row.macaddr||'--',txall:this.formatByte(row.txall),rxall:this.formatByte(row.rxall),uptime:this.formatDuration(row.uptime)};
  });
},
invalidateLtePoll:function(){
  this._ltePollEpoch=(this._ltePollEpoch||0)+1;
  this._ltePollRequests={};
  this.netSignal=[];this.netStatus=[];
},
pollLteRead:function(op,target,convert){
  const requests=this._ltePollRequests||(this._ltePollRequests={});
  if(requests[target])return;
  const epoch=this._ltePollEpoch||0, id=this.id, token={};
  requests[target]=token;
  const current=()=>this._ltePollRequests===requests&&requests[target]===token&&(this._ltePollEpoch||0)===epoch&&this.id===id;
  return Promise.resolve().then(()=>this.$req.get('/webapi?op='+op+(id?'&module_section='+encodeURIComponent(id):''))).then(result=>{
    if(!result||result.code!=='1'||!Array.isArray(result.data)||result.data.length!==1)throw Error('LTE unavailable');
    const rows=result.data.map(convert);
    if(current())this[target]=rows;
  }).catch(()=>{if(current())this[target]=[];}).finally(()=>{if(requests[target]===token)delete requests[target];});
}
