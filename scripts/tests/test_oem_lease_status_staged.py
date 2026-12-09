"""Verify actual staged lease status labels and LAN revision methods."""
import hashlib,json,os,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'rebuild/oem-updated'
@unittest.skipUnless(os.environ.get('VECI_TEST_OEM_STAGED'),'exact staged package required')
class LeaseStatusStage(unittest.TestCase):
 def test_observation_label_and_read_guard(self):
  p=Path(os.environ['VECI_TEST_OEM_STAGED'])
  r=json.loads((ROOT/'docs/oem-source-acceptance/combined-20261209/exact-stage.json').read_text())
  sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
  self.assertEqual(sha(p/'development-manifest.json'),r['manifest_sha256'])
  self.assertEqual(sha(BASE/'stage_variant.py'),r['source_stage_sha256'])
  self.assertIs(r['flash_allowed'],False)
  self.assertEqual((p/'files/usr/libexec/oem-updated/read-only-adapter').read_bytes(),(BASE/'backend/read-only-adapter.sh').read_bytes())
  for src,asset in [('dhcp-lease-method.js','chunk-003dfc75.536cfc93.js'),('lan-read-method.js','chunk-2d22c110.8a7728fb.js')]:
   f=p/'files/www/assets/js'/asset
   self.assertEqual(sha(f),r['files']['files/www/assets/js/'+asset])
   self.assertIn((BASE/'frontend'/src).read_text().strip().replace('/webapi?','/cgi-bin/webapi?'),f.read_text())
  text=(p/'files/www/assets/js/chunk-003dfc75.536cfc93.js').read_text()
  self.assertIn('dhcp_allocation:[],leaseState:"unavailable"',text)
  self.assertIn('loading:"Refreshing",observed:"Observed leases",empty:"No active leases",unavailable:"Lease data unavailable"',text)
  print('EXACT_LEASE_STATUS_AND_LAN_GUARD=PASS; BROWSER_UAT=NOT_RUN')
