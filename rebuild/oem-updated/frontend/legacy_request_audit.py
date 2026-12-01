"""Staged static asset check; not a browser UAT or authorization boundary."""
import re
from pathlib import Path
RETIRED = frozenset((
    "config_ss_redir", "config_ss_tunnel_dns", "config_ss_tunnel_server",
    "enable_mptcp_set", "mesh_botton", "set_disk", "set_port",
    "set_samba_info", "url_upgrade",
))
# Detect literal operation parameters (including whitespace in object literals).
# This does not prove that computed/dynamic URLs are unreachable.
PARAM = re.compile(r'(?:[?&]op=|\bop\s*:\s*["\x27]|["\x27]op["\x27]\s*:\s*["\x27])([A-Za-z0-9_]+)')
def audit(root):
    hits=[]
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and p.suffix in (".js",".html"):
            for op in sorted(set(PARAM.findall(p.read_text())) & RETIRED):
                hits.append((str(p.relative_to(root)),op))
    if hits:
        raise ValueError("Retired literal operation in staged OEM assets: "+repr(hits))
    return sorted(RETIRED)
