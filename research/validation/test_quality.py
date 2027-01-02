import copy, hashlib, json, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from research.validation.quality import matrix_errors, coverage_errors, acceptance_report, changed_markdown, migration_register_errors, parameter_integrity_errors, docs_report, run

ROOT=Path(__file__).resolve().parents[2]


def _windows_pid_alive(pid):
    # On Windows os.kill(pid, 0) terminates the process, so query it read-only.
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED: the process exists
    try:
        exit_code = wintypes.DWORD()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
        return bool(ok and exit_code.value == 259)  # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


def _descendant_alive(pid):
    import os
    if os.name == 'nt':
        return _windows_pid_alive(pid)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # Signal 0 also succeeds for zombies; a terminated but unreaped descendant
    # (common when PID 1 does not reap orphans) is not alive.
    state = None
    try:
        stat = Path(f'/proc/{pid}/stat').read_text(encoding='utf-8', errors='replace')
    except FileNotFoundError:
        if Path('/proc/self').is_dir():
            return False  # /proc exists, so the process is gone
    except OSError:
        pass
    else:
        # The command name in parentheses may itself contain ')' or spaces.
        fields = stat[stat.rfind(')') + 1:].split()
        state = fields[0] if fields else None
    if state is None:
        import subprocess
        try:
            listed = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)],
                                    capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            return True
        state = listed.stdout.strip()[:1]
        if not state:
            return False
    return state not in ('Z', 'X', 'x')


