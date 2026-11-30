({
 data(){return {loaded:false,busy:false,enabled:false,hour:'3',minute:'0',days:[0,1,2,3,4,5,6],revision:'',status:''};},
 created(){this.refresh();},
 methods:{
  refresh(){
   if(this.busy)return;
   this.busy=true;this.loaded=false;this.revision='';
   return this.$req.get('/webapi?op=getAutoreboot').then(x=>{
    if(!x||x.code!=='1'||!['0','1'].includes(x.enabled)||!/^(?:[0-9a-f]{64})?$/.test(x.revision)||!/^([0-6],)*[0-6]$/.test(x.weekdays)||!/^([0-9]|1[0-9]|2[0-3])$/.test(x.hour)||!/^([0-9]|[1-5][0-9])$/.test(x.minute))throw Error('Invalid schedule');
    const days=x.weekdays.split(',').map(Number);
    if(new Set(days).size!==days.length || (x.enabled==='1'&&!x.revision))throw Error('Invalid schedule');
    this.enabled=x.enabled==='1';this.hour=x.hour;this.minute=x.minute;this.days=days;this.revision=x.revision;this.loaded=true;this.status='Schedule read.';
   }).catch(()=>{this.status='Schedule unavailable.';}).finally(()=>{this.busy=false;});
  },
  save(){
   if(!this.loaded||this.busy||!this.days.length||new Set(this.days).size!==this.days.length||this.days.some(d=>!Number.isInteger(d)||d<0||d>6)||!/^([0-9]|1[0-9]|2[0-3])$/.test(this.hour)||!/^([0-9]|[1-5][0-9])$/.test(this.minute))return;
   if(!window.confirm(this.enabled?'Enable recurring router reboot at the specified local router time?':'Disable scheduled reboot?'))return;
   this.busy=true;this.loaded=false;
   const body={enabled:this.enabled?'1':'0',hour:this.hour,minute:this.minute,weekdays:this.days.slice().sort((a,b)=>a-b).join(','),revision:this.revision,confirmation:this.enabled?'ENABLE_SCHEDULED_REBOOT':'DISABLE_SCHEDULED_REBOOT'};
   return this.$req.post('/webapi?op=setAutoreboot',body).then(x=>{
    if(!x||x.code!=='1')throw Error('Save rejected');
    this.status='Saved. Refresh to verify schedule.';
   }).catch(()=>{this.status='Save unconfirmed. Refresh before retrying.';}).finally(()=>{this.busy=false;});
  }
 },
 render(h){
  const locked=this.busy||!this.loaded;
  return h('div',{staticClass:'form-wrap mb20'},[
   h('h2','Scheduled reboot'),h('p','Optional, disabled by default. Uses router local time. Saving does not reboot immediately.'),
   h('label',[h('input',{attrs:{type:'checkbox',disabled:locked},domProps:{checked:this.enabled},on:{change:e=>{this.enabled=e.target.checked;}}}),' Enable schedule']),
   ...[['hour',23],['minute',59]].map(([key,max])=>h('label',[key+' ',h('input',{attrs:{type:'number',min:0,max,disabled:locked},domProps:{value:this[key]},on:{input:e=>{this[key]=e.target.value;}}})])),
   h('div',['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].map((label,i)=>h('label',[h('input',{attrs:{type:'checkbox',disabled:locked},domProps:{checked:this.days.includes(i)},on:{change:e=>{this.days=e.target.checked?this.days.concat([i]):this.days.filter(n=>n!==i);}}}),label]))),
   h('button',{attrs:{type:'button',disabled:locked},on:{click:this.save}},'Save schedule'),
   h('button',{attrs:{type:'button',disabled:this.busy},on:{click:this.refresh}},'Refresh'),
   h('p',{attrs:{role:'status'}},this.status)
  ]);
 }
})
