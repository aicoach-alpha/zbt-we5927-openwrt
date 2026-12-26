"""Persistent exact-candidate test batches for pending passive source reviews.

Preserves raw successful logs across interruptions, and never changes source
receipts, the candidate gate, or any release state. A human or subsequent
explicit renewal must review all source changes and pass the original gates.
"""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import sys
import tempfile
from pathlib import Path
from adapter_development import bounded_test
from development_checkpoints import snapshot, canonical, sha
from exact_stage_receipt import PROOF, REFERENCE, capture
from passive_stage_replay import ELIGIBLE, parse_log
from scoped_stage_receipt import SCOPES, Scope, valid
from strict_network_evidence import SPECS as STRICT_NETWORK, historical_ids
from maintenance_current_evidence import REAL_LOG,REAL_HASH,MOCK_ID,EXTRA as MAINT_EXTRA,TRANSITIONS as MAINT_TRANSITIONS

ROOT=Path(__file__).resolve().parents[2]
# Renewal executes fresh tests, never grants passive-replay exemptions.
# Explicit fixture-only renewal registrations, including guarded LAN/DHCP
# transactions. These are not passive-replay exemptions or release grants.
from prebuild_gate import LOCAL_UI_OPS, REVIEWED_RETIRED_OPS, local_ui_review_valid, retired_review_valid
LEGACY_ONLY={
    "local-ui":(Scope("local-ui",tuple(LOCAL_UI_OPS),()),LOCAL_UI_OPS,local_ui_review_valid),
    "retired-actions":(Scope("retired-actions",tuple(sorted(REVIEWED_RETIRED_OPS)),()),
                       {op:"SOURCE_DISABLED_REVIEWED" for op in REVIEWED_RETIRED_OPS},retired_review_valid),
}
RENEWABLE=set(ELIGIBLE) | {"optional","mandatory-read","dhcp-reservation","route-write","lte-view","optional-write","power","watchdog","smb-disable","backup-export","restore","session","ttl","survey","maintenance","board-guest","firmware-traffic","diagnostics"} | {"ntp","firewall-defaults"} | set(LEGACY_ONLY) | set(STRICT_NETWORK)
# Exact historical abbreviated output; the named test is now executed with -v.
ABBREVIATED_LOGS={
    ("diagnostics","docs/oem-source-acceptance/diagnostics-20261209/ui.txt"):("0b78c563d6a42187734b117d61cda4706498b32b6f4c2dd015f9c262adc55de2",["test_oem_diagnostics_ui_exact.DiagnosticsUiExact.test_original_six_node_cases"]),
    ("survey","docs/oem-source-acceptance/survey-review-20261203/ui.txt"):("75c45d9c5b5107fa23bd7ac70a6c32085be2ff1ee5441f4486e97722cf4e5224",["test_oem_survey_exact_stage.SurveyExactStage.test_both_stock_survey_callbacks"]),
    ("retired-actions","docs/oem-source-acceptance/retired-actions-20261201/menu-policy.txt"):(
        "a626407facf1102b512cc38f00f6e7d889aa6280a5c03d1722ac6d1c4eb08dc5",
        ["test_oem_menu_policy.MenuPolicy.test_profiles_hide_unavailable_forms_but_keep_guest_discoverable"]),
}
SUPPLEMENTAL_SOURCES={
    ("diagnostics","scripts/tests/test_oem_diagnostics_ui_exact.py"):"2c0b8c182f082a3d1a78946b780852b50fe3c93a08aacb93574b68d3ad3e1079",
    ("maintenance","scripts/tests/test_oem_maintenance_upload_boundary.py"):"0ab60fd40840ed843c9f2c23330700a1e78614634627ec9d04e669a964276f72",
    ("maintenance","scripts/tests/test_veci_upgrade_receipt.py"):"8209c5e84d45313f08c0058e2722a8eae6504cffff265b53d0e2795588ccb9e1",
    ("survey","scripts/tests/test_oem_survey_exact_stage.py"):"6deb79c12f19c58a35f404ea49f2f4a583117a9eebb02295a0e4e776e34902f6",
    ("local-ui","scripts/tests/test_oem_staged_local_language.py"):"c3f3ec9c5d46e46b6a0162081390d6aacf90fe8452d96149a35054377e1dda27",
}

