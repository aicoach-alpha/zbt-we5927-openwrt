"""Receipt planner must distinguish duplicate imports from ambiguous implementations."""
import importlib.util,unittest
from pathlib import Path
P=Path(__file__).resolve().parents[1]/"ci/renew-source-acceptance.py"
spec=importlib.util.spec_from_file_location("renew_source_acceptance",P)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class First(unittest.TestCase):
    def test_probe(self):pass
class Second(unittest.TestCase):
    def test_probe(self):pass
class Discovery(unittest.TestCase):
    def test_duplicate_class_discovery_only(self):
        rows=m.index_test_cases([First("test_probe"),First("test_probe")])
        self.assertEqual(len(rows["test_probe"]),1)
        rows=m.index_test_cases([First("test_probe"),Second("test_probe"),First("test_probe")])
        self.assertEqual(len(rows["test_probe"]),2)
        self.assertEqual({type(x[1]) for x in rows["test_probe"]},{First,Second})
