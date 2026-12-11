"""Five read-only policy inventory routes, exact staged gateway, offline fixtures."""
import os
import unittest
from pathlib import Path
import test_oem_module_status as fixtures

ROOT=Path(__file__).resolve().parents[2]
OPS=("get_acl_rule","get_acl_status","get_mac_blacklist","get_parents_ctrl_rule","get_parents_ctrl_status")

@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class PolicyGateway(unittest.TestCase):
    def test_read_only_policy_routes(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        for dest,src in (
            ("www/cgi-bin/webapi","webapi"),
            ("usr/libexec/oem-updated/read-only-adapter","read-only-adapter.sh"),
        ):
            self.assertEqual((pkg/"files"/dest).read_bytes(),
                (ROOT/"rebuild/oem-updated/backend"/src).read_bytes())
        f=fixtures.ModuleStatus()
        f.setUp()
        self.addCleanup(f.doCleanups)
        for op in OPS:
            with self.subTest(op=op):
                q={"QUERY_STRING":"op="+op}
                self.assertIn("ADAPTER_CALLED:"+op,f.run_script("gateway",**q).stdout)
                for args in ({"REQUEST_METHOD":"POST"},{"HTTP_X_OEM_SESSION":""},{"PERMIT":"false"}):
                    r=f.run_script("gateway",**q,**args).stdout
                    self.assertNotIn("ADAPTER_CALLED",r)
                    self.assertIn("method refused" if "REQUEST_METHOD" in args else "access denied",r)
