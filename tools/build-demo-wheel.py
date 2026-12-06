"""Build the first-party offline dependency deterministically, without build hooks."""
import base64
import csv
import hashlib
import io
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parents[1]
repository = root / 'examples/invoice-repo'
dist = 'invoice_codec-0.1.0.dist-info'
files = {
    'invoice_codec/__init__.py': (root/'fixtures/dependency/invoice_codec.py').read_bytes(),
    dist+'/METADATA': b'Metadata-Version: 2.1\nName: invoice-codec\nVersion: 0.1.0\nSummary: First-party Phase 2 offline dependency fixture\n',
    dist+'/WHEEL': b'Wheel-Version: 1.0\nGenerator: api-migration-phase2\nRoot-Is-Purelib: true\nTag: py3-none-any\n',
}
record = io.StringIO()
writer = csv.writer(record, lineterminator='\n')
for name, data in sorted(files.items()):
    writer.writerow([name, 'sha256='+base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode(), len(data)])
writer.writerow([dist+'/RECORD', '', ''])
files[dist+'/RECORD'] = record.getvalue().encode()
wheel = repository/'wheelhouse/invoice_codec-0.1.0-py3-none-any.whl'
wheel.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(wheel, 'w', zipfile.ZIP_DEFLATED) as archive:
    for name, data in sorted(files.items()):
        archive.writestr(zipfile.ZipInfo(name, (2020,1,1,0,0,0)), data)
(repository/'requirements.lock').write_text('invoice-codec==0.1.0 --hash=sha256:'+hashlib.sha256(wheel.read_bytes()).hexdigest()+'\n')
print(wheel.name, hashlib.sha256(wheel.read_bytes()).hexdigest())
