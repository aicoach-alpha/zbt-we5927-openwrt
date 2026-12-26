"""Native interface UI transaction fixture; no live network."""
import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/"rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/interfaces.js"
class InterfaceUiGuard(unittest.TestCase):
 def test_pppoe_preservation_readback_and_session(self):
  js=r"""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const nodes={},fields={},names=['lan','lan_mask','wan_mode','wan','wan_mask','gateway'];
function node(){return {value:'',disabled:false,handlers:{},addEventListener(k,v){this.handlers[k]=v},append(v){this.option=v}}}
for(const n of [...names,'controls'])fields[n]=node();
const form={...node(),elements:fields,reset(){for(const n of names)fields[n].value=''}};
nodes['interface-form']=form;
const el=id=>nodes[id]||=node();
let response,saveReply,calls=[],consent=false,questions=[],resolve;
const ctx=vm.createContext({sid:'a'.repeat(32),el,document:{createElement:()=>node()},confirm:q=>{questions.push(q);return consent},
 rpc:async(obj,method,args,session)=>{assert.equal(obj,'veci.v2.interfaces');calls.push([method,args,session]);if(method==='save')return saveReply;return typeof response==='function'?response():response}});
vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),ctx);
const read=()=>el('interface-read').handlers.click();
const save=()=>form.handlers.submit({preventDefault(){}});
const row=(mode='pppoe',r='a',patch={})=>({ok:true,revision:r.repeat(64),lan:'192.168.1.1',lan_mask:'24',wan_mode:mode,wan:mode==='static'?'192.0.2.2':'',wan_mask:mode==='static'?'24':'',gateway:mode==='static'?'192.0.2.1':'',...patch});
(async()=>{
 response=row();await read();assert.equal(fields.wan_mode.value,'pppoe');assert(!fields.wan_mode.option.disabled);assert(!fields.controls.disabled);
 await save();assert.equal(calls.length,1);
 consent=true;saveReply=row('pppoe','b');response=saveReply;await save();assert.equal(calls[1][1].confirm,'SAVE_NETWORK');assert.equal(calls[1][1].wan_mode,'pppoe');
 fields.wan_mode.value='dhcp';saveReply=row('dhcp','c');response=saveReply;await save();assert.equal(calls[3][1].confirm,'REPLACE_PPPOE_NEXT_BOOT');assert(questions.at(-1).includes('Kredensial'));assert(fields.wan_mode.option.disabled);
 fields.wan_mode.value='pppoe';await save();assert.equal(calls.length,5);
 response=row('static','c');await read();fields.lan_mask.value='255.255.255.0';saveReply=row('static','d');response=row('static','d',{gateway:'192.0.2.3'});await save();assert(fields.controls.disabled);assert(el('interface-message').textContent.includes('belum terkonfirmasi'));
 response=row('static','d');await read();fields.lan_mask.value='255.255.255.0';saveReply=row('static','e');response=saveReply;await save();assert(!fields.controls.disabled);assert(el('interface-message').textContent.includes('dibaca ulang'));
 response=row('dhcp','f',{revision:['a'.repeat(64)]});await read();assert(fields.controls.disabled);
 response=row('static','d');await read();
 for(const patch of [{lan:'192.168.1.0'},{wan:'192.168.1.3',gateway:'192.168.1.1'},{gateway:'198.51.100.1'},{gateway:'192.0.2.2'},{gateway:'192.0.2.255'}]){
  for(const n of names)fields[n].value=response[n];
  for(const [n,v] of Object.entries(patch))fields[n].value=v;
  const before=calls.length;await save();assert.equal(calls.length,before);assert(el('interface-message').textContent.includes('subnet'));
 }
 response=row('static','e',{gateway:'198.51.100.1'});await read();assert(!fields.controls.disabled);assert.equal(fields.gateway.value,'198.51.100.1');assert(el('interface-message').textContent.includes('gateway'));
 response=row('dhcp','f',{revision:'invalid'});await read();assert(fields.controls.disabled);
 response=()=>new Promise(r=>resolve=r);const old=read();assert.equal(el('interface-message').textContent,'Membaca konfigurasi…');ctx.VeciInterfaces.reset();ctx.sid='b'.repeat(32);response=row('dhcp','f');await read();resolve(row('pppoe','a'));await old;assert.equal(fields.wan_mode.value,'dhcp');assert(!fields.controls.disabled);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(["node","-e",js,str(P)],check=True,timeout=8)
