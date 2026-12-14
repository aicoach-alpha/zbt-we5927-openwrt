"""Offline module development lane. Does not issue acceptance or release approval."""
import argparse, hashlib, json, os, re, signal, subprocess, sys, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import adapter_modules as modules
import development_checkpoints as checkpoints
import stage_modules
import development_capacity as capacity

# Only identical test sets on the same candidate and adapter may share a run.
CLIENT_POLICY = ("test_oem_client_policy_writes.ClientPolicyWrites.test_client_policy_mutations_and_receipts",)
FIREWALL_WRITES = ("test_oem_firewall_writes.FirewallWrites.test_firewall_writes_and_response_checks",)
WIFI_WRITES = ("test_oem_wifi_writes.WifiWrites.test_wifi_mutation_response_and_acl",)
TESTS = {
    ("read", "search_ctcode_and_channals"):(
        "test_oem_board_radio_reads.BoardRadioReads.test_board_and_channels",),
    ("read", "get_openvpn_status"):(
        "test_oem_optional_reads.OptionalReads.test_openvpn",),
    ("read", "get_redirect_dnat"):(
        "test_oem_firewall_inventory.FirewallInventory.test_snapshot",),
    ("read", "getWiFi2"): ("test_oem_network_reads.NetworkReads.test_wifi_config_reports_native_uplink_without_key",),
    ("read", "get_wifi_client"): ("test_oem_client_logs.ClientLogs.test_client_logs",),
    ("read", "get_arp"): ("test_oem_network_reads.NetworkReads.test_arp_lan_only",),
    ("read", "get_mptcp_info"): ("test_oem_network_reads.NetworkReads.test_mptcp_read_never_claims_aggregation",),
    ("read", "get_acl_rule"): ("test_oem_firewall_reads.FirewallReads.test_acl_and_ttl",),
    ("read", "get_ttl"): ("test_oem_firewall_reads.FirewallReads.test_acl_and_ttl",),
    ("read", "get_mac_blacklist"): ("test_oem_firewall_inventory.FirewallInventory.test_snapshot",),
    ("read", "get_dmz"): ("test_oem_native_reuse.NativeReuse.test_dmz_native_translation",),
    ("read", "get_disk"): ("test_oem_monitor_reads.MonitorReads.test_down_interfaces_cpu_and_disk",),
    ("read", "get_lan_status"): ("test_oem_monitor_reads.MonitorReads.test_down_interfaces_cpu_and_disk",),
    ("read", "get_system_status"): ("test_oem_monitor_reads.MonitorReads.test_down_interfaces_cpu_and_disk",),
    ("read", "get_mesh_topology"): ("test_oem_network_reads.NetworkReads.test_mesh_driver_inventory",),
    ("read", "get_n2n"): ("test_oem_tunnel_inventory_scope.NativeInventory.test_public_profile_inventory_serialization",),
    ("read", "get_ss_dns"): ("test_oem_tunnel_inventory_scope.NativeInventory.test_public_profile_inventory_serialization",),
    ("read", "get_samba_info"): ("test_oem_network_reads.NetworkReads.test_optional_smb_inventory_no_credentials",),
    ("read", "get_ntp"): ("test_oem_native_reuse.NativeReuse.test_ntp_native_translation",),
    ("read", "get_static_dhcp"): ("test_oem_native_reuse.NativeReuse.test_static_dhcp_native_translation",),
    ("read", "get_static_route"): ("test_oem_policy_reads.PolicyReads.test_policy_and_route",),
    ("read", "get_nat_acceleration"): ("test_oem_policy_reads.PolicyReads.test_policy_and_route",),
    ("read", "get_parents_ctrl_rule"): ("test_oem_policy_reads.PolicyReads.test_policy_and_route",),
    ("read", "get_fw_setting"): ("test_oem_firewall_inventory.FirewallInventory.test_snapshot",),
    ("read", "get_imei"): ("test_oem_network_reads.NetworkReads.test_radio_lte_policy_and_masked_identity",),
    ("read", "get_4g"): ("test_oem_network_reads.NetworkReads.test_radio_lte_policy_and_masked_identity",),
    ("read", "get_wifi_power"): ("test_oem_network_reads.NetworkReads.test_radio_lte_policy_and_masked_identity",),
    ("read", "get_netwatchdog"): ("test_oem_network_reads.NetworkReads.test_radio_lte_policy_and_masked_identity",),
    ("read", "get_log_list"): ("test_oem_client_logs.ClientLogs.test_client_logs",),
    ("read", "get_4g_log"): ("test_oem_client_logs.ClientLogs.test_client_logs",),
    ("read", "get_pppoe_status"): ("test_oem_network_reads.NetworkReads.test_guest_and_pppoe_read_state",),
    ("read", "get_wifi_guest"): ("test_oem_network_reads.NetworkReads.test_guest_and_pppoe_read_state",),
    ("read", "get_module_signal"): ("test_oem_network_reads.NetworkReads.test_signal_native_and_no_subscriber_id",),
    ("write", "set_wifi_client"): CLIENT_POLICY,
    ("write", "set_mac_blacklist"): CLIENT_POLICY,
    ("write", "set_acl_rule"): CLIENT_POLICY,
    ("write", "set_parents_ctrl_rule"): CLIENT_POLICY,
    ("write", "setWiFi2"): WIFI_WRITES,
    ("write", "set_wifi_power"): WIFI_WRITES,
    ("write", "set_wifi_guest"): ("test_oem_guest_pppoe_writes.GuestPppoeWrites.test_guest_and_pppoe_pending_receipt",),
    ("write", "set_dmz"): FIREWALL_WRITES,
    ("write", "set_redirect_dnat"): FIREWALL_WRITES,
    ('read', 'get_sys_version'): ('test_oem_network_reads.NetworkReads.test_initial_version_lan_dhcp_reads',),
    ('read', 'get_lan_config'): ('test_oem_network_reads.NetworkReads.test_initial_version_lan_dhcp_reads',),
    ('read', 'get_dhcp_config'): ('test_oem_network_reads.NetworkReads.test_initial_version_lan_dhcp_reads',),
    ('read', 'get_module_status'): ('test_oem_module_status.ModuleStatus.test_modem_status_uses_live_counter_and_link_state', 'test_oem_module_status.ModuleStatus.test_bad_device_counter_or_state_fails_closed', 'test_oem_module_status.ModuleStatus.test_down_link_does_not_return_stale_ip'),
    ('read', 'get_dhcp_allocation'): ('test_oem_network_reads.NetworkReads.test_dhcp_current_and_nonexecuted_host',),
    ('read', 'get_wan_config'): ('test_oem_network_reads.NetworkReads.test_wan_dhcp_and_static', 'test_oem_network_reads.NetworkReads.test_pppoe_uses_only_main_unicast_default_gateway', 'test_oem_network_reads.NetworkReads.test_wan_failure_closed', 'test_oem_network_reads.NetworkReads.test_wan_down_does_not_return_stale_dhcp_address'),
    ('read', 'get_openvpn_msg'): ('test_oem_network_reads.NetworkReads.test_optional_openvpn_profile_status',),
    ('read', 'get_pptp_msg'): ('test_oem_network_reads.NetworkReads.test_optional_tunnel_profiles_and_live_counters',),
    ('read', 'get_port'): ('test_oem_topology_reads.TopologyReads.test_switch_topology_and_counters',),
    ('read', 'get_wan_traffic'): ('test_oem_topology_reads.TopologyReads.test_switch_topology_and_counters',),
    ('read', 'online_upgrade_check'): ('test_oem_verify_boundary.VerifyBoundary.test_catalog_never_offers_unverified_install',),
    ('read', 'get_days_traffic'): ('test_oem_network_reads.NetworkReads.test_traffic_history_is_observed_not_extrapolated',),
    ('read', 'getAutoreboot'): ('test_oem_schedule_read_contract.ScheduleRead.test_schedule_read_and_provider_failure',),
    ('read', 'get_wifi_apclient_config'): ('test_oem_network_reads.NetworkReads.test_uplink_read_and_stale_link_redaction',),
    ('read', 'app_home'): ('test_oem_network_reads.NetworkReads.test_egress_rate_and_route_change',),
    ('read', 'get_ddns_log'): ('test_oem_module_status.ModuleStatus.test_ddns_events_hide_credentials_and_unrelated_messages',),
    ('read', 'get_ddns'): ('test_oem_optional_reads.OptionalReads.test_ddns',),
    ('read', 'get_qos'): ('test_oem_optional_reads.OptionalReads.test_sqm',),
    ('read', 'get_web_msg'): ('test_oem_board_radio_reads.BoardRadioReads.test_board_and_channels',),
    ('write', 'reboot'): ('test_oem_system_writes.SystemWrites.test_manual_reboot_receipt_and_exact_permission',),
    ('write', 'ddns_detection'): ('test_oem_discovery_writes.DiscoveryWrites.test_discovery_receipts',),
    ('write', 'set_wifi_apclient'): ('test_oem_wwan_native.WwanNative.test_oem_uplink_adapter_scope_and_acl',),
    ('write', 'set_samba_status'): ('test_oem_smb_writes.SmbWrite.test_disable_receipt',),
    ('write', 'set_pptp'): ('test_oem_legacy_tunnel.LegacyTunnel.test_oem_adapter_protocol_scope_and_acl',),
    ('write', 'set_openvpn'): ('test_oem_optional_writes.OptionalWrites.test_optional_receipts',),
    ('write', 'set_qos'): ('test_oem_optional_writes.OptionalWrites.test_optional_receipts',),
    ('write', 'set_ddns'): ('test_oem_optional_writes.OptionalWrites.test_optional_receipts',),
    ('write', 'pppoe_disconnect'): ('test_oem_guest_pppoe_writes.GuestPppoeWrites.test_guest_and_pppoe_pending_receipt', 'test_oem_discovery_writes.DiscoveryWrites.test_discovery_receipts'),
    ('write', 'set_ttl'): ('test_oem_route_ttl_writes.RoutingWrites.test_route_and_ttl_receipts', 'test_oem_route_ttl_writes.RoutingWrites.test_conflicting_policy_and_foreign_routes_never_mutate'),
    ('write', 'setAutoreboot'): ('test_oem_system_writes.SystemWrites.test_ntp_and_disabled_schedule_receipts',),
    ('write', 'set_fw_setting'): ('test_oem_firewall_writes.FirewallWrites.test_firewall_writes_and_response_checks',),
    ('write', 'set_dhcp_config'): ('test_oem_dhcp_writes.DhcpWrites.test_pool_reservations_and_acl',),
    ('write', 'set_static_dhcp'): ('test_oem_dhcp_writes.DhcpWrites.test_pool_reservations_and_acl',),
    ('write', 'delete_static_dhcp'): ('test_oem_dhcp_writes.DhcpWrites.test_pool_reservations_and_acl',),
    ('write', 'set_ntp'): ('test_oem_system_writes.SystemWrites.test_ntp_and_disabled_schedule_receipts',),
    ('write', 'set_lan_config'): ('test_oem_interface_writes.InterfaceWrites.test_lan_preserves_pppoe_and_wan_replacement', 'test_oem_lan_write_boundary.LanBoundary.test_lan_transaction_preserves_wan_and_rejects_unconfirmed'),
    ('write', 'set_4g'): ('test_oem_lte_writes.LteWrites.test_policy_and_sim_adapter',),
    ('write', 'set_4g_sim'): ('test_oem_lte_writes.LteWrites.test_policy_and_sim_adapter',),
    ('write', 'set_netwatchdog'): ('test_oem_lte_writes.LteWrites.test_policy_and_sim_adapter',),
    ('write', 'set_static_route'): ('test_oem_route_ttl_writes.RoutingWrites.test_route_and_ttl_receipts', 'test_oem_route_ttl_writes.RoutingWrites.test_conflicting_policy_and_foreign_routes_never_mutate'),
}

