"""Exact staged gateway through real UCI providers; no RF or host service action."""
import json,os,subprocess,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
from test_oem_wwan_native import WwanNative,SOURCE
from test_oem_native_guest import NativeGuest
STAGE=os.getenv("VECI_TEST_OEM_STAGED");PROOF=os.getenv("VECI_TEST_OEM_STAGE_PROOF")
PREFIX=Path(os.environ.get("VECI_LIBUBOX_PREFIX",""))
class GatewayMixin:
    def prepare_gateway(self,object_name,methods):
        self.assertTrue(STAGE and PROOF and (PREFIX/"bin/jshn").is_file())
        pkg=Path(STAGE);self.assertTrue(matches_package(pkg,json.loads(Path(PROOF).read_text())))
        d=self.d;jshn=str(PREFIX/"share/libubox/jshn.sh")
        p=d/"rpc";p.write_text(p.read_text().replace(str(d/"jshn"),jshn))
        self.env.update(PATH=str(d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(PREFIX/"lib"),PROVIDER=str(p),NATIVE_OBJECT=object_name,METHODS=" ".join(methods),HTTPS="on",REQUEST_METHOD="POST",HTTP_X_OEM_SESSION="a"*32,CONTENT_TYPE="application/json")
        (d/"adapter").write_text((pkg/"files/usr/libexec/oem-updated/write-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn))
        self.cmd("adapter-wrapper",'#!/bin/sh\nexec busybox ash "'+str(d/"adapter")+'" "$@"\n')
        self.gateway=d/"gateway"
        self.gateway.write_text((pkg/"files/www/cgi-bin/webapi").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/oem-updated/write-adapter",str(d/"adapter-wrapper")).replace("/usr/libexec/oem-updated/read-only-adapter",str(d/"never-read")))
        self.cmd("jsonfilter",r'''#!/usr/bin/env python3
import json,re,sys
try:
 a=sys.argv[1:];v=json.loads(a[a.index("-s")+1]) if "-s" in a else json.load(sys.stdin)
 q=a[a.index("-e")+1]
 if q=='@.radio0.interfaces[@.section="default_radio0"].ifname':v=next(x["ifname"] for x in v["radio0"]["interfaces"] if x["section"]=="default_radio0")
 else:
  for k,i in re.findall(r'\.([a-zA-Z0-9_]+)|\[([0-9]+)\]',q):v=v[k] if k else v[int(i)]
 if v is None or isinstance(v,(list,dict)):sys.exit(1)
 print(str(v).lower() if isinstance(v,bool) else v)
except (ValueError,KeyError,IndexError,TypeError,StopIteration):sys.exit(1)
''')
        self.cmd("ubus",'''#!/usr/bin/env python3
import json,os,sys,subprocess
a=sys.argv[1:]
if a[:5]==["-t","3","call","session","access"]:
 q=json.loads(a[5]);assert q["object"] in ("oem.updated",os.environ["NATIVE_OBJECT"])
 print(json.dumps({"access":os.getenv("DENY") not in (q["function"],"all")}))
elif a[:4]==["-t","20","call",os.environ["NATIVE_OBJECT"]] and a[4] in os.environ["METHODS"].split():
 p=subprocess.run(["busybox","ash",os.environ["PROVIDER"],"call",a[4]],input=a[5],text=True,capture_output=True,timeout=12)
 sys.stdout.write(p.stdout);sys.stderr.write(p.stderr);sys.exit(p.returncode)
elif a==["-S","-t","3","call","network.wireless","status","{}"]:print('{"radio0":{"interfaces":[{"section":"default_radio0","ifname":"wlan0"}]}}')
else:sys.exit(97)
''')
        self.cmd("wifi",'#!/bin/sh\ntouch "'+str(d/"radio-called")+'"\nexit 99\n')
    def native(self,method,**body):
        p=subprocess.run(["busybox","ash",str(self.d/"rpc"),"call",method],input=json.dumps(body),env=self.env,capture_output=True,text=True,timeout=15)
        self.assertEqual(p.returncode,0,p.stderr);return json.loads(p.stdout)
    def invoke(self,op,body,**kw):
        raw=json.dumps(body,separators=(",",":"))
        p=subprocess.run(["busybox","ash",str(self.gateway)],input=raw,env=self.env|{"QUERY_STRING":"op="+op,"CONTENT_LENGTH":str(len(raw.encode()))}|kw,capture_output=True,text=True,timeout=25)
        self.assertEqual(p.returncode,0,p.stderr);h,data=p.stdout.split("\n\n",1)
        self.assertIn("Cache-Control: no-store",h);self.assertFalse((self.d/"radio-called").exists())
        for secret in ("FixtureOnly123","LabOnly1234","initial123","NEW_FIXTURE_KEY"):self.assertNotIn(secret,data)
        return json.loads(data)
    def ok(self,op,body):
        r=self.invoke(op,body);self.assertEqual(r["code"],"1",r);return r
    def denied(self,op,body,**kw):
        old={x.name:x.read_bytes() for x in self.cfg.iterdir()}
        r=self.invoke(op,body,**kw);self.assertIn(r["code"],("-1","-4"),r)
        self.assertEqual({x.name:x.read_bytes() for x in self.cfg.iterdir()},old)
@unittest.skipUnless(STAGE and PROOF,"exact stage required")
class RadioWriteExact(GatewayMixin,WwanNative):
    def setUp(self):
        super().setUp()
        p=self.cfg/"wireless";p.write_text(p.read_text()+" option ssid 'Primary AP'\n option encryption 'psk2'\n option key 'initial123'\n option disabled '1'\n")
        self.uci("set","wireless.radio0.channel=1");self.uci("commit","wireless")
        d=self.d;helper=d/"controls"
        helper.write_text((SOURCE.parent/"veci2-wifi-controls").read_text().replace("/sys/class/net/",str(d/"sys")+"/").replace("/usr/share/libubox/jshn.sh",str(PREFIX/"share/libubox/jshn.sh")))
        p=d/"rpc";p.write_text(p.read_text().replace("/usr/libexec/veci2-wifi-controls",str(helper)))
        phy=d/"sys/wlan0/phy80211/name";phy.parent.mkdir(parents=True);phy.write_text("phy0\n")
        self.cmd("iw","#!/bin/sh\n[ \"$*\" = 'phy phy0 info' ] || exit 97\nprintf '%s\\n' '* 2412 MHz [1] (20.0 dBm)' '* 2437 MHz [6] (20.0 dBm)' '* 2462 MHz [11] (disabled)'\n")
        self.prepare_gateway("veci.v2.wifi",("setSsid","setChannel","setAutoChannel","setVisibility","setAuth","setAccess","saveUplink"))
    def test_primary_ap_saves_no_activation(self):
        for body,key,value in (
            (dict(action="SET_SSID",ssid_hex="Fixture AP".encode().hex()),"wireless.default_radio0.ssid","Fixture AP"),
            (dict(action="SET_CHANNEL",channel="6"),"wireless.radio0.channel","6"),
            (dict(action="SET_CHANNEL",channel="0"),"wireless.radio0.channel","auto"),
            (dict(action="HIDE_SSID"),"wireless.default_radio0.hidden","1"),
            (dict(action="SHOW_SSID"),"wireless.default_radio0.hidden","0"),
            (dict(action="SET_AUTH",encryption="psk2",key_hex="NEW_FIXTURE_KEY".encode().hex()),"wireless.default_radio0.key","NEW_FIXTURE_KEY"),
            (dict(action="SET_ACCESS",macfilter="deny",addresses="02:00:00:00:00:01"),"wireless.default_radio0.macfilter","deny")):
            self.ok("setWiFi2",body);self.assertEqual(self.uci("get",key),value)
        for body in (dict(action="SET_CHANNEL",channel="11"),dict(action="SET_AUTH",encryption="none",key_hex="61"*8),dict(action="SET_SSID",ssid_hex="00")):self.denied("setWiFi2",body)
        self.denied("setWiFi2",dict(action="HIDE_SSID"),DENY="setVisibility")
        self.assertEqual(self.uci("get","wireless.default_radio0.disabled"),"1")
        print("EXACT_PRIMARY_AP_WRITE=PASS; NATIVE_UCI=PASS; NO_RF_ACTIVATION")
    def test_uplink_existing_profile_startup_only(self):
        v=self.native("uplinkStatus")
        self.assertTrue(self.native("provisionWwan",revision=v["revision"],confirmation="PROVISION_WWAN_DISABLED")["ok"])
        v=self.native("uplinkStatus")
        self.assertTrue(self.native("saveUplink",revision=v["revision"],confirmation="SAVE_UPLINK_DISABLED",action="save",ssid="Fixture AP",password="FixtureOnly123")["ok"])
        for action,state in (("enable","0"),("disable","1")):
            rev=self.native("uplinkStatus")["revision"];body=dict(action=action,revision=rev,confirmation=action.upper()+"_UPLINK_NEXT_BOOT")
            self.denied("set_wifi_apclient",body|dict(password="new"))
            direct=self.native("saveUplink",**body,password="unexpected")
            self.assertEqual(direct,{"ok":False,"error":"unexpected_credentials"})
            self.denied("set_wifi_apclient",body,DENY="saveUplink")
            self.ok("set_wifi_apclient",body);self.assertEqual(self.uci("get","wireless.veci_uplink.disabled"),state)
            self.denied("set_wifi_apclient",body)
        self.assertEqual(self.uci("get","wireless.veci_uplink.key"),"FixtureOnly123")
        self.assertEqual(self.uci("get","wireless.default_radio0.disabled"),"1")
        print("EXACT_UPLINK_STARTUP_WRITE=PASS; CREDENTIALS_PRESERVED=PASS; CONNECTION_NOT_VERIFIED")
@unittest.skipUnless(STAGE and PROOF,"exact stage required")
class GuestWriteExact(GatewayMixin,NativeGuest):
    def setUp(self):
        super().setUp();self.prepare_gateway("veci.v2.guest",("setNativeStartup",))
    def test_native_guest_startup_only(self):
        v=self.native("status")
        v=self.native("provisionNative",revision=v["revision"],confirmation="PROVISION_GUEST_DISABLED",ssid="Guest Lab",password="LabOnly1234")
        self.assertTrue(v["ok"],v)
        for enabled,disabled,confirm in (("1","0","ENABLE_NATIVE_GUEST_NEXT_BOOT"),("0","1","DISABLE_NATIVE_GUEST_NEXT_BOOT")):
            body=dict(mode="native",revision=self.native("status")["revision"],guest_enabled=enabled,confirmation=confirm)
            self.denied("set_wifi_guest",body|dict(confirmation="wrong"))
            self.denied("set_wifi_guest",body,DENY="setNativeStartup")
            self.ok("set_wifi_guest",body);self.assertEqual(self.uci("get","wireless.veci_guest.disabled"),disabled)
            self.denied("set_wifi_guest",body)
        self.assertEqual(self.uci("get","wireless.veci_guest.isolate"),"1")
        self.assertIsNone(self.uci("get","firewall.veci_guest_to_lan"))
        print("EXACT_NATIVE_GUEST_STARTUP_WRITE=PASS; NATIVE_UCI=PASS; PACKET_ISOLATION_NOT_VERIFIED")
