"""Exact authenticated CGI and real isolated native UCI firewall defaults.
No live firewall reload or packet enforcement claim; acceptance is unchanged.
"""
import json,os,unittest
from pathlib import Path
import test_oem_policy_write_exact as policy
@unittest.skipUnless(policy.STAGE and policy.PROOF,"exact stage required")
class FirewallDefaultsExact(policy.PolicyWriteExact):
    def setUp(self):
        super().setUp()
        d=self.root;pkg=Path(policy.STAGE)
        jshn=str(Path(policy.LIBUBOX)/"share/libubox/jshn.sh")
        (d/"read-adapter").write_text((pkg/"files/usr/libexec/oem-updated/read-only-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn))
        wrapper=d/"read-wrapper"
        wrapper.write_text('#!/bin/sh\nexec busybox ash "'+str(d/"read-adapter")+'" "$@"\n')
        wrapper.chmod(0o700)
        self.gateway.write_text(self.gateway.read_text().replace(str(d/"never-read"),str(wrapper)))
        p=d/"ubus";s=p.read_text()
        s=s.replace('a[:4]==["-t","20","call","veci.v2.firewall"]','len(a)==6 and a[0]=="-t" and a[1] in ("3","20") and a[2:4]==["call","veci.v2.firewall"]')
        s=s.replace('"deleteForward"):','"deleteForward","setDefaults","setOffload"):')
        p.write_text(s)
    def read_status(self,op,**kw):
        return self.gateway_call(op,{},**({"REQUEST_METHOD":"GET"}|kw))
    def test_defaults_and_offload_through_exact_gateway(self):
        f=self.read_status("get_fw_setting");n=self.read_status("get_nat_acceleration")
        self.assertEqual((f["code"],n["code"]),("1","1"))
        self.assertRegex(f["revision"],r"^[0-9a-f]{64}$");self.assertEqual(f["revision"],n["revision"])
        self.assertEqual(f["data"]["wan_input"],"REJECT")
        self.assertEqual(n["data"]["runtime_verified"],"false")
        args=dict(drop_invalid="1",syn_flood="1",revision=f["revision"],confirmation="SAVE_FIREWALL_DEFAULTS")
        self.denied("set_fw_setting",args|{"prohibit_wan_ping":"1"})
        self.denied("set_fw_setting",args|{"revision":"0"*64})
        self.failflag.touch();self.denied("set_fw_setting",args)
        self.ok("set_fw_setting",args)
        f=self.read_status("get_fw_setting")
        self.assertEqual((f["data"]["drop_invalid"],f["data"]["syn_flood"],f["data"]["wan_input"]),("1","1","REJECT"))
        args=dict(status="1",revision=f["revision"],confirmation="SAVE_SOFTWARE_OFFLOAD")
        self.failflag.touch();self.denied("set_nat_acceleration",args)
        self.ok("set_nat_acceleration",args)
        n=self.read_status("get_nat_acceleration")
        self.assertEqual((n["data"]["status"],n["data"]["hardware_configured"],n["data"]["runtime_verified"]),("1","0","false"))
        self.denied("set_nat_acceleration",args)
        self.ok("set_nat_acceleration",dict(status="0",revision=n["revision"],confirmation="SAVE_SOFTWARE_OFFLOAD"))
        block=self.call("setMacBlock",addresses="02:00:00:00:00:01",revision=self.revision(),confirmation="SAVE_MAC_BLOCK")
        self.assertTrue(block["ok"],block)
        self.denied("set_nat_acceleration",args|dict(revision=self.revision()))
        self.assertEqual(self.uci("get","firewall.wan.input").stdout.strip(),"REJECT")
        self.assertEqual(self.uci("get","firewall.external_rule.dest_port").stdout.strip(),"443")
        print("EXACT_FIREWALL_DEFAULTS=4/4; NATIVE_UCI_ROLLBACK=PASS; WAN_POLICY_PRESERVED=PASS; RUNTIME_NOT_VERIFIED")
    def test_firewall_default_gateway_denials(self):
        before=self.firewall.read_bytes()
        for op in ("get_fw_setting","get_nat_acceleration"):
            for kw in ({"HTTPS":"off"},{"HTTP_X_OEM_SESSION":""},{"DENY":"read"},{"REQUEST_METHOD":"POST"},{"QUERY_STRING":"op="+op+"&op="+op}):
                self.assertIn(self.read_status(op,**kw)["code"],("-1","-4"))
                self.assertEqual(self.firewall.read_bytes(),before)
        for op,body in (("set_fw_setting",dict(drop_invalid="1",syn_flood="1",revision=self.revision(),confirmation="SAVE_FIREWALL_DEFAULTS")),("set_nat_acceleration",dict(status="1",revision=self.revision(),confirmation="SAVE_SOFTWARE_OFFLOAD"))):
            method="setDefaults" if op=="set_fw_setting" else "setOffload"
            for kw in ({"HTTPS":"off"},{"HTTP_X_OEM_SESSION":""},{"DENY":"write"},{"DENY":method},{"REQUEST_METHOD":"GET"}):
                self.denied(op,body,**kw)
        print("EXACT_FIREWALL_DEFAULTS_AUTH=PASS; NO_LIVE_ROUTER=YES")
