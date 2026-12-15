"""Exact staged authenticated STA inventory, credential redaction and dashboard mapping.

Synthetic UCI/netifd provider; native libubox serialization, no actual router
access or RF association. Does not establish legacy status-page or write parity.
"""
import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
ROOT=Path(__file__).resolve().parents[2]
PREFIX=Path(os.environ.get("VECI_LIBUBOX_PREFIX",""))
STAGE=os.environ.get("VECI_TEST_OEM_STAGED")
PROOF=os.environ.get("VECI_TEST_OEM_STAGE_PROOF")

@unittest.skipUnless(STAGE and PROOF and (PREFIX/"bin/jshn").is_file(),"exact stage and native libubox required")
class UplinkReadExact(unittest.TestCase):
    def setUp(self):
        self.pkg=Path(STAGE)
        self.assertTrue(matches_package(self.pkg,json.loads(Path(PROOF).read_text())))

    def test_native_gateway_and_dashboard_inventory(self):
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
elif a[:5]==["-t","3","call","network.interface.wwan","status"]:print(os.environ["LIVE"])
else:sys.exit(97)
''')
            cmd("uci",'''#!/bin/sh
case "$2:$3" in
 show:wireless)
   case "${PROFILE:-named}" in
    none) :;;
    anonymous) echo "wireless.@wifi-iface[1].mode='sta'";;
    multiple) printf '%s\\n' "wireless.sta.mode='sta'" "wireless.other.mode='sta'";;
    *) printf '%s\\n' "wireless.sta.mode='sta'" "wireless.sta.key='PRIVATE_FIXTURE_ONLY'";;
   esac;;
 get:wireless.sta.device) echo radio0;;
 get:wireless.sta.network) echo "${BIND:-wwan}";;
 get:wireless.sta.disabled) echo "${DISABLED:-0}";;
 get:wireless.sta.ssid) echo "Lab uplink";;
 get:wireless.sta.bssid) echo "02:00:00:00:00:01";;
 get:wireless.sta.encryption) echo psk2;;
 get:*.key) echo forbidden > "$KEY_PROBE"; echo PRIVATE_FIXTURE_ONLY;;
 *) exit 1;;
esac
''')
            cmd("cat",'''#!/bin/sh
