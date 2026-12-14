# Independent adapter development lane

The existing source-acceptance and release records bind the complete generated
adapter and exact staged package. A local change therefore invalidates many
historical receipts. Keep release verification separate from the set of
development tests that actually needs to run.

The 52 read and 30 write case groups are independently editable part files,
with an explicit ordered layout and shared prefix/suffix. CGI aliases sharing
one handler form one group. Both original adapter files remain checked-in
generated runtime artifacts. Initial migration is byte-identical.

1. Edit the affected part files.
2. Assemble into a new scratch file:
   python3 rebuild/oem-updated/adapter_modules.py --variant read assemble /tmp/new-reader.sh
   (use write for the writer). Review the diff before replacing the generated
   file in the candidate checkout. Do not edit the generated artifact alone.
3. Run adapter_modules.py --variant read check and the corresponding write check.
4. From the architecture checkout, compare baseline and candidate:
   python3 rebuild/oem-updated/adapter_development.py /path/baseline /path/candidate /path/new-report --run
   The tool verifies module/artifact equality, identifies changed groups, and
   runs explicitly registered offline tests. --workers 2 permits bounded
   parallelism. Group logs and source digests are saved independently.

The registry includes the three PR 35 reads and 17 additional read/write groups.
Identical test lists within one adapter and candidate run once. Each group
retains its log and JSON. Count distinct log_group values for executions. Unregistered changed
groups and shared helper or dispatch changes require review. Other repository
changes require separate dependency assessment.

Structural equality is not proof of runtime equivalence when dependencies
change. The development lane never grants acceptance, modifies historical
receipts, or approves firmware installation. The release gate remains unchanged. Authoritative source acceptance is
separate and only the explicitly reviewed scopes below use narrower proofs.
Migration requires review of complete dependency closure, not merely smaller hashes.

## Exact-input development retry

For a clean baseline, candidate and runner checkout, append --checkpoint to
the initial --run invocation. On retry, pass --resume /path/previous-report
and a fresh output directory. Successful groups are reused only if the full
checkout identities, plan, tool fingerprints, environment fingerprint, exact
test source, adapter and recorded log still match. Missing, failing or invalid
groups run again. Inputs changing during the execution cause the run to fail.
Keep both output directories. This does not authenticate evidence against a
malicious local writer and does not replace source acceptance or release UAT.
The same entire candidate is required; a new source commit needs a fresh run.

## Dependency-scoped source acceptance (initial migration)
The official prebuild source validator now supports explicit reviewed scopes via
`scoped_stage_receipt.py`. The initial three scopes cover six operations:
passive tunnel inventory, storage inventory and passive mesh inventory.
A scope declares reviewed adapter group IDs rather than guessing from operation
names. Its receipt is captured only from the intact legacy receipt and verified
actual package. Existing native/test/log/source hashes remain pinned.

A later candidate must have exact deterministic adapter assembly, unchanged
dispatcher layout and shared helpers, unchanged reviewed modules, unchanged
other staged files, and an exact current stage/source binding. An unrelated
changed module must be registered in adapter development; unknown changes fail
closed. Any bad scoped receipt fails closed instead of falling back. The
candidate CLI still verifies the complete actual package inventory and the
release gate is unchanged. No hardware/browser/signing/flash acceptance is
inferred. The existing legacy validators remain active for unmigrated scopes.

Actual PR35 replay changed only get_openvpn_status, get_redirect_dnat and
search_ctcode_and_channals. All six scoped operations remained source-valid,
while all six were invalid under the old global binding. This is not approval
of the three modified modules or PR35. UI, shared dependencies and other
unmigrated review scopes still require independently reviewed migration.
Do not regenerate receipts merely to make the gate pass.

## Expanded read and frontend dependency migration (2026-12-11)

