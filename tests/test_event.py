import pytest
from core.config import FILE, load, Settings


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    # Never migrate the operator's password or save test settings to the kiosk.
    path = tmp_path/'settings.json'
    path.write_bytes(FILE.read_bytes())
    monkeypatch.setattr(load, '__defaults__', (path,))
    monkeypatch.setattr(Settings.save, '__defaults__', (path,))


def test_settings(tmp_path, caplog):
    cfg = load()
    path = tmp_path/'config.json'
    cfg.save(path)
    assert cfg == load(path)
    for name in ('../escape','CON',''):
        data = cfg.model_dump()
        data['event']['name'] = name
        with pytest.raises(ValueError):
            Settings.model_validate(data)
    path.write_text('{}')
    with pytest.raises(ValueError):
        load(path)
    assert 'Invalid' in caplog.text

from PIL import Image, ImageDraw
from io import BytesIO
from core.template import detect
from core.image_processor import compose


@pytest.mark.parametrize("n", [1,2,3,4])
def test_png(tmp_path,n):
    frame = Image.new('RGBA',(500,500),'white')
    draw = ImageDraw.Draw(frame)
    paths = []
    for i in range(n):
        x, y = 10+i%2*230, 10+i//2*230
        draw.ellipse((x,y,x+199,y+199),fill=(0,0,0,0),outline=(255,255,255,110))
        path = tmp_path/f'{i}.jpg'
        Image.new('RGB',(400,80),(50*i,0,0)).save(path)
        paths.append(path)
    png = tmp_path/'frame.png'
    frame.save(png)
    template = detect(png,load().template)
    assert len(template.slots)==n
    result = Image.open(BytesIO(compose(template,paths,95,300)))
    for i in range(n):
        assert abs(result.getpixel((100+i%2*230,100+i//2*230))[0]-50*i)<5
    assert result.getpixel((12,12))[0]>245
    draw.rectangle((0,0,120,120),fill=(0,0,0,0))
    frame.save(tmp_path/'bad.png')
    with pytest.raises(ValueError):
        detect(tmp_path/'bad.png',load().template)

from core.storage import Storage
from core.controller import Controller
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from types import SimpleNamespace
from threading import Event
from queue import Queue


@pytest.fixture(scope='session')
def app():
    return QGuiApplication.instance() or QGuiApplication([])


def wait(condition):
    for _ in range(500):
        if condition():
            return
        QTest.qWait(10)
    assert condition()


def test_session(app, tmp_path, monkeypatch):
    import core.storage, core.controller
    monkeypatch.setattr(core.storage,'ROOT',tmp_path)
    monkeypatch.setattr(core.controller,'ROOT',tmp_path)
    cfg = load()
    (tmp_path/'templates').mkdir()
    img = Image.new('RGBA',(300,300),'white')
    ImageDraw.Draw(img).rectangle((10,10,280,280), fill=(0,0,0,0))
    img.save(tmp_path/'templates/test.png')
    jpeg=BytesIO()
    img.convert('RGB').save(jpeg,'JPEG')
    ctrl=Controller(cfg)
    ctrl.has_video=False
    ctrl.store=Storage(cfg)
    ctrl.cam=SimpleNamespace(active=Event(), pending=Event(), commands=Queue(),stop=lambda:None)
    ctrl.home()
    ctrl.action('start','')
    wait(lambda:ctrl.state['page']=='TemplateSelection')
    ctrl.action('select','test.png')
    wait(lambda:ctrl.state['page']=='Capture')
    for _ in range(2):
        ctrl.update(live='ok')
        ctrl.action('capture','')
        ctrl.action('remote','')
        for i in range(cfg.capture.countdown_seconds):
            ctrl.countdown()
        ctrl.camera_result('capture','stale',jpeg.getvalue())
        assert not ctrl.session.originals
        ctrl.camera_result('capture',ctrl.tag,jpeg.getvalue())
        wait(lambda:ctrl.state['page']=='Preview')
        if ctrl.session.attempt==1:
            ctrl.action('retake','')
            wait(lambda:ctrl.state['page']=='Capture')
    assert len(list((ctrl.store.root/'originals').glob('*.jpg')))==2
    ctrl.close()
    restart=Storage(cfg)
    assert restart.records['0001'].status=='interrupted'
    assert restart.begin().session_id=='0002'

def test_print(tmp_path,monkeypatch):
    import core.storage
    from hardware.printer import Printer, UncertainPrint
    monkeypatch.setattr(core.storage,'ROOT',tmp_path)
    store=Storage(load())
    store.cfg.printing.mode='windows'
    s=store.begin()
    s.final_image='final/0001.jpg'
    (store.root/s.final_image).touch()
    s.status='preview'
    def printer(path,cfg,job):
        if job['mode']=='print':
            raise OSError()
        if job['mode']=='reprint':
            raise UncertainPrint()
    p=Printer(store,printer)
    first=p.enqueue(s)
    with pytest.raises(ValueError):
        p.enqueue(s)
    p.queue.join()
    assert s.print_jobs[-1]['status']=='failed'
    p.enqueue(s,'retry',first)
    p.queue.join()
    assert s.print_jobs[-1]['status']=='submitted'
    p.enqueue(s,'reprint')
    p.queue.join()
    p.close()
    assert s.print_jobs[-1]['status']=='unknown'
    s.print_jobs[-1]['status']='submitting'
    store.save(s)
    assert Storage(load()).records['0001'].print_jobs[-1]['status']=='unknown'

def test_admin():
    from fastapi.testclient import TestClient
    from admin_web.server import create_app
    from core.config import password_hash
    class Requests:
        def emit(self,op,body,future):
            future.set_result(True)
    cfg=load()
    cfg.admin.username='admin'
    cfg.admin.password=password_hash('local-test')
    with TestClient(create_app(SimpleNamespace(admin_request=Requests(),cfg=cfg))) as web:
        assert web.get('/api').status_code==401
        assert web.post('/api/clear_event',json={}).status_code==401
        headers={'X-Admin':'local'}
        assert web.post('/login',json={'username':'admin','password':'bad'},headers=headers).status_code==401
        assert web.post('/login',json={'username':'wrong','password':'local-test'},headers=headers).status_code==401
        token=web.post('/login',json={'username':'admin','password':'local-test'},headers=headers).json()['csrf']
        assert web.get('/api').status_code==200
        assert web.post('/api/clear_event',json={}).status_code==403
        assert web.post('/api/clear_event',json={},headers={'X-CSRF':token}).status_code==200
        assert web.post('/api/reprint',json={}).status_code==403
        assert web.post('/api/reprint',json={},headers={'X-CSRF':token}).status_code==200

def test_license(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from tools.license_generator import sign
    from core.license import verify
    from uuid import uuid4
    key=Ed25519PrivateKey.generate()
    public=key.public_key().public_bytes_raw().hex()
    machine=str(uuid4()).upper()
    path=tmp_path/'license.key'
    assert not verify(path,machine,public)
    path.write_text(sign(key,machine,'2000-01-01'))
    assert not verify(path,machine,public)
    path.write_text(sign(key,machine,'lifetime'))
    assert verify(path,machine,public)
    assert not verify(path,'other',public)
    path.write_text(path.read_text()[:-5]+'AAAA=')
    assert not verify(path,machine,public)

def test_stability(tmp_path,monkeypatch):
    import core.storage
    from hardware.printer import Printer
    monkeypatch.setattr(core.storage,'ROOT',tmp_path)
    cfg=load()
    cfg.printing.mode='windows'
    store=Storage(cfg)
    art=Image.new('RGBA',(500,250),'white')
    draw=ImageDraw.Draw(art)
    for x in (20,260):
        draw.rectangle((x,20,x+199,219),fill=(0,0,0,0))
    art.save(tmp_path/'test.png')
    frame=detect(tmp_path/'test.png',cfg.template)
    runs=[]
    printer=Printer(store,lambda path,cfg,job:runs.append(path))
    buf=BytesIO()
    Image.new('RGB',(120,200),'red').save(buf,'JPEG')
    for _ in range(30):
        s=store.begin()
        for slot in frame.slots:
            store.original(s,buf.getvalue())
        store.final(s,frame)
        printer.enqueue(s)
    printer.queue.join()
    printer.close()
    assert len(set(runs))==30
    assert all(s.print_jobs[0]['status']=='submitted' for s in Storage(cfg).records.values())


def test_activation_and_ui(app, tmp_path, monkeypatch):
    from main import build_ui
    from core import controller,license
    monkeypatch.setattr(controller,'ROOT',tmp_path)
    monkeypatch.setattr(license,'machine_id',lambda:'TEST')
    cfg=load()
    ctrl=Controller(cfg)
    engine=build_ui(cfg,ctrl)
    warnings=[]
    engine.warnings.connect(lambda batch:warnings.extend(str(x) for x in batch))
    ctrl.action('activate','')
    wait(lambda:not ctrl.state['busy'])
    assert ctrl.state['page']=='Activation' and ctrl.cam is None
    ctrl.action('start','')
    assert ctrl.state['page']=='Activation'
    ctrl.has_video=True
    for page in ['Welcome','TemplateSelection','Capture','Preview','ThankYou']:
        ctrl.update(page=page,count=3)
        QTest.qWait(450)
    ctrl.update(page='Welcome')
    ctrl.timeout()
    QTest.qWait(800)
    assert ctrl.state['video']
    ctrl.action('wake','')
    assert not ctrl.state['video']
    ctrl.close()
    engine.deleteLater()
    QTest.qWait(60)
    assert not warnings

def test_admin_bridge(app,tmp_path,monkeypatch):
    from concurrent.futures import Future
    from core import controller, storage, config
    monkeypatch.setattr(storage,'ROOT',tmp_path)
    monkeypatch.setattr(controller,'ROOT',tmp_path)
    cfg=load()
    cfg.save(tmp_path/'test.json')
    (tmp_path/'logs').mkdir()
    (tmp_path/'logs/app.log').touch()
    ctrl=Controller(cfg)
    ctrl.configure(cfg, Storage(cfg))
    ctrl.home()
    reply=Future()
    ctrl.admin_request.emit('dashboard',{},reply)
    wait(reply.done)
    assert reply.result()['config']==cfg.public_config()
    assert 'password' not in reply.result()['config']['admin']
    ctrl.session=ctrl.store.begin()
    refusal=Future()
    ctrl.admin_request.emit('config',cfg.model_dump(),refusal)
    wait(refusal.done)
    assert refusal.exception()
    ctrl.close()

def test_event_selection_and_cleanup(app, tmp_path, monkeypatch):
    from concurrent.futures import Future
    from core import controller, storage

    for module in (controller, storage):
        monkeypatch.setattr(module, 'ROOT', tmp_path)
    cfg = load()
    cfg.event.name = 'Studio'
    cfg.printing.mode = 'mock'
    log = tmp_path/cfg.logging.path
    log.parent.mkdir(parents=True)
    log.touch()
    ctrl = Controller(cfg)
    ctrl.configure(cfg, Storage(cfg))
    ctrl.home()

    def request(op, **body):
        reply = Future()
        ctrl.admin_request.emit(op, body, reply)
        wait(reply.done)
        return reply.result()

    def select(name):
        settings = ctrl.cfg.public_config()
        settings['event']['name'] = name
        assert request('config', **settings)
        assert ctrl.cfg.event.name == name

    try:
        other = ctrl.store.begin()
        other.status = 'completed'
        ctrl.store.save(other)
        protected = ctrl.store.sessions/'0001.json'
        original = protected.read_bytes()
        base = ctrl.store.root.parent
        (base/'incomplete'/'sessions').mkdir(parents=True)
        for sub in ('sessions', 'originals', 'final'):
            (base/'invalid.name'/sub).mkdir(parents=True)
        name = 'Đám cưới 01'
        select(name)
        assert request('dashboard')['events'] == ['Studio', name]
        assert not ctrl.store.records
        record = ctrl.store.begin()
        record.status = 'completed'
        record.print_jobs = [{'status':'simulated'}]
        record.originals = ['originals/0001_01_a2.jpg']
        record.final_image = 'final/0001_a2.jpg'
        ctrl.store.save(record)
        root = ctrl.store.root
        files = [root/f for f in (*record.originals, record.final_image,
                                  'originals/0001_01.jpg', 'final/0001.jpg')]
        for path in files:
            path.touch()
        unrelated = root/'final/0001_notes.jpg'
        unrelated.touch()
        select('Studio')
        assert ctrl.store.next == 2
        assert list(ctrl.store.records) == ['0001']
        select(name)
        assert request('dashboard')['sessions'][0]['print_jobs'] == record.print_jobs
        body = dict(event=name, confirmation=name, sessions={'0001': record.created_at})
        for change in (dict(event='Studio'), dict(confirmation='wrong'), dict(sessions={})):
            with pytest.raises(ValueError):
                request('clear_event', **(body | change))
        ctrl.session = ctrl.store.records['0001']
        with pytest.raises(ValueError):
            request('clear_event', **body)
        ctrl.session = None
        with monkeypatch.context() as patch:
            patch.setattr(ctrl.printer, 'queue', SimpleNamespace(unfinished_tasks=1))
            with pytest.raises(ValueError):
                request('clear_event', **body)
        assert all(path.exists() for path in files)
        assert request('clear_event', **body) == {'removed':1, 'remaining':0}
        assert not any(path.exists() for path in files)
        assert not (root/'sessions/0001.json').exists()
        assert not request('dashboard')['sessions']
        assert unrelated.exists() and protected.read_bytes() == original
        assert name in ctrl.store.event_names()
    finally:
        ctrl.close()


def test_bootstrap_lock(tmp_path):
    import os
    import sys
    import subprocess
    code = """
import main, sys
from pathlib import Path
from PySide6.QtCore import QTimer
from core import license
from core.config import FILE, Settings
cfg=Settings.model_validate_json(FILE.read_bytes())
main.ROOT=Path(sys.argv[1])
main.load=lambda:cfg
license.machine_id=lambda:'TEST-DEVICE'
def boot(cfg,controller):
    lock=main.QLockFile(str((main.ROOT/cfg.logging.path).with_suffix('.lock')))
    assert not lock.tryLock(0)
    def check():
        ok=controller.state['page']=='Activation' and controller.state['machine']=='TEST-DEVICE'
        main.QGuiApplication.exit(0 if ok else 2)
    QTimer.singleShot(1000,check)
main.build_ui=boot
raise SystemExit(main.main())
"""
    subprocess.run([sys.executable,'-c',code,str(tmp_path)],timeout=20,check=True,
                   env=dict(os.environ,QT_QPA_PLATFORM='offscreen'))


def test_event_flow(app,tmp_path,monkeypatch):
    import core.storage
    import numpy as np
    from main import build_ui
    from hardware.printer import Printer
    monkeypatch.setattr(core.storage,'ROOT',tmp_path)
    cfg=load()
    cfg.printing.mode='mock'
    ctrl=Controller(cfg)
    ctrl.store=Storage(cfg)
    ctrl.cam=SimpleNamespace(active=Event(),pending=Event(),commands=Queue(),stop=lambda:None)
    jobs=[]
    ctrl.printer=Printer(ctrl.store,lambda path,cfg,job:jobs.append(path))
    engine=build_ui(cfg,ctrl)
    ctrl.home()
    ctrl.action('start','')
    wait(lambda:ctrl.state['page']=='TemplateSelection')
    ctrl.action('select',ctrl.state['frames'][0]['name'])
    wait(lambda:ctrl.state['page']=='Capture')
    buf=BytesIO()
    Image.new('RGB',(240,180),'navy').save(buf,'JPEG')
    for i in range(ctrl.state['total']):
        ctrl.camera_result('frame',None,np.zeros((180,240,3),dtype=np.uint8))
        ctrl.action('remote','')
        assert ctrl.state['count']==cfg.capture.countdown_seconds
        for _ in range(cfg.capture.countdown_seconds):
            ctrl.countdown()
        ctrl.camera_result('capture',ctrl.tag,buf.getvalue())
        wait(lambda:not ctrl.state['busy'])
        assert ctrl.state['done']==i+1
    assert ctrl.state['page']=='Preview'
    ctrl.action('print','')
    ctrl.action('print','')
    wait(lambda:ctrl.state['page']=='ThankYou')
    ctrl.printer.queue.join()
    assert not jobs
    session=ctrl.store.records['0001']
    assert (ctrl.store.root/session.final_image).is_file()
    assert [job['status'] for job in session.print_jobs]==['simulated']
    ctrl.timeout()
    assert ctrl.state['page']=='Welcome' and not ctrl.state['thumb']
    ctrl.close()
    engine.deleteLater()
    QTest.qWait(50)


def test_password_migration(tmp_path):
    import json
    from core.config import password_hash
    path = tmp_path/'config.json'
    data = load().model_dump()
    data['admin'].update(username='operator',password='new password')
    path.write_text(json.dumps(data))
    config = load(path)
    assert 'new password' not in path.read_text()
    assert config.admin.password == password_hash('new password', config.admin.password.split('$')[1])
    assert load(path) == config


def test_event_suggestions():
    import subprocess
    import sys
    import os
    script = r"""
from pathlib import Path
import json
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView
from core.config import FILE, Settings

app = QApplication([])
view = QWebEngineView()
view.show()
view.setFocus()
page = view.page()
assets = Path('admin_web/static')
html = (assets/'index.html').read_text(encoding='utf8')
html = html.replace('<script src="/app.js" defer></script>', '').replace('<link rel="stylesheet" href="/style.css">', '')
config = Settings.model_validate_json(FILE.read_bytes()).public_config()
config['event']['name'] = 'Studio'
payload = dict(config=config, events=['Studio', 'Đám cưới 01'], sessions=[])
code = (assets/'app.js').read_text(encoding='utf8') + '\ndata=' + json.dumps(payload) + r''';
fields()
el('#panel').hidden=false
el('#settings').hidden=false
const input=el('[name="event.name"]')
const list=el('#event-suggestions')
const typeName=value=>{
    input.value=value
    input.dispatchEvent(new Event('input',{bubbles:true}))
}
const key=value=>document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:value,bubbles:true}))
input.focus()
input.click()
const initial=!list.hidden && list.childElementCount===2 && !dirty
typeName('DAM CUOI')
const filtered=list.childElementCount===1 && list.firstElementChild.textContent==='Đám cưới 01'
key('ArrowDown')
const navigated=document.activeElement===list.firstElementChild
document.activeElement.click()
const selected=list.hidden && dirty && input.value==='Đám cưới 01' && data.config.event.name==='Studio'
input.click()
key('Escape')
const dismissed=list.hidden && input.value==='Đám cưới 01'
typeName('New event')
const created=list.hidden && new FormData(el('#config-form')).get('event.name')==='New event'
const compact=!el('[name="camera.device_index"]') && !el('[name="camera.capture_timeout_seconds"]')
JSON.stringify({initial,filtered,navigated,selected,dismissed,created,compact})
'''
def done(value):
    print(value, flush=True)
    app.exit(0 if value and all(json.loads(value).values()) else 1)
page.loadFinished.connect(lambda ok: page.runJavaScript(code, 0, done) if ok else app.exit(2))
QTimer.singleShot(15000, lambda: app.exit(3))
page.setHtml(html)
raise SystemExit(app.exec())
"""
    subprocess.run([sys.executable, '-c', script], check=True, timeout=30,
                   env=dict(os.environ, QT_QPA_PLATFORM='offscreen', QTWEBENGINE_CHROMIUM_FLAGS='--disable-gpu'))