class QualityMatrixTests(unittest.TestCase):
    def test_positive_all_20_check_rows_have_real_files_and_scope(self): self.assertEqual(matrix_errors(root=ROOT),[])
    def test_negative_missing_check_and_file_are_rejected(self):
        data=json.loads((ROOT/'engineering/ci/acceptance-matrix.json').read_text(encoding='utf8'))
        data['checks'].pop(); self.assertIn('each RCI/DCI identifier', '\n'.join(matrix_errors(data,ROOT)))
        data=json.loads((ROOT/'engineering/ci/acceptance-matrix.json').read_text(encoding='utf8')); data['checks'][0]['tests']=['missing-test.py']
        self.assertIn('missing tests file', '\n'.join(matrix_errors(data,ROOT)))
        data=json.loads((ROOT/'engineering/ci/acceptance-matrix.json').read_text(encoding='utf8')); data['checks'][0]['id']=['RCI-01']
        self.assertIn('identifiers must be strings','\n'.join(matrix_errors(data,ROOT)))
    def test_boundary_matrix_empty_is_not_reported_as_complete(self):
        self.assertTrue(matrix_errors({'version':'1','checks':[]},ROOT))
        self.assertIn('must be an object',matrix_errors([] ,ROOT)[0])
        self.assertIn('must be an object','\n'.join(matrix_errors({'version':'1','checks':[None]},ROOT)))
    def test_positive_specification_clauses_map_to_real_code_and_tests(self):
        data=json.loads((ROOT/'research/validation/spec-coverage-v1.json').read_text(encoding='utf8'))
        self.assertEqual(coverage_errors(data,ROOT),[])
    def test_negative_missing_specification_clause_is_reported(self):
        data=json.loads((ROOT/'research/validation/spec-coverage-v1.json').read_text(encoding='utf8'))
        data['rules'][0]['clauses']=['research/IRRM/proposals/RP-001/Rev.3/M-RIA-RP-001_Rev.3_G1_review.md::### Missing clause']
        self.assertIn('clause not found','\n'.join(coverage_errors(data,ROOT)))
    def test_boundary_empty_specification_map_is_not_complete(self):
        self.assertTrue(coverage_errors({'rules':[]},ROOT))
        self.assertIn('must be an object',coverage_errors(None,ROOT)[0])
        self.assertIn('must be an object','\n'.join(coverage_errors({'rules':[None]},ROOT)))
    def test_positive_acceptance_report_keeps_all_20_and_marks_other_gate_unrun(self):
        matrix=json.loads((ROOT/'engineering/ci/acceptance-matrix.json').read_text(encoding='utf8'))
        report=acceptance_report(matrix,[{'id':'RCI-01','status':'PASS','detail':'anchor ok'}],'research')
        self.assertEqual(len(report['checks']),20)
        self.assertEqual(report['checks'][0]['latest_verification']['status'],'PASS')
        self.assertEqual(report['checks'][10]['latest_verification']['status'],'NOT_RUN_IN_THIS_WORKFLOW')
    def test_negative_acceptance_report_preserves_error_detail(self):
        matrix=json.loads((ROOT/'engineering/ci/acceptance-matrix.json').read_text(encoding='utf8'))
        report=acceptance_report(matrix,[{'id':'DCI-03','status':'ERROR','errors':['missing section anchor']}],'docs')
        row=next(x for x in report['checks'] if x['id']=='DCI-03')
        self.assertEqual(row['latest_verification']['errors'],['missing section anchor'])
    def test_boundary_acceptance_report_with_no_checks_is_explicitly_unrun(self):
        report=acceptance_report({'version':'1','checks':[]},[],'research')
        self.assertEqual(report['checks'],[])
    def test_positive_changed_markdown_includes_base_worktree_and_untracked_files(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for name in ('base.md','unstaged.md','staged.md','new.md','ignore.txt'): (root/name).write_text('# x\n')
            runs=[SimpleNamespace(returncode=0,stdout='base.md\0',stderr=''),SimpleNamespace(returncode=0,stdout='unstaged.md\0',stderr=''),SimpleNamespace(returncode=0,stdout='staged.md\0',stderr=''),SimpleNamespace(returncode=0,stdout='new.md\0ignore.txt\0',stderr='')]
            with patch('research.validation.quality.ROOT',root),patch('research.validation.quality.run',side_effect=runs): files,errors=changed_markdown('base')
            self.assertEqual(errors,[]); self.assertEqual({p.name for p in files},{'base.md','unstaged.md','staged.md','new.md'})
    def test_negative_changed_markdown_reports_base_ref_failure(self):
        with patch('research.validation.quality.run',return_value=SimpleNamespace(returncode=1,stdout='',stderr='missing ref')):
            files,errors=changed_markdown('base')
        self.assertEqual(files,[]); self.assertIn('missing ref',errors[0])
    def test_positive_migration_register_declares_compatible_scope_and_actions(self):
        self.assertEqual(migration_register_errors(ROOT),[])
    def test_negative_migration_register_missing_source_is_reported(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); folder=root/'research/indexes'; folder.mkdir(parents=True); (root/'research/validation').mkdir(parents=True); (root/'research/validation/adapters.py').write_text('# adapter')
            data={'format':'mria-research-migration-register/1.0.0','entries':[{'id':'legacy','status':'adapter_only','source_paths':['missing.csv'],'compatibility':'source kept','next_action':'review later'}]}
            (folder/'migration-register.json').write_text(json.dumps(data))
            self.assertIn('source path does not exist','\n'.join(migration_register_errors(root)))
    def test_boundary_empty_migration_register_is_not_accepted(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); folder=root/'research/indexes'; folder.mkdir(parents=True)
            (folder/'migration-register.json').write_text(json.dumps({'format':'mria-research-migration-register/1.0.0','entries':[]}))
            self.assertIn('unique IDs','\n'.join(migration_register_errors(root)))
            (folder/'migration-register.json').write_text(json.dumps({'format':'mria-research-migration-register/1.0.0','entries':[None]}))
            self.assertIn('must be an object','\n'.join(migration_register_errors(root)))
    def test_parameter_integrity_positive_negative_and_boundary(self):
        good='W7 = dict(zip(GROUPS, (25, 15, 20, 10, 10, 15, 5)))'
        self.assertEqual(parameter_integrity_errors(good,'70 分线',True),[])
        self.assertIn('changed','\n'.join(parameter_integrity_errors('W7 = dict(zip(GROUPS, (25, 15, 20, 10, 10, 15, 6)))','70 分线',True)))
        errors='\n'.join(parameter_integrity_errors('', '', False))
        self.assertIn('missing',errors); self.assertIn('threshold marker',errors); self.assertIn('baseline integrity',errors)

class DocumentationOwnershipTests(unittest.TestCase):
    def documentation_report(self, changes, documents, indexes, document_checksums=None):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)/'repository'; index_dir=root/'research/indexes'; index_dir.mkdir(parents=True)
            document_checksums = document_checksums or {}
            for rel,text in documents.items():
                (root/rel).write_bytes(text.encode('utf8'))
            for study,rel,evidence in indexes:
                data={'schema_version':'1.0.0','study_id':study,'stage':'M5-P','status':'active',
                      'sources':[{'id':'s','path':'source.md','kind':'legacy_document'}],
                      'evidence':[{'id':eid,'source_id':'s','state':state,**(
                          {'locator':'p1','sha256':'a'*64} if state=='available' else {})}
                          for eid,state in evidence],
                      'documents':([{'id':'doc','path':rel,'kind':'other','required_sections':['限定范围'],
                                     **({'sha256':document_checksums[rel]} if rel in document_checksums else {})}]
                                   if rel else [])}
                (index_dir/f'{study}.json').write_text(json.dumps(data),encoding='utf8')
            target='source.md'; (root/target).write_text('# 合成来源\n',encoding='utf8')
            with patch('research.validation.quality.ROOT',root),patch(
                'research.validation.quality.changed_markdown',return_value=([root/rel for rel in changes],[])):
                report=docs_report(Path(t)/'output')
            return {row['id']:row for row in report['checks']}

    def test_dci04_validates_each_report_against_its_own_index_only(self):
        findings=self.documentation_report(['a.md','b.md'],{
            'a.md':'# 限定范围\n[@EVIDENCE:shared]\n',
            'b.md':'# 限定范围\n[@EVIDENCE:b-only]\n'},[
                ('study-a','a.md',[('shared','available')]),
                ('study-b','b.md',[('shared','not_obtained'),('b-only','available')])])
        self.assertEqual(findings['DCI-04']['status'],'PASS',findings['DCI-04']['errors'])

    def test_dci04_rejects_evidence_from_another_index(self):
        findings=self.documentation_report(['a.md'],{
            'a.md':'# 限定范围\n[@EVIDENCE:b-only]\n',
            'b.md':'# 限定范围\n'},[
                ('study-a','a.md',[('a-only','available')]),
                ('study-b','b.md',[('b-only','available')])])
        self.assertEqual(findings['DCI-04']['status'],'ERROR')
        self.assertEqual(len(findings['DCI-04']['errors']),1)
        self.assertIn('unknown evidence id b-only',findings['DCI-04']['errors'][0])

    def test_dci04_rejects_unowned_citation_without_an_index(self):
        findings=self.documentation_report(['a.md'],{'a.md':'[@EVIDENCE:unknown]\n'},[])
        self.assertEqual(findings['DCI-04']['status'],'ERROR')
        self.assertIn('no indexed document record',' '.join(findings['DCI-04']['errors']))

    def test_dci04_rejects_ambiguous_document_ownership(self):
        findings=self.documentation_report(['a.md'],{'a.md':'# 限定范围\n[@EVIDENCE:shared]\n'},[
            ('study-a','a.md',[('shared','available')]),
            ('study-b','a.md',[('shared','available')])])
        self.assertEqual(findings['DCI-04']['status'],'ERROR')
        self.assertIn('ambiguous',' '.join(findings['DCI-04']['errors']))

    def test_dci04_ignores_code_examples_not_citations(self):
        findings=self.documentation_report(['a.md'],{'a.md':
            '`[@EVIDENCE:inline]`\n\n```text\n[@EVIDENCE:fenced]\n```\n'},[])
        self.assertEqual(findings['DCI-04']['status'],'NOTICE')

    def test_dci08_accepts_matching_ascii_hex_in_either_case(self):
        document='# 限定范围\n'
        digest=hashlib.sha256(document.encode('utf8')).hexdigest()
        for checksum in (digest,digest.upper(),digest[:32].upper()+digest[32:]):
            with self.subTest(checksum=checksum):
                gate=self.documentation_report(['a.md'],{'a.md':document},[
                    ('study-a','a.md',[])],{'a.md':checksum})['DCI-08']
                self.assertEqual(gate['status'],'PASS',gate['errors'])

    def test_dci08_rejects_mismatched_or_malformed_document_digest(self):
        document='# 限定范围\n'
        digest=hashlib.sha256(document.encode('utf8')).hexdigest()
        wrong=digest[:-1] + ('0' if digest[-1]!='0' else '1')
        for label,checksum,expected in (
            ('mismatch',wrong.upper(),'SHA-256 mismatch'),
            ('non-hex','g'+digest[1:],'expected 64 hexadecimal'),
            ('trailing newline',digest+'\n','expected 64 hexadecimal'),
            ('non-string',123,'expected 64 hexadecimal'),
            ('empty','','expected 64 hexadecimal'),
            ('explicit null',None,'expected 64 hexadecimal'),
        ):
            with self.subTest(label=label):
                gate=self.documentation_report(['a.md'],{'a.md':document},[
                    ('study-a','a.md',[])],{'a.md':checksum})['DCI-08']
                self.assertEqual(gate['status'],'ERROR',gate['errors'])
                self.assertIn(expected,'\n'.join(gate['errors']))

    def test_dci08_explicit_required_section_must_be_a_heading(self):
        findings=self.documentation_report(['a.md'],{'a.md':'# 其他\n文中提及限定范围。\n'},[
            ('study-a','a.md',[])])
        self.assertEqual(findings['DCI-08']['status'],'ERROR')
        self.assertEqual(findings['DCI-08']['errors'],["research/indexes/study-a.json -> a.md: missing required section '限定范围'"])


