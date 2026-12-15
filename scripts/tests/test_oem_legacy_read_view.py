"""Exercise actual staged supplemental read UI, not a physical browser."""
import json,os,subprocess,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
ROOT=Path(__file__).resolve().parents[2]
class LegacyReadView(unittest.TestCase):
    def run_view(self,path):
        js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('let legacyReadEpoch=0;'),b=s.indexOf("el('mesh-refresh').onclick",a);
assert(a>=0&&b>a);const els={},calls=[],el=id=>els[id]??={disabled:false,textContent:''};
let bad=false,failed=false,hold=false,release;
const answer=op=>{
 if(op==='get_n2n')return {profile_count:1,configuration_supported:'0',data:[{key:'',subnet_name:''}]};
 if(op==='get_mptcp_info')return {state:'enabled',kernel_enabled:'1',aggregation_verified:bad?'true':'false',configuration_supported:'0'};
 const p=op.includes('pptp')?'pptp':'l2tp';
 if(op.endsWith('_msg'))return {proto:p,enabled:'0',username:'',password:''};
 if(op.endsWith('_sl_status'))return {[p+'_status']:bad?'0':'1'};
 return {[p+'_status']:'1',[p+'_uptime']:'123',[p+'_rx']:'12',[p+'_tx']:'34'};
};
const c=vm.createContext({sid:'a',el,oem:async(op,body,token)=>{
 assert.equal(body,undefined);assert.equal(token,c.sid);calls.push(op);
 if(hold)await new Promise(r=>{release??=[];release.push(r)});
 if(failed)throw Error('offline');return answer(op);
}});
vm.runInContext(s.slice(a,b),c);
(async()=>{
 const run=el('legacy-read-refresh').onclick,out=el('legacy-read-result');
 await run();assert.equal(calls.length,8);assert(out.textContent.includes('PPTP: startup disabled; IPv4 link observed; tunnel not verified.'));
 assert(out.textContent.includes('N2N: 1 profile(s); tunnel not verified.'));assert(out.textContent.includes('aggregation not verified.'));
 bad=true;await run();assert(out.textContent.includes('PPTP: observation unavailable.'));assert(out.textContent.includes('MPTCP: observation unavailable.'));
 bad=false;failed=true;await run();assert.equal((out.textContent.match(/observation unavailable/g)||[]).length,4);failed=false;
 hold=true;const pending=run();const n=calls.length;await run();assert.equal(calls.length,n);
 c.sid='b';vm.runInContext('resetLegacyRead()',c);for(const r of release)r();await pending;assert.equal(out.textContent,'');assert.equal(el('legacy-read-refresh').disabled,false);
 hold=false;await run();assert(out.textContent.includes('MPTCP: kernel enabled'));c.sid='';vm.runInContext('resetLegacyRead()',c);const last=calls.length;await run();assert.equal(calls.length,last);assert.equal(out.textContent,'');
 console.log('LEGACY_OBSERVATION_VIEW=PASS; STALE_SESSION_REJECTED=PASS; GET_ONLY=PASS');
})().catch(e=>{console.error(e);process.exit(1)});
"""
        p=subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(path)],capture_output=True,text=True,timeout=12)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr);print(p.stdout.strip())
    def test_source_view(self):
        self.run_view(ROOT/"rebuild/oem-updated/frontend/tools.js")
    @unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED") and os.getenv("VECI_TEST_OEM_STAGE_PROOF"),"exact stage required")
    def test_exact_staged_view(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"]);proof=json.loads(Path(os.environ["VECI_TEST_OEM_STAGE_PROOF"]).read_text())
        self.assertTrue(matches_package(pkg,proof))
        html=(pkg/"files/www/oem-tools/index.html").read_text()
        for id in ("legacy-read-refresh","legacy-read-result"):self.assertEqual(html.count('id="'+id+'"'),1)
        self.assertIn("no credentials, tunnel activation or aggregation proof",html.lower())
        self.run_view(pkg/"files/www/oem-tools/tools.js")
