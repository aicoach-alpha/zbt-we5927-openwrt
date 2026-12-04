(function(kind){
 const defaults=kind==='defaults',read=defaults?'get_fw_setting':'get_nat_acceleration',write=defaults?'set_fw_setting':'set_nat_acceleration';
 return {
  data(){return {busy:false,revision:'',drop:'1',syn:'1',offload:'0',wan:'',hardware:'',message:'',epoch:0};},
  created(){this.refresh();},
  activated(){if(!this.revision&&!this.busy)this.refresh();},
  deactivated(){this.invalidate();},
  beforeDestroy(){this.invalidate();},
  methods:{
   invalidate(){this.epoch++;this.revision='';this.busy=false;},
   refresh(){
    if(this.busy)return;
    this.invalidate();const epoch=this.epoch;this.busy=true;
    return Promise.resolve().then(()=>this.$req.get('/webapi?op='+read)).then(r=>{
     if(epoch!==this.epoch)return;
     const d=r&&r.data,flag=x=>x==='0'||x==='1';
     if(!r||r.code!=='1'||!/^[0-9a-f]{64}$/.test(r.revision||'')||!d)throw Error('Unavailable');
     if(defaults){if(!flag(d.drop_invalid)||!flag(d.syn_flood)||!['ACCEPT','DROP','REJECT'].includes(d.wan_input))throw Error('Invalid policy');this.drop=d.drop_invalid;this.syn=d.syn_flood;this.wan=d.wan_input;}
     else {if(!flag(d.status)||!['0','1',''].includes(d.hardware_configured))throw Error('Invalid offload');this.offload=d.status;this.hardware=d.hardware_configured;}
     this.revision=r.revision;this.message='Configured values only. Runtime packet behavior not verified.';
    }).catch(()=>{if(epoch===this.epoch){this.revision='';this.message='Configuration unavailable. Refresh before changes.';}}).finally(()=>{if(epoch===this.epoch)this.busy=false;});
   },
   save(){
    const flag=x=>x==='0'||x==='1';
    if(this.busy||!/^[0-9a-f]{64}$/.test(this.revision)||!(defaults?flag(this.drop)&&flag(this.syn):flag(this.offload)))return;
    if(!window.confirm(defaults?'Save supported firewall defaults?':'Change software flow offload? Native policy may reject conflicting rules.'))return;
    const revision=this.revision,body=defaults?{revision,confirmation:'SAVE_FIREWALL_DEFAULTS',drop_invalid:this.drop,syn_flood:this.syn}:{revision,confirmation:'SAVE_SOFTWARE_OFFLOAD',status:this.offload};
    const previousWan=this.wan,previousHardware=this.hardware;
    this.invalidate();const epoch=this.epoch;this.busy=true;
    return Promise.resolve().then(()=>{
     if(epoch!==this.epoch)return;
     return this.$req.post('/webapi?op='+write,body);
    }).then(r=>{
     if(!r||r.code!=='1')throw Error('Unconfirmed');
     if(epoch!==this.epoch)return;
     return this.$req.get('/webapi?op='+read).then(observed=>{
      if(epoch!==this.epoch)return;
      const d=observed&&observed.data;
      if(!observed||observed.code!=='1'||!/^[0-9a-f]{64}$/.test(observed.revision||'')||!d)throw Error('Readback unavailable');
      if(defaults){
       if(d.drop_invalid!==body.drop_invalid||d.syn_flood!==body.syn_flood||d.wan_input!==previousWan)throw Error('Readback mismatch');
       this.drop=d.drop_invalid;this.syn=d.syn_flood;this.wan=d.wan_input;
      }else{
       if(d.status!==body.status||d.hardware_configured!==previousHardware)throw Error('Readback mismatch');
       this.offload=d.status;this.hardware=d.hardware_configured;
      }
      this.revision=observed.revision;this.message='Configuration saved and read back. Runtime packet behavior not verified.';
     });
    }).catch(()=>{if(epoch===this.epoch)this.message='Change not confirmed. Refresh before retrying.';}).finally(()=>{if(epoch===this.epoch)this.busy=false;});
   }
  },
  render(h){
   const locked=this.busy||!this.revision;
   const check=(key,label)=>h('label',[h('input',{attrs:{type:'checkbox',disabled:locked},domProps:{checked:this[key]==='1'},on:{change:e=>{this[key]=e.target.checked?'1':'0';}}}),label]);
   return h('div',{staticClass:'form-wrap mb20'},[
    h('h2',defaults?'Firewall defaults':'Software flow offload'),
    h('p',defaults?'WAN input: '+(this.wan||'unknown')+'. WAN policy, IPv6, ICMP and redirects are not changed here.':'Hardware offload configured: '+(this.hardware||'unknown')+'. Hardware offload is not enabled here.'),
    ...(defaults?[check('drop','Drop invalid packets'),check('syn','SYN flood protection')]:[check('offload','Software flow offload')]),
    h('button',{attrs:{type:'button',disabled:locked},on:{click:this.save}},'Save'),
    h('button',{attrs:{type:'button',disabled:this.busy},on:{click:this.refresh}},'Refresh'),
    h('p',{attrs:{role:'status'}},this.message)
   ]);
  }
 };
})
