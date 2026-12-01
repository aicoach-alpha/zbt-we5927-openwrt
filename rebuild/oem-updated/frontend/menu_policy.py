"""Capability policy for both stock OEM menu profiles.

Hide legacy write forms where only a read-only native inventory exists.
Do not use menu visibility as an authorization boundary.
"""
DISABLED = {
    "config": ("isGps", "isAt"),
    "net": ("net_cellular2", "portStatus"),
    "wifi": ("wifi_5", "wifi_60", "wifison"),
    "srv": ("srv_cloud_login", "srv_cloud_control", "srv_client_pptp",
            "srv_client_l2tp", "srv_storage", "srv_samba", "srv_mount",
            "pptp", "l2tp", "srv_dispatch", "speech", "cloudReport"),
}

def apply_menu_policy(menu):
    for group in DISABLED:
        if not isinstance(menu.get(group), dict):
            raise ValueError("OEM menu group missing: " + group)
    wifi = menu["wifi"]
    if tuple(wifi.get(k) for k in ("wifi_2", "wifi_5", "wifi_60")) != (1, 0, 0):
        raise ValueError("Unexpected radio capabilities")
    for group, keys in DISABLED.items():
        for key in keys:
            value = menu[group].get(key, 0)
            if type(value) is not int or value not in (0, 1):
                raise ValueError("Invalid OEM capability: " + group + "." + key)
            menu[group][key] = 0
    # Guest is optional but its settings must be discoverable. Showing the
    # configuration page never enables a radio or an installed service.
    wifi["wifi_guest"] = 1
    return menu
