"""DCI provenance for exactly two approved IRRM historical reading editions."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import subprocess

from research.validation.docs_check import _markdown_parts, document_completeness, markdown_lint


_ANCESTOR = '8169cbf530bfb2139b23a9f433da3569e190802f'
_DECLARATION = re.compile(r'<!-- mria-historical-reading: ([a-z0-9-]+) -->')
_ORIGINAL_BODY = '\n<!-- mria-historical-original-body -->\n'
_REPORT = 'research_report'


@dataclass(frozen=True)
class _Pair:
    key: str
    source: str
    sha256: str
    edition: str
    edition_sha256: str
    ancestor_source: str | None = None


# Fixed authorization, not a manifest supplied by the candidate checkout or Markdown.
# Any new pair or scope requires its own governance review, not a new document marker.
_PAIRS = (
    _Pair('round2', 'research/IRRM/stages/M5/M5-Round2/README.md',
          'b65763513e4c2c52ab4989967e2e18b43b9c8842261111634b7a1526388034c6',
          'research/IRRM/stages/M5/M5-Round2/report-release-reading.md',
          'ddf757bdf7faef115c1272f3d120b36813056fad90fa0b62dd1e296e9f2a1ebf',
          'modules/IRRM/research/M5-Round2/README.md'),
    _Pair('jr01', 'research/JIRRM/reviews/technical/JR01独立理论复核与限定范围验收建议.md',
          'd1bdfa7f20cd155aa03d2fa220de17c0bedfca5115c4a04542a173406618d9a0',
          'research/JIRRM/reviews/technical/JR01独立理论复核-发布阅读版.md',
          '7771ce13065ada29184758dc18c2bc9b36898d11d835950b9bbeb4a1d1754f3e',
          'modules/IRRM/research/M5E-JR01/JR01独立理论复核与限定范围验收建议.md'),
)


def _git(root: Path, *args: str):
    return subprocess.run(['git', '--no-replace-objects', *args], cwd=root, capture_output=True)


def _read(path: Path, root: Path):
    if not path.is_file() or path.resolve() != path.absolute() or not path.is_relative_to(root):
        return None
    return path.read_bytes()


def _sha(data: bytes):
    return hashlib.sha256(data).hexdigest()


def _canonical_jr01(original: str):
    # Two pre-existing malformed table rows: 42 has two mathematical pipes, 46 one.
    lines = original.splitlines(keepends=True)
    for index, old, count in ((41, 'MRC(a|', 2), (45, 'θ)|X)', 1)):
        if len(lines) <= index or lines[index].count(old) != count:
            return None
        lines[index] = lines[index].replace(old, old.replace('|', r'\|'))
    return ''.join(lines)


def historical_reading_editions(root: Path):
    """Return selected files, accepted named diagnostics, and all paired-artifact failures."""
    root = root.resolve()
    paths = set()
    accepted = {}
    declarations: dict[str, list[str]] = defaultdict(list)
    errors = []
    keys = {pair.key for pair in _PAIRS}
    for path in sorted(root.rglob('*.md')):
        rel = path.relative_to(root).as_posix()
        if '.git' in path.relative_to(root).parts or path.is_symlink():
            continue
        try:
            for key in _DECLARATION.findall(path.read_text(encoding='utf8', errors='replace')):
                declarations[key].append(rel)
                if key not in keys:
                    errors.append(f'{rel}: unknown historical reading declaration {key!r}')
        except OSError as ex:
            errors.append(f'{rel}: cannot check historical reading declaration: {ex}')
    ancestor = _git(root, 'merge-base', '--is-ancestor', _ANCESTOR, 'HEAD').returncode == 0
    relevant = declarations or any((root / rel).exists() or (root / rel).is_symlink()
                                   for pair in _PAIRS for rel in (pair.source, pair.edition))
    if not ancestor and not relevant:
        # Unrelated branches still receive normal checks, but can never claim a pair.
        return paths, accepted, errors
    if not ancestor:
        errors.append(f'Historical reading editions: required original Git ancestor {_ANCESTOR} is missing')
        return paths, accepted, errors
    for pair in _PAIRS:
        source, edition = root / pair.source, root / pair.edition
        start = len(errors)
        try:
            src, view = _read(source, root), _read(edition, root)
        except OSError as ex:
            errors.append(f'{pair.source}: cannot read historical pair: {ex}')
            continue
        paths.update(path for payload, path in ((src, source), (view, edition)) if payload is not None)
        if declarations.get(pair.key) != [pair.edition]:
            errors.append(f'{pair.edition}: expected one canonical declaration for {pair.key!r}')
        if view is None:
            errors.append(f'{pair.edition}: missing reading edition or not a regular repository path')
        archived = _git(root, 'show', f'{_ANCESTOR}:{pair.ancestor_source or pair.source}')
        if archived.returncode or _sha(archived.stdout) != pair.sha256:
            errors.append(f'{pair.source}: Git ancestor original SHA-256 mismatch')
        if src is None or _sha(src) != pair.sha256 or src != archived.stdout:
            errors.append(f'{pair.source}: original SHA-256/path does not match the Git ancestor')
        if src is None or view is None:
            continue
        try:
            original, reading = src.decode('utf8'), view.decode('utf8')
        except UnicodeDecodeError as ex:
            errors.append(f'{pair.edition}: original or reading edition is not UTF-8: {ex}')
            continue
        visible = re.sub(r'<!--.*?-->', '', reading, flags=re.DOTALL)
        link = re.compile(r'\[[^\]\r\n]+\]\(' + re.escape(source.name) + r'\)')
        if not any(link.search(part) for part, editable in _markdown_parts(visible) if editable):
            errors.append(f'{pair.edition}: reading edition must link its exact original')
        if _sha(view) != pair.edition_sha256:
            errors.append(f'{pair.edition}: reading edition differs from the reviewed SHA-256')
        strict_lint, _ = markdown_lint(reading, pair.edition)
        errors.extend(strict_lint)
        errors.extend(f'{pair.edition}: {item}' for item in document_completeness(_REPORT, reading))

        if pair.key == 'round2':
            gate = 'DCI-08'
            diagnostics = document_completeness(_REPORT, original)
            expected = [f'{_REPORT}: missing required section marker {name}'
                        for name in ('研究问题', '方法', '局限')]
        else:
            gate = 'DCI-01'
            diagnostics, _ = markdown_lint(original, pair.source)
            expected = [f'{pair.source}:{line}: Markdown table row has {cols} columns; expected 3'
                        for line, cols in ((42, 5), (46, 4))]
            prefix, marker, body = reading.partition(_ORIGINAL_BODY)
            canonical = _canonical_jr01(original)
            if not prefix or not marker or canonical is None or body != canonical:
                errors.append(f'{pair.edition}: canonical original body may differ only by the three exact table escapes')
        if diagnostics != expected:
            errors.append(f'{pair.source}: historical {gate} diagnostics differ from the approved scope: {diagnostics!r}')
        if len(errors) == start:
            accepted[pair.source] = {
                'source': pair.source, 'source_sha256': pair.sha256, 'ancestor': _ANCESTOR,
                'reading_edition': pair.edition, 'reading_edition_sha256': pair.edition_sha256,
                'gate': gate, 'verified_legacy_diagnostics': diagnostics,
            }
    return paths, accepted, errors
