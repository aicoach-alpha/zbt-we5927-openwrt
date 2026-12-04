#!/usr/bin/env python3
"""Exact read-only RPC registration and bounded dispatch; no real network access."""
from pathlib import Path
import json,os,subprocess,tempfile,unittest

ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/"rebuild/veci-v2/packages/veci-v2-runtime/veci2-observe-rpc"
ACL=SCRIPT.with_name("veci2-observe-acl.json")
METHODS={"status":"status","trafficHistory":"traffic-history"}
class RpcRegistration(unittest.TestCase):
 def test_list_one_argument_no_unbound_positionals(self):
  for args in (["list"],["list",""]):
   proc=subprocess.run(["busybox","ash",str(SCRIPT),*args],capture_output=True,text=True,timeout=3)
   self.assertEqual(proc.returncode,0,proc.stderr)
   self.assertEqual(json.loads(proc.stdout),{k:{} for k in METHODS})
 def test_read_only_contract_and_no_network_mutation(self):
  source=SCRIPT.read_text()
  self.assertIn('case "${1:-}:${2:-}"',source)
  self.assertIn('exec timeout 3 /usr/libexec/veci2-observe "$action"',source)
  acl=json.loads(ACL.read_text())["veci-v2-observability"]
  self.assertEqual(acl["read"]["ubus"],{"veci.v2.observability":list(METHODS)})
  self.assertEqual(acl["write"]["ubus"],{})
  for token in ('ifup ', 'ifdown ', 'wifi up', 'wifi reload', 'reboot','AT+CFUN'):
   self.assertNotIn(token,source)
 def test_exact_dispatch_and_board_guard(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=Path(tmp);board=d/"board";board.write_text("zbtlink,zbt-we5927\n")
   source=SCRIPT.read_text().replace("/tmp/sysinfo/board_name",str(board)).replace("/usr/libexec/veci2-observe",str(d/"observer"))
   script=d/"rpc";script.write_text(source)
   observer=d/"observer";observer.write_text('#!/bin/sh\n[ "$#" = 1 ] || exit 99\nprintf "%s\\n" "$1" >> "$CALL_LOG"\nprintf \'{"ok":true}\\n\'\n');observer.chmod(0o700)
   log=d/"calls"
   env=dict(os.environ,PATH=str(d)+":"+os.environ["PATH"],CALL_LOG=str(log))
   def call(*args):
    p=subprocess.run(["busybox","ash",str(script),*args],env=env,capture_output=True,text=True,timeout=3)
    self.assertEqual(p.returncode,0,p.stderr)
    return json.loads(p.stdout)
   for method,action in METHODS.items():
    self.assertEqual(call("call",method),{"ok":True})
   for args in ((),("call",),("call","reset"),("call","traffic-history"),("call","status; reboot")):
    self.assertEqual(call(*args)["error"],"unsupported_method")
   board.write_text("other\n")
   for method in METHODS:
    self.assertEqual(call("call",method)["error"],"unsupported_board")
   self.assertEqual(log.read_text().splitlines(),list(METHODS.values()))
if __name__=="__main__":unittest.main()
