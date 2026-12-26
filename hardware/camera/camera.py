class AppError(Exception):
    def __init__(self, code, message, status=503):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def create(cfg):
    if cfg.camera.type == 'webcam':
        from hardware.camera.webcam import Webcam
        return Webcam(cfg.camera, cfg.storage.jpeg_quality)
    from types import SimpleNamespace
    from core.utils import ROOT
    from hardware.camera.canon import CanonCamera
    from hardware.camera.fujifilm import FujifilmCamera
    canon = cfg.camera.type == 'canon'
    dll = 'EDSDK.dll' if canon else 'XAPI.dll'
    paths = list((ROOT/'sdk').rglob(dll))
    if len(paths) != 1:
        raise FileNotFoundError(dll)
    settings = SimpleNamespace(active_sdk_path=paths[0], canon_index=cfg.camera.device_index,
                               fujifilm_index=cfg.camera.device_index,
                               capture_timeout_seconds=cfg.camera.capture_timeout_seconds)
    if canon:
        return CanonCamera(settings, ROOT)
    return FujifilmCamera(settings, ROOT, recovery_directory=ROOT/cfg.storage.output_directory/'camera-recovery')