def verified(root, variant):
    adapter, layout = ((modules.ADAPTER,modules.MODULES) if variant=="read"
                       else (modules.WRITE_ADAPTER,modules.WRITE_MODULES))
    actual=(root/adapter).read_bytes()
    if modules.assemble(root/layout,variant)!=actual:
        raise ValueError("generated adapter differs from module source: "+variant)
    return actual

def selection(variant, report):
    if report["all_modules_require_review"]:
        return {},["shared helper or dispatch layout changed: "+variant]
    selected={};unknown=[]
    for name in report["changed_modules"]:
        ids=TESTS.get((variant,name))
        if ids: selected[variant+"."+name]=ids
        else:unknown.append("unregistered module: "+variant+"."+name)
    return selected,unknown

def plan(base, candidate):
    groups={}; review=[]; reports={}
    for v in ("read","write"):
        result=modules.impact(verified(base,v),verified(candidate,v),v)
        reports[v]=result
        selected,unknown=selection(v,result)
        groups.update(selected);review.extend(unknown)
    # A staging edit is a separate workstream. Never treat an adapter-only
    # success or a no-adapter-change result as a successful staged candidate.
    stager_before=base/stage_modules.STAGER
    stager_after=candidate/stage_modules.STAGER
    staging=None
    if stager_before.is_file() and stager_after.is_file():
        if (candidate/stage_modules.MODULES).exists() and stage_modules.assemble(candidate/stage_modules.MODULES)!=stager_after.read_bytes():
            raise ValueError("candidate stager/module assembly mismatch")
        try:
            staging=stage_modules.impact(stager_before.read_bytes(),stager_after.read_bytes())
        except (ValueError,SyntaxError):
            staging={"actual_restage_required":True,"requires_shared_review":["unmapped stager structure"]}
        if staging["actual_restage_required"]:
            review.append("stager change: actual package impact and staged tests required")
    elif stager_before.exists()!=stager_after.exists():
        review.append("stager inventory changed")
    return {"schema":"oem-adapter-development-plan.v1","adapters":reports,"staging":staging,
            "groups":groups,"requires_review":review,
            "other_repository_changes_require_separate_review":True,
            "release_gate_unchanged":True,"flash_allowed":False}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def bounded_test(command,cwd,env,seconds=180,native=False):
    if native:
        try:
            with capacity.native_slot():
                admission=capacity.admission_wait()
                if not admission["native_admitted"]:
                    return -3,"DEVELOPMENT_RESOURCE_DEFERRED "+json.dumps(admission,sort_keys=True)+"\n"
                return bounded_test(command,cwd,env,seconds)
        except capacity.ResourceBusy:
            return -2,"DEVELOPMENT_RESOURCE_WAIT_TIMEOUT\n"
    # Test time starts after the native fixture slot is acquired.
    # Own a process group so a timeout cannot leave grandchildren holding
    # the capture pipes or leaking into another development job.
    with subprocess.Popen(command,cwd=cwd,env=env,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,text=True,start_new_session=True) as p:
        try:
            out,err=p.communicate(timeout=seconds)
            return p.returncode,err+out
        except subprocess.TimeoutExpired:
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            out,err=p.communicate()
            return -1,err+out+"\nDEVELOPMENT_GROUP_TIMEOUT\n"
        except BaseException:
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.communicate()
            raise

