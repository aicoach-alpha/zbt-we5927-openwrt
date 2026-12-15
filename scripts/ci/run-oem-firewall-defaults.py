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
IDS=["test_oem_firewall_defaults_exact.FirewallDefaultsExact.test_defaults_and_offload_through_exact_gateway","test_oem_firewall_defaults_exact.FirewallDefaultsExact.test_firewall_default_gateway_denials","test_oem_firewall_defaults_view.FirewallDefaultsView.test_both_native_views_and_fail_closed","test_oem_firewall_defaults_view.FirewallDefaultsView.test_exact_staged_firewall_components"]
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
        passed=rc==0 and parse_log(raw)==IDS and all(x in raw.splitlines() for x in ("EXACT_FIREWALL_DEFAULTS=4/4; NATIVE_UCI_ROLLBACK=PASS; WAN_POLICY_PRESERVED=PASS; RUNTIME_NOT_VERIFIED","EXACT_FIREWALL_DEFAULTS_AUTH=PASS; NO_LIVE_ROUTER=YES"))
        assert snapshot(ROOT)==source and capture(pkg,a.vendor,ROOT)==actual
        report={"schema":"oem-component-ci.v1","component":"firewall-defaults","source":source,"stage":actual,"ids":IDS,"log_sha256":sha(log),"exit_code":rc,"passed":passed,"flash_allowed":False,"hardware_uat":"not_run"}
        (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        if not passed:raise SystemExit(2)
if __name__=="__main__":main()
