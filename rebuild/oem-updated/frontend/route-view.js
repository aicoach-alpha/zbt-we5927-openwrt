({
 data(){return {active:true,epoch:0,busy:false,revision:'',rows:[],interfaces:[],name:'',target:'',mask:'255.255.255.0',iface:'wan',gateway:'',message:''};},
 created(){this.refresh();},
 activated(){if(!this.active){this.active=true;if(!this.busy)this.refresh();}},
 deactivated(){this.leave();},
 beforeDestroy(){this.leave();},
 methods:{
  leave(){
   this.active=false;this.epoch++;this._reading=null;this.revision='';this.rows=[];this.interfaces=[];this.message='';
  },
  refresh(){
   if(!this.active)return;
   if(this._reading)return this._reading;
   const epoch=this.epoch;
   this.revision='';this.rows=[];this.interfaces=[];
   const p=Promise.resolve().then(()=>{if(this.epoch===epoch)return this.$req.get('/webapi?op=get_static_route');}).then(r=>{
    if(this.epoch!==epoch)return;
    if(!r||r.code!=='1'||!/^[0-9a-f]{64}$/.test(r.revision||'')||!Array.isArray(r.data)||!Array.isArray(r.interface_list))throw Error('Invalid route inventory');
    if(!r.data.every(x=>x&&typeof x.name==='string'&&typeof x.target==='string')||!r.interface_list.every(x=>typeof x==='string'))throw Error('Invalid route inventory');
    this.rows=r.data;this.interfaces=r.interface_list;this.revision=r.revision;
   }).catch(()=>{if(this.epoch===epoch)this.message='Route inventory unavailable. Refresh before changes.';}).finally(()=>{if(this._reading===p)this._reading=null;});
   this._reading=p;return p;
  },
  save(){
   if(!/^[A-Za-z0-9_]{1,24}$/.test(this.name)||!this.interfaces.includes(this.iface))return;
   return this.change({name:this.name,target:this.target,netmask:this.mask,interface:this.iface,gateway:this.gateway,confirmation:'SAVE_ROUTE'},'Save managed IPv4 route for next manual activation?');
  },
  remove(row){
   if(!this.rows.includes(row)||row.editable!=='true'||!/^veci2_route_[A-Za-z0-9_]{1,24}$/.test(row.name)||row.table!=='254')return;
   return this.change({name:row.name,name_delete:'1',confirmation:'DELETE_ROUTE'},'Remove selected managed route for next manual activation?');
  },
  change(body,question){
   if(!this.active||this.busy||this._reading||!/^[0-9a-f]{64}$/.test(this.revision)||!window.confirm(question))return;
   const revision=this.revision,epoch=this.epoch;this.revision='';this.busy=true;this.message='';
   return Promise.resolve().then(()=>{if(this.epoch===epoch)return this.$req.post('/webapi?op=set_static_route',{...body,revision});}).then(r=>{
    if(this.epoch!==epoch)return;
    if(!r||r.code!=='1')throw Error('Unconfirmed');
    this.message='Configuration accepted; runtime route not verified.';return this.refresh();
   }).catch(()=>{if(this.epoch!==epoch)return;this.revision='';this.message='Route change not confirmed. Refresh before retrying.';}).finally(()=>{this.busy=false;if(this.active&&this.epoch!==epoch)return this.refresh();});
  }
 },
 render(h){
  const locked=this.busy||!this.revision;
  const field=(key,label)=>h('label',[label+' ',h('input',{attrs:{disabled:locked,type:'text'},domProps:{value:this[key]},on:{input:e=>{this[key]=e.target.value;}}})]);
  return h('div',{staticClass:'form-wrap mb20'},[
   h('h2','Managed IPv4 routes'),h('p','Main table only. Policy routes and custom metrics are not editable here. Changes require manual activation.'),
   ...this.rows.map(r=>h('p',[r.name+' '+r.target+' / '+r.netmask+' via '+(r.gateway||'direct')+' ('+r.interface+') ',h('button',{attrs:{type:'button',disabled:locked||r.editable!=='true'||r.table!=='254'},on:{click:()=>this.remove(r)}},'Remove')])),
   field('name','Name'),field('target','Network'),field('mask','Netmask'),field('gateway','Gateway'),
   h('label',['Interface ',h('select',{attrs:{disabled:locked},domProps:{value:this.iface},on:{change:e=>{this.iface=e.target.value;}}},this.interfaces.map(x=>h('option',{domProps:{value:x}},x)))]),
   h('button',{attrs:{type:'button',disabled:locked},on:{click:this.save}},'Save route'),
   h('button',{attrs:{type:'button',disabled:this.busy},on:{click:this.refresh}},'Refresh'),
   h('p',{attrs:{role:'status'}},this.message)
  ]);
 }
})
