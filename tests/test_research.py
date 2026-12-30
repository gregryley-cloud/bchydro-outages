import json
import tempfile
import unittest
from pathlib import Path
from research import age_groups,record
class ResearchTests(unittest.TestCase):
    def test_aging_and_exclusions(self):
        t=1798620000
        rows=[
            dict(numCustomersOut=10,cause='Tree down',dateOff=(t-49*3600)*1000,regionName='Lower Mainland',municipality='Burnaby'),
            dict(numCustomersOut=5,cause='Planned work',dateOff=(t-100*3600)*1000),
            dict(numCustomersOut=3,cause='Unknown',dateOff=None),
            dict(numCustomersOut=6,cause='Tree down',dateOff=(t-80*3600)*1000,showDateOn=True),
            dict(numCustomersOut=1,cause='Tree down',dateOff=(t-72*3600)*1000),
        ]
        groups=age_groups(rows,t)
        self.assertEqual(groups['BC'],[14,3,11,2,11,2,1,1,3,1])
        self.assertEqual(groups['Region: Lower Mainland'][2],10)
    def test_retention_and_same_slot(self):
        t=1798620000
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);record(root,[],t);record(root,[],t+1);record(root,[],t+900)
            manifest=json.loads((root/'snapshots/research/manifest.json').read_text())
            self.assertEqual(len(manifest['days']),1)
            day=json.loads((root/'snapshots/research'/(manifest['days'][0]+'.json')).read_text())
            self.assertEqual(len(day),2)
            self.assertEqual(day[0]['groups']['BC'],[0]*10)
if __name__=='__main__': unittest.main()
