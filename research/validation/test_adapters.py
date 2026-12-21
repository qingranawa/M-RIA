import csv, tempfile, unittest
from pathlib import Path
from research.validation.adapters import adapt_prep_csv, PREP_FIELDS
from research.validation.check_index import check

class AdapterTests(unittest.TestCase):
    def write_csv(self, rows, fields=None):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); folder=Path(t.name)/'PREP-01'; folder.mkdir(); p=folder/'screen.csv'
        with p.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields or sorted(PREP_FIELDS)); w.writeheader(); w.writerows(rows)
        return p
    def test_valid_positive_preserves_values_without_eligibility_inference(self):
        row={k:'' for k in PREP_FIELDS}; row.update(case_id='P-1',permission_status='unknown',screen_status='pending')
        path=self.write_csv([row]); out=adapt_prep_csv(path); self.assertEqual(out['errors'],[]); self.assertFalse(out['eligibility_inferred']); self.assertFalse(out['rows'][0]['calculation_eligible']); self.assertEqual(check(out['index'],Path(path).parent.parent),[])
        self.assertEqual(out['index']['cases'][0]['admission'],'unknown')
    def test_negative_missing_header_and_duplicate_case(self):
        row={'case_id':'P-1'}; p=self.write_csv([row,row],fields=['case_id'])
        out=adapt_prep_csv(p); self.assertTrue(any('missing columns' in x for x in out['errors'])); self.assertTrue(any('duplicate case_id' in x for x in out['errors']))
    def test_boundary_empty_historical_file_is_valid_not_zero_evidence(self):
        out=adapt_prep_csv(self.write_csv([])); self.assertEqual(out['errors'],[]); self.assertEqual(out['rows'],[]); self.assertEqual(check(out['index'],Path(out['source']).parent.parent),[])

if __name__=='__main__': unittest.main()
