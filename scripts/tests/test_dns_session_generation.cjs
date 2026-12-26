const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

test('stale DNS reads and writes cannot modify the current session', async () => {
  const nodes = new Map();
  function element(id) {
    if (!nodes.has(id)) nodes.set(id, {value: '', addEventListener(type, fn) { this[type] = fn; }});
    return nodes.get(id);
  }
  const requests = [];
  const ctx = {document: {getElementById: element}, window: {confirm: () => true}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,
    '../../rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/dns-settings.js'), 'utf8'), ctx);
  const dns = ctx.VeciDnsSettings;
  dns.init(() => new Promise((resolve, reject) => requests.push({resolve, reject})), () => true);
  assert.equal(element('dns-mode').disabled,true);
  const first = dns.refresh(), second = dns.refresh();
  requests[1].resolve({ok: true, mode: 'AUTO'}); await second;
  requests[0].reject(Error('old read')); await first;
  assert.equal(element('dns-save').disabled, false);
  const submit = () => element('dns-form').submit({preventDefault() {}});
  assert.equal(element('dns-mode').disabled,false);
  const prior = submit();
  assert.equal(element('dns-mode').disabled,true);
  dns.logout();
  await submit(); assert.equal(requests.length, 3);
  for (const id of ['dns-mode','dns-primary','dns-secondary','dns-preset']) {
    assert.equal(element(id).value, ''); element(id).value = 'stale';
  }
  const bad = dns.refresh(); requests[3].resolve({ok:true,mode:'unexpected'}); await bad;
  for (const id of ['dns-mode','dns-primary','dns-secondary','dns-preset']) assert.equal(element(id).value,'');
  assert.equal(element('dns-mode').disabled,true);
  element('dns-mode').change(); await submit(); assert.equal(requests.length,4);
  const fresh = dns.refresh(); requests[4].resolve({ok:true,mode:'AUTO'}); await fresh;
  const current = submit();
  const pendingStatus = element('dns-status').textContent;
  requests[2].reject(Error('old write')); await prior;
  assert.equal(element('dns-status').textContent, pendingStatus);
  assert.equal(element('dns-save').disabled, true);
  assert.equal(requests.length, 6);
  requests[5].resolve({ok: true}); await current;
  assert.equal(requests.length, 7);
  requests[6].resolve({ok: true, mode: 'AUTO'});
});
