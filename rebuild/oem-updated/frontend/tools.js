'use strict';
// OEM supplementary controls using the same rpcd services as VeCI.
// Session only in memory; never persist credentials or SMS data.
let sid = '';
const el = id => document.getElementById(id);
const rootSid = '00000000000000000000000000000000';
async function rpc(object, method, args = {}, token = sid, durationMs = 12000) {
  if (!token) throw Error('Login required');
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), method === 'sendMessage' ? 46000 : method === 'listMessages' ? 15000 : method === 'internetCheck' ? 20000 : durationMs);
  try {
    const response = await fetch('/ubus', {method:'POST', credentials:'omit', cache:'no-store',
      headers:{'Content-Type':'application/json'}, signal:abort.signal,
      body:JSON.stringify({jsonrpc:'2.0',id:1,method:'call',params:[token,object,method,args]})});
    const payload = await response.json();
    if (!response.ok || !Array.isArray(payload.result) || payload.result[0] !== 0)
      throw Error('Router rejected the request or service unavailable');
    if (token !== rootSid && token !== sid) throw Error('Session changed');
    return payload.result[1] || {};
  } finally { clearTimeout(timer); }
}
function clearSession() {
  sid = '';
  globalThis.OemReleaseMaintenance?.reset?.();
  globalThis.VeciSmsCenter.logout();
  globalThis.VeciDnsSettings.logout();
  el('tools').hidden = true;
  el('login').hidden = false;
  el('login').reset();
  for (const input of el('tools').querySelectorAll('input[type=file]')) input.value = '';
  cancelFirmwareVerification();
  el('firmware-form').reset();
  el('backup-restore-file').dispatchEvent(new Event('change'));
  el('backup-message').textContent = '';
  dhcpRevision = ''; el('dhcp-form').reset(); el('dhcp-save').disabled = true;
  el('dhcp-result').textContent = ''; el('traffic-result').textContent = ''; el('internet-result').textContent = '';
  powerExpected=null; scheduleRevision=null; el('power-form').reset(); el('schedule-form').reset(); el('power-save').disabled=true; el('schedule-save').disabled=true; el('power-result').textContent=''; el('schedule-result').textContent='';
  resetOptional();
  resetAcl();
  resetParent();
  resetVpn();
  resetSmbStartup();
  resetLegacyVpn();
  resetLegacyRead();
  resetPolicyRead();
  resetManualReboot();
  el("reset-check").disabled=false;
  el("reset-result").textContent="";
  el("tunnel-result").textContent="";
  el("mesh-result").textContent="";
  globalThis.VeciUplink?.reset?.();
  globalThis.OemWifiObservation?.reset?.();
  pppoeRevision="";el("pppoe-profile").reset();el("pppoe-save").disabled=true;el("pppoe-result").textContent="";
  ttlRevision='';el('ttl-refresh').disabled=false;el('ttl-form').reset();el('ttl-save').disabled=true;el('ttl-result').textContent='';
  macRevision=''; el('mac-form').reset(); el('mac-save').disabled=true; el('mac-result').textContent='';
  fwRevision=''; el('fw-save').disabled=true; el('offload-save').disabled=true; el('fw-form').reset(); el('offload-form').reset(); el('fw-result').textContent='';
  globalThis.VeciGuestCheck?.reset?.();
  guestState=''; el('guest-enable').disabled=true; el('guest-disable').disabled=true; el('guest-result').textContent='';
}
globalThis.VeciSmsCenter.init((object,method,args) => rpc(object,method,args));
globalThis.VeciDnsSettings.init((object,method,args) => rpc(object,method,args), () => Boolean(sid));
el('login').addEventListener('submit', async e => {
  e.preventDefault();
  if (sid || location.protocol !== 'https:') return;
  const button=el('login-button'); if(button.disabled)return;
  button.disabled=true;
  try {
    const answer=await rpc('session','login',{username:el('username').value.trim(),password:el('password').value,timeout:300},rootSid);
    if (!/^[0-9a-f]{32}$/.test(answer.ubus_rpc_session || '') || answer.ubus_rpc_session === rootSid) throw Error('Login denied');
    sid=answer.ubus_rpc_session;
    el('login').reset(); el('login').hidden=true; el('tools').hidden=false;
    el('login-result').textContent='';
    const target = location.hash.slice(1);
    if (['backup-export', 'backup-restore-file', 'reset-check', 'firmware-image', 'reboot-check'].includes(target)) {
      el(target).focus();
    }
    globalThis.VeciSmsCenter.activate();
    await globalThis.VeciSmsCenter.refresh();
    await globalThis.VeciDnsSettings.refresh();
  } catch(err) { el('login-result').textContent=err.message; }
  finally { button.disabled=false; el('password').value=''; }
});
el('logout').onclick=async () => {
  const token=sid; clearSession();
  if(token) await fetch('/ubus',{method:'POST',credentials:'omit',cache:'no-store',
    headers:{'Content-Type':'application/json'},body:JSON.stringify({jsonrpc:'2.0',id:1,method:'call',params:[token,'session','destroy',{ubus_rpc_session:token}]})}).catch(()=>{});
};
el('sms-refresh').onclick=()=>globalThis.VeciSmsCenter.refresh();
el('dns-refresh').onclick=()=>globalThis.VeciDnsSettings.refresh();
let firmwareRequest = null;
function cancelFirmwareVerification() {
  if (firmwareRequest) firmwareRequest.abort();
  firmwareRequest = null;
  el('firmware-result').textContent = '';
  el('firmware-submit').disabled = false;
}
el('firmware-image').onchange = cancelFirmwareVerification;
el('firmware-sha').oninput = cancelFirmwareVerification;
el('firmware-form').onsubmit=async e=>{
  e.preventDefault();
  const token=sid, file=el('firmware-image').files[0], digest=el('firmware-sha').value.trim().toLowerCase(), button=el('firmware-submit');
  if (!token || button.disabled) return;
  const request = new AbortController();
  firmwareRequest = request;
  const current = () => firmwareRequest === request && sid === token;
  button.disabled=true;
  el('firmware-result').textContent='';
  try {
    if (!file || file.size<1 || file.size>7995392 || !/^[0-9a-f]{64}$/.test(digest)) throw Error('Select firmware and expected SHA-256');
    const actual=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer())),v=>v.toString(16).padStart(2,'0')).join('');
    if (!current()) return;
    if(actual!==digest)throw Error('Digest mismatch');
    el('firmware-result').textContent='Checking signature and board compatibility...';
    const response=await fetch('/cgi-bin/oem-verify',{method:'POST',credentials:'omit',cache:'no-store',redirect:'error',
      signal:request.signal, body:new Blob([token,digest,file],{type:'application/octet-stream'})});
    const result=await response.json();
    if (!current()) return;
    if (!response.ok || !result || result.verified !== true || result.install_allowed !== false ||
        result.sha256 !== digest || Object.prototype.hasOwnProperty.call(result, 'ticket') ||
        Object.prototype.hasOwnProperty.call(result, 'error')) {
      const reasons = new Map([
        ['signature_failed', 'Firmware signature verification failed.'],
        ['trust_anchor_failed', 'Firmware signing key could not be verified.'],
        ['incompatible_image', 'Firmware is incompatible with the reported device.'],
        ['digest_failed', 'Firmware digest verification failed.'],
        ['sysupgrade_test_failed', 'Device compatibility test failed.']
      ]);
      throw Error(reasons.get(result?.error) || 'Firmware not verified.');
    }
    el('firmware-result').textContent='Signature and compatibility checks passed for SHA-256 ' + digest + '. Installation remains disabled on this OEM development interface.';
  } catch(err) { if(current())el('firmware-result').textContent=err.message; }
  finally {if(current()){firmwareRequest=null;button.disabled=false;}}
};

