"""Offline exact-package diagnostic routing; all gateway effects mocked."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PKG = Path(os.environ.get("VECI_TEST_OEM_STAGED", "/missing"))
PREFIX = Path(os.environ.get("VECI_LIBUBOX_PREFIX", "/missing"))

@unittest.skipUnless((PKG/"development-manifest.json").is_file() and
                     (PREFIX/"bin/jshn").is_file(), "exact stage and native libubox required")
class StagedDiagnostics(unittest.TestCase):
    def test_exact_package_and_gateway_routing(self):
        proof = json.loads((ROOT/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertFalse(any(p.is_symlink() for p in PKG.rglob("*")))
        self.assertEqual({p.relative_to(PKG).as_posix():sha(p) for p in PKG.rglob("*") if p.is_file()},proof["files"])
        self.assertEqual(sha(ROOT/"rebuild/oem-updated/stage_variant.py"),proof["source_stage_sha256"])
        for staged,src in (("files/www/cgi-bin/webapi","webapi"),
                           ("files/usr/libexec/oem-updated/diagnostics-adapter","diagnostics-adapter.sh")):
            self.assertEqual((PKG/staged).read_bytes(),(ROOT/"rebuild/oem-updated/backend"/src).read_bytes())
        with tempfile.TemporaryDirectory() as folder:
            d=Path(folder)
            def cmd(name,body):
                p=d/name;p.write_text(body);p.chmod(0o700)
            cmd("ubus",'#!/bin/sh\nprintf \'{"access":%s}\\n\' "$ALLOW"\n')
            cmd("jsonfilter",'#!/usr/bin/env python3\nimport json,sys\nprint(str(json.load(sys.stdin)["access"]).lower())\n')
            cmd("adapter",'#!/usr/bin/env python3\nimport json,sys,os\nfrom pathlib import Path\nPath(os.environ["TRACE"]).write_text(json.dumps(sys.argv[1:]))\nprint(json.dumps({"code":"1","exit_code":0,"data":"fixture"}))\n')
            gateway=d/"gateway"
            gateway.write_text((PKG/"files/www/cgi-bin/webapi").read_text().replace(
                "/usr/share/libubox/jshn.sh",str(PREFIX/"share/libubox/jshn.sh")).replace(
                "/usr/libexec/oem-updated/diagnostics-adapter",str(d/"adapter")))
            trace=d/"trace"
            def call(query,method="GET",allow="true"):
                trace.unlink(missing_ok=True)
                env=dict(os.environ,PATH=str(d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],
                         LD_LIBRARY_PATH=str(PREFIX/"lib"),HTTPS="on",REQUEST_METHOD=method,
                         QUERY_STRING=query,HTTP_X_OEM_SESSION="a"*32,ALLOW=allow,TRACE=str(trace))
                result=subprocess.run(["busybox","ash",str(gateway)],env=env,text=True,capture_output=True,timeout=8)
                self.assertEqual(result.returncode,0,result.stderr)
                return json.loads(result.stdout.split("\n\n",1)[1])
            for op in ("test_ping","test_nslookup","test_traceroute"):
                query="op="+op+"&host=example.test&ipversion=4"
                self.assertEqual(call(query)["code"],"1")
                self.assertEqual(json.loads(trace.read_text()),[op,"example.test","4","a"*32])
                for q,method,allow in ((query,"POST","true"),(query,"GET","false"),
                    (query+"&host=other.test","GET","true"),(query+"&ipversion=6","GET","true")):
                    self.assertNotEqual(call(q,method,allow)["code"],"1")
                    self.assertFalse(trace.exists())
