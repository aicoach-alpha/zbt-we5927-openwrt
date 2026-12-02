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


def check(metadata, revision):
    devices = metadata.get("supported_devices")
    version = metadata.get("version")
    if not (metadata.get("veci_variant") == VARIANT and metadata.get("veci_source") == revision
            and isinstance(version, dict) and version.get("target") == "ramips/mt76x8"
            and isinstance(devices, list) and "zbtlink,zbt-we5927" in devices):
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
        check(json.loads(args.path.read_text()), args.revision)
