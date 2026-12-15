"""Fail closed on incorrect component identity or shared output drift."""
import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from wifi_regulatory_review import *
from wifi_regulatory_review import _verified
from wifi_observation_review import BASE as OBS_BASE, previous_stager
from scoped_stage_receipt import SCOPES,STRICT_STAGER_SCOPES,valid as scoped_valid
ROOT=Path(__file__).resolve().parents[2]
class RegulatoryReview(unittest.TestCase):
    def setUp(self):
        self.proof=data(ROOT,PROOF)
        self.registry=data(ROOT,"rebuild/oem-updated/operation-acceptance.json")
    def test_exact_current_component_proof(self):
        if not verified(ROOT,self.proof):
            previous=previous_stager(ROOT,self.proof)
            self.assertIsNotNone(previous)
            self.assertTrue(_verified(ROOT,data(ROOT,OBS_BASE+"baseline-exact-stage.json"),previous))
        self.assertTrue(retained(ROOT,self.proof))
        self.assertTrue(review_valid(OP,self.registry["operations"][OP],REFERENCE,ROOT))
        self.assertFalse(review_valid("setWiFi2",self.registry["operations"][OP],REFERENCE,ROOT))
        for path in ("files/www/cgi-bin/webapi","development-manifest.json",next(iter(ASSETS))):
            bad=copy.deepcopy(self.proof);bad["files"][path]="0"*64
            self.assertFalse(retained(ROOT,bad))
    def test_existing_scope_pins_and_security_exclusion(self):
        for scope in SCOPES:
            if scope.name not in DISJOINT and scope.name not in STRICT_STAGER_SCOPES:continue
            legacy=data(ROOT,scope.legacy)
            if scope.name in STRICT_STAGER_SCOPES:
                self.assertFalse(independent(ROOT,legacy,scope,REFERENCE,self.proof))
            else:
                # A renewed scope no longer needs historical replay. Its
                # exact current scoped receipt must pass, and old replay is
                # explicitly unavailable unless the old pins still match.
                from exact_stage_receipt import sha
                current=legacy["source_sha256"].get(str(STAGER))==sha(ROOT/STAGER)
                if current:
                    self.assertFalse(independent(ROOT,legacy,scope,REFERENCE,self.proof),scope.name)
                elif verified(ROOT,self.proof):
                    self.assertTrue(independent(ROOT,legacy,scope,REFERENCE,self.proof),scope.name)
                self.assertTrue(scoped_valid(ROOT,legacy,REFERENCE,scope),scope.name)
                bad=copy.deepcopy(legacy);bad["source_sha256"][str(STAGER)]="0"*64
                self.assertFalse(independent(ROOT,bad,scope,REFERENCE,self.proof))
    def test_missing_or_changed_ci_evidence(self):
        original=safe_file
        def fail(root,rel):
            if rel==CI+"tests.txt":raise OSError("missing exact CI log")
            return original(root,rel)
        with patch("wifi_regulatory_review.safe_file",side_effect=fail):
            self.assertFalse(retained(ROOT,self.proof))
        with patch("wifi_regulatory_review.CI_RECEIPT","0"*64):
            self.assertFalse(retained(ROOT,self.proof))
