import json
import multiprocessing
import sys
from PySide6.QtCore import QUrl, QLockFile
from PySide6.QtGui import QGuiApplication, QFontDatabase, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from core.config import load
from core.controller import Controller
from core.utils import ROOT, setup_log


def build_ui(cfg, controller):
    folder = ROOT/'theme'/cfg.ui.theme
    tokens = json.loads((folder/'tokens.json').read_text(encoding='utf8'))
    for font in (folder/'assets/fonts').glob('*.ttf'):
        if QFontDatabase.addApplicationFont(str(font)) < 0:
            raise ValueError(font.name)
    engine = QQmlApplicationEngine()
    engine.addImageProvider('live', controller.view)
    for key, value in dict(ink=tokens['colors'], typeface=tokens['typography'], lay=tokens['layout'],
                           anim=tokens['animation'], fx=tokens['effects'], settings=cfg.public_config(),
                           idleUrl=QUrl.fromLocalFile(str(ROOT/cfg.idle.video_path)), booth=controller).items():
        engine.rootContext().setContextProperty(key, value)
    engine.load(QUrl.fromLocalFile(str(ROOT/'ui/Main.qml')))
    if not engine.rootObjects():
        raise RuntimeError('Unable to load kiosk')
    return engine


def main():
    cfg = load()
    setup_log(ROOT/cfg.logging.path, cfg.logging.level)
    lock = QLockFile(str((ROOT/cfg.logging.path).with_suffix('.lock')))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        return 1
    app = QGuiApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ROOT/cfg.ui.icon_path)))
    controller = Controller(cfg)
    engine = build_ui(cfg, controller)
    def refresh():
        engine.rootContext().setContextProperty('settings', controller.cfg.public_config())
        engine.rootContext().setContextProperty('idleUrl', QUrl.fromLocalFile(str(ROOT/controller.cfg.idle.video_path)))
    controller.settings_changed.connect(refresh)
    controller.action('activate','')
    try:
        return app.exec()
    finally:
        controller.close()


if __name__ == '__main__':
    multiprocessing.freeze_support()
    sys.exit(main())
