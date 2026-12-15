"""Explicit source-only asset transition composition; strict scopes never reused."""
from pathlib import Path
from wifi_regulatory_review import (ASSETS,BASELINE,DISJOINT,OLD_STAGER,OLD_STAGE,
    independent,retained,data)
from wifi_observation_review import (ASSET,BASE,BASELINE_SHA,previous_stager)
from exact_stage_receipt import PROOF,REFERENCE
from stage_modules import STAGER
# Only non-dashboard component scopes already reviewed as independent of the
# Wi-Fi regulatory component. Monitoring and shared/sensitive scopes excluded.
OBS_DISJOINT=DISJOINT-frozenset(("dashboard-current","monitor","lte-view","mandatory-read"))
def transition(root,legacy,scope,reference,proof):
    try:
        if independent(root,legacy,scope,reference,proof):
            return data(root,BASELINE)["files"],ASSETS
        if scope.name not in OBS_DISJOINT or reference!=REFERENCE:return None
        pins=legacy["source_sha256"]
        if set(legacy["operations"])!=set(scope.operations):return None
        if any("dashboard" in n or "home-adapter" in n or "wifi-observation" in n for n in pins):return None
        prior=previous_stager(root,proof)
        if prior is None:return None
        old=data(root,BASE+"baseline-exact-stage.json")
        expected=pins[str(STAGER)]
        if expected==old["source_stage_sha256"] and pins.get(PROOF,BASELINE_SHA)==BASELINE_SHA:
            return old["files"],frozenset((ASSET,))
        if (expected==OLD_STAGER and pins.get(PROOF,OLD_STAGE)==OLD_STAGE
            and retained(root,proof) and "rebuild/oem-updated/frontend/wifi-regulatory-method.js" not in pins):
            return data(root,BASELINE)["files"],ASSETS|{ASSET}
        return None
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return None
