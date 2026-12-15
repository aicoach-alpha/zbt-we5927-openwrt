"""Explicit, reusable offline source dependencies for OEM adapter reviews.

The authoritative CLI must still match every staged package byte. This lane
only retains verified source evidence across registered unrelated changes.
It cannot promote an operation to functional, hardware or release acceptance.
"""
import json
import subprocess
from dataclasses import dataclass

from adapter_modules import (ADAPTER, MODULES, WRITE_ADAPTER, WRITE_MODULES,
                             assemble, digest, partition)
from adapter_development import TESTS
from exact_stage_receipt import BACKEND, PROOF, valid as exact_valid, matches_package

SCHEMA = "oem-scoped-source-receipt.v1"
STAGER = "rebuild/oem-updated/stage_variant.py"
STAGED_ADAPTER = "files/usr/libexec/oem-updated/read-only-adapter"
ADAPTERS = {
    "read": (ADAPTER, MODULES, STAGED_ADAPTER),
    "write": (WRITE_ADAPTER, WRITE_MODULES, "files/usr/libexec/oem-updated/write-adapter"),
}

@dataclass(frozen=True)
class Scope:
    name: str
    operations: tuple
    groups: tuple  # (variant, explicitly reviewed module groups)

    @property
    def legacy(self):
        return "rebuild/oem-updated/" + self.name + "-source-review.json"

    @property
    def receipt(self):
        return "rebuild/oem-updated/" + self.name + "-scoped-review.json"

TUNNEL = Scope("tunnel-inventory", ("get_n2n_status", "get_ss_dns", "get_ss_redir",
                                  "get_ss_tunnel_info"),
               (("read", ("get_n2n", "get_ss_dns")),))