33 reviewed scopes now cover 84 operations. The exact existing source/log
proofs and full 109-file staged baseline remain the input to capture.
Write adapter bytes remain pinned even for mixed read/write scopes.
The development registry has 42 of 82 adapter groups mapped.
Actual PR35 package comparison preserved 67/84 scoped operations;
17 remain affected (including shared fixture dependencies). No new
operation has been promoted to source acceptance.

For a registered isolated frontend component, run:

```sh
python3 rebuild/oem-updated/frontend_scope_receipt.py OLD_ROOT NEW_ROOT OLD_PACKAGE NEW_PACKAGE VENDOR_IMAGE
```

Review the emitted proof, and store it at
`rebuild/oem-updated/frontend-scoped-change.json` in the candidate only
alongside its independently captured current exact-stage receipt. Both
packages must be real staged outputs. The proof accepts only exact
replacement of the registered component with identical remaining bytes,
complete affected asset sets, same stager and manifest, and fixed inventory.
The actual staged disk-view fixture preserved 83/84 scoped operations;
get_disk remained affected. This was a controlled comment-only test, not
a feature acceptance or browser test. Shared staging changes, write adapter
changes, unknown assets and unmigrated scopes remain strict. No receipt
authorizes hardware, signing, browser or flash acceptance.

## Write and staging architecture expansion (2026-12-12)

All 82 adapter groups now have explicit development test IDs (56 unique
methods). Registration is a test selection contract, not evidence of a
successful execution. The exact assembly cache keys the full inventory of
file names and bytes, not timestamps, paths, or acceptance decisions.

23 existing reviewed scopes (59 operations) now bind write groups as well as
read groups. Migration captures intact historical receipts against the same
actual package; it does not promote any operation. Same-provider and
cross-fixture write groups are explicitly included. Ten scopes, including
maintenance, session, restore, externally bound PPPoE CI and security-related
reviews, retain the strict complete write-adapter dependency. Shared prefix,
suffix, layout, and unregistered changes remain fail-closed.

Actual comment-only NTP writer restage: 109 files, exactly one writer delta,
51/84 scoped operations retained, 33 correctly affected; the isolated NTP
and schedule adapter fixture passed. This is not a live router test.

The stager has 23 ordered byte-exact source fragments under stage-modules.
Use stage_modules.py verify to check source assembly. Edit the relevant part
then assemble to a new output path and review before replacing the generated
stage_variant.py. The original stager bytes remain unchanged by this
architecture migration. The impact planner requires real staging for changed
components and refuses shared or unmapped changes. verify_output_impact
compares actual package inventories and rejects unexpected output deltas.
A comment-only disk stager change was restaged and all 109 files matched.
This does not relax historical global stager receipt checks: source acceptance
migration for changed staging code still requires independent review.

## Semantic-preserving stager equivalence (2026-12-12)

A non-behavioral local stager edit must not require broad native replay
solely because the original Python file digest changed. Generate the proof
only from the original accepted actual stage and a newly staged actual
candidate:

```sh
python3 rebuild/oem-updated/stager_equivalence.py OLD_ROOT NEW_ROOT OLD_PACKAGE NEW_PACKAGE VENDOR_IMAGE
```

The candidate must have byte-exact stage-module assembly. Capture checks the
original historical exact-stage receipt, both actual packages, identical AST
(including type comments), local component boundaries and identical complete
stage inventories. Store the generated proof as
`rebuild/oem-updated/stager-equivalence.json` alongside the candidate's new
exact-stage receipt, not in place of historical receipts. Every consumer
rechecks old source digest, historical proof digest when present, exact
current source and package receipt, AST and component assembly. Missing,
stale, changed-output or behavior-changing proof fails closed.
The candidate CLI continues to check the actual complete package.

Eight sensitive scopes (maintenance, session, restore, backup-export,
firmware-traffic, diagnostics and the two PPPoE native CI-bound scopes)
remain strict. Unmigrated legacy validators and signed/release conditions
are unchanged. This mechanism deliberately does not authorize substantive
stager edits, shared code changes, or acceptance promotion.

