"""Exercise exact staged local language preference logic with no browser/network access."""
import ast
from pathlib import Path
import subprocess,unittest
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/stage_variant.py"
class LanguageView(unittest.TestCase):
 def test_browser_preference_without_router_mutation(self):
  tree=ast.parse(P.read_text())
  values={n.targets[0].id:ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ("language_new","lang_local")}
  script="""
const vm=require('vm'),assert=require('assert');
const state=new Map();let reload=0;
const ctx={localStorage:{getItem:k=>state.get(k)||null,setItem:(k,v)=>state.set(k,v)},window:{location:{reload:()=>reload++}}};
const f=vm.runInNewContext('({'+process.argv[1]+'}).setLang',ctx);
const view={$i18n:{locale:'en'}};
f.call(view,'id');assert.equal(view.$i18n.locale,'id');assert.equal(state.get('lang'),'id');assert.equal(reload,1);
f.call(view,'invalid');assert.equal(state.get('lang'),'id');assert.equal(reload,1);
const expression=process.argv[2].split('.then(')[0];
(async()=>{assert.equal((await vm.runInNewContext(expression,ctx)).language,'id');state.set('lang','invalid');assert.equal((await vm.runInNewContext(expression,ctx)).language,'');})().catch(e=>{console.error(e);process.exit(1);});
"""
  subprocess.run(["node","-e",script,values["language_new"],values["lang_local"]],check=True,timeout=5)