DISK = Scope("disk-read", ("get_disk",), (("read", ("get_disk","get_lan_status","get_system_status")),))
MESH = Scope("mesh-read", ("get_mesh_topology",), (("read", ("get_mesh_topology",)),))
ROUTE_READ = Scope('route-read', ('get_static_route',), (("read", ('get_static_route', 'get_parents_ctrl_rule', 'get_nat_acceleration')),))
IMEI = Scope('imei', ('get_imei',), (("read", ('get_imei', 'get_4g', 'get_netwatchdog', 'get_wifi_power')),))
WAN_READ = Scope('wan-read', ('get_wan_config',), (("read", ('get_wan_config', 'get_wifi_guest', 'get_pppoe_status')),))
SMB_INVENTORY = Scope('smb-inventory', ('get_samba_info',), (("read", ('get_samba_info',)),))
DASHBOARD = Scope('dashboard-current', ('get_system_status', 'app_home', 'home_json', 'get_log_list'), (("read", ('get_system_status', 'app_home', 'get_log_list', 'get_lan_config', 'get_wan_config', 'get_port', 'getWiFi2', 'get_module_signal', 'get_wifi_apclient_config','get_wifi_client','get_4g_log')),))
PPPOE_STATUS = Scope('pppoe-status', ('get_pppoe_status',), (("read", ('get_pppoe_status', 'get_wifi_guest')),))
TTL = Scope('ttl', ('get_ttl', 'set_ttl'), (("read", ('get_ttl', 'get_acl_rule')),))
SMB_DISABLE = Scope('smb-disable', ('set_samba_status',), (("read", ('get_samba_info',)),))
NTP = Scope('ntp', ('get_ntp', 'set_ntp'), (("read", ('get_ntp',)),))
POWER = Scope('power', ('get_wifi_power', 'set_wifi_power'), (("read", ('get_wifi_power', 'get_4g', 'get_netwatchdog', 'get_imei')),))
FIREWALL_DEFAULTS = Scope('firewall-defaults', ('get_fw_setting', 'set_fw_setting', 'get_nat_acceleration', 'set_nat_acceleration'), (("read", ('get_fw_setting', 'get_nat_acceleration', 'get_parents_ctrl_rule', 'get_static_route','get_mac_blacklist','get_redirect_dnat')),))
WATCHDOG = Scope('watchdog', ('get_netwatchdog', 'set_netwatchdog'), (("read", ('get_netwatchdog', 'get_4g', 'get_module_status', 'get_module_signal', 'get_4g_log', 'get_wifi_power', 'get_imei')),))
DHCP_RESERVATION = Scope('dhcp-reservation', ('get_static_dhcp', 'delete_static_dhcp', 'set_static_dhcp'), (("read", ('get_static_dhcp', 'get_dhcp_config', 'get_dhcp_allocation', 'get_lan_config')),))
ROUTE_WRITE = Scope('route-write', ('set_static_route',), (("read", ('get_static_route', 'get_parents_ctrl_rule', 'get_nat_acceleration', 'get_ttl', 'get_acl_rule')),))
MANDATORY = Scope('mandatory-read', ('get_lan_config', 'get_dhcp_config', 'getAutoreboot', 'get_dhcp_allocation', 'set_dhcp_config', 'set_lan_config'), (("read", ('get_lan_config', 'get_dhcp_config', 'getAutoreboot', 'get_dhcp_allocation', 'get_sys_version', 'get_wan_config', 'get_static_dhcp')),))
LTE = Scope('lte-view', ('get_4g', 'get_module_status', 'get_module_signal', 'get_4g_log', 'set_4g', 'set_4g_sim'), (("read", ('get_4g', 'get_module_status', 'get_module_signal', 'get_4g_log', 'get_netwatchdog', 'get_wifi_power', 'get_imei', 'get_wifi_client', 'get_log_list', 'get_ddns_log')),))
OPTIONAL_WRITE = Scope('optional-write', ('set_ddns', 'set_qos', 'set_qos_status', 'set_openvpn', 'ddns_detection'), (("read", ('get_ddns', 'get_ddns_log', 'get_qos', 'get_openvpn_msg', 'get_openvpn_status')),))
PPPOE_ACTION = Scope('pppoe-action', ('pppoe_disconnect', 'pppoe_reconnect'), (("read", ('get_pppoe_status', 'get_wan_config', 'get_wifi_guest')),))
PPPOE_DISCOVERY = Scope('pppoe-discovery', ('pppoe_detection',), (("read", ('get_pppoe_status', 'get_wan_config', 'get_wifi_guest')),))
WAN_WRITE = Scope('wan-write', ('set_wan_config',), (("read", ('get_wan_config', 'get_lan_config', 'get_pppoe_status', 'get_wifi_guest')),))
FIRMWARE_TRAFFIC = Scope('firmware-traffic', ('get_sys_version', 'online_upgrade_check', 'get_days_traffic', 'refresh_days_traffic'), (("read", ('get_sys_version', 'online_upgrade_check', 'get_days_traffic', 'get_lan_config', 'get_dhcp_config')),))
MONITOR = Scope('monitor', ('get_port', 'get_network_topology', 'get_wan_traffic', 'get_lan_status', 'get_wan_status'), (("read", ('get_port', 'get_lan_status', 'get_wan_traffic', 'get_system_status', 'get_disk', 'get_lan_config', 'get_wan_config', 'app_home', 'getWiFi2', 'get_module_signal', 'get_wifi_apclient_config')),))
BOARD_GUEST = Scope('board-guest', ('get_web_msg', 'get_wifi_guest'), (("read", ('get_web_msg', 'search_ctcode_and_channals', 'get_wifi_guest')),))
OPTIONAL_READ = Scope('optional', ('get_ddns', 'get_ddns_stat', 'get_ddns_log', 'get_qos', 'get_qos_status', 'get_openvpn_msg'), (("read", ('get_ddns', 'get_ddns_log', 'get_qos', 'get_openvpn_msg', 'get_openvpn_status')),))
BACKUP_EXPORT = Scope('backup-export', ('sysupgrade_backup',), (("read", ()),))
RESTORE = Scope('restore', ('sysupgrade_backup_upload', 'sysupgrade_backup_execute'), (("read", ()),))
DIAGNOSTICS = Scope('diagnostics', ('test_ping', 'test_nslookup', 'test_traceroute', 'test_wget'), (("read", ()),))
SESSION = Scope('session', ('login', 'logout', 'long_link'), (("read", ()),))
SURVEY = Scope('survey', ('site_survey',), (("read", ()),))
MAINTENANCE = Scope('maintenance', ('sysupgrade_upload_file', 'setAutoreboot', 'reboot'), (("read", ('getAutoreboot', 'get_sys_version')),))
# Reviewed write dependency closures; other scopes retain full writer bytes.
def _with_write(scope, groups):
    return Scope(scope.name, scope.operations, scope.groups + (("write", groups),))

