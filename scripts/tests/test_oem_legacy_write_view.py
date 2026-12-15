"""Exercise existing staged disable-only controls with actual native inventory.
The UI harness substitutes transport; CGI/native mutation has separate exact evidence.
"""
import os,json,subprocess,tempfile
from pathlib import Path
from test_oem_legacy_write_exact import LegacyWriteExact,STAGE
class LegacyWriteView(LegacyWriteExact):
    def test_existing_controls_use_only_disable_contract(self):
        inventory=self.inventory()
        pkg=Path(STAGE);html=(pkg/"files/www/oem-tools/index.html").read_text()
        for id in ("legacy-vpn-refresh","legacy-vpn-profile","legacy-vpn-disable","legacy-vpn-result"):
            self.assertEqual(html.count('id="'+id+'"'),1)
        self.assertIn("Disable at next boot",html)
        script=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf("let legacyVpnRevision="),b=s.indexOf("let smbStartup=",a);
assert(a>=0&&b>a);
const inventory=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),els={},calls=[];
const el=id=>els[id]??={disabled:false,textContent:'',value:'0',children:[],replaceChildren(){this.children=[];this.value='0'},append(x){this.children.push(x)}};
let confirm=false,fail=false,hold=false,release;
const c=vm.createContext({sid:'a',el,document:{createElement:()=>({})},window:{confirm:()=>confirm},
rpc:async(object,method,body,token)=>{
assert.equal(object,'veci.v2.addon');assert.equal(method,'legacyTunnelStatus');assert.equal(token,c.sid);
if(hold)await new Promise(r=>{release=r});return inventory;
},
oem:async(op,body,token)=>{assert.equal(token,c.sid);calls.push({op,body});if(fail)throw Error('rejected');return {code:'1',apply_state:'pending_manual_activation'};}});
vm.runInContext(s.slice(a,b),c);
(async()=>{
 const refresh=el('legacy-vpn-refresh').onclick,disable=el('legacy-vpn-disable').onclick,select=el('legacy-vpn-profile'),result=el('legacy-vpn-result');
 await refresh();assert.equal(select.children.length,3);
 await disable();assert.equal(calls.length,0);
 confirm=true;
 for(const [i,row] of inventory.profiles.entries()){
  await refresh();select.value=String(i);select.onchange();assert.equal(el('legacy-vpn-disable').disabled,false);
  await disable();assert.equal(calls.length,i+1);
  const x=calls[i];assert.equal(x.op,'set_'+row.protocol);
  assert.deepEqual(JSON.parse(JSON.stringify(x.body)),{name:row.name,revision:inventory.revision,enabled:'0',confirmation:'DISABLE_LEGACY_TUNNEL_NEXT_BOOT'});
  assert.equal(el('legacy-vpn-disable').disabled,true);
  await disable();assert.equal(calls.length,i+1);
 }
 await refresh();fail=true;await disable();assert.equal(result.textContent,'rejected');assert.equal(el('legacy-vpn-disable').disabled,true);fail=false;
 hold=true;const pending=refresh();c.sid='b';vm.runInContext('resetLegacyVpn()',c);release();await pending;
 assert.equal(select.children.length,0);assert.equal(result.textContent,'');assert.equal(el('legacy-vpn-disable').disabled,true);
 console.log('LEGACY_DISABLE_UI=PASS; CONFIRMATION_REQUIRED=PASS; NO_ENABLE_OR_CREDENTIAL_EDIT=PASS; STALE_SESSION_REJECTED=PASS');
})().catch(e=>{console.error(e);process.exit(1)});
"""
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"inventory.json";p.write_text(json.dumps(inventory))
            x=subprocess.run(["node","--unhandled-rejections=strict","-e",script,str(pkg/"files/www/oem-tools/tools.js"),str(p)],capture_output=True,text=True,timeout=15)
            self.assertEqual(x.returncode,0,x.stdout+x.stderr);print(x.stdout.strip())
