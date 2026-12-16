"""Re-exercise only affected component contracts on exact integrated staging."""
import argparse,importlib,json,os,sys,tempfile
from pathlib import Path
from adapter_development import bounded_test
from development_checkpoints import snapshot,sha
from exact_stage_receipt import capture,PROOF
from passive_stage_replay import parse_log
ROOT=Path(__file__).resolve().parents[2]
GROUPS={"radio":("client_inventory","wifi_regulatory","wifi_observation","uplink_read"),
        "policy":("policy_read","policy_write","wifi_write"),
        "legacy":("openvpn_observation","legacy_read","legacy_write"),
        "password":("password",)}
PASSWORD_IDS=["test_oem_password_lock.PasswordLock.test_native_dialog","test_oem_password_lock.PasswordLock.test_original_vendor_password_form_replaced","test_oem_password_integrated_stage.PasswordIntegratedStage.test_exact_app_and_additive_reset_acl"]
def main():
    p=argparse.ArgumentParser();p.add_argument("--vendor",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--lane",choices=GROUPS,required=True);a=p.parse_args()
    a.out.mkdir(mode=0o700);source=snapshot(ROOT);proof=json.loads((ROOT/PROOF).read_text());results={}
    with tempfile.TemporaryDirectory() as td:
        pkg=Path(td)/"package"
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",VECI_TEST_OEM_STAGED=str(pkg),VECI_TEST_OEM_REFERENCE=str(a.vendor))
        rc,raw=bounded_test([sys.executable,str(ROOT/"rebuild/oem-updated/stage_variant.py"),str(a.vendor),str(pkg)],ROOT,env,seconds=120,native=True)
        (a.out/"stage.txt").write_text(raw)
        if rc:raise SystemExit(2)
        assert capture(pkg,a.vendor,ROOT)==proof
        # Every native component must use the exact freshly checked stage.
        env["VECI_TEST_OEM_STAGE_PROOF"]=str(ROOT/PROOF)
        assert Path(env["VECI_LIBUBOX_PREFIX"],"bin/jshn").is_file()
        assert Path(env["VECI_HOST_UCI"]).is_file()
        for name in GROUPS[a.lane]:
            ids=PASSWORD_IDS if name=="password" else importlib.import_module(name+"_review").IDS
            rc,raw=bounded_test([sys.executable,"-m","unittest","-v",*ids],ROOT,env,seconds=120,native=True)
            log=a.out/(name+".txt");log.write_text(raw);print(raw)
            try:passed=rc==0 and parse_log(raw)==ids
            except ValueError:passed=False
            results[name]={"ids":ids,"exit_code":rc,"passed":passed,"log_sha256":sha(log)}
        assert snapshot(ROOT)==source and capture(pkg,a.vendor,ROOT)==proof
        report={"schema":"oem-integrated-component-source.v1","source":source,"stage":proof,"lane":a.lane,"components":results,"flash_allowed":False,"hardware_uat":"not_run"}
        (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
        if not all(x["passed"] for x in results.values()):raise SystemExit(2)
if __name__=="__main__":main()
