"""Offline unit tests for renewal checkpoint boundaries."""
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
import scoped_renewal as r

def copy_receipt_inputs(root,target,receipt,paths):
    """Test the original positive proof against its exact captured inputs.
    A newer staging is expected to reject the stale receipt, not stop renewal.
    Only the independently verified Wi-Fi transition may supply historic bytes.
    """
    import hashlib,shutil,json
    from exact_stage_receipt import PROOF
    from wifi_regulatory_review import BASELINE,OLD_STAGE,OLD_STAGER,verified
    from stage_modules import partition,STAGER
    pins=receipt["source_sha256"]
    stale={n for n,h in pins.items() if r.sha(root/n)!=h}
    if stale:
        from policy_write_review import historical as write_predecessor
        ctx=write_predecessor(root)
        if ctx is not None:
            historical=dict(ctx[1])
            # WAN receipt pins the owner ledger before the exact three
            # renewed Wi-Fi providers; reconstruct only those archived rows.
            owner="rebuild/veci-v2/contracts/owner-final-source-evidence.json"
            if owner in stale:
                base=root/"docs/oem-source-acceptance/wifi-provider-renewal-20261215"
                receipt_hashes=json.loads((base/"receipt.json").read_text())["evidence_sha256"]
                ledger=json.loads((root/owner).read_text())
                for module in ("wifi_ap_2g","wifi_clients_access_control","wifi_survey_channel"):
                    prior=module+"-prior.json"
                    assert r.sha(base/prior)==receipt_hashes[prior]
                    ledger["modules"][module]=json.loads((base/prior).read_text())
                historical[owner]=(json.dumps(ledger,indent=2)+"\n").encode()
            if stale<=set(historical) and all(hashlib.sha256(historical[n]).hexdigest()==pins[n] for n in stale):
                for name in set(paths)|set(pins):
                    dst=target/name;dst.parent.mkdir(parents=True,exist_ok=True)
                    if name in stale:dst.write_bytes(historical[name])
                    else:shutil.copyfile(root/name,dst)
                assert all(r.sha(target/n)==h for n,h in pins.items())
                return True
        from policy_read_review import historical as policy_predecessor
        ctx=policy_predecessor(root)
        if ctx is not None and stale<=set(ctx[1]) and all(hashlib.sha256(ctx[1][n]).hexdigest()==pins[n] for n in stale):
            for name in set(paths)|set(pins):
                dst=target/name;dst.parent.mkdir(parents=True,exist_ok=True)
                if name in stale:dst.write_bytes(ctx[1][name])
                else:shutil.copyfile(root/name,dst)
            assert all(r.sha(target/n)==h for n,h in pins.items())
            return True
        from legacy_read_review import historical
        ctx=historical(root)
        if ctx is not None and stale<=set(ctx[1]) and all(hashlib.sha256(ctx[1][n]).hexdigest()==pins[n] for n in stale):
            for name in set(paths)|set(pins):
                dst=target/name;dst.parent.mkdir(parents=True,exist_ok=True)
                if name in stale:dst.write_bytes(ctx[1][name])
                else:shutil.copyfile(root/name,dst)
            assert all(r.sha(target/n)==h for n,h in pins.items())
            return True
        if stale=={PROOF}:
            from openvpn_observation_review import prior_proof,BASE as VPN_BASE,BASELINE_SHA as VPN_BASELINE
            proof=json.loads((root/PROOF).read_text())
            prior=prior_proof(root,proof)
            assert prior is not None and pins[PROOF]==VPN_BASELINE
            historical={PROOF:(root/VPN_BASE/"baseline-exact-stage.json").read_bytes()}
            for name in set(paths)|set(pins):
                dst=target/name;dst.parent.mkdir(parents=True,exist_ok=True)
                if name in historical:dst.write_bytes(historical[name])
                else:shutil.copyfile(root/name,dst)
            assert all(r.sha(target/n)==h for n,h in pins.items())
            return True
        if stale!={PROOF,str(STAGER)}:
            raise AssertionError("unreviewed receipt source drift: "+str(stale))
        proof=json.loads((root/PROOF).read_text())
        from wifi_observation_review import previous_stager,BASE as OBS_BASE,BASELINE_SHA
        from wifi_regulatory_review import retained
        prior=previous_stager(root,proof)
        if prior is not None and pins[PROOF]==BASELINE_SHA and hashlib.sha256(prior).hexdigest()==pins[str(STAGER)]:
            historical={PROOF:(root/OBS_BASE/"baseline-exact-stage.json").read_bytes(),str(STAGER):prior}
        elif pins[PROOF]==OLD_STAGE and pins[str(STAGER)]==OLD_STAGER and retained(root,proof):
            parts=partition(prior if prior is not None else (root/STAGER).read_bytes())
            parts.pop("wifi-regulatory")
            historical={PROOF:(root/BASELINE).read_bytes(),str(STAGER):b"".join(parts.values())}
        else:
            raise AssertionError("unreviewed historical stage transition")
    else:historical={}
    for name in set(paths)|set(pins):
        dst=target/name;dst.parent.mkdir(parents=True,exist_ok=True)
        if name in historical:dst.write_bytes(historical[name])
        else:shutil.copyfile(root/name,dst)
    assert all(r.sha(target/n)==h for n,h in pins.items())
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
        self.assertIn("--all-registered",commands[0])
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
        from maintenance_current_evidence import CURRENT,REAL_LOG
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)
            stale=copy_receipt_inputs(root,target,receipt,{OLD_RECEIPT,CURRENT,REAL_LOG})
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
