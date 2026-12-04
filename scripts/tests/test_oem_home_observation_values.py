"""Read-only dashboard observation contract, using staged vendor JS and mocks."""
import ast,os,subprocess,tempfile,textwrap,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.environ.get('VECI_TEST_OEM_STAGED'),'baseline stage required')
class HomeObservation(unittest.TestCase):
 def test_exact_remaining_cpu_and_unknown_display(self):
  base=Path(os.environ['VECI_TEST_OEM_STAGED'])/'files/www/assets/js/home.5db31f8c.js'
  s=base.read_text()
  tree=ast.parse((ROOT/'rebuild/oem-updated/stage_variant.py').read_text())
  edits=next(ast.literal_eval(n.value) for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='edits' for t in n.targets) and isinstance(n.value,ast.Tuple))
  for before,after in edits[-2:]:
   before=before.replace('/webapi?','/cgi-bin/webapi?');after=after.replace('/webapi?','/cgi-bin/webapi?')
   self.assertEqual(s.count(before),1);s=s.replace(before,after)
  self.assertNotIn('Math.floor(e.cpu_usage',s)
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8');
const a=s.indexOf('get_system_status:function()'),b=s.indexOf(',get_topology:function',a);
const read=vm.runInNewContext('({'+s.slice(a,b)+'})').get_system_status;
const c=s.indexOf('device:{get:function()'),d=s.indexOf(',traffic_title:function',c);
const display=vm.runInNewContext('({'+s.slice(c,d)+'})').device.get;
let response,resolve;
const v={resp:{device:''},$t:()=>[{}, {}, {}, {}],$req:{get:async()=>response}};
const values=()=>Array.from(display.call(v),x=>x.value);
(async()=>{
 response={code:'1',cpu_usage:'99',memory_usage:'0',load_avg:'1.00 2.00 3.00',online_user_num:'0'};
 await read.call(v);assert.deepEqual(values(),['99%','0%','1.00 2.00 3.00','0']);
 response={code:'1',cpu_usage:'',memory_usage:'101',load_avg:'bad',online_user_num:''};
 await read.call(v);assert.deepEqual(values(),['--','--','--','--']);
 response={code:'-4'};await read.call(v);assert.deepEqual(values(),['--','--','--','--']);
 v.$req.get=async()=>{throw Error('offline')};await read.call(v);assert.deepEqual(values(),['--','--','--','--']);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'home.js';f.write_text(s)
   subprocess.run(['node','--check',str(f)],check=True,timeout=8)
   subprocess.run(['node','-e',js,str(f)],check=True,timeout=8)
