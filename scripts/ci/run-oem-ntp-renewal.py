"""Renew only the four historical NTP batches on the exact current stage."""
import argparse,json,os,sys,tempfile
from pathlib import Path
from adapter_development import bounded_test
from development_checkpoints import snapshot,sha
from exact_stage_receipt import PROOF, capture
from passive_stage_replay import parse_log
from stage_modules import assemble,MODULES,STAGER
ROOT=Path(__file__).resolve().parents[2]
def main():
    p=argparse.ArgumentParser();p.add_argument("--vendor",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(mode=0o700)
    source=snapshot(ROOT);proof=json.loads((ROOT/PROOF).read_text())
    receipt=json.loads((ROOT/"rebuild/oem-updated/ntp-source-review.json").read_text())
    assert assemble(ROOT/MODULES)==(ROOT/STAGER).read_bytes()
    assert proof["source_stage_sha256"]==sha(ROOT/STAGER)
    changed = {name for name, expected in receipt["source_sha256"].items()
               if sha(ROOT/name) != expected}
    if changed and changed != {PROOF, str(STAGER)}:
        raise ValueError("Unexpected change to NTP review inputs: " + ", ".join(sorted(changed)))
    with tempfile.TemporaryDirectory() as td:
        pkg=Path(td)/"package"
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",VECI_TEST_OEM_STAGED=str(pkg),VECI_TEST_OEM_REFERENCE=str(a.vendor))
        rc,raw=bounded_test([sys.executable,str(ROOT/STAGER),str(a.vendor),str(pkg)],ROOT,env,seconds=120,native=True)
        (a.out/"stage.txt").write_text(raw)
        assert rc==0 and capture(pkg,a.vendor,ROOT)==proof
        batches={}
        for rel,h in receipt["logs"].items():
            assert sha(ROOT/rel)==h
            ids=parse_log((ROOT/rel).read_text())
            for name in ids:
                path="scripts/tests/"+name.split(".")[0]+".py"
                assert receipt["source_sha256"][path]==sha(ROOT/path)
            rc,raw=bounded_test([sys.executable,"-m","unittest","-v",*ids],ROOT,env,seconds=90,native=True)
            path=a.out/Path(rel).name;path.write_text(raw);print(raw)
            assert rc==0 and parse_log(raw)==ids
            batches[rel]={"ids":ids,"exit_code":rc,"sha256":sha(path)}
        assert snapshot(ROOT)==source and capture(pkg,a.vendor,ROOT)==proof
        assert sum(len(b["ids"]) for b in batches.values())==9
        report={"schema":"oem-ntp-targeted-renewal.v1","source":source,"stage":proof,"batches":batches,"passed":True,"flash_allowed":False,"hardware_uat":"not_run"}
        (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
if __name__=="__main__":main()
