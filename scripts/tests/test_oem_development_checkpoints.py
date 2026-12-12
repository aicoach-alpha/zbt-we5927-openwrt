"""Checkpoint reuse is a retry convenience, not release authorization."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"rebuild/oem-updated"))
import development_checkpoints as c

class DevelopmentCheckpoints(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.previous=self.root/"previous";self.previous.mkdir()
        self.candidate=self.root/"candidate"
        self.test=self.candidate/"scripts/tests/test_fixture.py";self.test.parent.mkdir(parents=True)
        self.test.write_text("fixture\n")
        self.adapter=self.candidate/"rebuild/oem-updated/backend/read-only-adapter.sh";self.adapter.parent.mkdir(parents=True)
        self.adapter.write_text("adapter\n")
        self.identity={"candidate":"exact","development_only":True}
        self.key=c.canonical(self.identity)
        self.name="read.fixture";self.ids=["test_fixture.Fixture.test_fixture"]
        (self.previous/"checkpoint.json").write_text(json.dumps(self.identity))
        self.log=self.previous/(self.name+".txt")
        self.log.write_text("test_fixture (test_fixture.Fixture.test_fixture) ... ok\n\nRan 1 test in 0.001s\n\nOK\n")
        self.row={"checkpoint_identity_sha256":self.key,"group":self.name,
                  "test_ids":self.ids,"passed":1,"ok":True,"log_sha256":c.sha(self.log),
                  "test_source_sha256":{self.ids[0]:c.sha(self.test)},"adapter_sha256":c.sha(self.adapter)}
        self.record=self.previous/(self.name+".json")
        self.record.write_text(json.dumps(self.row))
    def recover(self):
        return c.recover(self.previous,self.identity,{self.name:self.ids},self.candidate)
    def test_exact_pass_only_reused(self):
        a,b=self.recover();self.assertEqual(list(a),[self.name]);self.assertFalse(b)
    def test_missing_or_failed_result_retried(self):
        self.record.unlink();a,b=self.recover();self.assertFalse(a);self.assertEqual(b,{self.name:self.ids})
        self.record.write_text(json.dumps(dict(self.row,ok=False)))
        self.assertFalse(self.recover()[0])
    def test_log_edit_or_failed_log_rejected_even_with_updated_hash(self):
        self.log.write_text("test_fixture (test_fixture.Fixture.test_fixture) ... FAIL\nFAILED\n")
        self.assertFalse(self.recover()[0])
        self.record.write_text(json.dumps(dict(self.row,log_sha256=c.sha(self.log))))
        self.assertFalse(self.recover()[0])
    def test_source_and_adapter_drift_rejected(self):
        self.test.write_text("changed")
        self.assertFalse(self.recover()[0])
        self.test.write_text("fixture\n");self.adapter.write_text("changed")
        self.assertFalse(self.recover()[0])
    def test_changed_input_identity_requires_fresh_run(self):
        with self.assertRaises(ValueError):
            c.recover(self.previous,dict(self.identity,candidate="other"),{self.name:self.ids},self.candidate)
    def test_different_test_id_rejected(self):
        a,b=c.recover(self.previous,self.identity,{self.name:["test_fixture.Fixture.test_other"]},self.candidate)
        self.assertFalse(a);self.assertTrue(b)
    def test_dirty_checkout_cannot_resume(self):
        with patch.object(c.subprocess,"check_output",return_value=b" M adapter\n"):
            with self.assertRaises(ValueError):c.snapshot(self.candidate)
