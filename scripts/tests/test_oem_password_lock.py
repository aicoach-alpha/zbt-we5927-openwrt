"""Exercise the native password dialog with exact source and optional vendor image."""
import os,hashlib,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"rebuild/oem-updated"))
from stage_variant import REPLACEMENTS
class PasswordLock(unittest.TestCase):
 def test_native_dialog(self):
  _,methods=next((a,b) for a,b in REPLACEMENTS if a.startswith("handle_user:function"))
  script=r"""
const assert=require('assert').strict,vm=require('vm');
const sid='1'.repeat(32);
async function test(kind){
 let calls=0,resets=0,logins=0,promote=0,warnings=0,resolve;
 const context={location:{protocol:'https:'},TextEncoder,AbortController,setTimeout,clearTimeout,
   fetch:async(path,q)=>{
    calls++;
    assert.equal(path,'/ubus');assert.equal(q.redirect,'error');assert.equal(q.credentials,'omit');
    assert.equal(q.method,'POST');assert.equal(q.cache,'no-store');assert.equal(q.mode,'same-origin');
    assert.deepEqual(JSON.parse(q.body).params,[sid,'rpc-sys','password_set',{user:'root',current:'old-fixture',password:'new password 123'}]);
    await new Promise(r=>resolve=r);
    if(kind==='network')throw Error('fixture transport error');
    return {ok:true,json:async()=>({jsonrpc:'2.0',id:1,result:[kind==='denied'?6:0]})};
   }};
 const m=vm.runInNewContext('({'+process.argv[1]+'})',context);
 const c={...m,$store:{getters:{token:sid},dispatch:async cmd=>{assert.equal(cmd,'user/resetToken');resets++}},
   $router:{replace:async where=>{assert.equal(where.path,'/login');logins++}},$message:{success(){promote++},warning(){warnings++}},$t:x=>x};
 if(kind==='insecure')context.location.protocol='http:';
 if(kind==='anonymous')c.$store.getters.token='0'.repeat(32);
 c.handle_user(1,{show:true});
 if(kind==='insecure'||kind==='anonymous'){assert.equal(c.show_dialog,false);assert.equal(warnings,1);assert.equal(calls,0);return;}
 Object.assign(c,{old_password:'old-fixture',new_password:'new password 123',confirm_password:'new password 123'});
 if(kind==='mismatch')c.confirm_password='xxxx';
 if(kind==='control')c.new_password=c.confirm_password='abcdefghijkl\n';
 const task=c.handle_confirm();
 if(kind==='mismatch'||kind==='control'){await task;assert.equal(calls,0);assert.ok(c.notice_change);return;}
 assert.equal(calls,1);assert.equal(c.old_password,'');assert.equal(c.new_password,'');assert.equal(c.confirm_password,'');
 await c.handle_confirm();assert.equal(calls,1);
 if(kind==='stale')c.$store.getters.token='2'.repeat(32);
 resolve();await task;assert.equal(c._rotatingPassword,false);
 if(kind==='denied'||kind==='stale'){assert.equal(promote+resets+logins,0);if(kind==='denied')assert.ok(c.notice_change);return;}
 assert.equal(resets,1);assert.equal(logins,1);assert.equal(promote,kind==='success'?1:0);assert.equal(warnings,kind==='network'?1:0);
}
test(process.argv[2]).catch(err=>{console.error(err);process.exit(1)});
"""
  for case in ('success','network','stale','denied','mismatch','control','anonymous','insecure'):
   with self.subTest(case=case):
    subprocess.run(["node","-e",script,methods,case],check=True,timeout=5)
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
