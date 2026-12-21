({
 data(){return {snapshot:null,interval:'',busy:false,epoch:0,message:''};},
 created(){this.refresh();},
 activated(){if(!this.snapshot&&!this.busy)this.refresh();},
 deactivated(){this.invalidate();},
 beforeDestroy(){this.invalidate();},
 methods:{
  invalidate(){this.epoch++;this.snapshot=null;this.interval='';this.busy=false;},
  refresh(){
   if(this.busy)return;
   this.invalidate();const epoch=this.epoch;this.busy=true;this.message='';
   return Promise.resolve().then(()=>epoch===this.epoch && this.$req.get('/webapi?op=get_netwatchdog')).then(r=>{
    if(epoch!==this.epoch)return;
    const d=r&&r.data;
    if(!r||r.code!=='1'||!d||d.action!=='lte_recovery'||d.detect_host2!==''||typeof d.detect_host1!=='string'||!d.detect_host1||!/^(?:[5-9]|[1-9][0-9]|1[01][0-9]|120)$/.test(d.detect_itv)||!/^(?:[2-9]|1[0-9]|20)$/.test(d.fail_threshold))throw Error('Invalid monitor state');
    this.snapshot={host:d.detect_host1,interval:d.detect_itv,threshold:d.fail_threshold};
    this.interval=d.detect_itv;this.message='Configured monitor policy only; recovery not verified.';
   }).catch(()=>{if(epoch===this.epoch)this.message='Monitor unavailable. Refresh before changing.';}).finally(()=>{if(epoch===this.epoch)this.busy=false;});
  },
  save(){
   if(this.busy||!this.snapshot||!/^(?:[5-9]|[1-9][0-9]|1[01][0-9]|120)$/.test(this.interval))return;
   if(!window.confirm('Save LTE recovery monitor interval?'))return;
   const body={detect_itv:this.interval,expected:this.snapshot.interval,detect_host1:this.snapshot.host,detect_host2:'',action:'lte_recovery'};
   this.invalidate();const epoch=this.epoch;this.busy=true;
   return Promise.resolve().then(()=>epoch===this.epoch && this.$req.post('/webapi?op=set_netwatchdog',body)).then(r=>{
    if(!r||r.code!=='1')throw Error('Unconfirmed');
    if(epoch===this.epoch)this.message='Monitor configuration accepted. Refresh to read back; physical recovery not verified.';
   }).catch(()=>{if(epoch===this.epoch)this.message='Change not confirmed. Refresh before retrying.';}).finally(()=>{if(epoch===this.epoch)this.busy=false;});
  }
 },
 render(h){
  const s=this.snapshot,locked=this.busy||!s;
  return h('div',{staticClass:'form-wrap mb20'},[
   h('h2','LTE network recovery monitor'),
   h('p','Host: '+(s?s.host:'unknown')+'; failure threshold: '+(s?s.threshold:'unknown')+'. Only native LTE recovery is supported.'),
   h('label',['Interval (5–120 seconds) ',h('input',{attrs:{type:'text',maxlength:3,disabled:locked},domProps:{value:this.interval},on:{input:e=>{this.interval=e.target.value;}}})]),
   h('button',{attrs:{type:'button',disabled:locked},on:{click:this.save}},'Save interval'),
   h('button',{attrs:{type:'button',disabled:this.busy},on:{click:this.refresh}},'Refresh'),
   h('p',{attrs:{role:'status'}},this.message)
  ]);
 }
})
