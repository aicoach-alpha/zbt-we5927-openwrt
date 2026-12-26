get_wan_config:function(){
 const t=this;
 if(t._wanRead)return t._wanRead;
 t._wanRevision='';
 const epoch=t._wanEpoch||0;
 const req=Promise.resolve().then(()=>(t._wanEpoch||0)===epoch && t.$req.get('/webapi?op=get_wan_config')).then(r=>{
  const d=r&&r.data;
  if(!r||r.code!=='1'||typeof r.revision!=='string'||!/^[a-f0-9]{64}$/.test(r.revision||'')||!d||!['dhcp','static','pppoe'].includes(d.proto)||
     ['dns_primary','dns_secondary','ipaddr','netmask','gateway','username','password','ac','service'].some(k=>typeof d[k]!=='string')||d.username!==''||d.password!=='')throw Error('WAN unavailable');
  if((t._wanEpoch||0)!==epoch)return false;
  t._wanOriginalProto=d.proto;t.selected_protocol=d.proto;
  t.value_dhcp.splice(0,2,d.dns_primary,d.dns_secondary);
  t.value_pppoe.splice(0,6,'','',d.dns_primary,d.dns_secondary,d.ac,d.service);
  t.value_static.splice(0,5,d.ipaddr,d.netmask,d.gateway,d.dns_primary,d.dns_secondary);
  t.wan_config=d;t._wanRevision=r.revision;return true;
 }).catch(()=>{if((t._wanEpoch||0)===epoch){t._wanRevision='';t.$message.error('WAN configuration unavailable; refresh before saving.');}return false;})
 .finally(()=>{if(t._wanRead===req)t._wanRead=null;});
 t._wanRead=req;return req;
},
invalidateWanRead:function(){
 this._wanEpoch=(this._wanEpoch||0)+1;this._wanRevision='';this._wanRead=null;
}
