"""Offline EventPhotobooth license verification."""
import base64
import json
import subprocess
import uuid
from datetime import date, datetime, timezone
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PRODUCT = 'EVENT_PHOTOBOOTH'
PUBLIC_KEY = ''


def machine_id():
    command = '(Get-CimInstance Win32_ComputerSystemProduct -ErrorAction Stop).UUID'
    result = subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],
                            capture_output=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    device = uuid.UUID(result.stdout.decode('utf-8-sig').strip())
    if device.int in (0, (1<<128)-1):
        raise ValueError('Invalid SMBIOS UUID')
    return str(device).upper()


def verify(path, device, public=PUBLIC_KEY):
    try:
        if not public or not path.is_file() or path.stat().st_size>20000:
            return False
        line = path.read_text(encoding='ascii').strip()
        if not line.startswith('license:'):
            return False
        raw, signature = [base64.b64decode(x,validate=True) for x in line[8:].split('.')]
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public)).verify(signature, raw)
        payload = json.loads(raw)
        expiry = payload['expires']
        return (payload['product']==PRODUCT and payload['machine']==device and
                (expiry=='lifetime' or date.fromisoformat(expiry)>=datetime.now(timezone.utc).date()))
    except (InvalidSignature, OSError, ValueError, TypeError, KeyError):
        return False
