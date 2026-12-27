"""Exercise both SIM directions and selector polarities in offline fixtures."""
import tempfile
import unittest
from pathlib import Path
from test_lte_sim_switch_failure import simulate


class PersistenceMatrix(unittest.TestCase):
    def test_both_directions_and_polarities_preserve_existing_state(self):
        for previous in (1, 2):
            target = 3 - previous
            for first in (0, 1):
                old_level = first if previous == 1 else 1 - first
                new_level = 1 - old_level
                for failing in ("set", "commit"):
                    with self.subTest(previous=previous, first=first, failure=failing):
                        with tempfile.TemporaryDirectory() as tmp:
                            d = Path(tmp)
                            (d/"selector").write_text(str(previous))
                            (d/"state").write_text("existing-state\n")
                            fixture = f"""
STATE='{d}/state'
cfg() {{
 case "$1" in
 sim) echo {previous};;
 sim_gpio) echo 46;;
 sim1_value) echo {first};;
 sim2_value) echo {1-first};;
 esac
}}
selector_slot() {{ cat '{d}/selector'; }}
gpio_set() {{
 printf 'fixture level=%s\\n' "$2"
 if [ "$2" = {first} ]; then echo 1 > '{d}/selector'; else echo 2 > '{d}/selector'; fi
}}
uci() {{
 [ "$2" = changes ] && return 0
 [ "$4" = {failing} ] && return 1
 return 0
}}
log() {{ printf '%s\\n' "$*" >&2; }}
"""
                            result = simulate(fixture, f"set_sim {target}")
                            self.assertEqual(result.returncode, 1, result.stderr)
                            self.assertEqual(result.stdout.splitlines(), [
                                f"fixture level={new_level}",
                                f"fixture level={old_level}",
                            ])
                            self.assertEqual((d/"selector").read_text().strip(), str(previous))
                            self.assertEqual((d/"state").read_text(), "existing-state\n")
                            self.assertIn("SIM selector restored after configuration failure; modem service unverified", result.stderr)
                            self.assertNotIn("SIM selector changed to", result.stderr)


if __name__ == "__main__":
    unittest.main()
