({
 data(){return {expected:null,cap:null,value:'auto',busy:false,message:'',generation:0};},
 created(){this.refresh();},
 activated(){if(this.expected===null&&!this.busy)this.refresh();},
 deactivated(){this.invalidate();},
 beforeDestroy(){this.invalidate();},
 methods:{
  invalidate(){this.generation++;this.expected=null;this.cap=null;this.busy=false;},
  refresh(){
   if(this.busy)return;
   this.invalidate();const generation=this.generation;this.busy=true;this.message='';
   return Promise.resolve().then(()=>this.$req.get('/webapi?op=get_wifi_power')).then(r=>{
    if(generation!==this.generation)return;
    if(!r||r.code!=='1'||! /^(auto|[1-9]|1[0-9]|20)$/.test(r.configured||'')||r.live_power_verified!=='false'||!['',null,undefined].includes(r.safe_max_dbm)&&! /^[1-9]$|^1[0-9]$|^20$/.test(r.safe_max_dbm))throw Error('Invalid power information');
    this.expected=r.configured;this.value=r.configured;this.cap=r.safe_max_dbm?Number(r.safe_max_dbm):null;
    this.message='Configured value only; live RF power is not verified.';
   }).catch(()=>{if(generation===this.generation)this.message='Power status unavailable. Refresh before changes.';}).finally(()=>{if(generation===this.generation)this.busy=false;});
  },
  save(){
   if(this.busy||this.expected===null)return;
   const value=this.value;
   if(value!=='auto'&&(! /^(?:[1-9]|1[0-9]|20)$/.test(value)||this.cap===null||Number(value)>this.cap)){this.message='Power exceeds available safe cap.';return;}
   if(!window.confirm('Save Wi-Fi power for next manual activation? No automatic restart.'))return;
   const expected=this.expected;this.invalidate();const generation=this.generation;this.busy=true;
   return Promise.resolve().then(()=>this.$req.post('/webapi?op=set_wifi_power',{dbm:value,expected,confirmation:'SAVE_TXPOWER_NEXT_BOOT'})).then(r=>{
    if(!r||r.code!=='1'||r.apply_state!=='pending_manual_activation')throw Error('Unconfirmed');
    if(generation===this.generation)this.message='Saved for next manual activation. Refresh before changing again.';
   }).catch(()=>{if(generation===this.generation)this.message='Change not confirmed. Refresh before retrying.';}).finally(()=>{if(generation===this.generation)this.busy=false;});
  }
 },
 render(h){
  const locked=this.busy||this.expected===null;
  return h('div',{staticClass:'form-wrap mb20'},[
   h('h2','2.4 GHz transmit power'),h('p','Configured: '+(this.expected??'unknown')+'; safe cap: '+(this.cap??'unknown')+' dBm. Live RF power not verified.'),
   h('label',['Power (auto or dBm) ',h('input',{attrs:{type:'text',maxlength:4,disabled:locked},domProps:{value:this.value},on:{input:e=>{this.value=e.target.value;}}})]),
   h('button',{attrs:{type:'button',disabled:locked},on:{click:this.save}},'Save for next manual activation'),
   h('button',{attrs:{type:'button',disabled:this.busy},on:{click:this.refresh}},'Refresh'),
   h('p',{attrs:{role:'status'}},this.message)
  ]);
 }
})
