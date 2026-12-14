"""Local, persistent exact-stage cache. No firmware build or release authority.

Only already-reviewed, complete exact package bytes may be reused. Missing
or changed inputs require an actual restage; never rewrite the source proof.
Keep proprietary stock and staged UI assets outside Git and private.
"""
import argparse
import fcntl
import hashlib
import json
import os
import signal
import stat
import sys
import tempfile
from pathlib import Path

from exact_stage_receipt import REFERENCE, PROOF, capture, sha
from development_capacity import capacity
from adapter_development import bounded_test
from stage_modules import STAGER, MODULES, assemble

ROOT=Path(__file__).resolve().parents[2]
INPUTS=("rebuild/oem-updated/stage_variant.py",
        "rebuild/oem-updated/stage_oem_ui.py",
        "rebuild/oem-updated/frontend",
        "rebuild/oem-updated/backend",
        "rebuild/oem-updated/stage-modules",
        "rebuild/veci-v2/packages/veci-v2-ui/files/www")

def canonical(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def source_inputs(root):
    result={}
    for rel in INPUTS:
        p=root/rel
        if p.resolve()!=p or not p.exists():
            raise ValueError("missing or linked stage input: "+rel)
        paths=sorted(p.rglob("*")) if p.is_dir() else [p]
        for f in paths:
            if f.is_symlink():raise ValueError("linked stage dependency")
            if "__pycache__" in f.relative_to(root).parts:continue
            if f.is_file():result[f.relative_to(root).as_posix()]={"sha256":sha(f),"mode":stat.S_IMODE(f.stat().st_mode)}
    return result

def identity(root,vendor):
    if vendor.is_symlink() or not vendor.is_file() or sha(vendor)!=REFERENCE:
        raise ValueError("wrong stock reference; require pinned public OEM bytes")
    proof=json.loads((root/PROOF).read_text())
    if assemble(root/MODULES)!=(root/STAGER).read_bytes():
        raise ValueError("stager module assembly differs")
    if proof["reference_sha256"]!=REFERENCE or proof["source_stage_sha256"]!=sha(root/STAGER) or proof["flash_allowed"] is not False:
        raise ValueError("checked-in exact proof is stale")
    return {"schema":"oem-local-stage-cache.v1","reference":REFERENCE,
            "inputs":source_inputs(root),"proof":proof,"flash_allowed":False}

def secure_directory(directory,root):
    directory=directory.resolve()
    if (directory==root or directory.is_relative_to(root)
            or any(directory.is_relative_to(Path(p)) for p in ("/tmp","/var/tmp","/dev/shm"))):
        raise ValueError("cache must be outside Git source and volatile storage")
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    st=directory.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o700:
        raise ValueError("cache must be a private owner-only directory")
    return directory

def file_modes(package):
    return {p.relative_to(package).as_posix():stat.S_IMODE(p.stat().st_mode)
            for p in sorted(package.rglob("*")) if p.is_file()}

def verify(entry,expected,root,vendor):
    if entry.is_symlink() or (entry/"package").is_symlink() or (entry/"cache.json").is_symlink():
        raise ValueError("linked cache entry")
    recorded=json.loads((entry/"cache.json").read_text())
    pkg=entry/"package"
    if recorded["identity"]!=expected or recorded["package_modes"]!=file_modes(pkg):
        raise ValueError("cache input identity or permissions changed")
    if capture(pkg,vendor,root)!=expected["proof"]:
        raise ValueError("cache package no longer matches exact reviewed proof")
    return {"status":"reused","cache_key":canonical(expected),"package":str(pkg),
            "files":len(expected["proof"]["files"]),"stage_executed":False,"flash_allowed":False}

def ensure(root,vendor,cache,reuse_only=False):
    root=root.resolve();vendor=vendor.resolve()
    cache=secure_directory(cache,root)
    expected=identity(root,vendor)
    key=canonical(expected);entry=cache/key
    lock=os.open(cache/(key+".lock"),os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    try:
        info=os.fstat(lock)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o600:
            raise ValueError("unsafe cache lock")
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return {"status":"resource_deferred","reason":"same_stage_already_running","flash_allowed":False}
        if entry.exists() or entry.is_symlink():
            result=verify(entry,expected,root,vendor)
            if identity(root,vendor)!=expected:raise ValueError("source inputs changed during reuse")
            return result
        if reuse_only:return {"status":"missing","cache_key":key,"flash_allowed":False}
        if not capacity(1)["native_admitted"]:
            return {"status":"resource_deferred","reason":"host_pressure","flash_allowed":False}
        fs=os.statvfs(cache)
        if (fs.f_blocks-fs.f_bfree)*100>=85*(fs.f_blocks-fs.f_bfree+fs.f_bavail):
            return {"status":"resource_deferred","reason":"storage_pressure","flash_allowed":False}
        attempt=Path(tempfile.mkdtemp(prefix=".attempt-"+key[:12]+"-",dir=cache))
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",TMPDIR=str(attempt))
        rc,log=bounded_test([sys.executable,str(root/STAGER),str(vendor),str(attempt/"package")],
                            root,env,seconds=120,native=True)
        (attempt/"stage.log").write_text(log)
        if rc!=0:
            return {"status":"resource_deferred" if rc in (-2,-3) else "stage_failed",
                    "exit_code":rc,"evidence":str(attempt),"flash_allowed":False}
        if identity(root,vendor)!=expected or capture(attempt/"package",vendor,root)!=expected["proof"]:
            raise ValueError("actual restage differs from reviewed proof or inputs changed")
        (attempt/"cache.json").write_text(json.dumps({"identity":expected,"package_modes":file_modes(attempt/"package")},indent=2)+"\n")
        # Rename only a newly owned, fully verified package; never overwrite
        # an existing entry. The per-key lock serializes cooperating workers.
        if entry.exists():raise ValueError("unexpected concurrent cache entry")
        os.rename(attempt,entry)
        result=verify(entry,expected,root,vendor)
        return dict(result,status="staged",stage_executed=True)
    finally:os.close(lock)

def terminate(signum,frame):
    raise SystemExit(128+signum)

if __name__=="__main__":
    signal.signal(signal.SIGTERM,terminate);signal.signal(signal.SIGINT,terminate)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--vendor",type=Path,required=True)
    parser.add_argument("--cache",type=Path,required=True)
    parser.add_argument("--reuse-only",action="store_true")
    args=parser.parse_args()
    result=ensure(args.root,args.vendor,args.cache,args.reuse_only)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result["status"] in ("staged","reused") else 2)
