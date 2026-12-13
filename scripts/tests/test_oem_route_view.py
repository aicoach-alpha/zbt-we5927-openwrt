import subprocess,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[2]/'rebuild/oem-updated/frontend/route-view.js'
class RouteView(unittest.TestCase):
 def test_revision_and_ownership_and_refresh_failure(self):
  js="""
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const c=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),{window:{confirm:()=>true}});
let response,posts=[],resolve;
const row={name:'veci2_route_office',target:'192.0.2.0',editable:'true',table:'254'};
const v={...c.data(),...c.methods,$req:{get:async()=>response,post:(url,body)=>{posts.push([url,body]);return new Promise(r=>resolve=r)}}};
(async()=>{
 response={code:'1',revision:'a'.repeat(64),data:[row,{...row,name:'foreign',editable:'false'}],interface_list:['wan']};
 await v.refresh();v.remove(v.rows[1]);assert.equal(posts.length,0);
 v.name='office';v.target='192.0.2.0';const p=v.save();v.remove(row);await Promise.resolve();assert.equal(posts.length,1);assert.equal(posts[0][1].confirmation,'SAVE_ROUTE');assert.equal(posts[0][1].revision,response.revision);
 resolve({code:'1'});await p;assert.equal(v.busy,false);
 const del=v.remove(row);await Promise.resolve();assert.equal(posts.length,2);assert.equal(posts[1][1].confirmation,'DELETE_ROUTE');
 resolve({code:'-4'});await del;assert.equal(v.revision,'');
 await v.refresh();const canceled=v.remove(row);c.deactivated.call(v);await canceled;assert.equal(posts.length,2);assert.equal(v.revision,'');
 c.activated.call(v);await v._reading;const sent=v.remove(row);await Promise.resolve();assert.equal(posts.length,3);
 c.deactivated.call(v);c.activated.call(v);assert(v.busy);assert.equal(v.revision,'');
 response={...response,revision:'b'.repeat(64)};resolve({code:'1'});await sent;
 assert.equal(v.revision,response.revision);assert.equal(v.busy,false);assert.equal(v.message,'');
 response={code:'-4'};await v.refresh();assert.equal(v.rows.length,0);assert.equal(v.revision,'');v.save();assert.equal(posts.length,3);
})().catch(e=>{console.error(e);process.exit(1)});
"""
  subprocess.run(['node','-e',js,str(P)],check=True,timeout=5)
