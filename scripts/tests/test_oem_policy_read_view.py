"""Read-only policy UI using actual native CGI responses; no browser/hardware claim."""
import json,os,subprocess,unittest,tempfile
from pathlib import Path
from test_oem_policy_read_exact import PolicyReadExact,OPS
ROOT=Path(__file__).resolve().parents[2]
def run_view(path,rows):
    script=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('let policyReadEpoch=0;'),b=s.indexOf('let legacyReadEpoch=0;',a);
assert(a>=0&&b>a);
const rows=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),els={},calls=[],el=id=>els[id]??={disabled:false,textContent:''};
let bad=false,fail=false,hold=false,release=[];
const c=vm.createContext({sid:'a',el,oem:async(op,body,token)=>{
 assert.equal(body,undefined);assert.equal(token,c.sid);calls.push(op);
 if(hold)await new Promise(r=>release.push(r));
 if(fail)throw Error('offline');
 const x=JSON.parse(JSON.stringify(rows[op]));
 if(bad&&['get_acl_status','get_redirect_dnat','get_parents_ctrl_status'].includes(op))x.revision='b'.repeat(64);
 return x;
}});
vm.runInContext(s.slice(a,b),c);
(async()=>{
 const run=el('policy-read-refresh').onclick,out=el('policy-read-result');
 await run();assert.equal(calls.length,7);assert.equal(new Set(calls).size,7);
 assert(out.textContent.includes('ACL: 1 enabled / 2 managed'));
 assert(out.textContent.includes('Scheduled access (UTC): 1 enabled / 1 managed'));
 assert(out.textContent.includes('MAC blocks: 1; DMZ (separate observation): enabled; forwarding inventory: 1'));
 assert.equal((out.textContent.match(/packet enforcement not verified/g)||[]).length,3);
 bad=true;await run();assert.equal((out.textContent.match(/observation unavailable/g)||[]).length,3);
 bad=false;fail=true;await run();assert.equal((out.textContent.match(/observation unavailable/g)||[]).length,3);fail=false;
 hold=true;const pending=run();const n=calls.length;await run();assert.equal(calls.length,n);
 c.sid='b';vm.runInContext('resetPolicyRead()',c);for(const r of release)r();await pending;
 assert.equal(out.textContent,'');assert.equal(el('policy-read-refresh').disabled,false);
 hold=false;await run();assert(out.textContent.includes('MAC blocks: 1'));
 c.sid='';vm.runInContext('resetPolicyRead()',c);const last=calls.length;await run();assert.equal(calls.length,last);
 console.log('POLICY_READ_VIEW=PASS; GET_ONLY=PASS; STALE_SESSION_REJECTED=PASS; NO_PACKET_ENFORCEMENT_CLAIM');
})().catch(e=>{console.error(e);process.exit(1)});
"""
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"rows.json";p.write_text(json.dumps(rows))
        result=subprocess.run(["node","--unhandled-rejections=strict","-e",script,str(path),str(p)],capture_output=True,text=True,timeout=12)
        if result.returncode:raise AssertionError(result.stdout+result.stderr)
        print(result.stdout.strip())
class PolicySourceView(unittest.TestCase):
    def test_source_lifecycle(self):
        rev="a"*64
        acl=dict(revision=rev,rule_count=2,enabled_count=1,management_scope="per_rule",runtime_verified="false",global_acl_switch_supported="0",data=[{"enabled":"1"},{"enabled":"0"}])
        par=dict(revision=rev,rule_count=1,enabled_count=1,management_scope="per_rule",runtime_verified="false",timezone="UTC",data=[{"enabled":"1"}])
        rows=dict(get_acl_rule=acl,get_acl_status=acl,get_parents_ctrl_rule=par,get_parents_ctrl_status=par,
                  get_mac_blacklist=dict(revision=rev,scope="lan_to_wan",mac_blacklist=["02:00:00:00:00:01"]),
                  get_dmz=dict(enabled="1",ipaddr="192.168.1.2",sport="1-65535"),
                  get_redirect_dnat=dict(revision=rev,data=[{"editable":"1"}]))
        run_view(ROOT/"rebuild/oem-updated/frontend/tools.js",rows)
class PolicyStagedView(PolicyReadExact):
    def test_exact_native_responses_in_staged_view(self):
        rows={op:self.call(op) for op in OPS}
        self.assertTrue(all(x["code"]=="1" for x in rows.values()))
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        html=(pkg/"files/www/oem-tools/index.html").read_text()
        for id in ("policy-read-refresh","policy-read-result"):self.assertEqual(html.count('id="'+id+'"'),1)
        self.assertIn("Packet enforcement is not verified.",html)
        run_view(pkg/"files/www/oem-tools/tools.js",rows)
