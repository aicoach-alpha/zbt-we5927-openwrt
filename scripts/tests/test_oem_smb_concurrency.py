"""Exercise the actual OEM tools handlers with deferred transport responses."""
import fcntl
import subprocess
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / 'rebuild/oem-updated/frontend/tools.js'


class SmbConcurrency(unittest.TestCase):
    def test_overlapping_requests_and_session_replacement(self):
        script = """
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const src = fs.readFileSync(process.argv[1], 'utf8');
const start = src.indexOf('let smbStartup=');
const end = src.indexOf("el('reset-check').onclick",start);
assert(start >= 0 && end > start);
const elements = {};
const el = id => elements[id] ||= {};
const reads = [], writes = [];
const ctx = {el, sid:'session1', window:{confirm:()=>true},
  rpc:()=>new Promise(resolve=>reads.push(resolve)),
  oem:()=>new Promise(resolve=>writes.push(resolve))};
vm.runInNewContext(src.slice(start,end),ctx);
const refresh = el('smb-startup-refresh');
const disable = el('smb-startup-disable');
const result = el('smb-startup-result');
const enabled = {ok:true,state:'enabled',service:'ksmbd',revision:'a'.repeat(64)};
(async()=>{
  const first = refresh.onclick();
  await refresh.onclick(); assert.equal(reads.length,1);
  reads.shift()(enabled); await first;
  assert.equal(disable.disabled,false);
  const oldWrite = disable.onclick();
  await disable.onclick(); await refresh.onclick();
  assert.equal(writes.length,1);assert.equal(reads.length,0);
  assert.equal(refresh.disabled,true);
  ctx.resetSmbStartup();ctx.sid='session2';
  const nextRead = refresh.onclick();
  writes.shift()({code:'1'}); await oldWrite;
  assert.equal(refresh.disabled,true);assert.equal(result.textContent,'');
  ctx.resetSmbStartup();
  reads.shift()(enabled);await nextRead;
  assert.equal(disable.disabled,true);assert.equal(result.textContent,'');
  const current = refresh.onclick();
  reads.shift()(enabled);await current;
  const finalWrite = disable.onclick();
  writes.shift()({code:'1'});await finalWrite;
  assert.equal(refresh.disabled,false);assert.equal(disable.disabled,true);
  assert.match(result.textContent,/Startup disabled/);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        subprocess.run(['node', '-e', script, str(TOOLS)], check=True, timeout=5)

    def test_native_lock_prevents_mutation_then_releases(self):
        from test_oem_smb_startup import SmbStartup

        fixture = SmbStartup()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.install("samba4")
        revision = fixture.revision()
        with (fixture.d / "lock").open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            denied = fixture.rpc("disableSmbStartup", REVISION=revision)
            self.assertIn("busy", denied.stdout)
            self.assertTrue((fixture.d / "enabled").exists())
            self.assertFalse((fixture.d / "calls").exists())
        result = fixture.rpc("disableSmbStartup", REVISION=revision)
        self.assertIn("state=disabled", result.stdout)
        self.assertEqual((fixture.d / "calls").read_text().splitlines(), ["disable"])
