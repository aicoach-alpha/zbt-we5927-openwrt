"""Check the stock footer against the timestamp and offset reported by the router."""
from pathlib import Path
import subprocess
import unittest


class FooterClock(unittest.TestCase):
    def test_observed_time_and_invalid_samples(self):
        helper = Path(__file__).resolve().parents[2] / "rebuild/oem-updated/frontend/footer-clock.js"
        script = """
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let elapsed = 0, tick;
const clock = vm.runInNewContext('(' + fs.readFileSync(process.argv[1], 'utf8') + ')', {
  performance: {now: () => elapsed},
  setInterval: callback => { tick = callback; return 1; },
  clearInterval: () => { tick = null; }
});
const view = {footer_value: Array(7).fill('')};
clock.call(view, {systime: '1797096300', utc_offset: '+0700'});
assert.equal(view.footer_value[5], '2026-12-13 00:25:00 UTC+07:00');
elapsed += 2000; tick();
assert.equal(view.footer_value[5], '2026-12-13 00:25:02 UTC+07:00');
for (const sample of [{systime:'1',utc_offset:'WIB-7'}, {systime:'bad',utc_offset:'+0700'}]) {
  clock.call(view, sample);
  assert.equal(view.footer_value[5], '--');
  assert.equal(tick, null);
}
"""
        subprocess.run(["node", "-e", script, str(helper)], check=True, timeout=5)
