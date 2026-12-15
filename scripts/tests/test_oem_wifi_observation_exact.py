"""Actual staged Wi-Fi read and dashboard failure contract, no live router."""
import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
ROOT=Path(__file__).resolve().parents[2]
PREFIX=Path(os.environ.get("VECI_LIBUBOX_PREFIX",""))
STAGE=os.environ.get("VECI_TEST_OEM_STAGED")
PROOF=os.environ.get("VECI_TEST_OEM_STAGE_PROOF")
@unittest.skipUnless(STAGE and PROOF and (PREFIX/"bin/jshn").is_file(),"exact stage and native libubox required")
class WifiObservationExact(unittest.TestCase):
 def setUp(self):
  self.pkg=Path(STAGE)
  self.assertTrue(matches_package(self.pkg,json.loads(Path(PROOF).read_text())))
 def test_authenticated_native_wifi_read(self):
  with tempfile.TemporaryDirectory() as td:
   d=Path(td)
   def cmd(n,s):
    p=d/n;p.write_text(s);p.chmod(0o700)
   jshn=str(PREFIX/"share/libubox/jshn.sh")
   adapter=d/"adapter"
   adapter.write_text((self.pkg/"files/usr/libexec/oem-updated/read-only-adapter").read_text().replace("/usr/share/libubox/jshn.sh",jshn))
   cmd("adapter-wrapper",'#!/bin/sh\nexec "'+shutil.which("busybox")+'" ash "'+str(adapter)+'" "$@"\n')
   gateway=d/"gateway"
   gateway.write_text((self.pkg/"files/www/cgi-bin/webapi").read_text().replace("/usr/share/libubox/jshn.sh",jshn).replace("/usr/libexec/oem-updated/read-only-adapter",str(d/"adapter-wrapper")).replace("/usr/libexec/oem-updated/write-adapter",str(d/"never-write")))
   cmd("ubus",'''#!/usr/bin/env python3
import json,os,sys
a=sys.argv[1:]
if a[:5]==["-t","3","call","session","access"]:
 q=json.loads(a[5]);assert q["object"]=="oem.updated" and q["function"]=="read"
 print(json.dumps({"access":os.getenv("DENY")!="1"}))
elif a[:5]==["-t","3","call","veci.v2.wifi","info"]:print(os.environ["INFO"])
elif a[:5]==["-t","3","call","veci.v2.wifi","status"]:print(os.environ["STATUS"])
elif a[:5]==["-t","3","call","veci.v2.wifi","uplinkStatus"]:print(os.environ["UPLINK"])
elif a[:5]==["-t","3","call","network.wireless","status"]:print("{}")
else:sys.exit(97)
''')
   cmd("uci",'''#!/bin/sh
case "$*" in
 "-q get wireless.radio0.htmode") echo HT20;;
 "-q get wireless.default_radio0.ssid") echo Lab;;
 "-q get wireless.radio0.disabled") echo "$RADIO";;
 "-q get wireless.default_radio0.disabled") echo "$AP";;
 "-q get wireless.radio0.country") echo ID;;
 *".key") echo "forbidden" > "$KEY_PROBE"; echo NEVER_RETURN_FIXTURE;;
 *) exit 1;;
esac
''')
   cmd("jsonfilter",'''#!/usr/bin/env python3
import json,sys
try:
 v=json.load(sys.stdin);q=sys.argv[2].removeprefix("@.")
 if q.endswith("[*]"):
  for item in v[q[:-3]]:print(item)
 else:
  value=v[q]
  if isinstance(value,(dict,list)):sys.exit(1)
  print(str(value).lower() if isinstance(value,bool) else value)
except (KeyError,TypeError,ValueError,IndexError):sys.exit(1)
''')
   env=dict(os.environ,PATH=str(d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(PREFIX/"lib"),
    HTTPS="on",REQUEST_METHOD="GET",HTTP_X_OEM_SESSION="a"*32,
    RADIO="0",AP="0",KEY_PROBE=str(d/"key-probe"),
    INFO=json.dumps(dict(ok=True,encryption="psk2",access="disable",addresses=[],key="NEVER_RETURN_FIXTURE")),
    STATUS=json.dumps(dict(ok=True,configured_visible=True,configured_channel="auto")),
    UPLINK=json.dumps(dict(ok=True,enabled=True)))
   def call(**kw):
    p=subprocess.run(["busybox","ash",str(gateway)],env=env|{"QUERY_STRING":"op=getWiFi2"}|kw,capture_output=True,text=True,timeout=8)
    self.assertEqual(p.returncode,0,p.stderr)
    header,body=p.stdout.split("\n\n",1)
    self.assertIn("Cache-Control: no-store",header)
    self.assertNotIn("NEVER_RETURN_FIXTURE",body)
    self.assertFalse((d/"key-probe").exists())
    return json.loads(body)
   v=call()
   self.assertEqual((v["code"],v["ssid"],v["key"],v["channel"],v["enabled"],v["ApCliEnable"],v["uplink_connection_verified"]),("1","Lab","","0","1","1","false"))
   self.assertEqual(v["maclist"],[])
   self.assertEqual(call(RADIO="1")["enabled"],"0")
   self.assertEqual(call(AP="1")["enabled"],"0")
   self.assertEqual(call(UPLINK='{"ok":false}')["ApCliEnable"],"")
   for kw in ({"RADIO":"10"},{"INFO":'{"ok":false}'},{"STATUS":'{"ok":false}'},{"STATUS":'{"ok":true,"configured_visible":true,"configured_channel":"36"}'}):
    self.assertEqual(call(**kw)["code"],"-4")
   for kw in ({"HTTPS":"off"},{"HTTP_X_OEM_SESSION":""},{"DENY":"1"},{"REQUEST_METHOD":"POST"},{"QUERY_STRING":"op=getWiFi2&op=getWiFi2"}):
    x=call(**kw);self.assertIn(x["code"],("-1","-4"));self.assertNotIn("ssid",x)
   print("EXACT_WIFI2_READ=PASS; NATIVE_JSON=PASS; KEY_NOT_READ=PASS; NO_LIVE_ROUTER=YES")
 def test_dashboard_clears_failed_wifi_observations(self):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('get_home_info:function(t)'),b=s.indexOf('},created:function()',a);
assert(a>=0&&b>a);const m=vm.runInNewContext('({'+s.slice(a,b)+'})');
let resolve,reject,count=0;
const t={resp:{},wifi2:{},apclient:{},$req:{get(url){assert.equal(url,'/cgi-bin/webapi?op=home_json');count++;return new Promise((r,j)=>{resolve=r;reject=j})}}};
const tick=()=>new Promise(r=>setImmediate(r));
const home=(wifi,sta)=>({home:{get_lan_config:{data:{}},get_wan_config:{data:{}},get_network_topology:{port:[],internet:'unknown'},get_system_status:{cpu_usage:'95'},get_wan_traffic:{rx:'0',tx:'0'},getWiFi2:wifi,getWiFi5:{supported:false},get_module_signal:{data:[]},get_wifi_apclient_config:sta}});
(async()=>{
 m.get_home_info.call(t);m.get_home_info.call(t);assert.equal(count,1);
 resolve(home({code:'1',ssid:'Lab',enabled:'1',key:''},{code:'1',ssid:'Uplink',enabled:'1'}));await tick();
 assert.equal(t.wifi2.ssid,'Lab');assert.equal(t.apclient.ssid,'Uplink');assert.equal(t._oemPolling,false);
 m.get_home_info.call(t);reject(Error('offline'));await tick();
 assert.equal(Object.keys(t.wifi2).length,0);assert.equal(Object.keys(t.apclient).length,0);assert.equal(t._oemPolling,false);
 m.get_home_info.call(t);resolve(home({code:'-4',ssid:'stale'},{code:'-4',ssid:'stale'}));await tick();
 assert.equal(Object.keys(t.wifi2).length,0);assert.equal(Object.keys(t.apclient).length,0);
 m.get_home_info.call(t);resolve(home({code:'1',ssid:'Recovered'},{code:'1',ssid:'Recovered'}));await tick();
 assert.equal(t.wifi2.ssid,'Recovered');assert.equal(t.apclient.ssid,'Recovered');
 console.log('EXACT_DASHBOARD_WIFI_FAILURE=PASS; STALE_OBSERVATIONS_CLEARED=PASS');
})().catch(e=>{console.error(e);process.exit(1)});
"""
  p=subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(self.pkg/"files/www/assets/js/home.5db31f8c.js")],capture_output=True,text=True,timeout=12)
  self.assertEqual(p.returncode,0,p.stdout+p.stderr);self.assertIn("STALE_OBSERVATIONS_CLEARED=PASS",p.stdout);print(p.stdout.strip())