Actual disk comment-only proof: all 109 stage files identical, 64/84
migrated operations retain source evidence, 20 remain strict. Optimized
repeated exact-byte AST/compile caching: 32.089s to 2.680s on this local
fixture. No mutable acceptance result, path or timestamp cache.

## Combined staging and adapter development lane (2026-12-12)

A pending stage review must not prevent independent, mapped adapter tests.
The adapter runner executes known independent groups and returns exit 2
when a separate review is still required; an actual failed test returns 1.

For an actual isolated source archive and actual packages built from the
same verified vendor input, use:

```sh
python3 rebuild/oem-updated/staged_development.py BASE_ROOT CANDIDATE_ARCHIVE BASE_PACKAGE CANDIDATE_PACKAGE VENDOR_IMAGE EVIDENCE_DIR --run --workers 2 --checkpoint
```

Resume the same inputs in a new evidence directory with
`--resume PREVIOUS_EVIDENCE_DIR`. The checkpoint binds every available
candidate source byte, both stage inventories, plan, runner code and
environment/tool identity. Individual successful logs and results are
persisted after exact-input rechecking; failed, skipped, missing, timed
out or modified logs cannot be reused. A changed runner, package, source
or environment requires a new checkpoint. This is not an authenticated
acceptance or release receipt.

The registered client-inventory helper is classified as local only if its
single call belongs to the client stage section, all remaining shared
bytes match, and the actual package delta is within the reviewed boundary.
The original client policy handler must remain byte-identical. Unknown
runtime, backend, frontend or stage changes retain a separate review.
Three adapter groups plus client inventory on exact PR35 09845960 selected
five methods. Real initial execution5/5 passed; under host pressure two
6-second native fixture calls timed out. Resume with one worker reused3
and executed2, all passed. The PR35 source was independently restaged
again and all109 files matched the existing package. The firmware image,
source acceptance rows, signed evidence and hardware gate remain unchanged.

The runner now caps parallelism by CPU count, load and CPU PSI, serializes
native fixtures through a bounded cooperative per-user host lock, and
uses bounded owned process groups for test timeout/cancellation. Stage-only
tests can overlap a native fixture only on a healthy host. Internal native
test timeouts are not increased. A busy lock returns a resource-wait
failure which can be resumed, not an accepted result.

## Historical regression isolation and actual passive stage replay

Historical positive/negative receipt regressions now use the reviewed
immutable commit 76afacd68b890156abca9476fe99958577cacecf. The test fixture
is extracted from Git, not populated with the current candidate's changed
source. Missing fixture Git objects fail explicitly. The current candidate
is evaluated separately with the actual root; the prebuild CLI never
selects the historical fixture. Source integration CI therefore tests
validator behavior without confusing historical evidence with candidate
acceptance. Actual candidate blockers are reported separately.

For an isolated, actual client stage module edit, six named passive source
scopes (disk, mesh, tunnel inventory, WAN read, SMB inventory and PPPoE
status) can obtain a fresh scoped replay. The tool compares actual complete
packages and checked-in exact stage proofs, checks historical evidence
and source identity, and runs every named historical test for the chosen
scopes against the current actual candidate package. It writes fresh
logs and a separate replay receipt to a new evidence directory:

```sh
python3 rebuild/oem-updated/passive_stage_replay.py BASE_ROOT CANDIDATE_ROOT BASE_PACKAGE CANDIDATE_PACKAGE VENDOR_IMAGE EVIDENCE_DIR --scopes disk-read mesh-read tunnel-inventory smb-inventory wan-read pppoe-status
```

The receipt is stored at rebuild/oem-updated/passive-stage-replay.json and
logs in docs/oem-source-acceptance/passive-stage-replay/ only after actual
execution. The validator continues to require the original receipts/logs,
scoped adapter closure, all unrelated package bytes, exact stage identity
and real passing named test logs. No source receipt or log is rewritten.
Strict/security/write/release acceptance is unchanged.

