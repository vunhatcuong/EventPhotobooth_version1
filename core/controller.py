import logging
from concurrent.futures import Future, ThreadPoolExecutor
from uuid import uuid4
from PySide6.QtCore import QObject, Property, Signal, Slot, QTimer, Qt
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider
from core.utils import ROOT
from core.storage import Storage
from core.template import detect
from hardware.camera.camera_process import CameraProcess


class View(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.Image)
        self.image = QImage()

    def requestImage(self, ident, size, requested):
        return self.image





class Controller(QObject):
    changed = Signal()

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.view = View()
        self.has_video = False
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.session = self.cam = self.frame = self.tag = None
        self.serial = 0
        self.reconfiguring = False
        self.server = None
        self.admin_request.connect(self.admin, Qt.QueuedConnection)
        self.admin_done.connect(self.finish_admin, Qt.QueuedConnection)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.timeout)
        self.tick = QTimer(self, interval=1000)
        self.tick.timeout.connect(self.countdown)
        self.finished.connect(self.complete, Qt.QueuedConnection)
        self.camera_event.connect(self.camera_result, Qt.QueuedConnection)
        self.data = dict(page='Activation', machine='', error='', frames=[], live='', thumb='', thumbs=[],
                         final='', done=0, total=0, count=0, flash=0, busy=False, video=False)

    @Property('QVariantMap', notify=changed)
    def state(self):
        return self.data.copy()

    def update(self, **values):
        self.data.update(values)
        self.changed.emit()

    @Slot(str, str)
    def action(self, command, value):
        page = self.data['page']
        if command == 'wake' and self.data['video']:
            self.update(video=False)
            self.arm()
            return
        if self.data['busy'] or self.data['video']:
            return
        if page == 'Activation' and command == 'activate':
            self.work(self.check, self.checked)
        elif page == 'Welcome' and command == 'start':
            self.work(self.begin, self.started)
        elif command == 'home' and self.session:
            self.cancel('cancelled')
        elif page == 'TemplateSelection' and command == 'select':
            if value in [f['name'] for f in self.data['frames']]:
                self.work(lambda: self.select(value), self.selected)
        elif page == 'Capture':
            allowed = (command=='capture' and self.cfg.capture.touch_enabled or
                       command=='remote' and self.cfg.capture.remote_enabled)
            if allowed and self.data['live'] and not self.tick.isActive():
                self.timer.stop()
                self.update(count=self.cfg.capture.countdown_seconds, busy=True, error='')
                self.tick.start()
        elif page == 'Preview' and command == 'retake' and self.cfg.capture.retake_enabled:
            self.work(lambda: self.store.retake(self.session), lambda _: self.selected(self.frame))
        elif page == 'Preview' and command == 'print':
            self.work(self.print_final, self.thanks)

    def print_final(self):
        result = Future()
        self.printer.enqueue(self.session, completion=result)
        return result.result(timeout=self.cfg.session.timeout_seconds)

    finished = Signal(object, object)
    camera_event = Signal(str, object, object)

    def work(self, fn, callback):
        self.timer.stop()
        self.update(busy=True, error='')
        future = self.pool.submit(fn)
        future.add_done_callback(lambda f: self.finished.emit(callback, f))

    def complete(self, callback, future):
        try:
            result = future.result()
            self.update(busy=False)
            callback(result)
        except Exception:
            if callback == self.print_final:
                logging.exception('Print request failed')
                self.update(busy=False, error='Print not confirmed. Please ask staff to check the queue.')
                self.arm()
                return
            if callback == self.saved:
                self.cam.commands.put(('discard', None))
            logging.exception('Operation failed')
            self.update(error='Unable to complete request. Check device, frame or storage.', busy=False)
            if self.data['page']=='Capture' and self.session and len(self.session.originals)>=self.data['total']:
                self.session.status='interrupted'
                self.pool.submit(self.store.save,self.session)
                self.home()
                self.update(error='Composition failed. Originals preserved.')
        self.arm()

    def arm(self):
        self.timer.stop()
        if self.data['busy']:
            return
        if self.session:
            self.timer.start(self.cfg.session.timeout_seconds*1000)
        elif self.data['page']=='ThankYou':
            self.timer.start(self.cfg.session.thank_you_seconds*1000)
        elif self.data['page']=='Welcome' and self.cfg.idle.enabled and self.has_video:
            self.timer.start(self.cfg.idle.timeout_seconds*1000)

    def timeout(self):
        if self.session:
            self.cancel('timeout')
        elif self.data['page']=='ThankYou':
            self.home()
        elif self.data['page']=='Welcome':
            self.update(video=True)

    def check(self):
        from core.license import machine_id,verify
        device=machine_id()
        if verify(ROOT/self.cfg.license.path,device):
            return device,Storage(self.cfg)
        return device,None

    def checked(self,result):
        device,store=result
        if store is None:
            self.update(machine=device,error='License missing, expired or invalid')
            return
        self.configure(self.cfg,store)
        self.pool.submit(self.start_server)
        self.home()

    def start_server(self):
        from admin_web.server import start
        self.server=start(self)

    def begin(self):
        files = sorted((ROOT/self.cfg.template.directory).glob('*.png'))
        frames = [dict(name=p.name, url=p.as_uri()) for p in files if p.stat().st_size]
        if not frames:
            raise ValueError('No PNG templates')
        return self.store.begin(), frames

    def started(self, result):
        self.session, frames = result
        self.update(page='TemplateSelection', frames=frames)

    def select(self, name):
        frame = detect(ROOT/self.cfg.template.directory/name, self.cfg.template)
        self.session.template, self.session.status = name, 'capturing'
        self.store.save(self.session)
        return frame

    def selected(self, frame):
        self.frame = frame
        self.update(page='Capture', done=0, total=len(frame.slots), thumb='', thumbs=[], final='', flash=0)
        self.cam.active.set()

    def countdown(self):
        count = self.data['count']-1
        self.update(count=count)
        if not count:
            self.tick.stop()
            self.tag = uuid4().hex
            self.cam.commands.put(('capture', self.tag))

    def camera_result(self, cmd, tag, data):
        if cmd=='frame' and self.cam:
            self.cam.pending.clear()
        if self.data['page'] != 'Capture':
            return
        if cmd=='frame':
            h,w,_ = data.shape
            self.view.image = QImage(data.data,w,h,data.strides[0],QImage.Format_BGR888).copy()
            self.serial += 1
            values = dict(live=f'image://live/{self.serial}')
            if not self.data['live'] and self.data['error'].startswith('Camera disconnected'):
                values['error']=''
            self.update(**values)
        elif cmd=='offline':
            self.tick.stop()
            if self.data['count'] or self.tag:
                self.tag = None
                self.update(count=0, busy=False)
                self.arm()
            self.update(live='', error='Camera disconnected. Reconnecting…')
        elif cmd=='capture' and self.data['page']=='Capture' and tag==self.tag and tag:
            self.tag = None
            self.update(flash=self.data['flash']+1)
            self.work(lambda: self.store.original(self.session,data), self.saved)

    def saved(self, name):
        self.cam.commands.put(('saved', None))
        thumb = (self.store.root/name).as_uri()
        self.update(done=len(self.session.originals), thumb=thumb, thumbs=[*self.data['thumbs'], thumb])
        if self.data['done']==self.data['total']:
            self.work(lambda: self.store.final(self.session,self.frame), self.preview)

    def preview(self, name):
        self.cam.active.clear()
        self.view.image = QImage()
        self.update(page='Preview', final=(self.store.root/name).as_uri(), live='', error='')

    def cancel(self, status):
        self.session.status = status
        self.work(lambda:self.store.save(self.session), lambda _: self.home())

    def clear(self):
        self.cam.active.clear()
        self.session = self.frame = self.tag = None
        self.view.image = QImage()
        self.update(thumb='', thumbs=[], final='', live='', frames=[], count=0, done=0, total=0, flash=0, error='')

    def home(self):
        self.clear()
        self.update(page='Welcome')
        self.arm()

    def thanks(self, status):
        if status not in ('simulated', 'submitted', 'confirmed'):
            self.update(error='Print not confirmed. Please ask staff to check the queue.')
            return
        self.clear()
        self.update(page='ThankYou')

    def close(self):
        self.timer.stop()
        self.tick.stop()
        if self.cam:
            self.cam.stop()
        self.pool.shutdown(wait=True)
        if self.server:
            self.server.should_exit=True
        if hasattr(self,'printer'):
            self.printer.close()

    admin_request = Signal(str, object, object)
    admin_done = Signal(object, object)

    def finish_admin(self,callback,future):
        callback(future)

    def admin(self, op, body, reply):
        if not reply.set_running_or_notify_cancel():
            return
        if self.data['page']=='Activation' or self.reconfiguring:
            reply.set_exception(ValueError())
            return
        exclusive = op in ('config', 'clear_event')
        if exclusive:
            if self.session or self.data['busy'] or self.printer.queue.unfinished_tasks:
                reply.set_exception(ValueError())
                return
            self.reconfiguring = True
            self.timer.stop()
            self.update(busy=True,video=False)
        page = self.data['page']
        online = bool(self.data['live'])
        active = self.session.session_id if self.session else None
        def execute():
            from dataclasses import asdict
            from hardware.printer import available
            from core.config import Settings
            if op=='config':
                if not isinstance(body.get('admin'),dict):
                    raise ValueError()
                body['admin']['password']=self.cfg.admin.password
                new=Settings.model_validate(body)
                if new.license!=self.cfg.license:
                    raise ValueError()
                store=Storage(new)
                new.save()
                return new,store
            if op=='clear_event':
                if (body.get('event') != self.cfg.event.name or body.get('confirmation') != self.cfg.event.name
                        or self.printer.queue.unfinished_tasks):
                    raise ValueError()
                return self.store.clear_event(body.get('sessions'))
            if op=='dashboard':
                with (ROOT/self.cfg.logging.path).open('rb') as f:
                    f.seek(max(0,f.seek(0,2)-16384))
                    logs=f.read().decode('utf8','replace')
                with self.store.lock:
                    records=[asdict(s) for s in self.store.records.values() if s.session_id!=active]
                return dict(page=page,config=self.cfg.public_config(),logs=logs,
                            events=self.store.event_names(),
                            sessions=sorted(records,key=lambda s:int(s['session_id']),reverse=True),
                            camera='live' if online else 'idle/offline',
                            printer='simulated' if self.cfg.printing.mode=='mock' else 'available' if available(self.cfg.printing) else 'not found')
            s=self.store.records[body['sid']]
            if s.session_id==active:
                raise ValueError()
            if op=='photo':
                index=body['index']
                path=(self.store.root/(s.final_image if index==-1 else s.originals[index])).resolve()
                if not path.is_relative_to(self.store.root.resolve()) or path.suffix!='.jpg':
                    raise ValueError()
                return path
            if body['event']!=self.cfg.event.name:
                raise ValueError()
            return self.printer.enqueue(s,op,body.get('job'))
        def finish(f):
            if exclusive:
                self.reconfiguring=False
                self.update(busy=False)
                self.arm()
            try:
                result=f.result()
                if op=='config':
                    old_cam,old_printer=self.cam,self.printer
                    self.pool.submit(old_cam.stop)
                    self.pool.submit(old_printer.close)
                    self.configure(*result)
                    self.settings_changed.emit()
                    self.arm()
                    result=True
                reply.set_result(result)
            except Exception as exc:
                reply.set_exception(exc)
        self.pool.submit(execute).add_done_callback(lambda f:self.admin_done.emit(finish,f))

    settings_changed = Signal()

    def configure(self,cfg,store):
        from hardware.printer import Printer
        self.cfg,self.store=cfg,store
        self.has_video=(ROOT/cfg.idle.video_path).is_file() and (ROOT/cfg.idle.video_path).stat().st_size>0
        self.printer=Printer(store)
        self.cam=CameraProcess(cfg,self.camera_event.emit)

