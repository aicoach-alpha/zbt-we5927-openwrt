getImeiState:function(){
 const t=this;if(t._imeiStopped)return Promise.resolve(false);
 if(t._imeiRead)return t._imeiRead;
 const epoch=t._imeiEpoch||0;
 const active=()=>!t._imeiStopped&&(t._imeiEpoch||0)===epoch;
 const req=Promise.resolve().then(()=>active()?t.$req.get('/webapi?op=get_imei'):null).then(r=>{
  if(!active())return false;
  if(!r||r.code!=='1'||typeof r.imei!=='string'||!(/^[*]{11}[0-9]{4}$/.test(r.imei)||r.imei==='NOT GET'))throw Error('unavailable');
  t.imei=r.imei;return true;
 }).catch(()=>{if(active())t.imei='NOT GET';return false;}).finally(()=>{if(t._imeiRead===req)t._imeiRead=null;});
 t._imeiRead=req;return req;
},
getPollingState:function(){return this.getImeiState()},
startIdentityPolling:function(){
 if(this.timer!==null)return;
 this._imeiStopped=false;this.getImeiState();
 this.timer=setInterval(()=>this.getPollingState(),2000);
},
stopIdentityPolling:function(){
 clearInterval(this.timer);this.timer=null;this._imeiStopped=true;
 this._imeiEpoch=(this._imeiEpoch||0)+1;this._imeiRead=null;this.imei='NOT GET';
}
