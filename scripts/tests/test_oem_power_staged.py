"""Exact staged configured-power UI and isolated adapter tests, never live RF."""
import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import test_oem_power_view as view
import test_oem_wifi_writes as writes
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'rebuild/oem-updated'
@unittest.skipUnless(os.environ.get('VECI_TEST_OEM_STAGED'),'exact staged package required')
class PowerStage(unittest.TestCase):
 def test_staged_power_and_native_receipt(self):
  p=Path(os.environ['VECI_TEST_OEM_STAGED'])
  proof=json.loads((ROOT/'docs/oem-source-acceptance/combined-20261209/exact-stage.json').read_text())
  sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
  self.assertIs(proof['flash_allowed'],False)
  self.assertEqual(sha(p/'development-manifest.json'),proof['manifest_sha256'])
  self.assertEqual(sha(BASE/'stage_variant.py'),proof['source_stage_sha256'])
  name='chunk-2d0de517.2890033a.js';asset=p/'files/www/assets/js'/name
  self.assertEqual(sha(asset),proof['files']['files/www/assets/js/'+name])
  for n in ('read-only-adapter','write-adapter'):
   self.assertEqual((p/'files/usr/libexec/oem-updated'/n).read_bytes(),(BASE/'backend'/(n+'.sh')).read_bytes())
  self.assertEqual((p/'files/www/cgi-bin/webapi').read_bytes(),(BASE/'backend/webapi').read_bytes())
  source=(BASE/'frontend/power-view.js').read_text().strip().replace('/webapi?','/cgi-bin/webapi?')
  self.assertEqual(asset.read_text().count('var a='+source+',s=a.render,l=[]'),1)
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'power.js';f.write_text(source)
   with patch.object(view,'P',f):view.PowerView('test_configured_power_cap_confirmation_and_stale_response').test_configured_power_cap_confirmation_and_stale_response()
  r=json.loads((ROOT/'rebuild/veci-v2/contracts/owner-final-source-evidence.json').read_text())['modules']['wifi_ap_2g']
  self.assertEqual(r['status'],'pass');self.assertEqual(r['receipt']['exit_code'],0)
  for f,h in r['source_sha256'].items():self.assertEqual(sha(ROOT/f),h,f)
  self.assertEqual(sha(ROOT/r['receipt']['log_file']),r['receipt']['log_sha256'])
  from stage_inventory_digest import package_digest
  print("STAGED_MANIFEST_SHA256=" + hashlib.sha256((p/"development-manifest.json").read_bytes()).hexdigest())
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
  print('EXACT_POWER_COMPONENT=PASS; NATIVE_RECEIPT_REUSED=PASS; BROWSER_UAT=NOT_RUN')
 def test_power_adapter_confirmation_and_receipt(self):
  self.assertTrue(Path(writes.PREFIX,'bin/jshn').is_file())
  f=writes.WifiWrites('test_wifi_mutation_response_and_acl');f.setUp()
  try:
   body=dict(dbm='15',expected='auto',confirmation='SAVE_TXPOWER_NEXT_BOOT')
   r=f.call('set_wifi_power',body);self.assertEqual(r['code'],'1');self.assertEqual(r['apply_state'],'pending_manual_activation')
   self.assertEqual(f.call('set_wifi_power',body,MISMATCH='1')['code'],'-4')
   self.assertEqual(f.call('set_wifi_power',body,DENY='1')['code'],'-4')
   self.assertEqual(f.call('set_wifi_power',body|{'confirmation':'wrong'})['code'],'-4')
   self.assertEqual((f.d/'calls').read_text().splitlines(),['setPower','setPower'])
  finally:f.doCleanups()
