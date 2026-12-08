"""Run the field collector against isolated command fixtures, never the live network."""
import os, subprocess, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SCRIPT=ROOT/"scripts/uat/we5927-outage-readonly.sh"

class OutageSnapshot(unittest.TestCase):
    def run_case(self, mode, board="zbt-we5927"):
        with tempfile.TemporaryDirectory() as tmp:
            t=Path(tmp)
            fixture=t/"snapshot.sh"
            source=SCRIPT.read_text().replace("/tmp/sysinfo/board_name",str(t/"board"))
            (t/"board").write_text(board+"\n")
            # Stub all network calls; filesystem reads are confined to the fixture.
            for path,val in (("/sys/class/net/usb0/carrier","1"),("/proc/uptime","123.45 0.00"),("/proc/meminfo","MemAvailable: 12345 kB"),("/proc/sys/net/netfilter/nf_conntrack_count","5"),("/proc/sys/net/netfilter/nf_conntrack_max","100"),("/etc/openwrt_release","DISTRIB_RELEASE=fixture"),("/proc/sys/net/ipv4/ip_forward","1")):
                f=t/path.lstrip("/");f.parent.mkdir(parents=True,exist_ok=True);f.write_text(val+"\n");source=source.replace(path,str(f))
            # Replace remaining dynamic sysfs paths with private empty fixture paths.
            source=source.replace("/sys/class/net/usb0/statistics/",str(t/"statistics")+"/")
            source=source.replace("/sys/class/net/br-lan",str(t/"br-lan"))
            source=source.replace("/proc/sys/net/netfilter/nf_conntrack_$k",str(t/"proc/sys/net/netfilter/nf_conntrack_$k"))
            fixture.write_text(source)
            commands={
              "ip":"""#!/bin/sh
case "$*" in
 "-4 addr show dev usb0") echo 'inet 192.0.2.2/24';;
 "-4 route show default dev usb0") echo 'default via 192.0.2.1 dev usb0';;
 "-4 route get 1.1.1.1") echo '1.1.1.1 via 192.0.2.1 dev usb0';;
esac
""",
              "ping":"""#!/bin/sh
case "$*" in *192.0.2.1) [ "$MODE" != gateway_fail ];; *) [ "$MODE" != egress_fail ];; esac
""",
              "curl":"""#!/bin/sh
if [ "$MODE" = egress_fail ]; then printf 000; exit 28; fi
case "$*" in *--resolve*) printf 200;; *https*) if [ "$MODE" = dns_fail ]; then printf 000; exit 6; else printf 200; fi;; *) printf 301;; esac
""",
              "timeout":"""#!/bin/sh
shift
exec "$@"
""",
              "nslookup":"""#!/bin/sh
if [ "$MODE" = dns_fail ] && [ "$#" -eq 1 ]; then exit 1; fi
printf 'Server: 192.0.2.1\nName: example.com\nAddress 1: 192.0.2.5\n'
""",
              "pidof":"""#!/bin/sh
echo 123
""",
              "uci":"""#!/bin/sh
case "$*" in *network.lte.peerdns) echo 0;; *flow_offloading_hw) echo 0;; *flow_offloading) echo 1;; *) exit 1;; esac
""",
              "logread":"""#!/bin/sh
printf 'nf_conntrack: table full, dropping packet\nOut of memory\nusb 1-1: USB disconnect\nprivate test marker\n'
"""
            }
            for n,s in commands.items():
                p=t/n;p.write_text(s);p.chmod(0o700)
            env={**os.environ,"PATH":str(t)+":"+os.environ["PATH"],"MODE":mode}
            r=subprocess.run(["sh",str(fixture)],env=env,text=True,capture_output=True,timeout=8)
            return r.returncode,dict(line.split("=",1) for line in r.stdout.splitlines() if "=" in line)

    def test_dns_failure_separated_from_tls_and_forwarding(self):
        rc,d=self.run_case("dns_fail")
        self.assertEqual(rc,0)
        self.assertEqual(d["gateway_icmp"],"pass")
        self.assertEqual(d["dns_bypassed_tls"],"curl_rc_0_http_200")
        self.assertEqual(d["normal_tls"],"curl_rc_6_http_000")
        self.assertEqual(d["router_dns"],"failed_or_unverified")
        self.assertEqual(d["modem_gateway_dns"],"resolved")
        self.assertEqual(d["client_forwarding"],"not_tested")
        self.assertEqual(d["configuration_modified"],"no")
        self.assertEqual(d["ipv4_forwarding"],"1")
        self.assertEqual(d["configured_software_offload"],"1")
        self.assertEqual(d["configured_hardware_offload"],"0")
        self.assertEqual(d["lte_peerdns"],"0")
        self.assertEqual(d["recent_conntrack_full_messages"],"1")
        self.assertEqual(d["recent_oom_messages"],"1")
        self.assertEqual(d["recent_usb_error_messages"],"1")
    def test_egress_and_gateway_not_inferred_from_carrier(self):
        rc,d=self.run_case("egress_fail")
        self.assertEqual(rc,0)
        self.assertEqual(d["usb_carrier"],"1")
        self.assertEqual(d["gateway_icmp"],"pass")
        self.assertEqual(d["lte_public_icmp_1"],"failed")
        self.assertEqual(d["numeric_http"],"curl_rc_28_http_000")
        rc,d=self.run_case("gateway_fail")
        self.assertEqual(d["usb_carrier"],"1")
        self.assertEqual(d["gateway_icmp"],"failed")
    def test_other_board_stops_before_network_checks(self):
        rc,d=self.run_case("dns_fail",board="other")
        self.assertEqual(rc,2)
        self.assertEqual(d,{})