BORROWED_TESTS={
    ("dhcp-reservation","scripts/tests/test_oem_route_view.py"):(
        "route-write","b998ce8476ad85e8c4f3c633094092c2bda51bbba5180c0762dffb264ad4641c"),
}
# Reviewed exact transition 27cef9e adds malformed OpenVPN observations;
# original methods are preserved. No wildcard test-source drift is accepted.
TEST_TRANSITIONS={
    # ad21d47 adds cancellation and malformed-revision assertions to the WAN guard.
    ("wan-write","scripts/tests/test_oem_wan_guard.py"):(
        "2d7313de6659b2487c066a4737b38ec0277aa7546d6a95566c3be92ac9e6cf89",
        "e51d4a288ccb8b3268e451611d39d99b9136925c2d7c8b147599cd7b8b2b8d46"),
    ("optional","scripts/tests/test_oem_optional_view.py"):(
        "08f09f059b47994642c62775553b77163c7ee9e24f0dd44d20aded695c7ce986",
        "357f444efab784179f1439865be46aa68084feca71341364eab02765a91dc959"),
    ("maintenance","scripts/tests/test_oem_maintenance_staged.py"):MAINT_TRANSITIONS["scripts/tests/test_oem_maintenance_staged.py"],
    # Exact tested interlock changes: keep all historical IDs and add the
    # additional reset-layout and apply/restore conflict regression cases.
    ("maintenance","scripts/tests/test_oem_manual_reboot.py"):(
        "6e25c8674d7a44c75736cc85ae85db4a33a5a93a0c6194b08438ad0f138e0140",
        "1d50e92d811db28874bfccb1da3488534a14747b1ad687ec068a47552b7a1787"),
    ("maintenance","scripts/tests/test_veci_update_policy.py"):(
        "d989fb51592d63731d0b7c3eecd9a51e099385339da91894d2b05c0c5f401db6",
        "2c04d104758d08a4bbd1f2bad41c37f88d25ee4bedc5079c8774e6fcf8e1b911"),

    ("optional","scripts/tests/test_oem_optional_reads.py"):(
        "e82f0f994dfe7f6546fff1c365930b350fc6dd04c85a39c6d6c3f75ae624026d",
        "ed91df9e92de711155b3b4d1cb36bf1b7bbadf90ee45095b8bdbb1eede962ac1"),
}
EXTRA_BATCHES={"maintenance":{MAINT_EXTRA:[MOCK_ID],
    "additional/maintenance-interlocks.txt":[
        "test_oem_manual_reboot.ManualReboot.test_reset_readiness_rejects_ambiguous_or_wrong_erase_layout",
        "test_veci_upgrade_receipt.UpgradeReceipt.test_manual_and_release_identity"]},"optional":{"additional/openvpn-observation.txt":[
    "test_oem_optional_reads.OptionalReads.test_openvpn"]},
    "local-ui":{"additional/staged-local-language.txt":[
        "test_oem_staged_local_language.StagedLocalLanguage.test_exact_stage_local_preferences_and_no_legacy_requests"]}}

def borrowed_historical_test(root,scope,path,other,evidence):
    """Authorize execution of a pinned borrowed test, never owner acceptance.
    The owner's scoped receipt must bind its current historical legacy receipt.
    Stage/stager drift alone is expected during renewal. The owner must be
    current or successfully renewed in the same plan, enforced below.
    """
    if (scope,path) not in BORROWED_TESTS:return False
    owner,expected=BORROWED_TESTS[(scope,path)]
    if owner!=other.name or owner not in RENEWABLE:return False
    try:
        from scoped_stage_receipt import SCHEMA, STAGER
        bound=read_json(root/other.receipt)
        pins=evidence["source_sha256"]
        if (bound["schema"]!=SCHEMA or bound["reference_sha256"]!=REFERENCE
            or bound["legacy_sha256"]!=sha(root/other.legacy)
            or bound["operations"]!=sorted(other.operations)
            or evidence["operations"]!={op:"SOURCE_COMPLETE" for op in other.operations}
            or bound["hardware_uat"]!="not_run" or bound["browser_uat"]!="not_run"
            or bound["flash_allowed"] is not False
            or pins.get(path)!=expected or sha(root/path)!=expected
            or PROOF not in pins or str(STAGER) not in pins):return False
        # No mutable provider, test or log is exempted. The only stale owner
        # dependencies allowed here are the exact stage/stager pins; fresh
        # renewal tests and convergence still validate the actual new stage.
        return all(sha(root/n)==h for n,h in (pins|evidence["logs"]).items() if n not in (PROOF,str(STAGER)))
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return False

