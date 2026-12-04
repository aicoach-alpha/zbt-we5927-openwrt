put_static:function(){
  const v=this.add_value;
  if(this._reservationBusy||this._reservationReading||!/^[0-9a-f]{64}$/.test(this._reservationRevision||'')||!this.isCompatibleIP(v.ip))return;
  if(!window.confirm('Add one DHCP reservation?'))return;
  return this.reservationWrite('set_static_dhcp',{mac:v.mac,ip:v.ip,name:v.name||''});
},
removeBatch:function(row){
  const rows=row?[row]:this.exists_list.filter((r,i)=>this.check_list[i]);
  if(rows.length!==1){this.$message.error('Select one reservation at a time.');return;}
  if(this._reservationBusy||this._reservationReading||!/^[0-9a-f]{64}$/.test(this._reservationRevision||''))return;
  if(!this.exists_list.some(r=>r.mac===rows[0].mac))return;
  if(!window.confirm('Delete selected DHCP reservation?'))return;
  return this.reservationWrite('delete_static_dhcp',{maclist:[rows[0].mac],revision:this._reservationRevision,confirmation:'DELETE_RESERVATION'});
},
reservationWrite:function(op,body){
  this._reservationBusy=true;this._reservationRevision='';
  return Promise.resolve().then(()=>this.$req.post('/webapi?op='+op,body)).then(r=>{
    if(!r||r.code!=='1')throw Error('Write rejected');
    return this.readReservationList().then(rows=>{
      if(!rows)throw Error('Reservation list unavailable');
      const deleting=op==='delete_static_dhcp';
      const mac=(deleting?body.maclist[0]:body.mac).toLowerCase();
      const matches=rows.filter(row=>row.mac.toLowerCase().split(/\s+/).includes(mac));
      if(deleting){
        if(matches.length||rows.length>=256)throw Error('Deletion not confirmed');
      }else if(matches.length!==1||matches[0].ip!==body.ip||matches[0].name!==body.name){
        throw Error('Addition not confirmed');
      }
    });
  }).catch(()=>{this._reservationRevision='';this.$message.error('Reservation change not confirmed; refresh before retrying.');}).finally(()=>{this._reservationBusy=false;});
},
get_static_dhcp:function(){
  if(this._reservationBusy)return;
  return this.readReservationList();
},
readReservationList:function(){
  if(this._reservationReading)return this._reservationReading;
  this._reservationRevision='';this.exists_list=[];this.check_list=[];this.host_options=[];this.switch_all=false;
  const request=Promise.resolve().then(()=>this.$req.get('/webapi?op=get_static_dhcp')).then(r=>{
    if(!r||r.code!=='1'||!/^[0-9a-f]{64}$/.test(r.revision||'')||!Array.isArray(r.data)||!Array.isArray(r.arp_mac_list))throw Error('Reservation list unavailable');
    if(!r.data.every(x=>x&&typeof x.mac==='string'&&typeof x.ip==='string')||!r.arp_mac_list.every(x=>typeof x==='string'))throw Error('Invalid list');
    this.exists_list=r.data;this.check_list=r.data.map(()=>false);
    this.host_options=r.arp_mac_list.map(x=>this.corporation==='SL'?x.split('(')[0].toUpperCase():x);
    this._reservationRevision=r.revision;return r.data;
  }).catch(()=>{this.$message.error('Reservation list unavailable. Refresh before changes.');}).finally(()=>{this._reservationReading=null;});
  this._reservationReading=request;return request;
}
