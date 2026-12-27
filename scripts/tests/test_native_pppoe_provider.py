"""Native discovery provider with isolated board, UCI and command fixtures."""
import fcntl,json,os,subprocess,tempfile,time,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
@unittest.skipUnless(os.environ.get("VECI_LIBUBOX_PREFIX") and Path(os.environ.get("VECI_LIBUBOX_PREFIX",""),"bin/jshn").is_file(),"native libubox required")
class NativePppoeProvider(unittest.TestCase):
 def test_discovery_and_status_never_create_session(self):
  prefix=Path(os.environ["VECI_LIBUBOX_PREFIX"])
  jshn=prefix/"share/libubox/jshn.sh"
  self.assertTrue(jshn.is_file())
  with tempfile.TemporaryDirectory() as tmp:
   d=Path(tmp);(d/"net/eth0.2").mkdir(parents=True)
   (d/"network").write_text("fixture")
   (d/"board").write_text("zbtlink,zbt-we5927\n")
   (d/"board.json").write_text("{}")
   def cmd(name,body):
    p=d/name;p.write_text("#!/bin/sh\n"+body+"\n");p.chmod(0o700)
   cmd("uci",'''case "$*" in
 "-q get network.lan"|"-q get network.wan") echo interface;;
 "-q get network.lan.proto") echo static;;
 "-q get network.wan.proto") echo "${CONFIG_PROTO:-pppoe}";;
 "-q get network.wan.username"|"-q get network.wan.password") echo fixture;;
 "-q get network.wan.device") echo "${WAN_DEVICE:-eth0.2}";;
 "-q get network.lte.device") echo "${LTE_DEVICE:-usb0}";;
 "-q get network.lan.device") echo "${LAN_DEVICE:-br-lan}";;
 *) exit 99;;
esac''')
   cmd("jsonfilter", """case "$*" in
 "-i "*"-e @.network.wan.device") echo "${EXPECTED_DEVICE:-eth0.2}";;
 "-e @.proto") cat >/dev/null;echo "${LIVE_PROTO:-pppoe}";;
 "-e @.up") cat >/dev/null;echo "${UP:-true}";;
 "-e @.pending") cat >/dev/null;echo "${PENDING:-false}";;
 '-e @["ipv4-address"][0].address') cat >/dev/null;echo "${IPV4-192.0.2.10}";;
 *) exit 99;;
esac""")
   cmd("ubus",'''[ "$*" = "-t 3 call network.interface.wan status {}" ] || exit 99
echo "{}"''')
   cmd("pppoe-discovery",'''[ "$*" = "-I eth0.2" ] || exit 99
printf '%s\\n' "$*" >> "$CALLS"
if [ "${LONG_OUTPUT:-0}" = 1 ]; then head -c 4096 /dev/zero | tr '\\000' A; else printf 'fixture AC\\n'; fi
exit "${RESULT:-0}"''')
   cmd("timeout",'''[ "$1" = 12 ] || exit 99
shift
exec "$@"''')
   src=(ROOT/"rebuild/veci-v2/packages/veci-v2-runtime/veci2-interfaces").read_text()
   for old,new in (("/tmp/sysinfo/board_name",d/"board"),("/etc/config/network",d/"network"),("/etc/board.json",d/"board.json"),("/sys/class/net/",str(d/"net")+"/"),("/var/lock/veci2-ipv6.lock",d/"lock"),("/usr/share/libubox/jshn.sh",jshn),("/usr/sbin/pppoe-discovery",d/"pppoe-discovery")):
    self.assertIn(old,src);src=src.replace(old,str(new))
   (d/"provider").write_text(src)
   env=dict(os.environ,PATH=str(d)+":"+str(prefix/"bin")+":"+os.environ["PATH"],LD_LIBRARY_PATH=str(prefix/"lib")+":"+os.getenv("LD_LIBRARY_PATH",""),CALLS=str(d/"calls"))
   def call(expect_busy=False,method="pppoeDiscovery",**e):
    if not expect_busy:
     # Wait for the preceding fixture process tree to release its real lock.
     # The provider itself still uses its original nonblocking flock.
     with (d/"lock").open("a") as lock:
      deadline=time.monotonic()+2
      while True:
       try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(lock,fcntl.LOCK_UN);break
       except BlockingIOError:
        if time.monotonic()>=deadline: self.fail("prior fixture did not release lock")
        time.sleep(.02)
    p=subprocess.run(["busybox","ash",str(d/"provider"),"call",method],input="{}",text=True,capture_output=True,env=env|e,timeout=5)
    self.assertEqual(p.returncode,0,p.stderr);return json.loads(p.stdout)
   for result in ("0","124"):
    r=call(RESULT=result);self.assertTrue(r["ok"],(result,r));self.assertEqual(r["exit_code"],int(result));self.assertEqual(r["interface"],"eth0.2");self.assertIs(r["session_established"],False)
   self.assertEqual(len(call(LONG_OUTPUT="1")["output"]),2048)
   count=(d/"calls").read_text()
   for e in (dict(WAN_DEVICE="usb0"),dict(LTE_DEVICE="eth0.2"),dict(LAN_DEVICE="eth0.2"),dict(EXPECTED_DEVICE="usb0")):
    self.assertEqual(call(**e)["error"],"ethernet_wan_unverified")
   with (d/"lock").open("a") as f:
    fcntl.flock(f,fcntl.LOCK_EX);self.assertEqual(call(expect_busy=True)["error"],"busy")
   (d/"pppoe-discovery").chmod(0o600)
   self.assertEqual(call()["error"],"discovery_tool_unavailable")
   for state_env,state,ip in (
    ({},"connected","192.0.2.10"),
    (dict(PENDING="true"),"connecting",""),
    (dict(UP="false"),"disconnected",""),
    (dict(LIVE_PROTO="dhcp"),"pending_activation",""),
    (dict(CONFIG_PROTO="dhcp"),"not_configured",""),
    (dict(IPV4=""),"link_up_no_ipv4",""),
    (dict(IPV4="0.0.0.0"),"link_up_no_ipv4",""),
   ):
    r=call(method="pppoeStatus",**state_env)
    self.assertTrue(r["ok"],r);self.assertEqual(r["state"],state);self.assertEqual(r["ipv4"],ip)
    self.assertIs(r["internet_verified"],False)
    self.assertEqual(len(r["revision"]),64)
    self.assertNotIn("password",r);self.assertNotIn("username",r)
   self.assertEqual(call(method="pppoeStatus",UP="unknown")["error"],"invalid_wan_state")
   self.assertEqual((d/"calls").read_text(),count)
   self.assertEqual((d/"network").read_text(),"fixture")
