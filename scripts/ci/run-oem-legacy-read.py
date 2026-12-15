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
IDS=["test_oem_legacy_read_exact.LegacyReadExact.test_"+n for n in ("pptp_l2tp_profile_and_status","n2n_inventory_and_mptcp_capability","all_eight_authentication_boundaries")]
IDS+=["test_oem_legacy_read_view.LegacyReadView.test_source_view","test_oem_legacy_read_view.LegacyReadView.test_exact_staged_view"]
def main():
    p=argparse.ArgumentParser();p.add_argument("--vendor",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(mode=0o700)
    source=snapshot(ROOT);proof=json.loads((ROOT/PROOF).read_text())
    assert assemble(ROOT/MODULES)==(ROOT/STAGER).read_bytes()
    assert proof["source_stage_sha256"]!=sha(ROOT/STAGER)
    assert Path(os.environ["VECI_LIBUBOX_PREFIX"],"bin/jshn").is_file()
    with tempfile.TemporaryDirectory() as td:
        pkg=Path(td)/"package"
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",VECI_TEST_OEM_STAGED=str(pkg),VECI_TEST_OEM_REFERENCE=str(a.vendor))
        rc,raw=bounded_test([sys.executable,str(ROOT/STAGER),str(a.vendor),str(pkg)],ROOT,env,seconds=120,native=True)
        (a.out/"stage.txt").write_text(raw)
        if rc!=0:raise SystemExit(rc if rc>0 else 2)
        actual=capture(pkg,a.vendor,ROOT)
        assert set(actual["files"])==set(proof["files"]) and len(actual["files"])==109
        assert {n for n,h in proof["files"].items() if actual["files"][n]!=h}=={"files/www/oem-tools/tools.js","files/www/oem-tools/index.html"}
        assert actual["manifest_sha256"]==proof["manifest_sha256"]
        candidate=a.out/"candidate-exact-stage.json";candidate.write_text(json.dumps(actual,indent=2)+"\n")
        env["VECI_TEST_OEM_STAGE_PROOF"]=str(candidate)
        rc,raw=bounded_test([sys.executable,"-m","unittest","-v",*IDS],ROOT,env,seconds=100,native=True)
        log=a.out/"tests.txt";log.write_text(raw);print(raw)
        passed=rc==0 and parse_log(raw)==IDS and all(x in raw.splitlines() for x in ("EXACT_LEGACY_TUNNEL_READS=6/6; NO_CREDENTIAL_READ=PASS; STALE_COUNTERS_CLEARED=PASS","EXACT_N2N_MPTCP_READS=2/2; NO_TUNNEL_OR_AGGREGATION_CLAIM=PASS","EXACT_LEGACY_READ_AUTH=8/8; NATIVE_JSON=PASS; NO_LIVE_ROUTER=YES"))
        passed=passed and raw.count("LEGACY_OBSERVATION_VIEW=PASS; STALE_SESSION_REJECTED=PASS; GET_ONLY=PASS")==2
        assert snapshot(ROOT)==source and capture(pkg,a.vendor,ROOT)==actual
        report={"schema":"oem-component-ci.v1","component":"legacy-read","source":source,"stage":actual,"ids":IDS,"log_sha256":sha(log),"exit_code":rc,"passed":passed,"flash_allowed":False,"hardware_uat":"not_run"}
        (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        if not passed:raise SystemExit(2)
if __name__=="__main__":main()
