refreshPppoeStatus:function(){
 var t=this;
 if(t._pppoeRead)return t._pppoeRead;
 var epoch=t._pppoeEpoch||0;
 t.pppoe_status="Checking";t.pppoe_observed_ip="";t.pppoe_busy=true;
 var current=function(){return (t._pppoeEpoch||0)===epoch};
 var pending=Promise.resolve().then(function(){if(!current())return null;return t.$req.get("/webapi?op=get_pppoe_status")}).then(function(r){
  if(!current())return;
  var labels={connected:"Session connected",disconnected:"Disconnected",connecting:"Connecting",not_configured:"Not configured",pending_activation:"Pending manual activation",link_up_no_ipv4:"Link up; no IPv4"};
  if(!r||r.code!=="1"||!Object.prototype.hasOwnProperty.call(labels,r.state)||r.internet_verified!=="false"||
     r.pppoe_status!==(r.state==="connected"?"1":"0")||!/^[0-9a-f]{64}$/.test(r.revision||"")||typeof r.ipv4!=="string")throw Error("Status unavailable");
  if(r.state==="connected"){
   var ip=r.ipv4.split(".");
   if(ip.length!==4||ip.some(function(x){return !/^(0|[1-9][0-9]{0,2})$/.test(x)||Number(x)>255})||r.ipv4==="0.0.0.0")throw Error("Invalid IPv4");
  }else if(r.ipv4!=="")throw Error("Stale IPv4");
  t.pppoe_status=labels[r.state];t.pppoe_observed_ip=r.ipv4;
 }).catch(function(){if(current()){t.pppoe_status="Status unavailable";t.pppoe_observed_ip=""}}).finally(function(){if(t._pppoeRead===pending){t._pppoeRead=null;t.pppoe_busy=false}});
 t._pppoeRead=pending;return pending;
},
invalidatePppoeStatus:function(){
 this._pppoeEpoch=(this._pppoeEpoch||0)+1;
 this._pppoeRead=null;this.pppoe_busy=false;this.pppoe_status="Not checked";this.pppoe_observed_ip="";
}
