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
  calls[1]({ok:true,registration:'current',kernel_state:'ready'}); await current;
  assert.equal(button.disabled,false); assert.match(output.textContent,/current/);
});
