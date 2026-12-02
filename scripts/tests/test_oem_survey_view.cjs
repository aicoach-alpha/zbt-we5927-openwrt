/* Exercise the two stock methods after authenticated CGI routing is staged. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
async function exercise(file) {
  const code = fs.readFileSync(file, 'utf8');
  const begin = code.indexOf('site_investigate:') + 'site_investigate:'.length;
  const survey = vm.runInNewContext('(' + code.slice(begin, code.indexOf(',hexToStr:function', begin)) + ')');
  let reply, calls = 0, closed = 0, errors = 0;
  const view = {
    createLoading: () => ({close: () => closed++}),
    $message: {error: () => errors++},
    transferSignal: signal => { assert.equal(signal, -56.5); return 2; },
    $req: {get: async (url, opts) => {
      assert.equal(url, '/cgi-bin/webapi?op=site_survey');
      assert.equal(opts.params.wifimode, '2');
      assert.equal(opts.timeout, 25000);
      calls++;
      if (reply instanceof Error) throw reply;
      return reply;
    }}
  };
  const row = {bssid:'aa:bb:cc:dd:ee:ff', channel:'1', ssid:'0x4142', enc:'unknown', signal:'-56.5'};
  reply = {code:'1',data:[row, {...row, signal:'', ssid:''}]};
  const pending = survey.call(view);
  survey.call(view);
  await pending;
  assert.equal(calls, 1);
  assert.equal(closed, 1);
  assert.equal(view.info_data[0].ssid, '0x4142');
  assert.equal(view.info_data[0].enc, 'unknown');
  assert.equal(view.info_data[0].signal, 2);
  assert.equal(view.info_data[1].signal, '');
  assert.equal(view.info_data[1].ssid, '');
  for (reply of [{code:'-4',data:[]}, {code:'1',data:[row,{}]}, new Error('timeout')]) {
    view.info_data = [row];
    await survey.call(view);
    assert.equal(view.info_data.length, 0);
    assert.equal(view.surveyPending, false);
  }
  assert.equal(errors, 3);
  assert.equal(closed, 4);
  reply = {code:'1',data:[]};
  await survey.call(view);
  assert.equal(errors, 3);
  view.selected = '5';
  await survey.call(view);
  assert.equal(calls, 5);
  assert.equal(errors, 4);
  console.log(path.basename(file), 'PASS');
}
(async () => {
  for (const file of ['chunk-2d0a421e.a9021053.js','chunk-74ad2fa9.83e873d7.js'])
    await exercise(path.join(process.argv[2], 'files/www/assets/js', file));
})().catch(e => { console.error(e); process.exitCode = 1; });
