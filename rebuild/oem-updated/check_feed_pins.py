"""Require resolved Git feed revisions to match pinned OpenWrt feed declarations."""
import re,sys
from pathlib import Path

def verify(declarations, receipts):
    expected={}
    for line in declarations.splitlines():
        line=line.strip()
        if not line or line.startswith("#"):continue
        match=re.fullmatch(r"src-git\s+(\w+)\s+\S+\^([0-9a-f]{40})",line)
        if not match:raise ValueError("unreviewed or unpinned feed declaration")
        name,commit=match.groups()
        if name in expected:raise ValueError("duplicate feed declaration")
        expected[name]=commit
    actual={}
    for line in receipts.splitlines():
        name,commit=line.split()
        if name in actual:raise ValueError("duplicate feed receipt")
        actual[name]=commit
    if not expected or actual!=expected:raise ValueError("feed receipt mismatch")
    return len(expected)

if __name__=="__main__":
    print("PINNED_FEEDS=PASS count="+str(verify(Path(sys.argv[1]).read_text(),Path(sys.argv[2]).read_text())))
