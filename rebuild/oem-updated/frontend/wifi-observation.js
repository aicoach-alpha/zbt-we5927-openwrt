'use strict';
(() => {
  const button=el('wifi-observation-refresh'), output=el('wifi-observation-result');
  if(!button||!output)return;
  let generation=0;
  function reset(){generation++;output.textContent='';button.disabled=false;}
  function format(x){
    const o=x&&x.ok===true&&x.client_observation;
    const count=n=>Number.isSafeInteger(n)&&n>=0?n:null;
    const iw=count(o?.iw_count),hp=count(o?.hostapd_count);
    let state='Data observasi tidak tersedia.';
    if(iw!==null&&hp!==null){
      if(o.state==='zero_observed'&&iw===0&&hp===0)state='Kedua sumber mengamati 0 client.';
      else if(o.state==='observed'&&iw===hp&&iw>0)state='Kedua sumber mengamati '+iw+' client.';
      else if(o.state==='mismatch'&&iw!==hp)state='Jumlah observasi berbeda.';
    }
    const lines=[state,'iw: '+(iw??'—')+' · hostapd: '+(hp??'—')];
    const a=x&&x.ok===true&&x.ap_snapshot;
    if(a&&a.attribution==='interface_totals_not_proof_of_associated_client'){
      const bytes=v=>typeof v==='string'&&/^[0-9]{1,20}$/.test(v)?v+' B':'—';
      if(typeof a.interface==='string'&&/^[A-Za-z0-9_.-]{1,15}$/.test(a.interface))
        lines.push('Interface: '+a.interface);
      if(typeof a.bssid==='string'&&/^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i.test(a.bssid))
        lines.push('BSSID: '+a.bssid);
      lines.push('Total interface RX: '+bytes(a.rx_bytes)+' · TX: '+bytes(a.tx_bytes));
    }
    lines.push('Bukan bukti konektivitas atau traffic client tertentu.');
    return lines.join('\n');
  }
  button.onclick=async()=>{
    if(!sid||button.disabled)return;
    const token=sid,request=++generation;
    button.disabled=true;output.textContent='';
    try{
      const x=await rpc('veci.v2.wifi','info',{},token,16000);
      if(token===sid&&request===generation)output.textContent=format(x);
    }catch(e){
      if(token===sid&&request===generation)output.textContent='Data observasi tidak tersedia.';
    }finally{
      if(request===generation)button.disabled=false;
    }
  };
  globalThis.OemWifiObservation={reset};
})();
