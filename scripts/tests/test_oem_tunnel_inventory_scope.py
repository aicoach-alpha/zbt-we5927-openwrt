"""Passive optional-profile counts in the exact OEM stage.

No tunnel setup, activation, traffic or real network access is performed.
"""
import json,os,subprocess,tempfile,unittest
from pathlib import Path
from exact_stage_receipt import matches_package
import test_oem_network_reads as network_fixtures
import test_oem_module_status as fixtures

ROOT=Path(__file__).resolve().parents[2]
OPS=("get_n2n_status","get_ss_dns","get_ss_redir","get_ss_tunnel_info")
PREFIX=os.environ.get("VECI_LIBUBOX_PREFIX","")

@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class TunnelStage(unittest.TestCase):
    def test_read_only_routes_and_visible_inventory(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        proof=json.loads((ROOT/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
        self.assertTrue(matches_package(pkg,proof))
        html=(pkg/"files/www/oem-tools/index.html").read_text()
        self.assertEqual(html.count('id="tunnel-refresh"'),1)
        self.assertIn('href="#tunnel-refresh"',html)
        self.assertIn('id="tunnel-result"',html)
        self.assertIn("Configured profiles do not prove working tunnels.",html)
        for dest,source in (("www/cgi-bin/webapi","backend/webapi"),("usr/libexec/oem-updated/read-only-adapter","backend/read-only-adapter.sh"),("www/oem-tools/tools.js","frontend/tools.js")):
            self.assertEqual((pkg/"files"/dest).read_bytes(),(ROOT/"rebuild/oem-updated"/source).read_bytes())
        f=fixtures.ModuleStatus();f.setUp();self.addCleanup(f.doCleanups)
        for op in OPS:
            q={"QUERY_STRING":"op="+op}
            self.assertIn("ADAPTER_CALLED:"+op,f.run_script("gateway",**q).stdout)
            for args in ({"REQUEST_METHOD":"POST"},{"HTTP_X_OEM_SESSION":""},{"PERMIT":"false"}):
                r=f.run_script("gateway",**q,**args).stdout
                self.assertNotIn("ADAPTER_CALLED",r)
                self.assertIn("method refused" if "REQUEST_METHOD" in args else "access denied",r)

    def test_inventory_ui_executes_get_only_and_clears_on_session_change(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const s=fs.readFileSync(process.argv[1],'utf8');
const a=s.indexOf('async function oem('),b=s.indexOf("el('dhcp-refresh').onclick",a);
const c=s.indexOf("el('tunnel-refresh').onclick"),d=s.indexOf("el('mesh-refresh').onclick",c);
assert(a>=0&&b>a&&c>=0&&d>c);
const elems={},calls=[];
const el=id=>elems[id]??=( {disabled:false,textContent:''} );
let release,hold=false,failed=false;
const ctx=vm.createContext({el,sid:'fixture-session',fetch:async (url,opt)=>{
 calls.push([url,opt.method,opt.headers['X-OEM-Session']]);
 assert.equal(opt.method,'GET');assert.equal(opt.body,undefined);
 if(hold)await new Promise(r=>release=r);
 return {ok:true,json:async()=>failed?{code:'-4',reason:'unavailable'}:{code:'1',state:'configured',profile_count:2}};
}});
vm.runInContext(s.slice(a,b)+s.slice(c,d),ctx);
(async()=>{
 const run=el('tunnel-refresh').onclick;
 await run();assert.equal(calls.length,4);
 assert.deepEqual(calls.map(x=>x[0].split('op=')[1]),['get_n2n_status','get_ss_dns','get_ss_redir','get_ss_tunnel_info']);
 assert.equal((el('tunnel-result').textContent.match(/runtime not verified/g)||[]).length,4);
 failed=true;await run();assert.equal((el('tunnel-result').textContent.match(/inventory unavailable/g)||[]).length,4);
 failed=false;hold=true;const pending=run();await Promise.resolve();
 const n=calls.length;await run();assert.equal(calls.length,n);
 ctx.sid='replacement-session';release();await pending;
 assert.equal(el('tunnel-result').textContent,'');assert(!el('tunnel-refresh').disabled);
 ctx.sid='';await run();assert.equal(calls.length,n);
})().catch(e=>{console.error(e);process.exit(1)});
"""
        subprocess.run(["node","--unhandled-rejections=strict","-e",js,str(pkg/"files/www/oem-tools/tools.js")],check=True,timeout=10)

@unittest.skipUnless(Path(PREFIX,"bin/jshn").is_file(),"native libubox required")
class NativeInventory(unittest.TestCase):
    def test_public_profile_inventory_serialization(self):
        f=network_fixtures.NetworkReads();f.setUp();self.addCleanup(f.doCleanups)
        cfg=f.d/"ss-config";adapter=f.d/"adapter"
        adapter.write_text(adapter.read_text().replace(str(f.d/"jshn"),str(Path(PREFIX,"share/libubox/jshn.sh"))).replace("/etc/config/shadowsocks-libev",str(cfg)))
        (f.d/"jshn").unlink()
        f.cmd("uci",'''#!/bin/sh
case "$2:$3" in
 show:network)
 [ "$EMPTY" = 1 ] || printf "%s\\n" "network.vpn0.proto='n2n'" "network.vpn0.key='fixture-secret'"
 exit 0;;
 get:network.vpn0) echo interface;;
 get:network.vpn0.auto) echo 0;;
 get:network.vpn0.key) echo fixture-secret;;
 show:shadowsocks-libev) printf '%s\\n' 'shadowsocks-libev.dns=ss_tunnel' 'shadowsocks-libev.other=ss_tunnel' 'shadowsocks-libev.redirect=ss_redir' "shadowsocks-libev.server.password='fixture-secret'";;
 get:*.disabled) echo "${DISABLED:-1}";;
 get:*.mode) echo tcp_only;;
 get:*.local_port) echo 5353;;
 *) exit 1;;
esac
''')
        f.cmd("ubus",'#!/bin/sh\nprintf "%s" "$NATIVE"\n')
        def call(op,**env):
            r=subprocess.run(["bash",str(adapter),op],env=dict(os.environ,PATH=str(f.d)+":"+str(Path(PREFIX,"bin"))+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(Path(PREFIX,"lib")),EMPTY="0",NATIVE=json.dumps({"proto":"n2n","up":False,"ipv4-address":[{"address":"192.0.2.2"}]}))|env,text=True,capture_output=True,timeout=5)
            self.assertTrue(r.stdout,r.stderr)
            self.assertNotIn("fixture-secret",r.stdout)
            return json.loads(r.stdout)
        self.assertEqual(call("get_n2n_status",EMPTY="1")["profile_count"],0)
        n=call("get_n2n_status")
        self.assertEqual((n["code"],n["state"],n["profile_count"],n["configuration_supported"]),("1","configured",1,"0"))
        self.assertEqual(n["data"][0]["runtime"],"down")
        self.assertEqual(n["data"][0]["n2n_ip"],"")
        self.assertEqual(n["data"][0]["tunnel_verified"],"false")
        for op,count in zip(OPS[1:],(1,1,2)):
            if cfg.exists():cfg.unlink()
            self.assertEqual(call(op)["state"],"absent")
            cfg.touch()
            r=call(op)
            self.assertEqual((r["code"],r["profile_count"],r["runtime"],r["configuration_supported"]),("1",count,"unknown","0"))
            self.assertTrue(all(x["enabled"]=="0" for x in r["data"]))
            self.assertEqual(call(op,DISABLED="bad")["code"],"-4")