def reviewed_test(root,scope,legacy,path):
    if path not in legacy["source_sha256"]:
        # A historical shared log can include a test owned by another scope.
        # Bind its exact current source to the independent valid owner receipt.
        # Unknown/mutated external tests remain review-required.
        supplemental=SUPPLEMENTAL_SOURCES.get((scope,path))
        if supplemental:
            if (scope,path)==("diagnostics","scripts/tests/test_oem_diagnostics_ui_exact.py"):
                child="scripts/tests/test_oem_diagnostics_view.js"
                if legacy["source_sha256"].get(child)!=sha(root/child):return False
            if (scope,path)==("maintenance","scripts/tests/test_oem_maintenance_upload_boundary.py"):
                child="scripts/tests/test_oem_signed_upload.py"
                if legacy["source_sha256"].get(child)!=sha(root/child):return False
            if (scope,path)==("survey","scripts/tests/test_oem_survey_exact_stage.py"):
                child="scripts/tests/test_oem_survey_view.cjs"
                if legacy["source_sha256"].get(child)!=sha(root/child):return False
            return sha(root/path)==supplemental
        owned=BORROWED_TESTS.get((scope,path))
        if not owned:return False
        owner,expected=owned
        other=next(x for x in SCOPES if x.name==owner)
        evidence=read_json(root/other.legacy)
        if evidence["source_sha256"].get(path)!=expected or sha(root/path)!=expected:
            return False
        if valid(root,evidence,REFERENCE,other):return True
        # Registration authorizes execution of an exact historical test, not
        # acceptance of its stale owner. This prevents the renewal planner from
        # deadlocking when both the borrower and owner need fresh CI.
        return borrowed_historical_test(root,scope,path,other,evidence)
    before=legacy["source_sha256"][path]
    after=sha(root/path)
    return before==after or TEST_TRANSITIONS.get((scope,path))==(before,after)

# These exact fixture modules operate on mocked inputs or isolated staged
# bytes, not installed native UCI/libubox. Unknown tests default to native.
OFFLINE_MODULES=frozenset((
    "test_oem_network_reads","test_oem_disk_exact_scope","test_oem_disk_view_staged",
    "test_oem_mesh_exact_scope","test_oem_mesh_view_staged","test_oem_tunnel_inventory_scope",
    "test_oem_imei_guard","test_oem_module_status","test_lte_rndis_identity",
    "test_lte_coldboot_phase","test_lte_recovery_guard","test_oem_smb_staged",
    "test_oem_smb_startup","test_oem_smb_view","test_oem_wan_guard",
    "test_oem_pppoe_status_staged","test_oem_pppoe_exact_scope"))
# The tunnel NativeInventory class is intentionally not in the offline lane.
def lane(ids):
    return "offline" if all(t.split(".")[0] in OFFLINE_MODULES
        and not t.startswith("test_oem_tunnel_inventory_scope.NativeInventory.") for t in ids) else "native"

def read_json(path):
    if path.is_symlink():raise ValueError("linked receipt or checkpoint")
    return json.loads(path.read_text())

