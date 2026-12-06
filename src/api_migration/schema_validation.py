"""Standards validator fallback for Windows source-only installations."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from .jsonio import ContractError


def powershell_validate(value, schema):
    executable = shutil.which('pwsh')
    if not executable:
        raise ContractError('Install the pinned jsonschema dependency or PowerShell 7.4+')
    # Fixed program; input values and paths are data, never interpolated code.
    script = '''param($InputFile, $SchemaFile)
$ErrorActionPreference = 'Stop'
$ok = Get-Content -LiteralPath $InputFile -Raw | Test-Json -SchemaFile $SchemaFile -ErrorAction SilentlyContinue
if (-not $ok) { exit 1 }
'''
    with tempfile.TemporaryDirectory(prefix='migration-schema-') as directory:
        path = Path(directory)
        (path/'value.json').write_text(json.dumps(value, allow_nan=False), encoding='utf-8')
        (path/'validate.ps1').write_text(script, encoding='utf-8')
        result = subprocess.run([executable, '-NoLogo', '-NoProfile', '-NonInteractive', '-File',
            str(path/'validate.ps1'), str(path/'value.json'), str(schema.absolute())],
            capture_output=True, timeout=30)
        if result.returncode:
            raise ContractError('JSON Schema validation failed; input values withheld')
