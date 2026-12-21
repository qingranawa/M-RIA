import copy, hashlib, unittest
from pathlib import Path
from research.validation.check_index import check, schema_errors, schema_definition_errors, SCHEMA_PATH
import json

BASE={"schema_version":"1.0.0","study_id":"fixture","stage":"M5-P","status":"active",
"sources":[{"id":"s1","path":"README.md","kind":"legacy_document"}],
"evidence":[{"id":"e1","source_id":"s1","state":"not_obtained"}],
"cases":[{"id":"c1","admission":"included","calculation_eligible":True,"configuration_status":"ready","evidence_ids":["e1"]}],
"experiment":{"arms":["A","B","C","D"],"configuration_blocked":False,"records":[{"case_id":"c1","arm":"A","population":"constructed","included_in_statistics":False}]},
"analysis_plan":{"source_id":"s1","status":"exploratory","minimum_n":1,"allowed_arms":["A"]},
"statistics":[{"name":"n","value":1,"n":1,"arm":"A","analysis_type":"exploratory"}],
"conclusions":[{"id":"con1","text":"candidate statement","evidence_ids":["e1"],"experiment_case_ids":["c1"]}]}

class IndexTests(unittest.TestCase):
    def test_positive_valid_complete_minimum_record(self): self.assertEqual(check(BASE,Path(__file__).resolve().parents[2]),[])
    def test_positive_additive_namespaced_extension(self):
        d={**BASE,'extensions':{'org.example.note':{'state':'unknown','value':None}}}
        self.assertEqual(check(d,Path(__file__).resolve().parents[2]),[])
    def test_negative_schema_rejects_types_unknown_fields_and_ranges(self):
        d={**BASE,"metadata":{"title":3,"oops":True},"stage":"M9","extra":1}
        errors="\n".join(check(d))
        self.assertIn("expected string",errors); self.assertIn("additional property",errors); self.assertIn("pattern",errors); self.assertIn("extra",errors)
        d=copy.deepcopy(BASE); d['cases']=[None]
        self.assertIn('expected object','\n'.join(check(d)))
    def test_negative_missing_and_duplicate_references_or_ids(self):
        d=copy.deepcopy(BASE); d['sources'].append(d['sources'][0]); d['cases'][0]['admission']='pending'; d['cases'][0]['evidence_ids']=['absent']; d['cases'][0]['calculation_eligible']=True
        d['conclusions'][0]['evidence_ids']=['absent']; d['conclusions'][0]['experiment_case_ids']=['absent']
        errors="\n".join(check(d,Path(__file__).resolve().parents[2]))
        self.assertIn('duplicate identifier',errors); self.assertIn('eligible case must be included',errors); self.assertIn('unknown evidence',errors); self.assertIn('no corresponding experimental record',errors)
    def test_boundary_unknown_and_not_obtained_do_not_become_zero(self):
        d={**BASE,"missing_fields":[{"field":"reviewer","state":"not_obtained"}],"evidence":[{"id":"e1","source_id":"s1","state":"unknown"}]}
        self.assertEqual(check(d,Path(__file__).resolve().parents[2]),[])
    def test_duplicate_evidence_requires_explicit_relationship(self):
        d=copy.deepcopy(BASE); d['evidence'][0].update(state='available',locator='p.4',sha256='a'*64)
        d['evidence'].append({'id':'e2','source_id':'s1','state':'available','locator':'p.4','sha256':'a'*64})
        self.assertIn('duplicate content/location','\n'.join(check(d,Path(__file__).resolve().parents[2])))
        d['evidence'][1]['duplicate_of']='e1'
        self.assertNotIn('duplicate content/location','\n'.join(check(d,Path(__file__).resolve().parents[2])))
    def test_negative_blocked_configuration_and_constructed_population(self):
        d=copy.deepcopy(BASE); d['experiment']['configuration_blocked']=True; d['experiment']['records'][0].update(calculation_state='computed',included_in_statistics=True)
        errors="\n".join(check(d,Path(__file__).resolve().parents[2]))
        self.assertIn('cannot compute results',errors); self.assertIn('constructed/AI trial cannot count',errors)
        d=copy.deepcopy(BASE); d['cases'][0]['configuration_status']='blocked'; d['experiment']['records'][0]['calculation_state']='computed'
        self.assertIn('configuration-blocked case cannot compute','\n'.join(check(d,Path(__file__).resolve().parents[2])))
    def test_negative_duplicate_arm_case_and_score_out_of_range(self):
        d=copy.deepcopy(BASE); d['experiment']['records']=[{"case_id":"c1","arm":"A","population":"human_review","scores":{"H":4}},{"case_id":"c1","arm":"A","population":"human_review"}]
        errors="\n".join(check(d,Path(__file__).resolve().parents[2]))
        self.assertIn('duplicate case/arm',errors)
        d['experiment']['records'][0]['scores']['H']=4.1
        self.assertIn('above maximum 4','\n'.join(check(d,Path(__file__).resolve().parents[2])))
    def test_negative_preregistration_source_lock_and_plan_constraints(self):
        d=copy.deepcopy(BASE); d['analysis_plan'].update(status='preregistered',source_id='missing',version='1',locked_at='2026-01-01'); d['statistics'][0].update(analysis_type='confirmatory',n=0)
        errors="\n".join(check(d,Path(__file__).resolve().parents[2]))
        self.assertIn('unknown preregistration source',errors); self.assertIn('requires immutable SHA-256',errors)
        self.assertIn('below preregistered minimum_n',errors)
    def test_positive_locked_preregistration_with_declared_methods(self):
        d=copy.deepcopy(BASE); source_hash=hashlib.sha256((Path(__file__).resolve().parents[2]/'README.md').read_bytes()).hexdigest(); d['sources'][0]['sha256']=source_hash
        d['analysis_plan'].update(status='preregistered',source_id='s1',version='v1',locked_at='2026-01-01',lock_sha256=source_hash,methods=['mean'],missing_data_rule='exclude_unknown',strata=['pilot'])
        self.assertEqual(check(d,Path(__file__).resolve().parents[2]),[])
    def test_negative_unregistered_stat_method_stratum_arm_and_missing_rule(self):
        d=copy.deepcopy(BASE); source_hash=hashlib.sha256((Path(__file__).resolve().parents[2]/'README.md').read_bytes()).hexdigest(); d['sources'][0]['sha256']=source_hash
        d['analysis_plan'].update(status='preregistered',source_id='s1',version='v1',locked_at='2026-01-01',lock_sha256=source_hash,methods=['mean'],missing_data_rule='exclude_unknown',strata=['pilot'],allowed_arms=['A'])
        d['statistics'][0].update(analysis_type='confirmatory',method='sum',missing_data_rule='zero_fill',stratum='rural',arm='B')
        errors='\n'.join(check(d,Path(__file__).resolve().parents[2]))
        self.assertIn('method was not preregistered',errors); self.assertIn('differs from preregistered missing-data rule',errors)
        self.assertIn('stratum was not preregistered',errors); self.assertIn('arm not allowed by plan',errors)
    def test_negative_duplicate_statistics_and_report_mapping(self):
        d=copy.deepcopy(BASE); d['statistics']=[{"name":"n","value":1},{"name":"n","value":2}]; d['report_numbers']={"n":3}
        errors="\n".join(check(d,Path(__file__).resolve().parents[2]))
        self.assertIn('duplicate statistic names',errors); self.assertIn('ambiguous',errors)
    def test_schema_declaration_and_runtime_keywords_match(self):
        schema=json.loads(SCHEMA_PATH.read_text(encoding='utf8'))
        self.assertEqual(schema_definition_errors(schema),[])
        broken=copy.deepcopy(schema); broken['properties']['metadata']['properties']['title']['format']='date-time'
        self.assertIn('unsupported schema keywords', '\n'.join(schema_definition_errors(broken)))
        self.assertEqual(schema_errors({},schema)[:1],['$: missing required field schema_version'])
    def test_positive_draft_and_boundary_zero_n(self):
        d=copy.deepcopy(BASE); d['analysis_plan'].update(status='draft',minimum_n=0); d['analysis_plan'].pop('source_id'); d['statistics'][0]['n']=0
        self.assertEqual(check(d,Path(__file__).resolve().parents[2]),[])
    def test_positive_report_number_matches(self):
        d={**BASE,"report_numbers":{"n":1}}
        self.assertEqual(check(d,Path(__file__).resolve().parents[2]),[])
    def test_negative_stage_acceptance_without_real_cases_reviewers_and_authority(self):
        d={**BASE,"stage_gate":{"claimed_stage":"M5-E","claimed_state":"accepted","real_case_count":1,"independent_reviewer_count":2,"authorization_source_ids":["missing"]}}
        errors='\n'.join(check(d,Path(__file__).resolve().parents[2]))
        self.assertIn('real candidate cases',errors); self.assertIn('distinct human reviewer',errors); self.assertIn('unknown authorization source',errors); self.assertIn('formal stage ruling',errors)
    def test_boundary_unstarted_stage_has_noticeable_state_not_acceptance_error(self):
        d={**BASE,"stage_gate":{"claimed_stage":"M5-E","claimed_state":"in_progress","real_case_count":0,"independent_reviewer_count":0}}
        self.assertEqual(check(d,Path(__file__).resolve().parents[2]),[])
    def test_positive_exact_statistic_replay(self):
        d=copy.deepcopy(BASE); d['metrics']=[{'case_id':'c1','metric':'H','state':'known','value':'2','evidence_ids':['e1']}]
        d['statistics']=[{'name':'h_mean','value':'2','n':1,'case_ids':['c1'],'analysis_type':'exploratory','method':'mean','metric':'H'}]
        self.assertEqual(check(d,Path(__file__).resolve().parents[2]),[])
    def test_negative_statistic_replay_mismatch(self):
        d=copy.deepcopy(BASE); d['metrics']=[{'case_id':'c1','metric':'H','state':'known','value':'2','evidence_ids':['e1']}]
        d['statistics']=[{'name':'h_mean','value':'3','n':1,'case_ids':['c1'],'analysis_type':'exploratory','method':'mean','metric':'H'}]
        self.assertIn('recomputed mean','\n'.join(check(d,Path(__file__).resolve().parents[2])))
    def test_positive_balanced_blind_four_arm_human_records(self):
        d=copy.deepcopy(BASE); d['cases'][0]['population']='candidate'
        d['experiment']['records']=[{'case_id':'c1','arm':arm,'population':'human_review','reviewer_id':'r1','blind':True,'assignment_order':i,'included_in_statistics':True} for i,arm in enumerate('ABCD',1)]
        self.assertEqual(check(d,Path(__file__).resolve().parents[2]),[])
    def test_negative_unbalanced_arm_denominator_and_duplicate_metric(self):
        d=copy.deepcopy(BASE); d['cases'][0]['population']='candidate'; d['experiment']['records']=[{'case_id':'c1','arm':'A','population':'human_review','reviewer_id':'r1','blind':True,'included_in_statistics':True}]
        d['metrics']=[{'case_id':'c1','metric':'H','state':'known','value':1},{'case_id':'c1','metric':'H','state':'known','value':2}]
        errors='\n'.join(check(d,Path(__file__).resolve().parents[2])); self.assertIn('denominators differ across arms',errors); self.assertIn('duplicate case/metric',errors)
    def test_negative_unknown_metric_cannot_carry_a_fabricated_value(self):
        d=copy.deepcopy(BASE); d['metrics']=[{'case_id':'c1','metric':'H','state':'unknown','value':0}]
        self.assertIn('must not carry a value','\n'.join(check(d,Path(__file__).resolve().parents[2])))
    def test_negative_document_and_citation_claim_reference(self):
        d=copy.deepcopy(BASE); d['evidence'][0]['claim_ids']=['unknown']; d['documents']=[{'id':'d','path':'no-file.md','kind':'report','claim_ids':['unknown'],'statistic_names':['absent']}]
        errors='\n'.join(check(d,Path(__file__).resolve().parents[2])); self.assertIn('unknown conclusion',errors); self.assertIn('missing/escaping document',errors); self.assertIn('unknown statistic',errors)
    def test_negative_plan_lock_must_match_immutable_source(self):
        d=copy.deepcopy(BASE); d['sources'][0]['sha256']='a'*64; d['analysis_plan'].update(status='preregistered',version='1',locked_at='2026-01-01',lock_sha256='b'*64)
        self.assertIn('lock hash differs','\n'.join(check(d,Path(__file__).resolve().parents[2])))

if __name__=='__main__': unittest.main()
