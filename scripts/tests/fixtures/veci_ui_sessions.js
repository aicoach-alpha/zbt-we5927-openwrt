'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

async function exercise(destroyCode) {
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) elements.set(id, {
      value: '', hidden: false, reset() {}, replaceChildren() {}, append() {},
      addEventListener(name, fn) { this[name] = fn; },
      setAttribute(name, value) { this[name] = String(value); },
      querySelector(name) { return element(id + name); }
    });
    return elements.get(id);
  }
  const bodyClasses = new Set();
  const document = {
    body: {classList:{
      add(name) { bodyClasses.add(name); },
      remove(name) { bodyClasses.delete(name); },
      contains(name) { return bodyClasses.has(name); },
      toggle(name) { if (bodyClasses.has(name)) { bodyClasses.delete(name); return false; } bodyClasses.add(name); return true; }
    }},
    getElementById: element, createElement: element, querySelectorAll: () => [],
    addEventListener(name, fn) { this[name] = fn; }
  };
  const zero = '0'.repeat(32), user = 'a'.repeat(32);
  const calls = [], alerts = [];
  let reloads = 0, reply;
  const location = {protocol: 'http:', hostname: 'router.home', reload() { reloads++; }};
  const context = vm.createContext({
    document, location, AbortController, setTimeout, clearTimeout,
    window: {alert: message => alerts.push(message)},
    VeciSmsCenter: {init() {}, logout() {}, activate() {}},
    fetch: async (url, options) => {
      assert.equal(url, '/ubus');
      const params = JSON.parse(options.body).params;
      calls.push(params);
      let result;
      if (params[2] === 'login') result = await new Promise(resolve => { reply = resolve; });
      else if (params[2] === 'destroy') result = [destroyCode];
      else result = [0, {}];
      return {ok: true, json: async () => ({result})};
    }
  });
  vm.runInContext(fs.readFileSync(process.argv[2], 'utf8'), context);
  const backupScript = require('node:path').join(require('node:path').dirname(process.argv[2]), 'backup.js');
  vm.runInContext(fs.readFileSync(backupScript, 'utf8'), context);
  document.DOMContentLoaded();
  element('username').value = 'observer';
  function submit() {
    element('password').value = 'test-fixture';
    return element('login-form').submit({preventDefault() {}});
  }
  await submit();
  assert.equal(calls.length, 0);
  location.protocol = 'https:';
  for (const bad of [[6], [0, {ubus_rpc_session: zero}], [0, {ubus_rpc_session: 123}]]) {
    const pending = submit();
    reply(bad);
    await pending;
    assert.equal(vm.runInContext('sid', context), '');
    assert.equal(element('password').value, '');
  }
  const pending = submit();
  await submit();
  assert.equal(calls.length, 4);
  assert.deepEqual(calls[3], [zero, 'session', 'login', {username:'observer', password:'test-fixture'}]);
  reply([0, {ubus_rpc_session:user, acls:{'access-group': {
    'veci-v2-runtime':['read'], 'other':['write'], 'veci-v2-sms-admin':['read','write']
  }}}]);
  await pending;
  assert.deepEqual(calls[4], [user, 'veci.v2', 'status', {}]);
  assert.equal(element('session-account').textContent, 'observer');
  assert.equal(element('session-permissions').textContent,
    'veci-v2-runtime (baca) · veci-v2-sms-admin (baca, tulis)');
  assert.equal(element('workspace').hidden, false);
  element('backup-restore-file').value = 'previous-session.tgz';
  element('backup-restore-apply').disabled = false;
  element('backup-restore-message').textContent = 'Inspected';
  element('backup-message').textContent = 'Previous export digest';
  const logout = element('logout').click();
  assert.equal(element('backup-restore-file').value, '');
  assert.equal(element('backup-restore-apply').disabled, true);
  assert.equal(element('backup-restore-message').textContent, '');
  assert.equal(element('backup-message').textContent, '');
  assert.equal(vm.runInContext('sid', context), '');
  assert.equal(element('workspace').hidden, true);
  await submit();
  await logout;
  // A new read-only health widget may add RPC calls after status.
  // Never hardcode the call count; require exactly one logout and no
  // unsafe status action on behalf of the read-only account.
  const destroys = calls.filter(call => call[1] === 'session' && call[2] === 'destroy');
  assert.equal(destroys.length, 1);
  assert.deepEqual(destroys[0], [user, 'session', 'destroy', {}]);
  assert.equal(calls.some(call => ['sendMessage','switchSim','install'].includes(call[2])), false);
  assert.equal(element('session-account').textContent, '');
  assert.equal(element('session-permissions').textContent, '');
  assert.equal(reloads, 1);
  assert.equal(alerts.length, destroyCode ? 1 : 0);
}
(async () => {
  await exercise(0);
  await exercise(6);
})().catch(error => { console.error(error); process.exitCode = 1; });
