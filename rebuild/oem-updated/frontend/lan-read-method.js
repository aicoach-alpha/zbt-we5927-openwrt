get_lan_config:function(){
 const t=this;
 if(t._lanRead)return t._lanRead;
 t._lanRevision='';
 const epoch=t._lanEpoch||0;
 const p=Promise.resolve().then(()=>{if((t._lanEpoch||0)===epoch)return t.$req.get('/webapi?op=get_lan_config');}).then(a=>{
  if(!a||a.code!=='1'||typeof a.revision!=='string'||!/^[0-9a-f]{64}$/.test(a.revision||'')||!a.data||typeof a.data.ipaddr!=='string'||typeof a.data.netmask!=='string'||!t.isValidIP(a.data.ipaddr,a.data.netmask))throw Error('LAN unavailable');
  if((t._lanEpoch||0)!==epoch)return;
  var s=a.data;t.ipaddr=s.ipaddr,t.netmask=s.netmask,t.lan_config=a.data;
  t._lanRevision=a.revision;
 }).catch(()=>{if((t._lanEpoch||0)===epoch){t._lanRevision='';t.$message.error('LAN configuration unavailable; refresh before saving.');}}).finally(()=>{if(t._lanRead===p)t._lanRead=null;});
 t._lanRead=p;return p;
},
invalidateLanRead:function(){
 this._lanEpoch=(this._lanEpoch||0)+1;this._lanRevision='';this._lanRead=null;
}
