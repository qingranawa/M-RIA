"""Compute canonical JSON SHA-256; not an external seal or signature."""
import json, sys
from pathlib import Path
from joint import canonical_hash
if __name__=='__main__':
    print(canonical_hash(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))))
