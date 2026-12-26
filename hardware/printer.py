import logging
from queue import Queue
from threading import Thread
from uuid import uuid4
from core.session import now


def available(cfg):
    if cfg.mode == 'mock':
        return True
    import win32print as spool
    return any(p[2]==cfg.printer_name for p in spool.EnumPrinters(
        spool.PRINTER_ENUM_LOCAL | spool.PRINTER_ENUM_CONNECTIONS))


def submit(path, cfg, job):
    if cfg.mode == 'mock':
        return True
    import win32print as spool
    import win32gui
    import win32ui
    import win32con as c
    from PIL import Image, ImageWin
    with Image.open(path) as photo:
        image = photo.convert('RGB')
    name = cfg.printer_name
    handle = spool.OpenPrinter(name)
    try:
        dm = spool.GetPrinter(handle,2)['pDevMode']
        dm.Fields |= c.DM_PAPERSIZE | c.DM_ORIENTATION | c.DM_COPIES
        paper = c.DMPAPER_A5 if cfg.paper_size=='A5' else c.DMPAPER_A4
        dm.PaperSize = paper
        dm.Orientation = c.DMORIENT_LANDSCAPE if image.width>image.height else c.DMORIENT_PORTRAIT
        dm.Copies = 1
        if spool.DocumentProperties(0,handle,name,dm,dm,c.DM_IN_BUFFER|c.DM_OUT_BUFFER)!=1 or dm.PaperSize!=paper or dm.Copies!=1:
            raise ValueError('Unsupported paper or copies')
        dc = win32ui.CreateDCFromHandle(win32gui.CreateDC('WINSPOOL',name,dm))
        try:
            cap = dc.GetDeviceCaps
            dx,dy = cap(c.LOGPIXELSX),cap(c.LOGPIXELSY)
            width,height = cap(c.HORZRES),cap(c.VERTRES)
            ratio = min(width/dx/image.width, height/dy/image.height)
            image = image.resize((round(image.width*ratio*cfg.dpi),round(image.height*ratio*cfg.dpi)),Image.Resampling.LANCZOS)
            w,h = round(image.width*dx/cfg.dpi),round(image.height*dy/cfg.dpi)
            x,y = round((width-w)/2+cfg.offset_x_mm*dx/25.4),round((height-h)/2+cfg.offset_y_mm*dy/25.4)
            dib = ImageWin.Dib(image)
            dc.StartDoc('EventPhotobooth '+job['id'])
            try:
                for _ in range(cfg.copies):
                    dc.StartPage()
                    dib.draw(dc.GetHandleOutput(),(x,y,x+w,y+h))
                    dc.EndPage()
                dc.EndDoc()
            except Exception as exc:
                try:
                    dc.AbortDoc()
                finally:
                    raise UncertainPrint() from exc
        finally:
            dc.DeleteDC()
    finally:
        spool.ClosePrinter(handle)


class UncertainPrint(Exception):
    pass


class Printer:
    def __init__(self, store, send=submit):
        self.store, self.send = store, send
        self.queue = Queue()
        for s in store.records.values():
            for job in s.print_jobs:
                if job['status']=='queued':
                    self.queue.put((s,job,None))
        self.thread = Thread(target=self.run,daemon=True)
        self.thread.start()

    def enqueue(self, s, mode='print', job_id=None, *, completion=None):
        with self.store.lock:
            if not s.final_image or not (self.store.root/s.final_image).is_file():
                raise ValueError('Missing final')
            if any(j['status'] in ('queued','submitting') for j in s.print_jobs):
                raise ValueError('Already queued')
            if mode=='print' and (s.print_jobs or s.status!='preview'):
                raise ValueError('Duplicate print')
            if mode=='retry' and not any(j['id']==job_id and j['status']=='failed' and not j.get('retried') for j in s.print_jobs):
                raise ValueError('Cannot retry')
            job = dict(id=uuid4().hex, status='queued', created_at=now(), mode=mode,
                       settings=self.store.cfg.printing.model_dump())
            previous = s.status
            s.status = 'completed'
            s.print_jobs.append(job)
            old = next((j for j in s.print_jobs if mode=='retry' and j['id']==job_id), None)
            if old:
                old['retried']=job['id']
            try:
                self.store.save(s)
            except Exception:
                s.status=previous
                s.print_jobs.pop()
                if old:
                    old.pop('retried')
                raise
            self.queue.put((s,job,completion))
            return job['id']

    def mark(self,s,job,status):
        with self.store.lock:
            job['status']=status
            self.store.save(s)

    def run(self):
        from core.config import Printing
        while True:
            item=self.queue.get()
            try:
                if item is None:
                    return
                s,job,completion=item
                self.mark(s,job,'submitting')
                try:
                    settings = Printing(**job['settings'])
                    if settings.mode == 'mock' or self.store.cfg.printing.mode == 'mock':
                        logging.info('Simulated print job %s', job['id'])
                        status = 'simulated'
                    else:
                        self.send(self.store.root/s.final_image,settings,job)
                        status = 'submitted'
                except UncertainPrint:
                    logging.exception('Uncertain print')
                    status='unknown'
                except Exception:
                    logging.exception('Print failed')
                    status='failed'
                self.mark(s,job,status)
                if completion is not None:
                    completion.set_result(status)
            except Exception as exc:
                if item is not None and completion is not None and not completion.done():
                    completion.set_exception(exc)
                logging.exception('Print persistence failed')
            finally:
                self.queue.task_done()

    def close(self):
        self.queue.put(None)
        self.thread.join(timeout=self.store.cfg.camera.capture_timeout_seconds)
