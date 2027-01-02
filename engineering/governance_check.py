"""核验可计算的治理登记和路径；不替代科学审议。"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import os
import fnmatch
import hashlib
import posixpath
import unicodedata
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
# The standard engineering CLI launches this checker by filename. Resolve
# package imports from that same checkout rather than the caller's cwd.
if __package__ in (None, ''):
    sys.path.insert(0, str(ROOT))
SERIES = {'CORE','IRRM','JR','RICM','G2','G3','POST','EVD','PART','CFG','SEC','AI','ENG','DEV'}
MODULES = SERIES - {'JR'}
# JIRRM is a branch owner, not a new scientific series or generic route.
# Explicit one-use public synchronizations, reviewed independently per
# module. Each row binds target parent, real common ancestor, full static
# result tree and the one historical test retention policy.
MODULE_PUBLIC_SYNC_PUBLIC_ANCHOR = 'e5bb8009648192c04a12bd7e42d40d886ac899e0'
MODULE_PUBLIC_SYNC_PUBLIC_DIGEST = '7eff400d9a5067e5188e61e7317a1404351c1f0b10e1bd84bad295dde650b036'
# The later CORE route is pinned separately; existing routes keep the original public lock.
MODULE_PUBLIC_SYNC_PUBLIC_DIGESTS = {
    ('CORE/sync-public-baseline', 'CORE/dev'): '06c4f9b9570ba19fd0450f8b050feb3865b1fea59bbe4b4799e28b65378822d6',
}
MODULE_PUBLIC_SYNC_RULES = {
    ('CORE/sync-public-baseline', 'CORE/dev'): (
        '31d6d45b3e36015f0c821e32da442191bc4e07c1', 'c53bd7a40218b8fc91482c95cfc602c23ac8155b',
        '06c4f9b9570ba19fd0450f8b050feb3865b1fea59bbe4b4799e28b65378822d6', False),
    ('IRRM/sync-public-baseline', 'IRRM/dev'): (
        '13b19ab18e536aad7fa9e0a299700b632fb702eb', '6bc60a79dc67fc6e9cb9d6ebb5a52d3cfe567551',
        '65aabead38ab0801e7f46a8c40c1e13c0ad7100166cc0bd9a2ab7af4f59803b9', True),
    ('ENG/sync-public-baseline', 'ENG/dev'): (
        'bf75ec0cc122cb213d9a28d92ae7c238a20ee2ab', '9bdd2fe57d9f93bf6504f2d8a1ad7dbc188a6ba9',
        '8c16d3b90ce6b6d2c09bfdb6b167be774c63fe0a037c3fd7d8f8ba031331a94e', False),
    ('RICM/sync-public-baseline', 'RICM/dev'): (
        'd3c561297d8bf3e3d5d8df9f169e2c470ad54cdb', 'ae3254bfe8eb6e981f35eab3f4f346fc86ec0caa',
        'a984c174647c5a155fba95b14e2e5bfdc81925db866ccb97e66d33c0a7e0dcdc', False),
}
# Three separately locked P0 candidate-registration synchronizations. Only
# actual approved public registration, exact four changed paths, and the
# branch's retained historical prefix may use this explicit route.
P0_PROSPECTIVE_SYNC_ANCHOR = 'a901771c73e954721c53de6c60e0cd6af4ae3d80'
P0_PROSPECTIVE_SYNC_ROUTES = frozenset({
    ('IRRM/p0-prospective-sync','IRRM/dev'),
    ('JIRRM/p0-prospective-sync','JIRRM/dev'),
    ('RICM/p0-prospective-sync','RICM/dev'),
})
P0_PROSPECTIVE_SYNC_FILES = frozenset({'engineering/governance_check.py',
    'engineering/governance_test.py','governance/governance_registry.json','governance/proposals.md'})
P0_PROSPECTIVE_SYNC_RULES = {
    ('IRRM/p0-prospective-sync','IRRM/dev'): (
        '4f6a63a64ab350dfe1e38541b28162fd7b0911aa','24d81c446ea995c67007072515eb0da166709654',
        '9a3c8ba6f7437e182e90cb4e509896c886fb5a87454aa79d38905375fa1197fb',True),
    ('JIRRM/p0-prospective-sync','JIRRM/dev'): (
        '0612dd7b8b3f820ead9b2db212092ed297c755eb','24d81c446ea995c67007072515eb0da166709654',
        '32ee84c3fe5ebb295d971f3922a31df6f643d6801a314ef76c986d4c3cc58561',True),
    ('RICM/p0-prospective-sync','RICM/dev'): (
        '17448fa6f55996d7b280bfb4c0edce824375b673','6a902c2b93dd079ae17072990dcbed236973661a',
        '0246bf2446654c1d3c7792773cd6e298542fdd7746a78db36cf3ac2aa78fa8bd',False),
}
P0_PROSPECTIVE_SYNC_PUBLIC_DIGEST = '316969a9e040287922b100bc504bf1c6f432a1737e442b2d2e536997ebb8373d'
# One-use export of the independently reviewed ENG #187 interface. No
# ENG dev history, research ledger, offline LQC, or release is imported.
ENG_ADMISSION_SHARE_ROUTE = ('ENG/share-autonomous-admission', 'main')
ENG_ADMISSION_SOURCE = '38bf038700f7eb18e16470fb5ebf17d665905768'
ENG_ADMISSION_DOC = 'research/ENG/docs/technical/autonomous-admission-evidence.md'
ENG_ADMISSION_SOURCE_DOC = '64ec177ebf8645e6ea724832c24a7edeec5f09e9'
ENG_ADMISSION_SHARE_BLOBS = {
    'engineering/autonomous_admission.py': 'dce20304f8c8376183d32a2df8ca88e82f67b3ed',
    'engineering/autonomous_admission_test.py': '1a1c17adaa8f15437cda7d9757e323a740ce8b47',
    ENG_ADMISSION_DOC: 'ba7bfa709c74be172ee0d2ed44e53f80c3882b47',
}
JIRRM_DEV = 'JIRRM/dev'
JIRRM_BOOTSTRAP_BRANCH = 'JIRRM/bootstrap-main'
JIRRM_PUBLIC_SYNC_BRANCH = 'JIRRM/sync-public-baseline'
# Independent exact tree locks for the first public synchronization.
# The three live policy paths are verified against actual main separately.
JIRRM_BOOTSTRAP_PUBLIC_DIGEST = '7eff400d9a5067e5188e61e7317a1404351c1f0b10e1bd84bad295dde650b036'
JIRRM_BOOTSTRAP_RESULT_DIGEST = 'bc5b4b61486f8eb4af49ac4f500d179548e5244fdd24a2c5ea982935e5afcd6d'
JIRRM_BOOTSTRAP_LIVE_PATHS = frozenset({
    'engineering/governance_check.py', 'engineering/governance_test.py',
    'governance/branch-management.md',
})
JIRRM_RESEARCH_ANCHOR = '239778e524734f366f2e7380f212b308e3a82677'
JIRRM_PUBLIC_ANCHOR = '6ffaa31e81a996f3d9b2dad1f821ed16edaec77e'
# Set the actual independently reviewed, signed and merged RES-001.01 SHA
# only after the governance prerequisite is effective. None denies new routes.
JIRRM_GOVERNANCE_ANCHOR = '800ce07326e8bf82bb3ef11357e092719ac17147'
# A separate signed cutover record is bound only after real branch protection
# and MQG validation. Until then the narrow verified legacy route remains.
JIRRM_CUTOVER_ANCHOR = '8e7bda95eb8e33409e5ad949a235db49ba60de3c'
JIRRM_DIRECTORY = 'research/JIRRM/'
JIRRM_LEGACY_DIRECTORY = 'modules/IRRM/extensions/JIRRM/'
JIRRM_HISTORY_LIMIT = 100
MQG_LEGACY_WORKFLOWS = frozenset('.github/workflows/' + name for name in (
    'acceptance.yml', 'docs.yml', 'research.yml', 'governance-documentation.yml',
))
MQG_CANONICAL_WORKFLOWS = frozenset('.github/workflows/' + name for name in (
    'mqg-eqc.yml', 'mqg-dqc.yml', 'mqg-sqc.yml', 'mqg-gdc.yml',
))
MQG_LEGACY_YAML_ALIASES = frozenset({'.github/workflows/docs.yaml', '.github/workflows/research.yaml'})
MQG_LQC_SHADOW_BRANCH = 'ci/mqg-lqc-shadow'
MQG_LQC_SHADOW_WORKFLOW = '.github/workflows/mqg-lqc.yml'
MQG_LQC_SHADOW_BLOB = '13b217c4a512b6587dd78c5d92cbde2a9335de73'
# One exact reviewed scope-only transition; no new required workflow.
MQG_LQC_SCOPE_BLOB = '270815f9288f8b5b8aca50a79af412c9ef4f9857'
# One exact owner-identity-only transition, separately approved; no other rule changes.
MQG_LQC_ACCOUNT_RENAME_BLOB = 'df10f50f5bb820ed0c6ee4027d17a1c836f157fe'
MQG_ENG_ENTRY = 'modules/ENG/docs/technical/README.md'
# This is the exact active link repair, not an admission for arbitrary module docs.
MQG_ENG_ENTRY_BLOBS = ('78d82084cde62e4fd369c091d0c17a4c1253cc91',
                       'e104feca9fda4951d97d575a8e8c4f4af9342a7f')
MQG_REF_MIGRATION_PATHS = MQG_LEGACY_WORKFLOWS | MQG_CANONICAL_WORKFLOWS | {MQG_ENG_ENTRY}
CI_MAIN_WORKFLOWS = MQG_CANONICAL_WORKFLOWS | frozenset({
    '.github/workflows/docs.yml', '.github/workflows/docs.yaml',
    '.github/workflows/research.yml', '.github/workflows/research.yaml',
    '.github/workflows/governance-documentation.yml',
    '.github/workflows/acceptance.yml',
})


# The already-reviewed governance content is a single, one-use transition.
# Both source and applied merge trees must match old and new exact blobs.
# CONTRIBUTING.md alone keeps its existing documentation admission.
MAE_GOVERNANCE_DOC = 'docs/governance/mae.md'
VALIDATION_STRATEGY_DOC = 'docs/governance/research-validation.md'
DOCUMENTATION_INDEX = 'docs/README.md'
NEW_GOVERNANCE_DOCUMENTS = frozenset({MAE_GOVERNANCE_DOC, VALIDATION_STRATEGY_DOC, DOCUMENTATION_INDEX,
                                      'governance/mae.md', 'governance/research-validation.md'})
REVIEWED_GOVERNANCE_CONTENT_BLOBS = {
    '.mailmap': (None, '0869127890533776b52ab948de77132c867db1b1'),
    'CONTRIBUTING.md': ('674b638ca9f43ef2ce9492a6ccf41a1b1b4e9d8a',
                        '6fd521011672e6c421227c00773b0e43b7d7b7e9'),
    'docs/architecture.md': ('ea5aeb9a6ab1cf4107d8482fcc044d8ec9d293c4',
                             '5a2a46aa52467d2ca340154f305195a4d29549d5'),
    'docs/governance/series.md': ('7214826512c2abbefabda9e0f6c552464ca8b851',
                                 '90c2c09995f70386161dae785afac99cd08efa82'),
    'docs/strategy.md': ('2165a7d5ee3f405879fb33ac6b38cf593cb75d38',
                         '48f0e5a45db2d4bf7c841c7ad71b943cc6f4b38b'),
}
# Independently reviewed root Agent identity instructions. One-time exact
# introduction on the ordinary, full governance integration path.
REVIEWED_AGENTS_IDENTITY_BLOBS = {
    'AGENTS.md': (None, 'd712420e42f5b04ae0e6d89c99f16ab162cebfdb'),
}
# Exact conditional approval record, reviewed independently of this rule change.
# 71213307a9c7026e8cdbe860ea3620a6ad3cb902 records the owner's decision,
# not RICM research activation. The two groups may not be combined or reused.
REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS = {
    'docs/governance/proposals.md': ('a554c9ef9fad8bd8bb7c7fc5eced17bac1d029f9',
                                     'c39336f10e73b3d93cd17d86f62b64eb918fe9d5'),
    'engineering/governance_registry.json': ('5d6a4bc37b3604d8529d414c1ac634c9bedb760a',
                                             '6af9e49ac9d48debeb8b21119c2b052f46a0569e'),
    'modules/RICM/README.md': ('6578f1884fbf32cd69cff6cd7c5593c469b46e27',
                               '1fa79d27ec2b637d985926cc8ffc654e04f31c35'),
    'modules/RICM/research/proposals/R-RICM-001/v0.1/baseline-audit.md':
        (None, 'bae081079b8512c1ad0bdf6e395a0c58de1db36a'),
    'modules/RICM/research/proposals/R-RICM-001/v0.1/proposal.md':
        (None, '7fbbe0d4c9b21c05e877e04efc46d4e859f68b36'),
    'modules/RICM/research/proposals/R-RICM-001/v0.1/review-brief.md':
        (None, 'a203fc698d05def0121d9f53e649ca3af2735bb5'),
    'modules/RICM/reviews/README.md': ('58077bc1fb7c9a7bb6a4a58e506508a2cf6b1d4c',
                                       '6dd18c99199c5975b431892a2c00970295fd1c3b'),
    'modules/RICM/reviews/ricm-1-conditional-approval-2026-12-24.md':
        (None, '5dd97982116b3d07a214ce01adf7da5e876f6f58'),
}
# One reviewed prospective registration, not activation, using exact old/new objects.
REVIEWED_PROSPECTIVE_RECORD_BLOBS = {
    'governance/proposals.md': ('ae58ef32c4e58077809c6adf6e76b53cf2d34321',
                                '4289be44610b1cefbed85b322f1166833ddd6d78'),
    'governance/governance_registry.json': ('c5f633e77cb0ee2dc6a310a0896507534d38c784',
                                           'ff44687638cf6a9971a82bc26452ece72a0c3c29'),
}


# A separate reviewed v0.4 transition. Empty until the actual new source
# candidate and exact predecessor/successor objects are independently checked.
REVIEWED_PROSPECTIVE_REVISION_BLOBS = {
    'governance/proposals.md': ('4289be44610b1cefbed85b322f1166833ddd6d78',
                                '271ac02179f6b5b92e46a867a40d3a11c4cee689'),
    'governance/governance_registry.json': ('ff44687638cf6a9971a82bc26452ece72a0c3c29',
                                '35b9a3d152d638e936efdb746a2ea584945662cd'),
}
# Bind exact ordered (proposal ID, version) values only with real source evidence.
REVIEWED_PROSPECTIVE_REVISION_VERSIONS = (
    ('R-IRRM-001', 'v0.3'),
    ('R-JR02-001', 'v0.4'),
    ('R-JR02-001', 'v0.5'),
    ('R-RICM-001', 'v0.4'),
)


# Separate post-stage3 prospective repair registration. The initial and
# second exact locks above remain historical; migration is not registration.
PROSPECTIVE_STAGE3_ANCHOR = 'a3629a028566e65628619924082cbe8c66152481'
PROSPECTIVE_STAGE3_BLOBS = {
    'governance/proposals.md': 'aba99854d9d5686408f99f415ed8a7ee76a7c779',
    'governance/governance_registry.json': '52df427f001de31667fc888495d2b62339a04275',
}
# Locked only after independent review of the actual three candidate sources.
REVIEWED_PROSPECTIVE_PATH_REPAIR_BLOBS = {
    'governance/proposals.md': ('aba99854d9d5686408f99f415ed8a7ee76a7c779', '2dc0c82ea82b7b6ac2fca166f29385a5b84ed470'),
    'governance/governance_registry.json': ('52df427f001de31667fc888495d2b62339a04275', 'cca0daa4401982e5d029ad78ff18ae3c5942e663'),
}
REVIEWED_PROSPECTIVE_PATH_REPAIR_VERSIONS = (
    ('R-IRRM-001', 'v0.4'),
    ('R-JR02-001', 'v0.6'),
    ('R-RICM-001', 'v0.5'),
)


def _valid_prospective_scope(revision, versions):
    return (revision and isinstance(versions, tuple) and versions
            and all(isinstance(key, tuple) and len(key) == 2 and key in _PROSPECTIVE_REVISIONS for key in versions)
            and len(set(versions)) == len(versions)
            and set(revision) == set(REVIEWED_PROSPECTIVE_RECORD_BLOBS)
            and all(isinstance(pair, tuple) and len(pair) == 2 and pair[0] != pair[1]
                    and all(isinstance(oid, str) and re.fullmatch(r'[0-9a-f]{40}', oid)
                            for oid in pair) for pair in revision.values()))


def _prospective_record_scopes():
    first = (REVIEWED_PROSPECTIVE_RECORD_BLOBS,)
    revision = REVIEWED_PROSPECTIVE_REVISION_BLOBS
    if not _valid_prospective_scope(revision, REVIEWED_PROSPECTIVE_REVISION_VERSIONS):
        return first
    second = (*first, revision)
    repair = REVIEWED_PROSPECTIVE_PATH_REPAIR_BLOBS
    if (_valid_prospective_scope(repair, REVIEWED_PROSPECTIVE_PATH_REPAIR_VERSIONS)
            and all(repair[p][0] == PROSPECTIVE_STAGE3_BLOBS[p] for p in repair)):
        return (*second, repair)
    return second


def _signed_one_use_scope(scope):
    return (scope is REVIEWED_AGENTS_IDENTITY_BLOBS
            or scope is REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS
            or any(scope is item for item in _prospective_record_scopes()))


# One immutable remediation for PR #136: the platform cannot trial-merge
# the two already-audited criss-cross parents. This route expires at first integration.
V004_SYNC_ROUTE = ('release/v0.0.4-sync-core', 'release/v0.0.4')
V004_RELEASE_CANDIDATE = 'f6c4c89cd074692228957423f112b2ee368681e5'
V004_CANDIDATE_PUBLIC_BASE = 'f16b25857fbc7a535b30f6434ed4be711022776c'
V004_SYNC_PUBLIC_ANCHOR = '583f2624df14dfb117beece71998e0acf3dfc094'
V004_SYNC_CORE_ANCHOR = '8e0204142be0a85661ea4dea4d763b95c2b2cc03'
V004_SYNC_GOVERNANCE = frozenset({
    'docs/governance/branch-management.md', 'engineering/governance_check.py',
    'engineering/governance_test.py',
})
V004_SYNC_CORE_PREPARATION = frozenset({
    'CHANGELOG.md', 'docs/releases/v0.0.4-engineering.md', '.github/workflows/mqg-eqc.yml',
})
V004_OLD_EQC = '.github/workflows/acceptance.yml'
V004_NEW_EQC = '.github/workflows/mqg-eqc.yml'

RESEARCH_VALIDATION_DEV = 'research-validation/dev'
RESEARCH_VALIDATION_SYNC_MAIN = 'research-validation/sync-main'
MQG_RVC_WORKFLOWS = frozenset({
    '.github/workflows/research-validation.yml', '.github/workflows/mqg-rvc.yml',
})
RESEARCH_VALIDATION_EXACT_FILES = MQG_RVC_WORKFLOWS | {'docs/research-validation-infrastructure.md'}
RESEARCH_VALIDATION_DIRECTORY = 'engineering/research_validation/'


def _full_only_governance_entry_paths():
    # Existing ordinary registry and contribution-guide paths remain ordinary
    # when no exact-group-only path is involved.
    return (set(REVIEWED_AGENTS_IDENTITY_BLOBS)
            | (set(REVIEWED_GOVERNANCE_CONTENT_BLOBS) - {'CONTRIBUTING.md'})
            | (set(REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS) - {'engineering/governance_registry.json'})
            | (set(REVIEWED_PROSPECTIVE_RECORD_BLOBS) - {'governance/governance_registry.json'}))


def _reviewed_governance_scopes(paths):
    paths = set(paths)
    return tuple(scope for scope in (REVIEWED_AGENTS_IDENTITY_BLOBS,
                                     REVIEWED_GOVERNANCE_CONTENT_BLOBS,
                                     REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS,
                                     *_prospective_record_scopes())
                 if paths == scope.keys())


def _reviewed_governance_scope(paths):
    # Path classification remains conservative. When two approved revisions
    # share the same paths, the exact Git objects select the transition below.
    scopes = _reviewed_governance_scopes(paths)
    return scopes[0] if scopes else None


def _research_validation_file(path):
    if not isinstance(path, str) or '\\' in path or any(ord(char) < 32 for char in path):
        return False
    if any(part in {'', '.', '..'} for part in path.split('/')):
        return False
    return path.startswith(RESEARCH_VALIDATION_DIRECTORY) or path in RESEARCH_VALIDATION_EXACT_FILES


# The migration admission is pinned by a separately reviewed prerequisite.
# Empty values deny the route; fill both only after the full candidate tree is reviewed.
DIRECTORY_MIGRATION_ANCHOR = 'ba8967e6fe03f89c3b5f90d49fa681c189f27e2d'
DIRECTORY_MIGRATION_DELTA = '2ab43193f75322deeb5bf205e9f439a6deec79770257447dc189fe251dce12cf'
# Phase 2 is independent of the historical phase-1 binding. Empty placeholders
# deny until the complete non-policy tree has been independently reviewed.
DIRECTORY_MIGRATION_PHASE2_ANCHOR = '7ea838df9e59918dd9223bcfff769af8d5b1cf28'
DIRECTORY_MIGRATION_PHASE2_DELTA = '66e9d5f027443c23a3982c7fded8e3636f4e236e4a9f3a74ad2a616a87c112be'
# Stage three is an independent one-use path-only freeze transfer. The exact
# delta is bound after independent review; an empty digest denies admission.
DIRECTORY_MIGRATION_PHASE3_ANCHOR = '55beb531fa57623d746efa70b1728f5b151f91de'
DIRECTORY_MIGRATION_PHASE3_DELTA = '31ad5721210bd7b212743f1f767883968a1a93391bff06fc2fe8b2bfbd3bed33'
# #218 failed complete Ubuntu EQC because a non-frozen RP-006 runtime
# path was not adapted. The original delta remains historical evidence,
# no longer an admissible route. The separate corrective policy must
# itself merge before the replacement candidate can enter main.
DIRECTORY_MIGRATION_PHASE3_REVOKED_HEAD = 'cfefad4c309e9d5246dd1102289f951843832080'
DIRECTORY_MIGRATION_PHASE3_REPAIR_ANCHOR = '124cd9b281bd71dae17c20d6e7bb19d8d1babe6f'
DIRECTORY_MIGRATION_PHASE3_REPAIR_DELTA = '282315a395d3971ada3f9accb9f3a2b6d1333b024f21d58ed91ea30c2367703e'

STAGE3_MAP = 'governance/frozen-assets-stage3.json'
STAGE3_MAP_SHA256 = 'de6bc121defe6d08c7b3311f4a1f2a54b6129137fa334ea54a5edfc0b4a20c89'
STAGE3_ROOTS = frozenset({'.github', 'MAE', 'archives', 'docs', 'engineering',
                          'governance', 'research', 'results'})
# Stage-three branch synchronization is independently admitted only after
# main migration, with exact per-target data locks and one live policy commit.
STAGE3_SYNC_ANCHOR = 'a3629a028566e65628619924082cbe8c66152481'
STAGE3_SYNC_PUBLIC_DIGEST = '520646f90ef912a9627e4552df3ac9df8194772f4355b2d29dec18c650b9e8cd'
# Failed stage-three sync PRs retain their original objects and locks.
# A repair route is separately admitted after the existing policy merges;
# each row binds the old route, rejected head and corrected data digest.
STAGE3_SYNC_REPAIR_ANCHOR = '6a902c2b93dd079ae17072990dcbed236973661a'
STAGE3_SYNC_REPAIRS = {
    ('research-validation/stage3-public-sync-repair','research-validation/dev'): (
        ('research-validation/stage3-public-sync','research-validation/dev'),
        '403fef192b0c7db24edbfdbec6ff8c6c4ab201c4',
        '9168e8d550a1ab4c0a4399680bf00639eaf0045237e001b73df76d2ac6c58cb3'),
    ('IRRM/stage3-public-sync-repair','IRRM/dev'): (
        ('IRRM/stage3-public-sync','IRRM/dev'),
        '4ae385b37ed87d12a171b56b647c78ffe0ba199b',
        '951620d29389505fff42feaecfc186f24ef2e70795c7493df29fcdfa00aacb18'),
    ('JIRRM/stage3-public-sync-repair','JIRRM/dev'): (
        ('JIRRM/stage3-public-sync','JIRRM/dev'),
        '3afe0c187c3fec24223e006fa2be4ae1862bfa3b',
        'd31be2e94caf14ce3700a344537222ad74bed234aca4157a247caa97c5a02c1f'),
}
STAGE3_SYNC_REVOKED_ROUTES = frozenset(row[0] for row in STAGE3_SYNC_REPAIRS.values())
STAGE3_SYNC_REVOKED_HEADS = frozenset(row[1] for row in STAGE3_SYNC_REPAIRS.values())
STAGE3_SYNC_ROUTES = frozenset((owner + '/stage3-public-sync', owner + '/dev')
                              for owner in ('CORE','ENG','IRRM','JIRRM','RICM','research-validation')) | frozenset(STAGE3_SYNC_REPAIRS)
# (target sha, unique upstream merge base, complete result data digest,
# preserve the historical MQG naming test class from the target)
STAGE3_SYNC_RULES = {
    ('CORE/stage3-public-sync', 'CORE/dev'): (
        '7bdb9bd65d5d77735c3ebdd66cd53de2fb064ebb', '90acef19b164b5b09861ff86b975c3589e5fade7',
        '7e9d421116759832247f142c242fd76a7a54f6051f816c3e97274f2c5188dc86', False),
    ('ENG/stage3-public-sync', 'ENG/dev'): (
        'a6e30eec0b3eeab29e03cde1541fd401ebd9c2e8', '90acef19b164b5b09861ff86b975c3589e5fade7',
        '244c1f287876019a92987170ae772f874cd969b7c8e788a808a7c33af6010c82', False),
    ('IRRM/stage3-public-sync', 'IRRM/dev'): (
        'c421e55dd0b9c65b3fb3db896a15b7870d326559', '90acef19b164b5b09861ff86b975c3589e5fade7',
        '75694c8800da9e915c5514991b97af769ccdab767535bdc1e545f79236b7b0af', True),
    ('JIRRM/stage3-public-sync', 'JIRRM/dev'): (
        '4e4e1e7b18b8069f60572cbbcbf6ef8d10c3d9ad', '90acef19b164b5b09861ff86b975c3589e5fade7',
        'f1e73f5af69fcc98f0d8c2c11f8738241d7494c6326e6fb3756c529f77debfaa', True),
    ('RICM/stage3-public-sync', 'RICM/dev'): (
        '25fed36edfe0b220cd7f12396fda2a9f8e9a6119', '90acef19b164b5b09861ff86b975c3589e5fade7',
        'ce034c67f2908cfa273df8a6cd62d1a45e5e7d7ed2c0666b327fe2b5aed9ee54', False),
    ('research-validation/stage3-public-sync', 'research-validation/dev'): (
        '19ee8471ac582e1bbc712681ed166454b7224599', 'e5bb8009648192c04a12bd7e42d40d886ac899e0',
        '9168e8d550a1ab4c0a4399680bf00639eaf0045237e001b73df76d2ac6c58cb3', False),
}
STAGE3_SYNC_HISTORY_BASES = {
    'CORE':'7bdb9bd65d5d77735c3ebdd66cd53de2fb064ebb',
    'ENG':'a6e30eec0b3eeab29e03cde1541fd401ebd9c2e8',
    'IRRM':'c421e55dd0b9c65b3fb3db896a15b7870d326559',
    'JIRRM':'4e4e1e7b18b8069f60572cbbcbf6ef8d10c3d9ad',
    'RICM':'25fed36edfe0b220cd7f12396fda2a9f8e9a6119',
    'research-validation':'19ee8471ac582e1bbc712681ed166454b7224599',
}
# Admission binds each map in the complete result tree. Retain a separate
# immutable map hash for subsequent verified historical link resolution.
STAGE3_SYNC_MAP_DIGESTS = {
    'CORE': '985f44641ff7e7cf260828cb49112d625a70fa58f4dd7a8132df12a216bd179a',
    'ENG': 'a776d8e86e2a5e9c0ef37ddcb76e977ee5b9069c9cdba4bd8c83cdb2439f72ae',
    'IRRM': 'e3512a7178f9dd0a2faec8026586a170cb42f3e658eea2320db8a0015a70c8d3',
    'JIRRM': '1c91d6024ae970fe2f4ba70339900877880a171df5ad2289faa1d223c6392dd6',
    'RICM': '42aa115ae07a177f03fbaa08dd081ea9459294691ca4b0953a08aa829eba61f5',
    'research-validation': '28e66ae33cd29fca73bf98f3fa8da38559e45c3a0d355989da27b96ad4cddcbe',
}

DIRECTORY_MIGRATION_POLICY_FILES = frozenset({
    'engineering/governance_check.py', 'engineering/governance_test.py',
})

def governance_document(root, name):
    canonical = root / 'governance' / name
    return canonical if canonical.is_file() else root / 'docs/governance' / name

def load_registry(root=ROOT):
    old = root / 'engineering/governance_registry.json'
    new = root / 'governance/governance_registry.json'
    if old.is_symlink() or new.is_symlink() or old.exists() == new.exists():
        raise ValueError('治理登记须有且仅有一个权威位置')
    if old.exists() and not old.is_file() or new.exists() and not new.is_file():
        raise ValueError('治理登记权威位置必须是普通文件')
    return json.loads((new if new.exists() else old).read_text(encoding='utf-8'))


def check_registry(data, root):
    errors = []
    series = data.get('series', [])
    if len(series) != len(set(series)) or set(series) != SERIES:
        errors.append('系列登记不完整或重复')
    table = governance_document(root, 'series.md').read_text(encoding='utf-8')
    table_series = re.findall(r'^\| ([A-Z0-9]+) \|', table, re.M)
    if len(table_series) != len(set(table_series)) or set(table_series) != set(series): errors.append('系列文档与机器登记不一致')
    ids, mappings = set(), set()
    for p in data.get('proposals', []):
        ident, series = p.get('id', ''), p.get('series', '')
        if ident in ids: errors.append('提案编号重复: ' + ident)
        ids.add(ident)
        if not re.fullmatch(r'RP-00[1-7]|R-(?:[A-Z]+|G[23]|JR0[1-6])-\d{3}', ident): errors.append('提案编号无效: ' + ident)
        mapping = p.get('mapping')
        if mapping:
            if mapping in mappings or mapping in ids: errors.append('映射编号重复: ' + mapping)
            mappings.add(mapping)
        if series not in SERIES: errors.append('提案系列无效: ' + ident)
        if ident.startswith('R-'):
            part = ident.split('-')[1]
            expected = 'JR' if re.fullmatch(r'JR0[1-6]', part) else part
            if expected != series or series in {'ENG', 'DEV'}: errors.append('提案编号与系列不一致: ' + ident)
        if ident.startswith('RP-'):
            legacy_directory = Path('proposals') / ident
            migrated_directory = Path('research/JIRRM/proposals/RP-007')
            # RP-007 remains the same historical proposal/mapping. The only
            # admitted destination is its JIRRM authority; no twin version roots.
            selected = Path(p['path']).parent if p.get('path') else legacy_directory
            if ident != 'RP-007':
                migrated_directory = Path('research/IRRM/proposals') / ident
            allowed = {legacy_directory, migrated_directory}
            if selected not in allowed:
                errors.append('历史提案目录归属无效: ' + ident)
            if (root / legacy_directory).exists() and (root / migrated_directory).exists():
                errors.append('历史提案权威目录重复: ' + ident)
            directory = root / selected if selected in allowed else root / legacy_directory
            versions = sorted(x.name for x in directory.iterdir() if x.is_dir()) if directory.is_dir() else []
            if sorted(p.get('versions', [])) != versions or len(p.get('versions', [])) != len(set(p.get('versions', []))): errors.append('提案版本登记不一致: ' + ident)
            if any(not re.fullmatch(r'v\d+\.\d+|Rev\.\d+', v) for v in versions): errors.append('提案版本格式无效: ' + ident)
        path, version = p.get('path'), p.get('version')
        if path:
            if not (root / path).is_dir(): errors.append('提案路径不存在: ' + path)
            if not version or Path(path).name != version: errors.append('提案版本与目录不一致: ' + ident)
            if ident.startswith('RP-') and Path(path).parent.name != ident: errors.append('提案目录归属不一致: ' + ident)
        elif p.get('status') != 'pending_archive': errors.append('提案路径缺失: ' + ident)
        if p.get('status') not in {'pending_archive','candidate','in_research','accepted_research','formal'}: errors.append('提案状态无效: ' + ident)
        if p.get('status') in {'accepted_research', 'formal'} and (not p.get('review_record') or not (root / p['review_record']).is_file()): errors.append('研究验收缺少审议依据: ' + ident)
        if p.get('status') == 'formal':
            if not version or not any((f.get('proposal'), f.get('proposal_version')) == (ident, version) for f in data.get('formal_results', [])): errors.append('正式成果缺少发布裁定: ' + ident)
    proposal_text = governance_document(root, 'proposals.md').read_text(encoding='utf-8')
    table_ids = re.findall(r'^\| (RP-00[1-7])(?: [^|]*)? \|', proposal_text, re.M)
    if len(table_ids) != len(set(table_ids)) or set(table_ids) != {p for p in ids if p.startswith('RP-')}: errors.append('提案文档与机器登记不一致')
    for proposal in data.get('proposals', []):
        ident = proposal.get('id', '')
        if not ident.startswith('RP-'): continue
        rows = re.findall(r'^\|\s*'+re.escape(ident)+r'(?:\s+([^|]*?))?\s*\|([^\n]*)$', proposal_text, re.M)
        if len(rows) != 1: continue
        version, remainder = rows[0]
        if ident != 'RP-007':
            if version.strip() != proposal.get('version') or remainder.split('|')[0].strip() != proposal.get('series') or proposal.get('path','') not in remainder:
                errors.append('历史提案版本或系列文档与登记不一致: '+ident)
        elif proposal.get('mapping','') not in remainder:
            errors.append('历史提案映射文档与登记不一致: '+ident)
    if ids & mappings: errors.append('映射与提案编号重复')
    historical = {p.get('id'): p for p in data.get('proposals', [])}
    if not all(historical.get('RP-%03d' % i, {}).get('series') == 'IRRM' for i in range(1,7)): errors.append('RP-001 至 RP-006 历史系列不一致')
    if historical.get('RP-007', {}).get('mapping') != 'R-JR01-001' or historical.get('RP-007', {}).get('series') != 'JR': errors.append('RP-007 历史映射不一致')
    errors.extend(check_modules(data, root))
    errors.extend(check_new_proposals(data, root))
    errors.extend(check_formal(data, root))
    for d in data.get('dependencies', []):
        if d.get('module') not in SERIES or d.get('series') not in SERIES or not all(d.get(k) for k in ('version','proposal','scope')): errors.append('依赖登记不完整')
        if not _registered_dependency_path(root, d.get('path','')): errors.append('依赖路径不存在')
        sha = d.get('commit','')
        if not re.fullmatch(r'[0-9a-f]{40}', sha) or subprocess.run(['git','cat-file','-e',sha+'^{commit}'],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: errors.append('依赖提交无效: ' + sha)
        elif subprocess.run(['git','cat-file','-e',sha+':'+d.get('path','')],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: errors.append('依赖提交不包含登记路径: ' + d.get('path',''))
    return errors


def _registered_dependency_path(root, path):
    if _file(root, path):
        return True
    # Historical dependency path retains its original commit and path; only
    # the mapped frozen object's current location is used for existence.
    try:
        raw = (root / STAGE3_MAP).read_bytes()
        if hashlib.sha256(raw).hexdigest() != STAGE3_MAP_SHA256:
            return False
        for row in json.loads(raw)['entries']:
            if row['old_path'] == path and _file(root, row['new_path']):
                return hashlib.sha256((root / row['new_path']).read_bytes()).hexdigest() == row['sha256']
    except (ValueError, OSError, TypeError, KeyError):
        return False
    return False


def _file(root, path):
    if not isinstance(path, str) or not path or Path(path).is_absolute(): return False
    try:
        resolved = (root / path).resolve()
        return resolved.is_relative_to(root.resolve()) and resolved.is_file()
    except (OSError, ValueError):
        return False


def _module_review_file(root, path, directory):
    """只接受所属模块 reviews 目录内的真实文件。"""
    if not isinstance(path, str) or not path or Path(path).is_absolute():
        return False
    if '\\' in path or '..' in Path(path).parts or not path.startswith(directory + '/'):
        return False
    try:
        # 使用仓库真实根目录下的规范目录，避免符号链接将模块边界移出。
        expected = root.resolve() / directory
        resolved = (root / path).resolve()
        return resolved.is_relative_to(expected) and resolved.is_file()
    except (OSError, ValueError, RuntimeError):
        return False


def check_modules(data, root):
    errors = []
    controls = data.get('series_controls', {})
    if set(controls) != set(data.get('series', [])): errors.append('系列状态登记不完整')
    modules = data.get('modules', [])
    owners = [m.get('series') for m in modules]
    if len(owners) != len(set(owners)): errors.append('模块登记重复')
    required = set()
    for series, control in controls.items():
        state = control.get('state')
        if state not in {'reserve', 'existing', 'approved', 'governance'}: errors.append('系列状态无效: ' + series)
        if state in {'existing', 'approved'}: required.add(series)
        if state == 'existing' and not _file(root, control.get('evidence')): errors.append('模块历史依据缺失: ' + series)
        if state in {'existing', 'approved'}:
            table = governance_document(root, 'series.md').read_text(encoding='utf-8')
            row = re.search(r'^\| '+re.escape(series)+r' \|[^|]*\|([^|]*)\|', table, re.M)
            terms = ('研发中','已启动','维护中') if state == 'approved' else ('研发中','已启动','维护中','专项研究','初步设计')
            if not row or not any(term in row.group(1) for term in terms): errors.append('系列状态文档与启动裁定不一致: ' + series)
        if state == 'approved':
            decision = control.get('decision') or {}
            directory = 'modules/IRRM/extensions/JIRRM/reviews' if series == 'JR' else f'modules/{series}/reviews'
            canonical_reviews = f"research/{'JIRRM' if series == 'JR' else series}/reviews"
            if not isinstance(decision, dict) or decision.get('status') != 'approved' or not all(decision.get(k) for k in ('id', 'actor', 'date', 'scope', 'path')) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', decision.get('date','')) or not (_module_review_file(root, decision.get('path'), directory) or _module_review_file(root, decision.get('path'), canonical_reviews)):
                errors.append('模块启动裁定不完整: ' + series)
    if set(owners) != required: errors.append('维护模块登记不完整或包含未批准模块')
    for m in modules:
        owner = m.get('series','')
        legacy = 'modules/IRRM/extensions/JIRRM/README.md' if owner == 'JR' else f'modules/{owner}/README.md'
        migrated = f"research/{'JIRRM' if owner == 'JR' else owner}/README.md"
        canonical = migrated if (root / migrated).is_file() else legacy
        if owner not in data.get('series', []) or m.get('index') != canonical or not _file(root, canonical): errors.append('模块索引或目录归属无效: ' + owner)
    return errors


def proposal_root(ident, series, root=ROOT):
    # A new canonical proposal can coexist with *historical* proposals, not
    # duplicate the same proposal authority. JR keeps its historical path mapping.
    legacy, migrated = _proposal_roots(ident, series)
    if (root / migrated).is_dir():
        return migrated
    return legacy


def _proposal_roots(ident, series):
    migrated = Path('research') / ('JIRRM' if series == 'JR' else series) / 'proposals' / ident
    if series == 'JR':
        legacy = Path('modules/IRRM/extensions/JIRRM/research/proposals') / ident.split('-')[1] / ident
    else:
        legacy = Path('modules') / series / 'research/proposals' / ident
    return legacy, migrated


# This is a prospective registration lane, not an activation or an approval.
_PROSPECTIVE_PROPOSALS = {
    'R-IRRM-001': ('IRRM', 'IRRM/dev', 'v0.2', ('v0.1',)),
    'R-JR02-001': ('JR', 'JIRRM/dev', 'v0.3', ('v0.1', 'v0.2')),
    'R-RICM-001': ('RICM', 'RICM/dev', 'v0.3', ('v0.1', 'v0.2')),
}
# Explicit new candidate version; the original version remains registered.
# A known canonical predecessor must also remain as its own candidate row.
_PROSPECTIVE_REVISIONS = {
    ('R-IRRM-001', 'v0.3'): ('IRRM', 'IRRM/dev', ('v0.1',), ('v0.2',)),
    ('R-JR02-001', 'v0.4'): ('JR', 'JIRRM/dev', ('v0.1', 'v0.2'), ('v0.3',)),
    ('R-JR02-001', 'v0.5'): ('JR', 'JIRRM/dev', ('v0.1', 'v0.2'), ('v0.3', 'v0.4')),
    ('R-RICM-001', 'v0.4'): ('RICM', 'RICM/dev', ('v0.1', 'v0.2'), ('v0.3',)),
    ('R-IRRM-001', 'v0.4'): ('IRRM', 'IRRM/dev', ('v0.1',), ('v0.2', 'v0.3')),
    ('R-JR02-001', 'v0.6'): ('JR', 'JIRRM/dev', ('v0.1', 'v0.2'), ('v0.3', 'v0.4', 'v0.5')),
    ('R-RICM-001', 'v0.5'): ('RICM', 'RICM/dev', ('v0.1', 'v0.2'), ('v0.3', 'v0.4')),
}
_PROSPECTIVE_FIELDS = {'id', 'series', 'version', 'path', 'status',
                       'activation_status', 'previous_versions', 'governance_decision',
                       'target_branch', 'candidate_commit', 'proposal_sha256'}


def _version_key(version):
    if not isinstance(version, str) or not re.fullmatch(r'v(?:0|[1-9][0-9]{0,8})\.(?:0|[1-9][0-9]{0,8})', version):
        return None
    return tuple(map(int, version[1:].split('.')))


def _ordinary_path(root, path, allow_absent=False):
    # Existing components must be ordinary and spelled exactly, even on
    # case-insensitive filesystems; an absent candidate remains unarchived.
    here = root
    for part in path.parts:
        if not here.is_dir():
            return False
        names = [q.name for q in here.iterdir() if q.name.casefold() == part.casefold()]
        if not names and allow_absent:
            return True
        if names != [part]:
            return False
        here = here / part
        if here.is_symlink():
            return False
    return True


def _prospective_versions(data, root, historical, optional, text):
    errors = []
    candidates = data.get('prospective_proposals', [])
    if not isinstance(candidates, list):
        return ['前瞻候选登记必须为数组']
    seen = set()
    expected_rows = []
    for row in candidates:
        if not isinstance(row, dict) or set(row) != _PROSPECTIVE_FIELDS:
            errors.append('前瞻候选字段无效'); continue
        ident, series, version = row['id'], row['series'], row['version']
        if not isinstance(ident, str) or ident not in _PROSPECTIVE_PROPOSALS or _version_key(version) is None:
            errors.append('前瞻候选编号或版本无效'); continue
        key = ident, version
        old_series, target, fixed_version, fixed_prior = _PROSPECTIVE_PROPOSALS[ident]
        canonical_prior = ()
        revision = _PROSPECTIVE_REVISIONS.get(key)
        if revision is not None:
            old_series, target, fixed_prior, canonical_prior = revision
            fixed_version = version
        legacy, canonical = _proposal_roots(ident, old_series)
        path = canonical / version
        old = historical.get(ident, {})
        declared = old.get('versions', [])
        if (key in seen or version != fixed_version or version in declared or series != old_series
                or row['target_branch'] != target or old.get('series', old_series) != old_series
                or row['path'] != path.as_posix() or row['status'] != 'candidate'
                or row['activation_status'] != 'not_started' or row['candidate_commit'] is not None
                or row['governance_decision'] != 'RES-001.01'
                or not isinstance(row['proposal_sha256'], str)
                or not re.fullmatch(r'[0-9a-f]{64}', row['proposal_sha256'])):
            errors.append('前瞻候选归属、状态或摘要无效: ' + ident); continue
        seen.add(key)
        previous = row['previous_versions']
        if not isinstance(previous, list) or not previous:
            errors.append('前瞻候选缺少历史版本: ' + ident); continue
        prior = {}
        invalid = False
        for item in previous:
            if not isinstance(item, dict) or set(item) != {'version', 'path'}:
                invalid = True; break
            v = item['version']
            if (_version_key(v) is None or v in prior or _version_key(v) >= _version_key(version)
                    or item['path'] not in ((legacy/v).as_posix(), (canonical/v).as_posix())):
                invalid = True; break
            prior[v] = item['path']
        old_base = Path(old['path']).parent if old.get('path') else None
        # Historical unarchived predecessors retain their recorded location;
        # actual archived versions must use the single authoritative registry
        # root, which may be the explicitly supported canonical module root.
        actual_prior_root = old_base if old_base in (legacy, canonical) else legacy
        expected_prior = ({v: ((actual_prior_root if v in declared else legacy)/v).as_posix() for v in fixed_prior}
                          | {v: (canonical/v).as_posix() for v in canonical_prior})
        if (invalid or prior != expected_prior
                or any(v not in prior or old_base is None or prior[v] != (old_base/v).as_posix() for v in declared)
                or any(not any(isinstance(item, dict) and item.get('id') == ident
                               and item.get('version') == v and item.get('path') == (canonical/v).as_posix()
                               for item in candidates) for v in canonical_prior)):
            errors.append('前瞻候选历史映射无效: ' + ident); continue
        expected_rows.append((ident + ' ' + version, target, path.as_posix() + '/', '候选，未启动'))
        optional.setdefault(canonical.as_posix(), set()).add(version)
        candidate = root / path
        # Missing path is intentional on the main governance registry. A
        # dangling symlink or physical alias is not equivalent to absence.
        if not _ordinary_path(root, path, allow_absent=True):
            errors.append('前瞻候选路径别名或链接无效: ' + ident)
        elif candidate.exists():
            body = candidate/'proposal.md'
            if (not _ordinary_path(root, path) or not candidate.is_dir()
                    or not _ordinary_path(root, path/'proposal.md') or not body.is_file()
                    or hashlib.sha256(body.read_bytes()).hexdigest() != row['proposal_sha256']):
                errors.append('前瞻候选正文路径或摘要不一致: ' + ident)
    # The table mirrors the authoritative registration. It may not report a
    # different phase or silently add a second authority.
    section = re.search(r'^## 前瞻候选版本登记\s*$([\s\S]*?)(?=^## |\Z)', text, re.M)
    actual_rows = re.findall(
        r'^\| `(R-[A-Z0-9]+-\d{3} v\d+\.\d+)` \| ([^|]+?) \| `([^|]+?)` \| ([^|]+?) \|$',
        section.group(1) if section else '', re.M)
    if sorted(actual_rows) != sorted(expected_rows):
        errors.append('前瞻候选文档与机器登记不一致')
    return errors


def check_new_proposals(data, root):
    errors = []
    rows = re.findall(r'^\| (R-[A-Z0-9]+-\d{3})(?: [^|]*)? \|', governance_document(root, 'proposals.md').read_text(encoding='utf-8'), re.M)
    entries = [p for p in data.get('proposals', []) if p.get('id','').startswith('R-')]
    if len(rows) != len(set(rows)) or set(rows) != {p['id'] for p in entries}: errors.append('新增提案文档与机器登记不一致')
    text = governance_document(root, 'proposals.md').read_text(encoding='utf-8')
    for proposal in entries:
        matches = re.findall(r'^\|\s*'+re.escape(proposal['id'])+r'\s*\|([^\n]*)$', text, re.M)
        if len(matches) != 1:
            errors.append('新增提案文档与机器登记不一致')
            continue
        fields = matches[0].split('|')
        versions = re.findall(r'(?<![A-Za-z0-9])v\d+\.\d+(?![A-Za-z0-9])', fields[1]) if len(fields) >= 3 else []
        if len(fields) < 3 or fields[0].strip() != proposal.get('series') or sorted(versions) != sorted(proposal.get('versions', [])): errors.append('提案版本或系列文档与登记不一致: '+proposal['id'])
        labels = {'pending_archive':'待归档','candidate':'候选','in_research':'研究中','accepted_research':'研究验收通过','formal':'正式发布'}
        if len(fields) < 3 or fields[2].strip() != labels.get(proposal.get('status')): errors.append('提案状态文档与登记不一致: '+proposal['id'])
    expected = {}
    optional = {}
    historical = {}
    for p in entries:
        ident, series = p['id'], p.get('series','')
        if series == 'JR' and not re.fullmatch(r'R-JR0[1-6]-\d{3}', ident):
            errors.append('JR 提案阶段无效: ' + ident); continue
        if ident in historical:
            errors.append('提案编号重复: ' + ident)
        historical[ident] = p
        allowed = _proposal_roots(ident, series)
        # The authoritative old registry path, not the existence of a new
        # canonical root, determines where the historical versions live.
        base = Path(p['path']).parent if p.get('path') else allowed[0]
        if base not in allowed:
            errors.append('提案路径或版本归属无效: ' + ident); continue
        status = p.get('status')
        directory = root / base
        declared = p.get('versions', [])
        if len(declared) != len(set(declared)): errors.append('提案版本登记不一致: ' + ident)
        expected.setdefault(base.as_posix(), set()).update(declared)
        if any(not re.fullmatch(r'v\d+\.\d+', v) for v in declared): errors.append('提案版本格式无效: ' + ident)
        if status == 'pending_archive':
            if declared or p.get('path') or p.get('version'): errors.append('待归档提案不得登记未取得的版本: ' + ident)
        else:
            if not declared or p.get('version') not in declared or p.get('path') != (base / str(p.get('version'))).as_posix(): errors.append('提案路径或版本归属无效: ' + ident)
            for version in declared:
                folder = directory / version
                if not folder.is_dir() or not any(q.is_file() for q in folder.rglob('*')): errors.append('提案版本无实际文件: ' + ident)
        if status not in {'pending_archive','candidate','in_research','accepted_research','formal'}: errors.append('提案状态无效: ' + ident)
    errors.extend(_prospective_versions(data, root, historical, optional, text))
    for base in expected.keys() | optional.keys():
        directory = root / base
        actual = {q.name for q in directory.iterdir() if q.is_dir()} if directory.is_dir() else set()
        required = expected.get(base, set())
        if not required <= actual <= required | optional.get(base, set()):
            errors.append('提案版本登记不一致: ' + Path(base).name)
    roots = ([root/'modules/IRRM/extensions/JIRRM/research/proposals']
             + [root/'modules'/s/'research/proposals' for s in MODULES]
             + [root/'research'/s/'proposals' for s in MODULES | {'JIRRM'}])
    for base in roots:
        if base.exists():
            for folder in base.rglob('R-*'):
                if folder.is_dir() and re.fullmatch(r'R-[A-Z0-9]+-\d{3}', folder.name) and folder.relative_to(root).as_posix() not in expected and folder.relative_to(root).as_posix() not in optional:
                    errors.append('提案未登记或目录归属错误: ' + str(folder.relative_to(root)))
    return errors


def _formal_path(root, path, directory):
    if not isinstance(path, str) or not path.startswith(directory + '/'):
        return None
    if '\\' in path or '..' in Path(path).parts:
        return None
    try:
        resolved = (root / path).resolve(strict=True)
    except (OSError, ValueError, RuntimeError):
        return None
    return resolved if resolved.is_relative_to(root.resolve() / directory) else None


def check_formal(data, root):
    errors = []
    records = data.get('formal_results', [])
    proposal_map = {p.get('id'):p for p in data.get('proposals', [])}
    module_map = {m.get('series'):m for m in data.get('modules', [])}
    ids, registered = set(), set()
    for result in records:
        ident, owner = result.get('id',''), result.get('module','')
        if not re.fullmatch(r'F-'+re.escape(owner)+r'-\d{3}', ident) or ident in ids: errors.append('正式成果编号无效或重复: ' + ident)
        ids.add(ident)
        folder = 'modules/IRRM/extensions/JIRRM' if owner == 'JR' else f'modules/{owner}'
        directory = folder + '/formal'
        result_path = result.get('path','')
        resolved_result = _formal_path(root, result_path, directory)
        if owner not in module_map or resolved_result is None: errors.append('正式成果路径或模块无效: ' + ident)
        if not re.fullmatch(r'v\d+\.\d+(?:\.\d+)?', result.get('module_version','')): errors.append('模块版本无效: ' + ident)
        proposal = proposal_map.get(result.get('proposal'), {})
        source_version = result.get('proposal_version')
        if (proposal.get('series') != owner or proposal.get('status') == 'pending_archive'
            or source_version not in proposal.get('versions', [])
            or (source_version == proposal.get('version') and proposal.get('status') not in {'accepted_research','formal'})):
            errors.append('正式成果来源研究无效或未验收: ' + ident)
        source_review = result.get('source_review') or {}
        if (not isinstance(source_review, dict) or source_review.get('status') != 'accepted'
            or source_review.get('proposal') != result.get('proposal') or source_review.get('version') != source_version
            or not all(source_review.get(k) for k in ('path','actor','date','scope'))
            or not _file(root, source_review.get('path')) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', source_review.get('date',''))):
            errors.append('正式成果来源审议依据不完整或版本不符: ' + ident)
        decision = result.get('decision') or {}
        if not isinstance(decision, dict) or decision.get('status') != 'approved' or not all(decision.get(k) for k in ('id','actor','date','scope','path')) or not _module_review_file(root, decision.get('path'), folder+'/reviews') or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', decision.get('date','')): errors.append('正式成果发布裁定不完整: ' + ident)
        baseline = result.get('baseline') or {}
        deps = result.get('dependencies')
        if not result.get('scope') or not isinstance(deps, list) or not deps or not isinstance(baseline, dict) or not all(baseline.get(k) for k in ('commit','path','version','proposal','scope')): errors.append('正式成果基线、依赖或范围不完整: ' + ident)
        else:
            for dep in [baseline, *deps]:
                if not isinstance(dep, dict) or not all(dep.get(k) for k in ('commit','path','version','proposal','scope')) or not re.fullmatch(r'[0-9a-f]{40}', dep.get('commit','')) or dep.get('proposal') not in proposal_map and dep.get('proposal') != 'historical-framework' or subprocess.run(['git','cat-file','-e',dep.get('commit','')+':'+dep.get('path','')],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode: errors.append('正式成果依赖无效: ' + ident)
        files = result.get('files', [])
        if not isinstance(files, list) or not files: errors.append('正式成果文件清单缺失: ' + ident); continue
        for entry in files:
            path = entry.get('path','')
            if path in registered: errors.append('正式成果文件重复登记: ' + path)
            registered.add(path)
            resolved_file = _formal_path(root, path, directory)
            if (resolved_result is None or resolved_file is None or not resolved_file.is_file()
                or not (path == result_path or path.startswith(result_path.rstrip('/')+'/'))
                or not resolved_file.is_relative_to(resolved_result)):
                errors.append('正式成果文件路径无效: ' + path)
                continue
            if hashlib.sha256(resolved_file.read_bytes()).hexdigest() != entry.get('sha256'): errors.append('正式成果摘要不匹配: ' + path)
    for path in (root/'modules').glob('**/formal/**/*'):
        if path.is_file() and path.relative_to(root).as_posix() not in registered: errors.append('formal 文件未登记: ' + str(path.relative_to(root)))
    return errors


def same_repository_pr(payload, head, base, repository):
    """核对 CI 环境标识和事件中的源、目标仓库与引用。"""
    repo = payload.get('repository') or {}
    pr_data = payload.get('pull_request') or {}
    if not repository or repo.get('full_name') != repository:
        return False
    repo_id = repo.get('id')
    if type(repo_id) is not int or repo_id <= 0:
        return False
    for side, ref in (('head', head), ('base', base)):
        info = pr_data.get(side) or {}
        member = info.get('repo') or {}
        member_id = member.get('id')
        if (info.get('ref') != ref or type(member_id) is not int or member_id != repo_id
                or member.get('full_name') != repository):
            return False
    return True


def _jirrm_release_ref(ref):
    m = re.fullmatch(r'release/v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', ref)
    return bool(m and tuple(map(int, m.groups())) > (0, 0, 4))


def _jirrm_legacy_task_ref(ref):
    return bool(re.fullmatch(r'JR0[1-6]/[^/\s]+', ref)
                or re.fullmatch(r'IRRM/[^/\s]*JR0[1-6][^/\s]*', ref))


def _jirrm_route_kind(head, base):
    if head == JIRRM_BOOTSTRAP_BRANCH:
        return 'bootstrap' if base == JIRRM_DEV else 'deny'
    if head == JIRRM_PUBLIC_SYNC_BRANCH:
        return 'sync-merge' if base == JIRRM_DEV else 'deny'
    if (head, base) == ('main', JIRRM_DEV):
        return 'sync'
    if head != JIRRM_DEV and re.fullmatch(r'(?:JIRRM|JR0[1-6])/[^/\s]+', head) and base == JIRRM_DEV:
        return 'module'
    if head == JIRRM_DEV and _jirrm_release_ref(base):
        return 'release'
    if _jirrm_legacy_task_ref(head) and base == 'IRRM/dev':
        return 'legacy'
    if (head.startswith('JIRRM/') or base.startswith('JIRRM/')
            or re.match(r'JR0[1-6]/', head) or _jirrm_legacy_task_ref(head)):
        return 'deny'
    return None


def _jirrm_safe_path(path, prefix=''):
    return (isinstance(path, str) and bool(path) and '\\' not in path and ':' not in path
            and not any(ord(c) < 32 or ord(c) == 127 for c in path)
            and not any(p in {'', '.', '..'} for p in path.split('/'))
            and (not prefix or path.startswith(prefix) and len(path) > len(prefix)))


def _jirrm_touched_path(path):
    if not isinstance(path, str):
        return False
    folded = path.casefold()
    return any(folded == prefix.rstrip('/').casefold() or folded.startswith(prefix.casefold())
               for prefix in (JIRRM_DIRECTORY, JIRRM_LEGACY_DIRECTORY))


def _other_module_task_route(head, base):
    # Only ordinary module-local PRs; main→dev and historical dev→release
    # keep their existing public-sync/integration rules.
    owner = head.split('/')[0]
    return owner in MODULES and '/' in head and head != owner + '/dev' and base == owner + '/dev'


def valid_branch_path(head, base, *, pr=None, state=None, changed=None,
                      exceptions=None, root=ROOT, same_repository=False, reviewed_entries_verified=False,
                      new_governance_documents_verified=False, mqg_ci_verified=False,
                      validation_main_sync_verified=False, v004_sync_verified=False, directory_migration_verified=False,
                      jirrm_route_verified=False, jirrm_wrong_owner=False, module_public_sync_verified=False,
                      eng_admission_share_verified=False, stage3_sync_verified=False):
    if not head or not base or head.endswith('/') or base.endswith('/'): return False
    # Root identity instructions must first enter main via the exact reviewed
    # governance route, not a generic release or unrelated direct-main route.
    # Subsequent public main->dev synchronization retains its existing policy.
    if (base == 'main' and head != GOVERNANCE_DOCUMENTATION_HEAD
            and changed is not None and set(changed) & REVIEWED_AGENTS_IDENTITY_BLOBS.keys()):
        return False
    if (head, base) == ENG_ADMISSION_SHARE_ROUTE:
        return (same_repository is True and type(pr) is int and pr > 0 and state == 'open'
                and eng_admission_share_verified is True and set(changed or ()) == set(ENG_ADMISSION_SHARE_BLOBS))
    if (head, base) in STAGE3_SYNC_REVOKED_ROUTES:
        return False
    if (head, base) in STAGE3_SYNC_ROUTES:
        return (same_repository is True and type(pr) is int and pr > 0 and state == 'open'
                and bool(changed) and stage3_sync_verified is True)
    if (head, base) in MODULE_PUBLIC_SYNC_RULES or (head,base) in P0_PROSPECTIVE_SYNC_ROUTES:
        return (same_repository is True and type(pr) is int and pr > 0 and state == 'open'
                and bool(changed) and module_public_sync_verified is True)
    route = _jirrm_route_kind(head, base)
    if route is not None:
        authentic = (same_repository is True and type(pr) is int and pr > 0
                     and state == 'open' and bool(changed) and jirrm_route_verified is True)
        if not authentic or route == 'deny':
            return False
        if route == 'legacy':
            return JIRRM_CUTOVER_ANCHOR is None and all(
                _jirrm_safe_path(p, JIRRM_LEGACY_DIRECTORY) for p in changed)
        if not re.fullmatch(r'[0-9a-f]{40}', JIRRM_GOVERNANCE_ANCHOR or ''):
            return False
        if route == 'bootstrap' and JIRRM_CUTOVER_ANCHOR is not None:
            return False
        if route in {'module', 'release', 'sync-merge'} and not re.fullmatch(r'[0-9a-f]{40}', JIRRM_CUTOVER_ANCHOR or ''):
            return False
        return all(_jirrm_safe_path(p, '' if route in {'sync', 'bootstrap', 'sync-merge'} else JIRRM_DIRECTORY) for p in changed)
    if jirrm_wrong_owner or (_other_module_task_route(head, base)
            and changed and any(_jirrm_touched_path(p) for p in changed)):
        return False
    if directory_migration_verified is True:
        return ((head, base) == ('governance/integration', 'main') and same_repository is True
                and type(pr) is int and pr > 0 and state == 'open' and bool(changed))
    if changed is not None and set(changed) & NEW_GOVERNANCE_DOCUMENTS:
        if not (same_repository is True and type(pr) is int and pr > 0 and state == 'open'
                and new_governance_documents_verified is True):
            return False
    if (head, base) in {('CORE/dev', 'governance/integration'), ('governance/integration', 'main')}:
        if changed is not None and set(changed) & _full_only_governance_entry_paths():
            scope = _reviewed_governance_scope(changed)
            return (same_repository is True and type(pr) is int and pr > 0 and state == 'open'
                    and reviewed_entries_verified is True and scope is not None
                    and (not _signed_one_use_scope(scope)
                         or (head, base) == ('governance/integration', 'main')))
        return changed is None or bool(changed) and all(p in GOVERNANCE_INTEGRATION_FILES for p in changed)
    if (head, base) == V004_SYNC_ROUTE:
        return (same_repository is True and type(pr) is int and pr > 0 and state == 'open'
                and bool(changed) and v004_sync_verified is True)
    if head.startswith('research-validation/') or base.startswith('research-validation/'):
        authentic = same_repository is True and type(pr) is int and pr > 0 and state == 'open'
        if not authentic or not changed:
            return False
        if (head, base) == ('main', RESEARCH_VALIDATION_DEV):
            return True
        if (head, base) == (RESEARCH_VALIDATION_SYNC_MAIN, RESEARCH_VALIDATION_DEV):
            return validation_main_sync_verified is True
        if (re.fullmatch(r'research-validation/[^/\s]+', head)
                and head != RESEARCH_VALIDATION_DEV and base == RESEARCH_VALIDATION_DEV
                or head == RESEARCH_VALIDATION_DEV and re.fullmatch(r'release/v\d+\.\d+\.\d+', base)):
            return all(_research_validation_file(path) for path in changed)
        return False
    if (base == 'main' and re.fullmatch(r'ci/[^/\s]+', head)
            and same_repository is True and type(pr) is int and pr > 0 and state == 'open' and changed):
        paths = set(changed)
        if head == MQG_LQC_SHADOW_BRANCH or MQG_LQC_SHADOW_WORKFLOW in paths:
            return (head == MQG_LQC_SHADOW_BRANCH and mqg_ci_verified is True
                    and paths == {MQG_LQC_SHADOW_WORKFLOW})
        if MQG_ENG_ENTRY in paths:
            return mqg_ci_verified is True and paths == MQG_REF_MIGRATION_PATHS
        return (paths <= CI_MAIN_WORKFLOWS
                and (not paths & MQG_CANONICAL_WORKFLOWS or mqg_ci_verified is True))
    if (head, base) == ('main', 'release/v0.0.1'):
        return same_repository is True and type(pr) is int and pr > 0 and state == 'open' and bool(changed)
    if re.fullmatch(r'release/v\d+\.\d+\.\d+', head) and base == 'main': return True
    if head == 'main' and base in {s+'/dev' for s in MODULES}: return True
    if re.fullmatch(r'release/v\d+\.\d+\.\d+',base) and head in {s+'/dev' for s in MODULES}: return True
    prefix = head.split('/')[0]
    owner = prefix  # JR aliases use the verified narrow route above.
    if '/' in head and head != owner+'/dev' and owner in MODULES and base == owner+'/dev': return True
    for ex in exceptions or []:
        approval = ex.get('approval') or {}
        authorized = (ex.get('status') == 'pending_review' or (ex.get('status') == 'authorized' and isinstance(approval, dict) and approval.get('status') == 'approved' and all(approval.get(k) for k in ('id','actor','date','scope','path')) and bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', approval.get('date',''))) and _file(root, approval.get('path'))))
        if (ex.get('pr') == pr and ex.get('head') == head and ex.get('base') == base
            and state == 'open' and ex.get('expires') == 'pr_closed'
            and authorized and ex.get('evidence')
            and (root / ex['evidence']).is_file() and changed
            and all(not Path(p).is_absolute() and '..' not in Path(p).parts and '\\' not in p and any(fnmatch.fnmatchcase(p, pattern) for pattern in ex.get('paths', [])) for p in changed)):
            return True
    return False


def _stage3_branch_map(root, tree, owner, ref, *, exact_targets=False):
    name = f'governance/structure-migration-stage3-sync-{owner}.json'
    obj = tree.get(name)
    expected = STAGE3_SYNC_MAP_DIGESTS.get(owner,'')
    if not obj or obj[:2] != ('100644','blob') or not re.fullmatch(r'[0-9a-f]{64}',expected):
        raise ValueError('分支历史映射未独立锁定: '+owner)
    raw = _gate_git(root,'cat-file','blob',obj[2])
    if hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError('分支历史映射摘要不符: '+owner)
    doc=json.loads(raw)
    source=STAGE3_SYNC_HISTORY_BASES[owner]
    if (doc.get('schema')!='m-ria-stage3-branch-sync-1' or doc.get('branch')!=owner+'/dev'
            or doc.get('source_commit')!=source or not _jirrm_ancestor(root,source,ref)):
        raise ValueError('分支历史映射来源或祖先不符: '+owner)
    if not isinstance(doc.get('entries'),list):
        raise ValueError('分支历史映射条目不合法: '+owner)
    old_tree=_gate_tree(root,source)
    mapping={}
    seen=set()
    immutable={}
    sha_cache={}
    def object_hash(entry):
        sha=entry[2]
        if sha not in sha_cache:
            sha_cache[sha]=hashlib.sha256(_gate_git(root,'cat-file','blob',sha)).hexdigest()
        return sha_cache[sha]
    for row in doc['entries']:
        old,new=row['old_path'],row['new_path']
        if (not _stage3_path(old) or not _stage3_path(new)
                or new.split('/')[0] not in STAGE3_ROOTS
                or row.get('source_commit')!=source or old in mapping
                or unicodedata.normalize('NFC',new).casefold() in seen):
            raise ValueError('分支历史映射路径不唯一或非法: '+str(old))
        before=(row['source_mode'],'blob',row['source_git_blob'])
        after=(row['target_mode'],'blob',row['target_git_blob'])
        if (before[:2] not in {('100644','blob'),('100755','blob')}
                or after[:2] not in {('100644','blob'),('100755','blob')}
                or old_tree.get(old)!=before or object_hash(before)!=row['source_sha256']
                or object_hash(after)!=row['target_sha256']
                or exact_targets and tree.get(new)!=after):
            raise ValueError('分支历史映射对象或摘要不符: '+old)
        mapping[old]=new
        seen.add(unicodedata.normalize('NFC',new).casefold())
        # Only exact, still-unchanged historical objects get original
        # coordinates. Mutable or subsequently edited reading editions must
        # use valid current paths and do not inherit a historical exception.
        if before==after and tree.get(new)==after:
            immutable[new]=old
    return old_tree,mapping,immutable


def _historical_markdown_context(root, tree):
    if STAGE3_MAP not in tree:
        return None
    mapping = _stage3_frozen_mapping(root, tree)
    old_tree = _gate_tree(root, DIRECTORY_MIGRATION_PHASE3_ANCHOR)
    from engineering.baseline_anchor import SOURCE
    original = _gate_tree(root, SOURCE)
    # Two immutable historical JR01 reports were relocated from modules; the
    # remaining historical navigation stubs are live text and must use new links.
    for path, obj in old_tree.items():
        if path.startswith('modules/IRRM/research/M5E-JR01/') and obj[1] == 'blob':
            candidate = 'research/JIRRM/reviews/technical/' + path.rsplit('/',1)[1]
            if tree.get(candidate) == obj:
                mapping[path] = candidate
    sources = {new: old for old, new in mapping.items()}
    overrides = {}
    head = _gate_git(root,'rev-parse','HEAD').decode('ascii').strip()
    for owner in STAGE3_SYNC_HISTORY_BASES:
        name=f'governance/structure-migration-stage3-sync-{owner}.json'
        if name not in tree:
            continue
        prior, local_map, immutable = _stage3_branch_map(root,tree,owner,head)
        for new,old in immutable.items():
            if new in sources and sources[new]!=old:
                raise ValueError('分支历史来源坐标冲突: '+new)
            sources[new]=old
            overrides[new]=(prior,local_map)
    return sources, mapping, old_tree, original, overrides


def _historical_link(root, source, path, context):
    sources, mapping, previous, original, *extra = context
    name = source.relative_to(root).as_posix()
    old = sources.get(name)
    if extra and name in extra[0]:
        previous,local = extra[0][name]
        mapping = mapping | local

    if old is None:
        return None
    target = posixpath.normpath(posixpath.join(posixpath.dirname(old), path)) if path else old
    if target == '..' or target.startswith('../') or target.startswith('/') or '\\' in target:
        return None
    # Prefer the exact relocated original, then the historical Git object.
    # Do not silently treat a nonexistent historical link as valid.
    obj = previous.get(target) or original.get(target)
    if target in mapping and (root/mapping[target]).is_file():
        # A different reading edition must not displace the actual old
        # historical blob or anchor. Match raw object bytes when present.
        dest = root/mapping[target]
        if obj is None or (obj[1]=='blob' and
            hashlib.sha256(dest.read_bytes()).digest()==hashlib.sha256(
                _gate_git(root,'cat-file','blob',obj[2])).digest()):
            return 'path', dest
    if obj is not None:
        return 'object', obj
    return None


def check_markdown_text(text, source, root, history=None):
    errors = []
    text = re.sub(r'```.*?```', '', text, flags=re.S)
    for target in re.findall(r'(?<!!)\]\(([^)]+)\)', text):
        target = target.strip().split()[0].strip('<>')
        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc: continue
        path = unquote(parsed.path)
        destination = source.parent / path if path else source
        history_target = _historical_link(root, source, path, history) if history is not None else None
        if history_target and history_target[0] == 'path':
            destination = history_target[1]
        historical_obj = history_target[1] if history_target and history_target[0] == 'object' else None
        if historical_obj is None and not destination.resolve().is_relative_to(root.resolve()):
            errors.append(f'{source.relative_to(root)}: 目标越界: {target}')
        elif not destination.exists() and historical_obj is None:
            errors.append(f'{source.relative_to(root)}: 目标不存在: {target}')
        elif parsed.fragment and ((historical_obj and historical_obj[1] == 'blob' and
                                  (path or source.name).endswith('.md'))
                                  or destination.is_file() and destination.suffix.lower() == '.md'):
            content = (_gate_git(root, 'cat-file', 'blob', historical_obj[2]).decode('utf-8', errors='replace')
                       if historical_obj else destination.read_text(encoding='utf-8', errors='replace'))
            content = re.sub(r'```.*?```', '', content, flags=re.S)
            anchors = set(re.findall(r'(?:id|name)=[\"\']([^\"\']+)', content))
            counts = {}
            for heading in re.findall(r'^#{1,6}\s+(.+?)\s*#*$', content, re.M):
                heading = re.sub(r'<[^>]*>', '', heading).lower().replace('\u3000', '')
                slug = re.sub(r'[^\w\- ]', '', heading).replace(' ', '-')
                count = counts.get(slug, 0)
                counts[slug] = count + 1
                anchors.add(slug if count == 0 else f'{slug}-{count}')
            if unquote(parsed.fragment) not in anchors:
                errors.append(f'{source.relative_to(root)}: 锚点不存在: {target}')
    return errors


# A document path allowlist never changes the separate branch-admission policy.
GOVERNANCE_DOCUMENTATION_FILES = frozenset({
    MAE_GOVERNANCE_DOC, VALIDATION_STRATEGY_DOC, DOCUMENTATION_INDEX,
    'CONTRIBUTING.md', 'docs/governance.md', 'docs/governance/branch-inventory.md',
    'docs/governance/development.md', 'docs/governance/review-management.md',
    'docs/governance/proposal-management.md', 'engineering/GOVERNANCE.md',
    # Same-document canonical destinations. The moved series/proposals retain their
    # separate exact transition requirement; not ordinary documentation paths.
    'governance/README.md', 'governance/branch-inventory.md', 'governance/development.md',
    'governance/review-management.md', 'governance/proposal-management.md',
    'governance/quality-gates.md', 'governance/mae.md', 'governance/research-validation.md',
})
# Exact governance admission; the one-use reviewed group is checked outside this path set.
GOVERNANCE_INTEGRATION_FILES = GOVERNANCE_DOCUMENTATION_FILES | frozenset({
    'docs/governance/branch-management.md', 'engineering/governance_check.py',
    'engineering/governance_test.py', 'engineering/governance_registry.json',
    'governance/branch-management.md', 'governance/governance_registry.json',
})
# Only the already-admitted integration branch can enter this lane today.
GOVERNANCE_DOCUMENTATION_HEAD = 'governance/integration'
DOCUMENTATION_COMMIT_LIMIT = 100


def _gate_git(root, *args):
    return subprocess.run(['git', *args], cwd=root, check=True, capture_output=True, timeout=30).stdout


def _gate_git_list(root, *args):
    raw = _gate_git(root, *args)
    if raw and not raw.endswith(b'\0'):
        raise ValueError('Git 路径响应未完整结束')
    return [item.decode('utf-8') for item in raw.split(b'\0')[:-1]]


def _gate_tree(root, sha):
    result = {}
    for entry in _gate_git_list(root, 'ls-tree', '-r', '-t', '-z', '--full-tree', sha):
        header, path = entry.split('\t', 1)
        mode, kind, oid = header.split()
        if path in result or not re.fullmatch(r'[0-9a-f]{40}', oid):
            raise ValueError('Git 树响应不一致')
        result[path] = (mode, kind, oid)
    return result


def _mqg_workflow_family(tree):
    present = tree.keys() & (MQG_LEGACY_WORKFLOWS | MQG_CANONICAL_WORKFLOWS)
    if (present not in (MQG_LEGACY_WORKFLOWS, MQG_CANONICAL_WORKFLOWS)
            or tree.keys() & MQG_LEGACY_YAML_ALIASES
            or any(tree[path][:2] != ('100644', 'blob') for path in present)):
        return None
    return present


def _trusted_mqg_workflows_match(base, merge, executing):
    paths = _mqg_workflow_family(base)
    return bool(paths and all(_mqg_workflow_family(tree) == paths
                              and all(tree[path] == base[path] for path in paths)
                              for tree in (merge, executing)))


def _mqg_ci_tree_pair_matches(before, after, paths):
    first, last = _mqg_workflow_family(before), _mqg_workflow_family(after)
    if not first or not last:
        return False
    if MQG_LQC_SHADOW_WORKFLOW in paths:
        reviewed = ('100644', 'blob', MQG_LQC_SHADOW_BLOB)
        pair = (before.get(MQG_LQC_SHADOW_WORKFLOW), after.get(MQG_LQC_SHADOW_WORKFLOW))
        return (paths == {MQG_LQC_SHADOW_WORKFLOW} and first == last == MQG_CANONICAL_WORKFLOWS
                and all(before[p] == after[p] for p in first)
                and pair in {(None, reviewed), (reviewed, None),
                             (reviewed, ('100644', 'blob', MQG_LQC_SCOPE_BLOB)),
                             (('100644', 'blob', MQG_LQC_SCOPE_BLOB),
                              ('100644', 'blob', MQG_LQC_ACCOUNT_RENAME_BLOB))})
    if MQG_ENG_ENTRY not in paths:
        return paths <= CI_MAIN_WORKFLOWS
    if paths != MQG_REF_MIGRATION_PATHS or first == last:
        return False
    old, new = MQG_ENG_ENTRY_BLOBS
    if first == MQG_CANONICAL_WORKFLOWS:
        old, new = new, old
    return (before.get(MQG_ENG_ENTRY) == ('100644', 'blob', old)
            and after.get(MQG_ENG_ENTRY) == ('100644', 'blob', new))


def _mqg_ci_pr_matches(root, event, changed):
    base, head, merge, common, declared, applied = _checked_out_pr_changes(root, event)
    if not declared or declared != applied or declared != set(changed):
        return False
    trees = {}

    def tree(sha):
        if sha not in trees:
            trees[sha] = _gate_tree(root, sha)
        return trees[sha]

    original, previous, source, actual = map(tree, (common, base, head, merge))
    plain = ('100644', 'blob')
    if not (_mqg_ci_tree_pair_matches(original, source, declared)
            and _mqg_ci_tree_pair_matches(previous, actual, applied)
            and all(source.get(path) == actual.get(path)
                    and all(path not in t or t[path][:2] == plain
                            for t in (original, previous, source, actual))
                    for path in declared)):
        return False

    allowed = MQG_LEGACY_WORKFLOWS | MQG_CANONICAL_WORKFLOWS | (declared & {MQG_ENG_ENTRY})
    commits = _gate_git(root, 'rev-list', '--max-count=101',
                        f'{common}..{head}').decode('ascii').splitlines()
    if not commits or len(commits) > 100:
        return False
    if declared == {MQG_LQC_SHADOW_WORKFLOW}:
        # First-stage rollout and rollback cannot hide another source commit.
        return (event['pull_request'].get('draft') is False and common == base and commits == [head]
                and _gate_git(root, 'rev-list', '--parents', '-n', '1', head).decode('ascii').split()
                == [head, base])
    diff_args = ('diff', '--no-ext-diff', '--no-renames', '--ignore-submodules=none', '--name-only', '-z')
    for sha in commits:
        # Net source changes conceal edits reverted by a later source commit.
        parents = _gate_git(root, 'rev-list', '--parents', '-n', '1', sha).decode('ascii').split()
        if len(parents) < 2 or parents[0] != sha:
            return False
        for parent in parents[1:]:
            paths = set(_gate_git_list(root, *diff_args, parent, sha))
            if not paths <= allowed:
                return False
            if not paths:
                continue
            before, after = tree(parent), tree(sha)
            if any(path in t and t[path][:2] != plain for path in paths for t in (before, after)):
                return False
            if (MQG_ENG_ENTRY in paths and
                    (before.get(MQG_ENG_ENTRY), after.get(MQG_ENG_ENTRY)) !=
                    (original[MQG_ENG_ENTRY], source[MQG_ENG_ENTRY])):
                return False
    return True


def _reviewed_entry_edit_matches(before, after, paths, scope):
    return set(paths) == scope.keys() and all(
        before.get(path) == (None if previous is None else ('100644', 'blob', previous))
        and after.get(path) == ('100644', 'blob', current)
        for path, (previous, current) in scope.items())


def _trial_merge_changes(root, base, head, merge):
    if not all(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha)
               for sha in (base, head, merge)):
        raise ValueError('PR 缺少固定提交 ID')
    if _gate_git(root, 'rev-list', '--parents', '-n', '1', merge).decode('ascii').split() != [
            merge, base, head]:
        raise ValueError('试合并提交不是准确基线与 PR head 的双亲')
    common = _gate_git(root, 'merge-base', '--all', base, head).decode('ascii').splitlines()
    if len(common) != 1:
        raise ValueError('PR 没有唯一可核验的共同基线')
    diff_args = ('diff', '--no-ext-diff', '--no-renames', '--ignore-submodules=none', '--name-only', '-z')
    declared = set(_gate_git_list(root, *diff_args, common[0], head))
    applied = set(_gate_git_list(root, *diff_args, base, merge))
    return common[0], declared, applied


def _checked_out_pr_changes(root, event):
    pr = event['pull_request']
    base, head = (pr[side]['sha'] for side in ('base', 'head'))
    merge = os.environ.get('GITHUB_SHA')
    if not merge or _gate_git(root, 'rev-parse', 'HEAD').decode('ascii').strip() != merge:
        raise ValueError('当前 checkout 与 PR 试合并提交不符')
    common, declared, applied = _trial_merge_changes(root, base, head, merge)
    return base, head, merge, common, declared, applied


def _ricm_specific_paths():
    # Registry edits alone still use ordinary governance.
    return set(REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS) - {'engineering/governance_registry.json'}


def _source_history_touches_ricm(root, common, head):
    return _source_history_touches_paths(root, common, head, _ricm_specific_paths())


_PROSPECTIVE_REGISTRY_PATH = 'governance/governance_registry.json'


def _prospective_field_at(root, sha):
    entry = _gate_tree(root, sha).get(_PROSPECTIVE_REGISTRY_PATH)
    if entry is None:
        return (False, None)
    if entry[:2] != ('100644', 'blob'):
        raise ValueError('前瞻登记必须为普通文件')
    return _prospective_field_from_blob(root, entry[2])


def _prospective_field_from_blob(root, oid):
    def unique_pairs(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError('登记 JSON 存在重复键')
            obj[key] = value
        return obj
    def reject_constant(value):
        raise ValueError('登记 JSON 非有限数值: ' + value)
    data = json.loads(_gate_git(root, 'cat-file', 'blob', oid), object_pairs_hook=unique_pairs,
                      parse_constant=reject_constant)
    if not isinstance(data, dict):
        raise ValueError('登记 JSON 须为对象')
    if 'prospective_proposals' not in data:
        return (False, None)
    return (True, json.dumps(data['prospective_proposals'], sort_keys=True, separators=(',', ':')))


def _prospective_revision_values(root, scope):
    old_oid, new_oid = scope[_PROSPECTIVE_REGISTRY_PATH]
    previous, revised = (_prospective_field_from_blob(root, oid) for oid in (old_oid, new_oid))
    if scope is REVIEWED_PROSPECTIVE_PATH_REPAIR_BLOBS:
        scopes = _prospective_record_scopes()
        if len(scopes) != 3:
            return ()
        second = _prospective_revision_values(root, scopes[1])
        original = _prospective_stage3_field(root, second[-1]) if second else (False, None)
        expected = REVIEWED_PROSPECTIVE_PATH_REPAIR_VERSIONS
    else:
        original = _prospective_field_from_blob(
            root, REVIEWED_PROSPECTIVE_RECORD_BLOBS[_PROSPECTIVE_REGISTRY_PATH][1])
        expected = REVIEWED_PROSPECTIVE_REVISION_VERSIONS
    if not original[0] or previous != original or not revised[0]:
        return ()
    before, after = json.loads(previous[1]), json.loads(revised[1])
    if (not isinstance(before, list) or not isinstance(after, list) or not expected
            or len(after) != len(before) + len(expected)
            or json.dumps(after[:len(before)], sort_keys=True, separators=(',', ':')) != previous[1]):
        return ()
    appended = after[len(before):]
    if (any(not isinstance(row, dict) or row.get('status') != 'candidate'
            or row.get('activation_status') != 'not_started'
            or 'candidate_commit' not in row or row['candidate_commit'] is not None for row in appended)
            or tuple((row.get('id'), row.get('version')) for row in appended) != expected):
        return ()
    if scope is REVIEWED_PROSPECTIVE_PATH_REPAIR_BLOBS:
        # Exact candidate metadata must inherit the previous last row,
        # retaining the migrated or unarchived predecessor paths exactly.
        for row in appended:
            ident, version = row['id'], row['version']
            series, target, _, canonical_prior = _PROSPECTIVE_REVISIONS[(ident, version)]
            predecessor = [old for old in before if old.get('id') == ident
                           and old.get('version') == canonical_prior[-1]]
            _, canonical = _proposal_roots(ident, series)
            if len(predecessor) != 1 or set(row) != _PROSPECTIVE_FIELDS:
                return ()
            old = predecessor[0]
            if (row['series'] != series or row['target_branch'] != target
                    or row['path'] != (canonical/version).as_posix()
                    or row['governance_decision'] != 'RES-001.01'
                    or row['previous_versions'] != [*old['previous_versions'],
                        {'version':old['version'], 'path':old['path']}]
                    or not isinstance(row['proposal_sha256'], str)
                    or not re.fullmatch(r'[0-9a-f]{64}', row['proposal_sha256'])):
                return ()
    # The prior field parser refuses duplicate keys and non-finite values.
    # Preserve every other historical registry member, not just the rows.
    old_registry, new_registry = (json.loads(_gate_git(root, 'cat-file', 'blob', oid))
                                  for oid in (old_oid, new_oid))
    old_registry.pop('prospective_proposals')
    new_registry.pop('prospective_proposals')
    if (json.dumps(old_registry, sort_keys=True, separators=(',', ':'))
            != json.dumps(new_registry, sort_keys=True, separators=(',', ':'))):
        return ()
    return previous, revised


def _prospective_stage3_field(root, previous):
    # Only the actual reviewed Stage3 merge and both exact governance blobs
    # can bridge the historical field to its already migrated public value.
    tree = _gate_tree(root, PROSPECTIVE_STAGE3_ANCHOR)
    if any(tree.get(p) != ('100644', 'blob', oid)
           for p, oid in PROSPECTIVE_STAGE3_BLOBS.items()):
        return False, None
    migrated = _prospective_field_at(root, PROSPECTIVE_STAGE3_ANCHOR)
    if (not previous[0] or not migrated[0]
            or _stage3_prospective_semantic_field(previous, {})
            != _stage3_prospective_semantic_field(migrated, tree, current=True)):
        return False, None
    # Semantic equality alone is insufficient: a legacy predecessor moves
    # only when the canonical directory actually exists in this migration
    # tree; known canonical predecessors stay canonical. Unarchived legacy
    # paths are retained exactly, never rewritten by guesswork.
    expected = json.loads(previous[1])
    for row in expected:
        legacy, canonical = _proposal_roots(row['id'], row['series'])
        for prior in row['previous_versions']:
            old = (legacy/prior['version']).as_posix()
            new = (canonical/prior['version']).as_posix()
            if prior['path'] == old and tree.get(new, ())[:2] == ('040000','tree'):
                prior['path'] = new
    if json.dumps(expected, sort_keys=True, separators=(',', ':')) != migrated[1]:
        return False, None
    return migrated


def _prospective_path_repair_history_monotone(root, latest, chain):
    # An old approved field may survive on a stale branch before a true
    # public-parent synchronization. Permit only inheritance of an exact
    # approved field; reject every withdrawal, unknown value or new
    # source-created registration. The actual third append retains its
    # exact two-file transition and must be on public integration history.
    commits = _gate_git(root, 'rev-list', '--full-history', '--max-count=101',
                        f'{PROSPECTIVE_STAGE3_ANCHOR}..{latest}', '--',
                        _PROSPECTIVE_REGISTRY_PATH).decode('ascii').splitlines()
    if len(commits) > 100:
        return False
    scope = REVIEWED_PROSPECTIVE_PATH_REPAIR_BLOBS
    for sha in commits:
        edge = _gate_git(root,'rev-list','--parents','-n','1',sha).decode('ascii').split()
        if not edge or edge[0] != sha or len(edge) < 2:
            return False
        value = _prospective_field_at(root, sha)
        parents = [_prospective_field_at(root, parent) for parent in edge[1:]]
        if (value not in chain or any(previous not in chain or chain.index(previous) > chain.index(value)
                                      for previous in parents)):
            return False
        if all(previous == value for previous in parents):
            continue  # Ordinary source history, no change to the field.
        if len(parents) == 2 and value in parents:
            continue  # True public-parent inheritance, not a new registration.
        if (len(parents) != 1 or parents[0] != chain[-2] or value != chain[-1]):
            return False
        # Only the exact locked append on the actual public history is a
        # permitted single-parent transition; a module-side copy is not.
        touched = set(_gate_git_list(root,'diff','--no-ext-diff','--no-renames',
                                    '--ignore-submodules=none','--name-only','-z',edge[1],sha))
        if touched != scope.keys() or not _reviewed_entry_edit_matches(
                _gate_tree(root,edge[1]),_gate_tree(root,sha),touched,scope):
            return False
        # A persisted registration must not expire because ordinary public
        # work accumulates. Its event history is bounded above; ancestry
        # itself must be checked without an unrelated-commit count limit.
        public_edges = _gate_git(root,'rev-list','--first-parent','--parents',
                                  f'{PROSPECTIVE_STAGE3_ANCHOR}..{latest}').decode('ascii').splitlines()
        if not any(
                (row[0]==sha or len(row)==3 and row[1:]==[edge[1],sha])
                for row in (line.split() for line in public_edges)):
            return False
    return True


def _prospective_approved_chain(root, latest):
    absent = (False, None)
    original = _prospective_field_from_blob(
        root, REVIEWED_PROSPECTIVE_RECORD_BLOBS[_PROSPECTIVE_REGISTRY_PATH][1])
    public = _prospective_field_at(root, latest)
    if not original[0]:
        return ()
    stage3 = _jirrm_ancestor(root, PROSPECTIVE_STAGE3_ANCHOR, latest)
    if public == original and not stage3:
        return absent, original
    scopes = _prospective_record_scopes()
    if len(scopes) < 2 or not _jirrm_ancestor(root, JIRRM_CUTOVER_ANCHOR, latest):
        return ()
    values = _prospective_revision_values(root, scopes[1])
    if not values:
        return ()
    chain = (absent, *values)
    if not stage3:
        return chain if public == chain[-1] else ()
    migrated = _prospective_stage3_field(root, chain[-1])
    if not migrated[0]:
        return ()
    # Avoid duplicate positions in a historical field if no migration was
    # needed; the real reviewed Stage3 changed five predecessor paths.
    if migrated != chain[-1]:
        chain = (*chain, migrated)
    if public == chain[-1]:
        if len(scopes) == 3 and _ricm_record_consumed(root, latest, scopes[2]):
            return ()  # The third registration was already consumed and withdrawn.
        return chain
    if len(scopes) != 3:
        return ()
    repair = _prospective_revision_values(root, scopes[2])
    if (not repair or repair[0] != chain[-1] or public != repair[-1]
            or not _ricm_record_consumed(root, latest, scopes[2])
            or not _prospective_path_repair_history_monotone(root, latest, (*chain, repair[1]))):
        return ()
    return (*chain, repair[-1])


def _prospective_non_governance_pr_matches(root, event, merge, repository):
    # This field is owned by the one-use governance registration, not by
    # a module or release task. Trusted main history may be inherited, but
    # an independently edited/reverted field may not pass an ordinary route.
    pr = event['pull_request']
    base, head = (pr[side]['sha'] for side in ('base', 'head'))
    if not all(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha)
               for sha in (base, head, merge)):
        return False
    if (_gate_git(root, 'rev-parse', 'HEAD').decode('ascii').strip() != merge
            or _gate_git(root, 'rev-list', '--parents', '-n', '1', merge).decode('ascii').split()
                != [merge, base, head]):
        return False
    old, incoming, trial = (_prospective_field_at(root, sha) for sha in (base, head, merge))
    # base..head covers all source-only history, including criss-cross
    # release histories; never assume a single common ancestor here.
    commits = _gate_git(root, 'rev-list', '--full-history', '--max-count=101',
                        f'{base}..{head}', '--', _PROSPECTIVE_REGISTRY_PATH).decode('ascii').splitlines()
    if len(commits) > 100:
        return False
    edges = []
    for sha in commits:
        edge = _gate_git(root, 'rev-list', '--parents', '-n', '1', sha).decode('ascii').split()
        if not edge or edge[0] != sha or len(edge) < 2:
            return False
        value = _prospective_field_at(root, sha)
        parents = [(parent, _prospective_field_at(root, parent)) for parent in edge[1:]]
        if any(previous != value for _, previous in parents):
            edges.append((sha, value, parents))
    if not edges and trial == old:
        return True  # Ordinary historical registry editing remains unchanged.
    # Any actual field adoption needs an authenticated open same-repository
    # PR and the exact reviewed field already present in real public main.
    if (type(event.get('number')) is not int or event['number'] <= 0
            or pr.get('state') != 'open' or pr.get('draft') is not False
            or not same_repository_pr(event, pr['head']['ref'], pr['base']['ref'], repository)):
        return False
    latest = _gate_git(root, 'rev-parse', '--verify',
                       'refs/remotes/origin/main^{commit}').decode('ascii').strip()
    chain = _prospective_approved_chain(root, latest)
    if not chain:
        return False
    imported = False
    for sha, value, parents in edges:
        # Neither a hidden withdrawal nor an unknown field is ever admitted,
        # even when its final value is later restored.
        if value not in chain[1:] or any(previous not in chain or chain.index(previous) > chain.index(value)
                                        for _, previous in parents):
            return False
        actual_public = _jirrm_ancestor(root, sha, latest)
        # Published registrations traverse the exact adjacent transition.
        # A legitimate two-parent merge can inherit a later public value
        # from an existing main ancestor, including a stale branch sync.
        from_public_parent = (len(parents) == 2
                              and any(previous == value and _jirrm_ancestor(root, parent, latest)
                                      for parent, previous in parents))
        adjacent = all(chain.index(value) - chain.index(previous) <= 1 for _, previous in parents)
        if not from_public_parent and not (actual_public and adjacent):
            return False
        imported = True
    if trial != old:
        return (old in chain and incoming == trial and trial in chain[1:]
                and chain.index(trial) > chain.index(old)
                and (imported or _jirrm_ancestor(root, head, latest)))
    return True


def _source_history_touches_prospective(root, common, head):
    if _source_history_touches_paths(root, common, head,
                                    set(REVIEWED_PROSPECTIVE_RECORD_BLOBS) - {_PROSPECTIVE_REGISTRY_PATH}):
        return True
    commits = _gate_git(root, 'rev-list', '--full-history', '--max-count=101',
                        f'{common}..{head}', '--', _PROSPECTIVE_REGISTRY_PATH).decode('ascii').splitlines()
    if len(commits) > 100:
        raise ValueError('前瞻登记路径历史超出核验上限')
    for sha in commits:
        edge = _gate_git(root, 'rev-list', '--parents', '-n', '1', sha).decode('ascii').split()
        if not edge or edge[0] != sha or len(edge) < 2:
            raise ValueError('前瞻登记提交父边无法核对')
        candidate = _prospective_field_at(root, sha)
        if any(_prospective_field_at(root, parent) != candidate for parent in edge[1:]):
            return True
    return False


def _prospective_record_touched(root, common, head, base, merge):
    # The trial merge is independently bound, including changes not declared
    # by the source, and every source parent edge is checked for hidden edits.
    return (_source_history_touches_prospective(root, common, head)
            or _prospective_field_at(root, base) != _prospective_field_at(root, merge))


def _source_history_touches_paths(root, common, head, paths):
    paths = sorted(paths)
    # Path-limited full history visits every relevant unique source edge,
    # including a change that was later restored. Unrelated PR history is
    # not newly bounded; only the exact RICM-specific paths are inspected.
    commits = _gate_git(root, 'rev-list', '--full-history', '--max-count=101',
                        f'{common}..{head}', '--', *paths).decode('ascii').splitlines()
    if len(commits) > 100:
        raise ValueError('RICM 专用路径历史超出核验上限')
    for sha in commits:
        edge = _gate_git(root, 'rev-list', '--parents', '-n', '1', sha).decode('ascii').split()
        if not edge or edge[0] != sha or len(edge) < 2:
            raise ValueError('RICM 专用路径提交父边无法核对')
        for parent in edge[1:]:
            if _gate_git_list(root, 'diff', '--no-ext-diff', '--no-renames',
                              '--ignore-submodules=none', '--name-only', '-z',
                              parent, sha, '--', *paths):
                return True
    return False


def _ricm_record_consumed(root, base, scope):
    # A complete group already reachable in the trusted target history
    # cannot be replayed after a rollback or a merge that rearranges first
    # parents. Independent candidates not reachable from target do not count.
    commits = _gate_git(root, 'rev-list', '--full-history', '--max-count=101',
                        base, '--', *sorted(scope)).decode('ascii').splitlines()
    if len(commits) > 100:
        raise ValueError('RICM 一次性登记目标历史超出核验上限')
    for sha in commits:
        tree = _gate_tree(root, sha)
        if all(tree.get(path) == ('100644', 'blob', new) for path, (_, new) in scope.items()):
            return True
    return False


def _verified_ricm_record_commit_count(root, common, head, read_commit):
    commits = _gate_git(root, 'rev-list', '--max-count=101',
                        f'{common}..{head}').decode('ascii').splitlines()
    if not commits or len(commits) > 100:
        raise ValueError('提交清单为空或超出受核验上限')
    if not callable(read_commit):
        raise ValueError('缺少 GitHub 提交签名核验')
    for sha in commits:
        if not re.fullmatch(r'[0-9a-f]{40}', sha):
            raise ValueError('无效提交 ID')
        item = read_commit(sha)
        verification = (item.get('commit') or {}).get('verification') or {}
        if (item.get('sha') != sha or verification.get('verified') is not True
                or verification.get('reason') != 'valid'):
            raise ValueError('缺少 GitHub Verified 提交签名: ' + sha)
    return len(commits)


def _matches_full_only_governance_entries(root, base, head, merge, common, declared, applied):
    if declared != applied:
        return False
    before_source, after_source = _gate_tree(root, common), _gate_tree(root, head)
    before_merge, after_merge = _gate_tree(root, base), _gate_tree(root, merge)
    scopes = [scope for scope in _reviewed_governance_scopes(declared)
              if _reviewed_entry_edit_matches(before_source, after_source, declared, scope)
              and _reviewed_entry_edit_matches(before_merge, after_merge, applied, scope)]
    if len(scopes) != 1:
        return False
    scope = scopes[0]
    if _signed_one_use_scope(scope) and _ricm_record_consumed(root, base, scope):
        return False
    if scope is REVIEWED_AGENTS_IDENTITY_BLOBS:
        # Only an independently reviewed single signed addition, replayed
        # directly on the trusted latest governance target.
        if (common != base or _gate_git(root, 'rev-list', '--parents', '-n', '1',
                                       head).decode('ascii').split() != [head, base]):
            return False
    if scope is REVIEWED_PROSPECTIVE_PATH_REPAIR_BLOBS:
        # The post-Stage3 registration is a single exact independently signed
        # append, anchored to the actual migrated public history.
        values = _prospective_revision_values(root, scope)
        chain = _prospective_approved_chain(root, base)
        if (not values or not chain or chain[-1] != values[0]
                or not _jirrm_ancestor(root, PROSPECTIVE_STAGE3_ANCHOR, base)
                or common != base or _gate_git(root, 'rev-list', '--parents', '-n', '1', head
                    ).decode('ascii').split() != [head, base]):
            return False
    if scope is REVIEWED_PROSPECTIVE_REVISION_BLOBS:
        # A revision lock may never replace or bypass the original record.
        values = _prospective_revision_values(root, scope)
        if (not values or not _jirrm_ancestor(root, JIRRM_CUTOVER_ANCHOR, base)
                or _prospective_field_at(root, base) != values[0]):
            return False
    # A reverted hidden edit is not part of the reviewed governance transition.
    commits = _gate_git(root, 'rev-list', '--max-count=101', f'{common}..{head}').decode('ascii').splitlines()
    if not commits or len(commits) > 100:
        return False
    diff_args = ('diff', '--no-ext-diff', '--no-renames', '--ignore-submodules=none', '--name-only', '-z')
    for sha in commits:
        modified = set(_gate_git_list(root, *diff_args, common, sha))
        tree = _gate_tree(root, sha)
        if not modified <= scope.keys() or any(
                tree.get(path) != ('100644', 'blob', scope[path][1]) for path in modified):
            return False
        if _signed_one_use_scope(scope):
            # Every actual parent edge must be a monotone old->new subset.
            # This also rejects returning an admitted path to its old value
            # in a reachable intermediate commit and reapplying it later.
            parents = _gate_git(root, 'rev-list', '--parents', '-n', '1', sha).decode('ascii').split()
            if not parents or parents[0] != sha or len(parents) < 2:
                return False
            for parent in parents[1:]:
                edge_paths = set(_gate_git_list(root, *diff_args, parent, sha))
                if not edge_paths <= scope.keys() or not _reviewed_entry_edit_matches(
                        _gate_tree(root, parent), tree, edge_paths, {p: scope[p] for p in edge_paths}):
                    return False
    return True


def directory_migration_digest(before, after):
    # Tree nodes are derived; leaf path, mode, kind and object ID are all bound.
    before = {path: entry for path, entry in before.items() if entry[1] != 'tree'}
    after = {path: entry for path, entry in after.items() if entry[1] != 'tree'}
    changes = [[path, before.get(path), after.get(path)] for path in sorted(before.keys() | after.keys())
               if before.get(path) != after.get(path)]
    return hashlib.sha256(json.dumps(changes, ensure_ascii=True, separators=(',', ':')).encode('ascii')).hexdigest()


def _directory_migration_matches(root, base, head, merge, common, declared, applied,
                                 *, anchor=None, digest=None):
    anchor = DIRECTORY_MIGRATION_ANCHOR if anchor is None else anchor
    digest = DIRECTORY_MIGRATION_DELTA if digest is None else digest
    if not re.fullmatch(r'[0-9a-f]{40}', anchor) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        return False
    if common != base or declared != applied or not applied or applied & DIRECTORY_MIGRATION_POLICY_FILES:
        return False
    # Policy PR must be a separate, ordinary two-parent merge directly on the approved anchor.
    parents = _gate_git(root, 'rev-list', '--parents', '-n', '1', base).decode('ascii').split()
    if len(parents) != 3 or parents[:2] != [base, anchor]:
        return False
    policy = parents[2]
    if _gate_git(root, 'rev-list', '--parents', '-n', '1', policy).decode('ascii').split() != [policy, anchor]:
        return False
    if _gate_git(root, 'rev-list', '--parents', '-n', '1', head).decode('ascii').split() != [head, base]:
        return False
    before, after, source, old = (_gate_tree(root, sha) for sha in (base, merge, head, anchor))
    if after != source:
        return False
    policy_changes = {p for p in old.keys() | before.keys() if old.get(p) != before.get(p)
                      and (old.get(p) or before.get(p))[1] != 'tree'}
    if policy_changes != DIRECTORY_MIGRATION_POLICY_FILES:
        return False
    # Explicitly rule out alterations of the baseline registry or any protected original.
    from engineering.baseline_anchor import PREFIXES, SOURCE
    frozen = {p: obj for p, obj in _gate_tree(root, SOURCE).items()
              if p.startswith(PREFIXES) and obj[1] != 'tree'}
    if len(frozen) != 331 or any(before.get(p) != obj or after.get(p) != obj for p, obj in frozen.items()):
        return False
    registry = 'engineering/baseline_registry.json'
    return before.get(registry) == after.get(registry) and directory_migration_digest(before, after) == digest


def _stage3_path(name):
    return (isinstance(name, str) and not name.startswith('/') and '\\' not in name
            and ':' not in name and '\0' not in name
            and not any(part in {'', '.', '..'} for part in name.split('/')))


def _stage3_roots_match(tree):
    roots = {path for path, obj in tree.items() if '/' not in path and obj[1] == 'tree'}
    retired = {'modules','proposals','reviews','standards','ci'}
    return roots == STAGE3_ROOTS and not retired & tree.keys() and all(
        obj[:2] in {('100644', 'blob'), ('100755', 'blob'), ('040000', 'tree')}
        for path, obj in tree.items() if '/' not in path)


def _stage3_frozen_mapping(root, tree, *, check_destinations=True):
    """Return verified immutable origin->authority map; fail closed on altered objects."""
    from engineering.baseline_anchor import PREFIXES, SOURCE
    obj = tree.get(STAGE3_MAP)
    if not obj or obj[:2] != ('100644', 'blob'):
        raise ValueError('第三阶段冻结路径映射不存在或非法模式')
    raw = _gate_git(root, 'cat-file', 'blob', obj[2])
    if hashlib.sha256(raw).hexdigest() != STAGE3_MAP_SHA256:
        raise ValueError('第三阶段冻结路径映射摘要不符')
    doc = json.loads(raw)
    if (doc.get('schema') != 'm-ria-frozen-path-migration-1'
            or doc.get('source_commit') != SOURCE
            or doc.get('pre_migration_main') != DIRECTORY_MIGRATION_PHASE3_ANCHOR):
        raise ValueError('第三阶段冻结路径映射来源不符')
    original = {p: v for p, v in _gate_tree(root, SOURCE).items()
                if p.startswith(PREFIXES) and v[1] != 'tree'}
    if len(original) != 331 or len(doc['entries']) != 331:
        raise ValueError('第三阶段冻结路径数量不符')
    from engineering.baseline_check import EXPECTED_REGISTRY_SHA256
    registry_path = 'engineering/baseline_registry.json'
    registered_obj = _gate_tree(root, DIRECTORY_MIGRATION_PHASE3_ANCHOR).get(registry_path)
    if (not registered_obj or registered_obj[:2] != ('100644','blob')
            or tree.get(registry_path) != registered_obj):
        raise ValueError('原始冻结登记册对象不符')
    registry_raw = _gate_git(root, 'cat-file', 'blob', registered_obj[2])
    if hashlib.sha256(registry_raw).hexdigest() != EXPECTED_REGISTRY_SHA256:
        raise ValueError('原始冻结登记册摘要不符')
    registry = json.loads(registry_raw)
    registered = {r['path']: r['sha256'] for r in registry['entries']}
    if (registry.get('source_commit') != SOURCE or len(registry['entries']) != 331
            or registered.keys() != original.keys()):
        raise ValueError('原始冻结登记册覆盖不全')
    mapping = {}
    targets = set()
    canonical_targets = set()
    for row in doc['entries']:
        old, new = row['old_path'], row['new_path']
        portable = unicodedata.normalize('NFC', new).casefold() if isinstance(new, str) else None
        if (not _stage3_path(old) or not _stage3_path(new)
                or new.split('/')[0] not in STAGE3_ROOTS
                or old in mapping or new in targets or portable in canonical_targets
                or original.get(old) != (row['mode'], 'blob', row['git_blob'])
                or not re.fullmatch(r'[0-9a-f]{64}', row['sha256'])
                or row['sha256'] != registered.get(old)):
            raise ValueError('第三阶段冻结资产映射不唯一或对象不符: ' + str(old))
        if (check_destinations and (tree.get(new) != original[old]
                                    or old != new and old in tree)):
            raise ValueError('第三阶段冻结资产遗失、模式变化或旧路径仍存: ' + old)
        mapping[old] = new
        targets.add(new)
        canonical_targets.add(portable)
    if mapping.keys() != original.keys():
        raise ValueError('第三阶段冻结路径覆盖不完整')
    return mapping


def _stage3_migration_matches(root, base, head, merge, common, declared, applied):
    # The original approved migration attempt is explicitly revoked;
    # the exact replacement only follows the separate corrective policy.
    anchor = DIRECTORY_MIGRATION_PHASE3_REPAIR_ANCHOR
    digest = DIRECTORY_MIGRATION_PHASE3_REPAIR_DELTA
    if head == DIRECTORY_MIGRATION_PHASE3_REVOKED_HEAD:
        return False
    if not re.fullmatch(r'[0-9a-f]{40}', anchor) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        return False
    if common != base or declared != applied or not applied or applied & DIRECTORY_MIGRATION_POLICY_FILES:
        return False
    parents = _gate_git(root, 'rev-list', '--parents', '-n', '1', base).decode('ascii').split()
    if len(parents) != 3 or parents[:2] != [base, anchor]:
        return False
    policy = parents[2]
    if _gate_git(root, 'rev-list', '--parents', '-n', '1', policy).decode('ascii').split() != [policy, anchor]:
        return False
    if _gate_git(root, 'rev-list', '--parents', '-n', '1', head).decode('ascii').split() != [head, base]:
        return False
    before, after, source, old = (_gate_tree(root, sha) for sha in (base, merge, head, anchor))
    if after != source or not _stage3_roots_match(after) or STAGE3_MAP in before:
        return False
    changes = {p for p in old.keys() | before.keys() if old.get(p) != before.get(p)
               and (old.get(p) or before.get(p))[1] != 'tree'}
    if changes != DIRECTORY_MIGRATION_POLICY_FILES:
        return False
    from engineering.baseline_anchor import PREFIXES, SOURCE
    frozen = {p: v for p, v in _gate_tree(root, SOURCE).items()
              if p.startswith(PREFIXES) and v[1] != 'tree'}
    if len(frozen) != 331 or any(before.get(p) != obj for p, obj in frozen.items()):
        return False
    try:
        _stage3_frozen_mapping(root, after)
    except (ValueError, KeyError, TypeError):
        return False
    registry = 'engineering/baseline_registry.json'
    return before.get(registry) == after.get(registry) and directory_migration_digest(before, after) == digest


def _stage3_active(root, ref, tree):
    # Once a migration has been committed on this history, deleting the mapping
    # or restoring old roots cannot disable enforcement.
    return (STAGE3_MAP in tree or bool(_gate_git(
        root, 'log', '--full-history', '-1', '--format=%H', ref, '--', STAGE3_MAP).strip()))


def _stage3_tree_errors(root, ref, tree):
    if not _stage3_active(root, ref, tree):
        return []
    try:
        _stage3_frozen_mapping(root, tree)
    except (ValueError, KeyError, TypeError) as exc:
        return [str(exc)]
    if not _stage3_roots_match(tree):
        return ['第三阶段根目录须严格为八个规定目录，禁止旧目录、链接或子模块规避']
    return []


def _directory_migration_admissions():
    return ((DIRECTORY_MIGRATION_ANCHOR, DIRECTORY_MIGRATION_DELTA),
            (DIRECTORY_MIGRATION_PHASE2_ANCHOR, DIRECTORY_MIGRATION_PHASE2_DELTA))


def _directory_migration_admitted(root, base, head, merge, common, declared, applied):
    # Same exact frozen-protection / source-parent / trial-tree proof for each
    # independently pinned structural transition; no wildcard admission.
    return any(_directory_migration_matches(root, base, head, merge, common, declared, applied,
                                            anchor=anchor, digest=digest)
               for anchor, digest in _directory_migration_admissions()) or _stage3_migration_matches(root, base, head, merge, common, declared, applied)


def _directory_migration_policy_parent(base, parents):
    return any(re.fullmatch(r'[0-9a-f]{40}', anchor) and re.fullmatch(r'[0-9a-f]{64}', digest)
               and len(parents) == 3 and parents[:2] == [base, anchor]
               for anchor, digest in (*_directory_migration_admissions(),
                                      (DIRECTORY_MIGRATION_PHASE3_ANCHOR, DIRECTORY_MIGRATION_PHASE3_DELTA),
                                      (DIRECTORY_MIGRATION_PHASE3_REPAIR_ANCHOR, DIRECTORY_MIGRATION_PHASE3_REPAIR_DELTA)))


def _new_governance_documents_match(root, base, head, merge, common, declared, applied,
                                    *, check_governance_history=False):
    paths = (declared | applied) & NEW_GOVERNANCE_DOCUMENTS
    # A target may already contain a declared document byte-for-byte. The
    # applied paths are still a subset of the declared source, and every
    # touched new document must end at the exact source object.
    if not paths or not (applied & paths) <= (declared & paths):
        return False
    original, previous, source, candidate = (_gate_tree(root, sha) for sha in (common, base, head, merge))
    plain = ('100644', 'blob')
    if not all(source.get(path, ())[:2] == plain and
               source.get(path) == candidate.get(path) and
               all(path not in tree or tree[path][:2] == plain for tree in (original, previous))
               for path in paths):
        return False
    if check_governance_history:
        touched = declared | applied
        allowed = GOVERNANCE_DOCUMENTATION_FILES if touched <= GOVERNANCE_DOCUMENTATION_FILES else GOVERNANCE_INTEGRATION_FILES
        commits = _gate_git(root, 'rev-list', '--max-count=101', f'{common}..{head}').decode('ascii').splitlines()
        if not commits or len(commits) > 100:
            return False
        diff_args = ('diff', '--no-ext-diff', '--no-renames', '--ignore-submodules=none', '--name-only', '-z')
        for sha in commits:
            modified = set(_gate_git_list(root, *diff_args, common, sha))
            if not modified <= allowed:
                return False
            candidate_tree = _gate_tree(root, sha)
            if any(candidate_tree.get(path, ())[:2] != plain for path in modified & NEW_GOVERNANCE_DOCUMENTS):
                return False
    return True


def _v004_exact_staged_core_sync(root, base, head, merge, common, declared, applied, *,
                                 approved_base=V004_RELEASE_CANDIDATE,
                                 original_public=V004_CANDIDATE_PUBLIC_BASE,
                                 approved_main=V004_SYNC_PUBLIC_ANCHOR,
                                 approved_core=V004_SYNC_CORE_ANCHOR):
    if base != approved_base or common != base or declared != applied or not applied:
        return False
    try:
        def ref(name):
            sha = _gate_git(root, 'rev-parse', '--verify', name + '^{commit}').decode('ascii').strip()
            if not re.fullmatch(r'[0-9a-f]{40}', sha):
                raise ValueError('无效的远端提交')
            return sha

        def delta(a, b):
            return set(_gate_git_list(root, 'diff', '--no-ext-diff', '--no-renames',
                       '--ignore-submodules=none', '--name-only', '-z', a, b))

        main, core = ref('refs/remotes/origin/main'), ref('refs/remotes/origin/CORE/dev')
        for ancestor, child in ((approved_main, main), (approved_core, core), (main, core)):
            _gate_git(root, 'merge-base', '--is-ancestor', ancestor, child)
        if (delta(approved_main, main) != V004_SYNC_GOVERNANCE
                or delta(approved_core, core) != V004_SYNC_GOVERNANCE):
            return False
        if _gate_git(root, 'rev-list', '--parents', '-n', '1', head).decode('ascii').split() != [head, base, core]:
            return False
        expected = _gate_git(root, 'merge-tree', '--write-tree', base, core).decode('ascii').strip()
        if not re.fullmatch(r'[0-9a-f]{40}', expected) or any(
                _gate_git(root, 'rev-parse', '--verify', c + '^{tree}').decode('ascii').strip() != expected
                for c in (head, merge)):
            return False

        published, core_tree, core_before = (_gate_tree(root, sha) for sha in (main, core, approved_core))
        plain = ('100644', 'blob')
        if any(published.get(path, ())[:2] != plain or published.get(path) != core_tree.get(path)
               for path in V004_SYNC_GOVERNANCE):
            return False
        # The known CORE anchor already preserves the three audited release-
        # preparation objects. Only one governance change and its two ordinary
        # merges (CORE review and latest-main sync) can enter this exact epoch.
        def parents(sha):
            edge = _gate_git(root, 'rev-list', '--parents', '-n', '1', sha).decode('ascii').split()
            if not edge or edge[0] != sha:
                raise ValueError('无法核对发布同步的父提交')
            return edge[1:]

        # The independently admitted main replay must be the entire new
        # published history, not just a net diff that could hide a revert.
        main_previous, main_review = parents(main)
        main_unique = _gate_git(root, 'rev-list', '--max-count=3', main, '--not',
                                approved_main).decode('ascii').splitlines()
        if (main_previous != approved_main or parents(main_review) != [approved_main]
                or len(main_unique) != 2 or set(main_unique) != {main_review, main}
                or delta(approved_main, main_review) != V004_SYNC_GOVERNANCE
                or delta(main_review, main)):
            return False

        core_review_merge, core_main = parents(core)
        core_previous, core_review = parents(core_review_merge)
        if (core_main != main or core_previous != approved_core
                or parents(core_review) != [approved_core]):
            return False
        unique = _gate_git(root, 'rev-list', '--max-count=4', core, '--not', approved_core,
                           main, base).decode('ascii').splitlines()
        if len(unique) != 3 or set(unique) != {core_review, core_review_merge, core}:
            return False
        if (delta(approved_core, core_review) != V004_SYNC_GOVERNANCE
                or any(delta(core_review, c) for c in (core_review_merge, core))):
            return False
        if delta(main, core) != V004_SYNC_CORE_PREPARATION or any(
                core_before.get(path, ())[:2] != plain or core_tree.get(path) != core_before.get(path)
                for path in V004_SYNC_CORE_PREPARATION):
            return False

        old, release, actual = (_gate_tree(root, sha) for sha in (original_public, base, merge))
        scope = delta(original_public, base)
        if len(scope) != 15 or V004_OLD_EQC not in scope or delta(main, merge) != (
                (scope - {V004_OLD_EQC}) | {V004_NEW_EQC}):
            return False
        if any(release.get(path, ())[:2] != plain or actual.get(path) != release.get(path)
               for path in scope - {V004_OLD_EQC}):
            return False
        old_eqc, candidate_eqc, modern_eqc = (old.get(V004_OLD_EQC), release.get(V004_OLD_EQC),
                                              published.get(V004_NEW_EQC))
        if (any(not obj or obj[:2] != plain for obj in (old_eqc, candidate_eqc, modern_eqc))
                or _mqg_workflow_family(actual) != MQG_CANONICAL_WORKFLOWS):
            return False
        # Transfer only the historical mandatory-suite patch to the canonical name.
        composed = _gate_git(root, 'merge-file', '--object-id', modern_eqc[2],
                             old_eqc[2], candidate_eqc[2]).decode('ascii').strip()
        return actual.get(V004_NEW_EQC) == ('100644', 'blob', composed)
    except (IndexError, OSError, ValueError, subprocess.SubprocessError):
        return False


def _validation_exact_staged_main_sync(root, base, head, merge, common, declared, applied):
    # A reserved sync branch preserves the strict target ancestry without updating main.
    if common != base or declared != applied or not applied:
        return False
    try:
        main = _gate_git(root, 'rev-parse', '--verify', 'refs/remotes/origin/main^{commit}').decode('ascii').strip()
        if not re.fullmatch(r'[0-9a-f]{40}', main):
            return False
        if _gate_git(root, 'rev-list', '--parents', '-n', '1', head).decode('ascii').split() != [head, base, main]:
            return False
        upstream_common = _gate_git(root, 'merge-base', '--all', base, main).decode('ascii').splitlines()
        if len(upstream_common) != 1:
            return False
        expected = _gate_git(root, 'merge-tree', '--write-tree', base, main).decode('ascii').strip()
        if not re.fullmatch(r'[0-9a-f]{40}', expected) or any(
                _gate_git(root, 'rev-parse', '--verify', commit + '^{tree}').decode('ascii').strip() != expected
                for commit in (head, merge)):
            return False
        approved = set(_gate_git_list(root, 'diff', '--no-ext-diff', '--no-renames',
            '--ignore-submodules=none', '--name-only', '-z', upstream_common[0], main))
        if not applied <= approved:
            return False
        published, actual = _gate_tree(root, main), _gate_tree(root, merge)
        return all(actual.get(path) == published.get(path) for path in applied)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _research_validation_pr_paths(root, event):
    base, head, merge, common, declared, applied = _checked_out_pr_changes(root, event)
    touched = declared | applied
    if not applied:
        return []
    # The trial merge may omit a no-op upgrade but may not invent a new
    # path, object, mode or deletion outside the declared source change.
    source_tree, merge_tree = _gate_tree(root, head), _gate_tree(root, merge)
    if not applied <= declared or any(source_tree.get(path) != merge_tree.get(path) for path in applied):
        return []
    pr = event['pull_request']
    route = (pr['head']['ref'], pr['base']['ref'])
    if route == ('main', RESEARCH_VALIDATION_DEV):
        # A genuine main synchronization can carry already-approved public
        # paths. No additional branch-specific implementation path is granted.
        return sorted(touched)
    if route == (RESEARCH_VALIDATION_SYNC_MAIN, RESEARCH_VALIDATION_DEV):
        if pr.get('draft') is not False or not _validation_exact_staged_main_sync(
                root, base, head, merge, common, declared, applied):
            return []
        return sorted(touched)

    def ordinary_scope(tree, paths):
        return all(_research_validation_file(path) and
                   (path not in tree or tree[path][:2] in {('100644', 'blob'), ('100755', 'blob')})
                   for path in paths)

    if not all(ordinary_scope(tree, touched) for tree in
               (_gate_tree(root, common), _gate_tree(root, base), source_tree, merge_tree)):
        return []
    if touched & MQG_RVC_WORKFLOWS and any(
            len(tree.keys() & MQG_RVC_WORKFLOWS) != 1 or
            any(tree[path][:2] != ('100644', 'blob') for path in tree.keys() & MQG_RVC_WORKFLOWS)
            for tree in (source_tree, merge_tree)):
        return []  # A workflow rename must retain exactly one ordinary executable definition.
    # A forbidden source edit followed by a revert still becomes reachable
    # after merging; inspect every unique commit, not just the net diff.
    # Shared main ancestors are outside common..head and are not reclassified.
    commits = _gate_git(root, 'rev-list', '--max-count=101', f'{common}..{head}').decode('ascii').splitlines()
    if not commits or len(commits) > 100:
        return []
    diff_args = ('diff', '--no-ext-diff', '--no-renames', '--ignore-submodules=none', '--name-only', '-z')
    for sha in commits:
        changed_at_commit = set(_gate_git_list(root, *diff_args, common, sha))
        if not ordinary_scope(_gate_tree(root, sha), changed_at_commit):
            return []
    return sorted(touched)


def _jirrm_ancestor(root, ancestor, descendant):
    if not all(isinstance(x, str) and re.fullmatch(r'[0-9a-f]{40}', x)
               for x in (ancestor, descendant)):
        return False
    return subprocess.run(['git', 'merge-base', '--is-ancestor', ancestor, descendant],
                          cwd=root, capture_output=True, timeout=30).returncode == 0


def _jirrm_plain_scope(tree, paths, prefix=''):
    plain = {('100644', 'blob'), ('100755', 'blob')}
    return all(_jirrm_safe_path(p, prefix) and
               (p not in tree or tree[p][:2] in plain) for p in paths)


def _jirrm_shared_sync_merge(root, base, sha, parents):
    # A clean two-parent merge may import already-integrated target history
    # into a module tip even when the other parent is still unique to it.
    # Return the target-reachable parents only after exact tree verification.
    # No manual conflict resolution, added object or octopus merge is exempt.
    if len(parents) != 2:
        return set()
    shared = {parent for parent in parents if _jirrm_ancestor(root, parent, base)}
    if not shared:
        return set()
    try:
        expected = _gate_git(root, 'merge-tree', '--write-tree', *parents).decode('ascii').strip()
        if (re.fullmatch(r'[0-9a-f]{40}', expected) and
                expected == _gate_git(root, 'rev-parse', sha + '^{tree}').decode('ascii').strip()):
            return shared
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return set()


def _jirrm_source_history_ok(root, base, head, prefix, *, shared_target_merges=False, source_scope=None):
    commits = _gate_git(root, 'rev-list', '--max-count=' + str(JIRRM_HISTORY_LIMIT + 1),
                        f'{base}..{head}').decode('ascii').splitlines()
    if not commits or len(commits) > JIRRM_HISTORY_LIMIT:
        return False
    diff_args = ('diff', '--no-ext-diff', '--no-renames', '--ignore-submodules=none', '--name-only', '-z')
    for sha in commits:
        edges = _gate_git(root, 'rev-list', '--parents', '-n', '1', sha).decode('ascii').split()
        if not edges or edges[0] != sha or len(edges) < 2:
            return False
        parents = edges[1:]
        tree = _gate_tree(root, sha)
        shared_parents = (_jirrm_shared_sync_merge(root, base, sha, parents)
                          if shared_target_merges else set())
        for parent in parents:
            paths = set(_gate_git_list(root, *diff_args, parent, sha))
            parent_tree = _gate_tree(root, parent)
            # Even an integrated parent may lack the other shared history
            # (such as the module's historical baseline). Do not reclassify
            # an object already identical to the actual target as new scope.
            # Only an exact automatic merge gets these exemptions; each
            # unique source ancestor is still checked independently.
            shared = any(other != parent for other in shared_parents)
            scoped = set() if shared else paths
            if parent in shared_parents and not shared:
                target_tree = _gate_tree(root, base)
                scoped = {path for path in paths if tree.get(path) != target_tree.get(path)}
            if not (_jirrm_plain_scope(parent_tree, paths)
                    and _jirrm_plain_scope(tree, paths)
                    and _jirrm_plain_scope(parent_tree, scoped, prefix)
                    and _jirrm_plain_scope(tree, scoped, prefix)):
                return False
            if source_scope is not None:
                source_scope.update(scoped)
    return True


def _jirrm_wrong_owner_history(root, base, head):
    # Inspect only JR-owned path history of other module-local PRs.
    paths = [':(icase)' + p.rstrip('/') for p in (JIRRM_DIRECTORY, JIRRM_LEGACY_DIRECTORY)]
    commits = _gate_git(root, 'rev-list', '--full-history', '--max-count=' + str(JIRRM_HISTORY_LIMIT + 1),
                        f'{base}..{head}', '--', *paths).decode('ascii').splitlines()
    if len(commits) > JIRRM_HISTORY_LIMIT:
        raise ValueError('JIRRM source history exceeds verification bound')
    for sha in commits:
        edge = _gate_git(root, 'rev-list', '--parents', '-n', '1', sha).decode('ascii').split()
        if not edge or edge[0] != sha or len(edge) < 2:
            raise ValueError('JIRRM source parent edges cannot be verified')
        for parent in edge[1:]:
            if _gate_git_list(root, 'diff', '--no-ext-diff', '--no-renames',
                              '--ignore-submodules=none', '--name-only', '-z', parent, sha, '--', *paths):
                return True
    return False


def _jirrm_release_pr_changes(root, event):
    # A release may have integrated public main and legacy IRRM independently,
    # resulting in two merge bases. Reconstruct the exact Git auto-merge and
    # check every unique source parent edge; no guessed common-base selection.
    pr = event['pull_request']
    base, head = (pr[side]['sha'] for side in ('base', 'head'))
    merge = os.environ.get('GITHUB_SHA')
    if (not all(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha)
                for sha in (base, head, merge))
            or _gate_git(root, 'rev-parse', 'HEAD').decode('ascii').strip() != merge
            or _gate_git(root, 'rev-list', '--parents', '-n', '1', merge).decode('ascii').split()
            != [merge, base, head]):
        raise ValueError('release trial merge does not match exact source and target')
    expected = _gate_git(root, 'merge-tree', '--write-tree', base, head).decode('ascii').strip()
    if (not re.fullmatch(r'[0-9a-f]{40}', expected)
            or _gate_git(root, 'rev-parse', merge + '^{tree}').decode('ascii').strip() != expected):
        raise ValueError('release trial merge is not exact clean auto-merge')
    args = ('diff', '--no-ext-diff', '--no-renames', '--ignore-submodules=none', '--name-only', '-z')
    return base, head, merge, set(_gate_git_list(root, *args, base, merge))


def _jirrm_bootstrap_digest(tree):
    entries = [[path, *entry] for path, entry in tree.items()
               if entry[1] != 'tree' and path not in JIRRM_BOOTSTRAP_LIVE_PATHS]
    return hashlib.sha256(json.dumps(sorted(entries), ensure_ascii=True,
                                    separators=(',', ':')).encode('ascii')).hexdigest()


def _jirrm_bootstrap_test_bytes(root, research, public):
    path = 'engineering/governance_test.py'
    historical = _gate_git(root, 'show', research + ':' + path)
    latest = _gate_git(root, 'show', public + ':' + path)
    start = rb'^class MQGNamingProfileTest\b'
    end = rb"^if __name__ == '__main__':"
    starts = list(re.finditer(start, historical, re.M))
    ends = list(re.finditer(end, historical, re.M))
    latest_ends = list(re.finditer(end, latest, re.M))
    if len(starts) != 1 or len(ends) != 1 or len(latest_ends) != 1 or re.search(start, latest, re.M):
        raise ValueError('首次同步测试历史范围未核实')
    retained = historical[starts[0].start():ends[0].start()]
    if not retained:
        raise ValueError('首次同步历史测试需要重新审查')
    position = latest_ends[0].start()
    return latest[:position] + retained + latest[position:]


def _jirrm_bootstrap_paths(root, event, research_anchor, public_anchor, governance_anchor, cutover_anchor):
    # First synchronization only: precise old base and latest main, a
    # single two-parent source commit, exact source and trial trees.
    if cutover_anchor is not None or not re.fullmatch(r'[0-9a-f]{40}', governance_anchor or ''):
        return []
    base, head, merge, common, declared, applied = _checked_out_pr_changes(root, event)
    latest = _gate_git(root, 'rev-parse', '--verify',
                       'refs/remotes/origin/main^{commit}').decode('ascii').strip()
    if (base != research_anchor or common != base or not declared or declared != applied
            or not all(_jirrm_ancestor(root, a, latest) for a in (public_anchor, governance_anchor))
            or _gate_git(root, 'rev-list', '--parents', '-n', '1', head).decode('ascii').split()
                != [head, base, latest]):
        return []
    public, source, trial = [_gate_tree(root, sha) for sha in (latest, head, merge)]
    if (source != trial or _jirrm_bootstrap_digest(public) != JIRRM_BOOTSTRAP_PUBLIC_DIGEST
            or _jirrm_bootstrap_digest(source) != JIRRM_BOOTSTRAP_RESULT_DIGEST
            or not _jirrm_plain_scope(source, declared)):
        return []
    test = 'engineering/governance_test.py'
    for path in JIRRM_BOOTSTRAP_LIVE_PATHS:
        entry = source.get(path, ())
        if entry[:2] != ('100644', 'blob') or public.get(path, ())[:2] != ('100644', 'blob'):
            return []
        if path == test:
            if _gate_git(root, 'cat-file', 'blob', entry[2]) != _jirrm_bootstrap_test_bytes(root, base, latest):
                return []
        elif entry != public[path]:
            return []
    # Actual GitHub Verified and effective branch protection are separate
    # required platform checks; exact tree admission does not assert them.
    return sorted(declared)


def _jirrm_retained_test_sync(root, base, head, merge, common, declared, applied, trees,
                              research_anchor, public_anchor, governance_anchor, cutover_anchor):
    # Narrow deterministic exception to identical source/trial blobs: the
    # JIRRM bootstrap retained one historic test class that is not present in
    # main. Ordinary public upgrades may preserve precisely those bytes,
    # never general conflict resolutions or extra module modifications.
    test = 'engineering/governance_test.py'
    differences = {p for p in declared if trees[-2].get(p) != trees[-1].get(p)}
    if differences != {test} or test not in declared & applied:
        return False
    if (head != _gate_git(root, 'rev-parse', '--verify',
                          'refs/remotes/origin/main^{commit}').decode('ascii').strip()
            or not _jirrm_ancestor(root, research_anchor, base)
            or not all(_jirrm_ancestor(root, anchor, common)
                       for anchor in (public_anchor, governance_anchor))
            or not _jirrm_ancestor(root, cutover_anchor, head)
            or _gate_git(root, 'merge-base', '--all', base, head).decode('ascii').splitlines() != [common]):
        return False
    if any(tree.get(test, ())[:2] != ('100644', 'blob') for tree in trees):
        return False
    try:
        auto = _gate_git(root, 'merge-tree', '--write-tree', base, head).decode('ascii').strip()
        if (not re.fullmatch(r'[0-9a-f]{40}', auto)
                or auto != _gate_git(root, 'rev-parse', merge + '^{tree}').decode('ascii').strip()):
            return False
        target = _gate_git(root, 'cat-file', 'blob', trees[1][test][2])
        trial = _gate_git(root, 'cat-file', 'blob', trees[-1][test][2])
        return (target == _jirrm_bootstrap_test_bytes(root, research_anchor, common)
                and trial == _jirrm_bootstrap_test_bytes(root, research_anchor, head))
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _jirrm_retained_prospective_sync(root, public_common, base, latest, source,
                                    declared, applied, trees):
    # The historical JIRRM inventory has legitimate old records not present
    # in main. The approved exact prospective append may be inherited
    # without replacing those pre-existing records or their document prefix.
    registry, doc = 'governance/governance_registry.json', 'governance/proposals.md'
    paths = {registry, doc}
    if not paths <= declared & applied:
        return False
    scopes = _prospective_record_scopes()
    if len(scopes) < 2 or len(_prospective_approved_chain(root, latest)) != 3:
        return False
    scope = scopes[1]
    if (not all(trees[0].get(p) == ('100644','blob',scope[p][0])
                and trees[2].get(p) == ('100644','blob',scope[p][1]) for p in paths)
            or any(t.get(p, ())[:2] != ('100644','blob') for t in trees for p in paths)):
        return False
    values = _prospective_revision_values(root, scope)
    if (not values or tuple(_prospective_field_at(root, sha)
                            for sha in (public_common,base,latest,source))
            != (values[0],values[0],values[1],values[1])):
        return False
    payloads = [json.loads(_gate_git(root,'cat-file','blob',tree[registry][2])) for tree in trees]
    for payload in payloads:
        payload.pop('prospective_proposals')
    canonical = lambda value: json.dumps(value,sort_keys=True,separators=(',',':'))
    if canonical(payloads[0]) != canonical(payloads[2]) or canonical(payloads[1]) != canonical(payloads[3]):
        return False
    title = '前瞻候选版本登记'.encode()
    pattern = rb'^##[ \t]+' + title + rb'[ \t]*\r?$'
    rawdocs = [_gate_git(root,'cat-file','blob',tree[doc][2]) for tree in trees]
    pairs = []
    for raw in rawdocs:
        positions = list(re.finditer(pattern,raw,re.M))
        if len(positions) != 1 or not raw[positions[0].start():].startswith(b'## '+title+b'\n'):
            return False
        start = positions[0].start()
        pairs.append((raw[:start],raw[start:]))
    return (pairs[0][0] == pairs[2][0] and pairs[0][1] == pairs[1][1]
            and pairs[3] == (pairs[1][0],pairs[2][1]))


def _jirrm_public_sync_merge_paths(root, event, research_anchor, public_anchor, governance_anchor, cutover_anchor):
    # Strict up-to-date protection cannot merge a public main ref directly
    # when the protected module contains unique history. Use a single clean
    # two-parent source merge rooted in the actual latest protected target.
    base, head, merge, common, declared, applied = _checked_out_pr_changes(root, event)
    latest = _gate_git(root, 'rev-parse', '--verify',
                       'refs/remotes/origin/main^{commit}').decode('ascii').strip()
    target = _gate_git(root, 'rev-parse', '--verify',
                       'refs/remotes/origin/JIRRM/dev^{commit}').decode('ascii').strip()
    if (base != target or common != base or not declared or declared != applied
            or not _jirrm_ancestor(root, research_anchor, base)
            or not all(_jirrm_ancestor(root, anchor, latest)
                       for anchor in (public_anchor, governance_anchor, cutover_anchor))
            or _gate_git(root, 'rev-list', '--parents', '-n', '1', head).decode('ascii').split()
                != [head, base, latest]):
        return []
    # Head itself is the exact candidate auto-merge, not a guessed diff.
    try:
        auto = _gate_git(root, 'merge-tree', '--write-tree', base, latest).decode('ascii').strip()
        if (not re.fullmatch(r'[0-9a-f]{40}', auto)
                or any(_gate_git(root, 'rev-parse', sha + '^{tree}').decode('ascii').strip() != auto
                       for sha in (head, merge))):
            return []
        public_common, public_declared, public_applied = _trial_merge_changes(root, base, latest, head)
        if (not all(_jirrm_ancestor(root, anchor, public_common)
                    for anchor in (public_anchor, governance_anchor))
                or public_applied != applied or not public_applied <= public_declared):
            return []
        pubtrees = [_gate_tree(root, sha) for sha in (public_common, base, latest, head)]
        test = 'engineering/governance_test.py'
        registration = {'governance/governance_registry.json','governance/proposals.md'}
        differences = {p for p in public_declared if pubtrees[-2].get(p) != pubtrees[-1].get(p)}
        retained = set()
        scopes = _prospective_record_scopes()
        registration_transition = (len(scopes) >= 2 and all(
            pubtrees[0].get(p) == ('100644','blob',scopes[1][p][0])
            and pubtrees[2].get(p) == ('100644','blob',scopes[1][p][1]) for p in registration))
        if registration_transition or differences & registration:
            if not _jirrm_retained_prospective_sync(root,public_common,base,latest,head,
                                                   public_declared,public_applied,pubtrees):
                return []
            retained = registration
        # The historical test check still verifies the entire automatic tree.
        # Only the already-proven exact registration pair is removed from
        # its source/trial difference predicate.
        if test in public_declared:
            if not _jirrm_retained_test_sync(root, base, latest, head, public_common,
                                             public_declared-retained, public_applied-retained, pubtrees,
                                             research_anchor, public_anchor, governance_anchor, cutover_anchor):
                return []
        elif differences-retained:
            return []
        if (not all(_jirrm_plain_scope(tree, public_declared | public_applied) for tree in pubtrees)
                or not _jirrm_source_history_ok(root, base, latest, '')):
            return []
        return sorted(applied)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def _jirrm_pr_paths(root, event, *, research_anchor=None, public_anchor=None,
                    governance_anchor=None, cutover_anchor=None):
    research_anchor = JIRRM_RESEARCH_ANCHOR if research_anchor is None else research_anchor
    public_anchor = JIRRM_PUBLIC_ANCHOR if public_anchor is None else public_anchor
    governance_anchor = JIRRM_GOVERNANCE_ANCHOR if governance_anchor is None else governance_anchor
    cutover_anchor = JIRRM_CUTOVER_ANCHOR if cutover_anchor is None else cutover_anchor
    pr = event['pull_request']
    head_ref, base_ref = pr['head']['ref'], pr['base']['ref']
    route = _jirrm_route_kind(head_ref, base_ref)
    if (route in {None, 'deny'} or type(event.get('number')) is not int or event['number'] <= 0
            or pr.get('state') != 'open' or pr.get('draft') is not False
            or os.environ.get('GITHUB_EVENT_NAME') != 'pull_request'
            or not same_repository_pr(event, head_ref, base_ref, os.environ.get('GITHUB_REPOSITORY'))):
        return []
    if route == 'bootstrap':
        return _jirrm_bootstrap_paths(root, event, research_anchor, public_anchor,
                                      governance_anchor, cutover_anchor)
    if route == 'sync-merge':
        return _jirrm_public_sync_merge_paths(root, event, research_anchor, public_anchor,
                                             governance_anchor, cutover_anchor)
    if route == 'release':
        base, head, merge, applied = _jirrm_release_pr_changes(root, event)
        touched = applied
        trees = [_gate_tree(root, sha) for sha in (base, head, merge)]
        if not applied or any(trees[-2].get(p) != trees[-1].get(p) for p in applied):
            return []
    else:
        base, head, merge, common, declared, applied = _checked_out_pr_changes(root, event)
        touched = declared | applied
        if not applied or not applied <= declared:
            return []
        trees = [_gate_tree(root, sha) for sha in (common, base, head, merge)]
        differs = any(trees[-2].get(p) != trees[-1].get(p) for p in declared)
        # After cutover, every public governance-test update must prove the
        # retained class, even when a forged trial drops it and matches main.
        if (route == 'sync' and cutover_anchor is not None
                and 'engineering/governance_test.py' in declared):
            if not _jirrm_retained_test_sync(root, base, head, merge, common, declared, applied, trees,
                                             research_anchor, public_anchor, governance_anchor, cutover_anchor):
                return []
        elif differs:
            return []
    if route == 'legacy':
        if cutover_anchor is not None:
            return []
        prefix = JIRRM_LEGACY_DIRECTORY
    else:
        if not re.fullmatch(r'[0-9a-f]{40}', governance_anchor or ''):
            return []
        if route == 'sync':
            if (not _jirrm_ancestor(root, research_anchor, base)
                    or not all(_jirrm_ancestor(root, anchor, head)
                               for anchor in (public_anchor, governance_anchor))
                    or head != _gate_git(root, 'rev-parse', '--verify',
                                         'refs/remotes/origin/main^{commit}').decode('ascii').strip()):
                return []
            prefix = ''
        else:
            # Ordinary research/release writes follow the separately
            # recorded cutover after real protection and bootstrap proof.
            # Public sync itself remains available without this anchor.
            if (not re.fullmatch(r'[0-9a-f]{40}', cutover_anchor or '')
                    or not all(_jirrm_ancestor(root, anchor, tip)
                               for anchor in (research_anchor, public_anchor, governance_anchor, cutover_anchor)
                               for tip in (base, head))):
                return []
            prefix = JIRRM_DIRECTORY
    if not all(_jirrm_plain_scope(t, touched, prefix) for t in trees):
        return []
    source_scope = set()
    if not _jirrm_source_history_ok(root, base, head, prefix,
                                  shared_target_merges=(route == 'release'), source_scope=source_scope):
        return []
    if route == 'release' and not applied <= source_scope:
        return []
    return sorted(touched)


def _stage3_prospective_semantic_field(field, tree, *, current=False):
    if not field[0]:
        return []
    rows=json.loads(field[1])
    if not isinstance(rows,list):
        raise ValueError('前瞻登记无效')
    for row in rows:
        ident, series = row['id'],row['series']
        legacy,canonical = _proposal_roots(ident,series)
        for previous in row['previous_versions']:
            old=(legacy/previous['version']).as_posix()
            new=(canonical/previous['version']).as_posix()
            if previous['path'] not in {old,new}:
                raise ValueError('未经批准的前瞻历史路径')
            if current and previous['path']==new and tree.get(new,())[:2]!=('040000','tree'):
                # Some predecessors remain prospective rather than actually
                # materialized; common public registry controls this case.
                # The ordinary check_registry requires exact declared roots.
                if previous['version'] not in [p['version'] for p in rows if p.get('id')==ident]:
                    raise ValueError('前瞻历史路径没有已归档或候选依据')
            previous['path']=new
    return rows


def _stage3_prospective_path_only(root, base, latest, source_ref, old, public, source):
    # Retain the target's entire approved row prefix and exactly the public
    # row sequence; normalize ONLY known old/new predecessor paths.
    before=_stage3_prospective_semantic_field(_prospective_field_at(root,base),old)
    main=_stage3_prospective_semantic_field(_prospective_field_at(root,latest),public,current=True)
    result=_stage3_prospective_semantic_field(_prospective_field_at(root,source_ref),source,current=True)
    return result==main and before==result[:len(before)]


def _research_validation_legacy_route(head, base):
    # Dedicated stage3 routes must never run a second, incompatible proof.
    # A failed stage3 proof remains denied, not admitted by legacy fallback.
    return ((head, base) not in STAGE3_SYNC_ROUTES
            and (head.startswith('research-validation/') or base.startswith('research-validation/')))


def _stage3_branch_sync_paths(root, event):
    """One-use exact synchronization; the ordinary module routes stay unchanged."""
    pr = event['pull_request']
    h, b = pr['head']['ref'], pr['base']['ref']
    route = (h,b)
    if route in STAGE3_SYNC_REVOKED_ROUTES or pr['head'].get('sha') in STAGE3_SYNC_REVOKED_HEADS:
        return []
    repair = STAGE3_SYNC_REPAIRS.get(route)
    policy_anchor = STAGE3_SYNC_REPAIR_ANCHOR if repair else STAGE3_SYNC_ANCHOR
    lock = STAGE3_SYNC_RULES.get(repair[0] if repair else route)
    if lock and repair:
        lock = (lock[0], lock[1], repair[2], lock[3])
    if (route not in STAGE3_SYNC_ROUTES or lock is None
            or not re.fullmatch(r'[0-9a-f]{40}', policy_anchor)
            or not re.fullmatch(r'[0-9a-f]{64}', STAGE3_SYNC_PUBLIC_DIGEST)
            or type(event.get('number')) is not int or event['number'] <= 0
            or pr.get('state') != 'open' or pr.get('draft') is not False
            or os.environ.get('GITHUB_EVENT_NAME') != 'pull_request'
            or not same_repository_pr(event, h, b, os.environ.get('GITHUB_REPOSITORY'))):
        return []
    base_lock, upstream_lock, data_lock, retain_tests = lock
    if (not all(re.fullmatch(r'[0-9a-f]{40}', item) for item in (base_lock, upstream_lock))
            or not re.fullmatch(r'[0-9a-f]{64}', data_lock)
            or type(retain_tests) is not bool or pr['base'].get('sha') != base_lock):
        return []
    base, head, merge, common, declared, applied = _checked_out_pr_changes(root, event)
    latest = _gate_git(root, 'rev-parse', '--verify',
                       'refs/remotes/origin/main^{commit}').decode('ascii').strip()
    # Require the separately merged policy, with exactly two parent
    # commits and the prior reviewed migration as first parent.
    parents = _gate_git(root, 'rev-list', '--parents','-n','1',latest).decode('ascii').split()
    if (len(parents) != 3 or parents[:2] != [latest, policy_anchor]
            or _gate_git(root,'rev-list','--parents','-n','1',parents[2]).decode('ascii').split()
                   != [parents[2], policy_anchor]
            or base != base_lock or common != base or not declared or declared != applied
            or _gate_git(root,'merge-base','--all',base,latest).decode('ascii').splitlines()
                   != [upstream_lock]
            or _gate_git(root,'rev-list','--parents','-n','1',head).decode('ascii').split()
                   != [head,base,latest]):
        return []
    anchor, old, public, source, trial = [_gate_tree(root, ref) for ref in
                                           (policy_anchor,base,latest,head,merge)]
    policy_paths = {p for p in anchor.keys()|public.keys() if anchor.get(p)!=public.get(p)
                    and (anchor.get(p) or public.get(p))[1]!='tree'}
    if (policy_paths != DIRECTORY_MIGRATION_POLICY_FILES
            or source != trial or _jirrm_bootstrap_digest(public) != STAGE3_SYNC_PUBLIC_DIGEST
            or _jirrm_bootstrap_digest(source) != data_lock
            or not _stage3_roots_match(source)
            or not all(_jirrm_plain_scope(tree,declared) for tree in (old,source,trial))
            or source.get(MQG_LQC_SHADOW_WORKFLOW) != public.get(MQG_LQC_SHADOW_WORKFLOW)):
        return []
    try:
        _stage3_frozen_mapping(root, source)
        _stage3_branch_map(root,source,b.rsplit('/',1)[0],head,exact_targets=True)
        if not _stage3_prospective_path_only(root,base,latest,head,old,public,source):
            return []
    except (ValueError, KeyError, TypeError):
        return []
    for path in JIRRM_BOOTSTRAP_LIVE_PATHS:
        entry = source.get(path, ())
        if entry[:2] != ('100644','blob') or public.get(path, ())[:2] != ('100644','blob'):
            return []
        if path == 'engineering/governance_test.py' and retain_tests:
            if _gate_git(root,'cat-file','blob',entry[2]) != _jirrm_bootstrap_test_bytes(root,base,latest):
                return []
        elif entry != public[path]:
            return []
    return sorted(declared)


def _p0_prospective_sync_payload(old, public, source, old_tree, public_tree):
    # Full non-prospective module history and exact old seven rows must
    # survive. The public append may inherit only an actual predecessor's
    # already recorded canonical/legacy paths in that module.
    before = old.get('prospective_proposals')
    approved = public.get('prospective_proposals')
    result = source.get('prospective_proposals')
    if (not all(isinstance(rows,list) for rows in (before,approved,result))
            or len(before) != 7 or len(approved) != 10 or len(result) != 10
            or result[:7] != before
            or {k:v for k,v in old.items() if k != 'prospective_proposals'}
                != {k:v for k,v in source.items() if k != 'prospective_proposals'}):
        return False
    def canonical_field(rows):
        return True, json.dumps(rows,sort_keys=True,separators=(',',':'))
    if (_stage3_prospective_semantic_field(canonical_field(before),old_tree,current=True)
            != _stage3_prospective_semantic_field(canonical_field(approved[:7]),public_tree,current=True)):
        return False
    expected=[]
    for public_row in approved[7:]:
        ident,version = public_row['id'],public_row['version']
        _,_,_,canonical_prior = _PROSPECTIVE_REVISIONS[(ident,version)]
        prior=[r for r in before if r.get('id')==ident and r.get('version')==canonical_prior[-1]]
        if len(prior)!=1:
            return False
        row=dict(public_row)
        row['previous_versions']=[*prior[0]['previous_versions'],
                                  {'version':prior[0]['version'],'path':prior[0]['path']}]
        expected.append(row)
    return result[7:]==expected


def _p0_prospective_sync_scope(root, latest, declared, old, public, source):
    if declared != P0_PROSPECTIVE_SYNC_FILES:
        return False
    anchor = P0_PROSPECTIVE_SYNC_ANCHOR
    edge=_gate_git(root,'rev-list','--parents','-n','1',latest).decode('ascii').split()
    if (len(edge)!=3 or edge[:2]!=[latest,anchor]
            or _gate_git(root,'rev-list','--parents','-n','1',edge[2]).decode('ascii').split()!=[edge[2],anchor]):
        return False
    anchor_tree=_gate_tree(root,anchor)
    diff={p for p in anchor_tree.keys() | public.keys() if anchor_tree.get(p)!=public.get(p)
          and (anchor_tree.get(p) or public.get(p))[1]!='tree'}
    if diff!={'engineering/governance_check.py','engineering/governance_test.py'}:
        return False
    chain=_prospective_approved_chain(root,latest)
    if len(chain)!=5 or _prospective_field_at(root,anchor)!=chain[-1]:
        return False
    reg,doc='governance/governance_registry.json','governance/proposals.md'
    trees=(old,public,source)
    if any(t.get(p,())[:2]!=('100644','blob') for t in trees for p in (reg,doc)):
        return False
    # Reject duplicate keys/non-finite values; then compare complete JSON.
    for t in trees:
        _prospective_field_from_blob(root,t[reg][2])
    payload=[json.loads(_gate_git(root,'cat-file','blob',t[reg][2])) for t in trees]
    if not _p0_prospective_sync_payload(*payload,old,public):
        return False
    # Public and branch retain their exact historical document prefixes.
    # The seven-row portion was identical before this append.
    header='## 前瞻候选版本登记\n'.encode()
    initial=_gate_tree(root,PROSPECTIVE_STAGE3_ANCHOR)
    raw=[_gate_git(root,'cat-file','blob',t[doc][2]) for t in (old,initial,public,source)]
    if any(item.count(header)!=1 for item in raw):
        return False
    split=[item.split(header) for item in raw]
    return split[0][1]==split[1][1] and split[3]==[split[0][0],split[2][1]]


def _module_public_sync_paths(root, event):
    pr = event['pull_request']
    head_ref, base_ref = pr['head']['ref'], pr['base']['ref']
    p0=(head_ref,base_ref) in P0_PROSPECTIVE_SYNC_ROUTES
    locked = (P0_PROSPECTIVE_SYNC_RULES if p0 else MODULE_PUBLIC_SYNC_RULES).get((head_ref, base_ref))
    if (locked is None or pr['base'].get('sha') != locked[0]
            or type(event.get('number')) is not int
            or event['number'] <= 0 or pr.get('state') != 'open' or pr.get('draft') is not False
            or os.environ.get('GITHUB_EVENT_NAME') != 'pull_request'
            or not same_repository_pr(event, head_ref, base_ref, os.environ.get('GITHUB_REPOSITORY'))):
        return []
    base_lock, ancestor_lock, result_lock, retain_tests = locked
    base, head, merge, common, declared, applied = _checked_out_pr_changes(root, event)
    latest = _gate_git(root, 'rev-parse', '--verify',
                       'refs/remotes/origin/main^{commit}').decode('ascii').strip()
    if (base != base_lock or common != base or not declared or declared != applied
            or not _jirrm_ancestor(root, MODULE_PUBLIC_SYNC_PUBLIC_ANCHOR, latest)
            or _gate_git(root, 'merge-base', '--all', base, latest).decode('ascii').splitlines()
                != [ancestor_lock]
            or _gate_git(root, 'rev-list', '--parents', '-n', '1', head).decode('ascii').split()
                != [head, base, latest]):
        return []
    old, public, source, trial = [_gate_tree(root, sha) for sha in (base, latest, head, merge)]
    public_lock = (P0_PROSPECTIVE_SYNC_PUBLIC_DIGEST if p0 else MODULE_PUBLIC_SYNC_PUBLIC_DIGESTS.get((head_ref, base_ref), MODULE_PUBLIC_SYNC_PUBLIC_DIGEST))
    if (source != trial or _jirrm_bootstrap_digest(public) != public_lock
            or _jirrm_bootstrap_digest(source) != result_lock
            or not all(_jirrm_plain_scope(tree, declared) for tree in (old, source, trial))):
        return []
    test = 'engineering/governance_test.py'
    for path in JIRRM_BOOTSTRAP_LIVE_PATHS:
        entry = source.get(path, ())
        if entry[:2] != ('100644', 'blob') or public.get(path, ())[:2] != ('100644', 'blob'):
            return []
        if path == test and retain_tests:
            if _gate_git(root, 'cat-file', 'blob', entry[2]) != _jirrm_bootstrap_test_bytes(root, base, latest):
                return []
        elif entry != public[path]:
            return []
    if ((head_ref,base_ref) in P0_PROSPECTIVE_SYNC_ROUTES
            and not _p0_prospective_sync_scope(root,latest,declared,old,public,source)):
        return []
    # Ordinary full MQG retains immutable-original verification; source
    # signatures and actual protection require independent platform proof.
    return sorted(declared)


def _eng_admission_share_paths(root, event):
    pr = event['pull_request']
    h, b = pr['head']['ref'], pr['base']['ref']
    if ((h, b) != ENG_ADMISSION_SHARE_ROUTE or type(event.get('number')) is not int
            or event['number'] <= 0 or pr.get('state') != 'open' or pr.get('draft') is not False
            or os.environ.get('GITHUB_EVENT_NAME') != 'pull_request'
            or not same_repository_pr(event, h, b, os.environ.get('GITHUB_REPOSITORY'))):
        return []
    base, head, merge, common, declared, applied = _checked_out_pr_changes(root, event)
    latest = _gate_git(root, 'rev-parse', '--verify', 'refs/remotes/origin/main^{commit}').decode('ascii').strip()
    eng = _gate_git(root, 'rev-parse', '--verify', 'refs/remotes/origin/ENG/dev^{commit}').decode('ascii').strip()
    paths = set(ENG_ADMISSION_SHARE_BLOBS)
    if (base != latest or common != base or declared != paths or applied != paths
            or _gate_git(root, 'rev-list', '--parents', '-n', '1', head).decode('ascii').split() != [head, base]
            or not _jirrm_ancestor(root, ENG_ADMISSION_SOURCE, eng)):
        return []
    # Even if an admitted file is later deleted, do not reopen this one-use route.
    if _gate_git(root, 'rev-list', '--full-history', '--max-count=1', base, '--', *sorted(paths)).strip():
        return []
    old, pinned, source, trial = [_gate_tree(root, sha) for sha in (base, ENG_ADMISSION_SOURCE, head, merge)]
    if source != trial:
        return []
    for path, oid in ENG_ADMISSION_SHARE_BLOBS.items():
        old_source = ENG_ADMISSION_SOURCE_DOC if path == ENG_ADMISSION_DOC else oid
        if (path in old or pinned.get(path) != ('100644', 'blob', old_source)
                or source.get(path) != ('100644', 'blob', oid)):
            return []
    # Directory tree objects naturally change when adding leaves. Every other
    # leaf, including frozen entries and online LQC, must be bit-for-bit unchanged.
    old_leaves = {p: v for p, v in old.items() if v[1] != 'tree'}
    new_leaves = {p: v for p, v in source.items() if v[1] != 'tree'}
    if {p for p in old_leaves.keys() | new_leaves.keys() if old_leaves.get(p) != new_leaves.get(p)} != paths:
        return []
    return sorted(paths)


def _verified_full_only_entry_merge(root, event, paths):
    try:
        base, head, merge, common, declared, applied = _checked_out_pr_changes(root, event)
        if (declared != set(paths)
                or not _matches_full_only_governance_entries(root, base, head, merge, common, declared, applied)):
            return False
        if _signed_one_use_scope(_reviewed_governance_scope(paths)):
            # The exact group reaches main only via the signed, independently
            # reviewed replay on governance/integration. The required trusted
            # base Documentation Gate verifies every source signature, even
            # in shadow mode when the lightweight path is disabled.
            # Candidate full-check jobs receive no GitHub API token.
            pr = event['pull_request']
            if ((pr['head']['ref'], pr['base']['ref']) != ('governance/integration', 'main')
                    or pr.get('state') != 'open' or pr.get('draft') is not False):
                return False
        return True
    except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
        return False


def _document_numbering(lines):
    # Numbered sections must be sequential per parent. Unnumbered headings are permitted.
    sections = set()
    next_section = {}
    errors = []
    for line in lines:
        heading = re.match(r'^ {0,3}#{2,6}[ \t]+([0-9]+(?:\.[0-9]+)*)(?:[.、])?[ \t]+', line)
        if not heading:
            continue
        number = tuple(map(int, heading[1].split('.')))
        parent = number[:-1]
        if number[-1] != next_section.get(parent, 1) or (parent and parent not in sections):
            errors.append('章节编号缺号、重复或缺少父节: ' + heading[1])
        sections.add(number)
        next_section[parent] = number[-1] + 1
    return errors


def _document_anchors(lines):
    from collections import Counter
    anchors = set()
    duplicates = Counter()
    for line in lines:
        heading = re.match(r'^ {0,3}#{1,6}[ \t]+(.+?)\s*#*$', line)
        if heading:
            title = re.sub(r'<[^>]*>', '', heading[1]).lower().replace('\u3000', '')
            slug = re.sub(r'[^\w\- ]', '', title).replace(' ', '-')
            count = duplicates[slug]
            anchors.add(slug if count == 0 else f'{slug}-{count}')
            duplicates[slug] += 1
        anchors.update(re.findall(r'''(?:id|name)=["']([^"']+)''', line))
    return anchors


_MARKDOWN_CONTAINER = re.compile(r'^ {0,3}(?:>[ \t]?|(?:[-+*]|[0-9]{1,9}[.)])[ \t]+)')


def _without_markdown_containers(line):
    while (match := _MARKDOWN_CONTAINER.match(line)) is not None:
        line = line[match.end():]
    return line


def _document_link_lines(markdown, *, include_indented=True):
    # Indented lines may be rendered list/blockquote content. Inspect all
    # potential links, but distinguish ambiguous indentation for full fallback.
    # Explicit syntactically valid fenced literals remain excluded.
    fence = None
    previous = ''
    for raw in markdown.splitlines():
        marker = re.match(r'^ {0,3}(\x60{3,}|~{3,})(.*)$', raw)
        if marker:
            token, tail = marker.groups()
            if fence is None:
                # GFM 4.5: backtick-fence info strings cannot contain backticks.
                if token[0] != chr(96) or chr(96) not in tail:
                    fence = token
                    previous = ''
                    yield ''
                    continue
            elif token[0] == fence[0] and len(token) >= len(fence) and not tail.strip():
                fence = None
                previous = ''
                yield ''
                continue
        if fence is not None:
            line = ''
        elif re.match(r'^(?: {4}| {0,3}\t)', raw):
            folded = re.search(r'\]\([ \t]*$|^ {0,3}\[[^\]]+\]:[ \t]*$', previous)
            line = raw.lstrip() if include_indented or folded else ''
        else:
            line = raw
        previous = _without_markdown_containers(line)
        yield line


def _document_destinations(lines, *, mask_code=True):
    # Permit folded inline destinations, angle-bracket paths and balanced parentheses.
    # Ignore literal code; then validate both inline links/images and reference definitions.
    text = '\n'.join(_without_markdown_containers(line) for line in lines)
    from research.validation.docs_check import _INLINE_CODE
    if mask_code:
        text = _INLINE_CODE.sub('', text)
    for link in re.finditer(r'\]\([ \t\n]*|^ {0,3}\[[^\]\n]+\]:[ \t\n]*', text, re.M):
        start = link.end()
        if start >= len(text):
            continue
        if text[start] == '<':
            end = text.find('>', start + 1)
            if end > start and '\n' not in text[start:end]:
                yield text[start+1:end]
            continue
        depth, end = 0, start
        while end < len(text):
            token = text[end]
            if token == '\\' and end+1 < len(text):
                end += 2
                continue
            if token == '(':
                depth += 1
            elif token == ')':
                if not depth:
                    break
                depth -= 1
            elif token.isspace() or token in '<>':
                break
            end += 1
        if end > start and not depth:
            yield re.sub(r'\\([()])', r'\1', text[start:end])


def _check_governance_markdown(root, baseline, candidate, changed):
    from collections import Counter
    import posixpath
    from research.validation.docs_check import _INLINE_CODE, _markdown_body_lines, markdown_lint

    cache = {}

    def read(path):
        if path not in cache:
            cache[path] = _gate_git(root, 'cat-file', 'blob', candidate[path][2]).decode('utf-8')
        return cache[path]

    def resolve(source, target):
        url = urlsplit(target)
        if url.scheme or url.netloc:
            return None, ''
        relative = unquote(url.path)
        path = posixpath.normpath(posixpath.join(posixpath.dirname(source), relative)) if relative else source
        if path.startswith('/'):
            path = path.lstrip('/')
        return path, unquote(url.fragment)

    errors = []
    for path in sorted(changed & candidate.keys()):
        value = read(path)
        formatting, notices = markdown_lint(value, path)
        errors.extend(formatting + notices)
        lines = list(_markdown_body_lines(value))
        if not lines or not lines[0].startswith('# ') or sum(line.startswith('# ') for line in lines) != 1:
            errors.append(f'{path}: 文档必须以唯一一级标题开始')
        old = (_gate_git(root, 'cat-file', 'blob', baseline[path][2]).decode('utf-8')
               if path in baseline else '')
        existing = Counter(_document_numbering(_markdown_body_lines(old)))
        added = Counter(_document_numbering(lines)) - existing
        errors.extend(f'{path}: {msg}' for msg in added.elements())

    # Recheck existing incoming hyperlinks to affected documents, including anchors after edits.
    from html import unescape
    from html.parser import HTMLParser
    import string

    class HTMLDestinations(HTMLParser):
        def __init__(self):
            super().__init__()
            self.targets = []
            self.has_markup = False
            self.backtick_markup = False

        def handle_starttag(self, tag, attrs):
            raw = self.get_starttag_text() or ''
            self.has_markup |= bool(attrs) or tag in {'a', 'img', 'span', 'div', 'pre', 'code', 'p'}
            self.backtick_markup |= chr(96) in raw
            attr = {'a': 'href', 'img': 'src'}.get(tag)
            if attr:
                self.targets.extend(value for key, value in attrs if key == attr and value)

        def handle_comment(self, data):
            self.backtick_markup |= chr(96) in data

    def link_report(lines, *, mask_code=True):
        html = HTMLDestinations()
        text = '\n'.join(lines)
        html.feed(_INLINE_CODE.sub('', text) if mask_code else text)
        markdown = list(_document_destinations(lines, mask_code=mask_code))
        return set(markdown) | set(html.targets), html, len(markdown)

    def raw_guard(lines):
        # Only omit unambiguous lines made entirely of complete inline literals.
        # For everything else, inspect the pre-mask candidates as well. This is
        # intentionally narrower than a full Markdown parser: complex syntax
        # must not prove that the lightweight path is safe.
        candidates = []
        for line in lines:
            content = _without_markdown_containers(line)
            if _INLINE_CODE.search(content) and not _INLINE_CODE.sub('', content).strip():
                candidates.append('')
            else:
                candidates.append(line)
        return candidates

    uncertain = []
    for source, (mode, _, _) in candidate.items():
        if not source.endswith('.md') or mode != '100644':
            continue
        content = read(source)
        if not any(token in content.lower() for token in ('](', ']:', '<a', '<img')):
            continue
        lines = list(_document_link_lines(content))
        certain, _, _ = link_report(list(_document_link_lines(content, include_indented=False)))
        checked, _, _ = link_report(lines)
        raw_lines = raw_guard(lines)
        raw_text = '\n'.join(raw_lines)
        potential, markup, ref_count = link_report(raw_lines, mask_code=False)
        _, unmasked_markup, _ = link_report(lines, mask_code=False)
        # Raw HTML attributes can contain backticks without opening code spans.
        # Escaped/entity link syntax and unparsed reference/attribute syntax also
        # cannot be assumed safe. An unchanged complex source is relevant if a
        # potential destination (or decoded target basename) was edited.
        decoded = unquote(unescape(raw_text)).replace(chr(92), '')
        relevant = source in changed or any(
            posixpath.basename(path) in decoded for path in changed)
        if not relevant:
            relevant = any(resolve(source, target)[0] in changed for target in potential | checked)
        complex_syntax = (unmasked_markup.backtick_markup
                          or (markup.has_markup and chr(96) in raw_text)
                          or bool(re.search(r'\\[' + re.escape(string.punctuation) + ']', raw_text))
                          or bool(re.search(r'&(?:#[xX][0-9a-fA-F]+|#[0-9]+|[A-Za-z][A-Za-z0-9]+);', raw_text))
                          or raw_text.count('](') + raw_text.count(']:') > ref_count
                          or len(re.findall(r'\b(?:href|src)\s*=', raw_text, re.I)) > len(markup.targets))
        if relevant and complex_syntax:
            uncertain.append(f'{source}: 复杂链接语法无法可靠核验')
        for target in sorted(checked | potential):
            path, anchor = resolve(source, target)
            if path is None or (source not in changed and path not in changed):
                continue
            # A candidate hidden by code masking is never proof of a valid link.
            problems = errors if target in certain and not complex_syntax else uncertain
            if (path != '.' and path not in candidate) or path == '..' or path.startswith('../') or '\\' in path:
                problems.append(f'{source}: 目标不存在或越界: {target}')
            elif anchor and path.endswith('.md') and (candidate[path][0] != '100644'
                    or anchor not in _document_anchors(_markdown_body_lines(read(path)))):
                problems.append(f'{source}: 锚点不存在: {target}')
    return errors, uncertain


def _live_documentation_result_matches(live, event, repository, result):
    # Reconfirm the same graph after checking signatures and after reading the active rules.
    try:
        pr = event['pull_request']
        return (live.get('number') == result['number'] and live.get('state') == 'open'
                and live.get('draft') is False and live.get('mergeable') is True
                and live.get('merge_commit_sha') == result['merge']
                and same_repository_pr({'repository': event['repository'], 'pull_request': live},
                                       pr['head']['ref'], pr['base']['ref'], repository)
                and live['head'].get('sha') == result['head']
                and live['base'].get('sha') == result['base'])
    except (AttributeError, KeyError, TypeError):
        return False


def evaluate_governance_documentation(*, root, event, repository, event_name,
                                      trusted_base, merge, read_pr, read_commit,
                                      original=None, frozen_count=331):
    """Verify a trusted, exact PR test merge from Git objects; never run PR content."""
    from engineering.baseline_anchor import PREFIXES, SOURCE

    result = dict(lane='full', number=None, head=None, base=None, merge=None, verified_commits=0)
    try:
        pr = event.get('pull_request') or {}
        head, base = (pr.get(side) or {} for side in ('head', 'base'))
        if event_name not in {'pull_request_target', 'pull_request'} or (head.get('ref'), base.get('ref')) != (
                GOVERNANCE_DOCUMENTATION_HEAD, 'main'):
            return result
        if not same_repository_pr(event, head['ref'], base['ref'], repository):
            return result
        if pr.get('draft') is not False or pr.get('state') != 'open':
            return result
        number = event.get('number')
        if type(number) is not int or number <= 0 or pr.get('number') != number:
            raise ValueError('PR 编号缺失或不一致')
        head_sha, base_sha = head.get('sha'), base.get('sha')
        if not all(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha)
                   for sha in (head_sha, base_sha, merge, trusted_base)):
            raise ValueError('PR 缺少固定提交 ID')
        result.update(number=number, head=head_sha, base=base_sha, merge=merge)
        if trusted_base != base_sha:
            raise ValueError('实际可信运行基线与事件基线不同')

        def check_live():
            if not _live_documentation_result_matches(read_pr(number), event, repository, result):
                raise ValueError('实时 PR 的源、目标或试合并已变化或无法核对')

        check_live()
        common, declared, applied = _trial_merge_changes(root, base_sha, head_sha, merge)
        modified = declared | applied
        base_tree = _gate_tree(root, base_sha)
        if _stage3_active(root, base_sha, base_tree):
            errors = _stage3_tree_errors(root, merge, _gate_tree(root, merge))
            if errors:
                raise ValueError('; '.join(errors))
        if _directory_migration_admitted(root, base_sha, head_sha, merge, common, declared, applied):
            result['verified_commits'] = _verified_ricm_record_commit_count(root, common, head_sha, read_commit)
            check_live()
            return result | {'reason': '目录迁移精确登记，执行完整验收'}
        # A submitted checker must not self-authorize a different directory migration.
        # Reject structural changes outside the ordinary governance set on trusted base code
        # rather than falling through to checks controlled by the candidate.
        base_parents = _gate_git(root, 'rev-list', '--parents', '-n', '1', base_sha).decode('ascii').split()
        if (_directory_migration_policy_parent(base_sha, base_parents)
                and modified - GOVERNANCE_INTEGRATION_FILES
                and _reviewed_governance_scope(modified) is None):
            raise ValueError('跨目录治理变更须匹配父级已登记的目录迁移精确范围')
        if (_source_history_touches_paths(root, common, head_sha, REVIEWED_AGENTS_IDENTITY_BLOBS)
                and _reviewed_governance_scope(modified) is not REVIEWED_AGENTS_IDENTITY_BLOBS):
            raise ValueError('AGENTS.md 源历史须通过独立一次性精确登记，不得撤回后改走普通治理')
        if (_source_history_touches_ricm(root, common, head_sha)
                and _reviewed_governance_scope(modified) is not REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS):
            raise ValueError('RICM 专用路径源历史必须通过一次性精确登记，不得撤回后改走普通治理')
        if (_prospective_record_touched(root, common, head_sha, base_sha, merge)
                and _reviewed_governance_scope(modified) is not REVIEWED_PROSPECTIVE_RECORD_BLOBS):
            raise ValueError('前瞻专用路径须通过一次性精确登记，不得撤回后改走普通治理')
        new_documents_verified = False
        if modified & NEW_GOVERNANCE_DOCUMENTS:
            new_documents_verified = _new_governance_documents_match(
                root, base_sha, head_sha, merge, common, declared, applied, check_governance_history=True)
            if not new_documents_verified:
                raise ValueError('新登记治理专文须为来源与试合并一致的普通 Markdown 文件')
        if modified & _full_only_governance_entry_paths():
            if not _matches_full_only_governance_entries(root, base_sha, head_sha, merge,
                                                        common, declared, applied):
                raise ValueError('治理内容不符合一次性精确登记范围')
            if _signed_one_use_scope(_reviewed_governance_scope(modified)):
                result['verified_commits'] = _verified_ricm_record_commit_count(
                    root, common, head_sha, read_commit)
            check_live()
            return result | {'reason': '已登记治理内容执行完整验收'}
        if (not applied or not modified <= GOVERNANCE_DOCUMENTATION_FILES
                or not valid_branch_path(head['ref'], base['ref'], pr=number, state='open',
                                         changed=modified, same_repository=True,
                                         new_governance_documents_verified=new_documents_verified)):
            return result
        old, new = _gate_tree(root, base_sha), _gate_tree(root, merge)
        head_tree = _gate_tree(root, head_sha)
        common_tree = _gate_tree(root, common)
        if any(path in tree and tree[path][:2] != ('100644', 'blob')
               for path in modified for tree in (old, new, common_tree, head_tree)):
            return result  # Mode changes, symlinks and submodules are not plain documents.

        commits = _gate_git(root, 'rev-list', '--parents',
                            '--max-count=' + str(DOCUMENTATION_COMMIT_LIMIT + 1),
                            f'{base_sha}..{head_sha}').decode('ascii').splitlines()
        if not commits or len(commits) > DOCUMENTATION_COMMIT_LIMIT:
            raise ValueError('提交清单为空或超出受核验上限')
        for edge in commits:
            fields = edge.split()
            if len(fields) != 2:
                return result  # Nonlinear or unresolved history keeps the full controls.
            sha, parent = fields
            entries = _gate_git_list(root, 'diff', '--raw', '--no-ext-diff', '--no-renames',
                                     '--ignore-submodules=none', '-z', parent, sha)
            if len(entries) % 2:
                raise ValueError('提交范围的 Git 原始变更清单不完整')
            for metadata, path in zip(entries[::2], entries[1::2]):
                old_mode, new_mode, _, _, status = metadata.removeprefix(':').split()
                if (path not in GOVERNANCE_DOCUMENTATION_FILES or status not in {'A', 'M'}
                        or not {old_mode, new_mode} <= {'000000', '100644'}):
                    return result
            item = read_commit(sha)
            verification = (item.get('commit') or {}).get('verification') or {}
            if (item.get('sha') != sha or verification.get('verified') is not True
                    or verification.get('reason') != 'valid'):
                raise ValueError('缺少 GitHub Verified 提交签名: ' + sha)

        frozen = {path: entry for path, entry in _gate_tree(root, original or SOURCE).items()
                  if path.startswith(PREFIXES) and entry[1] != 'tree'}
        locations = (_stage3_frozen_mapping(root, old) if STAGE3_MAP in old
                     else {path: path for path in frozen})
        if len(frozen) != frozen_count or any(
                old.get(locations.get(path)) != entry or new.get(locations.get(path)) != entry
                for path, entry in frozen.items()):
            raise ValueError('固定迁移提交的历史原件缺失、对象或模式改变')
        registry = 'engineering/baseline_registry.json'
        if old.get(registry) != new.get(registry) or (original is None and registry not in new):
            raise ValueError('冻结登记与基线不一致')

        issues, uncertain = _check_governance_markdown(root, old, new, applied)
        if issues:
            return result | {'lane': 'blocked', 'reason': '治理文档检查失败', 'issues': issues}
        if uncertain:
            return result | {'reason': '缩进内容的潜在链接无法可靠核验，执行完整验收',
                             'issues': uncertain}
        check_live()
        return result | {'lane': 'documentation', 'verified_commits': len(commits),
                         'frozen_paths': len(frozen), 'files': sorted(modified)}
    except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as exc:
        # Do not dump headers, PR content or environment values into logs.
        if not isinstance(exc, ValueError) or isinstance(exc, UnicodeError):
            return result | {'lane': 'blocked', 'reason': '门禁输入或 GitHub/Git 核验失败'}
        return result | {'lane': 'blocked', 'reason': str(exc)}


def owned_documentation_checks_required(rules):
    # A complete generation must come from one strict GitHub Actions rule.
    # Individual old/new checks cannot be assembled into a third, unreviewed gate.
    legacy = {'M-RIA Documentation Gate', 'regression (ubuntu-latest)', 'regression (windows-latest)'}
    canonical = {'MQG / EQC / Trusted Documentation Gate',
                 'MQG / EQC / Regression (ubuntu-latest)',
                 'MQG / EQC / Regression (windows-latest)'}
    try:
        for rule in rules:
            if rule.get('type') != 'required_status_checks':
                continue
            parameters = rule['parameters']
            if parameters.get('strict_required_status_checks_policy') is not True:
                continue
            exact = {entry['context'] for entry in parameters['required_status_checks']
                     if type(entry.get('integration_id')) is int and entry['integration_id'] == 15368}
            if legacy <= exact or canonical <= exact:
                return True
        return False
    except (KeyError, AttributeError, TypeError):
        return False


def _github_get(repository, path):
    from urllib.request import HTTPRedirectHandler, Request, build_opener

    if (not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository)
            or not re.fullmatch(r'(?:pulls/[1-9][0-9]*|commits/[0-9a-f]{40}|rules/branches/main)', path)):
        raise ValueError('GitHub 请求身份或路径无效')

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, request, fp, code, msg, headers, newurl):
            return None

    headers = {'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'}
    token = os.environ.get('GITHUB_TOKEN')
    if not token:
        raise ValueError('缺少 GitHub 门禁令牌')
    headers['Authorization'] = 'Bearer ' + token
    request = Request(f'https://api.github.com/repos/{repository}/{path}', headers=headers)
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        data = response.read(4 * 1024 * 1024 + 1)
        if len(data) > 4 * 1024 * 1024:
            raise ValueError('GitHub 元数据超出限制')
        return json.loads(data)


def _run_documentation_shadow(*, acceptance=False):
    try:
        repository = os.environ['GITHUB_REPOSITORY']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
            raise ValueError('仓库身份无效')
        event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8'))
        event_name = os.environ.get('GITHUB_EVENT_NAME')
        base = ((event.get('pull_request') or {}).get('base') or {}).get('sha')
        if event_name == 'pull_request':
            if os.environ.get('MRIA_MERGE_SHA') != os.environ.get('GITHUB_SHA'):
                raise ValueError('当前试合并 SHA 不是被验收提交')
        elif (acceptance or event_name != 'pull_request_target'
              or base != os.environ.get('GITHUB_SHA') or base != os.environ.get('GITHUB_WORKFLOW_SHA')):
            raise ValueError('影子门禁未使用目标分支工作流与基线')
        if not base or base != _gate_git(
                ROOT, 'rev-parse', 'HEAD^{commit}').decode('ascii').strip():
            raise ValueError('工作流、工作树或可信基线不一致')

        def get(path):
            return _github_get(repository, path)

        result = evaluate_governance_documentation(
            root=ROOT, event=event, repository=repository,
            event_name=event_name, trusted_base=base,
            merge=os.environ.get('MRIA_MERGE_SHA'), read_pr=lambda n: get(f'pulls/{n}'),
            read_commit=lambda sha: get(f'commits/{sha}'))
        if event_name == 'pull_request' and result['lane'] == 'documentation':
            # Ordinary PR jobs use read-only permissions and run the base checker.
            # Verify the actual workflow commit has exactly the gate files from
            # the trusted base and the checked merge, before emitting any lane.
            workflow_sha = os.environ.get('GITHUB_WORKFLOW_SHA', '')
            if not re.fullmatch(r'[0-9a-f]{40}', workflow_sha):
                raise ValueError('无法核验当前工作流提交')
            trees = [_gate_tree(ROOT, sha) for sha in (base, result['merge'], workflow_sha)]
            if not _trusted_mqg_workflows_match(*trees):
                raise ValueError('实际工作流与可信基线不一致')
        if acceptance and result['lane'] == 'documentation':
            if not owned_documentation_checks_required(get('rules/branches/main')):
                result.update(lane='full', reason='三个 GitHub Actions 必需检查或严格最新基线策略尚未同时生效')
            elif not _live_documentation_result_matches(get(f"pulls/{result['number']}"), event, repository, result):
                result.update(lane='blocked', reason='读取保护规则后 PR 的源、目标或试合并已变化')
    except (KeyError, OSError, ValueError, subprocess.SubprocessError):
        result = {'lane': 'blocked', 'reason': '无法从可信运行基线读取 PR 与 Git 对象'}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if acceptance and result['lane'] == 'documentation':
        with Path(os.environ['GITHUB_OUTPUT']).open('a', encoding='utf-8') as output:
            output.write('lane=documentation\n')
    return int(result['lane'] == 'blocked')


def _print_diagnostic(message, *, file=None):
    """Keep the gate result independent of a redirected console's code page."""
    stream = sys.stdout if file is None else file
    encoding = getattr(stream, 'encoding', None)
    if encoding:
        # Represent unsupported characters losslessly instead of suppressing
        # the diagnostic or turning a valid gate result into an encoding error.
        message = message.encode(encoding, errors='backslashreplace').decode(encoding)
    print(message, file=stream)