// OEM DHCP form reuses the native setPool RPC via the authenticated adapter.
let dhcpRevision = '';
async function oem(op, body, token = sid) {
  if (!token || token !== sid) throw Error('Login required');
  const headers = {'X-OEM-Session':token};
  if(body !== undefined) headers['Content-Type']='application/json';
  const response = await fetch('/cgi-bin/webapi?op='+encodeURIComponent(op),{
    method:body===undefined?'GET':'POST',credentials:'omit',cache:'no-store',
    redirect:'error',headers,body:body===undefined?undefined:JSON.stringify(body)});
  const result=await response.json();
  if(token!==sid)throw Error('Session changed');
  if(!response.ok || result.code!=='1')throw Error(result.reason || 'Router rejected request');
  return result;
}
el('dhcp-refresh').onclick=async ()=>{
  const token=sid, button=el('dhcp-refresh');
  if(!token || button.disabled)return;
  button.disabled=true; dhcpRevision=''; el('dhcp-save').disabled=true;
  try{
    const result=await oem('get_dhcp_config',undefined,token), d=result.data;
    if(!/^[0-9a-f]{64}$/.test(result.revision || '') || !d)throw Error('Revision unavailable');
    if(!['0','1'].includes(d.dhcp_enabled))throw Error('DHCP state invalid');
    el('dhcp-enabled').value=d.dhcp_enabled; el('dhcp-start').value=d.dhcp_start;
    el('dhcp-end').value=d.dhcp_end; el('dhcp-lease').value=d.dhcp_lease;
    dhcpRevision=result.revision; el('dhcp-save').disabled=false;
    el('dhcp-result').textContent='Konfigurasi dibaca dari router.';
  }catch(err){if(sid===token)el('dhcp-result').textContent=err.message;}
  finally{button.disabled=false;}
};
el('dhcp-form').onsubmit=async e=>{
  e.preventDefault();
  const token=sid, revision=dhcpRevision, button=el('dhcp-save');
  if(!token || !revision || button.disabled)return;
  const start=el('dhcp-start').value, end=el('dhcp-end').value, enabled=el('dhcp-enabled').value;
  if(Number(end)<=Number(start)){el('dhcp-result').textContent='Rentang tidak valid.';return;}
  if(!window.confirm('Ubah DHCP LAN? Restart dnsmasq dapat mengganggu klien sementara.'))return;
  button.disabled=true; dhcpRevision='';
  try{
    await oem('set_dhcp_config',{dhcp_start:start,dhcp_end:end,dhcp_enabled:enabled,
      dhcp_lease:el('dhcp-lease').value,revision,confirmation:'SAVE_DHCP_POOL'},token);
    if(sid===token)el('dhcp-result').textContent='Konfigurasi diterima. Baca ulang dan periksa koneksi klien.';
  }catch(err){if(sid===token)el('dhcp-result').textContent=err.message;}
};
el('internet-check').onclick = async () => {
  const token = sid, button = el('internet-check'), output = el('internet-result');
  if (!token || button.disabled) return;
  button.disabled = true;
  output.textContent = 'Memeriksa koneksi melalui modem LTE…';
  try {
    const result = await rpc('veci.v2', 'internetCheck', {}, token);
    const outcomes = {
      verified_public_https_and_dns: 'DNS dan HTTPS publik berhasil melalui LTE.',
      hostname_dns_or_endpoint_unavailable: 'HTTPS langsung berhasil. Periksa DNS atau endpoint yang menggunakan nama domain.',
      modem_connected_public_unavailable_check_quota: 'Modem lokal merespons, tetapi HTTPS publik gagal. Periksa kuota dan status layanan operator.',
      public_and_modem_unavailable: 'Modem lokal dan HTTPS publik tidak merespons saat diuji.',
      lte_interface_unavailable: 'Interface LTE usb0 belum tersedia.'
    };
    if (result.source !== 'usb0_https' || !Object.hasOwn(outcomes, result.reason))
      throw Error('Hasil pemeriksaan koneksi tidak dikenali.');
    output.textContent = outcomes[result.reason];
  } catch (err) {
    if (token === sid) output.textContent = err.message;
  } finally {
    button.disabled = false;
  }
};
el('traffic-refresh').onclick=async ()=>{
  const token=sid, button=el('traffic-refresh');
  if(!token || button.disabled)return;
  button.disabled=true;
  try{
    const result=await rpc('veci.v2.observability','trafficHistory',{},token);
    if(result.ok!==true || result.source!=='kernel_sampled_bytes')throw Error('Traffic history unavailable');
    if(result.state!=='observed_partial'){
      el('traffic-result').textContent='Belum cukup sampel traffic.';
      return;
    }
    const bytes=x=>Number.isSafeInteger(x)&&x>=0?x.toLocaleString('id-ID')+' byte':'Tidak diketahui';
    const line=(name,rx,tx,seconds,gaps)=>name+': RX '+bytes(rx)+' · TX '+bytes(tx)+
      '\nInterval terukur: '+seconds+' detik · gap: '+gaps;
    el('traffic-result').textContent=[
      line('LTE',result.lte_rx_bytes,result.lte_tx_bytes,result.lte_observed_seconds,result.lte_gaps),
      line('LAN',result.lan_rx_bytes,result.lan_tx_bytes,result.lan_observed_seconds,result.lan_gaps)
    ].join('\n\n');
  }catch(err){if(sid===token)el('traffic-result').textContent=err.message;}
  finally{button.disabled=false;}
};

let guestState='';
function guestButtons(){
  el('guest-enable').disabled=!sid||guestState!=='disabled';
  el('guest-disable').disabled=!sid||guestState!=='enabled';
}
el('guest-refresh').onclick=async()=>{
  const token=sid; if(!token)return;
  guestState=''; guestButtons();
  try{
    const result=await rpc('veci.v2.addon','status',{},token);
    if(result.ok!==true || !['absent','unconfigured','enabled','disabled'].includes(result.guest))throw Error('Status guest unavailable');
    guestState=result.guest; guestButtons();
    const labels={absent:'Addon opsional belum terpasang. Guest tidak aktif.',
      unconfigured:'Profil guest belum siap. Provisioning aman diperlukan.',
      enabled:'Dikonfigurasi aktif. Isolasi runtime belum terverifikasi.',
      disabled:'Dikonfigurasi nonaktif.'};
    el('guest-result').textContent=labels[guestState];
  }catch(err){if(sid===token)el('guest-result').textContent=err.message;}
};
async function changeGuest(enable){
  const token=sid, expected=guestState;
  if(!token || expected!==(enable?'disabled':'enabled'))return;
  if(!window.confirm((enable?'Aktifkan':'Nonaktifkan')+' Guest Wi-Fi pada reboot manual berikutnya? Tidak ada reboot otomatis.'))return;
  guestState=''; guestButtons();
  try{
    await oem('set_wifi_guest',{guest_enabled:enable?'1':'0',expected,confirmation:enable?'ENABLE_PORTAL_AP':'DISABLE_PORTAL_AP'},token);
    if(sid===token)el('guest-result').textContent='Konfigurasi disimpan. Reboot manual diperlukan. Status runtime belum terverifikasi.';
  }catch(err){if(sid===token)el('guest-result').textContent=err.message;}
}
el('guest-enable').onclick=()=>changeGuest(true);
el('guest-disable').onclick=()=>changeGuest(false);

