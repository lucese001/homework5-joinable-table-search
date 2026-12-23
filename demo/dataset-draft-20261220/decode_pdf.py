import base64, hashlib, json, sys
from pathlib import Path
source, target, expected = sys.argv[1:]
output = Path(target)
if output.exists():
    raise FileExistsError(output)
data = base64.b64decode(Path(source).read_text(encoding='ascii').strip(), validate=True)
assert data.startswith(b'%PDF-') and len(data) == int(expected)
output.write_bytes(data)
print(json.dumps({'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}))
