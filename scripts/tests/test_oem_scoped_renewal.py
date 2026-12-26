"""Offline unit tests for renewal checkpoint boundaries."""
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
import scoped_renewal as r

def pinned_blob(root, commit, path, digest):
    """Read a captured input from its receipt commit and check its content hash."""
    import hashlib, re, subprocess
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("invalid fixture commit")
    data = subprocess.check_output(["git", "show", commit + ":" + path], cwd=root, timeout=15)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("historical input disagrees with receipt: " + path)
    return data


def copy_receipt_inputs(root, target, receipt, paths):
    pins = receipt["source_sha256"]
    stale = {name for name, digest in pins.items() if r.sha(root / name) != digest}
    for name in set(paths) | set(pins):
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = (pinned_blob(root, receipt["source_base_commit"], name, pins[name])
                if name in stale else (root / name).read_bytes())
        dest.write_bytes(data)
    assert all(r.sha(target / name) == digest for name, digest in pins.items())
    return bool(stale)


class ScopedRenewal(unittest.TestCase):
    def test_native_unknown_and_known_lanes(self):
        self.assertEqual(r.lane(["test_oem_tunnel_inventory_scope.NativeInventory.test_public_profile_inventory_serialization"]),"native")
        self.assertEqual(r.lane(["test_oem_mesh_exact_scope.MeshScope.test_stage_and_gateway"]),"offline")
        self.assertEqual(r.lane(["test_unknown.Class.test_method"]),"native")
    def test_only_exact_successful_raw_log_reused(self):
        ids=["test_x.X.test_x"];identity={"candidate":"a"}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"passed.txt"
            p.write_text("test_x (test_x.X.test_x) ... ok\n\nRan 1 test in 0.01s\n\nOK\n")
            row={"identity":identity,"ids":ids,"exit_code":0,"log_sha256":r.sha(p)}
            self.assertTrue(r.passed(p,row,identity,ids))
            self.assertFalse(r.passed(p,row,{"candidate":"b"},ids))
            self.assertFalse(r.passed(p,dict(row,exit_code=1),identity,ids))
            p.write_text("test_x (test_x.X.test_x) ... skipped\n")
            self.assertFalse(r.passed(p,dict(row,log_sha256=r.sha(p)),identity,ids))
    def test_volatile_checkpoint_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):r.cache_dir(Path(tmp)/"cache",Path(tmp)/"root")

    def test_changed_scope_does_not_abort_independent_work(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        with patch.object(r,"SCOPES",[SimpleNamespace(name="optional"),SimpleNamespace(name="mesh-read")]),patch.object(r,"plan_scope",side_effect=[ValueError("changed test"),{"status":"already_valid","batches":{}}]):
            result=r.plan(Path.cwd(),["optional","mesh-read"])
        self.assertEqual(result["optional"]["status"],"review_required")
        self.assertEqual(result["mesh-read"]["status"],"already_valid")
    def test_optional_exact_transition_and_supplemental(self):
        from unittest.mock import patch
        key=("optional","scripts/tests/test_oem_optional_reads.py")
        old,new=r.TEST_TRANSITIONS[key]
        legacy={"source_sha256":{key[1]:old}}
        with patch.object(r,"sha",return_value=new):
            self.assertTrue(r.reviewed_test(Path.cwd(),key[0],legacy,key[1]))
            self.assertFalse(r.reviewed_test(Path.cwd(),"mesh-read",legacy,key[1]))
        with patch.object(r,"sha",return_value="unexpected"):
            self.assertFalse(r.reviewed_test(Path.cwd(),key[0],legacy,key[1]))
        self.assertEqual(r.EXTRA_BATCHES["optional"]["additional/openvpn-observation.txt"],["test_oem_optional_reads.OptionalReads.test_openvpn"])

    def test_borrowed_test_requires_exact_valid_owner(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        key=("dhcp-reservation","scripts/tests/test_oem_route_view.py")
        owner,h=r.BORROWED_TESTS[key]
        legacy={"source_sha256":{}}
        with patch.object(r,"SCOPES",[SimpleNamespace(name=owner,legacy="owner.json")]),patch.object(r,"read_json",return_value={"source_sha256":{key[1]:h}}),patch.object(r,"sha",return_value=h),patch.object(r,"valid",return_value=True):
            self.assertTrue(r.reviewed_test(Path.cwd(),key[0],legacy,key[1]))
            self.assertFalse(r.reviewed_test(Path.cwd(),"mandatory-read",legacy,key[1]))
            with patch.object(r,"valid",return_value=False),patch.object(r,"borrowed_historical_test",return_value=False):
                self.assertFalse(r.reviewed_test(Path.cwd(),key[0],legacy,key[1]))
            with patch.object(r,"valid",return_value=False),patch.object(r,"borrowed_historical_test",return_value=True):
                self.assertTrue(r.reviewed_test(Path.cwd(),key[0],legacy,key[1]))
            with patch.object(r,"sha",return_value="changed"):
                self.assertFalse(r.reviewed_test(Path.cwd(),key[0],legacy,key[1]))

    def test_route_borrower_survives_renewed_owner_receipt(self):
        from unittest.mock import patch
        root=Path(__file__).resolve().parents[2]
        owner=next(x for x in r.SCOPES if x.name=="route-write")
        receipt=r.read_json(root/owner.legacy)
        key=("dhcp-reservation","scripts/tests/test_oem_route_view.py")
        self.assertTrue(r.borrowed_historical_test(root,*key,owner,receipt))
        changed=dict(receipt,source_sha256=dict(receipt["source_sha256"]))
        changed["source_sha256"][key[1]]="0"*64
        self.assertFalse(r.borrowed_historical_test(root,*key,owner,changed))
        with patch.object(r,"valid",return_value=False):
            plan=r.plan(root,["dhcp-reservation","route-write"])
            self.assertEqual(plan["dhcp-reservation"]["status"],"pending")
            self.assertEqual(plan["route-write"]["status"],"pending")
            self.assertEqual(r.plan(root,["dhcp-reservation"])["dhcp-reservation"]["status"],"review_required")

    def test_legacy_registration_never_grants_active_retired_operations(self):
        from prebuild_gate import REVIEWED_RETIRED_OPS
        self.assertEqual(set(r.LEGACY_ONLY["retired-actions"][1]),REVIEWED_RETIRED_OPS)
        self.assertEqual(set(r.LEGACY_ONLY["retired-actions"][1].values()),{"SOURCE_DISABLED_REVIEWED"})
        self.assertIn("local-ui",r.RENEWABLE)
        self.assertIn("firewall-defaults",r.RENEWABLE)
        self.assertIn("session",r.RENEWABLE)
        self.assertIn("maintenance",r.RENEWABLE)
        self.assertIn("pppoe-action",r.RENEWABLE)
        self.assertIn("wan-write",r.RENEWABLE)
    def test_abbreviated_log_is_exact_and_supplemental_source_pinned(self):
        from unittest.mock import patch
        key=("local-ui","scripts/tests/test_oem_staged_local_language.py")
        h=r.SUPPLEMENTAL_SOURCES[key]
        with patch.object(r,"sha",return_value=h):
            self.assertTrue(r.reviewed_test(Path.cwd(),key[0],{"source_sha256":{}},key[1]))
        with patch.object(r,"sha",return_value="wrong"):
            self.assertFalse(r.reviewed_test(Path.cwd(),key[0],{"source_sha256":{}},key[1]))
        self.assertEqual(len(r.ABBREVIATED_LOGS),3)

    def test_registered_inventory_drives_workflow_without_hardcoded_scope_list(self):
        root=Path(__file__).resolve().parents[2]
        workflow=(root/".github/workflows/oem-updated-source.yml").read_text()
        commands=[line for line in workflow.splitlines() if "python3 rebuild/oem-updated/scoped_renewal.py" in line]
        self.assertEqual(len(commands),1)
        self.assertIn('"${scope_args[@]}"',commands[0])
        self.assertIn("scope_args=(--all-registered)", workflow)
        self.assertIn("scope_args=(--scopes pppoe-action pppoe-discovery wan-write)", workflow)
        self.assertIn('if [[ "${{ inputs.profile }}" == strict-network ]]; then', workflow)
        self.assertNotIn("--scopes",commands[0])
        self.assertTrue({"session","backup-export","restore"}<=r.RENEWABLE)
        self.assertIn("firewall-defaults",r.RENEWABLE)

    def test_firewall_renewal_requires_all_original_batches_without_promotion(self):
        from scoped_stage_receipt import FIREWALL_DEFAULTS
        from passive_stage_replay import ELIGIBLE
        from unittest.mock import patch
        import json
        root=Path(__file__).resolve().parents[2]
        self.assertNotIn("firewall-defaults",ELIGIBLE)
        self.assertNotIn("firewall-defaults",r.LEGACY_ONLY)
        registry=root/"rebuild/oem-updated/operation-acceptance.json"
        before=registry.read_bytes()
        with patch.object(r,"valid",return_value=False):
            row=r.plan_scope(root,FIREWALL_DEFAULTS)
        self.assertEqual(row["status"],"pending")
        self.assertEqual(len(row["batches"]),4)
        self.assertEqual(sum(len(b["ids"]) for b in row["batches"].values()),19)
        self.assertEqual(registry.read_bytes(),before)
        self.assertTrue(all(json.loads(before)["operations"][op]["state"]=="SOURCE_COMPLETE" for op in FIREWALL_DEFAULTS.operations))

    def test_ntp_renewal_requires_all_original_batches(self):
        from scoped_stage_receipt import NTP
        from unittest.mock import patch
        root=Path(__file__).resolve().parents[2]
        self.assertIn("ntp",r.RENEWABLE)
        with patch.object(r,"valid",return_value=False):
            row=r.plan_scope(root,NTP)
        self.assertEqual(row["status"],"pending")
        self.assertEqual(len(row["batches"]),4)
        self.assertEqual(sum(len(b["ids"]) for b in row["batches"].values()),9)

    def test_survey_wrapper_requires_pinned_javascript_dependency(self):
        from unittest.mock import patch
        key=("survey","scripts/tests/test_oem_survey_exact_stage.py")
        child="scripts/tests/test_oem_survey_view.cjs"
        h=r.SUPPLEMENTAL_SOURCES[key]
        def digest(p):return "child-hash" if str(p).endswith(child) else h
        with patch.object(r,"sha",side_effect=digest):
            self.assertTrue(r.reviewed_test(Path.cwd(),key[0],{"source_sha256":{child:"child-hash"}},key[1]))
            self.assertFalse(r.reviewed_test(Path.cwd(),key[0],{"source_sha256":{child:"changed"}},key[1]))

    def test_strict_network_history_is_exact_not_rewritten(self):
        from strict_network_evidence import HISTORICAL,SPECS,historical_ids,valid
        for scope,(rel,ids) in SPECS.items():
            self.assertEqual(historical_ids(scope,rel,HISTORICAL[rel]),list(ids))
            with self.assertRaises(ValueError):historical_ids(scope,rel,"changed")
            self.assertFalse(valid(Path.cwd(),{"native_ci_review":{}},scope))
        self.assertIsNone(historical_ids("firewall-defaults",next(iter(HISTORICAL)),"changed"))

    def test_current_strict_native_receipts_reject_tampered_evidence(self):
        import copy,json,shutil
        from strict_network_evidence import SPECS,HISTORICAL,evidence_path,valid
        root=Path(__file__).resolve().parents[2]
        for scope in SPECS:
            receipt=json.loads((root/("rebuild/oem-updated/"+scope+"-source-review.json")).read_text())
            # Historical commits retain the original CI validator.
            if "native_ci_review" not in receipt:continue
            rel=evidence_path(scope)
            with tempfile.TemporaryDirectory() as tmp:
                target=Path(tmp)
                stale=copy_receipt_inputs(root,target,receipt,{p for p in receipt["logs"] if p in HISTORICAL}|{rel})
                self.assertEqual(valid(root,receipt,scope),not stale)
                self.assertTrue(valid(target,receipt,scope))
                original=json.loads((target/rel).read_text())
                for field,value in (("conclusion","failure"),("headSha","0"*40)):
                    altered=copy.deepcopy(original);altered["run"][field]=value
                    (target/rel).write_text(json.dumps(altered))
                    changed=copy.deepcopy(receipt);changed["native_ci_review"]["sha256"]=r.sha(target/rel)
                    self.assertFalse(valid(target,changed,scope))
                altered=copy.deepcopy(original);altered["raw"]+="\nFAILED\n"
                (target/rel).write_text(json.dumps(altered))
                changed=copy.deepcopy(receipt);changed["native_ci_review"]["sha256"]=r.sha(target/rel)
                self.assertFalse(valid(target,changed,scope))
                (target/rel).unlink()
                self.assertFalse(valid(target,receipt,scope))

    def test_current_maintenance_rejects_changed_crypto_and_stage_evidence(self):
        import copy,json
        from maintenance_current_evidence import OLD_RECEIPT,PROOF,closure,valid
        root=Path(__file__).resolve().parents[2]
        receipt=json.loads((root/"rebuild/oem-updated/maintenance-source-review.json").read_text())
        if "current_stage_renewal" not in receipt:return
        from maintenance_current_evidence import CURRENT, REAL_LOG, INTEGRATED, INTEGRATED_SHA
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            inputs = receipt
            paths = {OLD_RECEIPT, CURRENT, REAL_LOG}
            if receipt["current_stage_renewal"]["path"] == INTEGRATED:
                self.assertEqual(r.sha(root / INTEGRATED), INTEGRATED_SHA)
                proof = json.loads((root / INTEGRATED).read_bytes())
                inputs = dict(receipt, source_sha256=proof["source_sha256"])
                paths.add(INTEGRATED)
                paths.update(str(Path(INTEGRATED).parent / name) for name in proof["crypto"]["logs"])
            stale = copy_receipt_inputs(root, target, inputs, paths)
            self.assertEqual(valid(root,receipt,json.loads((root/PROOF).read_text())),not stale)
            stage=json.loads((target/PROOF).read_text())
            old=json.loads((target/OLD_RECEIPT).read_text())
            self.assertTrue(valid(target,receipt,stage))
            changed=copy.deepcopy(receipt)
            changed["source_sha256"]["rebuild/oem-updated/backend/verify-only.sh"]="0"*64
            self.assertFalse(closure(target,old,changed))
            self.assertFalse(valid(target,changed,stage))
            changed=copy.deepcopy(receipt)
            changed["current_stage_renewal"]["sha256"]="0"*64
            self.assertFalse(valid(target,changed,stage))
            changed_stage=copy.deepcopy(stage)
            changed_stage["manifest_sha256"]="0"*64
            self.assertFalse(valid(target,receipt,changed_stage))
    def test_current_password_transition_rejects_missing_or_changed_binding(self):
        import copy,json
        from password_stage_transition import DIR,APP,valid
        root=Path(__file__).resolve().parents[2]
        current=json.loads((root/DIR/"current-inputs.json").read_text())
        if "footer_transition" not in current:return
        delta=json.loads((root/DIR/"stage-delta.json").read_text())
        stage=json.loads((root/"docs/oem-source-acceptance/combined-20261209/exact-stage.json").read_text())
        from exact_stage_receipt import PROOF
        import shutil
        digest = current["source_sha256"][PROOF]
        same_stage = r.sha(root / PROOF) == digest
        self.assertEqual(valid(root,current,stage,delta), same_stage)
        if not same_stage:
            # The immutable integrated app/ACL fixture predates the tools UI change.
            integrated = root / DIR / "integrated-20261218"
            fixture_commit = json.loads((integrated / "ci.json").read_text())["headSha"]
            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            fixture = Path(temp.name)
            shutil.copytree(root / DIR, fixture / DIR)
            binding = json.loads((integrated / "binding.json").read_text())
            footer = json.loads((root / DIR / "footer-transition.json").read_text())
            for path, expected in {**binding["source_sha256"], **footer["source_sha256"]}.items():
                dest = fixture / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                # The footer receipt pins the validator introduced after the app fixture.
                commit = ("ab709958b024860a2bc127cf63331bde6f813620"
                          if path == "rebuild/oem-updated/password_stage_transition.py" else fixture_commit)
                dest.write_bytes(pinned_blob(root, commit, path, expected))
            self.assertEqual(r.sha(fixture / PROOF), digest)
            root = fixture
            stage = json.loads((root / PROOF).read_text())
        self.assertTrue(valid(root,current,stage,delta))
        changed=copy.deepcopy(current)
        changed["footer_transition"]["sha256"]="0"*64
        self.assertFalse(valid(root,changed,stage,delta))
        changed=copy.deepcopy(stage)
        changed["files"][APP]="0"*64
        self.assertFalse(valid(root,current,changed,delta))

    def test_diagnostic_ui_wrapper_pins_original_node_tests(self):
        from unittest.mock import patch
        key=("diagnostics","scripts/tests/test_oem_diagnostics_ui_exact.py")
        child="scripts/tests/test_oem_diagnostics_view.js"
        h=r.SUPPLEMENTAL_SOURCES[key]
        def digest(p):return "child-hash" if str(p).endswith(child) else h
        with patch.object(r,"sha",side_effect=digest):
            self.assertTrue(r.reviewed_test(Path.cwd(),key[0],{"source_sha256":{child:"child-hash"}},key[1]))
            self.assertFalse(r.reviewed_test(Path.cwd(),key[0],{"source_sha256":{child:"changed"}},key[1]))
