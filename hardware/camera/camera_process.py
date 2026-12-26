import multiprocessing as mp
import threading
import queue
import logging
from hardware.camera.camera import create


def serve(pipe, cfg):
    device = create(cfg)
    try:
        device.connect()
        while True:
            cmd, tag = pipe.recv()
            if cmd == 'stop':
                break
            if cmd == 'capture':
                pipe.send((tag, device.capture()))
            elif cmd == 'saved':
                if hasattr(device, 'photo_saved'):
                    device.photo_saved()
                pipe.send((tag, None))
            else:
                pipe.send((tag, device.start_preview()))
    except (EOFError, BrokenPipeError):
        pass
    except Exception as e:
        pipe.send(('error', str(e)))
    finally:
        device.disconnect()
        pipe.close()


class CameraProcess:
    """One outstanding RPC bounds live view memory and detects stalled SDK calls."""

    def __init__(self, cfg, notify):
        self.cfg, self.notify = cfg, notify
        self.commands = queue.Queue()
        self.shutdown = threading.Event()
        self.pending = threading.Event()
        self.active = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.shutdown.is_set():
            if not self.active.wait(.2) or self.shutdown.is_set():
                continue
            parent, child = mp.Pipe()
            process = mp.Process(target=serve, args=(child, self.cfg), daemon=True)
            process.start()
            child.close()
            tag = None
            try:
                awaiting_save = False
                while (self.active.is_set() or awaiting_save) and not self.shutdown.is_set():
                    try:
                        cmd, tag = self.commands.get_nowait()
                    except queue.Empty:
                        if self.pending.is_set() or awaiting_save:
                            self.shutdown.wait(.01)
                            continue
                        cmd, tag = 'frame', None
                    if cmd=='discard':
                        break
                    parent.send((cmd, tag))
                    if not parent.poll(self.cfg.camera.capture_timeout_seconds):
                        raise TimeoutError('Camera timeout')
                    ident, data = parent.recv()
                    if ident != tag:
                        raise ConnectionError(data if ident == 'error' else 'Unexpected reply')
                    if cmd == 'frame':
                        self.pending.set()
                    awaiting_save = cmd=='capture'
                    self.notify(cmd, tag, data)
            except Exception as exc:
                logging.warning('Camera disconnected: %s', exc)
                self.notify('offline', tag, None)
                while not self.commands.empty():
                    try:
                        self.commands.get_nowait()
                    except queue.Empty:
                        break
            finally:
                try:
                    parent.send(('stop', None))
                except OSError:
                    pass
                parent.close()
                process.join(1)
                if process.is_alive():
                    process.terminate()
                    process.join()
                process.close()
            self.shutdown.wait(.5)

    def stop(self):
        self.shutdown.set()
        self.active.set()
        self.thread.join(self.cfg.camera.capture_timeout_seconds + 3)
