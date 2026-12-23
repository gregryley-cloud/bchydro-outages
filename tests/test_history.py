import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import collect_history as collector
import archive
from history import summarize

T=1798012800
ROWS=[{'numCustomersOut': 10, 'regionName':'Lower Mainland','municipality':'Port Moody','cause':'Planned work'},
      {'numCustomersOut': 25, 'regionName':'Lower Mainland','municipality':'Coquitlam','cause':'Weather'}]

class TestHistory(unittest.TestCase):
    def test_aggregation(self):
        self.assertEqual(summarize(ROWS)['province']['BC'], [35,2,10,1,25,1,0,0])
        self.assertEqual(summarize([])['province']['BC'],[0]*8)
        with self.assertRaises(ValueError): summarize([{'numCustomersOut':-1}])
    def test_archive_persistent_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            collector.append_snapshot(root,ROWS,T-92*86400)
            collector.append_snapshot(root,ROWS,T)
            collector.append_snapshot(root,[],T+1)
            collector.append_snapshot(root,[],T+300)
            days=json.loads((root/'manifest.json').read_text())['days']
            self.assertEqual(days,[collector.date_key(T)])
            records=json.loads((root/'snapshots'/f'{days[0]}.json').read_text())
            self.assertEqual([r['t'] for r in records],[T,T+300])
            self.assertEqual(records[0]['groups']['province']['BC'][0],35)
            self.assertEqual(records[1]['groups']['province']['BC'][0],0)
            with patch.object(archive,'get_json',side_effect=lambda p,ttl: json.loads((root/p).read_text())):
                v=archive.view(24,'city','Port Moody',0,now=T+301)
                self.assertEqual(v['points'],[[T,10],[T+300,0]])
                self.assertEqual(v['areas'],['Coquitlam','Port Moody'])
                self.assertEqual(archive.view(24,'province','',8,now=T+301)['points'],[])
    def test_failed_fetch_does_not_create_zero(self):
        with patch.object(archive,'get_json',side_effect=OSError):
            with self.assertRaises(OSError): archive.view(now=T)
if __name__=='__main__': unittest.main()
