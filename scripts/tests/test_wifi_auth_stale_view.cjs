const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

test('a late Wi-Fi security response leaves the closed view alone', async () => {
  const nodes = new Map(), calls = [];
  function el(id) {
    if (!nodes.has(id)) nodes.set(id, {elements:{}, addEventListener(type, fn) {this[type] = fn;}});
    return nodes.get(id);
  }
  el('station-acl').elements.addresses = {};
  const security = el('wifi-auth').elements;
  security.key = {value:'fixture-only'};
  security.mode = {value:'psk2'};
  let complete, activationReads = 0;
  const ctx = {el, sid:'session', TextEncoder, window:{confirm:()=>true},
    VeciWifiActivation:{refresh(){activationReads++;}},
    rpc:(_,method)=>{calls.push(method);return new Promise(resolve=>{complete=resolve;});}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,
    '../../rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/wifi-controls.js'),'utf8'),ctx);
  el('wifi-auth').submit({preventDefault(){}});
  ctx.VeciWifiControls.reset();
  complete({ok:true});
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(calls,['setAuth']);
  assert.equal(activationReads,0);
  assert.equal(el('wifi-extra-status').textContent,'');
  assert.equal(el('wifi-controls').disabled,true);
});
