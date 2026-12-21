"""Exact staged watchdog and active lease frontend; no physical access."""
import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import test_oem_watchdog_view as wd
import test_oem_dhcp_lease_view as lease
ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'rebuild/oem-updated'
@unittest.skipUnless(os.environ.get('VECI_TEST_OEM_STAGED'),'exact staged package required')
class NetworkStage(unittest.TestCase):
 def test_watchdog_and_lease_contracts(self):
  p=Path(os.environ['VECI_TEST_OEM_STAGED'])
  proof=json.loads((ROOT/'docs/oem-source-acceptance/combined-20261209/exact-stage.json').read_text())
  sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
  self.assertIs(proof['flash_allowed'],False)
  self.assertEqual(sha(p/'development-manifest.json'),proof['manifest_sha256'])
  self.assertEqual(sha(BASE/'stage_variant.py'),proof['source_stage_sha256'])
  for n in ('read-only-adapter','write-adapter'):
   self.assertEqual((p/'files/usr/libexec/oem-updated'/n).read_bytes(),(BASE/'backend'/(n+'.sh')).read_bytes())
  self.assertEqual((p/'files/www/cgi-bin/webapi').read_bytes(),(BASE/'backend/webapi').read_bytes())
  with tempfile.TemporaryDirectory() as tmp:
   for mod,name,chunk,test in [(wd,'watchdog-view.js','chunk-cf453918.561907ef.js',wd.WatchdogView('test_monitor_transaction_and_stale_read')),(lease,'dhcp-lease-method.js','chunk-003dfc75.536cfc93.js',lease.LeaseView('test_stale_and_failed_poll'))]:
    asset=p/'files/www/assets/js'/chunk
    self.assertEqual(sha(asset),proof['files']['files/www/assets/js/'+chunk])
    source=(BASE/'frontend'/name).read_text().strip().replace('/webapi?','/cgi-bin/webapi?')
    self.assertEqual(asset.read_text().count(source),1)
    f=Path(tmp)/name;f.write_text(source)
    with patch.object(mod,'P',f):getattr(test,test._testMethodName)()
  from stage_inventory_digest import package_digest
  print("STAGED_MANIFEST_SHA256=" + sha(p/'development-manifest.json'))
  print("STAGED_INVENTORY_SHA256=" + package_digest(p))
  print('EXACT_WATCHDOG_LEASE_COMPONENTS=2/2; BROWSER_UAT=NOT_RUN')
