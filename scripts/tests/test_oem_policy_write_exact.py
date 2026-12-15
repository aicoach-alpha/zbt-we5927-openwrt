"""Exact staged gateway/adapter, isolated native libuci firewall provider.
No host firewall mutation or real packet enforcement claim.
"""
import hashlib,json,os,re,subprocess,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
from test_owner_firewall_native_acceptance import NativeFirewallAcceptance,LIBUBOX
STAGE=os.getenv("VECI_TEST_OEM_STAGED");PROOF=os.getenv("VECI_TEST_OEM_STAGE_PROOF")
@unittest.skipUnless(STAGE and PROOF,"exact stage required")
class PolicyWriteExact(NativeFirewallAcceptance):
    def setUp(self):
        super().setUp()
        pkg=Path(STAGE);self.assertTrue(matches_package(pkg,json.loads(Path(PROOF).read_text())))
        d=self.root;jshn=str(Path(LIBUBOX)/"share/libubox/jshn.sh")
        def cmd(n,s):
            p=d/n;p.write_text(s);p.chmod(0o700)
        (d/"adapter").write_text((pkg/"files/usr/libexec/oem-updated/write-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn))
        cmd("adapter-wrapper",'#!/bin/sh\nexec busybox ash "'+str(d/"adapter")+'" "$@"\n')
        self.gateway=d/"gateway"
        self.gateway.write_text((pkg/"files/www/cgi-bin/webapi").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/oem-updated/write-adapter",str(d/"adapter-wrapper")).replace("/usr/libexec/oem-updated/read-only-adapter",str(d/"never-read")))
        cmd("jsonfilter",'''#!/usr/bin/env python3
import json,re,sys
try:
 a=sys.argv[1:];v=json.loads(a[a.index("-s")+1]) if "-s" in a else json.load(sys.stdin)
 for k,i in re.findall(r'\.([a-zA-Z0-9_]+)|\[([0-9]+)\]',a[a.index("-e")+1]):v=v[k] if k else v[int(i)]
 if v is None or isinstance(v,(list,dict)):sys.exit(1)
 print(str(v).lower() if isinstance(v,bool) else v)
except (ValueError,KeyError,IndexError,TypeError):sys.exit(1)
''')
        cmd("ubus",'''#!/usr/bin/env python3
import json,os,sys,subprocess
a=sys.argv[1:]
if a[:5]==["-t","3","call","session","access"]:
 q=json.loads(a[5]);assert q["object"] in ("oem.updated","veci.v2.firewall")
 print(json.dumps({"access":os.getenv("DENY") not in (q["function"],"all")}))
elif a[:4]==["-t","20","call","veci.v2.firewall"] and a[4] in ("status","aclStatus","parentStatus","saveAcl","saveParent","setMacBlock","setDmz","addForward","deleteForward"):
 p=subprocess.run(["busybox","ash",os.environ["PROVIDER"],"call",a[4]],input=a[5],text=True,capture_output=True,timeout=12)
 sys.stdout.write(p.stdout);sys.stderr.write(p.stderr);sys.exit(p.returncode)
else:sys.exit(97)
''')
        self.env.update(PROVIDER=str(self.program),HTTPS="on",REQUEST_METHOD="POST",HTTP_X_OEM_SESSION="a"*32,CONTENT_TYPE="application/json")
    def gateway_call(self,op,body,**kw):
        raw=json.dumps(body,separators=(",",":"))
        p=subprocess.run(["busybox","ash",str(self.gateway)],input=raw,env=self.env|{"QUERY_STRING":"op="+op,"CONTENT_LENGTH":str(len(raw.encode()))}|kw,capture_output=True,text=True,timeout=25)
        self.assertEqual(p.returncode,0,p.stderr)
        head,raw=p.stdout.split("\n\n",1);self.assertIn("Cache-Control: no-store",head)
        return json.loads(raw)
    def ok(self,op,body):
        result=self.gateway_call(op,body);self.assertEqual(result["code"],"1",result);return result
    def denied(self,op,body,**kw):
        before=self.firewall.read_bytes();result=self.gateway_call(op,body,**kw)
        self.assertIn(result["code"],("-1","-4"),result);self.assertEqual(self.firewall.read_bytes(),before)
    def revision(self,method="status"):
        return self.call(method)["revision"]
    def test_owned_acl_and_schedule_crud(self):
        for kind,read,save,delete in (("acl","aclStatus","SAVE_LAN_ACL","DELETE_LAN_ACL"),("parents_ctrl","parentStatus","SAVE_PARENT_SCHEDULE","DELETE_PARENT_SCHEDULE")):
            op="set_"+kind+"_rule";toggle="set_"+kind+"_status"
            body=dict(slot="1",mac="02:00:00:00:00:01",enabled="1",action="save",revision=self.revision(read),confirmation=save)
            if kind=="parents_ctrl":body.update(start_time="08:00:00",stop_time="09:00:00",weekdays="Monday Friday")
            self.ok(op,body)
            self.assertEqual(self.call(read)["rules"][0]["enabled"],"1")
            self.denied(op,body)
            args=dict(slot="1",enabled="0",revision=self.revision(read),confirmation=save)
            self.failflag.touch();self.denied(toggle,args)
            self.ok(toggle,args)
            row=self.call(read)["rules"][0];self.assertEqual(row["enabled"],"0");self.assertEqual(row["mac"],body["mac"])
            if kind=="parents_ctrl":self.assertEqual((row["start_time"],row["stop_time"],row["weekdays"],row["timezone"]),("08:00:00","09:00:00","Monday Friday","UTC"))
            self.ok(op,dict(slot="1",action="delete",revision=self.revision(read),confirmation=delete))
            self.assertEqual(self.call(read)["rules"],[])
        print("EXACT_ACL_PARENT_WRITES=4/4; NATIVE_UCI_ROLLBACK=PASS; PACKET_ENFORCEMENT_NOT_VERIFIED")
    def test_mac_list_and_client_preserve_other_entries(self):
        a="02:00:00:00:00:01";b="02:00:00:00:00:02"
        body=dict(revision=self.revision(),confirmation="SAVE_MAC_BLOCK",mac_blacklist=[a])
        self.ok("set_mac_blacklist",body);self.denied("set_mac_blacklist",body)
        req=dict(macaddr=b,operation="REJECT",confirmation="BLOCK_CLIENT",revision=self.revision())
        self.failflag.touch();self.denied("set_wifi_client",req)
        self.ok("set_wifi_client",req);self.assertEqual(self.call("status")["blocked_macs"],[a,b])
        self.ok("set_wifi_client",req|dict(revision=self.revision()))
        self.ok("set_wifi_client",dict(macaddr=b,operation="ACCEPT",confirmation="UNBLOCK_CLIENT",revision=self.revision()))
        self.assertEqual(self.call("status")["blocked_macs"],[a])
        self.ok("set_mac_blacklist",dict(revision=self.revision(),confirmation="SAVE_MAC_BLOCK",mac_blacklist=[]))
        self.assertEqual(self.call("status")["blocked_macs"],[])
        print("EXACT_MAC_CLIENT_WRITES=2/2; OTHER_MACS_PRESERVED=PASS; NATIVE_UCI_ROLLBACK=PASS")
    def test_dmz_and_dnat_owned_rules(self):
        dmz=dict(enabled="1",ipaddr="192.168.1.22",sport="1-65535",confirmation="ENABLE_DMZ_192.168.1.22")
        self.failflag.touch();self.denied("set_dmz",dmz)
        self.ok("set_dmz",dmz);self.assertEqual(self.call("status")["dmz_destination"],"192.168.1.22")
        self.ok("set_dmz",dict(enabled="0",confirmation="DISABLE_DMZ"))
        self.assertEqual(self.call("status")["dmz_destination"],"")
        f=dict(action="ADD_FORWARD",src_dport="8082",dest_port="80",proto="tcp",dest_ip="192.168.1.22",src="wan",dest="lan",enabled="1",confirmation="FORWARD_8082")
        self.failflag.touch();self.denied("set_redirect_dnat",f)
        self.ok("set_redirect_dnat",f)
        self.denied("set_redirect_dnat",dict(action="DELETE_FORWARD",name="external_rule",confirmation="DELETE_external_rule"))
        self.ok("set_redirect_dnat",dict(action="DELETE_FORWARD",name="veci_port_tcp_8082",confirmation="DELETE_veci_port_tcp_8082"))
        self.assertEqual(self.uci("-q","get","firewall.external_rule.dest_port").stdout.strip(),"443")
        self.assertEqual(self.uci("-q","get","firewall.wan.input").stdout.strip(),"REJECT")
        print("EXACT_DMZ_DNAT_WRITES=2/2; FOREIGN_RULE_AND_WAN_POLICY_PRESERVED=PASS; NATIVE_UCI_ROLLBACK=PASS")
    def test_gateway_and_provider_denials(self):
        body=dict(revision=self.revision(),confirmation="SAVE_MAC_BLOCK",mac_blacklist=["02:00:00:00:00:01"])
        for kw in ({"HTTPS":"off"},{"REQUEST_METHOD":"GET"},{"HTTP_X_OEM_SESSION":""},{"DENY":"read"},{"DENY":"write"},{"DENY":"setMacBlock"},{"QUERY_STRING":"op=set_mac_blacklist&op=set_mac_blacklist"},{"CONTENT_LENGTH":"2049"}):
            self.denied("set_mac_blacklist",body,**kw)
        self.denied("set_mac_blacklist",body|{"confirmation":"wrong"})
        print("EXACT_POLICY_WRITE_DENIALS=PASS; NO_LIVE_ROUTER=YES")
