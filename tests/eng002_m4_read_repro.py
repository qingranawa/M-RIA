"""Demonstrate peak allocations of the old and corrected input read patterns."""
from pathlib import Path
import tempfile
import tracemalloc

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory) / 'large.json'
    with path.open('wb') as stream:
        stream.truncate(64_000_000)
    tracemalloc.start()
    content = path.read_text(encoding='utf-8')
    old = tracemalloc.get_traced_memory()[1]
    del content
    tracemalloc.stop()
    tracemalloc.start()
    with path.open('rb') as stream:
        content = stream.read(4_000_001)
    new = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    print('file_bytes=64000000 old_read_text_peak_bytes=', old,
          'bounded_read_peak_bytes=', new, 'bounded_bytes=', len(content))