let fwRevision='';
function clearFirewall(){fwRevision='';el('fw-save').disabled=true;el('offload-save').disabled=true;}
el('fw-refresh').onclick=async()=>{
  const token=sid,button=el('fw-refresh');if(!token||button.disabled)return;
  button.disabled=true;clearFirewall();
  try{
    const f=await oem('get_fw_setting',undefined,token);
    const n=await oem('get_nat_acceleration',undefined,token);
    if(!/^[0-9a-f]{64}$/.test(f.revision||'')||f.revision!==n.revision||!f.data||!n.data)throw Error('Firewall changed; refresh');
    if(f.data.wan_input!=='REJECT')throw Error('Unexpected WAN policy');
    el('fw-drop').checked=f.data.drop_invalid==='1';
    el('fw-syn').checked=f.data.syn_flood==='1';
    el('fw-offload').checked=n.data.status==='1';
    fwRevision=f.revision;el('fw-save').disabled=false;el('offload-save').disabled=false;
    el('fw-result').textContent='Konfigurasi dibaca. WAN input tetap REJECT.';
  }catch(err){if(sid===token)el('fw-result').textContent=err.message;}
  finally{button.disabled=false;}
};
async function saveFirewall(e,offload){
  e.preventDefault();const token=sid,revision=fwRevision;
  if(!token||!revision)return;
  if(!window.confirm('Terapkan pengaturan firewall? Koneksi aktif dapat terganggu sementara.'))return;
  clearFirewall();
  try{
    const body=offload?{status:el('fw-offload').checked?'1':'0',confirmation:'SAVE_SOFTWARE_OFFLOAD',revision}:
      {drop_invalid:el('fw-drop').checked?'1':'0',syn_flood:el('fw-syn').checked?'1':'0',prohibit_wan_ping:'0',confirmation:'SAVE_FIREWALL_DEFAULTS',revision};
    await oem(offload?'set_nat_acceleration':'set_fw_setting',body,token);
    if(sid===token)el('fw-result').textContent='Disimpan. Baca ulang konfigurasi dan periksa koneksi.';
  }catch(err){if(sid===token)el('fw-result').textContent=err.message;}
}
el('fw-form').onsubmit=e=>saveFirewall(e,false);
el('offload-form').onsubmit=e=>saveFirewall(e,true);

let macRevision='';
el('mac-refresh').onclick=async()=>{
  const token=sid,button=el('mac-refresh');if(!token||button.disabled)return;
  button.disabled=true;macRevision='';el('mac-save').disabled=true;
  try{
    const result=await oem('get_mac_blacklist',undefined,token);
    if(!/^[0-9a-f]{64}$/.test(result.revision||'')||!Array.isArray(result.mac_blacklist))throw Error('MAC rule inventory unavailable');
    el('mac-list').value=result.mac_blacklist.join('\n');
    macRevision=result.revision;el('mac-save').disabled=false;
    el('mac-result').textContent='Daftar dibaca. Cakupan LAN ke WAN.';
  }catch(err){if(sid===token)el('mac-result').textContent=err.message;}
  finally{button.disabled=false;}
};
el('mac-form').onsubmit=async e=>{
  e.preventDefault();const token=sid,revision=macRevision;
  if(!token||!revision)return;
  const list=el('mac-list').value.split(/\s+/).filter(Boolean);
  if(list.length>16||list.some(x=>!/^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(x))){el('mac-result').textContent='Maksimal 16 MAC valid.';return;}
  if(!window.confirm('Terapkan blokir LAN ke WAN? Flow offload dinonaktifkan ketika daftar berisi MAC.'))return;
  macRevision='';el('mac-save').disabled=true;clearFirewall();
  try{
    await oem('set_mac_blacklist',{mac_blacklist:list,revision,confirmation:'SAVE_MAC_BLOCK'},token);
    if(sid===token)el('mac-result').textContent='Konfigurasi diterima. Baca ulang dan uji konektivitas klien.';
  }catch(err){if(sid===token)el('mac-result').textContent=err.message;}
};

let powerExpected=null,powerCap=null,scheduleRevision=null;
el('power-refresh').onclick=async()=>{
  const token=sid,b=el('power-refresh');if(!token||b.disabled)return;
  b.disabled=true;powerExpected=null;el('power-save').disabled=true;
  try{
    const x=await oem('get_wifi_power',undefined,token);
    if(!/^(auto|[0-9]{1,2})$/.test(x.configured||''))throw Error('Invalid configured power');
    powerExpected=x.configured;powerCap=/^[0-9]{1,2}$/.test(x.safe_max_dbm||'')?Number(x.safe_max_dbm):null;
    el('power-value').value=x.configured;el('power-save').disabled=false;
    el('power-result').textContent=powerCap===null?'Regulatory cap unavailable; only auto can be selected.':'Current safe cap: '+powerCap+' dBm. Live output is unverified.';
  }catch(err){if(sid===token)el('power-result').textContent=err.message;}
  finally{b.disabled=false;}
};
el('power-form').onsubmit=async e=>{
  e.preventDefault();const token=sid,expected=powerExpected,value=el('power-value').value.trim();
  if(!token||expected===null)return;
  if(value!=='auto'&&(!/^[1-9][0-9]?$/.test(value)||powerCap===null||Number(value)>powerCap)){el('power-result').textContent='Invalid or unavailable power limit.';return;}
  if(!window.confirm('Simpan power Wi-Fi untuk reboot manual berikutnya?'))return;
  powerExpected=null;el('power-save').disabled=true;
  try{await oem('set_wifi_power',{dbm:value,expected,confirmation:'SAVE_TXPOWER_NEXT_BOOT'},token);
    if(sid===token)el('power-result').textContent='Konfigurasi tersimpan. Tidak ada reboot atau reload otomatis.';
  }catch(err){if(sid===token)el('power-result').textContent=err.message;}
};
el('schedule-refresh').onclick=async()=>{
  const token=sid,b=el('schedule-refresh');if(!token||b.disabled)return;
  b.disabled=true;scheduleRevision=null;el('schedule-save').disabled=true;
  try{
    const x=await oem('getAutoreboot',undefined,token);
    if(!/^(?:[0-9a-f]{64})?$/.test(x.revision)||!['0','1'].includes(x.enabled))throw Error('Schedule unavailable');
    scheduleRevision=x.revision;el('schedule-enabled').checked=x.enabled==='1';
    el('schedule-hour').value=x.hour;el('schedule-minute').value=x.minute;el('schedule-days').value=x.weekdays;
    el('schedule-save').disabled=false;el('schedule-result').textContent='Managed schedule loaded. Other administrator cron jobs are not changed.';
  }catch(err){if(sid===token)el('schedule-result').textContent=err.message;}
  finally{b.disabled=false;}
};
el('schedule-form').onsubmit=async e=>{
  e.preventDefault();const token=sid,revision=scheduleRevision;
  if(!token||revision===null)return;
  const enabled=el('schedule-enabled').checked,hour=el('schedule-hour').value,minute=el('schedule-minute').value,weekdays=el('schedule-days').value.trim();
  if(!window.confirm(enabled?'Enable automatic reboot at the chosen times? This will interrupt LTE and Wi-Fi.':'Disable the managed reboot schedule?'))return;
  scheduleRevision=null;el('schedule-save').disabled=true;
  try{await oem('setAutoreboot',{enabled:enabled?'1':'0',hour,minute,weekdays,revision,confirmation:enabled?'ENABLE_SCHEDULED_REBOOT':'DISABLE_SCHEDULED_REBOOT'},token);
    if(sid===token)el('schedule-result').textContent='Jadwal disimpan. Baca ulang status.';
  }catch(err){if(sid===token)el('schedule-result').textContent=err.message;}
};