def main():
    parser = argparse.ArgumentParser()
    gate = parser.add_mutually_exclusive_group()
    gate.add_argument('--documentation-shadow', action='store_true')
    gate.add_argument('--documentation-acceptance', action='store_true')
    parser.add_argument('--head')
    parser.add_argument('--base')
    parser.add_argument('--pr', type=int)
    parser.add_argument('--state')
    parser.add_argument('--changed', action='append')
    args = parser.parse_args()
    if args.documentation_shadow or args.documentation_acceptance:
        return _run_documentation_shadow(acceptance=args.documentation_acceptance)
    prospective_route_denied = False
    same_repository = False
    reviewed_entries_verified = False
    new_governance_documents_verified = False
    mqg_ci_verified = False
    validation_main_sync_verified = False
    v004_sync_verified = False
    directory_migration_verified = False
    jirrm_route_verified = False
    jirrm_wrong_owner = False
    module_public_sync_verified = False
    stage3_sync_verified = False
    eng_admission_share_verified = False
    # CI 显式传入 PR 头和目标；本机可省略。
    if not args.head and not args.base:
        args.head, args.base = os.environ.get('GITHUB_HEAD_REF'), os.environ.get('GITHUB_BASE_REF')
        event = os.environ.get('GITHUB_EVENT_PATH')
        if event and args.head and args.base:
            payload = json.loads(Path(event).read_text(encoding='utf-8'))
            args.pr = payload.get('number')
            args.state = payload.get('pull_request', {}).get('state')
            same_repository = os.environ.get('GITHUB_EVENT_NAME') == 'pull_request' and same_repository_pr(
                payload, args.head, args.base, os.environ.get('GITHUB_REPOSITORY'))
            # 重命名按删除和新增处理，核验原路径和目标路径。
            proc = subprocess.run(['git','diff','--no-renames','--name-only','-z', 'origin/'+args.base+'...HEAD'], cwd=ROOT, capture_output=True)
            if proc.returncode: _print_diagnostic('无法核对 PR 变更范围', file=sys.stderr); return 1
            args.changed = [x.decode('utf-8') for x in proc.stdout.split(b'\0') if x]
            governance_route = (args.head, args.base) in {
                ('CORE/dev', 'governance/integration'), ('governance/integration', 'main')}
            # On both governance routes inspect the declared source and
            # applied trial merge, not just the checked-out net diff. An
            # omitted exact-group path must not evade its one-use proof.
            try:
                base, head, merge, common, declared, applied = _checked_out_pr_changes(ROOT, payload)
                touched = declared | applied
                directory_migration_verified = (same_repository and
                    (args.head, args.base) == ('governance/integration', 'main') and
                    (payload.get('pull_request') or {}).get('draft') is False and
                    _directory_migration_admitted(ROOT, base, head, merge, common, declared, applied))
                if directory_migration_verified:
                    args.changed = sorted(touched)
                if not directory_migration_verified and touched & NEW_GOVERNANCE_DOCUMENTS:
                    args.changed = sorted(touched)
                    new_governance_documents_verified = same_repository and _new_governance_documents_match(
                        ROOT, base, head, merge, common, declared, applied,
                        check_governance_history=governance_route)
                if (args.head, args.base) == V004_SYNC_ROUTE:
                    v004_sync_verified = (same_repository and
                        (payload.get('pull_request') or {}).get('draft') is False and
                        _v004_exact_staged_core_sync(ROOT, base, head, merge, common, declared, applied))
                    if not v004_sync_verified:
                        args.changed = []
                if governance_route and not directory_migration_verified:
                    agents_history = _source_history_touches_paths(
                        ROOT, common, head, REVIEWED_AGENTS_IDENTITY_BLOBS)
                    ricm_history = _source_history_touches_ricm(ROOT, common, head)
                    prospective_history = _prospective_record_touched(ROOT, common, head, base, merge)
                    if ((agents_history and _reviewed_governance_scope(touched) is not REVIEWED_AGENTS_IDENTITY_BLOBS)
                            or (ricm_history and _reviewed_governance_scope(touched) is not REVIEWED_RICM_CONDITIONAL_RECORD_BLOBS)
                            or (prospective_history and _reviewed_governance_scope(touched) is not REVIEWED_PROSPECTIVE_RECORD_BLOBS)):
                        args.changed = []  # A net ordinary diff cannot hide withdrawn exact-scope edits.
                    elif touched & _full_only_governance_entry_paths():
                        args.changed = sorted(touched)
                        reviewed_entries_verified = same_repository and _verified_full_only_entry_merge(
                            ROOT, payload, args.changed)
            except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
                if governance_route:
                    args.changed = []  # An unverifiable graph cannot prove scope.
            jirrm_route = _jirrm_route_kind(args.head, args.base)
            if (args.head, args.base) == ENG_ADMISSION_SHARE_ROUTE:
                try:
                    args.changed = _eng_admission_share_paths(ROOT, payload)
                    eng_admission_share_verified = bool(args.changed)
                except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
                    args.changed = []
            elif (args.head, args.base) in STAGE3_SYNC_ROUTES:
                try:
                    args.changed = _stage3_branch_sync_paths(ROOT, payload)
                    stage3_sync_verified = bool(args.changed)
                except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
                    args.changed = []
            elif (args.head, args.base) in MODULE_PUBLIC_SYNC_RULES or (args.head,args.base) in P0_PROSPECTIVE_SYNC_ROUTES:
                try:
                    args.changed = _module_public_sync_paths(ROOT, payload)
                    module_public_sync_verified = bool(args.changed)
                except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
                    args.changed = []
            elif jirrm_route is not None:
                try:
                    args.changed = _jirrm_pr_paths(ROOT, payload) if same_repository else []
                    jirrm_route_verified = bool(args.changed)
                except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
                    args.changed = []
            elif _other_module_task_route(args.head, args.base):
                try:
                    base, head, merge, common, declared, applied = _checked_out_pr_changes(ROOT, payload)
                    jirrm_wrong_owner = (any(_jirrm_touched_path(p) for p in declared | applied)
                                         or _jirrm_wrong_owner_history(ROOT, base, head))
                except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
                    jirrm_wrong_owner = True
            if args.base == 'main' and re.fullmatch(r'ci/[^/\s]+', args.head):
                changed = set(args.changed)
                base_sha = (payload.get('pull_request') or {}).get('base', {}).get('sha')
                try:
                    if (changed & (MQG_CANONICAL_WORKFLOWS | {MQG_ENG_ENTRY, MQG_LQC_SHADOW_WORKFLOW})
                            or changed & (MQG_LEGACY_WORKFLOWS | MQG_LEGACY_YAML_ALIASES)
                            and _gate_tree(ROOT, base_sha).keys() & MQG_CANONICAL_WORKFLOWS):
                        mqg_ci_verified = same_repository and _mqg_ci_pr_matches(ROOT, payload, changed)
                        if not mqg_ci_verified:
                            args.changed = []  # Reject missing, duplicate or unproven workflow paths.
                except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
                    args.changed = []
            if _research_validation_legacy_route(args.head, args.base):
                try:
                    args.changed = _research_validation_pr_paths(ROOT, payload)
                    validation_main_sync_verified = bool(args.changed) and (
                        args.head, args.base) == (RESEARCH_VALIDATION_SYNC_MAIN, RESEARCH_VALIDATION_DEV)
                except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
                    args.changed = []
            if (not governance_route and not stage3_sync_verified
                    and not (module_public_sync_verified and (args.head,args.base) in P0_PROSPECTIVE_SYNC_ROUTES)):
                try:
                    prospective_route_denied = not _prospective_non_governance_pr_matches(
                        ROOT, payload, os.environ.get('GITHUB_SHA'), os.environ.get('GITHUB_REPOSITORY'))
                except (AttributeError, KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError):
                    prospective_route_denied = True
    errors = check_registry(load_registry(), ROOT)
    try:
        errors.extend(_stage3_tree_errors(ROOT, 'HEAD', _gate_tree(ROOT, 'HEAD')))
    except (ValueError, OSError, TypeError, subprocess.SubprocessError) as exc:
        errors.append('无法核验第三阶段根目录与冻结映射: ' + str(exc))
    if prospective_route_denied:
        errors.append('非治理路径不能改写、撤回或伪造前瞻候选登记；仅接收实际公共主线的已审记录')
    try:
        history = _historical_markdown_context(ROOT, _gate_tree(ROOT, 'HEAD'))
    except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        history = None
        errors.append('无法核验历史路径映射: '+str(exc))
    for path in ROOT.rglob('*.md'):
        if '.git' not in path.parts:
            text = path.read_text(encoding='utf-8', errors='replace')
            errors.extend(check_markdown_text(text, path, ROOT, history) if history is not None
                          else check_markdown_text(text, path, ROOT))
    if bool(args.head) != bool(args.base): errors.append('必须同时指定 head 和 base')
    elif args.head and not valid_branch_path(args.head,args.base,pr=args.pr,state=args.state,changed=args.changed,exceptions=load_registry().get('branch_exceptions', []), same_repository=same_repository, reviewed_entries_verified=reviewed_entries_verified, new_governance_documents_verified=new_governance_documents_verified, mqg_ci_verified=mqg_ci_verified, validation_main_sync_verified=validation_main_sync_verified, v004_sync_verified=v004_sync_verified, directory_migration_verified=directory_migration_verified, jirrm_route_verified=jirrm_route_verified, jirrm_wrong_owner=jirrm_wrong_owner, module_public_sync_verified=module_public_sync_verified, eng_admission_share_verified=eng_admission_share_verified, stage3_sync_verified=stage3_sync_verified): errors.append('PR 目标与分支归属不匹配，请使用正常集成路径或核对既有异常登记')
    _print_diagnostic('\n'.join(errors) if errors else '治理结构检查通过；工程合并由项目负责人决定，科学验收及正式发布仍须满足适用条件。')
    return bool(errors)


if __name__ == '__main__':
    sys.exit(main())
