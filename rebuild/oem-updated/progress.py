"""Report current evidence levels; never infer functional PASS from fixtures."""
import collections
import json
from pathlib import Path
from prebuild_gate import check, check_candidate

a=json.loads(Path(__file__).with_name("operation-acceptance.json").read_text())
m={"reference_sha256":a["reference_sha256"],"operations":list(a["operations"])}
counts, release, release_gates=check(m,a)
_, candidate, candidate_gates=check_candidate(m,a)
# Disjoint work queues derived from the actual gate; no promotion of fixtures.
candidate_queues = collections.defaultdict(list)
for op in sorted(candidate):
    row = a["operations"][op]
    if row["state"] == "UNIMPLEMENTED":
        queue = "unimplemented"
    elif row["state"] == "FIXTURE_PASS":
        queue = "fixture_source_review_and_remaining_limitations"
    elif row["state"] == "SOURCE_DISABLED_REVIEWED":
        queue = "disabled_ui_and_review"
    else:
        queue = "other_candidate_blockers"
    candidate_queues[queue].append(op)
print(json.dumps({
    "operation_states":dict(counts),
    "total":len(a["operations"]),
    "fixture_pass":counts["FIXTURE_PASS"],
    "functional_pass":counts["FUNCTIONAL_PASS"],
    "disabled_release_pass":counts["REVIEWED_DISABLED_PASS"],
    "unimplemented":counts["UNIMPLEMENTED"],
    "candidate_blocked_operations":len(candidate),
    "candidate_work_queues":{k:{"count":len(v),"operations":v} for k,v in sorted(candidate_queues.items())},
    "candidate_blocked_gates":candidate_gates,
    "release_blocked_operations":len(release),
    "release_blocked_gates":release_gates,
},indent=2))
