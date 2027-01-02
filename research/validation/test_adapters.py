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
    def test_duplicate_headers_are_reported_without_silent_overwrite(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        path=Path(t.name)/'PREP-01'/'screen.csv'; path.parent.mkdir()
        path.write_text('case_id,permission_status,permission_status\nSYN-1,unknown,pending\n',encoding='utf-8')
        out=adapt_prep_csv(path)
        self.assertTrue(any('duplicate' in item and 'permission_status' in item for item in out['errors']), out['errors'])
        self.assertTrue(all(row.get('legacy_values',{}).get('permission_status')!='pending' or 'duplicate' in ' '.join(out['errors']) for row in out['rows']))
        self.assertFalse(out['eligibility_inferred'])
    def test_extra_columns_report_path_and_physical_line_without_crashing(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        path=Path(t.name)/'PREP-01'/'screen.csv'; path.parent.mkdir()
        fields=['case_id']+sorted(PREP_FIELDS-{'case_id'})
        header=','.join(fields)
        path.write_text(header+'\n'+','.join(['SYN-1']+['']*(len(fields)-1))+',EXTRA\n',encoding='utf-8')
        out=adapt_prep_csv(path)
        joined='\n'.join(out['errors'])
        self.assertIn(str(path), joined)
        self.assertTrue(any(':2:' in item and 'extra' in item.lower() for item in out['errors']), out['errors'])
        self.assertEqual(out['rows'],[])
    def test_missing_trailing_fields_are_diagnosed(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        path=Path(t.name)/'PREP-01'/'screen.csv'; path.parent.mkdir()
        path.write_text('case_id,permission_status,screen_status\nSYN-1,unknown\n',encoding='utf-8')
        out=adapt_prep_csv(path)
        self.assertTrue(out['errors'])
        self.assertTrue(any(str(path) in item for item in out['errors']))
        self.assertTrue(any(':2:' in item for item in out['errors']), out['errors'])
    def test_missing_header_is_structured_error(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        path=Path(t.name)/'PREP-01'/'empty.csv'; path.parent.mkdir(); path.write_text('',encoding='utf-8')
        out=adapt_prep_csv(path)
        self.assertTrue(any('missing' in item.lower() and 'header' in item.lower() or 'missing columns' in item for item in out['errors']), out['errors'])
        self.assertEqual(out['rows'],[])
    def test_existing_prep_screening_files_keep_valid_empty_output(self):
        root=Path(__file__).resolve().parents[2]
        for rel in ('research/PREP-01/01_案例初筛.csv','research/PREP-02/01_案例初筛.csv'):
            out=adapt_prep_csv(rel)
            self.assertEqual(out['errors'],[], rel)
            self.assertEqual(out['rows'],[], rel)
            self.assertFalse(out['eligibility_inferred'])
            self.assertEqual(out['source'], rel)

if __name__=='__main__': unittest.main()
