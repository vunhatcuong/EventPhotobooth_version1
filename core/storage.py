import json
import logging
import re
from dataclasses import asdict
from threading import RLock
from io import BytesIO
from PIL import Image
from core.session import Session
from core.utils import ROOT, atomic, save_json
from core.image_processor import compose


class Storage:
    def __init__(self, cfg):
        self.cfg = cfg
        self.root = ROOT / cfg.storage.output_directory / cfg.event.name
        self.lock = RLock()
        self.records = {}
        self.sessions = self.root/'sessions'
        for folder in (self.sessions, self.root/'originals', self.root/'final'):
            folder.mkdir(parents=True, exist_ok=True)
        for path in self.sessions.glob('*.json'):
            try:
                s = Session(**json.loads(path.read_bytes()))
                for item in s.originals+[s.final_image]:
                    if item and not (self.root/item).resolve().is_relative_to(self.root.resolve()):
                        raise ValueError('Invalid history path')
                if s.session_id != path.stem or not s.session_id.isdecimal():
                    raise ValueError()
                changed = False
                if s.status in ('selecting','capturing','preview'):
                    s.status = 'interrupted'
                    changed = True
                for job in s.print_jobs:
                    if job['status']=='submitting':
                        job['status']='unknown'
                        changed = True
                if changed:
                    self.save(s)
                self.records[s.session_id] = s
            except (ValueError, KeyError, TypeError):
                logging.error('Invalid session %s', path.name)
        self.next = 1+max((int(p.stem.split('_')[0]) for d in ('sessions','originals','final')
                           for p in (self.root/d).iterdir() if p.stem.split('_')[0].isdecimal()), default=0)

    def event_names(self):
        from core.config import Event
        names = {self.cfg.event.name}
        try:
            for folder in self.root.parent.iterdir():
                try:
                    name = Event(name=folder.name).name
                    if name == self.cfg.event.name or folder.resolve(strict=True) != folder:
                        continue
                    if all((folder / part).is_dir() for part in ('sessions', 'originals', 'final')):
                        names.add(name)
                except (ValueError, OSError, RuntimeError):
                    continue
        except OSError:
            logging.warning('Cannot list event directories')
        return sorted(names, key=str.casefold)

    def save(self, s):
        with self.lock:
            save_json(self.sessions/(s.session_id+'.json'), asdict(s))
            self.records[s.session_id] = s
            return s

    def begin(self):
        with self.lock:
            s = Session(f'{self.next:04d}')
            self.next += 1
            return self.save(s)

    def original(self, s, data):
        with Image.open(BytesIO(data)) as photo:
            if photo.format != 'JPEG':
                raise ValueError('Invalid capture')
            photo.load()
        name = 'originals/'+s.name(len(s.originals)+1)
        atomic(self.root/name, data)
        s.originals.append(name)
        try:
            self.save(s)
        except Exception:
            s.originals.pop()
            raise
        return name

    def final(self, s, frame):
        data = compose(frame, [self.root/path for path in s.originals],
                       self.cfg.storage.jpeg_quality, self.cfg.printing.dpi)
        name = 'final/'+s.name()
        atomic(self.root/name, data)
        s.final_image, s.status = name, 'preview'
        self.save(s)
        return name

    def clear_event(self, expected):
        with self.lock:
            if not self.records or expected != {sid: s.created_at for sid, s in self.records.items()}:
                raise ValueError('Session list changed')
            if any(j['status'] in ('queued', 'submitting')
                   for s in self.records.values() for j in s.print_jobs):
                raise ValueError('Printing in progress')
            folders = (self.sessions, self.root/'originals', self.root/'final')
            if any(folder.resolve(strict=True) != folder for folder in folders):
                raise ValueError('Unsafe event directory')

            # Include earlier takes, even when the current session no longer references them.
            photos = {sid: [] for sid in self.records}
            for folder, pattern in ((folders[1], r'([0-9]+)_[0-9]{2,}(?:_a[0-9]+)?\.jpg'),
                                    (folders[2], r'([0-9]+)(?:_a[0-9]+)?\.jpg')):
                for path in folder.iterdir():
                    match = re.fullmatch(pattern, path.name)
                    if match and match[1] in photos:
                        photos[match[1]].append(path)
            removed = 0
            for sid, paths in photos.items():
                try:
                    for path in paths:
                        path.unlink(missing_ok=True)
                    (self.sessions/(sid+'.json')).unlink(missing_ok=True)
                except OSError:
                    logging.exception('Unable to clear session %s', sid)
                    continue
                del self.records[sid]
                removed += 1
            return dict(removed=removed, remaining=len(self.records))

    def retake(self,s):
        s.attempt += 1
        s.originals, s.final_image, s.status = [], '', 'capturing'
        return self.save(s)
