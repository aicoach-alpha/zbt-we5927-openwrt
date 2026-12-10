({
 name:"ttl",
 data:function(){return {revision:"",enabled:false,value:"",runtime:"",localDefault:"",busy:false,error:"",closed:false}},
 methods:{
  refresh:function(){
   var t=this;if(t.closed||t.busy)return Promise.resolve();
   t.busy=true;t.revision="";t.value="";t.enabled=false;t.runtime="";t.localDefault="";t.error="";
   var valid=function(v){return typeof v==="string"&&/^[1-9][0-9]{0,2}$/.test(v)&&Number(v)<=255};
   return Promise.resolve().then(function(){if(!t.closed)return t.$req.get("/webapi?op=get_ttl")}).then(function(r){
    if(t.closed)return;
    if(!r||r.code!=="1"||!/^[0-9a-f]{64}$/.test(r.revision||"")||!["0","1"].includes(r.ttl_enabled)||
       r.scope!=="lan_to_wan_ipv4_forward"||r.packet_verified!=="false"||!valid(r.local_ipv4_default_ttl)||
       !["rule_present","rule_absent","unexpected_rule","configured_not_loaded","unknown"].includes(r.runtime)||
       (r.ttl_enabled==="1"?!valid(r.ttl_cnt):r.ttl_cnt!==""))throw Error("Policy unavailable");
    t.revision=r.revision;t.enabled=r.ttl_enabled==="1";t.value=r.ttl_cnt;t.runtime=r.runtime;t.localDefault=r.local_ipv4_default_ttl;
   }).catch(function(){if(!t.closed)t.error="Policy unavailable. Refresh to retry."}).finally(function(){t.busy=false});
  },
  save:function(){
   var t=this;if(t.closed||t.busy||!/^[0-9a-f]{64}$/.test(t.revision))return Promise.resolve();
   if(t.enabled&&(!/^[1-9][0-9]{0,2}$/.test(t.value)||Number(t.value)>255)){t.error="Invalid TTL";return Promise.resolve()}
   if(!window.confirm("Apply IPv4 forwarding policy? Firewall reload may briefly interrupt connections."))return Promise.resolve();
   var enabled=t.enabled,body={revision:t.revision,ttl_enabled:enabled?"1":"0",ttl_cnt:enabled?t.value:"",confirmation:enabled?"ENABLE_FORWARD_TTL":"DISABLE_FORWARD_TTL"};
   t.revision="";t.busy=true;t.runtime="";t.error="";
   return Promise.resolve().then(function(){if(!t.closed)return t.$req.post("/webapi?op=set_ttl",body)}).then(function(r){
    if(t.closed)return;
    if(!r||r.code!=="1"||r.packet_verified!=="false"||r.runtime!==(enabled?"rule_present":"rule_absent"))throw Error("Policy not confirmed");
    return t.$req.get("/webapi?op=get_ttl").then(function(observed){
     if(t.closed)return;
     if(!observed||observed.code!=="1"||observed.scope!=="lan_to_wan_ipv4_forward"||
        !/^[0-9a-f]{64}$/.test(observed.revision||"")||observed.packet_verified!=="false"||
        observed.ttl_enabled!==body.ttl_enabled||observed.ttl_cnt!==body.ttl_cnt||observed.runtime!==r.runtime)
       throw Error("TTL readback mismatch");
     t.runtime=observed.runtime;t.error="Saved policy confirmed by readback. Packet behavior unverified.";
    });
   }).catch(function(){if(!t.closed)t.error="Policy not confirmed. Refresh to retry."}).finally(function(){t.busy=false});
  }
 },
 created:function(){this.refresh()},
 beforeDestroy:function(){this.closed=true;this.revision=""},
 render:function(h){
  var t=this;
  return h("div",[h("h3","IPv4 forwarding TTL policy"),h("p","Configured policy and observed firewall rule are distinct. Packet behavior not verified."),
   h("button",{attrs:{type:"button",disabled:t.busy},on:{click:t.refresh}},"Refresh"),
   h("p","Runtime: "+(t.runtime||"Unknown")+" | Local default: "+(t.localDefault||"Unknown")),
   h("label",[h("input",{attrs:{type:"checkbox",disabled:t.busy||!t.revision},domProps:{checked:t.enabled},on:{change:function(e){t.enabled=e.target.checked}}}),"Enable policy"]),
   h("input",{attrs:{type:"number",min:1,max:255,disabled:t.busy||!t.revision||!t.enabled},domProps:{value:t.value},on:{input:function(e){t.value=e.target.value}}}),
   h("button",{attrs:{type:"button",disabled:t.busy||!t.revision},on:{click:t.save}},"Apply policy"),
   h("p",{attrs:{role:"status"}},t.error)]);
 }
})
