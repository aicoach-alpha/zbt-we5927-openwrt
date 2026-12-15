#!/usr/bin/env python3
"""Offline signing handoff/recovery evidence for an exact current CI build.
No signing, network contact, upload, installation or reset is performed.
A successful result never grants flash authorization.
"""
import argparse
import hashlib
import json
import re
import tempfile
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from verify_veci_signed_binding import (
    bind_signed, snapshot, KEY_SHA, KEY_NAME, FULL_IMAGE_LIMIT,
    MINIMUM_FREE_PARTITION_BYTES, MTD_MAX, GateError)
from we5927_recovery_image_format_gate_20261127 import analyze_bytes,VENDOR_SHA
from we5927_shared_recovery_model_20261128 import evaluate

IMAGE="openwrt-25.12.6-veci-v2-WE5927-2SIM-UNSIGNED.bin"
PIN="64900e756efa667774214f9c6b17c113222e01f7"
PREPARE="Prepare verified unsigned VeCI v2 image for offline signing"
EXPORT="Upload explicit unsigned image for independent offline verification"
def require(ok,message):
    if not ok:raise GateError(message)
def sha(data):return hashlib.sha256(data).hexdigest()
def read_small(path,limit=1024*1024):
    # Only metadata is read here. Binary files use the bounded hash-pinned snapshot.
    p=Path(path)
    require(p.is_file() and not p.is_symlink(),"nonregular metadata file")
    with p.open("rb") as f:data=f.read(limit+1)
    require(0<len(data)<=limit,"metadata size exceeded")
    return data
def prepare(artifact,ci,expected_commit):
    """Consume downloaded private CI evidence; require successful export on exact ref."""
    d=Path(artifact)
    require(isinstance(expected_commit,str) and re.fullmatch(r"[0-9a-f]{40}",expected_commit),"invalid expected commit")
    require(ci.get("headSha")==expected_commit and ci.get("status")=="completed" and ci.get("conclusion")=="success","CI incomplete or stale")
    require(type(ci.get("databaseId")) is int and ci["databaseId"]>0,"invalid CI id")
    jobs=[j for j in ci["jobs"] if j.get("name")=="full-laboratory-image" and j.get("status")=="completed" and j.get("conclusion")=="success"]
    require(len(jobs)==1,"missing successful image job")
    for name in (PREPARE,EXPORT):
        require(any(s.get("name")==name and s.get("status")=="completed" and s.get("conclusion")=="success" for s in jobs[0]["steps"]),"unsigned export not successful: "+name)
    names=("VERIFICATION_REPORT.json","OPENWRT_METADATA.json","BUILD_PROVENANCE.txt","OPENWRT_PIN.txt","ROM_PAYLOADS.json","MT7603_ROM_PROVENANCE.json","SHA256SUMS","DO_NOT_FLASH.txt")
    blobs={n:read_small(d/n) for n in names}
    r=json.loads(blobs["VERIFICATION_REPORT.json"])
    meta=json.loads(blobs["OPENWRT_METADATA.json"])
    require(r.get("schema")=="veci-v2-unsigned-candidate.v1" and r.get("build_sha")==expected_commit and r.get("image_filename")==IMAGE,"build report mismatch")
    require(r.get("release_state")=="UNSIGNED_LABORATORY_ONLY" and r.get("flash_allowed") is False,"not an unsigned lab export")
    require(r.get("signing_and_trust_anchor")=="not_verified" and r.get("physical_and_72h_uat")=="not_run","invalid release claim")
    require(r.get("ci_build_and_embedded_squashfs_gate")==r.get("ci_core_content_and_no_luci_gate")=="pass","CI content gate not passed")
    require(blobs["BUILD_PROVENANCE.txt"].decode().strip()=="build_sha="+expected_commit,"build provenance mismatch")
    require(blobs["OPENWRT_PIN.txt"].decode().strip()==r.get("openwrt_source_pin")==PIN,"OpenWrt pin mismatch")
    require(r.get("board")=="zbtlink,zbt-we5927" and r.get("target")=="ramips/mt76x8" and r.get("openwrt_version")=="25.12.6","report board/version mismatch")
    require("zbtlink,zbt-we5927" in meta.get("supported_devices",[]) and meta.get("version",{}).get("target")=="ramips/mt76x8" and meta.get("version",{}).get("version")=="25.12.6","image metadata mismatch")
    require(r.get("rom_payload_manifest_sha256")==sha(blobs["ROM_PAYLOADS.json"]) and r.get("mt7603_rom_provenance_sha256")==sha(blobs["MT7603_ROM_PROVENANCE.json"]),"ROM evidence mismatch")
    digest=r.get("image_sha256")
    require(isinstance(digest,str) and re.fullmatch(r"[0-9a-f]{64}",digest),"invalid image digest")
    require(blobs["SHA256SUMS"].decode().strip()==digest+"  "+IMAGE,"checksum file mismatch")
    image=snapshot(d/IMAGE,FULL_IMAGE_LIMIT,digest)
    require(r.get("image_bytes")==len(image) and r.get("firmware_partition_bytes")==MTD_MAX and r.get("minimum_free_partition_reserve_bytes")==MINIMUM_FREE_PARTITION_BYTES and r.get("remaining_partition_bytes")==MTD_MAX-len(image),"partition evidence mismatch")
    fmt=analyze_bytes(image,digest)
    require(fmt["trailer"]["class"]!="OPENWRT_METADATA_SIGNATURE_TRAILER","export already appears signed")
    return {"schema":"we5927-exact-current-signing-handoff.v1","build_commit":expected_commit,"build_ci":ci["databaseId"],
            "unsigned_sha256":digest,"unsigned_bytes":len(image),"artifact_sha256":{**{n:sha(v) for n,v in blobs.items()},IMAGE:digest},
            "unsigned_format":fmt,"maximum_signed_bytes":FULL_IMAGE_LIMIT,
            "maximum_signature_overhead_bytes":FULL_IMAGE_LIMIT-len(image),"trust_fingerprint":KEY_NAME,
            "signing":"pending","physical_recovery":"NOT_TESTED","flash_allowed":False},image

