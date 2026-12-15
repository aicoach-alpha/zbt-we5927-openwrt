"""Synthetic preflight fixtures; no real signing or hardware claim."""
import json,hashlib,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ci"))
import we5927_candidate_recovery_preflight as x
from test_we5927_recovery_format_gate_20261127 import image_bytes
def digest(b):return hashlib.sha256(b).hexdigest()
class CurrentRecoveryPreflight(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.d=Path(t.name)
        self.commit="a"*40;self.unsigned=image_bytes("vendor")
        self.signed=image_bytes("signed");self.key=b"fixture only"
        for n,data in ((x.IMAGE,self.unsigned),("signed.bin",self.signed),("stock.bin",image_bytes("vendor")),("pub",self.key),("ROM_PAYLOADS.json",b"{}"),("MT7603_ROM_PROVENANCE.json",b"{}"),("DO_NOT_FLASH.txt",b"not flash")):
            (self.d/n).write_bytes(data)
        (self.d/"BUILD_PROVENANCE.txt").write_text("build_sha="+self.commit+"\n")
        (self.d/"OPENWRT_PIN.txt").write_text(x.PIN+"\n")
        (self.d/"SHA256SUMS").write_text(digest(self.unsigned)+"  "+x.IMAGE+"\n")
        (self.d/"OPENWRT_METADATA.json").write_text(json.dumps({"supported_devices":["zbtlink,zbt-we5927"],"version":{"target":"ramips/mt76x8","version":"25.12.6"}}))
        self.report={"schema":"veci-v2-unsigned-candidate.v1","build_sha":self.commit,"image_filename":x.IMAGE,"release_state":"UNSIGNED_LABORATORY_ONLY","flash_allowed":False,"signing_and_trust_anchor":"not_verified","physical_and_72h_uat":"not_run","ci_build_and_embedded_squashfs_gate":"pass","ci_core_content_and_no_luci_gate":"pass","openwrt_source_pin":x.PIN,"board":"zbtlink,zbt-we5927","target":"ramips/mt76x8","openwrt_version":"25.12.6","rom_payload_manifest_sha256":digest(b"{}"),"mt7603_rom_provenance_sha256":digest(b"{}"),"image_sha256":digest(self.unsigned),"image_bytes":len(self.unsigned),"firmware_partition_bytes":x.MTD_MAX,"minimum_free_partition_reserve_bytes":x.MINIMUM_FREE_PARTITION_BYTES,"remaining_partition_bytes":x.MTD_MAX-len(self.unsigned)}
        self.write_report()
        self.ci={"headSha":self.commit,"status":"completed","conclusion":"success","databaseId":123,"jobs":[{"name":"full-laboratory-image","status":"completed","conclusion":"success","steps":[{"name":n,"status":"completed","conclusion":"success"} for n in (x.PREPARE,x.EXPORT)]}]}
    def write_report(self):(self.d/"VERIFICATION_REPORT.json").write_text(json.dumps(self.report))
    def test_current_candidate_prepare_and_stale_rejected(self):
        h,data=x.prepare(self.d,self.ci,self.commit)
        self.assertEqual(data,self.unsigned);self.assertFalse(h["flash_allowed"])
        self.assertEqual(h["unsigned_sha256"],digest(self.unsigned))
        with self.assertRaises(x.GateError):x.prepare(self.d,self.ci,"b"*40)
        self.ci["jobs"][0]["steps"][1]["conclusion"]="skipped"
        with self.assertRaises(x.GateError):x.prepare(self.d,self.ci,self.commit)
    def test_bad_manifest_and_image_rejected(self):
        self.report["rom_payload_manifest_sha256"]="0"*64;self.write_report()
        with self.assertRaises(x.GateError):x.prepare(self.d,self.ci,self.commit)
        self.report["rom_payload_manifest_sha256"]=digest(b"{}");self.write_report()
        (self.d/x.IMAGE).write_bytes(self.unsigned+b"altered")
        with self.assertRaises(x.GateError):x.prepare(self.d,self.ci,self.commit)
    def test_mocked_crypto_and_actual_synthetic_models_do_not_authorize(self):
        args=(self.d,self.ci,self.commit,self.d/"signed.bin",digest(self.signed),self.d/"stock.bin",self.d/"pub")
        result={"signature":"PASS","unsigned_payload_byte_identical":True,"unsigned_sha256":digest(self.unsigned),"signed_sha256":digest(self.signed),"trust_fingerprint":x.KEY_NAME,"flash_allowed":False}
        with patch.object(x,"VENDOR_SHA",digest(self.unsigned)),patch.object(x,"KEY_SHA",digest(self.key)),patch.object(x,"bind_signed",return_value=result):
            r=x.verify_returned(*args)
            self.assertEqual(r["offline_bundle"],"PASS")
            self.assertFalse(r["flash_allowed"]);self.assertFalse(r["release_permitted"])
            self.assertEqual(r["physical_recovery"],"NOT_TESTED")
        with patch.object(x,"VENDOR_SHA",digest(self.unsigned)),patch.object(x,"KEY_SHA",digest(self.key)),patch.object(x,"bind_signed",side_effect=x.GateError("bad signature")),patch.object(x,"evaluate") as model:
            with self.assertRaises(x.GateError):x.verify_returned(*args)
            model.assert_not_called()
