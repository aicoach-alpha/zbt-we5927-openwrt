"""Exact isolated staging and maintenance tests; no source/release promotion."""
import argparse,json,os,sys,tempfile
from pathlib import Path
from adapter_development import bounded_test
from development_checkpoints import snapshot,sha
from exact_stage_receipt import capture,PROOF
from passive_stage_replay import parse_log
from stage_modules import assemble,MODULES,STAGER
from scoped_renewal import plan
ROOT=Path(__file__).resolve().parents[2]
SHARED="files/usr/libexec/oem-updated/shared-verify"
SOURCE="rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-verify"
SCOPES=("dashboard-current","ntp","optional")
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--vendor",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--lane",choices=("stage","native","exact-retry"),required=True)
    a=p.parse_args();a.out.mkdir(mode=0o700)
    source=snapshot(ROOT)
    baseline=json.loads((ROOT/"docs/oem-source-acceptance/maintenance-interlocks-20261216/baseline-stage.json").read_text())
    assert assemble(ROOT/MODULES)==(ROOT/STAGER).read_bytes()
    assert Path(os.environ["VECI_LIBUBOX_PREFIX"],"bin/jshn").is_file()
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
    batches={}
    if a.lane=="stage":
        batches["interlock"]=[
            "test_oem_manual_reboot.ManualReboot.test_confirm_stale_and_duplicate",
            "test_oem_manual_reboot.ManualReboot.test_maintenance_lock_and_uncertain_result",
            "test_oem_manual_reboot.ManualReboot.test_factory_reset_readiness_never_authorizes_reset",
            "test_oem_manual_reboot.ManualReboot.test_reset_readiness_rejects_ambiguous_or_wrong_erase_layout",
            "test_veci_upgrade_receipt.UpgradeReceipt.test_manual_and_release_identity",
            "test_veci_update_policy.PolicyTest.test_saved_policy_controls_both_apply_paths",
            "test_oem_signed_upload.OemUpload.test_positive_verify_only_and_denials",
            "test_oem_module_status.ModuleStatus.test_smb_legacy_editor_and_firmware_apply_locked",
            "test_oem_maintenance_staged.MaintenanceStage.test_exact_staged_maintenance_contracts"]
    elif a.lane=="exact-retry":
        batches["exact-retry"]=["test_oem_dashboard_log_current.DashboardCurrent.test_exact_dashboard_read_and_failure",
                                "test_oem_ntp_view.NtpView.test_exact_staged_component",
                                "test_oem_maintenance_upload_boundary.MaintenanceUploadBoundary.test_exact_staged_verify_boundary"]
    else:
        planned=plan(ROOT,SCOPES)
        for name,scope in planned.items():
            assert scope["status"]=="pending",scope
            for i,batch in enumerate(scope["batches"].values()):
                batches[name+"-"+str(i)]=batch["ids"]
    with tempfile.TemporaryDirectory() as td:
        pkg=Path(td)/"package"
        env.update(VECI_TEST_OEM_STAGED=str(pkg),VECI_TEST_OEM_REFERENCE=str(a.vendor))
        rc,raw=bounded_test([sys.executable,str(ROOT/STAGER),str(a.vendor),str(pkg)],ROOT,env,seconds=120,native=True)
        (a.out/"stage.txt").write_text(raw)
        if rc:raise SystemExit(2)
        actual=capture(pkg,a.vendor,ROOT)
        assert set(actual["files"])==set(baseline["files"])
        delta={n for n in actual["files"] if actual["files"][n]!=baseline["files"][n]}
        assert delta=={SHARED},delta
        assert actual["files"][SHARED]==sha(ROOT/SOURCE)
        assert actual==json.loads((ROOT/PROOF).read_text())
        assert actual["manifest_sha256"]==baseline["manifest_sha256"]
        assert actual["source_stage_sha256"]==baseline["source_stage_sha256"]
        (a.out/"exact-stage-proposal.json").write_text(json.dumps(actual,indent=2)+"\n")
        result={}
        for name,ids in batches.items():
            rc,raw=bounded_test([sys.executable,"-m","unittest","-v",*ids],ROOT,env,seconds=180,native=True)
            log=a.out/(name+".txt");log.write_text(raw);print(raw,flush=True)
            try:passed=rc==0 and parse_log(raw)==ids
            except ValueError:passed=False
            result[name]={"ids":ids,"exit_code":rc,"log_sha256":sha(log),"passed":passed}
        assert snapshot(ROOT)==source and capture(pkg,a.vendor,ROOT)==actual
        report={"schema":"oem-maintenance-interlock-review.v1","source":source,"stage":actual,
                "stage_delta":sorted(delta),"lane":a.lane,"batches":result,
                "passed":all(v["passed"] for v in result.values()),"acceptance_modified":False,
                "hardware_uat":"not_run","flash_allowed":False}
        (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        if not report["passed"]:raise SystemExit(2)
if __name__=="__main__":main()
