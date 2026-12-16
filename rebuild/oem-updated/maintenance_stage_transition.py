"""Exact one-file interlock transition; retain disjoint component evidence only.

This is not maintenance, signature, physical or release acceptance. All
historical component validators still check their own source/log/CI pins.
"""
import json
from pathlib import Path
from exact_stage_receipt import PROOF,sha,REFERENCE,valid
from passive_stage_replay import parse_log
DIR="docs/oem-source-acceptance/maintenance-interlocks-20261216/"
OLD_SHA="64d708f24069293ac4a31c0060dac61e0edf980204a36ad58231798c178e95cd"
NEW_SHA="9f91e9c92bdcce100d230a04335812246c98b9c945524fa4908c310089e5cc24"
ASSET="files/usr/libexec/oem-updated/shared-verify"
SOURCE="rebuild/veci-v2/packages/veci-v2-ui/files/www/cgi-bin/veci2-verify"
PINS={
 "baseline-stage.json":OLD_SHA,
 "retry-ci.json":"921cdcb13effd24a249c38aa0e2ef658a54642c3968b5bedf11d783a4077bb77",
 "retry-report.json":"a350080dc66941cfed6e67ac23bfb1f5ac14f948e315389a94a9556029e8890f",
 "retry-exact-retry.txt":"e113a92c6b81aa4b0249c5a878dc08df839edeb5694167b757d3693245a728e0",
 "stage-report.json":"b405079194f922e7315f4561b12b3898af419ec1e66c323fcae532540cfbfc7f",
 "stage-interlock.txt":"c0bd495c25b515c543d15f33eb96fbe8f179f73fbddef8a2f13881dece4d1f12",
}
def predecessor(root,proof):
    try:
        from client_inventory_review import safe_file
        root=Path(root)
        if sha(safe_file(root,PROOF))!=NEW_SHA or json.loads(safe_file(root,PROOF).read_text())!=proof:return None
        if any(sha(safe_file(root,DIR+n))!=h for n,h in PINS.items()):return None
        def read(n):return json.loads(safe_file(root,DIR+n).read_text())
        old=read("baseline-stage.json");report=read("retry-report.json");ci=read("retry-ci.json")
        stage=read("stage-report.json")
        if not valid(proof,sha(safe_file(root,"rebuild/oem-updated/stage_variant.py")),REFERENCE,{ASSET}):return None
        if set(old["files"])!=set(proof["files"]) or len(proof["files"])!=109:return None
        if {k:v for k,v in old.items() if k!="files"}!={k:v for k,v in proof.items() if k!="files"}:return None
        if {n for n,h in old["files"].items() if proof["files"][n]!=h}!={ASSET}:return None
        if proof["files"][ASSET]!=sha(safe_file(root,SOURCE)):return None
        if report["stage"]!=proof or stage["stage"]!=proof or report["stage_delta"]!=[ASSET] or stage["stage_delta"]!=[ASSET]:return None
        for r,log,key,count in ((report,"retry-exact-retry.txt","exact-retry",3),(stage,"stage-interlock.txt","interlock",9)):
            if r["passed"] is not True or r["flash_allowed"] is not False or r["acceptance_modified"] is not False or r["hardware_uat"]!="not_run":return None
            batch=r["batches"][key]
            if batch["exit_code"]!=0 or batch["passed"] is not True or batch["log_sha256"]!=PINS[log] or len(batch["ids"])!=count or parse_log(safe_file(root,DIR+log).read_text())!=batch["ids"]:return None
        if ci["headSha"]!=report["source"]["commit"] or ci["conclusion"]!="success" or ci["status"]!="completed":return None
        if not any(j["name"]=="maintenance (exact-retry)" and j["conclusion"]=="success" and any(s["name"]=="Verify exact maintenance stage and affected provider scopes" and s["conclusion"]=="success" for s in j["steps"]) for j in ci["jobs"]):return None
        return old
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return None
