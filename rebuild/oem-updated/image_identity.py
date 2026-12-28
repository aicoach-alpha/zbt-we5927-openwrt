"""Bind the OEM candidate to its board, variant and repository revision."""
import argparse
import json
import re
from pathlib import Path

DEVICE = "zbtlink_zbt-we5927"
VARIANT = "oem-updated"


def stage(recipe, revision):
    lines = recipe.read_text().splitlines(keepends=True)
    start = f"define Device/{DEVICE}\n"
    if lines.count(start) != 1:
        raise ValueError("missing or ambiguous WE5927 recipe")
    begin = lines.index(start) + 1
    end = lines.index("endef\n", begin)
    if any("IMAGE_METADATA" in line for line in lines[begin:end]):
        raise ValueError("existing device metadata requires review")
    lines.insert(end, f'  IMAGE_METADATA := "veci_variant":"{VARIANT}", "veci_source":"{revision}"\n')
    recipe.write_text("".join(lines))


def parse_metadata(raw):
    def unique_fields(pairs):
        fields = {}
        for key, value in pairs:
            if key in fields:
                raise ValueError(f"duplicate firmware metadata field: {key}")
            fields[key] = value
        return fields

    return json.loads(raw, object_pairs_hook=unique_fields)


def check(metadata, revision):
    if not isinstance(metadata, dict):
        raise ValueError("OEM firmware metadata must be an object")
    version = metadata.get("version")
    devices = metadata.get("supported_devices")
    expected = {
        "dist": "OpenWrt", "version": "25.12.6",
        "target": "ramips/mt76x8", "board": DEVICE,
    }
    if not isinstance(version, dict) or any(version.get(k) != v for k, v in expected.items()):
        raise ValueError("OEM firmware platform or release mismatch")
    aliases = ["zbt-we5927", "zbtlink,zbt-we5927"]
    if not isinstance(devices, list) or not all(isinstance(d, str) for d in devices) or sorted(devices) != aliases:
        raise ValueError("OEM firmware supported device list mismatch")
    if (metadata.get("veci_variant") != VARIANT or metadata.get("veci_source") != revision
            or metadata.get("metadata_version") != "1.1" or metadata.get("compat_version") != "1.0"):
        raise ValueError("OEM firmware identity mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("stage", "check"))
    parser.add_argument("path", type=Path)
    parser.add_argument("revision", type=lambda s: s if re.fullmatch("[0-9a-f]{40}", s) else parser.error("invalid source commit"))
    args = parser.parse_args()
    if args.action == "stage":
        stage(args.path, args.revision)
    else:
        check(parse_metadata(args.path.read_bytes()), args.revision)
