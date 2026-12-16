"""Report disjoint current development queues without promoting acceptance."""
import collections
import json
from pathlib import Path
from prebuild_gate import check, check_candidate

QUEUES=("unimplemented","fixture_source_review_and_remaining_limitations",
        "disabled_ui_and_review","other_candidate_blockers")

def report(root=None):
    root=Path(root or Path(__file__).resolve().parents[2])
    a=json.loads((root/"rebuild/oem-updated/operation-acceptance.json").read_text())
    m={"reference_sha256":a["reference_sha256"],"operations":list(a["operations"])}
    counts,release,release_gates=check(m,a)
    _,candidate,candidate_gates=check_candidate(m,a,root)
    queues={name:[] for name in QUEUES}
    for op in sorted(candidate):
        state=a["operations"][op]["state"]
        queue={
            "UNIMPLEMENTED":"unimplemented",
            "FIXTURE_PASS":"fixture_source_review_and_remaining_limitations",
            "SOURCE_DISABLED_REVIEWED":"disabled_ui_and_review",
        }.get(state,"other_candidate_blockers")
        queues[queue].append(op)
    total=len(a["operations"])
    return {
        "operation_states":dict(counts),
        "total":total,
        "fixture_pass":counts["FIXTURE_PASS"],
        "functional_pass":counts["FUNCTIONAL_PASS"],
        "disabled_release_pass":counts["REVIEWED_DISABLED_PASS"],
        "unimplemented":counts["UNIMPLEMENTED"],
        "candidate_accepted_operations":total-len(candidate),
        "candidate_blocked_operations":len(candidate),
        "candidate_work_queues":{k:{"count":len(v),"operations":v}
                                 for k,v in sorted(queues.items())},
        "candidate_blocked_gates":candidate_gates,
        "candidate_source_gate_ready":not candidate and not candidate_gates,
        "release_accepted_operations":total-len(release),
        "release_blocked_operations":len(release),
        "release_blocked_gates":release_gates,
        "release_gate_ready":not release and not release_gates,
    }

if __name__=="__main__":
    print(json.dumps(report(),indent=2))
