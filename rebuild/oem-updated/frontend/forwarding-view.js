(function(kind){
 const dmz=kind==='dmz', read=dmz?'get_dmz':'get_redirect_dnat', write=dmz?'set_dmz':'set_redirect_dnat';
 const flag=x=>x==='0'||x==='1';
 const ip=x=>typeof x==='string'&&x.split('.').length===4&&x.split('.').every(p=>/^(0|[1-9][0-9]{0,2})$/.test(p)&&Number(p)<=255);
 const port=x=>typeof x==='string'&&/^[1-9][0-9]{0,4}$/.test(x)&&Number(x)<=65535;
 const owned=x=>x&&x.editable==='1'&&['tcp','udp'].includes(x.proto)&&port(x.src_dport)&&port(x.dest_port)&&ip(x.dest_ip)&&x.src==='wan'&&x.dest==='lan'&&x.name==='veci_port_'+x.proto+'_'+x.src_dport;
 function decode(r){
  if(!r||r.code!=='1')throw Error('Unavailable');
  if(dmz){
   if(!flag(r.enabled)||(r.ipaddr!==''&&!ip(r.ipaddr))||(r.enabled==='1'&&(!ip(r.ipaddr)||r.sport!=='1-65535'))||(r.enabled==='0'&&r.sport!==''))throw Error('Invalid DMZ inventory');
   return {enabled:r.enabled,ipaddr:r.ipaddr,sport:r.sport};
  }
  if(!/^[0-9a-f]{64}$/.test(r.revision||'')||!Array.isArray(r.data)||r.data.length>128||r.data.some(x=>!x||!flag(x.editable)||!flag(x.enabled)||typeof x.name!=='string'||(x.editable==='1'&&!owned(x))))throw Error('Invalid forwarding inventory');
  return {revision:r.revision,rows:r.data};
 }
 return {
  data(){return {active:true,epoch:0,busy:false,snapshot:null,enabled:'0',address:'',from:'',to:'',proto:'tcp',message:''};},
  created(){this.refresh();}, activated(){if(!this.active){this.active=true;this.refresh();}},
  deactivated(){this.leave();},beforeDestroy(){this.leave();},
  methods:{
   leave(){this.active=false;this.epoch++;this.snapshot=null;this.message='';this.busy=false;},
   async refresh(){
    if(!this.active||this.busy)return;
    this.snapshot=null;this.busy=true;const epoch=++this.epoch;
    try{const x=decode(await this.$req.get('/webapi?op='+read));if(epoch!==this.epoch)return;
     this.snapshot=x;if(dmz){this.address=x.ipaddr;this.enabled=x.enabled;}
     this.message='Managed configuration observed; packet enforcement not verified.';
    }catch(e){if(epoch===this.epoch)this.message='Inventory unavailable. Refresh before changes.';}
    finally{if(epoch===this.epoch)this.busy=false;}
   },
   save(){
    if(dmz){
     if(!flag(this.enabled)||(this.enabled==='1'&&!ip(this.address)))return;
     const body=this.enabled==='1'?{enabled:'1',ipaddr:this.address,sport:'1-65535',confirmation:'ENABLE_DMZ_'+this.address}:{enabled:'0',confirmation:'DISABLE_DMZ'};
     return this.change(body,this.enabled==='1'?'Expose all supported WAN ports to this LAN host?':'Disable the managed DMZ?',x=>body.enabled==='0'?x.enabled==='0'&&x.ipaddr==='':x.enabled==='1'&&x.ipaddr===body.ipaddr);
    }
    if(!ip(this.address)||!port(this.from)||!port(this.to)||!['tcp','udp'].includes(this.proto))return;
    const body={action:'ADD_FORWARD',src:'wan',dest:'lan',enabled:'1',proto:this.proto,src_dport:this.from,dest_port:this.to,dest_ip:this.address,confirmation:'FORWARD_'+this.from};
    return this.change(body,'Add a WAN to LAN port forwarding rule?',x=>x.rows.some(r=>owned(r)&&r.proto===body.proto&&r.src_dport===body.src_dport&&r.dest_port===body.dest_port&&r.dest_ip===body.dest_ip&&r.enabled==='1'));
   },
   remove(row){
    if(dmz||!this.snapshot||!this.snapshot.rows.includes(row)||!owned(row))return;
    const name=row.name;
    return this.change({action:'DELETE_FORWARD',name,confirmation:'DELETE_'+name},'Remove this managed forwarding rule?',x=>!x.rows.some(r=>r.name===name));
   },
   async change(body,question,verify){
    if(!this.active||this.busy||!this.snapshot||!window.confirm(question))return;
    const expected=this.snapshot;this.snapshot=null;this.busy=true;const epoch=++this.epoch;
    try{
     const now=decode(await this.$req.get('/webapi?op='+read));
     if(epoch!==this.epoch)return;
     // Pre-submit inventory check, not a claim of atomic CAS at the backend.
     if(JSON.stringify(now)!==JSON.stringify(expected))throw Error('Changed');
     const r=await this.$req.post('/webapi?op='+write,body);
     if(epoch!==this.epoch)return;
     if(!r||r.code!=='1')throw Error('Rejected');
     const observed=decode(await this.$req.get('/webapi?op='+read));
     if(epoch!==this.epoch)return;
     if(!verify(observed))throw Error('Unconfirmed');
     this.snapshot=observed;
     if(dmz){this.address=observed.ipaddr;this.enabled=observed.enabled;}
     this.message='Configuration saved and read back. Packet enforcement not verified.';
    }catch(e){if(epoch===this.epoch)this.message='Change not confirmed. Refresh inventory before retrying.';}
    finally{if(epoch===this.epoch)this.busy=false;}
   }
  },
  render(h){
   const locked=this.busy||!this.snapshot;
   const field=(key,label)=>h('label',[label+' ',h('input',{attrs:{type:'text',disabled:locked},domProps:{value:this[key]},on:{input:e=>{this[key]=e.target.value;}}})]);
   return h('div',{staticClass:'form-wrap mb20'},[
    h('h2',dmz?'Managed DMZ':'Managed IPv4 port forwarding'),
    h('p',dmz?'Only the canonical all-port managed DMZ is supported. Exposes LAN host to WAN.':'Single-port TCP/UDP forwarding. Foreign rules are read-only; edits and ranges are unsupported.'),
    ...(dmz?[h('label',[h('input',{attrs:{type:'checkbox',disabled:locked},domProps:{checked:this.enabled==='1'},on:{change:e=>{this.enabled=e.target.checked?'1':'0';}}}),' Enable managed DMZ']),field('address','LAN address')]:[
     ...(this.snapshot?this.snapshot.rows:[]).map(r=>h('p',[r.name+' '+r.proto+' '+r.src_dport+' → '+r.dest_ip+':'+r.dest_port+' ',h('button',{attrs:{type:'button',disabled:locked||!owned(r)},on:{click:()=>this.remove(r)}},'Remove')])),
     field('from','WAN port'),field('to','LAN port'),field('address','LAN address'),
     h('label',['Protocol ',h('select',{attrs:{disabled:locked},domProps:{value:this.proto},on:{change:e=>{this.proto=e.target.value;}}},['tcp','udp'].map(p=>h('option',{domProps:{value:p}},p)))])
    ]),
    h('button',{attrs:{type:'button',disabled:locked},on:{click:this.save}},dmz?'Save DMZ':'Add forward'),
    h('button',{attrs:{type:'button',disabled:this.busy},on:{click:this.refresh}},'Refresh'),
    h('p',{attrs:{role:'status'}},this.message)
   ]);
  }
 };
})
