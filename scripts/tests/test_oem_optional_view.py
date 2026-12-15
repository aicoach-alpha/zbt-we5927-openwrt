"""Optional service pages: exact vendor replacements, no legacy form submissions."""
import ast,hashlib,json,os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
VIEW=BASE/"frontend/optional-view.js"
class OptionalView(unittest.TestCase):
 def test_native_contract_and_no_legacy_write(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const factory=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'));
(async()=>{
 for(const [kind,ops,anchor] of [['ddns',['get_ddns','get_ddns_stat'],'optional-refresh'],['sqm',['get_qos','get_qos_status'],'optional-refresh'],['openvpn',['get_openvpn_msg','get_openvpn_status'],'vpn-refresh']]){
  const c=factory(kind),calls=[];
  const v={...c.data(),...c.methods,$req:{get:async p=>{calls.push(p);if(p.endsWith('get_openvpn_status'))return {code:'1',openvpn_status:'1',tunnel_verified:'false'};return {code:'1',state:'enabled',update_success:'unknown',runtime:'unknown',scope:'interface_sqm'};},post(){throw Error('legacy write forbidden');}}};
  const p=v.refresh();v.refresh();await p;
  assert.deepEqual(calls,ops.map(x=>'/webapi?op='+x));assert.equal(v.state,'enabled');assert.equal(v.busy,false);if(kind==='openvpn')assert.equal(v.process,'running');
  const out=JSON.stringify(c.render.call(v,(...a)=>a));assert(out.includes('/oem-tools/#'+anchor));assert(!out.includes('password')&&!out.includes('form"')&&!out.includes('input"'));
  v.$req.get=async()=>({code:'-4',state:'enabled'});await v.refresh();assert.equal(v.state,'unknown');
  v.$req.get=async()=>{throw Error('offline')};await v.refresh();assert.equal(v.state,'unknown');assert.equal(v.busy,false);
  if(kind==='ddns'){
   v.$req.get=async p=>{assert.equal(p,'/webapi?op=get_ddns_log');return {code:'1',ddns_log:'DDNS start'};};
   await v.refreshLog();assert.equal(v.log,'DDNS start');
   v.$req.get=async()=>({code:'1',ddns_log:'fixture-secret'});await v.refreshLog();assert.equal(v.log,'Log tidak tersedia.');
  }
  if(kind==='openvpn'){
   for(const bad of [{code:'1',openvpn_status:'1',tunnel_verified:'true'},{code:'1',openvpn_status:1,tunnel_verified:'false'},{code:'-4',openvpn_status:'1',tunnel_verified:'false'}]){
    v.$req.get=async p=>p.endsWith('get_openvpn_status')?bad:{code:'1',state:'disabled'};await v.refresh();assert.equal(v.process,'unknown');assert.equal(v.state,'unknown');
   }
   v.$req.get=async p=>p.endsWith('get_openvpn_status')?{code:'1',openvpn_status:'0',tunnel_verified:'false'}:{code:'1',state:'enabled'};await v.refresh();assert.equal(v.process,'not running');assert.equal(v.state,'enabled');
   v.$req.get=async()=>{throw Error('offline')};await v.refresh();assert.equal(v.process,'unknown');
  }
  if(kind!=='openvpn'){v.$req.get=async()=>({code:'1',state:'enabled',update_success:'success',runtime:'verified',scope:'per_ip'});await v.refresh();assert.equal(v.state,'unknown');}
 }
 assert.throws(()=>factory('invalid'));
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(VIEW)],check=True,timeout=5)
 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_REFERENCE"),"exact vendor reference required")
 def test_exact_optional_component_replacements(self):
  ref=Path(os.environ["VECI_TEST_OEM_REFERENCE"])
  self.assertEqual(hashlib.sha256(ref.read_bytes()).hexdigest(),"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  tree=ast.parse((BASE/"stage_variant.py").read_text())
  rows=next(ast.literal_eval(x.value) for x in ast.walk(tree) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="optional_components" for t in x.targets))
  self.assertEqual(len(rows),3)
  with tempfile.TemporaryDirectory() as tmp:
   for name,first,last,digest,kind,prefix,suffix in rows:
    raw=subprocess.check_output(["unsquashfs","-cat","-offset","1184772",str(ref),"www/assets/js/"+name]).decode()
    start=raw.index(first);end=raw.index(last,start);old=raw[start:end]
    self.assertEqual(hashlib.sha256(old.encode()).hexdigest(),digest)
    self.assertEqual(raw.count(old),1)
    patched=raw.replace(old,prefix+VIEW.read_text().strip()+"("+json.dumps(kind)+")"+suffix)
    for op in ("set_ddns","set_qos","set_qos_status","set_openvpn","ddns_detection"):
     self.assertNotIn("op="+op,patched)
    p=Path(tmp)/name;p.write_text(patched)
    subprocess.run(["node","--check",str(p)],check=True,capture_output=True,timeout=5)
  print("EXACT_OPTIONAL_COMPONENTS=3/3; BROWSER_UAT=NOT_RUN")

 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
 def test_staged_optional_views_and_native_targets(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  m=json.loads((p/"development-manifest.json").read_text())
  self.assertEqual(m["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(m["flash_allowed"],False)
  self.assertEqual((p/"files/usr/libexec/oem-updated/read-only-adapter").read_bytes(),(BASE/"backend/read-only-adapter.sh").read_bytes())
  self.assertEqual((p/"files/www/cgi-bin/webapi").read_bytes(),(BASE/"backend/webapi").read_bytes())
  tree=ast.parse((BASE/"stage_variant.py").read_text())
  rows=next(ast.literal_eval(x.value) for x in ast.walk(tree) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="optional_components" for t in x.targets))
  for name,first,last,digest,kind,prefix,suffix in rows:
   code=(p/"files/www/assets/js"/name).read_text()
   self.assertIn(prefix+VIEW.read_text().strip().replace("/webapi?","/cgi-bin/webapi?")+"("+json.dumps(kind)+")"+suffix,code)
  html=(p/"files/www/oem-tools/index.html").read_text()
  self.assertEqual(html.count('id="optional-refresh"'),1)
  self.assertEqual(html.count('id="vpn-refresh"'),1)
  print("STAGED_OPTIONAL_VIEWS=3/3; NATIVE_TARGETS=2/2; BROWSER_UAT=NOT_RUN")
