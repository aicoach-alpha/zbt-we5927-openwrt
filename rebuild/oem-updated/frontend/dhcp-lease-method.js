get_dhcp_allocation:function(){
  if(this._leaseRequest)return this._leaseRequest;
  const epoch=this._leaseEpoch||0;
  this.dhcp_allocation=[];this.leaseState="loading";
  const request=Promise.resolve().then(()=>this.$req.get('/webapi?op=get_dhcp_allocation')).then(r=>{
    if(!r||r.code!=='1'||!Array.isArray(r.data)||!r.data.every(x=>x&&['dhcp_mac','dhcp_ip','dhcp_host','dhcp_remain_lease'].every(k=>typeof x[k]==='string')&&/^[0-9]+$/.test(x.dhcp_remain_lease)))throw Error('Invalid lease table');
    if((this._leaseEpoch||0)===epoch){this.dhcp_allocation=r.data;this.leaseState=r.data.length?"observed":"empty";}
  }).catch(()=>{if((this._leaseEpoch||0)===epoch){this.dhcp_allocation=[];this.leaseState="unavailable";}}).finally(()=>{if(this._leaseRequest===request)this._leaseRequest=null;});
  this._leaseRequest=request;return request;
},
invalidateLeaseRead:function(){
  this._leaseEpoch=(this._leaseEpoch||0)+1;this._leaseRequest=null;this.dhcp_allocation=[];this.leaseState="unavailable";
}
