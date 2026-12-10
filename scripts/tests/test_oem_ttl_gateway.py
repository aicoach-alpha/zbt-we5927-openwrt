"""Verify the staged TTL CGI boundary without applying firewall changes.

Full package acceptance remains a separate gate.
"""
import os
import subprocess
import unittest
from pathlib import Path
import test_oem_module_status as fixtures

ROOT=Path(__file__).resolve().parents[2]

@unittest.skipUnless(os.getenv("VECI_TEST_OEM_STAGED"),"exact stage required")
class TtlGateway(unittest.TestCase):
    def test_authenticated_read_and_confirmed_write_route(self):
        pkg=Path(os.environ["VECI_TEST_OEM_STAGED"])
        for file,source in (
            ("files/www/cgi-bin/webapi","webapi"),
            ("files/usr/libexec/oem-updated/read-only-adapter","read-only-adapter.sh"),
            ("files/usr/libexec/oem-updated/write-adapter","write-adapter.sh"),
        ):
            self.assertEqual((pkg/file).read_bytes(),
                             (ROOT/"rebuild/oem-updated/backend"/source).read_bytes())
        f=fixtures.ModuleStatus()
        f.setUp()
        self.addCleanup(f.doCleanups)
        g=f.root/"gateway"
        g.write_text(g.read_text().replace(
            "/usr/libexec/oem-updated/write-adapter",str(f.root/"gateway-adapter")))
        for op,method,wrong in (("get_ttl","GET","POST"),("set_ttl","POST","GET")):
            q={"QUERY_STRING":"op="+op}
            denied=f.run_script("gateway",**q,REQUEST_METHOD=wrong).stdout
            self.assertIn("method refused",denied)
            self.assertNotIn("ADAPTER_CALLED",denied)
            for patch in ({"HTTP_X_OEM_SESSION":""},{"PERMIT":"false"}):
                denied=f.run_script("gateway",**q,REQUEST_METHOD=method,**patch).stdout
                self.assertIn("access denied",denied)
                self.assertNotIn("ADAPTER_CALLED",denied)
        self.assertIn("ADAPTER_CALLED:get_ttl",
                      f.run_script("gateway",QUERY_STRING="op=get_ttl").stdout)
        q={"QUERY_STRING":"op=set_ttl","REQUEST_METHOD":"POST"}
        denied=f.run_script("gateway",**q).stdout
        self.assertIn("JSON required",denied)
        self.assertNotIn("ADAPTER_CALLED",denied)
        body='{"revision":"'+'a'*64+'","ttl_enabled":"0","confirmation":"DISABLE_FORWARD_TTL"}'
        r=subprocess.run(["sh",str(g)],env=dict(f.env,**q,CONTENT_TYPE="application/json",
                         CONTENT_LENGTH=str(len(body))),input=body,text=True,capture_output=True,timeout=5)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn("ADAPTER_CALLED:set_ttl",r.stdout)
