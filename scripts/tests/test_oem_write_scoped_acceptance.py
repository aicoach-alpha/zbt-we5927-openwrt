"""Write scope isolation on exact fixture bytes; no native state mutation."""
import json
import unittest
import test_oem_expanded_scoped_acceptance as fixture
from adapter_modules import WRITE_ADAPTER, WRITE_MODULES, assemble, digest
from exact_stage_receipt import PROOF
from scoped_stage_receipt import SCOPES, ADAPTERS, NTP, SMB_DISABLE, TUNNEL, valid

class WriteScope(unittest.TestCase):
    def setUp(self):
        self.f=fixture.ExpandedScopes()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
    def restage(self, group):
        r=self.f.root
        p=r/WRITE_MODULES/group
        p.write_bytes(p.read_bytes().replace(b"\n",b"\n        # isolated writer fixture\n",1))
        data=assemble(r/WRITE_MODULES,"write")
        (r/WRITE_ADAPTER).write_bytes(data)
        proof=json.loads((r/PROOF).read_text())
        proof["files"][ADAPTERS["write"][2]]=digest(data)
        (r/PROOF).write_text(json.dumps(proof))
    def test_independent_writer_and_cross_fixture_dependency(self):
        self.restage("set_ntp.part")
        r=self.f.result()
        self.assertTrue(all(r[op] for op in TUNNEL.operations+SMB_DISABLE.operations))
        self.assertTrue(all(not r[op] for op in NTP.operations))
        # The combined schedule fixture also exercises NTP.
        self.assertFalse(r["set_lan_config"])
        # Unmigrated security/maintenance scopes still pin the full writer.
        self.assertFalse(r["reboot"])
    def test_shared_writer_drift_fails_closed(self):
        self.restage("shared-prefix.part")
        self.assertFalse(any(self.f.result().values()))
    def test_stale_writer_proof_fails(self):
        r=self.f.root;prior=(r/PROOF).read_bytes()
        self.restage("set_samba_status.part")
        (r/PROOF).write_bytes(prior)
        self.assertFalse(any(self.f.result().values()))
    def test_scope_count_and_untouched_security(self):
        self.assertEqual(sum("write" in dict(s.groups) for s in SCOPES),23)
        self.assertTrue(all("write" not in dict(s.groups) for s in SCOPES
                            if s.name in ("maintenance","session","restore","pppoe-action","pppoe-discovery")))
