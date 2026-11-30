import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"rebuild/oem-updated"))
from frontend.service_navigation import GROUPS,add_navigation
class ServiceNavigation(unittest.TestCase):
 def test_unique_targets_and_private_main(self):
  targets=[target for _,links in GROUPS for _,target in links]
  html='<main id="tools" hidden>'+''.join('<div id="'+t+'"></div>' for t in targets)+'</main>'
  result=add_navigation(html)
  self.assertEqual(len(targets),len(set(targets)))
  self.assertIn('<main id="tools" hidden><nav',result)
  for t in targets:self.assertIn('href="#'+t+'"',result)
  with self.assertRaises(ValueError):add_navigation(html.replace('id="sms-status"','id="other"'))
  with self.assertRaises(ValueError):add_navigation(html.replace('</main>','<div id="sms-status"></div></main>'))
