"""Actual native optional controls, isolated DOM and deferred transport."""
import json,os,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
class OptionalTransaction(unittest.TestCase):
 def test_confirm_receipt_single_flight_and_session(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync(process.argv[1],'utf8');
const section=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
const elements=new Map(),el=id=>{if(!elements.has(id))elements.set(id,{disabled:false,value:'',textContent:'',reset(){}});return elements.get(id);};
let confirm=false, calls=[],pending;
const profile={state:'disabled',revision:'a'.repeat(64),eligible:'true',data:[{interface:'usb0',download:'10000',upload:'2000',qdisc:'cake',script:'piece_of_cake.qos'}]};
const c=vm.createContext({sid:'fixture-session',el,window:{confirm:()=>confirm},oem:async(op,body,token)=>{
 calls.push({op,body,token});
 if(!body)return profile;
 return new Promise(resolve=>{pending=resolve});
}});
vm.runInContext(section('let optionalProfiles=','let ttlRevision=')+section("el('sqm-form').onsubmit=",'let pppoeRevision=')+section('let vpnProfile=',"el('smb-refresh')"),c);
(async()=>{
 const refresh=()=>el('optional-refresh').onclick();
 const count=()=>calls.filter(x=>x.body).length;
 const submit=()=>el('sqm-form').onsubmit({preventDefault(){}});
 await refresh();assert.equal(calls.length,2);
 await el('ddns-toggle').onclick();assert.equal(count(),0);
 confirm=true;
 let p=el('ddns-toggle').onclick();
 assert.equal(count(),1);assert.equal(calls.at(-1).body.confirmation,'ENABLE_DDNS_NEXT_BOOT');
 await refresh();await el('sqm-toggle').onclick();await el('ddns-toggle').onclick();assert.equal(calls.length,3);
 pending({apply_state:'active'});await p;
 assert(el('ddns-result').textContent.includes('unconfirmed'));assert(el('ddns-toggle').disabled);assert(el('ddns-check').disabled);
 await refresh();p=el('ddns-toggle').onclick();pending({apply_state:'pending_manual_activation'});await p;
 assert(el('ddns-result').textContent.includes('manual activation'));assert(el('ddns-toggle').disabled);
 await refresh();p=el('sqm-toggle').onclick();assert.equal(calls.at(-1).body.confirmation,'ENABLE_SQM_NEXT_BOOT');
 await submit();assert.equal(calls.at(-1).op,'set_qos_status');pending({apply_state:'pending_manual_activation'});await p;
 await refresh();p=submit();assert.equal(calls.at(-1).op,'set_qos');assert.equal(calls.at(-1).body.interface,'usb0');await refresh();pending({apply_state:'pending_manual_activation'});await p;
 assert(el('sqm-save').disabled);assert(el('sqm-result').textContent.includes('Refresh'));
 await refresh();p=el('ddns-check').onclick();pending({provider_update_verified:'true',exit_code:'0',detection_ret:'fixture'});await p;
 assert(el('ddns-lookup-result').textContent.includes('unconfirmed'));
 p=el('ddns-check').onclick();pending({provider_update_verified:'false',exit_code:'0',detection_ret:'fixture'});await p;
 assert(el('ddns-lookup-result').textContent.includes('provider update unverified'));
 await el('vpn-refresh').onclick();p=el('vpn-toggle').onclick();assert.equal(calls.at(-1).body.confirmation,'ENABLE_OPENVPN_NEXT_BOOT');
 const before=calls.length;await el('vpn-refresh').onclick();await el('vpn-toggle').onclick();assert.equal(calls.length,before);
 pending({state:'disabled'});await p;assert(el('vpn-result').textContent.includes('unconfirmed'));
 await el('vpn-refresh').onclick();p=el('vpn-toggle').onclick();
 c.sid='';vm.runInContext('resetVpn();resetOptional()',c);pending({state:'enabled'});await p;assert.equal(el('vpn-result').textContent,'');
 c.sid='new-session';await el('vpn-refresh').onclick();p=el('vpn-toggle').onclick();pending({state:'enabled'});await p;assert(el('vpn-result').textContent.includes('Refresh'));assert(el('vpn-toggle').disabled);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(BASE/"frontend/tools.js")],check=True,timeout=8)
 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
 def test_exact_staged_transaction_controls(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"]);m=json.loads((p/"development-manifest.json").read_text())
  self.assertEqual(m["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(m["flash_allowed"],False)
  self.assertEqual((p/"files/www/oem-tools/tools.js").read_bytes(),(BASE/"frontend/tools.js").read_bytes())
  self.assertEqual((p/"files/usr/libexec/oem-updated/write-adapter").read_bytes(),(BASE/"backend/write-adapter.sh").read_bytes())
  html=(p/"files/www/oem-tools/index.html").read_text()
  for target in ("optional-refresh","ddns-toggle","ddns-check","sqm-toggle","sqm-form","vpn-refresh","vpn-toggle"):
   self.assertEqual(html.count('id="'+target+'"'),1)
  print("STAGED_OPTIONAL_TRANSACTIONS=5/5; BROWSER_UAT=NOT_RUN")