case "$1" in
 /sys/class/net/wlan0/statistics/rx_bytes) echo 123;;
 /sys/class/net/wlan0/statistics/tx_bytes) echo 456;;
 /sys/class/net/*) exit 1;;
 *) exec /bin/cat "$@";;
esac
''')
            cmd("jsonfilter",'''#!/usr/bin/env python3
import json,sys
try:
 v=json.load(sys.stdin);q=sys.argv[2]
 if q=='@["ipv4-address"][0].address':value=v["ipv4-address"][0]["address"]
 else:value=v[q.removeprefix("@.")]
 if isinstance(value,(dict,list)):sys.exit(1)
 print(str(value).lower() if isinstance(value,bool) else value)
except (KeyError,TypeError,ValueError,IndexError):sys.exit(1)
''')
            live={"up":True,"proto":"dhcp","l3_device":"wlan0","ipv4-address":[{"address":"192.0.2.2"}],"uptime":10}
            env=dict(os.environ,PATH=str(d)+":"+str(PREFIX/"bin")+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(PREFIX/"lib"),
                HTTPS="on",REQUEST_METHOD="GET",HTTP_X_OEM_SESSION="a"*32,KEY_PROBE=str(d/"key-probe"),LIVE=json.dumps(live))
            def call(op,**kw):
                p=subprocess.run(["busybox","ash",str(gateway)],env=env|{"QUERY_STRING":"op="+op}|kw,capture_output=True,text=True,timeout=8)
                self.assertEqual(p.returncode,0,p.stderr)
                header,body=p.stdout.split("\n\n",1)
                self.assertIn("Cache-Control: no-store",header)
                self.assertNotIn("PRIVATE_FIXTURE_ONLY",body)
                self.assertFalse((d/"key-probe").exists())
                return json.loads(body)
            op="get_wifi_apclient_config"
            config=call(op)
            for key,val in {"code":"1","ssid":"Lab uplink","apclient_wifiname":"Lab uplink","enabled":"1","key":"","configuration_supported":"0","apclient_ip":"192.0.2.2","apclient_rx":"123","apclient_tx":"456","apclient_uptime":"10"}.items():
                self.assertEqual(config[key],val,key)
            self.assertEqual(call("get_wifi_apclient_status"),config)
            for kw in ({"DISABLED":"1"},{"LIVE":json.dumps(dict(live,up=False))},{"LIVE":json.dumps(dict(live,proto="static"))},{"PROFILE":"none"}):
                v=call(op,**kw)
                self.assertEqual(v["code"],"1")
                for k in ("apclient_ip","apclient_rx","apclient_tx","apclient_uptime"):self.assertEqual(v[k],"",k)
            for kw in ({"PROFILE":"anonymous"},{"PROFILE":"multiple"},{"BIND":"lan"},{"DISABLED":"invalid"}):
                self.assertEqual(call(op,**kw)["code"],"-4")
            for kw in ({"HTTPS":"off"},{"HTTP_X_OEM_SESSION":""},{"DENY":"1"},{"REQUEST_METHOD":"POST"},{"QUERY_STRING":"op="+op+"&op="+op}):
                v=call(op,**kw);self.assertIn(v["code"],("-1","-4"));self.assertNotIn("ssid",v)
            # Supply the actual CGI response, rather than a fabricated UI object.
            fixture=d/"actual.json";fixture.write_text(json.dumps(config))
            js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8'),a=s.indexOf('get_home_info:function(t)'),b=s.indexOf('},created:function()',a);
assert(a>=0&&b>a);assert(s.includes('this.apclient.apclient_wifiname'));
const m=vm.runInNewContext('({'+s.slice(a,b)+'})');
const actual=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
let resolve,reject;
const t={resp:{},wifi2:{},apclient:{},$req:{get(url){assert.equal(url,'/cgi-bin/webapi?op=home_json');return new Promise((r,j)=>{resolve=r;reject=j})}}};
const tick=()=>new Promise(r=>setImmediate(r));
const home=sta=>({home:{get_lan_config:{data:{}},get_wan_config:{data:{}},get_network_topology:{port:[],internet:'wifi'},get_system_status:{},get_wan_traffic:{},getWiFi2:{code:'-4'},getWiFi5:{supported:false},get_module_signal:{data:[]},get_wifi_apclient_config:sta}});
(async()=>{
 m.get_home_info.call(t);resolve(home(actual));await tick();assert.equal(t.apclient.apclient_wifiname,'Lab uplink');assert.equal(t.apclient.key,'');
 m.get_home_info.call(t);resolve(home({code:'-4',apclient_wifiname:'old'}));await tick();assert.equal(Object.keys(t.apclient).length,0);
 m.get_home_info.call(t);resolve(home(actual));await tick();assert.equal(t.apclient.apclient_wifiname,'Lab uplink');
 m.get_home_info.call(t);reject(Error('offline'));await tick();assert.equal(Object.keys(t.apclient).length,0);
 console.log('EXACT_UPLINK_DASHBOARD_MAPPING=PASS; STALE_OBSERVATION_CLEARED=PASS');
})().catch(e=>{console.error(e);process.exit(1)});
"""
            p=subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(self.pkg/"files/www/assets/js/home.5db31f8c.js"),str(fixture)],capture_output=True,text=True,timeout=12)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            self.assertIn("EXACT_UPLINK_DASHBOARD_MAPPING=PASS",p.stdout)
            print(p.stdout.strip())
            print("EXACT_UPLINK_READ=PASS; NATIVE_JSON=PASS; CREDENTIAL_REDACTED=PASS; NO_LIVE_ROUTER=YES")