For a subsequent candidate differing only in the allowed stage component,
use the same command with --reuse-from PRIOR_ROOT --reuse-package PRIOR_PACKAGE.
The previous actual package, original replay and current actual package
must all validate, and the scope-specific input fingerprints must be
identical. Reused logs carry explicit prior-stage and original-test-stage
provenance; no test is claimed to have run on the current candidate.
Unknown or changed scope dependencies require fresh review.

Actual PR35 cc34fdc2: 26/26 named tests passed in six passive scopes on
pkg1215; nine previously reviewed source operations revalidated, current
candidate blocked 135 -> 126, three candidate gates and 158+5 release
blockers unchanged. Controlled reuse on the earlier real b78f4596
pkg1115-fixed: six scopes / 26 logs reused, zero test executions on that
comparison candidate. Both actual packages and complete inventories verified.

## Persistent local development after NAS reboot (2026-12-14)

Use an approved permanent worktree under the project worktrees directory
and an owner-only local cache under the project artifacts directory. Do not
store source worktrees, vendor references, native test tools, or completed
evidence only under /tmp. The NAS worktree helper now accepts an explicit
reviewed local VeCI ref; its dry-run must identify the exact base commit
before checkout. The existing original repository is not modified.

The persistent-stage CLI verifies the pinned stock SHA, full staged source
dependency inventory and mode bits, byte-exact module assembly, and all
actual files against the existing checked-in stage proof:
```sh
python3 rebuild/oem-updated/persistent_stage.py --vendor LOCAL_PINNED_STOCK --cache PRIVATE_PERSISTENT_CACHE
python3 rebuild/oem-updated/persistent_stage.py --vendor LOCAL_PINNED_STOCK --cache PRIVATE_PERSISTENT_CACHE --reuse-only
```
The cache is content-addressed and local only, outside the Git worktree.
A per-key lock prevents duplicate restaging; incomplete attempts never
become valid entries. A hit rechecks the full actual package and mode
inventory. Changes to staging inputs or the exact proof cause a new key;
no stage or source acceptance proof is silently rewritten. Do not commit
vendor or staged proprietary assets. Real c7e86f42 recovery reproduced
all 109 files, then independently reused them without restaging.

Before starting native fixtures the runner checks CPU, I/O full PSI,
memory full PSI and available RAM. Severe resource pressure returns
DEVELOPMENT_RESOURCE_DEFERRED with no test process launched, distinct
from a real test failure. The original internal fixture timeouts remain
unchanged. A pending scope is retried only with valid resources; previous
passed scope evidence is preserved. Native host-tool provisioning can use
VECI_HOST_BUILD_JOBS=1 for limited hosts, with the exact same upstream
pins. Use a permanent private artifact directory for the host prefix.

These changes are source-development infrastructure only, not acceptance
promotion, firmware build, hardware verification, or flash permission.

## Pending passive renewal on a constrained NAS

`scoped_renewal.py` plans the registered passive scopes from their actual
current validators and immutable historical named test logs. Already valid
scopes are skipped. Each raw test batch is checkpointed by exact clean
source commit/tree, actual staged proof, runner, test IDs, sanitized
execution environment and tool hashes. Offline fixtures do not require
native host tools; unregistered tests require the pinned native prefix.
A partial/failed/skipped/deferred batch cannot be reused as PASS. Results
are development evidence only: no receipt or operation state is edited.

Use the explicit `passive-renewal` profile of the existing
oem-updated-source workflow to move these bounded tests to GitHub's hosted
runner when NAS I/O is congested. Default full source CI remains unchanged.
The runner fetches only the already pinned public OEM stock file and
verifies the exact 109-file package proof; it uploads raw test evidence
only, never the vendor image or staged proprietary assets. Successful
batches must be reviewed against the original acceptance gate before
renewing source receipts.
