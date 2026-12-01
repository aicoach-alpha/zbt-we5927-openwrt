"""Staged local navigation: every advertised link must resolve to a unique ID."""
from html.parser import HTMLParser
from collections import Counter
from html import escape

GROUPS = (
    ("Cellular & SMS", (("SMS", "sms-status"), ("Traffic & LTE", "traffic-refresh"))),
    ("Network & Wi-Fi", (("DNS", "dns-form"), ("DHCP", "dhcp-form"), ("Guest Wi-Fi", "guest-status-read"), ("Wi-Fi uplink", "uplink-refresh"), ("Wi-Fi power", "power-refresh"), ("Wi-Fi observation", "wifi-observation-refresh"), ("PPPoE", "pppoe-refresh"))),
    ("Firewall & optional services", (("Firewall/NAT", "fw-refresh"), ("MAC control", "mac-refresh"), ("ACL", "acl-refresh"), ("Parental schedule", "parent-refresh"), ("TTL", "ttl-refresh"), ("DDNS/SQM", "optional-refresh"), ("OpenVPN", "vpn-refresh"), ("SMB inventory", "smb-refresh"), ("Tunnel inventory", "tunnel-refresh"), ("Mesh inventory", "mesh-refresh"))),
    ("Maintenance", (("Schedule", "schedule-refresh"), ("Backup/restore", "backup-export"), ("Firmware verification", "firmware-image"), ("Manual reboot", "reboot-check"), ("Reset readiness", "reset-check"))),
)
class IDs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = Counter()
    def handle_starttag(self, tag, attrs):
        for key,value in attrs:
            if key == "id":
                self.ids[value] += 1

def add_navigation(html):
    parser=IDs()
    parser.feed(html)
    marker='<main id="tools" hidden>'
    if html.count(marker)!=1:
        raise ValueError("service navigation anchor missing")
    parts=['<nav class="service-nav" aria-label="Service shortcuts">']
    for name,links in GROUPS:
        parts.append('<div><strong>'+escape(name)+'</strong>')
        for label,target in links:
            if parser.ids[target]!=1:
                raise ValueError("service navigation target missing or duplicate: "+target)
            parts.append('<a href="#'+escape(target,quote=True)+'">'+escape(label)+'</a>')
        parts.append('</div>')
    parts.append('</nav>')
    return html.replace(marker,marker+''.join(parts),1)
