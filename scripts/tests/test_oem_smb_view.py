import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/oem-updated/frontend/smb-view.js"
class SMBView(unittest.TestCase):
 def test_view_is_inventory_navigation_only(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'));
assert.deepEqual(Object.keys(c),['render']);
const v=JSON.stringify(c.render((...args)=>args));
assert(v.includes('/oem-tools/#smb-refresh'));
assert(v.includes('tidak didukung'));
assert(!v.includes('input')&&!v.includes('form"')&&!v.includes('webapi'));
"""
  subprocess.run(["node","-e",js,str(P)],check=True,timeout=5)
