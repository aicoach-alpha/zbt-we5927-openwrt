get___IFACE___status:function(){
 if(this._interfaceRead)return this._interfaceRead;
 const epoch=this._interfaceEpoch||0;
 this.__IFACE___status={};
 const fields=['rx','tx','rxall','txall','uptime'];
 const p=Promise.resolve().then(()=>{
  if((this._interfaceEpoch||0)===epoch)return this.$req.get('/webapi?op=get___IFACE___status',{timeout:8000});
 }).then(r=>{
  if((this._interfaceEpoch||0)!==epoch)return;
  const d=r&&r.data;
  if(!r||r.code!=='1'||!d||!['true','false','unknown'].includes(d.link_state)||!fields.every(k=>typeof d[k]==='string'&&/^[0-9]*$/.test(d[k]))||!['proto','ipaddr','macaddr'].every(k=>typeof d[k]==='string'))throw Error('Interface status unavailable');
  const row={...d};
  if(row.link_state==='unknown')for(const k of [...fields,'ipaddr','macaddr'])row[k]='';
  if(row.link_state==='false'){row.ipaddr='';row.rx='';row.tx='';}
  this.__IFACE___status=row;
 }).catch(()=>{if((this._interfaceEpoch||0)===epoch)this.__IFACE___status={};}).finally(()=>{if(this._interfaceRead===p)this._interfaceRead=null;});
 this._interfaceRead=p;return p;
},
invalidateInterfaceStatus:function(){
 this._interfaceEpoch=(this._interfaceEpoch||0)+1;this._interfaceRead=null;this.__IFACE___status={};
},
observedStatusValue:function(value,kind){
 if(typeof value!=='string'||!(/^[0-9]+$/.test(value)))return '--';
 return kind==='duration'?this.formatDuration(value):this.formatByte(value);
}
