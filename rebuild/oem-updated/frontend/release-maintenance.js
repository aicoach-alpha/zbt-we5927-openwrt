'use strict';
// Separate release-only controls; credentials and tickets remain in memory.
(() => {
  const get = id => document.getElementById(id);
  const file=get('release-image'), result=get('release-result');
  let epoch=0, state=null, candidate=null, busy=false, controller=null;
  const validSid = t => /^[0-9a-f]{32}$/.test(t||'') && !/^0+$/.test(t);
  const validRelease = r => r && /^[0-9a-f]{64}$/.test(r.sha256||'') &&
    Number.isInteger(r.size) && r.size>0 && r.size<=7995392 &&
    [r.tag,r.asset].every(x=>typeof x==='string' && /^[A-Za-z0-9_-][A-Za-z0-9._-]*$/.test(x));
  const validBoot = x => /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(x||'');
  function render(){
    const active=Boolean(state && state.token===sid && !busy);
    get('release-refresh').disabled=busy;
    get('release-manual').disabled=!(active && state.release && file.files.length===1);
    get('release-ota').disabled=!(active && state.release);
    get('release-apply').disabled=!(active && candidate && candidate.token===sid);
    get('release-reset').disabled=!(active && state.reset);
    file.disabled=busy;
  }
  function invalidate(){
    epoch++;controller?.abort();controller=null;state=null;candidate=null;busy=false;
    result.textContent='';render();
  }
  globalThis.OemReleaseMaintenance={reset:invalidate};
  async function call(token,route,body,type,signal){
    const options={method:body===undefined?'GET':'POST',credentials:'omit',cache:'no-store',redirect:'error',
      headers:{'X-OEM-Session':token},signal};
    if(body!==undefined){options.body=body;options.headers['Content-Type']=type;}
    const response=await fetch('/cgi-bin/oem-maintenance?'+route,options);
    const data=await response.json();
    if(!response.ok)throw Error('Request refused or unavailable');
    return data;
  }
  async function perform(fn,destructive=false){
    const token=sid;if(busy||!validSid(token))return;
    const request=++epoch;controller=new AbortController();const c=controller;
    busy=true;render();const timer=setTimeout(()=>c.abort(),120000);
    const current=()=>epoch===request && sid===token;
    try{await fn(token,c.signal,current);}
    catch(e){if(current()){
      candidate=null;
      if(destructive)state=null;
      result.textContent=destructive?'Outcome unconfirmed. Check router; do not retry automatically.':'Request refused or unavailable. Refresh before proceeding.';
    }}
    finally{clearTimeout(timer);if(current()){controller=null;busy=false;render();}}
  }
  get('release-refresh').onclick=()=>perform(async(token,signal,current)=>{
    state=null;candidate=null;
    const x=await call(token,'status',undefined,undefined,signal);
    if(!current())return;
    if(x.ok!==true||!validBoot(x.boot_id)||typeof x.reset_release_available!=='boolean'||
       typeof x.upgrade_release_available!=='boolean'||(x.upgrade_release_available&&!validRelease(x.release)))
      throw Error('Invalid release status');
    state={token,boot:x.boot_id,reset:x.reset_release_available,release:x.upgrade_release_available?x.release:null};
    result.textContent=state.release||state.reset?'Approved release actions available. Physical outcome must be checked after execution.':'Release acceptance required. Execution remains locked.';
  });
  function verify(ota){
    return perform(async(token,signal,current)=>{
      if(!state||state.token!==token||!state.release)return;
      const release=state.release;candidate=null;let payload;
      if(ota)payload=release.size+'\n'+release.tag+'\n'+release.asset+'\n';
      else{
        const f=file.files[0];if(!f||f.size!==release.size)throw Error('Wrong image size');
        const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await f.arrayBuffer())),v=>v.toString(16).padStart(2,'0')).join('');
        if(!current())return;
        if(digest!==release.sha256||file.files[0]!==f)throw Error('Wrong image');
        payload=f;
      }
      const x=await call(token,ota?'ota-verify':'manual-verify',new Blob([token+release.sha256,payload]),'application/octet-stream',signal);
      if(!current())return;
      if(x.verified!==true||x.install_allowed!==true||x.sha256!==release.sha256||!/^[0-9a-f]{64}$/.test(x.ticket||''))throw Error('Invalid receipt');
      candidate={token,ota,payload,release,ticket:x.ticket};
      result.textContent='Verified release image. Explicit installation confirmation required.';
    });
  }
  file.onchange=()=>{candidate=null;result.textContent='';render();};
  get('release-manual').onclick=()=>verify(false);
  get('release-ota').onclick=()=>verify(true);
  get('release-apply').onclick=()=>{
    const c=candidate;if(busy||!c||c.token!==sid||!window.confirm('Install this verified firmware? Router connectivity will be interrupted.'))return;
    candidate=null;
    return perform(async(token,signal,current)=>{
      state=null;
      const x=await call(token,c.ota?'ota-apply':'manual-apply',new Blob([token+c.release.sha256+c.ticket,c.payload]),'application/octet-stream',signal);
      if(!current())return;
      if(x.accepted!==true||x.sha256!==c.release.sha256)throw Error('Unconfirmed');
      result.textContent='Installation requested. Completion and recovery are not verified.';
    },true);
  };
  get('release-reset').onclick=()=>{
    const s=state;if(busy||!s||!s.reset||s.token!==sid||!window.confirm('Erase all router configuration and installed packages, then reboot? Export your backup first.'))return;
    candidate=null;
    return perform(async(token,signal,current)=>{
      state=null;
      const x=await call(token,'reset',JSON.stringify({boot_id:s.boot,confirmation:'ERASE_WE5927_CONFIGURATION'}),'application/json',signal);
      if(!current())return;
      if(x.accepted!==true||x.previous_boot_id!==s.boot||x.reset_verified!==false)throw Error('Unconfirmed');
      result.textContent='Factory reset requested. Initial configuration and recovery are not verified.';
    },true);
  };
  render();
})();
