get_wifi_client:function(){return this.readInventory("wifi")},
get_arp:function(){return this.readInventory("arp")},
readInventory:function(kind){
 var t=this;
 if(!t._inventoryActive||!["wifi","arp"].includes(kind))return Promise.resolve();
 var reads=t._inventoryReads||(t._inventoryReads={});
 if(kind==="wifi"&&t._policyPending)return Promise.resolve();
 if(reads[kind])return reads[kind];
 var policyVersion=t._policyVersion,epoch=t._inventoryEpoch||0,wifi=kind==="wifi",current=function(){return t._inventoryActive&&(t._inventoryEpoch||0)===epoch&&(!wifi||policyVersion===t._policyVersion)};
 var validIp=function(v){return typeof v==="string"&&v.split(".").length===4&&v.split(".").every(function(x){return /^(0|[1-9][0-9]{0,2})$/.test(x)&&Number(x)<=255})&&v!=="0.0.0.0"};
 var validMac=function(v){return typeof v==="string"&&/^[0-9a-f][02468ace](:[0-9a-f]{2}){5}$/i.test(v)&&v!=="00:00:00:00:00:00"};
 var clear=function(){if(wifi){t.client_list=[];t.client_show="0";t.client_status="Wi-Fi inventory unavailable"}else{t.arp_list=[];t.arp_status="ARP inventory unavailable"}};
 var pending=Promise.resolve().then(function(){
  if(!current())return null;
  return t.$req.get(wifi?"/webapi?op=get_wifi_client":"/webapi?op=get_arp",{timeout:8000});
 }).then(function(r){
  if(!current())return;
  if(!r||r.code!=="1"||!Array.isArray(r.list)||r.list.length>(wifi?128:512))throw Error("Invalid inventory");
  if(wifi&&(r.device_table!=="1"||r.policy_scope!=="owned_mac_blacklist_only"||typeof r.revision!=="string"||!/^[0-9a-f]{64}$/.test(r.revision||"")))throw Error("Invalid client scope");
  var seen=new Set();
  var rows=r.list.map(function(x){
   if(!x||!validMac(x.macaddr)||(!validIp(x.ipaddr)&&(!wifi||x.ipaddr!=="")))throw Error("Invalid address");
   var mac=x.macaddr.toLowerCase(),key=wifi?mac:x.ipaddr;
   if(seen.has(key))throw Error("Duplicate inventory row");seen.add(key);
   if(!wifi){if(x.interface!=="br-lan")throw Error("Foreign neighbour");return {macaddr:mac,ipaddr:x.ipaddr,interface:x.interface}}
   if(typeof x.wifi_type_ssid!=="string"||!x.wifi_type_ssid.startsWith("2.4G/")||x.wifi_type_ssid.length<=5||x.wifi_type_ssid.length>37||
      !["ACCEPT","REJECT"].includes(x.operation)||x.operation_scope!=="lan_to_wan"||x.runtime_verified!=="false"||x.revision!==r.revision)throw Error("Invalid client scope");
   return {macaddr:mac,ipaddr:x.ipaddr,interface:x.wifi_type_ssid,operation:x.operation,revision:x.revision,rssi:"",rssi1:"",RX:"",bandwidth:""};
  });
  if(wifi){t.client_list=rows;t.client_show="1";t.client_status=rows.length?"Observed Wi-Fi clients; WAN policy runtime not verified":"No Wi-Fi clients observed"}
  else{t.arp_list=rows;t.arp_status=rows.length?"Observed LAN neighbours (ARP cache)":"No LAN neighbours observed"}
 }).catch(function(){if(current())clear()}).finally(function(){if(reads[kind]===pending)delete reads[kind]});
 reads[kind]=pending;return pending;
},
applyClientPolicy:async function(row){
 if(!this._inventoryActive||this._policyPending||!row||!this.client_list.includes(row))return;
 const block=row.operation==="ACCEPT";
 if(!block&&row.operation!=="REJECT")return;
 if(!window.confirm(block?"Block this client from WAN? Software flow offload will be disabled.":"Remove this client from the WAN block list?"))return;
 const epoch=this._inventoryEpoch;
 this._policyPending=true;
 this._policyVersion=(this._policyVersion||0)+1;
 delete this._inventoryReads.wifi;
 this.client_list=[];this.client_show="0";this.client_status="Updating WAN policy";
 try{
  const reply=await this.$req.post("/webapi?op=set_wifi_client",{
   macaddr:row.macaddr,operation:block?"REJECT":"ACCEPT",revision:row.revision,
   confirmation:block?"BLOCK_CLIENT":"UNBLOCK_CLIENT"
  },{timeout:8000});
  if(!reply||reply.code!=="1")throw Error("Client policy rejected");
 }catch(error){
  if(this._inventoryActive&&epoch===this._inventoryEpoch)this.$message.error("Client policy unconfirmed; refreshing inventory.");
 }finally{
  this._policyPending=false;
  if(this._inventoryActive)await this.get_wifi_client();
 }
},
startInventory:function(){
 if(this._inventoryActive)return;
 var t=this;t._inventoryActive=true;t._inventoryEpoch=(t._inventoryEpoch||0)+1;
 t.get_wifi_client();t.get_arp();
 t.speed_timer=setInterval(function(){t.get_wifi_client();t.get_arp()},2000);
},
stopInventory:function(){
 this._inventoryActive=false;this._inventoryEpoch=(this._inventoryEpoch||0)+1;
 this._inventoryReads={};clearInterval(this.speed_timer);this.speed_timer=null;
 this.client_list=[];this.client_show="0";this.arp_list=[];
 this.client_status="Wi-Fi inventory not checked";this.arp_status="ARP inventory not checked";
}
