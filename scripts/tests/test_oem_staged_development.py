"""Independent development lanes; no acceptance promotion."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"rebuild/oem-updated"))
import staged_development as s
import adapter_development as a
import stage_modules as m
import development_checkpoints as c

class StagedDevelopment(unittest.TestCase):
    def setUp(self):
        self.before=(ROOT/m.STAGER).read_bytes()
    def local(self):
        data=self.before.replace(b"def stage(image, out):",b"def render_inventory(client_code):\n    return client_code\n\ndef stage(image, out):",1)
        return data.replace(b"client.write_text(client_code.replace(old,new))",b"client.write_text(render_inventory(client_code.replace(old,new)))",1)
    def test_registered_helper_is_local(self):
        r=s.local_helper_impact(self.before,self.local())
        self.assertEqual(r["changed_modules"],["client"])
        self.assertEqual(r["local_helpers"],["render_inventory"])
        self.assertFalse(r["requires_shared_review"])
        self.assertFalse(r["flash_allowed"])
    def test_shared_or_multiple_helper_references_stay_strict(self):
        for data in (b"# extra shared change\n"+self.local(),
                     self.local().replace(b"data = image.read_bytes()",b"data = render_inventory(image.read_bytes())",1),
                     self.local().replace(b"def render_inventory(client_code):",b"def render_inventory(client_code=''):",1)):
            with self.subTest():
                self.assertIn("shared-prefix",s.local_helper_impact(self.before,data)["requires_shared_review"])
    def test_pending_stage_does_not_block_independent_adapter_tests(self):
        info={"groups":{"read.fixture":("test_x.X.test_x",)},"requires_review":["separate stage review"]}
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"
            argv=["adapter_development",str(ROOT),str(ROOT),str(out),"--run"]
            with patch.object(sys,"argv",argv),patch.object(a,"plan",return_value=info),patch.object(a,"run_selected",return_value=[{"ok":True}]) as run:
                self.assertEqual(a.main(),2);run.assert_called_once()
            result=json.loads((out/"result.json").read_text())
            self.assertTrue(result["all_selected_pass"])
            self.assertEqual(result["requires_review"],info["requires_review"])
            self.assertFalse(result["flash_allowed"])
    def test_bounded_process_timeout(self):
        code="import time; print('started',flush=True); time.sleep(10)"
        rc,log=a.bounded_test([sys.executable,"-c",code],ROOT,dict(os.environ),seconds=0.4)
        self.assertEqual(rc,-1);self.assertIn("started",log);self.assertIn("DEVELOPMENT_GROUP_TIMEOUT",log)
    def test_checkpoint_only_exact_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);i={"candidate":"exact","development_only":True}
            name="test_x.X.test_x";log=p/(name+".txt");row=p/(name+".json")
            (p/"checkpoint.json").write_text(json.dumps(i))
            log.write_text("test_x (test_x.X.test_x) ... ok\n\nRan 1 test\n\nOK\n")
            record={"test":name,"ok":True,"exit_code":0,"log_sha256":a.digest(log),"checkpoint_identity_sha256":c.canonical(i)}
            row.write_text(json.dumps(record))
            self.assertEqual(set(s.recover(p,i,[name])),{name})
            log.write_text("failed\n");record["log_sha256"]=a.digest(log);row.write_text(json.dumps(record))
            self.assertFalse(s.recover(p,i,[name]))
            with self.assertRaises(ValueError):s.recover(p,dict(i,candidate="new"),[name])
    def test_test_ids_deduplicated_across_lanes(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);src=r/"scripts/tests";src.mkdir(parents=True)
            (src/"test_x.py").write_text("fixture")
            out=r/"out";out.mkdir();name="test_x.X.test_x"
            log="test_x (test_x.X.test_x) ... ok\n\nRan 1 test\n\nOK\n"
            plan={"groups":{"read.x":[name],"stage.x":[name]},"requires_review":[]}
            with patch.object(a,"bounded_test",return_value=(0,log)) as run:
                result=s.execute(r,r,out,plan,2)
                run.assert_called_once();self.assertTrue(result["all_selected_pass"])
                self.assertEqual(result["executed_tests"],[name])

class Capacity(unittest.TestCase):
    def test_high_load_and_pressure_serialize(self):
        import development_capacity as cap
        self.assertEqual(cap.choose(2,4,10,75)["effective_workers"],1)
        self.assertEqual(cap.choose(2,4,1,25)["effective_workers"],1)
        self.assertEqual(cap.choose(2,4,1,5)["effective_workers"],2)
        self.assertEqual(cap.choose(1,4,1,5)["effective_workers"],1)
    def test_native_slot_contended_then_released(self):
        import development_capacity as cap
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)/"lock"
            with cap.native_slot(directory=directory):
                with self.assertRaises(cap.ResourceBusy):
                    with cap.native_slot(wait=0.05,directory=directory):self.fail("double owner")
            with cap.native_slot(wait=0.05,directory=directory):pass
    def test_native_slot_released_on_exception(self):
        import development_capacity as cap
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)/"lock"
            with self.assertRaises(RuntimeError):
                with cap.native_slot(directory=directory):raise RuntimeError("fixture")
            with cap.native_slot(wait=0.05,directory=directory):pass

class ResourceAdmission(unittest.TestCase):
    def test_severe_io_and_memory_pressure_distinct_from_test_failure(self):
        import development_capacity as cap
        for opts,reason in (({"io_full":42},"io_full_pressure"),
                            ({"memory_full":15},"memory_full_pressure"),
                            ({"mem_mib":1024},"low_available_memory")):
            result=cap.choose(2,4,2,5,**opts)
            self.assertFalse(result["native_admitted"])
            self.assertEqual(result["effective_workers"],1)
            self.assertIn(reason,result["defer_reasons"])
        self.assertTrue(cap.choose(2,4,10,30,io_full=2,memory_full=0,mem_mib=4096)["native_admitted"])
    def test_deferred_native_does_not_spawn(self):
        import contextlib
        import development_capacity as cap
        admission=cap.choose(1,4,2,1,io_full=42)
        with patch.object(cap,"native_slot",return_value=contextlib.nullcontext()),patch.object(cap,"capacity",return_value=admission),patch.object(a.subprocess,"Popen") as child:
            rc,log=a.bounded_test(["unused"],ROOT,dict(os.environ),native=True)
            self.assertEqual(rc,-3)
            self.assertIn("DEVELOPMENT_RESOURCE_DEFERRED",log)
            child.assert_not_called()

class AdmissionCooldown(unittest.TestCase):
    def test_transient_stall_recovers_before_execution(self):
        import development_capacity as cap
        busy=cap.choose(1,4,1,1,io_full=30)
        ready=cap.choose(1,4,1,1,io_full=2)
        with patch.dict(os.environ,{"VECI_RESOURCE_WAIT_SECONDS":"75"}),patch.object(cap,"capacity",side_effect=[busy,ready]),patch.object(cap.time,"sleep") as sleep:
            result=cap.admission_wait()
        self.assertTrue(result["native_admitted"])
        self.assertEqual(result["admission_samples"],2)
        sleep.assert_called_once()
    def test_persistent_stall_is_bounded_and_not_pass(self):
        import development_capacity as cap
        busy=cap.choose(1,4,1,1,io_full=30)
        with patch.dict(os.environ,{"VECI_RESOURCE_WAIT_SECONDS":"3"}),patch.object(cap,"capacity",return_value=busy),patch.object(cap.time,"monotonic",side_effect=[0,0,3,3]),patch.object(cap.time,"sleep") as sleep:
            result=cap.admission_wait()
        self.assertFalse(result["native_admitted"])
        self.assertEqual(result["admission_samples"],2)
        sleep.assert_called_once_with(3)
    def test_no_unbounded_wait(self):
        import development_capacity as cap
        with patch.dict(os.environ,{"VECI_RESOURCE_WAIT_SECONDS":"91"}):
            with self.assertRaises(ValueError):cap.admission_wait()

class RegulatoryComponentPlanning(unittest.TestCase):
    def test_only_exact_two_asset_source_substitution_is_local(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);base,candidate,old,new=[root/x for x in ("base","candidate","old","new")]
            rel=Path("rebuild/oem-updated/frontend/wifi-regulatory-method.js")
            for p,v in ((base,b"getOptions:async function(){return 1}"),(candidate,b"getOptions:async function(){return 2}")):
                f=p/rel;f.parent.mkdir(parents=True);f.write_bytes(v)
            assets=["files/www/assets/js/"+n for n in m.ASSETS["wifi-regulatory"]]
            for asset in assets:
                for p,src in ((old,base),(new,candidate)):
                    f=p/asset;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b"prefix"+(src/rel).read_bytes()+b"suffix")
            initial={"changed_modules":[],"requires_shared_review":[],"expected_changed_assets":[],"actual_restage_required":False}
            result=s.classify_regulatory_view_edit(base,candidate,old,new,initial)
            self.assertEqual(result["changed_modules"],["wifi-regulatory"])
            self.assertEqual(result["expected_changed_assets"],sorted(assets))
            self.assertTrue(result["source_only_component_edit"])
            (new/assets[0]).write_bytes((new/assets[0]).read_bytes()+b"unexpected")
            self.assertEqual(s.classify_regulatory_view_edit(base,candidate,old,new,initial),initial)
            self.assertEqual(s.classify_regulatory_view_edit(base,candidate,old,new,dict(initial,requires_shared_review=["shared"])),dict(initial,requires_shared_review=["shared"]))
    def test_native_stage_tests_use_native_slot_and_actual_candidate_proof(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);out=root/"out";out.mkdir()
            pkg=root/"package";pkg.mkdir()
            (pkg/"asset").write_text("actual")
            src=root/"scripts/tests";src.mkdir(parents=True)
            ids=s.STAGED_TESTS["wifi-regulatory"]
            for t in ids:(src/(t.split(".")[0]+".py")).write_text("fixture")
            proof={"files":{"asset":c.sha(pkg/"asset")}}
            plan={"groups":{"stage.wifi-regulatory":ids},"requires_review":[],"candidate_stage":proof}
            def run(command,candidate,env,native=False):
                test=command[-1]
                self.assertEqual(native,test in s.NATIVE_STAGED_TESTS)
                self.assertEqual(json.loads(Path(env["VECI_TEST_OEM_STAGE_PROOF"]).read_text()),proof)
                return 0,test.rsplit(".",1)[1]+" ("+test+") ... ok\n\nRan 1 test\n\nOK\n"
            with patch.object(a,"bounded_test",side_effect=run):
                result=s.execute(root,pkg,out,plan)
            self.assertTrue(result["all_selected_pass"])
            (pkg/"asset").write_text("drift")
            with self.assertRaises(ValueError):s.execute(root,pkg,out,plan)
