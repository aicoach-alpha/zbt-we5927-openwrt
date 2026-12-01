"""Execute the exact OEM replacement handlers without a live router."""
import ast,json,subprocess,unittest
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
