"""Execute the exact OEM replacement handlers without a live router."""
import ast,hashlib,json,os,subprocess,tempfile,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/stage_variant.py"
class RetiredActions(unittest.TestCase):
 def test_legacy_handlers_only_explain_unavailability(self):
  tree=ast.parse(P.read_text())
  rows=next(ast.literal_eval(x.value) for x in ast.walk(tree) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="retired_actions" for t in x.targets))
  self.assertEqual(len(rows),3)
  script="""
const vm=require('vm'),assert=require('assert');
for(const row of JSON.parse(process.argv[1])){
 const methods=vm.runInNewContext('({'+row[5]+'})');
 let warnings=0;
 const context={$message:{warning:s=>{assert(s.length>10);warnings++}},$req:{get(){throw Error('request forbidden')}},proxy_req(){throw Error('request forbidden')},port:{port_wan:'fixed',port:[{port:'1'}]}};
 for(const method of Object.values(methods))method.call(context,{port:'2'});
 assert.equal(warnings,Object.keys(methods).length);
 assert.equal(context.port.port_wan,'fixed');
 assert.equal(context.port.port[0].port,'1');
}
"""
  subprocess.run(["node","-e",script,json.dumps(rows)],check=True,timeout=5)

 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_REFERENCE"),"exact vendor reference required")
 def test_exact_vendor_anchors_and_patched_javascript(self):
  reference=Path(os.environ["VECI_TEST_OEM_REFERENCE"])
  self.assertEqual(hashlib.sha256(reference.read_bytes()).hexdigest(),"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  tree=ast.parse(P.read_text())
  rows=next(ast.literal_eval(x.value) for x in ast.walk(tree) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="retired_actions" for t in x.targets))
  with tempfile.TemporaryDirectory() as tmp:
   for name,first,last,offset,digest,replacement in rows:
    stock=subprocess.check_output(["unsquashfs","-cat","-offset","1184772",str(reference),"www/assets/js/"+name]).decode()
    start=stock.index(first);end=stock.index(last,start)+offset
    old=stock[start:end]
    self.assertEqual(hashlib.sha256(old.encode()).hexdigest(),digest)
    self.assertEqual(stock.count(old),1)
    updated=stock.replace(old,replacement)
    self.assertNotIn(old,updated)
    self.assertEqual(updated.count(replacement),1)
    target=Path(tmp)/name;target.write_text(updated)
    subprocess.run(["node","--check",str(target)],check=True,capture_output=True,timeout=8)
  print("EXACT_VENDOR_RETIRED_ACTION_ANCHORS=3/3; PATCHED_JS_SYNTAX=3/3; BROWSER_UAT=NOT_RUN")
