const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

test('route changes require a valid snapshot and only one request can use it', async () => {
  const nodes = new Map(), calls = [];
  function el(id) {
    if (!nodes.has(id)) nodes.set(id, { replaceChildren() {}, elements: {} });
    return nodes.get(id);
  }
  for (const key of ['name','kind','prefix','table','interface','gateway','priority']) {
    el('route-form').elements[key] = {value:''};
  }
  el('route-form').reset = () => {};
  const ctx = {el, sid:'session', window:{confirm:()=>true},
    rpc: (_, method, args) => new Promise(resolve => calls.push({method,args,resolve}))};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,
    '../../rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/routes.js'),'utf8'),ctx);
  const submit = () => el('route-form').onsubmit({preventDefault() {}});
  submit(); assert.equal(calls.length,0);
  let read = el('route-read').onclick();
  calls[0].resolve({ok:true,revision:'invalid',entries:[]}); await read;
  submit(); assert.equal(calls.length,1);
  const revision = 'a'.repeat(64);
  read = el('route-read').onclick();
  assert.equal(el('route-message').textContent,'Membaca konfigurasi rute…');
  calls[1].resolve({ok:true,revision,entries:[]}); await read;
  for (const name of ['', 'bad-name', 'a'.repeat(25)]) {
    el('route-form').elements.name.value = name;
    submit(); assert.equal(calls.length,2);
    assert.match(el('route-message').textContent,/nama rute/);
  }
  el('route-form').elements.name.value = 'wan_2';
  submit(); submit(); await el('route-read').onclick();
  assert.equal(calls.length,3);
  assert.equal(el('route-message').textContent,'Menyimpan rute…');
  assert.equal(calls[2].method,'save'); assert.equal(calls[2].args.revision, revision);
  calls[2].resolve({ok:false,error:'stale_configuration'});
  await new Promise(resolve=>setImmediate(resolve));
  submit(); assert.equal(calls.length,3);
  read = el('route-read').onclick();
  calls.at(-1).resolve({ok:true,revision,entries:[]}); await read;
  ctx.sid = 'second-session'; submit();
  assert.equal(calls.length,4); assert.equal(el('route-fields').disabled,true);
  assert.match(el('route-message').textContent,/Sesi berubah/);
  for (const section of ['wan', 'veci2_route_', 'veci2_route_bad-name', 'veci2_route_'+'a'.repeat(25)]) {
    read = el('route-read').onclick();
    calls.at(-1).resolve({ok:true,revision,entries:[{editable:true,section}]}); await read;
    assert.equal(el('route-message').textContent,'Identitas rute yang dapat diedit tidak valid.');
    assert.equal(el('route-fields').disabled,true);
  }
  assert.equal(el('route-fields').disabled,true); assert.equal(el('route-read').disabled,false);
  read = el('route-read').onclick();
  assert.equal(Object.hasOwn(calls.at(-1).args,'revision'),false);
  ctx.sid = 'third-session';
  calls.at(-1).resolve({ok:true,revision,entries:[]}); await read;
  assert.equal(el('route-message').textContent,'');
  assert.equal(el('route-read').disabled,false);
  assert.equal(el('route-fields').disabled,true);
});
