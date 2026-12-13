const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');

// Capture the actual staged stock component before Vue registers it.
const window = {};
vm.runInNewContext(fs.readFileSync(process.env.OEM_DIAGNOSTICS_CHUNK, 'utf8'), {window});
const loader = id => id === '2877' ? {a: component => ({exports: component})} : {};
loader.r = () => {};
const exportsObj = {};
window.webpackJsonp[0][1]['3c7e']({}, exportsObj, loader);
const component = exportsObj.default;
function view(get) {
  return {...component.data(), ...component.methods, $req: {get}};
}

for (const tool of ['ping', 'nslookup', 'traceroute']) {
  test(tool + ' sends validated target and shows a failed command', async () => {
    const v = view(async url => {
      assert.equal(url, '/cgi-bin/webapi?op=test_'+tool+'&host=example.org&ipversion=4');
      return {code:'1', exit_code:1, data:'command failed'};
    });
    v.enterHost='example.org';
    v.selected.net_tool=tool;
    await v.handle_submit();
    assert.deepEqual(Array.from(v.log_info), ['Exit code: 1', 'command failed']);
  });
}
test('fixed HTTPS ignores host and distinguishes unverified connectivity', async () => {
  for(const [reason,verified,expected] of [
    ['verified_public_https_and_dns',true,/DNS dan HTTPS publik melalui LTE berhasil/],
    ['hostname_dns_or_endpoint_unavailable',false,/nama host atau endpoint/],
    ['modem_connected_public_unavailable',false,/Modem merespons secara lokal.*Periksa kuota/],
    ['public_and_modem_unavailable',false,/Modem lokal dan HTTPS publik belum/],
    ['lte_interface_unavailable',false,/Antarmuka LTE belum tersedia/],
    ['modem_connected_public_unavailable',true,/Diagnostic unavailable/],
    ['verified_public_https_and_dns',false,/Diagnostic unavailable/],
    ['unknown',false,/Diagnostic unavailable/],
    ['toString',false,/Diagnostic unavailable/]
  ]){
    const v=view(async url=>{
      assert.equal(url,'/cgi-bin/webapi?op=test_wget');
      return {code:'1',data:'fixture',source:'usb0_https',reason,verified,arbitrary_url_supported:false};
    });
    v.selected.net_tool='wget';v.enterHost='https://ignored.example/';
    await v.handle_submit();assert.match(v.log_info[0],expected);
  }
});
test('invalid input, duplicate clicks, late replies and permission errors', async () => {
  let count=0, finish;
  const v=view(()=>{count++;return new Promise(r=>{finish=r;});});
  v.enterHost='-bad';await v.handle_submit();assert.equal(count,0);
  v.enterHost='example.org';const pending=v.handle_submit();await v.handle_submit();
  assert.equal(count,1);component.deactivated.call(v);finish({code:'1',exit_code:0,data:'stale'});
  await pending;assert.equal(v.log_info.length,0);
  v.$req.get=async()=>({code:'-1'});await v.handle_submit();assert.equal(v.log_info[0],'Diagnostic unavailable.');
});
test('leaving the view before dispatch drops the queued diagnostic', async () => {
  let sent = 0;
  const v = view(() => { sent++; });
  v.enterHost = 'example.org';
  v.selected.net_tool = 'ping';
  const pending = v.handle_submit();
  component.deactivated.call(v);
  await pending;
  assert.equal(sent, 0);
  assert.equal(v.log_info.length, 0);
});
