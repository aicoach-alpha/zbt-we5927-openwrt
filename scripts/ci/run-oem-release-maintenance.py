"""Independent exact release-maintenance staging and mocked execution proof."""
import argparse,json,os,sys,tempfile
from pathlib import Path
from adapter_development import bounded_test
from development_checkpoints import snapshot,sha
from exact_stage_receipt import capture,PROOF
from passive_stage_replay import parse_log
from stage_modules import assemble,MODULES,STAGER
ROOT=Path(__file__).resolve().parents[2]
IDS=[
 "test_oem_release_maintenance.ReleaseMaintenance.test_development_never_mints_ticket_or_resets",
 "test_oem_release_maintenance.ReleaseMaintenance.test_exact_manual_and_ota_release_binding",
 "test_oem_release_maintenance.ReleaseMaintenance.test_reset_denials_and_exact_execution",
 "test_oem_release_maintenance.ReleaseMaintenance.test_reset_failure_never_reboots_or_retries",
 "test_oem_release_maintenance.ReleaseMaintenance.test_upgrade_policy_and_bad_rom_metadata",
 "test_oem_release_maintenance_ui.ReleaseMaintenanceUI.test_ui_confirmation_session_and_receipts",
 "test_oem_release_maintenance_ui.ReleaseMaintenanceUI.test_staged_execution_entrypoints_and_no_approval_files",
 "test_oem_signed_upload.OemUpload.test_positive_verify_only_and_denials",
 "test_veci_upgrade_receipt.UpgradeReceipt.test_manual_and_release_identity",
 "test_oem_module_status.ModuleStatus.test_smb_legacy_editor_and_firmware_apply_locked",
]
def main():
 p=argparse.ArgumentParser();p.add_argument("--vendor",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 a.out.mkdir(mode=0o700)
 source=snapshot(ROOT);before=json.loads((ROOT/PROOF).read_text())
 assert assemble(ROOT/MODULES)==(ROOT/STAGER).read_bytes()
 with tempfile.TemporaryDirectory() as tmp:
  pkg=Path(tmp)/"package"
  env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",VECI_TEST_OEM_STAGED=str(pkg),VECI_TEST_OEM_REFERENCE=str(a.vendor))
  rc,raw=bounded_test([sys.executable,str(ROOT/STAGER),str(a.vendor),str(pkg)],ROOT,env,seconds=120,native=True)
  (a.out/"stage.txt").write_text(raw)
  if rc:raise SystemExit(2)
  actual=capture(pkg,a.vendor,ROOT)
  # Once maintenance ships in the source stage, require exact reproduction
  # before checking the original, independently pinned integration delta.
  if "files/www/cgi-bin/oem-maintenance" in before["files"]:
   if actual != before:
    raise ValueError("restaged maintenance package differs from the reviewed stage")
   historical = ROOT / "docs/oem-source-acceptance/release-maintenance-20261216/integrated-20261216/prior-exact-stage.json"
   if sha(historical) != "9f91e9c92bdcce100d230a04335812246c98b9c945524fa4908c310089e5cc24":
    raise ValueError("prior maintenance stage digest mismatch")
   before = json.loads(historical.read_bytes())
  added=set(actual["files"])-set(before["files"]);removed=set(before["files"])-set(actual["files"])
  changed={n for n in actual["files"].keys()&before["files"].keys() if actual["files"][n]!=before["files"][n]}
  assert added=={"files/www/cgi-bin/oem-maintenance","files/www/oem-tools/release-maintenance.js"} and not removed,(added,removed)
  allowed_changes={"development-manifest.json","files/www/oem-tools/index.html","files/www/oem-tools/tools.js","files/usr/share/rpcd/acl.d/oem-updated.json","files/usr/libexec/oem-updated/shared-verify"}
  # Later UI and package changes were reviewed against this exact inventory.
  proof_digest=sha(ROOT/PROOF)
  dashboard_stage="2627e5d655615058987ca3756ed90100d4cdd18cd6a3571a8fcebd251699136a"
  if proof_digest==dashboard_stage:
   allowed_changes.add("files/www/assets/js/home.5db31f8c.js")
  if proof_digest in ("d75e28ffaa5d4d0c89f65628e637a276621df2c68fc157b66d78cbd2ecfaeb5d",dashboard_stage):
   allowed_changes.update({
    'Makefile',
    'files/www/assets/js/chunk-2d0ac0aa.35b5718e.js',
    'files/www/assets/js/chunk-2d213e6a.55213edf.js',
    'files/www/assets/js/chunk-2d22c110.8a7728fb.js',
    'files/www/assets/js/chunk-4f3e33ae.e79f6535.js',
    'files/www/assets/js/chunk-cf453918.561907ef.js',
    'files/www/oem-tools/guest-check.js',
   })
  assert changed<=allowed_changes,changed
  assert {"files/www/oem-tools/index.html","files/www/oem-tools/tools.js","files/usr/share/rpcd/acl.d/oem-updated.json","files/usr/libexec/oem-updated/shared-verify"}<=changed
  assert actual["files"]["files/www/cgi-bin/oem-maintenance"]==sha(ROOT/"rebuild/oem-updated/backend/release-maintenance.sh")
  assert actual["files"]["files/www/oem-tools/release-maintenance.js"]==sha(ROOT/"rebuild/oem-updated/frontend/release-maintenance.js")
  assert not any("oem-maintenance-" in x and x.endswith("-approved") for x in actual["files"])
  (a.out/"exact-stage-proposal.json").write_text(json.dumps(actual,indent=2)+"\n")
  rc,raw=bounded_test([sys.executable,"-m","unittest","-v",*IDS],ROOT,env,seconds=180,native=True)
  log=a.out/"tests.txt";log.write_text(raw);print(raw)
  try:passed=rc==0 and parse_log(raw)==IDS
  except ValueError:passed=False
  assert snapshot(ROOT)==source and capture(pkg,a.vendor,ROOT)==actual
  report={"schema":"oem-release-maintenance-source-test.v1","source":source,"stage":actual,"added":sorted(added),"changed":sorted(changed),"ids":IDS,"exit_code":rc,"log_sha256":sha(log),"passed":passed,"release_approval_files_present":False,"hardware_uat":"not_run","flash_allowed":False}
  (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
  if not passed:raise SystemExit(2)
if __name__=="__main__":main()