import re
import subprocess
from urllib.parse import unquote, urlsplit


class HistoricalReadingPairTests(unittest.TestCase):
    originals = (
        'research/IRRM/stages/M5/M5-Round2/README.md',
        'research/JIRRM/reviews/technical/JR01独立理论复核与限定范围验收建议.md',
    )
    editions = (
        'research/IRRM/stages/M5/M5-Round2/report-release-reading.md',
        'research/JIRRM/reviews/technical/JR01独立理论复核-发布阅读版.md',
    )

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / 'output'
        self.root = Path(temp.name) / 'repository'
        self.root.mkdir()
        # Use the repository's real Git objects and anchor; mutations stay in the temp worktree.
        gitdir = subprocess.check_output(['git', 'rev-parse', '--absolute-git-dir'], cwd=ROOT, text=True).strip()
        self.gitdir = Path(gitdir)
        (self.root / '.git').write_text(f'gitdir: {gitdir}\n', encoding='utf8')
        for rel in self.originals + self.editions:
            dest = self.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((ROOT / rel).read_bytes())
        # The two moved JR01 originals retain their historical relative links.
        # Copy the pinned map and registry; the isolated fixture uses the real
        # Git object store for historical target verification, never fabricated files.
        for rel in ('governance/frozen-assets-stage3.json', 'engineering/baseline_registry.json'):
            dest = self.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((ROOT / rel).read_bytes())
        # Bring in only the existing relative-link targets from these four documents.
        # The real link validator then runs against the isolated filesystem, unmocked.
        for rel in self.originals + self.editions:
            source = ROOT / rel
            for match in re.finditer(r'\]\(([^)]+)\)', source.read_text(encoding='utf8')):
                parsed = urlsplit(match[1].split()[0].strip('<>'))
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                original = (source.parent / unquote(parsed.path)).resolve()
                if not original.is_relative_to(ROOT.resolve()) or not original.exists():
                    continue
                dest = self.root / original.relative_to(ROOT.resolve())
                if original.is_dir():
                    dest.mkdir(parents=True, exist_ok=True)
                elif not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(original.read_bytes())
        (self.root / 'research/indexes').mkdir(parents=True, exist_ok=True)
        (self.root / 'research/indexes/migration-register.json').write_bytes(
            (ROOT / 'research/indexes/migration-register.json').read_bytes())
        # This unit fixture deliberately contains no full research checkout/migration roots.
        migration = patch('research.validation.quality.migration_register_errors', return_value=[])
        migration.start()
        self.addCleanup(migration.stop)

    def report(self, paths=None):
        chosen = self.originals + self.editions if paths is None else paths
        with patch('research.validation.quality.ROOT', self.root), patch(
                'research.validation.quality.changed_markdown',
                return_value=([self.root / rel for rel in chosen if (self.root / rel).exists()], [])):
            return docs_report(self.out)

    @staticmethod
    def errors(report, check):
        return next(item['errors'] for item in report['checks'] if item['id'] == check)

    def replace(self, rel, old, new):
        path = self.root / rel
        text = path.read_text(encoding='utf8')
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1), encoding='utf8', newline='\n')

    def test_exact_two_pairs_give_auditable_coverage_without_original_false_failures(self):
        report = self.report()
        self.assertFalse(self.errors(report, 'DCI-01'), report)
        self.assertFalse(self.errors(report, 'DCI-08'), report)
        self.assertFalse(self.errors(report, 'DCI-05'), report)
        pairs = report['historical_reading_editions']
        self.assertEqual({entry['source'] for entry in pairs}, set(self.originals))
        self.assertEqual({entry['reading_edition'] for entry in pairs}, set(self.editions))
        self.assertEqual(sorted(len(entry['verified_legacy_diagnostics']) for entry in pairs), [2, 3])

    def test_original_changed_outside_diff_fails_anchored_digest(self):
        path = self.root / self.originals[0]
        path.write_bytes(path.read_bytes() + b'\n')
        error = self.errors(self.report(paths=('README.md',)), 'DCI-08')
        self.assertIn('SHA-256', '\n'.join(error))

    def test_existing_pair_without_the_anchored_ancestor_fails(self):
        (self.root / '.git').unlink()
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        # The historical object really exists here, but is not a parent of this branch.
        alternates = self.root / '.git/objects/info/alternates'
        alternates.write_text((self.gitdir / 'objects').as_posix() + '\n', encoding='utf8')
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '--allow-empty', '--no-gpg-sign', '-qm', 'fixture'], cwd=self.root, check=True)
        error = self.errors(self.report(), 'DCI-08')
        self.assertIn('ancestor', '\n'.join(error))

    def test_missing_reading_edition_fails_outside_changed_markdown(self):
        (self.root / self.editions[0]).unlink()
        error = self.errors(self.report(paths=()), 'DCI-08')
        self.assertIn('missing reading edition', '\n'.join(error))

    def test_duplicate_pair_declaration_fails(self):
        duplicate = self.root / 'alternate.md'
        duplicate.write_bytes((self.root / self.editions[0]).read_bytes())
        error = self.errors(self.report(), 'DCI-08')
        self.assertIn('one canonical declaration', '\n'.join(error))

    def test_unknown_declaration_cannot_create_a_new_exception(self):
        extra = self.root / 'alternate.md'
        extra.write_text('<!-- mria-historical-reading: unauthorized -->\n', encoding='utf8')
        error = self.errors(self.report(), 'DCI-08')
        self.assertIn('unknown historical reading declaration', '\n'.join(error))

    def test_round2_reading_edition_cannot_link_a_different_report(self):
        self.replace(self.editions[0], '](README.md)', '](Round2.1/README.md)')
        error = self.errors(self.report(), 'DCI-08')
        self.assertIn('link its exact original', '\n'.join(error))

    def test_original_links_still_run_outside_diff_even_with_a_valid_reading_edition(self):
        target = self.root / 'research/IRRM/stages/M5/M5-Round2/研究方案及统计计划.md'
        target.unlink()
        report = self.report(paths=())
        errors = self.errors(report, 'DCI-05')
        self.assertIn(self.originals[0] + ':', '\n'.join(errors))
        self.assertIn('研究方案及统计计划.md', '\n'.join(errors))

    def test_removing_both_files_cannot_hide_the_pair_on_a_descendant(self):
        for rel in self.originals + self.editions:
            (self.root / rel).unlink()
        report = self.report(paths=())
        errors = '\n'.join(self.errors(report, 'DCI-08'))
        self.assertIn('missing reading edition', errors)
        for rel in self.originals:
            self.assertIn(rel, errors)

    def test_round2_required_section_is_not_satisfied_by_a_token_or_empty_heading(self):
        self.replace(self.editions[0], '## 方法', '【方法】')
        error = self.errors(self.report(), 'DCI-08')
        self.assertIn('missing required section marker 方法', '\n'.join(error))

    def test_jr01_reading_must_retain_every_line_outside_the_exact_pipe_layout(self):
        self.replace(self.editions[1], '集合增大本身不蕴含分数提高', '集合增大表示分数提高')
        error = self.errors(self.report(), 'DCI-08')
        self.assertIn('canonical original body', '\n'.join(error))

    def test_jr01_other_lint_failures_in_reading_copy_still_block(self):
        self.replace(self.editions[1], '## 方法与复核索引', '## 方法与复核索引  ')
        error = self.errors(self.report(), 'DCI-01')
        self.assertIn('trailing whitespace', '\n'.join(error))

    def test_ordinary_documents_retain_the_original_format_and_section_checks(self):
        plain = 'modules/unrelated/research/README.md'
        path = self.root / plain
        path.parent.mkdir(parents=True)
        path.write_text('# 普通报告\n\n| 左 | 右 |\n|---|---|\n| 三 | 四 | 五 |\n', encoding='utf8')
        report = self.report(paths=(plain,))
        self.assertIn(plain, '\n'.join(self.errors(report, 'DCI-01')))
        self.assertIn('missing required section marker', '\n'.join(self.errors(report, 'DCI-08')))

    def test_quality_run_completes_short_command(self):
        result = run([sys.executable, '-c', 'print("quality-ok")'], timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertIn('quality-ok', result.stdout)

    def test_quality_run_timeout_returns_error_without_hanging(self):
        result = run([sys.executable, '-c', 'import time,sys; sys.stdout.write("partial"); sys.stdout.flush(); time.sleep(5)'], timeout=0.3)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('TIMEOUT', (result.stderr or '') + (result.stdout or ''))
        self.assertIn('partial', result.stdout or '')

    def test_quality_run_reaps_descendant_holding_pipes_after_parent_exit(self):
        import os, time
        descendant = r'''
import subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c",
    "import time,sys; sys.stdout.write('desc-out'); sys.stdout.flush(); time.sleep(8)"])
open(sys.argv[1], "w", encoding="utf-8").write(str(child.pid))
sys.stdout.write("partial-out")
sys.stdout.flush()
sys.exit(0)
'''
        with tempfile.TemporaryDirectory() as temp:
            pidfile = Path(temp) / 'descendant.pid'
            started = time.perf_counter()
            result = run([sys.executable, '-c', descendant, str(pidfile)], timeout=0.3)
            elapsed = time.perf_counter() - started
            self.assertLess(elapsed, 2.0, elapsed)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('TIMEOUT', (result.stderr or '') + (result.stdout or ''))
            self.assertIn('partial-out', result.stdout or '')
            pid = int(pidfile.read_text(encoding='utf-8'))
            deadline = time.time() + 1.5
            while time.time() < deadline and _descendant_alive(pid):
                time.sleep(0.05)
            if _descendant_alive(pid):
                self.fail(f'descendant {pid} still alive')

if __name__=='__main__': unittest.main()
