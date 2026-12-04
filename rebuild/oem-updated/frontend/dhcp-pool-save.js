set_dhcp_config:function(){
 if(this._dhcpBusy||this._dhcpRead||!/^[0-9a-f]{64}$/.test(this._dhcpRevision||''))return;
 const [enabled,start,end,duration,unit,option]=this.dhcp_state;
 const integer=v=>/^[1-9][0-9]{0,4}$/.test(String(v));
 const seconds=Number(duration)*(unit==='h'?3600:60);
 if(!['0','1'].includes(enabled)||!integer(start)||!integer(end)||Number(end)<=Number(start)||!integer(duration)||!['h','m'].includes(unit)||seconds<120||seconds>604800){this.duration_err_alert();return;}
 if(!window.confirm('Apply DHCP pool settings? Client service may briefly restart.'))return;
 const body={dhcp_enabled:enabled,dhcp_start:String(start),dhcp_end:String(end),dhcp_lease:String(seconds),dhcp_option:option,revision:this._dhcpRevision,confirmation:'SAVE_DHCP_POOL'};
 this._dhcpRevision='';this._dhcpBusy=true;const epoch=this._dhcpEpoch||0;
 return Promise.resolve().then(()=>{
  if((this._dhcpEpoch||0)===epoch)return this.$req.post('/webapi?op=set_dhcp_config',body);
 }).then(r=>{
  if((this._dhcpEpoch||0)!==epoch)return;
  if(!r||r.code!=='1')throw Error('DHCP rejected');
  if((this._dhcpEpoch||0)===epoch)return this.get_dhcp_config();
 }).catch(()=>{if((this._dhcpEpoch||0)===epoch)this.$message.error('DHCP save not confirmed; refresh.');}).finally(()=>{this._dhcpBusy=false;});
}
