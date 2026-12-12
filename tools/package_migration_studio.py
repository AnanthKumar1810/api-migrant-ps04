"""Package the current reviewed app; never include local histories or keys.

python tools/package_migration_studio.py --runtime PATH_TO_OFFICIAL_EMBED_RUNTIME --output OUTPUT_DIRECTORY
The supplied runtime must be the already qualified Python 3.12.10 Windows x64
embedded distribution. This command performs no download or dependency install.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import zipfile

REPO = Path(__file__).resolve().parent.parent
ROOT = REPO / 'migration-studio'


def included(path):
    relative = path.relative_to(ROOT)
    if not path.is_file() or any(part in ('.state', '__pycache__', '.git', 'runtime', 'node_modules') for part in relative.parts):
        return False
    if path.suffix == '.pyc' or path.name.startswith('.env') or path.suffix == '.key':
        return False
    if path.name in ('PACKAGE_MANIFEST.json', 'RELEASE_1_1.html', 'RELEASE_CHECKLIST.md', 'ARCHITECTURE_REVIEW.html', 'SEMANTIC_MAPPINGS.html'):
        return False
    if relative.parts[0] == 'evidence' and not (path.name.startswith('v1-6-') or path.name == 'architecture-benchmark.json'):
        return False
    return True


def manifest_for(paths, base, kind):
    return {'package': 'API Migration Agent / Migration Studio 1.6.0', 'distribution': kind,
        'runtime_included': kind == 'Windows',
        'requirements': 'Windows x64 (Python 3.12.10 runtime bundled)' if kind == 'Windows' else 'Python 3.12 or newer; vendor dependencies included',
        'runtime_source': 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip',
        'files': [{'path': p.relative_to(base).as_posix(), 'bytes': p.stat().st_size,
                   'sha256': hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(paths)],
        'excluded': ['.state', '__pycache__', 'credentials', 'historical evidence'],
        'integrity_scope': 'Corruption detection only, not authenticated producer identity.'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert (args.runtime / 'python.exe').is_file() and (args.runtime / 'LICENSE.txt').is_file()
    args.output.mkdir(parents=True, exist_ok=True)
    stage = args.output / 'migration-studio-1.6'
    stage.mkdir(exist_ok=False)
    files = sorted(p for p in ROOT.rglob('*') if included(p))
    keys = [os.environ[k].encode() for k in ('GEMINI_API_KEY', 'OPENAI_API_KEY', 'GH_TOKEN', 'GITHUB_TOKEN') if os.environ.get(k)]
    for path in files:
        assert not any(key in path.read_bytes() for key in keys), 'Credential scan failed.'
        target = stage / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    source_manifest = manifest_for(files, ROOT, 'Source')
    (ROOT / 'PACKAGE_MANIFEST.json').write_text(json.dumps(source_manifest, indent=2), encoding='utf-8')
    shutil.copytree(args.runtime, stage / 'runtime', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    results = []
    for kind in ('Windows', 'Source'):
        paths = [p for p in stage.rglob('*') if p.is_file() and p.name != 'PACKAGE_MANIFEST.json'
                 and (kind == 'Windows' or p.relative_to(stage).parts[0] != 'runtime')]
        manifest = manifest_for(paths, stage, kind)
        manifest_text = json.dumps(manifest, indent=2)
        if kind == 'Windows':
            (stage / 'PACKAGE_MANIFEST.json').write_text(manifest_text, encoding='utf-8')
        archive_path = args.output / ('API_Migration_Agent_1_6_' + kind + '.zip')
        with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(paths):
                archive.write(path, 'migration-studio/' + path.relative_to(stage).as_posix())
            archive.writestr('migration-studio/PACKAGE_MANIFEST.json', manifest_text)
        with zipfile.ZipFile(archive_path) as archive:
            assert archive.testzip() is None
        results.append({'archive': archive_path.name, 'bytes': archive_path.stat().st_size,
                        'sha256': hashlib.sha256(archive_path.read_bytes()).hexdigest(), 'files': len(paths) + 1,
                        'zip_integrity': 'passed', 'credential_scan': 'passed'})
    (args.output / 'API_Migration_Agent_1_6_Archives.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