def atomic_json(path,data):
    fd,tmp=tempfile.mkstemp(prefix=".receipt-",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as f:
            json.dump(data,f,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def plan_scope(root,scope):
    legacy=read_json(root/scope.legacy)
    if scope.name not in RENEWABLE:raise ValueError("not a registered source-only renewal scope")
    if scope.name in LEGACY_ONLY:
        _,expected,validator=LEGACY_ONLY[scope.name]
        operations=legacy["operations"]
        if scope.name=="retired-actions" and isinstance(operations,list):
            operations={op:"SOURCE_DISABLED_REVIEWED" for op in operations}
        if operations!=expected:raise ValueError("legacy operation inventory drift")
        registry=read_json(root/"rebuild/oem-updated/operation-acceptance.json")["operations"]
        already=all(validator(op,registry[op],REFERENCE,root) for op in expected)
    else:
        if legacy["operations"]!={op:"SOURCE_COMPLETE" for op in scope.operations}:
            raise ValueError("not a registered source-only renewal scope")
        already=valid(root,legacy,REFERENCE,scope)
        if already and scope.name=="ntp":
            from prebuild_gate import ntp_review_valid
            registry=read_json(root/"rebuild/oem-updated/operation-acceptance.json")["operations"]
            already=all(ntp_review_valid(op,registry[op],REFERENCE,root) for op in scope.operations)
        if already and scope.name=="maintenance":
            from prebuild_gate import maintenance_review_valid
            registry=read_json(root/"rebuild/oem-updated/operation-acceptance.json")["operations"]
            already=all(maintenance_review_valid(op,registry[op],REFERENCE,root) for op in scope.operations)
        if already and scope.name in STRICT_NETWORK:
            from prebuild_gate import pppoe_action_review_valid,pppoe_discovery_review_valid,wan_write_review_valid
            validator={"pppoe-action":pppoe_action_review_valid,"pppoe-discovery":pppoe_discovery_review_valid,"wan-write":wan_write_review_valid}[scope.name]
            registry=read_json(root/"rebuild/oem-updated/operation-acceptance.json")["operations"]
            already=all(validator(op,registry[op],REFERENCE,root) for op in scope.operations)
    if already:return {"status":"already_valid","batches":{}}
    batches={}
    for rel,h in legacy["logs"].items():
        p=root/rel
        if p.resolve()!=p or sha(p)!=h:raise ValueError("historical log drift: "+rel)
        if scope.name=="maintenance" and rel==REAL_LOG:
            if h!=REAL_HASH:raise ValueError("historical real crypto log drift")
            continue
        historical=historical_ids(scope.name,rel,h)
        explicit=ABBREVIATED_LOGS.get((scope.name,rel))
        if historical is not None:
            if not historical:continue
            ids=historical
        elif explicit and h==explicit[0]:ids=explicit[1]
        else:ids=parse_log(p.read_text())
        for test in ids:
            if not re.fullmatch(r"test_\w+\.\w+\.test_\w+",test):raise ValueError("unrecognized test ID")
            path="scripts/tests/"+test.split(".")[0]+".py"
            if not reviewed_test(root,scope.name,legacy,path):
                raise ValueError("reviewed test source changed: "+path)
        batches[rel]={"ids":ids,"lane":lane(ids)}
    for rel,ids in EXTRA_BATCHES.get(scope.name,{}).items():
        for test in ids:
            path="scripts/tests/"+test.split(".")[0]+".py"
            if not reviewed_test(root,scope.name,legacy,path):
                raise ValueError("supplemental test source changed: "+path)
        if rel in batches:raise ValueError("supplemental batch collision")
        batches[rel]={"ids":ids,"lane":lane(ids),"supplemental":True}
    changed=[p for p,h in legacy["source_sha256"].items() if not (root/p).is_file() or sha(root/p)!=h]
    return {"status":"pending","batches":batches,"source_drift":changed}

def plan(root,names):
    if not names or set(names)-RENEWABLE:raise ValueError("unknown registered renewal scope")
    result={}
    for scope in [*SCOPES,*(v[0] for v in LEGACY_ONLY.values())]:
        if scope.name not in names:continue
        try:result[scope.name]=plan_scope(root,scope)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            # A stale or broken scope needs review, not a global abort.
            # No receipt is altered, and the final job remains incomplete.
            result[scope.name]={"status":"review_required","batches":{},"reason":str(exc)}
    for (borrower,path),(owner,expected) in BORROWED_TESTS.items():
        row=result.get(borrower)
        if not row or row["status"]!="pending":continue
        borrowed=any(any("scripts/tests/"+tid.split(".")[0]+".py"==path for tid in batch["ids"]) for batch in row["batches"].values())
        if not borrowed:continue
        if owner in result:
            ready=result[owner]["status"] in ("already_valid","pending")
        else:
            other=next(x for x in SCOPES if x.name==owner)
            try:ready=valid(root,read_json(root/other.legacy),REFERENCE,other)
            except (OSError,ValueError,KeyError,TypeError):ready=False
        if not ready:result[borrower]={"status":"review_required","batches":{},"reason":"borrowed test owner must be current or renewed in same plan: "+owner}
    return result

def environment(root,package,vendor,mode):
    # Explicit environment, no inherited provider credentials or unrelated
    # session variables. Test runner and tools have stable local identities.
    env={k:os.environ[k] for k in ("PATH","HOME","LANG","LC_ALL","TZ") if k in os.environ}
    env.update(PYTHONDONTWRITEBYTECODE="1",PYTHONPATH=os.pathsep.join((str(root/"scripts/tests"),str(root/"rebuild/oem-updated"))),
               VECI_TEST_OEM_STAGED=str(package),VECI_TEST_OEM_REFERENCE=str(vendor))
    native={}
    if mode=="native":
        for k in ("VECI_HOST_UCI","VECI_LIBUBOX_PREFIX","LD_LIBRARY_PATH"):
            if os.environ.get(k):env[k]=os.environ[k]
        prefix=Path(env.get("VECI_LIBUBOX_PREFIX","/nonexistent"))
        uci=Path(env.get("VECI_HOST_UCI","/nonexistent"))
        if not (prefix/"bin/jshn").is_file() or not uci.is_file():return None,None
        for f in sorted(prefix.rglob("*")):
            if f.is_file():native[str(f)]=sha(f)
        native[str(uci)]=sha(uci)
        for d in env.get("LD_LIBRARY_PATH","").split(":"):
            if d:
                for f in sorted(Path(d).glob("*.so*")):
                    if f.is_file():native[str(f)]=sha(f)
    tools={str(Path(sys.executable).resolve()):sha(Path(sys.executable).resolve())}
    for name in ("sh","bash","node","python3","unsquashfs","awk","sed","grep","cut","sort","tr"):
        p=shutil.which(name,path=env.get("PATH"))
        if p:
            p=Path(p).resolve();tools[str(p)]=sha(p)
    return env,{"environment_sha256":canonical(env),"tools":tools,"native":native,"python":sys.version}

def passed(path,record,identity,ids):
    try:
        if record["identity"]!=identity or record["exit_code"]!=0 or record["ids"]!=ids:
            return False
        if path.is_symlink() or sha(path)!=record["log_sha256"]:return False
        return parse_log(path.read_text())==ids
    except (OSError,ValueError,KeyError,TypeError):return False

def cache_dir(cache,root):
    cache=cache.resolve()
    if cache==root or cache.is_relative_to(root) or any(cache.is_relative_to(Path(p)) for p in ("/tmp","/var/tmp","/dev/shm")):
        raise ValueError("use private persistent cache outside source")
    cache.mkdir(mode=0o700,parents=True,exist_ok=True)
    st=cache.lstat()
    if st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o700 or not stat.S_ISDIR(st.st_mode):
        raise ValueError("unsafe checkpoint directory")
    return cache

def run(root,package,vendor,cache,names):
    root=root.resolve();package=package.resolve();vendor=vendor.resolve()
    cache=cache_dir(cache,root)
    if not names or set(names)-RENEWABLE:raise ValueError("unknown registered renewal scope")
    source=snapshot(root);proof=read_json(root/PROOF)
    if capture(package,vendor,root)!=proof:raise ValueError("actual package not exact candidate")
    selected=plan(root,names)
    base={"schema":"oem-passive-renewal-checkpoint.v1","source":source,
          "stage":proof,"package":str(package),"runner":sha(Path(__file__)),
          "flash_allowed":False}
    reports={};executed=reused=0
    for scope,item in selected.items():
        rows={};reports[scope]={"status":item["status"],"batches":rows,"source_drift":item.get("source_drift",[]),"reason":item.get("reason")}
        for rel,batch in item["batches"].items():
            ids=batch["ids"];mode=batch["lane"]
            env,env_id=environment(root,package,vendor,mode)
            if env is None:
                rows[rel]={"status":"missing_native_tools","ids":ids};continue
            identity=dict(base,mode=mode,environment=env_id,ids=ids)
            key=canonical(identity);folder=cache/key
            folder.mkdir(mode=0o700,exist_ok=True)
            if folder.is_symlink() or folder.stat().st_uid!=os.getuid() or stat.S_IMODE(folder.stat().st_mode)!=0o700:
                raise ValueError("unsafe batch directory")
            fd=os.open(folder/"batch.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
            try:
                try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:
                    rows[rel]={"status":"busy","ids":ids};continue
                log=folder/"passed.txt";meta=folder/"passed.json"
                if meta.is_file() and passed(log,read_json(meta),identity,ids):
                    reused+=1;status="reused"
                else:
                    rc,text=bounded_test([sys.executable,"-m","unittest","-v",*ids],root,env,native=True)
                    if rc not in (-2,-3):executed+=1
                    if snapshot(root)!=source or capture(package,vendor,root)!=proof or environment(root,package,vendor,mode)[1]!=env_id:
                        raise ValueError("candidate or execution environment changed")
                    attempt=Path(tempfile.mkdtemp(prefix="attempt-",dir=folder))
                    (attempt/"raw.txt").write_text(text)
                    atomic_json(attempt/"result.json",{"exit_code":rc,"ids":ids,"identity":identity})
                    try:ok=rc==0 and parse_log(text)==ids
                    except ValueError:ok=False
                    status="passed" if ok else "resource_deferred" if rc in (-2,-3) else "failed"
                    if ok:
                        log.write_bytes((attempt/"raw.txt").read_bytes())
                        atomic_json(meta,{"identity":identity,"exit_code":0,"ids":ids,"log_sha256":sha(log)})
                rows[rel]={"status":status,"ids":ids,"checkpoint":str(folder)}
                print(scope,rel,status,flush=True)
            finally:os.close(fd)
        if item["status"]=="pending":
            reports[scope]["status"]="all_batches_pass" if all(x["status"] in ("passed","reused") for x in rows.values()) else "pending"
    for (borrower,path),(owner,expected) in BORROWED_TESTS.items():
        row=reports.get(borrower)
        if not row or row["status"]!="all_batches_pass" or owner not in reports:continue
        if reports[owner]["status"] not in ("already_valid","all_batches_pass"):
            row["status"]="pending";row["reason"]="borrowed test owner renewal incomplete: "+owner
    if snapshot(root)!=source or capture(package,vendor,root)!=proof:raise ValueError("final candidate drift")
    return {"source":source,"scopes":reports,"executed_batches":executed,"reused_batches":reused,
            "acceptance_modified":False,"flash_allowed":False}

def terminate(signum,frame):raise SystemExit(128+signum)

if __name__=="__main__":
    signal.signal(signal.SIGTERM,terminate);signal.signal(signal.SIGINT,terminate)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=ROOT)
    p.add_argument("--package",type=Path,required=True);p.add_argument("--vendor",type=Path,required=True)
    p.add_argument("--cache",type=Path,required=True)
    selection=p.add_mutually_exclusive_group(required=True)
    selection.add_argument("--scopes",nargs="+",choices=sorted(RENEWABLE))
    selection.add_argument("--all-registered",action="store_true",help="run only explicit registered scope plans; skip valid scopes")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError("refuse to overwrite run report")
    report=run(a.root,a.package,a.vendor,a.cache,sorted(RENEWABLE) if a.all_registered else a.scopes)
    atomic_json(a.output,report)
    raise SystemExit(0 if all(x["status"] in ("already_valid","all_batches_pass") for x in report["scopes"].values()) else 2)
