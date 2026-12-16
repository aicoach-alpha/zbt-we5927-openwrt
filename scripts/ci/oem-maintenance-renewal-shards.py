"""Explicit complete partition of registered scope renewal, not a release gate."""
import json,sys
from pathlib import Path
from scoped_renewal import RENEWABLE,plan
ROOT=Path(__file__).resolve().parents[2]
GROUPS=(
 ("lte-view","firmware-traffic"),
 ("maintenance","ntp","dashboard-current","backup-export","restore"),
 ("firewall-defaults","dhcp-reservation","route-write","ttl","board-guest"),
 ("optional","optional-write","mandatory-read","session"),
 ("pppoe-action","pppoe-discovery","pppoe-status","wan-write","wan-read","imei","power"),
 ("tunnel-inventory","disk-read","mesh-read","route-read","smb-inventory","smb-disable","watchdog","monitor","diagnostics","survey","local-ui","retired-actions"),
)
def groups():
    flat=[n for g in GROUPS for n in g]
    assert len(flat)==len(set(flat)) and set(flat)==RENEWABLE
    assert any({"dhcp-reservation","route-write"}<=set(g) for g in GROUPS)
    return GROUPS
if __name__=="__main__":
    g=groups()
    if len(sys.argv)==2:
        index=int(sys.argv[1]);assert 0<=index<len(g)
        print(" ".join(g[index]))
    else:
        p=plan(ROOT,sorted(RENEWABLE))
        assert not any(v["status"]=="review_required" for v in p.values()),p
        print(json.dumps([{"shard":i,"scopes":list(names),"tests":sum(len(b["ids"]) for n in names for b in p[n]["batches"].values())} for i,names in enumerate(g)],indent=2))