let optionalProfiles={ddns:null,sqm:null},sqmRevision="",optionalBusy=false;
function resetOptional(){
  optionalProfiles={ddns:null,sqm:null};
  sqmRevision="";el("sqm-form").reset();el("sqm-save").disabled=true;
  for(const k of ['ddns','sqm']){
    el(k+'-toggle').disabled=true;el(k+'-result').textContent='';
  }
  el('ddns-check').disabled=true;el('ddns-lookup-result').textContent='';
}
el('optional-refresh').onclick=async()=>{
  const token=sid,b=el('optional-refresh');if(!token||b.disabled||optionalBusy)return;
  b.disabled=true;optionalBusy=true;resetOptional();
  try{
    for(const [key,op] of [['ddns','get_ddns'],['sqm','get_qos']]){
      const x=await oem(op,undefined,token);
      if(sid!==token)throw Error('Session changed');
      if(!['absent','unconfigured','enabled','disabled'].includes(x.state))throw Error('Invalid addon state');
      const ready=['enabled','disabled'].includes(x.state)&&/^[0-9a-f]{64}$/.test(x.revision||'');
      optionalProfiles[key]=ready?x:null;
      el(key+'-toggle').disabled=!ready;
      el(key+'-toggle').textContent=x.state==='enabled'?'Disable '+key+' at next boot':'Enable '+key+' at next boot';
      el(key+'-result').textContent='Configuration: '+x.state+'; service startup: '+(x.service_startup||'unknown')+'; runtime unverified.';
      if(key==='ddns')el('ddns-check').disabled=!ready;
      if(key==='sqm'&&['disabled','unconfigured'].includes(x.state)&&/^[0-9a-f]{64}$/.test(x.revision||'')){
        sqmRevision=x.revision;const q=Array.isArray(x.data)?x.data[0]:null;
        if(q){
          el('sqm-interface').value=q.interface;el('sqm-download').value=q.download;
          el('sqm-upload').value=q.upload;el('sqm-queue').value=q.qdisc+':'+q.script;
        }
        el('sqm-save').disabled=false;
      }
    }
  }catch(e){if(sid===token){resetOptional();el('ddns-result').textContent=e.message;}}
  finally{optionalBusy=false;b.disabled=false;}
};
async function toggleOptional(key){
  const token=sid,x=optionalProfiles[key];if(!token||!x||optionalBusy||el(key+'-toggle').disabled)return;
  const enable=x.state==='disabled',action=(enable?'ENABLE_':'DISABLE_')+key.toUpperCase()+'_NEXT_BOOT';
  if(!window.confirm((enable?'Enable ':'Disable ')+key+' at next manual boot?'))return;
  optionalBusy=true;optionalProfiles[key]=null;el(key+'-toggle').disabled=true;
  if(key==='ddns')el('ddns-check').disabled=true;
  if(key==='sqm'){sqmRevision='';el('sqm-save').disabled=true;}
  try{
    const body={revision:x.revision,confirmation:action};
    body[key==='ddns'?'enabled':'qos_enabled']=enable?'1':'0';
    const receipt=await oem(key==='ddns'?'set_ddns':'set_qos_status',body,token);
    if(receipt.apply_state!=='pending_manual_activation')throw Error('Startup save unconfirmed');
    if(sid===token)el(key+'-result').textContent='Saved. Refresh profile state; manual activation required.';
  }catch(e){if(sid===token)el(key+'-result').textContent=e.message;}
  finally{optionalBusy=false;}
}
el('ddns-toggle').onclick=()=>toggleOptional('ddns');
el('sqm-toggle').onclick=()=>toggleOptional('sqm');
el('ddns-check').onclick=async()=>{
  const token=sid,b=el('ddns-check');if(!token||b.disabled||optionalBusy||!optionalProfiles.ddns)return;
  b.disabled=true;optionalBusy=true;
  try{
    const x=await oem('ddns_detection',{confirmation:'CHECK_DDNS_LOOKUP'},token);
    if(x.provider_update_verified!=='false'||!/^([0-9]|[1-9][0-9]|1[0-9][0-9]|2[0-4][0-9]|25[0-5])$/.test(x.exit_code||'')||typeof x.detection_ret!=='string')throw Error('Lookup receipt unconfirmed');
    if(sid===token)el('ddns-lookup-result').textContent='DNS lookup exit: '+x.exit_code+' (provider update unverified)\n'+x.detection_ret;
  }catch(e){if(sid===token)el('ddns-lookup-result').textContent=e.message;}
  finally{optionalBusy=false;if(sid===token&&optionalProfiles.ddns)b.disabled=false;}
};

let ttlRevision='';
function validTtl(value){
  return typeof value==='string' && /^[1-9][0-9]{0,2}$/.test(value) && Number(value)<=255;
}
function validTtlStatus(x){
  return x && x.scope==='lan_to_wan_ipv4_forward' && x.packet_verified==='false' &&
    /^[0-9a-f]{64}$/.test(x.revision||'') && validTtl(x.local_ipv4_default_ttl) &&
    ['rule_present','rule_absent','unexpected_rule','configured_not_loaded','unknown'].includes(x.runtime) &&
    (x.ttl_enabled==='1' ? validTtl(x.ttl_cnt) : x.ttl_enabled==='0' && x.ttl_cnt==='');
}
el('ttl-refresh').onclick=async()=>{
  const token=sid,b=el('ttl-refresh');if(!token||b.disabled)return;
  b.disabled=true;ttlRevision='';el('ttl-save').disabled=true;
  try{
    const x=await oem('get_ttl',undefined,token);
    if(!validTtlStatus(x))throw Error('TTL policy unavailable');
    ttlRevision=x.revision;el('ttl-enabled').checked=x.ttl_enabled==='1';
    el('ttl-value').value=x.ttl_cnt;el('ttl-save').disabled=false;
    el('ttl-result').textContent='Runtime: '+x.runtime+'; local default TTL: '+x.local_ipv4_default_ttl+'; packet behavior not verified.';
  }catch(e){if(sid===token)el('ttl-result').textContent=e.message;}
  finally{if(sid===token)b.disabled=false;}
};
el('ttl-form').onsubmit=async e=>{
  e.preventDefault();const token=sid,revision=ttlRevision,b=el('ttl-refresh');
  if(!token||!revision||b.disabled)return;
  const enabled=el('ttl-enabled').checked,ttl=enabled?el('ttl-value').value:'';
  if(enabled&&!validTtl(ttl)){el('ttl-result').textContent='Enter a TTL from 1 to 255.';return;}
  if(!window.confirm('Apply IPv4 forwarding TTL policy? Firewall reload may briefly interrupt connections.'))return;
  ttlRevision='';b.disabled=true;el('ttl-save').disabled=true;clearFirewall();
  el('ttl-result').textContent='Checking policy…';
  try{
    const x=await oem('set_ttl',{ttl_enabled:enabled?'1':'0',ttl_cnt:ttl,revision,confirmation:enabled?'ENABLE_FORWARD_TTL':'DISABLE_FORWARD_TTL'},token);
    const runtime=enabled?'rule_present':'rule_absent';
    if(x.runtime!==runtime||x.packet_verified!=='false')throw Error('TTL change unconfirmed. Refresh the policy.');
    const observed=await oem('get_ttl',undefined,token);
    if(!validTtlStatus(observed)||observed.runtime!==runtime||observed.ttl_cnt!==ttl||observed.ttl_enabled!==(enabled?'1':'0'))
      throw Error('TTL readback mismatch. Refresh the policy.');
    if(sid===token)el('ttl-result').textContent='Policy confirmed by readback. Packet verification pending.';
  }catch(e){if(sid===token)el('ttl-result').textContent=e.message;}
  finally{if(sid===token)b.disabled=false;}
};

