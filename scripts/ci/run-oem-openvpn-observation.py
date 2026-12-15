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
IDS=[
 "test_oem_openvpn_observation_exact.OpenVPNObservationExact.test_authenticated_native_process_observation",
 "test_oem_openvpn_observation_exact.OpenVPNObservationExact.test_actual_staged_openvpn_view",
 "test_oem_optional_view.OptionalView.test_native_contract_and_no_legacy_write",
 "test_oem_optional_view.OptionalView.test_staged_optional_views_and_native_targets",
]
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
        assert set(actual["files"])==set(proof["files"])
        assert {n for n,h in proof["files"].items() if actual["files"][n]!=h}=={ "files/www/assets/js/"+x for x in ("chunk-2d20f743.9c6cf458.js","chunk-2d224d12.c4bda38e.js","chunk-2d225296.9ea3b9f6.js") }
        assert actual["manifest_sha256"]==proof["manifest_sha256"]
        candidate=a.out/"candidate-exact-stage.json";candidate.write_text(json.dumps(actual,indent=2)+"\n")
        env["VECI_TEST_OEM_STAGE_PROOF"]=str(candidate)
        rc,raw=bounded_test([sys.executable,"-m","unittest","-v",*IDS],ROOT,env,seconds=100,native=True)
        log=a.out/"tests.txt";log.write_text(raw);print(raw)
        passed=rc==0 and parse_log(raw)==IDS and "EXACT_OPENVPN_PROCESS=PASS" in raw and "NO_TUNNEL_CLAIM=PASS" in raw
        assert snapshot(ROOT)==source and capture(pkg,a.vendor,ROOT)==actual
        report={"schema":"oem-component-ci.v1","component":"openvpn-observation","source":source,"stage":actual,"ids":IDS,"log_sha256":sha(log),"exit_code":rc,"passed":passed,"flash_allowed":False,"hardware_uat":"not_run"}
        (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        if not passed:raise SystemExit(2)
if __name__=="__main__":main()
