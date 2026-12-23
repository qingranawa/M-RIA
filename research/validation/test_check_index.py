import copy, hashlib, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from research.validation.check_index import check, schema_errors, schema_definition_errors, SCHEMA_PATH
import json

BASE={"schema_version":"1.0.0","study_id":"fixture","stage":"M5-P","status":"active",
"sources":[{"id":"s1","path":"README.md","kind":"legacy_document"}],
"evidence":[{"id":"e1","source_id":"s1","state":"not_obtained"}],
"cases":[{"id":"c1","admission":"included","calculation_eligible":True,"configuration_status":"ready","evidence_ids":["e1"]}],
"experiment":{"arms":["A","B","C","D"],"configuration_blocked":False,"records":[{"case_id":"c1","arm":"A","population":"constructed","calculation_state":"computed","included_in_statistics":False}]},
"analysis_plan":{"source_id":"s1","status":"exploratory","minimum_n":1,"allowed_arms":["A"]},
"statistics":[{"name":"n","value":1,"n":1,"analysis_type":"exploratory"}],
"conclusions":[{"id":"con1","text":"candidate statement","evidence_ids":["e1"],"experiment_case_ids":["c1"]}]}

class IndexTests(unittest.TestCase):
    root=Path(__file__).resolve().parents[2]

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
    def test_cli_resolves_index_references_from_repository_root(self):
        with tempfile.TemporaryDirectory() as t:
            folder=Path(t)/'research'/'indexes'; folder.mkdir(parents=True)
            source=folder/'sample.json'; source.write_text(json.dumps(BASE),encoding='utf-8')
            cli=self.root/'research/validation/check_index.py'
            call=subprocess.run([sys.executable,'-B',str(cli),str(source)],cwd=folder,capture_output=True)
            self.assertEqual(call.returncode,0,call.stdout+call.stderr)
            self.assertEqual(json.loads(call.stdout)['error_count'],0)

    def test_nonfinite_scores_and_arbitrary_json_values_are_rejected(self):
        for number in (float('nan'),float('inf'),float('-inf')):
            with self.subTest(number=number):
                d=copy.deepcopy(BASE)
                d['experiment']['records'][0]['scores']={'H':number}
                self.assertIn('non-finite','\n'.join(check(d,self.root)))
                d['experiment']['records'][0].pop('scores')
                d['extensions']={'org.example.numeric':{'value':[number]}}
                self.assertIn('non-finite','\n'.join(check(d,self.root)))
        d=copy.deepcopy(BASE); d['experiment']['records'][0]['scores']={'H':2.5}
        self.assertEqual(check(d,self.root),[])

    def test_cli_rejects_nonfinite_json_literals(self):
        with tempfile.TemporaryDirectory() as t:
            source=Path(t)/'index.json'
            source.write_text(json.dumps({**BASE,'extensions':{'org.example.test':float('nan')}}),encoding='utf-8')
            cli=self.root/'research/validation/check_index.py'
            call=subprocess.run([sys.executable,'-B',str(cli),str(source)],cwd=self.root,capture_output=True)
            self.assertEqual(call.returncode,2,call.stdout+call.stderr)
            self.assertIn(b'non-finite JSON number',call.stderr)

    def test_negative_duplicate_arm_case_and_score_out_of_range(self):
        d=copy.deepcopy(BASE); d['experiment']['records']=[{"case_id":"c1","arm":"A","population":"human_review","scores":{"H":4}},{"case_id":"c1","arm":"A","population":"human_review"}]
        errors="\n".join(check(d,Path(__file__).resolve().parents[2]))
        self.assertIn('duplicate case/arm',errors)
        d['experiment']['records'][0]['scores']['H']=4.1
        self.assertIn('above maximum 4','\n'.join(check(d,Path(__file__).resolve().parents[2])))
    def test_preregistered_source_must_be_a_real_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'plans').mkdir()
            (root/'plan.json').write_bytes(b'{}')
            digest=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest()
            d=copy.deepcopy(BASE); d['sources'][0].update(path='plan.json',sha256=digest)
            d['analysis_plan'].update(status='preregistered',version='1',locked_at='2026-01-01',
                                      lock_sha256=digest,methods=['registered-method'])
            self.assertEqual(check(d,root),[])
            d['sources'][0]['path']='plans'
            errors=check(d,root)
            self.assertTrue(any('sources[0].path' in err and 'not a repository-local file' in err
                                for err in errors),errors)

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
    def test_invalid_schema_declarations_report_nested_paths(self):
        cases = (
            ({'type': {}}, '.type'),
            ({'type': []}, '.type'),
            ({'type': ['string', 'string']}, '.type'),
            ({'type': None}, '.type'),
            ({'required': [[]], 'properties': {}}, '.required'),
            ({'items': False}, '.items'),
            ({'items': [{'type': 'string'}]}, '.items'),
            ({'anyOf': []}, '.anyOf'),
            ({'enum': []}, '.enum'),
            ({'uniqueItems': 'false'}, '.uniqueItems'),
            ({'minimum': float('inf')}, '.minimum'),
        )
        for declaration, location in cases:
            with self.subTest(declaration=declaration):
                schema = {'properties': {'nested': declaration}}
                errors = schema_definition_errors(schema)
                self.assertTrue(any(f'$schema.properties.nested{location}' in error
                                    for error in errors), errors)

    def test_schema_pattern_compilation_limits_report_nested_path(self):
        schema = {'properties': {'nested': {'pattern': 'fixture'}}}
        for error in (OverflowError('pattern limit'), RecursionError('pattern depth')):
            with self.subTest(error=type(error).__name__):
                with patch('research.validation.check_index.re.compile', side_effect=error):
                    errors = schema_definition_errors(schema)
                self.assertEqual(
                    errors, [f'$schema.properties.nested.pattern: invalid regular expression: {error}'])

    def test_check_rejects_schema_that_cannot_be_read_unambiguously(self):
        fixtures = (
            (b'{"type":"array","type":"object"}', 'duplicate JSON property'),
            (b'{"minimum":NaN}', 'non-finite JSON number'),
            (b'{"minimum":1e999}', 'finite number'),
            (bytes([255]), 'schema cannot load'),
        )
        with tempfile.TemporaryDirectory() as tmp:
            schema_path = Path(tmp) / 'schema.json'
            with patch('research.validation.check_index.SCHEMA_PATH', schema_path):
                for raw, expected in fixtures:
                    with self.subTest(raw=raw):
                        schema_path.write_bytes(raw)
                        self.assertIn(expected, '\n'.join(check(BASE, self.root)))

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
        d['experiment']['records']=[{'case_id':'c1','arm':arm,'population':'human_review','reviewer_id':'r1','blind':True,'assignment_order':i,'included_in_statistics':True,'calculation_state':'computed'} for i,arm in enumerate('ABCD',1)]
        self.assertEqual(check(d,Path(__file__).resolve().parents[2]),[])
    def _p01_arm_fixture(self):
        d=copy.deepcopy(BASE); d['cases'][0]['population']='candidate'
        lead={'population':'human_review','reviewer_id':'r1','blind':True}
        d['experiment']['records']=[
            {**lead,'case_id':'c1','arm':'A','calculation_state':'computed','included_in_statistics':True},
            *[{**lead,'case_id':'c1','arm':arm,'configuration_blocked':True,
               'calculation_state':'blocked','included_in_statistics':False} for arm in 'BCD']]
        d['statistics']=[{'name':'A eligible','value':1,'n':1,'arm':'A','case_ids':['c1']}]
        d['analysis_plan']['allowed_arms']=['A','B','C','D']
        return d

    def test_p01_exclusion_can_keep_valid_a_with_blocked_bcd(self):
        d=self._p01_arm_fixture()
        self.assertEqual(check(d,self.root),[])

    def test_p01_blocked_arm_cannot_enter_an_arm_denominator(self):
        d=self._p01_arm_fixture()
        d['statistics'][0].update(name='B eligible',arm='B')
        self.assertIn("no included experiment record for 'c1'/B",'\n'.join(check(d,self.root)))
        d['experiment']['records'][1]['included_in_statistics']=True
        errors='\n'.join(check(d,self.root))
        self.assertIn('configuration-blocked experiment/case cannot enter statistics',errors)
        self.assertIn('only computed records can enter statistics',errors)

    def test_p01_blocked_arms_cannot_claim_cases_with_omitted_or_empty_case_ids(self):
        for arm in 'BCD':
            for explicit_empty in (False,True):
                for replay in (False,True):
                    with self.subTest(arm=arm,explicit_empty=explicit_empty,replay=replay):
                        d=self._p01_arm_fixture()
                        d['metrics']=[{'case_id':'c1','metric':'H','state':'known','value':0}]
                        stat={'name':f'{arm} claimed n','value':1,'n':1,'arm':arm}
                        if explicit_empty: stat['case_ids']=[]
                        if replay: stat.update(method='count',metric='H')
                        d['statistics']=[stat]
                        errors='\n'.join(check(d,self.root))
                        self.assertIn('denominator differs from case_ids count' if explicit_empty
                                      else 'arm-scoped statistics require explicit case_ids',errors)

    def test_p01_empty_arms_replay_zero_without_counting_valid_a(self):
        d=self._p01_arm_fixture()
        d['analysis_plan']['minimum_n']=0
        d['metrics']=[{'case_id':'c1','metric':'H','state':'known','value':0}]
        for arm in 'BCD':
            with self.subTest(arm=arm):
                d['statistics']=[{'name':'A count','value':1,'n':1,'arm':'A',
                                  'case_ids':['c1'],'method':'count','metric':'H'},
                                 {'name':f'{arm} count','value':0,'n':0,'arm':arm,
                                  'case_ids':[],'method':'count','metric':'H'}]
                self.assertEqual(check(d,self.root),[])
                d['statistics'][1].pop('case_ids')
                self.assertIn('arm-scoped statistics require explicit case_ids','\n'.join(check(d,self.root)))
                d['statistics'][1]['case_ids']=[]
                d['statistics'][1].pop('n')
                self.assertIn('denominator differs from case_ids count','\n'.join(check(d,self.root)))

    def test_unscoped_legacy_replay_distinguishes_omitted_and_empty_case_ids(self):
        d=copy.deepcopy(BASE)
        d['analysis_plan']['minimum_n']=0
        d['metrics']=[{'case_id':'c1','metric':'H','state':'known','value':0}]
        d['statistics']=[{'name':'all eligible','value':1,'n':1,'method':'count','metric':'H'}]
        self.assertEqual(check(d,self.root),[])
        d['statistics'][0].update(value=0,n=0,case_ids=[])
        self.assertEqual(check(d,self.root),[])

    def test_negative_arm_denominator_and_duplicate_metric(self):
        d=self._p01_arm_fixture(); d['statistics'][0]['n']=2
        d['metrics']=[{'case_id':'c1','metric':'H','state':'known','value':1},{'case_id':'c1','metric':'H','state':'known','value':2}]
        errors='\n'.join(check(d,self.root))
        self.assertIn('denominator differs from case_ids count',errors)
        self.assertIn('duplicate case/metric',errors)
    def test_negative_unknown_metric_cannot_carry_a_fabricated_value(self):
        d=copy.deepcopy(BASE); d['metrics']=[{'case_id':'c1','metric':'H','state':'unknown','value':0}]
        self.assertIn('must not carry a value','\n'.join(check(d,Path(__file__).resolve().parents[2])))
    def test_negative_document_and_citation_claim_reference(self):
        d=copy.deepcopy(BASE); d['evidence'][0]['claim_ids']=['unknown']; d['documents']=[{'id':'d','path':'no-file.md','kind':'report','claim_ids':['unknown'],'statistic_names':['absent']}]
        errors='\n'.join(check(d,Path(__file__).resolve().parents[2])); self.assertIn('unknown conclusion',errors); self.assertIn('missing/escaping document',errors); self.assertIn('unknown statistic',errors)
    def test_negative_plan_lock_must_match_immutable_source(self):
        d=copy.deepcopy(BASE); d['sources'][0]['sha256']='a'*64; d['analysis_plan'].update(status='preregistered',version='1',locked_at='2026-01-01',lock_sha256='b'*64)
        self.assertIn('lock hash differs','\n'.join(check(d,Path(__file__).resolve().parents[2])))

    def test_negative_pending_case_cannot_compute_even_without_counting(self):
        d=copy.deepcopy(BASE)
        d['cases'][0].update(admission='pending',calculation_eligible=False,configuration_status='unknown')
        d['experiment']['records'][0].update(calculation_state='computed',included_in_statistics=False)
        self.assertIn('ineligible case cannot compute','\n'.join(check(d,self.root)))

    def test_negative_confirmatory_statistic_without_plan(self):
        for plan in (None,{}):
            with self.subTest(plan=plan):
                d=copy.deepcopy(BASE)
                d.pop('analysis_plan')
                if plan is not None: d['analysis_plan']=plan
                d['statistics'][0].update(analysis_type='confirmatory',method='registered-method')
                self.assertIn('confirmatory analysis requires preregistered plan','\n'.join(check(d,self.root)))

    def test_negative_approved_ruling_with_unknown_authorization(self):
        d=copy.deepcopy(BASE)
        d['results']=[{'id':'r','type':'formal_ruling','state':'approved','authorization_source_id':'unlisted'}]
        self.assertIn('unknown authorization source','\n'.join(check(d,self.root)))

    def test_negative_explicit_experiment_result_reference_cannot_dangle(self):
        d=copy.deepcopy(BASE)
        d['experiment']['records'][0]['result_id']='unlisted'
        self.assertIn('unknown result','\n'.join(check(d,self.root)))

    def test_negative_ruling_case_reference_cannot_dangle(self):
        d=copy.deepcopy(BASE)
        d['results']=[{'id':'r','type':'formal_ruling','state':'approved','authorization_source_id':'s1','case_ids':['unlisted']}]
        self.assertIn('unknown case','\n'.join(check(d,self.root)))

    def test_negative_blocked_or_uncomputed_case_cannot_support_conclusion(self):
        for state in ('blocked','not_run','unknown',None):
            with self.subTest(state=state):
                d=copy.deepcopy(BASE)
                record=d['experiment']['records'][0]
                record.pop('calculation_state')
                if state is not None: record['calculation_state']=state
                self.assertIn('no usable computed experiment record','\n'.join(check(d,self.root)))

    def _m5e_fixture(self,file_hash):
        d=copy.deepcopy(BASE)
        d['sources'].append({'id':'auth','path':'authority.txt','kind':'legacy_document','sha256':file_hash})
        d['cases'][0]['population']='candidate'
        human_rows=[
            {'case_id':'c1','arm':arm,'population':'human_review','reviewer_id':f'm{i}','blind':True,
             'assigned_role':'model','independence_group':'model-panel','calculation_state':'computed','included_in_statistics':True,'scores':{'fixture-indicator':2}}
            for i in range(3) for arm in 'ABCD'
        ]
        human_rows.extend(
            {'case_id':'c1','arm':'A','population':'human_review','reviewer_id':f'b{i}','blind':True,
             'assigned_role':'reference','independence_group':'reference-panel'}
            for i in range(3)
        )
        d['experiment']['records']=human_rows
        d['results']=[{'id':'formal','type':'formal_ruling','state':'approved','authorization_source_id':'auth','case_ids':['c1']}]
        d['stage_gate']={'claimed_stage':'M5-E','claimed_state':'accepted','real_case_count':1,
                         'independent_reviewer_count':6,'authorization_source_ids':['auth']}
        return d

    def _synthetic_m5e(self,tmp):
        root=Path(tmp)
        (root/'README.md').write_text('synthetic source only',encoding='utf8')
        (root/'authority.txt').write_text('synthetic authorization record, not a real approval',encoding='utf8')
        return root,self._m5e_fixture(hashlib.sha256((root/'authority.txt').read_bytes()).hexdigest())

    def test_positive_m5e_machine_structure_with_same_case_and_two_disjoint_panels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,d=self._synthetic_m5e(tmp)
            self.assertEqual(check(d,root),[])

    def test_m5e_model_arms_require_an_actual_score_and_accept_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,d=self._synthetic_m5e(tmp)
            model_records=[row for row in d['experiment']['records'] if row['assigned_role']=='model']
            for row in model_records: row['scores']={'unknown':None}
            self.assertIn('each model reviewer needs completed A and B scores','\n'.join(check(d,root)))
            for row in model_records: row['scores']={'unknown':None,'zero':0}
            self.assertEqual(check(d,root),[])
            next(row for row in model_records if row['arm']=='B')['scores']={'unknown':None}
            self.assertIn('each model reviewer needs completed A and B scores','\n'.join(check(d,root)))

    def test_negative_m5e_cannot_mix_unreviewed_candidate_with_human_rows_on_other_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,d=self._synthetic_m5e(tmp)
            d['cases'].append({**d['cases'][0],'id':'constructed-case','population':'constructed'})
            for record in d['experiment']['records']: record['case_id']='constructed-case'
            d['conclusions'][0]['experiment_case_ids']=['constructed-case']
            self.assertIn('same eligible case','\n'.join(check(d,root)))

    def test_negative_m5e_requires_two_disjoint_model_and_reference_panels(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,d=self._synthetic_m5e(tmp)
            reference=[r for r in d['experiment']['records'] if r['assigned_role']=='reference']
            reference[0].update(reviewer_id='m0',arm='B')
            model_overlap=next(r for r in d['experiment']['records'] if r['reviewer_id']=='m0' and r['arm']=='B')
            d['experiment']['records'].remove(model_overlap)
            self.assertIn('overlapping reviewer IDs','\n'.join(check(d,root)))
            root,d=self._synthetic_m5e(tmp)
            reference=[r for r in d['experiment']['records'] if r['assigned_role']=='reference']
            d['experiment']['records'].remove(reference[0])
            d['stage_gate']['independent_reviewer_count']=5
            self.assertIn('two disjoint panels of at least three','\n'.join(check(d,root)))

    def test_negative_m5e_requires_ruling_for_same_case_and_bound_authorization(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,d=self._synthetic_m5e(tmp)
            d['cases'].append({**d['cases'][0],'id':'other-candidate'})
            d['results'][0]['case_ids']=['other-candidate']
            self.assertIn('approved ruling covering the same eligible case','\n'.join(check(d,root)))
            root,d=self._synthetic_m5e(tmp)
            d['stage_gate']['authorization_source_ids']=['s1']
            self.assertIn('approved ruling covering the same eligible case','\n'.join(check(d,root)))

    def test_negative_m5e_requires_documented_authorization_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,d=self._synthetic_m5e(tmp)
            d['sources'][1].pop('sha256')
            self.assertIn('authorization record needs a local file and SHA-256','\n'.join(check(d,root)))

    def test_negative_confirmatory_plan_without_source_content_hash(self):
        d=copy.deepcopy(BASE)
        d['analysis_plan'].update(status='preregistered',version='v1',locked_at='2026-01-01',lock_sha256='a'*64,methods=['registered-method'])
        d['statistics'][0].update(analysis_type='confirmatory',method='registered-method')
        self.assertIn('preregistration source needs a SHA-256','\n'.join(check(d,self.root)))

    def test_negative_uncomputed_or_constructed_case_cannot_count_as_human_review(self):
        d=copy.deepcopy(BASE)
        d['cases'][0]['population']='constructed'
        d['experiment']['records'][0].update(population='human_review',reviewer_id='reviewer',blind=True,calculation_state='not_run',included_in_statistics=True)
        errors='\n'.join(check(d,self.root))
        self.assertIn('human statistics require an eligible candidate case',errors)
        self.assertIn('only computed records can enter statistics',errors)

    def test_negative_m5e_cannot_count_reviewers_from_a_case_not_covered_by_ruling(self):
        with tempfile.TemporaryDirectory() as tmp:
            root,d=self._synthetic_m5e(tmp)
            d['cases'].append({**d['cases'][0],'id':'unruled-case'})
            d['experiment']['records'].extend(
                {**r,'case_id':'unruled-case','reviewer_id':'unruled-'+r['reviewer_id']}
                for r in list(d['experiment']['records'])
            )
            d['stage_gate']['independent_reviewer_count']=12
            self.assertIn('distinct human reviewer records on approved cases','\n'.join(check(d,root)))

    def test_negative_blocked_research_result_cannot_substitute_for_conclusion_support(self):
        d=copy.deepcopy(BASE)
        d['results']=[{'id':'r','type':'research','state':'blocked','case_ids':['c1']}]
        d['conclusions'][0].pop('experiment_case_ids')
        d['conclusions'][0]['result_ids']=['r']
        self.assertIn('uncomputed research result cannot support a conclusion','\n'.join(check(d,self.root)))

    def test_negative_rejected_ruling_is_not_a_conclusion_support_record(self):
        d=copy.deepcopy(BASE)
        d['results']=[{'id':'r','type':'formal_ruling','state':'rejected','case_ids':['c1']}]
        d['conclusions'][0].pop('experiment_case_ids')
        d['conclusions'][0]['result_ids']=['r']
        self.assertIn('formal ruling must be approved to support a conclusion','\n'.join(check(d,self.root)))
        d.pop('conclusions')
        self.assertEqual(check(d,self.root),[])

    def test_negative_empty_computed_result_is_not_a_conclusion_support_record(self):
        for result in (
            {'id':'r','type':'research','state':'computed'},
            {'id':'r','type':'research','state':'computed','statistic_names':['n']},
        ):
            with self.subTest(result=result):
                d=copy.deepcopy(BASE)
                d['results']=[result]
                d['conclusions'][0].pop('experiment_case_ids')
                d['conclusions'][0]['result_ids']=['r']
                self.assertIn('computed research result needs traceable usable case support','\n'.join(check(d,self.root)))

    def test_result_must_support_declared_cases_but_can_summarize_multiple_cases(self):
        d=copy.deepcopy(BASE)
        d['cases'].append({**d['cases'][0],'id':'c2'})
        d['experiment']['records'].append({**d['experiment']['records'][0],'case_id':'c2'})
        d['results']=[{'id':'r','type':'research','state':'computed','case_ids':['c2']}]
        d['conclusions'][0]['result_ids']=['r']
        self.assertIn('result cases lie outside the conclusion case scope','\n'.join(check(d,self.root)))
        d['results'][0]['case_ids']=['c1','c2']
        d['conclusions'][0]['experiment_case_ids']=['c1','c2']
        self.assertEqual(check(d,self.root),[])

    def test_positive_result_can_use_a_linked_computation_or_an_explicit_statistical_denominator(self):
        for via_statistic in (False,True):
            with self.subTest(via_statistic=via_statistic):
                d=copy.deepcopy(BASE)
                d['results']=[{'id':'r','type':'research','state':'computed'}]
                d['conclusions'][0]['result_ids']=['r']
                if via_statistic:
                    d['results'][0]['statistic_names']=['n']
                    d['statistics'][0]['case_ids']=['c1']
                else:
                    d['experiment']['records'][0]['result_id']='r'
                self.assertEqual(check(d,self.root),[])

    def test_negative_m5e_model_reviewers_cannot_split_the_ab_pair_or_submit_placeholders(self):
        for mode in ('split','placeholder'):
            with tempfile.TemporaryDirectory() as tmp,self.subTest(mode=mode):
                root,d=self._synthetic_m5e(tmp)
                if mode=='split':
                    allowed={('m0','A'),('m1','B'),('m2','C'),('m2','D')}
                    d['experiment']['records']=[
                        r for r in d['experiment']['records']
                        if r['assigned_role']=='reference' or (r['reviewer_id'],r['arm']) in allowed
                    ]
                else:
                    r=next(r for r in d['experiment']['records'] if r['reviewer_id']=='m0' and r['arm']=='B')
                    r['scores']={}
                self.assertIn('each model reviewer needs completed A and B scores','\n'.join(check(d,root)))

if __name__=='__main__': unittest.main()
