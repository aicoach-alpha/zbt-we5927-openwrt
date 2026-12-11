"""Exact-input checkpoints for offline development retries only.

A checkpoint is not a source acceptance receipt. The candidate and runner
must remain byte-identical across attempts; changes require a new run.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def canonical(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def snapshot(root):
    root=root.resolve()
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args])
    # A dirty candidate cannot be safely resumed across invocations.
    if git("status","--porcelain=v1","--untracked-files=all"):
        raise ValueError("checkpoint requires clean tracked source and no untracked files")
    return {"commit":git("rev-parse","HEAD").decode().strip(),
            "tree":git("rev-parse","HEAD^{tree}").decode().strip(),
            "root":str(root)}

def environment():
    # Record executable identities, native libraries and the actual environment
    # without persisting credentials or environment values in evidence.
    tools={}
    for name in ("sh","bash","python3","node","jshn","uci","jsonfilter"):
        path=shutil.which(name)
        if path:
            p=Path(path).resolve();tools[name]={"path":str(p),"sha256":sha(p)}
    prefix=os.environ.get("VECI_LIBUBOX_PREFIX")
    native={}
    if prefix:
        root=Path(prefix).resolve()
        for p in sorted(root.rglob("*")):
            if p.is_file():native[str(p.relative_to(root))]=sha(p)
    libraries={}
    for directory in os.environ.get("LD_LIBRARY_PATH","").split(":"):
        if not directory:continue
        root=Path(directory).resolve()
        if root.is_dir():
            for p in sorted(root.glob("*.so*")):
                if p.is_file():libraries[str(p)]=sha(p)
    host_uci=os.environ.get("VECI_HOST_UCI")
    if host_uci:
        p=Path(host_uci).resolve();tools["VECI_HOST_UCI"]={"path":str(p),"sha256":sha(p)}
    return {"python":sys.version,"tools":tools,"native":native,"libraries":libraries,
            "environment_sha256":canonical(dict(os.environ))}

def identity(base,candidate,runner,plan):
    return {"schema":"oem-offline-development-checkpoint.v1",
            "baseline":snapshot(base),"candidate":snapshot(candidate),
            "runner":snapshot(runner),"environment":environment(),
            "plan_sha256":canonical(plan),"development_only":True}

def validate(row, log, ids, name, candidate, expected_identity):
    try:
        if row["checkpoint_identity_sha256"]!=expected_identity or row["group"]!=name:
            return False
        if row["ok"] is not True or row["test_ids"]!=list(ids) or row["passed"]!=len(ids):
            return False
        if not log.is_file() or log.is_symlink() or sha(log)!=row["log_sha256"]:
            return False
        data=log.read_text()
        actual=re.findall(r"^(test_\w+) \(([^)]+)\) \.\.\. ok$",data,re.M)
        actual_ids=[cls if cls.endswith("."+method) else cls+"."+method for method,cls in actual]
        if actual_ids!=list(ids) or "\nOK\n" not in data or "skipped" in data or "FAILED" in data or "DEVELOPMENT_GROUP_TIMEOUT" in data:
            return False
        expected={t:sha(candidate/"scripts/tests"/(t.split(".")[0]+".py")) for t in ids}
        adapter=candidate/"rebuild/oem-updated/backend"/("read-only-adapter.sh" if name.startswith("read.") else "write-adapter.sh")
        return row["test_source_sha256"]==expected and row["adapter_sha256"]==sha(adapter)
    except (KeyError,TypeError,ValueError,OSError):
        return False

def recover(previous, current_identity, groups, candidate):
    stored=json.loads((previous/"checkpoint.json").read_text())
    if stored!=current_identity:
        raise ValueError("checkpoint input identity changed; start a new development run")
    key=canonical(current_identity)
    rows={};pending={}
    for name,ids in groups.items():
        path=previous/(name+".json");log=previous/(name+".txt")
        try:
            if path.is_symlink():raise ValueError("unexpected symlink")
            row=json.loads(path.read_text())
        except (OSError,ValueError):
            row={}
        if validate(row,log,ids,name,candidate,key):
            rows[name]=row
        else:pending[name]=ids
    return rows,pending
