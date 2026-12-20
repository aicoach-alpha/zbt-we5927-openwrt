"""Identify all paths and file contents in a staged component test."""
import hashlib
import json

from exact_stage_receipt import inventory


def inventory_digest(files):
    encoded = json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def package_digest(package):
    return inventory_digest(inventory(package))
