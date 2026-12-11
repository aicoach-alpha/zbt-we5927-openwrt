(function(kind){
 const config={
  mac:{title:"MAC access policy",ops:["get_mac_blacklist"],anchor:"mac-refresh"},
  acl:{title:"Managed LAN ACL",ops:["get_acl_rule","get_acl_status"],anchor:"acl-refresh"},
  parent:{title:"Scheduled LAN policy",ops:["get_parents_ctrl_rule","get_parents_ctrl_status"],anchor:"parent-refresh"}
 }[kind];
 const mac=v=>typeof v==="string"&&/^[0-9a-f][02468ace](:[0-9a-f]{2}){5}$/i.test(v)&&v!=="00:00:00:00:00:00";
 const revision=v=>typeof v==="string"&&/^[0-9a-f]{64}$/.test(v);
 const time=v=>typeof v==="string"&&/^([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]$/.test(v);
 function validate(r){
  if(!r||r.code!=="1"||!revision(r.revision))throw Error("Inventory unavailable");
  if(kind==="mac"){
   if(r.scope!=="lan_to_wan"||!Array.isArray(r.mac_blacklist)||r.mac_blacklist.length>16||!r.mac_blacklist.every(mac))throw Error("Invalid MAC inventory");
   const list=r.mac_blacklist.map(v=>v.toLowerCase());
   if(new Set(list).size!==list.length)throw Error("Duplicate MAC");
   return {revision:r.revision,rows:list.map(v=>[v,"Configured block"])};
  }
  if(r.management_scope!=="per_rule"||r.runtime_verified!=="false"||!Array.isArray(r.data)||r.data.length>8||r.rule_count!==r.data.length)throw Error("Invalid inventory");
  if(kind==="acl"&&r.global_acl_switch_supported!=="0")throw Error("Invalid ACL scope");
  if(kind==="parent"&&r.timezone!=="UTC")throw Error("Invalid timezone");
  const seen=new Set(),enabled=r.data.filter(x=>x&&x.enabled==="1").length;
  if(r.enabled_count!==enabled||r[kind==="acl"?"acl_enabled":"parents_ctrl_enabled"]!==(enabled?"1":"0"))throw Error("Inconsistent status");
  const rows=r.data.map(x=>{
   if(!x||typeof x.slot!=="string"||!/^[1-8]$/.test(x.slot)||seen.has(x.slot)||!mac(x.src_mac)||!["0","1"].includes(x.enabled))throw Error("Invalid rule");
   seen.add(x.slot);
   const row=[x.slot,x.src_mac.toLowerCase(),x.enabled==="1"?"Enabled":"Disabled"];
   if(kind==="acl"){
    if(x.src!=="lan"||x.dest!=="wan"||x.target!=="REJECT"||x.data_flow!=="forward"||x.editable!=="1")throw Error("Invalid ACL rule");
   }else{
    const days=typeof x.weekdays==="string"?x.weekdays.split(" "):[];
    if(!time(x.start_time)||!time(x.stop_time)||x.start_time>=x.stop_time||!days.length||new Set(days).size!==days.length||!days.every(v=>["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"].includes(v)))throw Error("Invalid schedule");
    row.push(x.start_time+"–"+x.stop_time+" UTC",days.join(" "));
   }
   return row;
  });
  return {revision:r.revision,rows:rows.sort((a,b)=>a[0].localeCompare(b[0]))};
 }
 return {
  data(){return {rows:[],message:"Not checked",busy:false,epoch:0,active:false}},
  created(){this.openInventory()},
  activated(){this.openInventory()},
  deactivated(){this.closeInventory()},
  beforeDestroy(){this.closeInventory()},
  methods:{
   openInventory(){if(!this.active){this.active=true;return this.refreshInventory()}},
   closeInventory(){this.active=false;this.epoch++;this.busy=false;this.rows=[];this.message="Not checked";this._read=null},
   refreshInventory(){
    if(!this.active)return Promise.resolve();
    if(this._read)return this._read;
    const t=this,e=t.epoch,current=()=>t.active&&t.epoch===e;
    t.rows=[];t.message="Checking";t.busy=true;
    const p=Promise.resolve().then(()=>current()?Promise.all(config.ops.map(op=>t.$req.get("/webapi?op="+op))):[]).then(replies=>{
     if(!current())return;
     const results=replies.map(validate),first=results[0];
     if(!results.every(v=>JSON.stringify(v)===JSON.stringify(first)))throw Error("Configuration changed during observation");
     t.rows=first.rows;t.message=t.rows.length?"Configured rules; packet enforcement not verified.":"No managed rules configured.";
    }).catch(()=>{if(current()){t.rows=[];t.message="Inventory unavailable. Refresh to retry."}}).finally(()=>{if(t._read===p){t._read=null;t.busy=false}});
    t._read=p;return p;
   }
  },
  render(h){
   return h("div",[h("h3",config.title),h("p",{attrs:{role:"status"}},this.message),
    ...this.rows.map(row=>h("p",row.join(" | "))),
    h("button",{attrs:{type:"button",disabled:this.busy},on:{click:this.refreshInventory}},"Refresh"),
    h("p","Manage rules using the native revision-aware controls."),
    h("a",{attrs:{href:"/oem-tools/#"+config.anchor}},"Open native controls")]);
  }
 };
})
