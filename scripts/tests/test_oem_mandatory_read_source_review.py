"""Verify exact staged LAN, DHCP and scheduler read contracts, no browser UAT."""
import hashlib,json,os,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"rebuild/oem-updated"
@unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"exact staged package required")
class MandatoryReadReview(unittest.TestCase):
 def test_exact_staged_reads_and_reused_native_evidence(self):
  p=Path(os.environ["VECI_TEST_OEM_STAGED"])
  m=json.loads((p/"development-manifest.json").read_text())
  self.assertEqual(m["reference_sha256"],"80529b8e9c31d686eb7f63a1517d6dbcf781f26cb4aceb7b8b1ff27c2d51d1f9")
  self.assertIs(m["flash_allowed"],False)
  self.assertEqual((p/"files/usr/libexec/oem-updated/read-only-adapter").read_bytes(),(BASE/"backend/read-only-adapter.sh").read_bytes())
  self.assertEqual((p/"files/www/cgi-bin/webapi").read_bytes(),(BASE/"backend/webapi").read_bytes())
  a=p/"files/www/assets/js"
  lan=(a/"chunk-2d22c110.8a7728fb.js").read_text()
  self.assertIn((BASE/"frontend/lan-read-method.js").read_text().strip().replace("/webapi?","/cgi-bin/webapi?"),lan)
  self.assertIn('t._lanRevision=a.revision;',lan)
  dhcp=(a/"chunk-003dfc75.536cfc93.js").read_text()
  self.assertIn('get("/cgi-bin/webapi?op=get_dhcp_config")',dhcp)
  self.assertIn('t._dhcpRevision=e.revision;t.prefix=e.data.dhcp_head',dhcp)
  self.assertIn('["dhcp_enabled","dhcp_start","dhcp_end"]',dhcp)
  self.assertIn('Unsupported lease format',dhcp)
  sched=(a/"chunk-2d228ff9.2e04f036.js").read_text()
  self.assertIn((BASE/"frontend/schedule-view.js").read_text().strip().replace('/webapi?','/cgi-bin/webapi?'),sched)
  evidence=json.loads((ROOT/"rebuild/veci-v2/contracts/owner-final-source-evidence.json").read_text())["modules"]
  for scope in ("interface_wan_lan","dhcp_dns_static_leases","system_cron_scheduler"):
   r=evidence[scope];self.assertEqual(r["status"],"pass");self.assertEqual(r["receipt"]["exit_code"],0)
   self.assertEqual(r["receipt"]["hardware_uat"],"not_run")
   for f,h in r["source_sha256"].items():self.assertEqual(hashlib.sha256((ROOT/f).read_bytes()).hexdigest(),h,f)
   log=r["receipt"];self.assertEqual(hashlib.sha256((ROOT/log["log_file"]).read_bytes()).hexdigest(),log["log_sha256"])
  print("EXACT_MANDATORY_READ_COMPONENTS=3/3; NATIVE_RECEIPTS_REUSED=3/3; BROWSER_UAT=NOT_RUN")
