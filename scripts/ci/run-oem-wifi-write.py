"""Targeted component lane, independent of accepted baseline and renewal CI."""
import argparse,json,os,sys,tempfile
from pathlib import Path
from adapter_development import bounded_test
from development_checkpoints import snapshot,sha
from exact_stage_receipt import capture
from passive_stage_replay import parse_log
from stage_modules import assemble,MODULES,STAGER
ROOT=Path(__file__).resolve().parents[2]
PROOF="docs/oem-source-acceptance/combined-20261209/exact-stage.json"
IDS=["test_oem_wifi_write_exact.RadioWriteExact.test_primary_ap_saves_no_activation","test_oem_wifi_write_exact.RadioWriteExact.test_uplink_existing_profile_startup_only","test_oem_wifi_write_exact.GuestWriteExact.test_native_guest_startup_only"]
IDS+=["test_oem_wwan_native.WwanNative.test_native_wwan_and_sta_lifecycle","test_oem_wwan_native.WwanNative.test_reject_and_rollback","test_oem_wwan_native.WwanNative.test_oem_uplink_adapter_scope_and_acl"]
def main():
    p=argparse.ArgumentParser();p.add_argument("--vendor",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(mode=0o700)
    source=snapshot(ROOT);proof=json.loads((ROOT/PROOF).read_text())
    assert assemble(ROOT/MODULES)==(ROOT/STAGER).read_bytes()
    assert proof["source_stage_sha256"]==sha(ROOT/STAGER)
    assert Path(os.environ["VECI_LIBUBOX_PREFIX"],"bin/jshn").is_file()
    with tempfile.TemporaryDirectory() as td:
        pkg=Path(td)/"package"
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",VECI_TEST_OEM_STAGED=str(pkg),VECI_TEST_OEM_REFERENCE=str(a.vendor))
        rc,raw=bounded_test([sys.executable,str(ROOT/STAGER),str(a.vendor),str(pkg)],ROOT,env,seconds=120,native=True)
        (a.out/"stage.txt").write_text(raw)
        if rc!=0:raise SystemExit(rc if rc>0 else 2)
        actual=capture(pkg,a.vendor,ROOT)
        assert actual==proof
        env["VECI_TEST_OEM_STAGE_PROOF"]=str(ROOT/PROOF)
        rc,raw=bounded_test([sys.executable,"-m","unittest","-v",*IDS],ROOT,env,seconds=100,native=True)
        log=a.out/"tests.txt";log.write_text(raw);print(raw)
        passed=rc==0 and parse_log(raw)==IDS and all(x in raw.splitlines() for x in ("EXACT_PRIMARY_AP_WRITE=PASS; NATIVE_UCI=PASS; NO_RF_ACTIVATION","EXACT_UPLINK_STARTUP_WRITE=PASS; CREDENTIALS_PRESERVED=PASS; CONNECTION_NOT_VERIFIED","EXACT_NATIVE_GUEST_STARTUP_WRITE=PASS; NATIVE_UCI=PASS; PACKET_ISOLATION_NOT_VERIFIED"))
        assert snapshot(ROOT)==source and capture(pkg,a.vendor,ROOT)==actual
        report={"schema":"oem-component-ci.v1","component":"wifi-write","source":source,"stage":actual,"ids":IDS,"log_sha256":sha(log),"exit_code":rc,"passed":passed,"flash_allowed":False,"hardware_uat":"not_run"}
        (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        if not passed:raise SystemExit(2)
if __name__=="__main__":main()
