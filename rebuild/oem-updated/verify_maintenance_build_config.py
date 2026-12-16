"""Offline verification of the successful OEM configuration artifact.

The configuration receipt is not a compiled image, an operation receipt, or
a release authorization. Check the maintenance runtime package requirements
in addition to the existing exact-board configuration contract.
"""
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path
from check_build_config import check
from check_feed_pins import verify as verify_feeds

DIR="docs/oem-source-acceptance/integrated-config-20261216"
COMMIT="f5e70f4d59f215a77aad083287c689554d1cb739"
OPENWRT="64900e756efa667774214f9c6b17c113222e01f7"
RUN=49725118598
ARTIFACT=16965268763
FILES={"resolved.config","feed-commits.txt","result.txt","source-commit.txt","openwrt-commit.txt"}
# Native reset, download, HTTPS, auth, locking and image verification dependencies.
MAINTENANCE_PACKAGES=frozenset(("fstools","uclient-fetch","libustream-mbedtls",
    "ubus","procd","busybox","rpcd","jsonfilter","fwtool","ucert","flock",
    "coreutils-timeout","ca-bundle","uhttpd","uhttpd-mod-ubus"))
def digest(data):
    return hashlib.sha256(data).hexdigest()

def check_maintenance_config(config):
    missing,forbidden=check(config)
    selected=set(config.splitlines())
    missing=sorted(set(missing)|{"CONFIG_PACKAGE_"+p for p in MAINTENANCE_PACKAGES
                  if "CONFIG_PACKAGE_"+p+"=y" not in selected})
    return missing,forbidden

def verify_archive(data,metadata,ci,feeds):
    if (metadata["id"]!=ARTIFACT or metadata["name"]!="WE5927-OEM-CONFIG-49725118598-1"
        or metadata["size_in_bytes"]!=len(data)
        or metadata["digest"]!="sha256:"+digest(data)):
        raise ValueError("configuration archive identity or digest mismatch")
    if (ci["databaseId"]!=RUN or ci["headSha"]!=COMMIT
        or ci["status"]!="completed" or ci["conclusion"]!="success"):
        raise ValueError("configuration CI identity or status mismatch")
    jobs=ci["jobs"]
    if len(jobs)!=1 or jobs[0]["name"]!="build" or jobs[0]["conclusion"]!="success":
        raise ValueError("configuration job did not succeed")
    steps={s["name"]:s["conclusion"] for s in jobs[0]["steps"]}
    for name in ("Stage original public vendor UI and modern core",
                 "Resolve exact target dependencies (no image compilation)",
                 "Publish resolved configuration evidence"):
        if steps.get(name)!="success":raise ValueError("configuration step did not succeed")
    for name in ("Require unchanged candidate source gate before compilation",
                 "Compile reviewed OEM lab candidate","Upload mandatory firmware artifact"):
        if steps.get(name)!="skipped":raise ValueError("not configuration-only evidence")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos=z.infolist()
        if len(infos)!=len(FILES) or {i.filename for i in infos}!=FILES:
            raise ValueError("unexpected configuration archive inventory")
        if any(i.file_size>1000000 or i.is_dir() for i in infos):
            raise ValueError("unexpected configuration archive member")
        content={n:z.read(n).decode("utf-8") for n in FILES}
    if (content["source-commit.txt"].strip()!=COMMIT
        or content["openwrt-commit.txt"].strip()!=OPENWRT
        or content["result.txt"].splitlines()!=["CONFIG_RESOLUTION_ONLY=YES",
                   "FIRMWARE_BUILT=NO","FLASH_ALLOWED=NO"]):
        raise ValueError("configuration source or release scope mismatch")
    missing,forbidden=check_maintenance_config(content["resolved.config"])
    if missing or forbidden:
        raise ValueError("maintenance configuration blocked: "+str((missing,forbidden)))
    if verify_feeds(feeds,content["feed-commits.txt"])!=5:
        raise ValueError("unexpected resolved feed count")
    return {"schema":"oem-integrated-config-evidence.v1","source_commit":COMMIT,
            "openwrt_commit":OPENWRT,"ci_run":RUN,"artifact_id":ARTIFACT,
            "archive_sha256":digest(data),
            "resolved_config_sha256":digest(content["resolved.config"].encode()),
            "feeds":dict(x.split() for x in content["feed-commits.txt"].splitlines()),
            "maintenance_packages":sorted(MAINTENANCE_PACKAGES),
            "configuration_verified":True,"firmware_built":False,"flash_allowed":False}

def verify_directory(root):
    p=Path(root)/DIR
    return verify_archive((p/"config.zip").read_bytes(),
          json.loads((p/"artifact.json").read_text()),
          json.loads((p/"ci.json").read_text()),(p/"feeds.conf.default").read_text())

if __name__=="__main__":
    root=Path(__file__).resolve().parents[2]
    print(json.dumps(verify_directory(root),indent=2))
