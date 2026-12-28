"""Exercise OpenWrt's metadata template and fwtool on a disposable payload."""
import argparse
import copy
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "rebuild/oem-updated"))
from image_identity import check, parse_metadata, stage


def smoke(upstream, fwtool):
    revision = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "HEAD"], text=True).strip()
    template = (upstream / "include/image-commands.mk").read_text()
    template = template[template.index("compat_version="):template.index("define Build/append-metadata")]
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        recipe = work / "devices.mk"
        recipe.write_bytes((ROOT / "source/mt76x8.mk").read_bytes())
        stage(recipe, revision)
        source = recipe.read_text()
        begin = source.index("define Device/zbtlink_zbt-we5927\n")
        board_recipe = source[begin:source.index("\nendef", begin)+6]
        makefile = work / "Makefile"
        makefile.write_text("comma:=,\nempty:=\nspace:=$(empty) $(empty)\n" +
                            "VERSION_DIST:=OpenWrt\nVERSION_NUMBER:=25.12.6\nDEVICE_NAME:=zbtlink_zbt-we5927\nTARGETID:=ramips/mt76x8\nSUPPORTED_DEVICES:=zbtlink,zbt-we5927\n" +
                            board_recipe + "\n$(eval $(Device/zbtlink_zbt-we5927))\n" +
                            template + "\nmetadata:\n\t@echo $(call metadata_json)\n")
        metadata = subprocess.check_output(["make", "-s", "metadata"], cwd=work)
        image = work / "fixture.bin"
        image.write_bytes(b"offline metadata test\n")
        subprocess.run([fwtool, "-I", "-", image], input=metadata, check=True)
        result = parse_metadata(subprocess.check_output([fwtool, "-i", "-", image]))
        check(result, revision)
        for path, value in [(("veci_variant",), "full"), (("veci_source",), "0"*40),
                            (("supported_devices",), []), (("version","target"), "other"),
                            (("version","board"), "other"), (("version","version"), "25.12.5"),
                            (("version","dist"), ""), (("compat_version",), "2.0"),
                            (("metadata_version",), "0"), (("supported_devices",), result["supported_devices"] + ["other"]),
                            (("supported_devices",), result["supported_devices"] * 2)]:
            changed = copy.deepcopy(result)
            field = changed if len(path) == 1 else changed[path[0]]
            field[path[-1]] = value
            try:
                check(changed, revision)
            except ValueError:
                continue
            raise AssertionError(path)
        try:
            stage(recipe, revision)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted conflicting metadata")
        print("Pinned OpenWrt template + fwtool round trip passed; eleven mismatches and duplicate staging rejected.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("fwtool", type=Path)
    args = parser.parse_args()
    smoke(args.upstream, args.fwtool)
