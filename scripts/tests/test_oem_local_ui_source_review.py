"""Exact source-only review of local language preference and retired SMB editors."""
import ast,hashlib,os,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
STAGE=ROOT/"rebuild/oem-updated/stage_variant.py"
TREE=ast.parse(STAGE.read_text())
def literal(name):
 return next(ast.literal_eval(x.value) for x in ast.walk(TREE) if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in x.targets))
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_REFERENCE"),"exact vendor reference required")
class ExactLocalUI(unittest.TestCase):
 def test_language_and_smb_original_assets(self):
  ref=Path(os.environ["VECI_TEST_OEM_REFERENCE"])
  self.assertEqual(hashlib.sha256(ref.read_bytes()).hexdigest(),"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  def asset(name):
   return subprocess.check_output(["unsquashfs","-cat","-offset","1184772",str(ref),"www/assets/js/"+name]).decode()
  with tempfile.TemporaryDirectory() as tmp:
   def syntax(name,content):
    p=Path(tmp)/name;p.write_text(content)
    subprocess.run(["node","--check",str(p)],check=True,capture_output=True,timeout=8)
   code=asset("app.d4300432.js")
   for a,b in ((literal("language_old"),literal("language_new")),(literal("lang_get"),literal("lang_local")),('localStorage.setItem("en","en")','localStorage.setItem("lang","en")')):
    self.assertEqual(code.count(a),1);code=code.replace(a,b)
   self.assertNotIn("op=language_get",code);self.assertNotIn("op=language_set",code)
   syntax("app.js",code)
   view=(ROOT/"rebuild/oem-updated/frontend/smb-view.js").read_text().strip()
   for name,digest in literal("smb_components"):
    code=asset(name)
    marker="af26:function" if "af26:function" in code else '"af26":function'
    start=code.index("var a=function()",code.index(marker));end=code.index(',l=n,o=e("2877")',start)
    old=code[start:end];self.assertEqual(hashlib.sha256(old.encode()).hexdigest(),digest)
    self.assertEqual(code.count(old),1)
    code=code.replace(old,"var n="+view+",a=n.render,i=[]")
    self.assertNotIn("op=set_samba_info",code)
    syntax(name,code)
  print("EXACT_LOCAL_UI_SOURCE=PASS; LANGUAGE=2; SMB_EDITORS=2; BROWSER_UAT=NOT_RUN")
