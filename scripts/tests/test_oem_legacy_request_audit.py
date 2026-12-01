import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
from frontend.legacy_request_audit import audit,RETIRED
class LegacyRequestAudit(unittest.TestCase):
 def test_literal_requests_rejected_but_method_names_not_confused(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/"page.js"
   p.write_text('set_disk:function(){return "unavailable"}')
   self.assertEqual(set(audit(d)),RETIRED)
   for op in RETIRED:
    for body in ('"/cgi-bin/webapi?op='+op+'"','{op: "'+op+'"}','{"op":"'+op+'"}'):
     p.write_text(body)
     with self.assertRaises(ValueError):audit(d)