TUNNEL = _with_write(TUNNEL, ('set_pptp', 'set_openvpn'))
DISK = _with_write(DISK, ())
MESH = _with_write(MESH, ())
ROUTE_READ = _with_write(ROUTE_READ, ('set_static_route', 'set_ttl'))
IMEI = _with_write(IMEI, ('set_4g', 'set_4g_sim', 'set_netwatchdog'))
WAN_READ = _with_write(WAN_READ, ('set_lan_config', 'pppoe_disconnect', 'set_dhcp_config', 'set_static_dhcp', 'delete_static_dhcp'))
SMB_INVENTORY = _with_write(SMB_INVENTORY, ('set_samba_status',))
DASHBOARD = _with_write(DASHBOARD, ('set_4g', 'set_4g_sim', 'set_netwatchdog', 'set_lan_config', 'pppoe_disconnect', 'set_dhcp_config', 'set_static_dhcp', 'delete_static_dhcp', 'setWiFi2', 'set_wifi_apclient', 'set_wifi_power', 'set_wifi_guest'))
PPPOE_STATUS = _with_write(PPPOE_STATUS, ('pppoe_disconnect', 'set_lan_config', 'set_wifi_guest'))
TTL = _with_write(TTL, ('set_ttl', 'set_static_route', 'set_fw_setting'))
SMB_DISABLE = _with_write(SMB_DISABLE, ('set_samba_status',))
NTP = _with_write(NTP, ('set_ntp', 'setAutoreboot'))
POWER = _with_write(POWER, ('setWiFi2', 'set_wifi_apclient', 'set_wifi_power', 'set_wifi_guest'))
WATCHDOG = _with_write(WATCHDOG, ('set_4g', 'set_4g_sim', 'set_netwatchdog'))
DHCP_RESERVATION = _with_write(DHCP_RESERVATION, ('set_lan_config', 'pppoe_disconnect', 'set_dhcp_config', 'set_static_dhcp', 'delete_static_dhcp'))
ROUTE_WRITE = _with_write(ROUTE_WRITE, ('set_static_route', 'set_ttl', 'set_fw_setting'))
MANDATORY = _with_write(MANDATORY, ('set_lan_config', 'pppoe_disconnect', 'set_dhcp_config', 'set_static_dhcp', 'delete_static_dhcp', 'setAutoreboot', 'set_ntp'))
LTE = _with_write(LTE, ('set_4g', 'set_4g_sim', 'set_netwatchdog'))
OPTIONAL_WRITE = _with_write(OPTIONAL_WRITE, ('set_ddns', 'set_qos', 'set_openvpn', 'ddns_detection', 'pppoe_disconnect'))
WAN_WRITE = _with_write(WAN_WRITE, ('set_lan_config', 'pppoe_disconnect', 'set_dhcp_config', 'set_static_dhcp', 'delete_static_dhcp'))
MONITOR = _with_write(MONITOR, ('set_4g', 'set_4g_sim', 'set_netwatchdog', 'set_lan_config', 'pppoe_disconnect', 'set_dhcp_config', 'set_static_dhcp', 'delete_static_dhcp', 'setWiFi2', 'set_wifi_apclient', 'set_wifi_power', 'set_wifi_guest'))
BOARD_GUEST = _with_write(BOARD_GUEST, ('setWiFi2', 'set_wifi_apclient', 'set_wifi_power', 'set_wifi_guest'))
OPTIONAL_READ = _with_write(OPTIONAL_READ, ('set_ddns', 'set_qos', 'set_openvpn', 'ddns_detection', 'pppoe_disconnect'))
SCOPES = (TUNNEL, DISK, MESH, ROUTE_READ, IMEI, WAN_READ, SMB_INVENTORY, DASHBOARD,
          PPPOE_STATUS, TTL, SMB_DISABLE, NTP, POWER, FIREWALL_DEFAULTS, WATCHDOG,
          DHCP_RESERVATION, ROUTE_WRITE, MANDATORY, LTE, OPTIONAL_WRITE,
          PPPOE_ACTION, PPPOE_DISCOVERY, WAN_WRITE, FIRMWARE_TRAFFIC, MONITOR,
          BOARD_GUEST, OPTIONAL_READ, BACKUP_EXPORT, RESTORE, DIAGNOSTICS, SESSION,
          SURVEY, MAINTENANCE)