el('sqm-form').onsubmit=async e=>{
  e.preventDefault();const token=sid,revision=sqmRevision;if(!token||!revision||optionalBusy||el('sqm-save').disabled)return;
  const [qdisc,script]=el('sqm-queue').value.split(':');
  if(!window.confirm('Save a disabled SQM profile? Enable separately after reviewing.'))return;
  optionalBusy=true;sqmRevision='';el('sqm-save').disabled=true;el('sqm-toggle').disabled=true;optionalProfiles.sqm=null;
  try{
    const receipt=await oem('set_qos',{revision,confirmation:'SAVE_SQM_NEXT_BOOT',interface:el('sqm-interface').value,download:el('sqm-download').value,upload:el('sqm-upload').value,qdisc,script},token);
    if(receipt.apply_state!=='pending_manual_activation')throw Error('Profile save unconfirmed');
    if(sid===token)el('sqm-result').textContent='Disabled profile saved. Refresh before enabling.';
  }catch(e){if(sid===token)el('sqm-result').textContent=e.message;}
  finally{optionalBusy=false;}
};

let pppoeRevision='';
el('pppoe-refresh').onclick=async()=>{
  const token=sid,b=el('pppoe-refresh');if(!token||b.disabled)return;
  b.disabled=true;pppoeRevision='';el('pppoe-save').disabled=true;
  try{
    const x=await rpc('veci.v2.interfaces','pppoeStatus',{},token);
    if(!x.ok||!/^[0-9a-f]{64}$/.test(x.revision||''))throw Error('PPPoE status unavailable');
    pppoeRevision=x.revision;el('pppoe-save').disabled=false;
    el('pppoe-result').textContent='Protocol: '+x.configured_protocol+'; state: '+x.state+'; internet unverified.';
  }catch(e){if(sid===token)el('pppoe-result').textContent=e.message;}
  finally{b.disabled=false;}
};
el('pppoe-profile').onsubmit=async e=>{
  e.preventDefault();const token=sid,revision=pppoeRevision;if(!token||!revision)return;
  if(location.protocol!=='https:'){el('pppoe-result').textContent='HTTPS required';return;}
  if(!window.confirm('Save Ethernet PPPoE settings for next manual activation?'))return;
  pppoeRevision='';el('pppoe-save').disabled=true;
  const args={revision,confirmation:'SAVE_ETHERNET_PPPOE_NEXT_BOOT',username:el('pppoe-account').value,password:el('pppoe-secret').value,service:el('pppoe-service').value,ac:el('pppoe-ac').value};
  el('pppoe-secret').value='';
  try{
    const x=await rpc('veci.v2.interfaces','savePppoe',args,token);
    if(!x.ok||!x.saved)throw Error('PPPoE save rejected; check configuration and allowed characters');
    if(sid===token)el('pppoe-result').textContent='Saved for manual activation. No automatic network restart.';
  }catch(e){if(sid===token)el('pppoe-result').textContent=e.message;}
  finally{args.password='';}
};

let aclRevision='',aclRules=[];
function resetAcl(){
  aclRevision='';aclRules=[];el('acl-form').reset();el('acl-result').textContent='';
  for(const id of ['acl-save','acl-toggle','acl-delete'])el(id).disabled=true;
}
function selectAcl(){
  const row=aclRules.find(x=>x.slot===el('acl-slot').value);
  el('acl-mac').value=row?row.mac:'';el('acl-enabled').checked=!!row&&row.enabled==='1';
  el('acl-save').disabled=!aclRevision;el('acl-toggle').disabled=!aclRevision||!row;
  el('acl-delete').disabled=!aclRevision||!row;
}
el('acl-slot').onchange=selectAcl;
el('acl-refresh').onclick=async()=>{
  const token=sid,b=el('acl-refresh');if(!token||b.disabled)return;
  b.disabled=true;resetAcl();
  try{
    const x=await rpc('veci.v2.firewall','aclStatus',{},token);
    if(!x.ok||!/^[0-9a-f]{64}$/.test(x.revision||'')||!Array.isArray(x.rules))throw Error('ACL unavailable');
    if(sid!==token)return;
    aclRevision=x.revision;aclRules=x.rules;
    el('acl-result').textContent=aclRules.map(r=>'Slot '+r.slot+': '+r.mac+' / '+(r.enabled==='1'?'blocked':'disabled')).join('\n')||'No managed rules.';
    selectAcl();
  }catch(e){if(sid===token)el('acl-result').textContent=e.message;}
  finally{b.disabled=false;}
};
async function changeAcl(action){
  const token=sid,revision=aclRevision;if(!token||!revision)return;
  const slot=el('acl-slot').value,mac=el('acl-mac').value.trim(),enabled=el('acl-enabled').checked?'1':'0';
  if(action==='save'&&!/^[0-9a-f]{2}(:[0-9a-f]{2}){5}$/i.test(mac)){el('acl-result').textContent='Invalid MAC';return;}
  if(!window.confirm('Apply managed ACL slot '+slot+'? Firewall reload may interrupt connections. Enabled blocks disable flow offload.'))return;
  aclRevision='';selectAcl();clearFirewall();
  try{
    const body={slot,revision,action,mac,enabled,confirmation:action==='delete'?'DELETE_LAN_ACL':'SAVE_LAN_ACL'};
    await oem(action==='toggle'?'set_acl_status':'set_acl_rule',body,token);
    if(sid===token)el('acl-result').textContent='Saved. Refresh inventory; packet enforcement unverified.';
  }catch(e){if(sid===token)el('acl-result').textContent=e.message;}
}
el('acl-form').onsubmit=e=>{e.preventDefault();changeAcl('save');};
el('acl-toggle').onclick=()=>changeAcl('toggle');
el('acl-delete').onclick=()=>changeAcl('delete');

