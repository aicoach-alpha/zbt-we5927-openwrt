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
IDS=["test_oem_policy_write_exact.PolicyWriteExact.test_"+x for x in ("owned_acl_and_schedule_crud","mac_list_and_client_preserve_other_entries","dmz_and_dnat_owned_rules","gateway_and_provider_denials")]
IDS+=["test_oem_forwarding_write_view.ForwardingWriteView.test_source_controls","test_oem_forwarding_write_view.ForwardingWriteView.test_exact_webpack_controls"]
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
        assert {n for n,h in proof["files"].items() if actual["files"][n]!=h}=={"development-manifest.json","files/www/assets/js/chunk-2d0e1dcc.1a57598e.js","files/www/assets/js/chunk-34050672.a73844bb.js"}
        # The only manifest delta is the four added CGI route rewrites.
        assert proof["manifest_sha256"]=="c1d23c533a2b90dcf6cee619247a896748031112fb09a23cfe47bac28b8184c3"
        assert actual["manifest_sha256"]=="2a399b92993ebc5976078a94b4aa7cd88bf053adaac391267e16d7cc913a1f09"
        manifest=json.loads((pkg/"development-manifest.json").read_text())
        assert manifest["transport_patch"]["cgi_routes_rewritten"]==143
        manifest["transport_patch"]["cgi_routes_rewritten"]=139
        import hashlib
        assert hashlib.sha256((json.dumps(manifest,indent=2)+"\n").encode()).hexdigest()==proof["manifest_sha256"]
        candidate=a.out/"candidate-exact-stage.json";candidate.write_text(json.dumps(actual,indent=2)+"\n")
        env["VECI_TEST_OEM_STAGE_PROOF"]=str(candidate)
        rc,raw=bounded_test([sys.executable,"-m","unittest","-v",*IDS],ROOT,env,seconds=100,native=True)
        log=a.out/"tests.txt";log.write_text(raw);print(raw)
        passed=rc==0 and parse_log(raw)==IDS and all(x in raw.splitlines() for x in ("EXACT_ACL_PARENT_WRITES=4/4; NATIVE_UCI_ROLLBACK=PASS; PACKET_ENFORCEMENT_NOT_VERIFIED","EXACT_MAC_CLIENT_WRITES=2/2; OTHER_MACS_PRESERVED=PASS; NATIVE_UCI_ROLLBACK=PASS","EXACT_DMZ_DNAT_WRITES=2/2; FOREIGN_RULE_AND_WAN_POLICY_PRESERVED=PASS; NATIVE_UCI_ROLLBACK=PASS","EXACT_POLICY_WRITE_DENIALS=PASS; NO_LIVE_ROUTER=YES"))
        passed=passed and raw.count("FORWARDING_WRITE_VIEW=PASS; STALE_INVENTORY_DENIED=PASS; READBACK_REQUIRED=PASS; NO_PACKET_ENFORCEMENT_CLAIM")==3
        assert snapshot(ROOT)==source and capture(pkg,a.vendor,ROOT)==actual
        report={"schema":"oem-component-ci.v1","component":"policy-write","source":source,"stage":actual,"ids":IDS,"log_sha256":sha(log),"exit_code":rc,"passed":passed,"flash_allowed":False,"hardware_uat":"not_run"}
        (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        if not passed:raise SystemExit(2)
if __name__=="__main__":main()