def run_group(candidate, output, name, ids):
    for test in ids:
        file=candidate/"scripts/tests"/(test.split(".")[0]+".py")
        if not file.is_file():raise ValueError("missing declared test: "+test)
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
    env["PYTHONPATH"]=os.pathsep.join((str(candidate/"scripts/tests"),str(candidate/"rebuild/oem-updated"),env.get("PYTHONPATH","")))
    started=time.monotonic()
    rc,log=bounded_test([sys.executable,"-m","unittest","-v",*ids],
                        candidate,env,native=True)
    path=output/(name+".txt");path.write_text(log)
    actual=re.findall(r"^(test_\w+) \(([^)]+)\) \.\.\. ok$",log,re.M)
    actual_ids=[cls if cls.endswith("."+method) else cls+"."+method for method,cls in actual]
    row={"group":name,"test_ids":list(ids),"passed":len(actual),
         "ok":rc==0 and actual_ids==list(ids) and "\nOK\n" in log and "skipped" not in log,
         "seconds":round(time.monotonic()-started,3),"exit_code":rc,
         "execution_status":"resource_deferred" if rc==-3 else "resource_busy" if rc==-2 else "executed",
         "log_sha256":digest(path),
         "test_source_sha256":{t:digest(candidate/"scripts/tests"/(t.split(".")[0]+".py")) for t in ids},
         "adapter_sha256":digest(candidate/(modules.ADAPTER if name.startswith("read.") else modules.WRITE_ADAPTER))}
    return row