let parentRevision='',parentRules=[];
function resetParent(){
  parentRevision='';parentRules=[];el('parent-form').reset();el('parent-result').textContent='';
  for(const id of ['parent-save','parent-toggle','parent-delete'])el(id).disabled=true;
}
function selectParent(){
  const row=parentRules.find(r=>r.slot===el('parent-slot').value);
  el('parent-mac').value=row?row.src_mac:'';
  el('parent-start').value=row?row.start_time.slice(0,5):'';
  el('parent-stop').value=row?row.stop_time.slice(0,5):'';
  const days=row?row.weekdays.split(' '):[];
  for(const o of el('parent-days').options)o.selected=days.includes(o.value);
  el('parent-enabled').checked=!!row&&row.enabled==='1';
  el('parent-save').disabled=!parentRevision;el('parent-toggle').disabled=!parentRevision||!row;el('parent-delete').disabled=!parentRevision||!row;
}
el('parent-slot').onchange=selectParent;
el('parent-refresh').onclick=async()=>{
  const token=sid,b=el('parent-refresh');if(!token||b.disabled)return;
  b.disabled=true;resetParent();
  try{
    const x=await oem('get_parents_ctrl_rule',undefined,token);
    if(!/^[0-9a-f]{64}$/.test(x.revision||'')||!Array.isArray(x.data))throw Error('Schedule inventory unavailable');
    if(sid!==token)return;
    parentRevision=x.revision;parentRules=x.data;
    el('parent-result').textContent=parentRules.map(r=>'Slot '+r.slot+': '+r.src_mac+' '+r.start_time+'–'+r.stop_time+' UTC '+r.weekdays+' '+(r.enabled==='1'?'enabled':'disabled')).join('\n')||'No scheduled rules.';
    selectParent();
  }catch(e){if(sid===token)el('parent-result').textContent=e.message;}
  finally{b.disabled=false;}
};
async function changeParent(action){
  const token=sid,revision=parentRevision;if(!token||!revision)return;
  const start=el('parent-start').value,stop=el('parent-stop').value;
  if(action==='save'&&(!start||!stop||start>=stop)){el('parent-result').textContent='Use one same-day UTC interval.';return;}
  if(!window.confirm('Apply scheduled access rule? Firewall reload may interrupt connections. Enabled schedules disable flow offload.'))return;
  const body={revision,slot:el('parent-slot').value,action,mac:el('parent-mac').value,enabled:el('parent-enabled').checked?'1':'0',start_time:start+':00',stop_time:stop+':00',weekdays:Array.from(el('parent-days').selectedOptions,o=>o.value).join(' '),confirmation:action==='delete'?'DELETE_PARENT_SCHEDULE':'SAVE_PARENT_SCHEDULE'};
  parentRevision='';selectParent();clearFirewall();
  try{
    await oem(action==='toggle'?'set_parents_ctrl_status':'set_parents_ctrl_rule',body,token);
    if(sid===token)el('parent-result').textContent='Saved. Refresh inventory; packet enforcement unverified.';
  }catch(e){if(sid===token)el('parent-result').textContent=e.message;}
}
el('parent-form').onsubmit=e=>{e.preventDefault();changeParent('save');};
el('parent-toggle').onclick=()=>changeParent('toggle');
el('parent-delete').onclick=()=>changeParent('delete');

let vpnProfile=null,vpnBusy=false;
function resetVpn(){
  vpnProfile=null;el('vpn-toggle').disabled=true;el('vpn-result').textContent='';el('smb-result').textContent='';
}
el('vpn-refresh').onclick=async()=>{
  const token=sid,b=el('vpn-refresh');if(!token||b.disabled||vpnBusy)return;
  b.disabled=true;vpnBusy=true;vpnProfile=null;el('vpn-toggle').disabled=true;
  try{
    const x=await oem('get_openvpn_msg',undefined,token);
    if(sid!==token)return;
    el('vpn-result').textContent='Configuration: '+x.state+'; TLS profile eligible: '+x.eligible+'; tunnel unverified.';
    if(!['enabled','disabled'].includes(x.state)||!/^[0-9a-f]{64}$/.test(x.revision||''))return;
    vpnProfile=x;el('vpn-toggle').disabled=x.state==='disabled'&&x.eligible!=='true';
    el('vpn-toggle').textContent=x.state==='enabled'?'Disable at next boot':'Enable at next boot';
  }catch(e){if(sid===token)el('vpn-result').textContent=e.message;}
  finally{vpnBusy=false;b.disabled=false;}
};
el('vpn-toggle').onclick=async()=>{
  const token=sid,x=vpnProfile;if(!token||!x||vpnBusy||el('vpn-toggle').disabled)return;
  const enable=x.state==='disabled';
  if(!window.confirm('Save OpenVPN startup preference for next manual activation?'))return;
  vpnBusy=true;vpnProfile=null;el('vpn-toggle').disabled=true;
  try{
    const receipt=await oem('set_openvpn',{revision:x.revision,enabled:enable?'1':'0',confirmation:enable?'ENABLE_OPENVPN_NEXT_BOOT':'DISABLE_OPENVPN_NEXT_BOOT'},token);
    if(receipt.state!==(enable?'enabled':'disabled'))throw Error('Startup save unconfirmed');
    if(sid===token)el('vpn-result').textContent='Startup saved. Refresh before any further change.';
  }catch(e){if(sid===token)el('vpn-result').textContent=e.message;}
  finally{vpnBusy=false;}
};
el('smb-refresh').onclick=async()=>{
  const token=sid,b=el('smb-refresh');if(!token||b.disabled)return;
  b.disabled=true;
  try{
    const x=await oem('get_samba_info',undefined,token);
    if(sid===token)el('smb-result').textContent='Package: '+x.state+'; process: '+x.runtime+'; shares unverified.';
  }catch(e){if(sid===token)el('smb-result').textContent=e.message;}
  finally{b.disabled=false;}
};

el('tunnel-refresh').onclick=async()=>{
  const token=sid,b=el('tunnel-refresh');if(!token||b.disabled)return;
  b.disabled=true;el('tunnel-result').textContent='';
  const rows=[];
  try{
    for(const [label,op] of [['N2N','get_n2n_status'],['Shadowsocks DNS','get_ss_dns'],['Shadowsocks redirect','get_ss_redir'],['Shadowsocks tunnel','get_ss_tunnel_info']]){
      try{
        const x=await oem(op,undefined,token);
        if(sid!==token)return;
        rows.push(label+': '+x.state+' / '+x.profile_count+' profile(s); runtime not verified.');
      }catch(e){if(sid!==token)return;rows.push(label+': inventory unavailable.');}
    }
    if(sid===token)el('tunnel-result').textContent=rows.join('\n');
  }finally{b.disabled=false;}
};

