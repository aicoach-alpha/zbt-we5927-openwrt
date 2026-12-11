"""Explicit, reusable offline source dependencies for OEM adapter reviews.

The authoritative CLI must still match every staged package byte. This lane
only retains verified source evidence across registered unrelated changes.
It cannot promote an operation to functional, hardware or release acceptance.
"""
import json
import subprocess
from dataclasses import dataclass

from adapter_modules import (ADAPTER, MODULES, WRITE_ADAPTER, WRITE_MODULES,
                             assemble, digest, partition)
from adapter_development import TESTS
from exact_stage_receipt import BACKEND, PROOF, valid as exact_valid, matches_package

SCHEMA = "oem-scoped-source-receipt.v1"
STAGER = "rebuild/oem-updated/stage_variant.py"
STAGED_ADAPTER = "files/usr/libexec/oem-updated/read-only-adapter"
ADAPTERS = {
    "read": (ADAPTER, MODULES, STAGED_ADAPTER),
    "write": (WRITE_ADAPTER, WRITE_MODULES, "files/usr/libexec/oem-updated/write-adapter"),
}

@dataclass(frozen=True)
class Scope:
    name: str
    operations: tuple
    groups: tuple  # (variant, explicitly reviewed module groups)

    @property
    def legacy(self):
        return "rebuild/oem-updated/" + self.name + "-source-review.json"

    @property
    def receipt(self):
        return "rebuild/oem-updated/" + self.name + "-scoped-review.json"

TUNNEL = Scope("tunnel-inventory", ("get_n2n_status", "get_ss_dns", "get_ss_redir",
                                  "get_ss_tunnel_info"),
               (("read", ("get_n2n", "get_ss_dns")),))
DISK = Scope("disk-read", ("get_disk",), (("read", ("get_disk",)),))
MESH = Scope("mesh-read", ("get_mesh_topology",), (("read", ("get_mesh_topology",)),))
PILOT, LEGACY, OPS = TUNNEL.receipt, TUNNEL.legacy, frozenset(TUNNEL.operations)

def read_file(root, name):
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing or nonregular dependency")
    return path.read_bytes()

def load(root, name):
    return json.loads(read_file(root, name))

def adapter_scope(root, variant, groups):
    source, directory, _ = ADAPTERS[variant]
    data = read_file(root, source)
    if assemble(root / directory, variant) != data:
        raise ValueError("adapter/module assembly mismatch")
    prefix, parts, suffix = partition(data, variant)
    layout = [[name, labels] for name, (labels, _) in parts.items()]
    if not groups or not set(groups).issubset(parts):
        raise ValueError("unexpected reviewed dependency map")
    hashes = {name: digest(block) for name, (_, block) in parts.items()}
    return {"layout": layout, "prefix": digest(prefix), "suffix": digest(suffix),
            "modules": {name: hashes[name] for name in groups},
            "all_module_hashes": hashes}

def current(root, legacy, reference):
    proof = load(root, PROOF)
    if not exact_valid(proof, legacy["source_sha256"][STAGER], reference, BACKEND):
        raise ValueError("invalid current stage")
    for dest, source in BACKEND.items():
        if proof["files"].get(dest) != digest(read_file(root, source)):
            raise ValueError("current stage/source mismatch")
    return proof

def snapshot(root, legacy, reference, scope=TUNNEL):
    # Every non-scoped dependency, including the original test and log bytes,
    # is still pinned by the legacy receipt. No blanket digest rewrite.
    if set(legacy["operations"]) != set(scope.operations):
        raise ValueError("operation scope mismatch")
    excluded = {PROOF} | {str(ADAPTERS[v][0]) for v, _ in scope.groups}
    if not excluded.issubset(legacy["source_sha256"]):
        raise ValueError("legacy receipt missing scoped dependencies")
    for name, expected in (legacy["source_sha256"] | legacy["logs"]).items():
        if name not in excluded and digest(read_file(root, name)) != expected:
            raise ValueError("legacy dependency drift: " + name)
    proof = current(root, legacy, reference)
    excluded_stage = {ADAPTERS[v][2] for v, _ in scope.groups}
    return {"schema": SCHEMA, "reference_sha256": reference,
            "operations": sorted(scope.operations),
            "legacy_sha256": digest(read_file(root, scope.legacy)),
            "adapters": {v: adapter_scope(root, v, groups) for v, groups in scope.groups},
            "other_stage_files": {name: value for name, value in proof["files"].items()
                                  if name not in excluded_stage},
            "hardware_uat": "not_run", "browser_uat": "not_run", "flash_allowed": False}

def capture(root, package, legacy, reference, scope=TUNNEL):
    # Only migrate intact legacy evidence against the actual baseline package.
    for name, expected in (legacy["source_sha256"] | legacy["logs"]).items():
        if digest(read_file(root, name)) != expected:
            raise ValueError("legacy receipt not current: " + name)
    if not matches_package(package, current(root, legacy, reference)):
        raise ValueError("actual package differs from exact baseline")
    return snapshot(root, legacy, reference, scope)

def valid(root, legacy, reference, scope=TUNNEL):
    try:
        old = load(root, scope.receipt)
        new = snapshot(root, legacy, reference, scope)
        for variant, _ in scope.groups:
            before = old["adapters"][variant].pop("all_module_hashes")
            after = new["adapters"][variant].pop("all_module_hashes")
            if set(before) != set(after):
                return False
            # Unregistered changes are not assumed independent. Only registered
            # development groups may differ; changed groups keep their own gates.
            if any(before[name] != after[name] and (variant,name) not in TESTS
                   for name in before):
                return False
        return old == new
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError,
            subprocess.SubprocessError):
        return False

def dependencies_valid(root, legacy, reference, scope):
    path = root/scope.receipt
    if path.exists() or path.is_symlink():
        # A bad scoped receipt must not silently fall back to legacy.
        return valid(root, legacy, reference, scope)
    return all(digest(read_file(root, name)) == expected
               for name, expected in (legacy["source_sha256"] | legacy["logs"]).items())