def verify_returned(artifact,ci,expected_commit,signed,signed_sha,oem,key,fwtool="fwtool",ucert="ucert"):
    handoff,unsigned=prepare(artifact,ci,expected_commit)
    require(isinstance(signed_sha,str) and re.fullmatch(r"[0-9a-f]{64}",signed_sha),"invalid signed digest")
    returned=snapshot(signed,FULL_IMAGE_LIMIT,signed_sha)
    stock=snapshot(oem,MTD_MAX,VENDOR_SHA)
    public=snapshot(key,4096,KEY_SHA)
    # Use the same immutable bytes for signature binding and recovery evaluation.
    with tempfile.TemporaryDirectory(prefix="we5927-current-preflight-") as tmp:
        d=Path(tmp)
        for name,data in (("unsigned.bin",unsigned),("signed.bin",returned),("public.key",public)):
            (d/name).write_bytes(data)
        binding=bind_signed(d/"unsigned.bin",handoff["unsigned_sha256"],d/"signed.bin",signed_sha,d/"public.key",fwtool,ucert)
    require(binding.get("signature")=="PASS" and binding.get("unsigned_payload_byte_identical") is True and binding.get("unsigned_sha256")==handoff["unsigned_sha256"] and binding.get("signed_sha256")==signed_sha and binding.get("trust_fingerprint")==KEY_NAME and binding.get("flash_allowed") is False,"signed binding mismatch")
    # evaluate already requires the exact passed hash and correct role/trailer;
    # its historical CLI pins are unchanged.
    a=evaluate(returned,"signed_veci_candidate",signed_sha)
    b=evaluate(stock,"oem_reference",VENDOR_SHA)
    for result,digest in ((a,signed_sha),(b,VENDOR_SHA)):
        require(result["format"]["sha256"]==digest and result["format_and_model_status"]=="PASS" and len(result["models"])==2 and all(m["image_sha256"]==digest and m["protected_partition_hashes_unchanged"] for m in result["models"]),"recovery model evidence mismatch")
    return {"schema":"we5927-current-offline-recovery-preflight.v1","handoff":handoff,"signed_binding":binding,
            "signed_candidate":a,"oem_reference":b,"offline_bundle":"PASS","physical_recovery":"NOT_TESTED",
            "bootloader_acceptance":"NOT_VERIFIED","hardware_uat":"not_run","router_contacted":False,
            "flash_allowed":False,"release_permitted":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--artifact",type=Path,required=True)
    p.add_argument("--ci",type=Path,required=True)
    p.add_argument("--expected-commit",required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--signed",type=Path);p.add_argument("--signed-sha")
    p.add_argument("--oem",type=Path);p.add_argument("--public-key",type=Path)
    p.add_argument("--fwtool",default="fwtool");p.add_argument("--ucert",default="ucert")
    a=p.parse_args()
    try:
        ci=json.loads(read_small(a.ci))
        fields=(a.signed,a.signed_sha,a.oem,a.public_key)
        require(all(fields) or not any(fields),"signed verification requires all four inputs")
        if all(fields):result=verify_returned(a.artifact,ci,a.expected_commit,*fields,a.fwtool,a.ucert)
        else:result=prepare(a.artifact,ci,a.expected_commit)[0]
        with a.output.open("x") as f:json.dump(result,f,indent=2);f.write("\n")
        print("OFFLINE_EVIDENCE_WRITTEN; FLASH_ALLOWED=NO")
    except (OSError,ValueError,TypeError,KeyError,GateError) as exc:
        print("PREFLIGHT_FAIL: "+str(exc),file=sys.stderr);return 1
    return 0
if __name__=="__main__":sys.exit(main())
