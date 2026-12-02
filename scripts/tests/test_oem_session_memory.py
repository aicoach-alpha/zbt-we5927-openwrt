"""Exact vendor transport patch: memory-only token, no Vuex snapshot."""
import ast,hashlib,os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
def replacements():
 tree=ast.parse((BASE/"stage_variant.py").read_text())
 return next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="REPLACEMENTS" for t in n.targets))
class SessionMemory(unittest.TestCase):
 def test_token_module_memory_only(self):
  old,new=next((a,b) for a,b in replacements() if 'n="AC_TOKEN"' in a)
  js=r"""
const vm=require('vm'),assert=require('assert');
let removes=0,sets=0,gets=0;
const cookie={remove(k){assert.equal(k,'AC_TOKEN');removes++;},set(){sets++;throw Error('persistent write')},get(){gets++;throw Error('persistent read')}};
const a=()=>cookie;a.n=x=>({a:x});
const source=process.argv[1]+';({put:o,get:r,clear:s})';
const c=vm.runInNewContext(source,{a});
assert.equal(removes,1);assert.equal(c.get(),undefined);
c.put('a'.repeat(32));assert.equal(c.get(),'a'.repeat(32));
for(const bad of ['0'.repeat(32),'bad',null,{},'A'.repeat(32)]){c.put(bad);assert.equal(c.get(),undefined);}
c.put('b'.repeat(32));c.clear();assert.equal(c.get(),undefined);assert.equal(removes,2);
const fresh=vm.runInNewContext(source,{a});assert.equal(fresh.get(),undefined);assert.equal(sets,0);assert.equal(gets,0);
"""
  subprocess.run(["node","-e",js,new],check=True,timeout=5)
 def test_snapshot_purge_without_hydration(self):
  pairs=[(a,b) for a,b in replacements() if 'sessionStorage.getItem("store")' in a or 'sessionStorage.setItem("store"' in a]
  self.assertEqual(len(pairs),2)
  js=r"""
const vm=require('vm'),assert=require('assert');
let removed=0;
const ctx={sessionStorage:{getItem(){throw Error('snapshot read forbidden')},setItem(){throw Error('snapshot write forbidden')},removeItem(key){assert.equal(key,'store');removed++;}}};
for(const code of process.argv.slice(1))vm.runInNewContext(code,ctx);
assert.equal(removed,2);
"""
  subprocess.run(["node","-e",js,*[b for a,b in pairs]],check=True,timeout=5)
 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_REFERENCE"),"exact vendor reference required")
 def test_exact_vendor_session_patch(self):
  ref=Path(os.environ["VECI_TEST_OEM_REFERENCE"])
  self.assertEqual(hashlib.sha256(ref.read_bytes()).hexdigest(),"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  code=subprocess.check_output(["unsquashfs","-cat","-offset","1184772",str(ref),"www/assets/js/app.d4300432.js"]).decode()
  for a,b in replacements():
   self.assertEqual(code.count(a),1)
   code=code.replace(a,b)
  for banned in ('i.a.set(n,e)','i.a.get(n)','sessionStorage.getItem("store")','sessionStorage.setItem("store"','JSON.stringify(e.$store.state)'):
   self.assertNotIn(banned,code)
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/"app.js";p.write_text(code)
   subprocess.run(["node","--check",str(p)],check=True,capture_output=True,timeout=5)
  print("EXACT_VENDOR_SESSION_PATCH=PASS; PERSISTENT_TOKEN_READ_WRITE=ABSENT; BROWSER_UAT=NOT_RUN")