STRICT_STAGER_SCOPES = frozenset(("maintenance","session","restore","backup-export","firmware-traffic","diagnostics","pppoe-action","pppoe-discovery"))
PILOT, LEGACY, OPS = TUNNEL.receipt, TUNNEL.legacy, frozenset(TUNNEL.operations)

def read_file(root, name):
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing or nonregular dependency")
    return path.read_bytes()

def load(root, name):
    return json.loads(read_file(root, name))

def adapter_scope(root, variant, groups):
    source, directory, _ = ADAPTERS[variant]
    data = read_file(root, source)
    if assemble(root / directory, variant) != data:
        raise ValueError("adapter/module assembly mismatch")
    prefix, parts, suffix = partition(data, variant)
    layout = [[name, labels] for name, (labels, _) in parts.items()]
    if not set(groups).issubset(parts):
        raise ValueError("unexpected reviewed dependency map")
    hashes = {name: digest(block) for name, (_, block) in parts.items()}
    return {"layout": layout, "prefix": digest(prefix), "suffix": digest(suffix),
            "modules": {name: hashes[name] for name in groups},
            "all_module_hashes": hashes}

def current(root, legacy, reference, allow_equivalence=False, replay_scope=None, transition_scope=None):
    proof = load(root, PROOF)
    expected=legacy["source_sha256"][STAGER]
    if allow_equivalence:
        from stager_equivalence import equivalent_hash
        expected=equivalent_hash(root,legacy,reference,proof) or expected
    if replay_scope is not None:
        from passive_stage_replay import scope_valid
        if not scope_valid(root,legacy,replay_scope,reference,proof):
            raise ValueError("invalid passive stage replay")
        expected=digest(read_file(root,STAGER))
    if transition_scope is not None:
        from stage_transition_chain import transition
        if transition(root,legacy,transition_scope,reference,proof):
            expected=digest(read_file(root,STAGER))
    if not exact_valid(proof, expected, reference, BACKEND):
        raise ValueError("invalid current stage")
    for dest, source in BACKEND.items():
        if proof["files"].get(dest) != digest(read_file(root, source)):
            raise ValueError("current stage/source mismatch")
    return proof