def run_selected(candidate, output, groups, workers, checkpoint_key=None):
    batches = {}
    for name, ids in sorted(groups.items()):
        key = (name.split(".", 1)[0], tuple(ids))
        batches.setdefault(key, []).append(name)
    with ThreadPoolExecutor(max_workers=capacity.capacity(workers)["effective_workers"]) as pool:
        jobs = [(names, pool.submit(run_group, candidate, output, names[0], ids))
                for (_, ids), names in batches.items()]
        rows = []
        for names, job in jobs:
            row = job.result()
            for name in names:
                if name != names[0]:
                    (output / (name + ".txt")).write_bytes((output / (names[0] + ".txt")).read_bytes())
                record = dict(row, group=name, log_group=names[0])
                if checkpoint_key is not None:record["checkpoint_identity_sha256"]=checkpoint_key
                (output / (name + ".json")).write_text(json.dumps(record, indent=2) + "\n")
                rows.append(record)
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path);p.add_argument("candidate",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--run",action="store_true",help="execute mapped offline test groups")
    p.add_argument("--workers",type=int,choices=(1,2),default=1)
    p.add_argument("--checkpoint",action="store_true",help="bind clean exact inputs for retry")
    p.add_argument("--resume",type=Path,help="reuse verified passed groups from an exact prior development run")
    a=p.parse_args()
    base=a.baseline.resolve();candidate=a.candidate.resolve();output=a.output.resolve()
    info=plan(base,candidate)
    if a.resume and not a.run:raise ValueError("--resume requires --run")
    checkpoint=None;reused={};pending=info["groups"]
    if a.checkpoint or a.resume:
        checkpoint=checkpoints.identity(base,candidate,modules.ROOT,info)
        if a.resume:reused,pending=checkpoints.recover(a.resume,checkpoint,pending,candidate)
    output.mkdir(parents=True,exist_ok=False)
    if checkpoint is not None:(output/"checkpoint.json").write_text(json.dumps(checkpoint,indent=2)+"\n")
    (output/"plan.json").write_text(json.dumps(info,indent=2)+"\n")
    if not a.run:
        print(json.dumps({"groups":info["groups"],"requires_review":info["requires_review"],"flash_allowed":False},indent=2));return 0
    # Pending stage or an unrelated unknown group must not prevent execution
    # of independently mapped groups. The final status still remains blocked.
    if not info["groups"]:
        print(json.dumps({"requires_review":info["requires_review"],
                          "groups":[],"flash_allowed":False}))
        return 2 if info["requires_review"] else 0
    for name,row in reused.items():
        (output/(name+".txt")).write_bytes((a.resume/(name+".txt")).read_bytes())
        (output/(name+".json")).write_text(json.dumps(row,indent=2)+"\n")
    key=checkpoints.canonical(checkpoint) if checkpoint is not None else None
    rows = list(reused.values()) + run_selected(candidate, output, pending, a.workers,key)
    if checkpoint is not None and checkpoints.identity(base,candidate,modules.ROOT,info)!=checkpoint:
        raise ValueError("inputs changed during test execution")
    result={"schema":"oem-adapter-development-result.v1","groups":rows,
            "all_selected_pass":bool(rows) and all(r["ok"] for r in rows),
            "reused_groups":sorted(reused),"executed_groups":sorted(pending),
            "requires_review":info["requires_review"],
            "full_regression_run":False,"acceptance_modified":False,"flash_allowed":False}
    (output/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    if not result["all_selected_pass"]:return 1
    return 2 if info["requires_review"] else 0

if __name__=="__main__":raise SystemExit(main())
