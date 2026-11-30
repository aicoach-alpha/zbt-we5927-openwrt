import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
from check_feed_pins import verify
class FeedPins(unittest.TestCase):
 def test_exact_feed_set_and_revisions(self):
  a="a"*40;b="b"*40
  spec=f"src-git packages https://example.test/packages.git^{a}\nsrc-git luci https://example.test/luci.git^{b}\n"
  receipt=f"luci {b}\npackages {a}\n"
  self.assertEqual(verify(spec,receipt),2)
  for bad in (receipt.replace(a,b),receipt.splitlines()[0],receipt+f"other {a}\n",receipt+f"luci {b}\n"):
   with self.assertRaises(ValueError):verify(spec,bad)
  with self.assertRaises(ValueError):verify(spec.replace("^"+a,";master"),receipt)
