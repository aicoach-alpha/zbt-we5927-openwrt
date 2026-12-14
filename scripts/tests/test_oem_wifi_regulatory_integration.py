"""Exercise the exact shared regulatory-read callback, no live Wi-Fi writes."""
import os,subprocess,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"rebuild/oem-updated/frontend/wifi-regulatory-method.js"
NAMES=("chunk-6ddd92d1.596da49b.js","chunk-67c1125f.01200281.js")
JS=r"""
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const text=fs.readFileSync(process.argv[1],'utf8');
const start=text.indexOf('getOptions:async function');
assert(start>=0);
const end=text.indexOf(',operate:function',start);
const source=end<0?text.slice(start):text.slice(start,end);
const method=vm.runInNewContext('({'+source+'})').getOptions;
const token='a'.repeat(32),valid={code:'1',country:'ID',country_list:['ID'],channel:'auto',channel_list:['1','6','11']};
const ctx={band:'2.4',type:'2',$store:{getters:{token}},wifi2_data:Array(13).fill(''),country_list:[],channel_list:[],calls:0,warnings:0,
 $message:{error(){ctx.warnings++}},$set(a,n,v){assert.equal(n,5);a[n]=v}};
ctx.wifi2_data[5]='ID';ctx.wifi2_data[6]='6';
let response=valid;
ctx.$req={get:async(url,...args)=>{assert.match(url,/^\/(?:cgi-bin\/)?webapi\?op=search_ctcode_and_channals$/);assert.equal(args.length,0);ctx.calls++;return response;},
 post(){throw Error('POST prohibited')}};
const run=(country='ID',initial=true)=>method.call(ctx,country,initial);
(async()=>{
 await run();assert.equal(ctx.calls,1);assert.deepEqual(Array.from(ctx.channel_list),['1','6','11']);assert.equal(ctx.wifi2_data[6],'6');
 ctx.wifi2_data[5]='US';await run('US',false);assert.equal(ctx.wifi2_data[5],'ID');assert.equal(ctx.wifi2_data[6],'6');assert.equal(ctx.warnings,1);
 for(const bad of [{...valid,code:'-4'},{...valid,country_list:['ID','US']},{...valid,channel_list:['1','1']},{...valid,channel_list:['36']},{...valid,channel_list:[1]},{...valid,channel_list:null},{...valid,channel:'bad'}]){
  response=bad;await run();assert.equal(ctx.country_list.length,0);assert.equal(ctx.channel_list.length,0);
 }
 response={...valid,channel_list:[]};await run();assert.equal(ctx.channel_list.length,0);
 response=valid;let resolve;
 ctx.$req.get=()=>new Promise(r=>resolve=r);
 const old=run();ctx.$store.getters.token='b'.repeat(32);resolve(valid);await old;assert.equal(ctx.channel_list.length,0);
 ctx.$store.getters.token=token;
 let first,second;
 ctx.$req.get=()=>new Promise(r=>{if(!first)first=r;else second=r});
 const a=run(),b=run();second({...valid,channel_list:['11']});await b;first(valid);await a;assert.deepEqual(Array.from(ctx.channel_list),['11']);
 ctx.$req.get=()=>{throw Error('unsupported band must not request')};
 ctx.band='5';ctx.type='5';await run();assert.equal(ctx.channel_list.length,0);
 ctx.band='2.4';ctx.type='2';ctx.$store.getters.token='0'.repeat(32);await run();assert.equal(ctx.channel_list.length,0);
 ctx.$store.getters.token=token;ctx.$req.get=()=>Promise.reject(Error('offline'));await run();assert.equal(ctx.channel_list.length,0);
 console.log('REGULATORY_GET_ONLY=PASS; NO_AUTO_CHANNEL_WRITE=PASS; SESSION_STALE_REJECTED=PASS');
})().catch(e=>{console.error(e);process.exit(1)});
"""
class RegulatoryIntegration(unittest.TestCase):
    def check(self,path):
        p=subprocess.run(["node","--unhandled-rejections=strict","-e",JS,str(path)],capture_output=True,text=True,timeout=12)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
        self.assertIn("REGULATORY_GET_ONLY=PASS",p.stdout)
        print(path.name,p.stdout.strip())
    def test_shared_source_contract(self):
        self.check(SOURCE)
    @unittest.skipUnless(os.environ.get("VECI_TEST_OEM_STAGED"),"new exact staging required")
    def test_both_staged_wifi_views(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        expected=SOURCE.read_text().strip().replace("/webapi?","/cgi-bin/webapi?")
        for n in NAMES:
            path=pkg/"files/www/assets/js"/n
            self.assertEqual(path.read_text().count(expected),1)
            self.check(path)
