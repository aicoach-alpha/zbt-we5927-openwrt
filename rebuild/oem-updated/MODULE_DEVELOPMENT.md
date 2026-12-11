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
receipts, or approves firmware installation. Authoritative acceptance and
release gates remain unchanged. Migration of those gates to dependency-bound
proofs requires review of complete dependency closure, not merely smaller hashes.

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
