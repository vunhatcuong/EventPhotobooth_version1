import json
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(sys.executable if getattr(sys, 'frozen', False) else __file__).resolve().parent
if not getattr(sys, 'frozen', False):
    ROOT = ROOT.parent


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.replace(temp, path)
        finally:
            f.close()
            temp.unlink(missing_ok=True)


def save_json(path, value):
    atomic(path, json.dumps(value, indent=2, ensure_ascii=False).encode())


def setup_log(path, level):
    path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=level, format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[RotatingFileHandler(path, maxBytes=5000000, backupCount=3, encoding='utf8')],
                        force=True)
