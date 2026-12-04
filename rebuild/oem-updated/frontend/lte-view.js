({
 props:['id','type','options'],
 data(){return {busy:false,loaded:false,generation:0,wasDeactivated:false,refreshOnReturn:false,policy:null,netSignal:[],netStatus:[],pollTimer:null,logs:'',apn:'',message:''};},
 created(){this.refresh();},
 mounted(){this.startPolling();},
 activated(){this.startPolling();if(!this.wasDeactivated)return;this.wasDeactivated=false;if(!this.loaded){if(this.busy)this.refreshOnReturn=true;else this.refresh();}},
 deactivated(){this.wasDeactivated=true;this.stopPolling();this.refreshOnReturn=false;this.invalidate();},
 beforeDestroy(){this.stopPolling();this.refreshOnReturn=false;this.invalidate();},
 methods:{
  /*__LTE_POLL_METHODS__*/
  startPolling(){if(this.pollTimer===null)this.pollTimer=setInterval(()=>{if(this.loaded&&!this.busy){this.get_signal();this.get_status();}},5000);},
  stopPolling(){if(this.pollTimer!==null)clearInterval(this.pollTimer);this.pollTimer=null;},
  transferSignal(x){return x;},formatByte(x){return x;},formatDuration(x){return x;},
  invalidate(){this.generation++;this.loaded=false;this.policy=null;this.invalidateLtePoll();this.logs='';this.apn='';},
  finishRequest(){
   this.busy=false;
   if(this.refreshOnReturn){this.refreshOnReturn=false;return this.refresh();}
  },
  refresh(){
   if(this.busy)return;
   this.invalidate();const epoch=this.generation;this.busy=true;this.message='';
   return Promise.all(['get_4g','get_module_signal','get_module_status','get_4g_log'].map(op=>this.$req.get('/webapi?op='+op))).then(rows=>{
    if(epoch!==this.generation)return;
    if(rows.some(r=>!r||r.code!=='1'))throw Error('LTE status unavailable');
    const [p,s,l,g]=rows,policy=p.data,signal=Array.isArray(s.data)&&s.data.length===1?s.data[0]:null,link=Array.isArray(l.data)&&l.data.length===1?l.data[0]:null;
    if(!policy||policy.apn_scope!=='shared'||typeof policy.apn!=='string'||!['SIM1','SIM2'].includes(policy.sim_set)||!['0','1'].includes(policy.switch_sim_enabled))throw Error('Invalid LTE policy');
    if(!signal||!['SIM1','SIM2'].includes(signal.module_sim)||signal.imei!==''||signal.iccid!==''||!/^(-[0-9]{1,3})?$/.test(signal.signal))throw Error('Invalid modem status');
    if(!link||link.ifname!=='usb0'||!/^\d+$/.test(link.rxall)||!/^\d+$/.test(link.txall)||typeof link.host!=='string')throw Error('Invalid LTE link');
    if(typeof g.content!=='string'||g.content.length>16000)throw Error('Invalid LTE log');
    this.policy={apn:policy.apn,slot:policy.sim_set,failover:policy.switch_sim_enabled==='1'};
    this.netSignal=[{module_sim:signal.module_sim,signal:signal.signal,operator:signal.operator,net_type:signal.net_type}];
    this.netStatus=[{host:'usb0/'+link.host,rxall:link.rxall,txall:link.txall}];this.logs=g.content;this.apn=policy.apn;this.loaded=true;
   }).catch(()=>{if(epoch===this.generation)this.message='LTE status unavailable. Refresh before changing settings.';}).finally(()=>this.finishRequest());
  },
  change(kind,value){
   if(!this.loaded||this.busy||!this.policy)return;
   let op='set_4g',body,question;
   if(kind==='apn'){
    if(typeof value!=='string'||! /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/.test(value))return;
    body={action:'SET_APN',apn:value};question='Save the shared APN? This changes the native modem configuration.';
   }else if(kind==='failover'&&typeof value==='boolean'){
    body={action:value?'ENABLE_FAILOVER':'DISABLE_FAILOVER'};question='Change automatic SIM failover policy?';
   }else if(kind==='sim'&&['1','2'].includes(value)){
    if(this.policy.slot==='SIM'+value)return;
    op='set_4g_sim';body={slot:value,confirmation:'SWITCH_SIM_'+value};question='Switch physical SIM to slot '+value+'? LTE connectivity may be interrupted.';
   }else return;
   if(!window.confirm(question))return;
   this.invalidate();const epoch=this.generation;this.busy=true;this.message='';
   return this.$req.post('/webapi?op='+op,body).then(r=>{
    if(!r||r.code!=='1')throw Error('Change unconfirmed');
    if(epoch===this.generation)this.message='Native change accepted. Refresh and verify LTE connectivity; Internet access not proven.';
   }).catch(()=>{if(epoch===this.generation)this.message='Change unconfirmed. Refresh before retrying.';}).finally(()=>this.finishRequest());
  }
 },
 render(h){
  const p=this.policy,s=this.netSignal[0],l=this.netStatus[0],locked=!this.loaded||this.busy;
  return h('div',{staticClass:'form-wrap mb20'},[
   h('h2','LTE — one modem, two SIM slots'),
   h('p','Configured slot: '+(p?p.slot:'unknown')+'; observed slot: '+(s?s.module_sim:'unknown')),
   h('p','Operator: '+(s?s.operator:'unknown')+'; technology: '+(s?s.net_type:'unknown')+'; signal dBm: '+(s&&s.signal?s.signal:'unknown')),
   h('p','USB address: '+(l?l.host:'unknown')+'; RX/TX bytes: '+(l?l.rxall+' / '+l.txall:'unknown')+'. Internet status not verified.'),
   h('label',['Shared APN ',h('input',{attrs:{type:'text',maxlength:100,disabled:locked},domProps:{value:this.apn},on:{input:e=>{this.apn=e.target.value;}}})]),
   h('button',{attrs:{type:'button',disabled:locked},on:{click:()=>this.change('apn',this.apn)}},'Save APN'),
   h('button',{attrs:{type:'button',disabled:locked},on:{click:()=>p&&this.change('failover',!p.failover)}},p&&p.failover?'Disable failover':'Enable failover'),
   ...['1','2'].map(n=>h('button',{attrs:{type:'button',disabled:locked||p&&p.slot==='SIM'+n},on:{click:()=>this.change('sim',n)}},'Switch SIM '+n)),
   h('button',{attrs:{type:'button',disabled:this.busy},on:{click:this.refresh}},'Refresh'),
   h('p',{attrs:{role:'status'}},this.message),h('pre',this.logs)
  ]);
 }
})
