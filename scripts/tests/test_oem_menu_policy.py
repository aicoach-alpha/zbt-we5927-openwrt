import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
from frontend.menu_policy import apply_menu_policy,DISABLED
class MenuPolicy(unittest.TestCase):
 def test_profiles_hide_unavailable_forms_but_keep_guest_discoverable(self):
  for full in (False,True):
   m={g:dict.fromkeys(keys,1) if full else {} for g,keys in DISABLED.items()}
   m["wifi"].update(wifi_2=1,wifi_5=0,wifi_60=0,wifi_guest=0)
   m["net"]["net_lan"]=1
   m["mgnt"]={"mgnt_sysupgrade":1}
   self.assertIs(apply_menu_policy(m),m)
   for g,keys in DISABLED.items():
    self.assertTrue(all(m[g][k]==0 for k in keys))
   self.assertEqual(m["wifi"]["wifi_guest"],1)
   self.assertEqual(m["net"]["net_lan"],1)
   self.assertEqual(m["mgnt"]["mgnt_sysupgrade"],1)
   self.assertEqual(apply_menu_policy(copy.deepcopy(m)),m)
   bad=copy.deepcopy(m);bad["wifi"]["wifi_5"]=1
   with self.assertRaises(ValueError):apply_menu_policy(bad)
   bad=copy.deepcopy(m);bad["srv"]["pptp"]="1"
   with self.assertRaises(ValueError):apply_menu_policy(bad)