let policyReadEpoch=0;
function resetPolicyRead(){
  ++policyReadEpoch;
  el('policy-read-refresh').disabled=false;
  el('policy-read-result').textContent='';
}
el('policy-read-refresh').onclick=async()=>{
  const token=sid,b=el('policy-read-refresh'),out=el('policy-read-result');
  if(!token||b.disabled)return;
  const epoch=++policyReadEpoch; b.disabled=true;out.textContent='';
  const current=()=>sid===token&&policyReadEpoch===epoch;
  const read=op=>oem(op,undefined,token);
  const revision=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
  const count=x=>Number.isInteger(x)&&x>=0&&x<=8;
  const flag=x=>x==='0'||x==='1';
  const mac=x=>typeof x==='string'&&/^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(x);
  const ip=x=>typeof x==='string'&&x.split('.').length===4&&x.split('.').every(p=>/^(0|[1-9][0-9]{0,2})$/.test(p)&&Number(p)<=255);
  const observe=async(kind,label)=>{
    try{
      const [rules,status]=await Promise.all([read('get_'+kind+'_rule'),read('get_'+kind+'_status')]);
      for(const x of [rules,status]){
        if(!revision(x.revision)||!count(x.rule_count)||!count(x.enabled_count)||x.enabled_count>x.rule_count||x.management_scope!=='per_rule'||x.runtime_verified!=='false'||!Array.isArray(x.data)||x.data.length!==x.rule_count||x.data.some(r=>!r||!flag(r.enabled)))throw Error('Invalid policy');
        if(x.data.filter(r=>r.enabled==='1').length!==x.enabled_count)throw Error('Invalid count');
        if(kind==='acl'&&x.global_acl_switch_supported!=='0')throw Error('Unexpected global switch');
        if(kind==='parents_ctrl'&&x.timezone!=='UTC')throw Error('Invalid timezone');
      }
      if(rules.revision!==status.revision||rules.rule_count!==status.rule_count||rules.enabled_count!==status.enabled_count||JSON.stringify(rules.data)!==JSON.stringify(status.data))throw Error('Revision changed');
      return label+': '+rules.enabled_count+' enabled / '+rules.rule_count+' managed; packet enforcement not verified.';
    }catch(e){return label+': observation unavailable.';}
  };
  const forwarding=async()=>{
    try{
      const [m,d,f]=await Promise.all(['get_mac_blacklist','get_dmz','get_redirect_dnat'].map(read));
      if(!revision(m.revision)||m.revision!==f.revision||m.scope!=='lan_to_wan'||!Array.isArray(m.mac_blacklist)||m.mac_blacklist.length>16||m.mac_blacklist.some(x=>!mac(x))||new Set(m.mac_blacklist.map(x=>x.toLowerCase())).size!==m.mac_blacklist.length)throw Error('Invalid inventory');
      if(!flag(d.enabled)||(d.enabled==='1'&&(!ip(d.ipaddr)||d.sport!=='1-65535'))||(d.enabled==='0'&&(d.sport!==''||(d.ipaddr!==''&&!ip(d.ipaddr)))))throw Error('Invalid DMZ');
      if(!Array.isArray(f.data)||f.data.length>128||f.data.some(x=>!x||!flag(x.editable)))throw Error('Invalid forwards');
      return 'MAC blocks: '+m.mac_blacklist.length+'; DMZ (separate observation): '+(d.enabled==='1'?'enabled':d.ipaddr?'disabled':'not configured')+'; forwarding inventory: '+f.data.length+'; packet enforcement not verified.';
    }catch(e){return 'MAC / DMZ / forwarding: observation unavailable.';}
  };
  try{
    const rows=await Promise.all([observe('acl','ACL'),observe('parents_ctrl','Scheduled access (UTC)'),forwarding()]);
    if(current())out.textContent=rows.join('\n');
  }finally{if(current())b.disabled=false;}
};

let legacyReadEpoch=0;
function resetLegacyRead(){
  ++legacyReadEpoch;
  el('legacy-read-refresh').disabled=false;
  el('legacy-read-result').textContent='';
}
el('legacy-read-refresh').onclick=async()=>{
  const token=sid,b=el('legacy-read-refresh'),out=el('legacy-read-result');
  if(!token||b.disabled)return;
  const epoch=++legacyReadEpoch; b.disabled=true;out.textContent='';
  const current=()=>sid===token&&legacyReadEpoch===epoch;
  const read=op=>oem(op,undefined,token);
  const unavailable=label=>label+': observation unavailable.';
  const safeFlag=x=>x==='0'||x==='1';
  const observe=async proto=>{
    const label=proto.toUpperCase();
    try{
      const [cfg,link,short]=await Promise.all(['msg','status','sl_status'].map(s=>read('get_'+proto+'_'+s)));
      const flag=link[proto+'_status'];
      if(cfg.proto!==proto||!safeFlag(cfg.enabled)||cfg.username!==''||cfg.password!==''||!safeFlag(flag)||short[proto+'_status']!==flag)throw Error('Invalid observation');
      const vals=['uptime','rx','tx'].map(k=>link[proto+'_'+k]);
      if(flag==='1'&&!vals.every(x=>typeof x==='string'&&/^[0-9]{1,20}$/.test(x)))throw Error('Invalid counters');
      if(flag==='0'&&vals.some(x=>x!==''))throw Error('Stale counters');
      return label+': startup '+(cfg.enabled==='1'?'enabled':'disabled')+'; IPv4 link '+(flag==='1'?'observed':'not observed')+'; tunnel not verified.';
    }catch(e){return unavailable(label);}
  };
  const n2n=async()=>{
    try{
      const x=await read('get_n2n');
      if(!Number.isInteger(x.profile_count)||x.profile_count<0||x.profile_count>8||x.configuration_supported!=='0'||!Array.isArray(x.data)||x.data.length!==x.profile_count||x.data.some(r=>!r||r.key!==''||r.subnet_name!==''))throw Error('Invalid inventory');
      return 'N2N: '+x.profile_count+' profile(s); tunnel not verified.';
    }catch(e){return unavailable('N2N');}
  };
  const mptcp=async()=>{
    try{
      const x=await read('get_mptcp_info');
      const expected={unavailable:'',disabled:'0',enabled:'1'};
      if(!Object.prototype.hasOwnProperty.call(expected,x.state)||x.kernel_enabled!==expected[x.state]||x.aggregation_verified!=='false'||x.configuration_supported!=='0')throw Error('Invalid capability');
      return 'MPTCP: kernel '+x.state+'; aggregation not verified.';
    }catch(e){return unavailable('MPTCP');}
  };
  try{
    const rows=await Promise.all([observe('pptp'),observe('l2tp'),n2n(),mptcp()]);
    if(current())out.textContent=rows.join('\n');
  }finally{if(current())b.disabled=false;}
};
el('mesh-refresh').onclick=async()=>{
  const token=sid,b=el('mesh-refresh');if(!token||b.disabled)return;
  b.disabled=true;el('mesh-result').textContent='';
  try{
    const x=await oem('get_mesh_topology',undefined,token);
    if(!Array.isArray(x.data))throw Error('Mesh inventory unavailable');
    if(sid===token)el('mesh-result').textContent=x.data.length?x.data.map(r=>r.interface+': '+(r.observed_station_count||'unknown')+' observed stations').join('\n')+'\nTopology unverified.':'No mesh interface observed.';
  }catch(e){if(sid===token)el('mesh-result').textContent=e.message;}
  finally{b.disabled=false;}
};

