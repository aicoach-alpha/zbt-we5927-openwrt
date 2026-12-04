get_dhcp_config:function(){
 if(this._dhcpRead)return this._dhcpRead;
 this._dhcpRevision='';
 const epoch=this._dhcpEpoch||0;
 const p=Promise.resolve().then(()=>{
  if((this._dhcpEpoch||0)===epoch)return this.$req.get('/webapi?op=get_dhcp_config');
 }).then(r=>{
  if((this._dhcpEpoch||0)!==epoch)return;
  const d=r&&r.data;
  if(!r||r.code!=='1'||!/^[0-9a-f]{64}$/.test(r.revision||'')||!d||!['0','1'].includes(d.dhcp_enabled)||!['dhcp_start','dhcp_end'].every(k=>typeof d[k]==='string'&&/^[1-9][0-9]{0,4}$/.test(d[k]))||Number(d.dhcp_end)<=Number(d.dhcp_start)||typeof d.dhcp_head!=='string'||typeof d.dhcp_option!=='string')throw Error('DHCP unavailable');
  const m=/^([1-9][0-9]{0,6})([smhd]?)$/.exec(String(d.dhcp_lease));
  if(!m)throw Error('Unsupported lease format');
  const seconds=Number(m[1])*({'':1,s:1,m:60,h:3600,d:86400}[m[2]]);
  if(seconds<120||seconds>604800||seconds%60!==0)throw Error('Unsupported lease format');
  if((this._dhcpEpoch||0)!==epoch)return;
  this.prefix=d.dhcp_head;
  this.dhcp_state=[d.dhcp_enabled,d.dhcp_start,d.dhcp_end,seconds%3600===0?seconds/3600:seconds/60,seconds%3600===0?'h':'m',d.dhcp_option];
  this._dhcpRevision=r.revision;
 }).catch(()=>{if((this._dhcpEpoch||0)===epoch){this._dhcpRevision='';this.$message.error('DHCP configuration unavailable or unsupported. Refresh before saving.');}}).finally(()=>{if(this._dhcpRead===p)this._dhcpRead=null;});
 this._dhcpRead=p;return p;
},
invalidateDhcpConfig:function(){
 this._dhcpEpoch=(this._dhcpEpoch||0)+1;this._dhcpRevision='';this._dhcpRead=null;
}
