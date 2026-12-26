const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

test('a reset frees the status control and discards the prior read', async () => {
  const button = {addEventListener(type, handler) {this[type] = handler;}}, output = {}, calls = [];
  const ctx = {sid:'session', document:{getElementById:id=>id==='watchdog-read'?button:output},
    rpc:()=>new Promise(resolve=>calls.push(resolve))};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,
    '../../rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/watchdog-status.js'),'utf8'),ctx);
  const prior = button.click();
  ctx.VeciWatchdog.reset();
  const current = button.click();
  assert.equal(calls.length,2);
  calls[0]({ok:true,registration:'old',kernel_state:'old'}); await prior;
  assert.equal(button.disabled,true); assert.doesNotMatch(output.textContent,/old/);
  calls[1]({ok:true,registration:'registered',kernel_state:'active',proof:'kernel_sysfs_read_only'}); await current;
  assert.equal(button.disabled,false); assert.match(output.textContent,/registered/);
});

test('incomplete status can be retried without displaying a kernel result', async () => {
  const button = {addEventListener(type, handler) {this[type] = handler;}}, output = {};
  const ctx = {sid:'session', document:{getElementById:id=>id==='watchdog-read'?button:output},
    rpc:async()=>({ok:true,registration:'registered'})};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,
    '../../rebuild/veci-v2/packages/veci-v2-ui/files/www/veci2/watchdog-status.js'),'utf8'),ctx);
  await button.click();
  assert.equal(output.textContent, 'Respons status watchdog tidak valid');
  for (const extra of [{registration:'registered',kernel_state:'active'},
                       {registration:'ambiguous',kernel_state:'active',proof:'kernel_sysfs_read_only'}]) {
    ctx.rpc=async()=>({ok:true,...extra});
    await button.click(); assert.equal(output.textContent,'Respons status watchdog tidak valid');
  }
  ctx.rpc=async()=>({ok:true,registration:'unconfirmed',kernel_state:'unknown',proof:'kernel_sysfs_read_only'});
  await button.click(); assert.match(output.textContent,/unconfirmed/);
  assert.equal(button.disabled,false);
});