def snapshot(root, legacy, reference, scope=TUNNEL, replay_scope=None):
    # Every non-scoped dependency, including the original test and log bytes,
    # is still pinned by the legacy receipt. No blanket digest rewrite.
    if set(legacy["operations"]) != set(scope.operations):
        raise ValueError("operation scope mismatch")
    excluded = {PROOF} | {str(ADAPTERS[v][0]) for v, _ in scope.groups}
    if STAGER not in legacy["source_sha256"]:
        raise ValueError("legacy receipt missing stager dependency")
    # A scope with no legacy adapter input is bound by the actual captured
    # complete baseline stage, never by an unverified source-only hash.
    allow_equivalence=scope.name not in STRICT_STAGER_SCOPES
    proof = current(root, legacy, reference, allow_equivalence=allow_equivalence,replay_scope=replay_scope,transition_scope=scope)
    from stage_transition_chain import transition
    if transition(root,legacy,scope,reference,proof):excluded.add(STAGER)
    from stager_equivalence import equivalent_hash
    if replay_scope is not None or (allow_equivalence and equivalent_hash(root,legacy,reference,proof)):
        excluded.add(STAGER)
    for name, expected in (legacy["source_sha256"] | legacy["logs"]).items():
        if name not in excluded and digest(read_file(root, name)) != expected:
            raise ValueError("legacy dependency drift: " + name)
    excluded_stage = {ADAPTERS[v][2] for v, _ in scope.groups}
    return {"schema": SCHEMA, "reference_sha256": reference,
            "operations": sorted(scope.operations),
            "legacy_sha256": digest(read_file(root, scope.legacy)),
            "adapters": {v: adapter_scope(root, v, groups) for v, groups in scope.groups},
            "other_stage_files": {name: value for name, value in proof["files"].items()
                                  if name not in excluded_stage},
            "hardware_uat": "not_run", "browser_uat": "not_run", "flash_allowed": False}

def capture(root, package, legacy, reference, scope=TUNNEL):
    # Only migrate intact legacy evidence against the actual baseline package.
    for name, expected in (legacy["source_sha256"] | legacy["logs"]).items():
        if digest(read_file(root, name)) != expected:
            raise ValueError("legacy receipt not current: " + name)
    if not matches_package(package, current(root, legacy, reference)):
        raise ValueError("actual package differs from exact baseline")
    return snapshot(root, legacy, reference, scope)

def valid(root, legacy, reference, scope=TUNNEL):
    try:
        old = load(root, scope.receipt)
        from passive_stage_replay import REPLAY, ELIGIBLE, CLIENT, scope_valid
        # A replay is applicable only to a named, registered passive scope.
        # Never use this path for a strict scope or an unregistered write.
        replay_scope=None
        if scope.name in ELIGIBLE and (root/REPLAY).is_file():
            candidate_proof=load(root,PROOF)
            if scope_valid(root,legacy,scope,reference,candidate_proof):
                replay_scope=scope
        new = snapshot(root, legacy, reference, scope,replay_scope=replay_scope)
        for variant, _ in scope.groups:
            before = old["adapters"][variant].pop("all_module_hashes")
            after = new["adapters"][variant].pop("all_module_hashes")
            if set(before) != set(after):
                return False
            # Unregistered changes are not assumed independent. Only registered
            # development groups may differ; changed groups keep their own gates.
            if any(before[name] != after[name] and (variant,name) not in TESTS
                   for name in before):
                return False
        # Shared bytes stay pinned. Only an actual, exact substitution proof
        # can exempt a registered independent frontend asset; the legacy
        # source dependency checks still reject changes owned by this scope.
        from frontend_scope_receipt import independent_assets
        a,b=old["other_stage_files"],new["other_stage_files"]
        if replay_scope is not None:
            # Only this exact independent client asset can differ. Adapter
            # closure, all other files, source hashes and old logs still match.
            if CLIENT not in a or CLIENT not in b or a[CLIENT]==b[CLIENT]:
                return False
            a.pop(CLIENT);b.pop(CLIENT)
        from stage_transition_chain import transition
        transitioned=transition(root,legacy,scope,reference,load(root,PROOF))
        if transitioned:
            baseline,assets=transitioned
            if set(a)!=set(b) or {name for name in a if a[name]!=b.get(name)}!=assets or any(a.get(name)!=baseline[name] for name in assets):return False
            for asset in assets:a.pop(asset);b.pop(asset)
        for asset in independent_assets(root,a,b,legacy):
            a.pop(asset);b.pop(asset)
        return old == new
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError,
            subprocess.SubprocessError):
        return False

def dependencies_valid(root, legacy, reference, scope):
    path = root/scope.receipt
    if path.exists() or path.is_symlink():
        # A bad scoped receipt must not silently fall back to legacy.
        return valid(root, legacy, reference, scope)
    return all(digest(read_file(root, name)) == expected
               for name, expected in (legacy["source_sha256"] | legacy["logs"]).items())
