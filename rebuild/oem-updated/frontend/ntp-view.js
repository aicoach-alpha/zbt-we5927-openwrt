({
 data(){return {snapshot:null,primary:'',secondary:'',busy:false,epoch:0,message:''};},
 created(){this.refresh();},
 activated(){if(!this.snapshot&&!this.busy)this.refresh();},
 deactivated(){this.invalidate();},
 beforeDestroy(){this.invalidate();},
 methods:{
  invalidate(){this.epoch++;this.message='';this.snapshot=null;this.primary='';this.secondary='';this.busy=false;},
  refresh(){
   if(this.busy)return;
   this.invalidate();const epoch=this.epoch;this.busy=true;
   return Promise.resolve().then(()=>{if(epoch===this.epoch)return this.$req.get('/webapi?op=get_ntp');}).then(r=>{
    if(epoch!==this.epoch)return;
    const flag=v=>v==='0'||v==='1';
    if(!r||r.code!=='1'||!flag(r.enable_ntp_client)||!flag(r.enable_ntp_server)||typeof r.timezone!=='string'||!r.timezone||typeof r.server_primary!=='string'||typeof r.server_secondary!=='string')throw Error('Invalid NTP state');
    this.snapshot={client:r.enable_ntp_client,server:r.enable_ntp_server,timezone:r.timezone};this.primary=r.server_primary;this.secondary=r.server_secondary;
    this.message='Configured values only; time synchronization not verified.';
   }).catch(()=>{if(epoch===this.epoch)this.message='NTP configuration unavailable. Refresh before changes.';}).finally(()=>{if(epoch===this.epoch)this.busy=false;});
  },
  save(){
   const valid=s=>typeof s==='string'&&s.length<=253&&s.split('.').every(x=>/^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$/.test(x));
   if(this.busy||!this.snapshot||!valid(this.primary)||(this.secondary&&!valid(this.secondary)))return;
   if(!window.confirm('Save NTP servers and enable the native time client?'))return;
   const body={server_primary:this.primary,server_secondary:this.secondary,enable_ntp_client:'1',enable_ntp_server:this.snapshot.server,timezone:this.snapshot.timezone};
   this.invalidate();const epoch=this.epoch;this.busy=true;
   return Promise.resolve().then(()=>{if(epoch!==this.epoch)return null;return this.$req.post('/webapi?op=set_ntp',body);}).then(r=>{
    if(epoch!==this.epoch)return;
    if(!r||r.code!=='1')throw Error('Unconfirmed');
    return this.$req.get('/webapi?op=get_ntp').then(observed=>{
     if(epoch!==this.epoch)return;
     if(!observed||observed.code!=='1'||Object.keys(body).some(k=>observed[k]!==body[k]))throw Error('Readback mismatch');
     this.snapshot={client:observed.enable_ntp_client,server:observed.enable_ntp_server,timezone:observed.timezone};
     this.primary=observed.server_primary;this.secondary=observed.server_secondary;
     this.message='Configuration saved and read back. Time synchronization not verified.';
    });
   }).catch(()=>{if(epoch===this.epoch)this.message='Change not confirmed. Refresh before retrying.';}).finally(()=>{if(epoch===this.epoch)this.busy=false;});
  }
 },
 render(h){
  const s=this.snapshot,locked=this.busy||!s;
  const field=(key,label)=>h('label',[label+' ',h('input',{attrs:{type:'text',maxlength:253,disabled:locked},domProps:{value:this[key]},on:{input:e=>{this[key]=e.target.value;}}})]);
  return h('div',{staticClass:'form-wrap mb20'},[
   h('h2','Network time configuration'),
   h('p','Timezone: '+(s?s.timezone:'unknown')+'; server mode: '+(s?s.server:'unknown')+'; client: '+(s?s.client:'unknown')+'. Timezone and server mode are read-only. Saving enables the native client.'),
   field('primary','Primary server'),field('secondary','Secondary server (optional)'),
   h('button',{attrs:{type:'button',disabled:locked},on:{click:this.save}},'Save NTP servers'),
   h('button',{attrs:{type:'button',disabled:this.busy},on:{click:this.refresh}},'Refresh'),
   h('p',{attrs:{role:'status'}},this.message)
  ]);
 }
})