let currentBoot=null;
function resetManualReboot(){
  currentBoot=null;el('reboot-now').disabled=true;el('reboot-result').textContent='';
}
el('reboot-check').onclick=async()=>{
  const token=sid,b=el('reboot-check');if(!token||b.disabled)return;
  b.disabled=true;resetManualReboot();
  try{
    const x=await rpc('veci.v2.system','rebootStatus',{},token);
    if(x.ok!==true||typeof x.eligible!=='boolean'||x.reboot_verified!==false||!/^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/.test(x.boot_id||''))throw Error('Boot identity unavailable');
    if(sid!==token)return;
    if(x.eligible===true){currentBoot=x.boot_id;el('reboot-now').disabled=false;}
    el('reboot-result').textContent=x.eligible?'Maintenance locks available.':'Maintenance busy or unavailable.';
  }catch(e){if(sid===token)el('reboot-result').textContent=e.message;}
  finally{b.disabled=false;}
};
el('reboot-now').onclick=async()=>{
  const token=sid,boot=currentBoot;if(!token||!boot)return;
  if(!window.confirm('Reboot this WE5927 router now? All connected clients will lose service temporarily.'))return;
  resetManualReboot();
  try{
    const receipt=await oem('reboot',{boot_id:boot,confirmation:'REBOOT_WE5927_NOW'},token);
    if(receipt.requested!==true||receipt.reboot_verified!==false||receipt.previous_boot_id!==boot)throw Error('Inconsistent reboot receipt');
    if(sid===token)el('reboot-result').textContent='Request accepted; actual reboot not yet verified.';
  }catch(e){if(sid===token)el('reboot-result').textContent='Request outcome unknown. Do not retry until you confirm router status.';}
};

let legacyVpnRevision='',legacyVpnProfiles=[];
function resetLegacyVpn(){
  legacyVpnRevision='';legacyVpnProfiles=[];el('legacy-vpn-profile').replaceChildren();
  el('legacy-vpn-disable').disabled=true;el('legacy-vpn-result').textContent='';
}
el('legacy-vpn-profile').onchange=()=>{
  const row=legacyVpnProfiles[Number(el('legacy-vpn-profile').value)];
  el('legacy-vpn-disable').disabled=!legacyVpnRevision||!row||row.auto!=='1';
};
el('legacy-vpn-refresh').onclick=async()=>{
  const token=sid,b=el('legacy-vpn-refresh');if(!token||b.disabled)return;
  b.disabled=true;resetLegacyVpn();
  try{
    const x=await rpc('veci.v2.addon','legacyTunnelStatus',{},token);
    if(!x.ok||!/^[0-9a-f]{64}$/.test(x.revision||'')||!Array.isArray(x.profiles))throw Error('Profile inventory unavailable');
    if(sid!==token)return;
    legacyVpnRevision=x.revision;legacyVpnProfiles=x.profiles;
    for(const [i,row] of x.profiles.entries()){
      const option=document.createElement('option');option.value=String(i);
      option.textContent=row.name+' ('+row.protocol+') — '+(row.auto==='1'?'startup enabled':'startup disabled');
      el('legacy-vpn-profile').append(option);
    }
    el('legacy-vpn-result').textContent=x.profiles.length?'Select an existing profile.':'No eligible named legacy profiles.';
    el('legacy-vpn-profile').onchange();
  }catch(e){if(sid===token)el('legacy-vpn-result').textContent=e.message;}
  finally{b.disabled=false;}
};
el('legacy-vpn-disable').onclick=async()=>{
  const token=sid,revision=legacyVpnRevision,row=legacyVpnProfiles[Number(el('legacy-vpn-profile').value)];
  if(!token||!revision||!row||row.auto!=='1'||!['pptp','l2tp','n2n'].includes(row.protocol))return;
  if(!window.confirm('Disable startup of '+row.name+'? Existing connections remain unchanged until manual activation.'))return;
  resetLegacyVpn();
  try{
    await oem('set_'+row.protocol,{name:row.name,revision,enabled:'0',confirmation:'DISABLE_LEGACY_TUNNEL_NEXT_BOOT'},token);
    if(sid===token)el('legacy-vpn-result').textContent='Startup disabled. Refresh inventory.';
  }catch(e){if(sid===token)el('legacy-vpn-result').textContent=e.message;}
};

let smbStartup=null;
let smbEpoch=0;
let smbBusy=false;
function resetSmbStartup(){
  ++smbEpoch;
  smbBusy=false;
  smbStartup=null;
  el('smb-startup-refresh').disabled=false;
  el('smb-startup-disable').disabled=true;
  el('smb-startup-result').textContent='';
}
function beginSmbRequest(){
  resetSmbStartup();
  smbBusy=true;
  el('smb-startup-refresh').disabled=true;
  return smbEpoch;
}
function finishSmbRequest(epoch){
  if(epoch!==smbEpoch)return;
  smbBusy=false;
  el('smb-startup-refresh').disabled=false;
}
el('smb-startup-refresh').onclick=async()=>{
  const token=sid;
  if(!token||smbBusy)return;
  const epoch=beginSmbRequest();
  try{
    const x=await rpc('veci.v2.addon','smbStatus',{},token);
    if(epoch!==smbEpoch||sid!==token)return;
    if(x.ok!==true||!['absent','ambiguous','enabled','disabled'].includes(x.state))throw Error('SMB startup unavailable');
    el('smb-startup-result').textContent='Service: '+(x.service||'none')+'; startup: '+x.state+'; shares not verified.';
    if(x.state==='enabled'&&['samba4','ksmbd'].includes(x.service)&&/^[0-9a-f]{64}$/.test(x.revision||'')){
      smbStartup=x;el('smb-startup-disable').disabled=false;
    }
  }catch(e){if(epoch===smbEpoch&&sid===token)el('smb-startup-result').textContent=e.message;}
  finally{finishSmbRequest(epoch);}
};
el('smb-startup-disable').onclick=async()=>{
  const token=sid,x=smbStartup;
  if(!token||smbBusy||!x)return;
  if(!window.confirm('Disable SMB startup at next boot? Current file-sharing connections are unchanged.'))return;
  const epoch=beginSmbRequest();
  try{
    await oem('set_samba_status',{service:x.service,revision:x.revision,enabled:'0',confirmation:'DISABLE_SMB_NEXT_BOOT'},token);
    if(epoch===smbEpoch&&sid===token)el('smb-startup-result').textContent='Startup disabled. Refresh before further changes.';
  }catch(e){if(epoch===smbEpoch&&sid===token)el('smb-startup-result').textContent=e.message;}
  finally{finishSmbRequest(epoch);}
};

el('reset-check').onclick=async()=>{
  const token=sid,b=el('reset-check');if(!token||b.disabled)return;
  b.disabled=true;el('reset-result').textContent='';
  try{
    const x=await rpc('veci.v2.system','resetReadiness',{},token);
    const flags=['factoryreset_available','writable_jffs2_overlay','expected_firmware_size','maintenance_idle'];
    if(!x||x.ok!==true||x.reset_allowed!==false||flags.some(key=>typeof x[key]!=='boolean')){
      throw Error('Unexpected reset policy');
    }
    if(sid===token)el('reset-result').textContent=[
      'Factory reset utility: '+(x.factoryreset_available?'present':'unavailable'),
      'Writable JFFS2 overlay: '+(x.writable_jffs2_overlay?'observed':'not verified'),
      'Expected firmware partition: '+(x.expected_firmware_size?'observed':'not verified'),
      'Maintenance: '+(x.maintenance_idle?'idle':'busy or unavailable'),
      'Reset locked: recovery and initial configuration acceptance required.'
    ].join('\n');
  }catch(e){if(sid===token)el('reset-result').textContent=e.message;}
  finally{if(sid===token)b.disabled=false;}
};
