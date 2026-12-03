#!/usr/bin/env python3
"""Export portable project source, excluding credentials, hosting identity and caches."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {'node_modules','.next','out','.git','.openai','.sites-runtime','.venv',
            '__pycache__','.pytest_cache','artifacts','coverage'}

def include(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in EXCLUDED or part.startswith('.sites-checkout') for part in rel.parts):
        return False
    if rel.parts[:2] in [('data','raw'),('data','staging'),('data','exports')]:
        return False
    if path.name.startswith('.env') and path.name != '.env.example':
        return False
    if path.suffix in {'.pyc','.log','.tsbuildinfo'} or path.name == 'CONTRACT.md':
        return False
    return path.is_file() and not path.is_symlink()

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve()
    if output.is_relative_to(ROOT):
        raise SystemExit('Write archives outside the source directory.')
    output.parent.mkdir(parents=True,exist_ok=True)
    files=sorted(p for p in ROOT.rglob('*') if include(p))
    manifest={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    with ZipFile(output,'w',ZIP_DEFLATED,compresslevel=9) as archive:
        for p in files:
            archive.write(p,Path('privacy-atlas-mvp')/p.relative_to(ROOT))
        archive.writestr('privacy-atlas-mvp/SOURCE_MANIFEST.json',json.dumps(manifest,indent=2))
    with ZipFile(output) as archive:
        assert archive.testzip() is None
        assert 'privacy-atlas-mvp/compose.yaml' in archive.namelist()
        assert 'privacy-atlas-mvp/public/tiles/institutions.pmtiles' in archive.namelist()
    print(json.dumps({'path':str(output),'files':len(files),'bytes':output.stat().st_size,
                      'sha256':hashlib.sha256(output.read_bytes()).hexdigest()},indent=2))
