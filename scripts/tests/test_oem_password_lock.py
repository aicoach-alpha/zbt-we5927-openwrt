"""Exercise the retired password dialog with exact source and optional vendor image."""
import os,hashlib,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"rebuild/oem-updated"))
from stage_variant import REPLACEMENTS
class PasswordLock(unittest.TestCase):
 def test_dialog_clears_credentials_without_mutation(self):
  old,new=next((a,b) for a,b in REPLACEMENTS if a.startswith("handle_user:function"))
  script="""
const assert=require('assert'),vm=require('vm');
const methods=vm.runInNewContext('({'+process.argv[1]+'})');
(async()=>{
 let warnings=0, logout=0, pushes=0;
 const c={...methods,show_dialog:true,old_password:'fixture-old',new_password:'fixture-new',confirm_password:'fixture-new',notice_change:'fixture', $req:{post(){throw Error('forbidden credential submission')}},$message:Object.assign(()=>{}, {warning(){warnings++}}),$store:{dispatch:async x=>{assert.equal(x,'user/logout');logout++}},$router:{push(x){assert.equal(x.path,'/login');pushes++}},$route:{fullPath:'/home'},$t:x=>x};
 for(const f of [()=>c.handle_user(1,{show:true}),()=>c.handle_confirm(),()=>c.close_dialog()]){
  Object.assign(c,{show_dialog:true,old_password:'a',new_password:'b',confirm_password:'b',notice_change:'secret'});
  f();assert.equal(c.show_dialog,false);for(const k of ['old_password','new_password','confirm_password','notice_change'])assert.equal(c[k],'');
 }
 assert.equal(warnings,2);
 c.handle_user(2,{show:true});await Promise.resolve();assert.equal(logout,1);assert.equal(pushes,1);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",script,new],check=True,timeout=5)
 @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_REFERENCE"),"exact vendor reference required")
 def test_original_vendor_password_form_replaced(self):
  ref=Path(os.environ["VECI_TEST_OEM_REFERENCE"])
  self.assertEqual(hashlib.sha256(ref.read_bytes()).hexdigest(),"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  stock=subprocess.check_output(["unsquashfs","-cat","-offset","1184772",str(ref),"www/assets/js/app.d4300432.js"]).decode()
  for old,new in REPLACEMENTS:
   self.assertEqual(stock.count(old),1)
   stock=stock.replace(old,new)
  self.assertNotIn("op=change_password",stock)
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/"app.js";p.write_text(stock)
   subprocess.run(["node","--check",str(p)],check=True,capture_output=True,timeout=8)
