"""Canon EDSDK 13.x adapter. All SDK calls run on the owning booth worker.

Uses the modern 64-bit stream/directory ABI (the supplied EDSDK.h is older
than EDSDK.dll). Rejected AF attempts are discarded, never exposed again.
"""
from collections import deque
import ctypes as ct
import logging
import os
from pathlib import Path
import threading
import time

from hardware.camera.camera import AppError

U32, I32, U64, Ref = ct.c_uint32, ct.c_int32, ct.c_uint64, ct.c_void_p
SAVE_TO, IMAGE_QUALITY, DRIVE_MODE = 0x0B, 0x100, 0x401
EVF_OUTPUT, EVF_MODE = 0x500, 0x501
OBJECT_ALL, TRANSFER_REQUEST = 0x200, 0x208
STATE_ALL, SHUTDOWN, WILL_SHUTDOWN, CAPTURE_ERROR = 0x300, 0x301, 0x303, 0x305
BUSY, NOT_READY = 0x81, 0xA102
AF_FAILED = 0x8D01
PRESS_SHUTTER, SHUTTER_OFF, EVF_AF = 4, 0, 0x102
JPEG_LARGE_FINE = 0x0013FF0F
MAX_IMAGE_BYTES = 25 * 1024 * 1024


class DirectoryInfo(ct.Structure):
    _pack_ = 8
    _fields_ = [("size", U64), ("is_folder", I32), ("group_id", U32), ("option", U32),
                ("filename", ct.c_char * 256), ("format", U32), ("date_time", U32)]


class Capacity(ct.Structure):
    _fields_ = [("clusters", I32), ("bytes_per_sector", I32), ("reset", I32)]


class CanonCamera:
    def __init__(self, settings, root, progress=None):
        self.settings = settings
        self.progress = progress
        path = (Path(root) / settings.active_sdk_path).resolve()
        self.dll_path = path / "EDSDK.dll" if path.is_dir() else path
        self.sdk = self.camera = self.com = self.dll_directory = None
        self.initialized = self.session_open = False
        self.owner = None
        self.objects = deque()
        self.saved_properties = {}
        self.object_callback = self.state_callback = None
        self.offline = self.extend_timer = self.waiting = self.uncertain = False
        self.photo = self.transfer_error = self.last_frame = None
        self.last_frame_at = 0
        self.shutter_accepted = False
        self.capture_error = None

    def _assert_thread(self):
        if self.owner != threading.get_ident():
            raise AppError("CAM_THREAD", "Canon SDK phải chạy trong worker camera.")

    def _check(self, error, operation):
        if error:
            hint = {0x81: "Máy ảnh đang bận. Đóng EOS Utility và chờ máy sẵn sàng.",
                    0x80: "Không tìm thấy máy ảnh. Kiểm tra USB và nguồn Canon.",
                    0x8D01: "Máy ảnh chưa lấy nét được. Kiểm tra ánh sáng, khoảng cách hoặc chuyển MF.",
                    0xA102: "Live View chưa có hình. Kiểm tra máy đang ở chế độ chụp ảnh."}.get(error, "Kiểm tra USB, nguồn, chế độ chụp và đóng EOS Utility.")
            code = "CAM_CANON_SDK"
            if error == AF_FAILED:
                code = "CAM_AF_FAILED"
            elif error in {0x80, 0x82, 0x61}:
                self.offline = True
                code = "CAM_OFFLINE"
            elif error == BUSY:
                code = "CAM_BUSY"
            exc = AppError(code, f"Canon {operation} (0x{error:08X}): {hint}", 503)
            exc.sdk_error, exc.operation = f"0x{error:08X}", operation
            raise exc

    def _bind(self):
        self.object_callback_type = ct.WINFUNCTYPE(U32, U32, Ref, Ref)
        self.state_callback_type = ct.WINFUNCTYPE(U32, U32, U32, Ref)
        signatures = {
            "EdsInitializeSDK": [], "EdsTerminateSDK": [], "EdsGetEvent": [],
            "EdsGetCameraList": [ct.POINTER(Ref)], "EdsGetChildCount": [Ref, ct.POINTER(U32)],
            "EdsGetChildAtIndex": [Ref, I32, ct.POINTER(Ref)],
            "EdsOpenSession": [Ref], "EdsCloseSession": [Ref], "EdsRelease": [Ref],
            "EdsGetPropertyData": [Ref, U32, I32, U32, Ref],
            "EdsSetPropertyData": [Ref, U32, I32, U32, Ref],
            "EdsSetCapacity": [Ref, Capacity], "EdsSendCommand": [Ref, U32, I32],
            "EdsSetObjectEventHandler": [Ref, U32, self.object_callback_type, Ref],
            "EdsSetCameraStateEventHandler": [Ref, U32, self.state_callback_type, Ref],
            "EdsCreateMemoryStream": [U64, ct.POINTER(Ref)],
            "EdsCreateEvfImageRef": [Ref, ct.POINTER(Ref)], "EdsDownloadEvfImage": [Ref, Ref],
            "EdsGetLength": [Ref, ct.POINTER(U64)], "EdsGetPointer": [Ref, ct.POINTER(Ref)],
            "EdsGetDirectoryItemInfo": [Ref, ct.POINTER(DirectoryInfo)],
            "EdsDownload": [Ref, U64, Ref], "EdsDownloadComplete": [Ref], "EdsDownloadCancel": [Ref],
        }
        for name, arguments in signatures.items():
            function = getattr(self.sdk, name)
            function.argtypes, function.restype = arguments, U32
            if self.progress:
                def call(*args, native=function, operation=name):
                    self.progress(operation)
                    return native(*args)
                setattr(self.sdk, name, call)

    def _get(self, prop):
        value = U32()
        self._check(self.sdk.EdsGetPropertyData(self.camera, prop, 0, ct.sizeof(value), ct.byref(value)), "đọc cấu hình")
        return value.value

    def _set(self, prop, value):
        data = U32(value)
        deadline = time.monotonic() + 2
        while True:
            error = self.sdk.EdsSetPropertyData(self.camera, prop, 0, ct.sizeof(data), ct.byref(data))
            if error != BUSY or time.monotonic() >= deadline:
                self._check(error, "đặt cấu hình")
                return
            self.com.PumpWaitingMessages()
            self.sdk.EdsGetEvent()
            time.sleep(0.1)

    def _configure(self, prop, value):
        previous = self._get(prop)
        if previous == value:
            return
        self.saved_properties.setdefault(prop, previous)
        self._set(prop, value)

    def connect(self):
        if self.sdk:
            self.disconnect()
        if os.name != "nt" or ct.sizeof(Ref) != 8:
            raise AppError("CAM_SDK_PLATFORM", "SDK Canon đã cung cấp cần Windows và Python 64-bit.", 503)
        if not self.dll_path.is_file() or self.dll_path.name.lower() != "edsdk.dll":
            raise AppError("CAM_SDK_MISSING", "Không tìm thấy EDSDK.dll. Kiểm tra camera.canon_sdk_path (hoặc sdk_path dự phòng).", 503)
        self.owner = threading.get_ident()
        try:
            try:
                import pythoncom
            except ImportError as exc:
                raise AppError("CAM_SDK_DEPENDENCY", "Canon cần pywin32. Cài thư viện bằng python -m pip install -e \".[booth]\".", 503) from exc
            pythoncom.CoInitialize()
            self.com = pythoncom
            self.dll_directory = os.add_dll_directory(str(self.dll_path.parent))
            try:
                self.sdk = ct.WinDLL(str(self.dll_path))
                self._bind()
            except (OSError, AttributeError) as exc:
                raise AppError("CAM_SDK_LOAD", "Không nạp được EDSDK 64-bit. Kiểm tra DLL phụ thuộc và Visual C++ Runtime x64.", 503) from exc
            self._check(self.sdk.EdsInitializeSDK(), "khởi tạo SDK")
            self.initialized = True
            cameras, count = Ref(), U32()
            try:
                self._check(self.sdk.EdsGetCameraList(ct.byref(cameras)), "tìm máy ảnh")
                self._check(self.sdk.EdsGetChildCount(cameras, ct.byref(count)), "đếm máy ảnh")
                if count.value <= self.settings.canon_index:
                    raise AppError("CAM_CONNECT", "Không tìm thấy Canon ở canon_index đã chọn. Bật máy, cắm USB và đóng EOS Utility.", 503)
                self.camera = Ref()
                self._check(self.sdk.EdsGetChildAtIndex(cameras, self.settings.canon_index, ct.byref(self.camera)), "chọn máy ảnh")
            finally:
                if cameras:
                    self.sdk.EdsRelease(cameras)
            self._check(self.sdk.EdsOpenSession(self.camera), "mở kết nối")
            self.session_open = True
            self.object_callback = self.object_callback_type(self._on_object)
            self.state_callback = self.state_callback_type(self._on_state)
            self._check(self.sdk.EdsSetObjectEventHandler(self.camera, OBJECT_ALL, self.object_callback, None), "đăng ký nhận ảnh")
            self._check(self.sdk.EdsSetCameraStateEventHandler(self.camera, STATE_ALL, self.state_callback, None), "đăng ký trạng thái")
            self._configure(SAVE_TO, 2)  # SaveTo_Host: originals go to the existing durable local store.
            self._check(self.sdk.EdsSetCapacity(self.camera, Capacity(0x7FFFFFFF, 4096, 1)), "đặt dung lượng nhận ảnh")
            self._configure(IMAGE_QUALITY, JPEG_LARGE_FINE)
            self._configure(DRIVE_MODE, 0)  # Single shot, never continuous or self-timer.
            self._configure(EVF_MODE, 1)
            self._configure(EVF_OUTPUT, self._get(EVF_OUTPUT) | 2)
        except Exception:
            self.disconnect()
            raise

    def _on_object(self, event, item, context):
        # Keep the transferred SDK reference until the worker drains this queue.
        if item:
            self.objects.append((event, item))
        return 0

    def _on_state(self, event, data, context):
        if event in {SHUTDOWN, 0x306}:  # Disconnected or fatal camera-internal error.
            self.offline = True
        elif event == WILL_SHUTDOWN:
            self.extend_timer = True
        elif event == CAPTURE_ERROR and self.waiting:
            self.capture_error = data
        return 0

    def health(self):
        return bool(self.session_open and self.camera and not self.offline)

    def poll(self):
        if not self.initialized:
            return
        self._assert_thread()
        self.com.PumpWaitingMessages()
        self._check(self.sdk.EdsGetEvent(), "nhận sự kiện")
        if self.offline:
            raise AppError("CAM_OFFLINE", "Canon đã ngắt kết nối. Kiểm tra USB/nguồn rồi kết nối lại.", 503)
        if self.extend_timer:
            self.extend_timer = False
            self._check(self.sdk.EdsSendCommand(self.camera, 1, 0), "giữ kết nối")
        while self.objects:
            event, item = self.objects.popleft()
            try:
                if event == TRANSFER_REQUEST:
                    if self.waiting and self.photo is None and self.transfer_error is None:
                        self.photo = self._download(item)
                    else:
                        self.sdk.EdsDownloadCancel(item)
            except Exception as exc:
                self.transfer_error = exc
            finally:
                self.sdk.EdsRelease(item)

    def _stream_bytes(self, stream):
        length, pointer = U64(), Ref()
        self._check(self.sdk.EdsGetLength(stream, ct.byref(length)), "đọc độ dài ảnh")
        if not 0 < length.value <= MAX_IMAGE_BYTES:
            raise AppError("CAM_IMAGE_SIZE", "Ảnh Canon trống hoặc vượt 25 MB. Chỉ dùng JPEG để tải ảnh.")
        self._check(self.sdk.EdsGetPointer(stream, ct.byref(pointer)), "đọc dữ liệu ảnh")
        if not pointer:
            raise AppError("CAM_IMAGE", "SDK Canon chưa trả dữ liệu ảnh.")
        return ct.string_at(pointer, length.value)

    def _download(self, item):
        stream, info = Ref(), DirectoryInfo()
        complete = False
        try:
            self._check(self.sdk.EdsGetDirectoryItemInfo(item, ct.byref(info)), "đọc thông tin ảnh")
            if info.is_folder or not info.filename.lower().endswith((b".jpg", b".jpeg")):
                raise AppError("CAM_IMAGE_FORMAT", "Máy ảnh cần chụp JPEG. Không nhận RAW hoặc video.")
            if not 0 < info.size <= MAX_IMAGE_BYTES:
                raise AppError("CAM_IMAGE_SIZE", "Ảnh Canon trống hoặc vượt giới hạn 25 MB.")
            self._check(self.sdk.EdsCreateMemoryStream(info.size, ct.byref(stream)), "tạo bộ nhớ nhận ảnh")
            self._check(self.sdk.EdsDownload(item, info.size, stream), "tải ảnh gốc")
            data = self._stream_bytes(stream)
            if not data.startswith(b"\xff\xd8"):
                raise AppError("CAM_IMAGE_FORMAT", "Ảnh Canon nhận được không phải JPEG.")
            self._check(self.sdk.EdsDownloadComplete(item), "xác nhận tải ảnh")
            complete = True
            return data
        finally:
            if not complete:
                self.sdk.EdsDownloadCancel(item)
            if stream:
                self.sdk.EdsRelease(stream)

    def start_preview(self):
        self._assert_thread()
        if not self.health():
            raise AppError("CAM_OFFLINE", "Canon chưa kết nối. Kiểm tra USB và bật nguồn máy ảnh.", 503)
        import cv2
        import numpy as np
        deadline = time.monotonic() + (8 if self.last_frame is None else 1)
        stream, evf = Ref(), Ref()
        try:
            self._check(self.sdk.EdsCreateMemoryStream(0, ct.byref(stream)), "tạo Live View")
            self._check(self.sdk.EdsCreateEvfImageRef(stream, ct.byref(evf)), "mở Live View")
            while time.monotonic() < deadline:
                self.poll()
                error = self.sdk.EdsDownloadEvfImage(self.camera, evf)
                if not error:
                    frame = cv2.imdecode(np.frombuffer(self._stream_bytes(stream), dtype=np.uint8), cv2.IMREAD_COLOR)
                    if frame is None:
                        raise AppError("CAM_PREVIEW", "Không giải mã được Live View từ Canon.")
                    self.last_frame, self.last_frame_at = frame, time.monotonic()
                    return frame
                if error not in {BUSY, NOT_READY}:
                    self._check(error, "tải Live View")
                if self.last_frame is not None and time.monotonic() - self.last_frame_at < 2:
                    return self.last_frame
                time.sleep(0.05)
            raise AppError("CAM_PREVIEW", "Canon chưa có Live View. Chọn chế độ chụp ảnh, đóng EOS Utility rồi kết nối lại.", 503)
        finally:
            if evf:
                self.sdk.EdsRelease(evf)
            if stream:
                self.sdk.EdsRelease(stream)

    def capture(self):
        self._assert_thread()
        if not self.health():
            raise AppError("CAM_OFFLINE", "Canon chưa kết nối.", 503)
        if self.uncertain:
            raise AppError("CAM_CAPTURE_UNKNOWN", "Lần chụp trước chưa nhận được ảnh. Nhấn Kết nối lại camera trước khi chụp lại.")
        self.poll()  # Discard unsolicited/old transfers before accepting this shot.
        self.photo = self.transfer_error = self.capture_error = None
        self.shutter_accepted = False
        self.waiting = True
        try:
            self.shutter_accepted = True  # Unknown command failures may still expose.
            error = self.sdk.EdsSendCommand(self.camera, 0, 0)
            if error in {AF_FAILED, BUSY}:
                self.shutter_accepted = False
            if error in {AF_FAILED, BUSY}:
                self.waiting = False
                self._release_focus()
            self._check(error, "chụp ảnh")
            deadline = time.monotonic() + self.settings.capture_timeout_seconds
            while time.monotonic() < deadline:
                self.poll()
                if self.capture_error is not None:
                    error, self.capture_error = self.capture_error, None
                    if error == AF_FAILED:
                        self.shutter_accepted = False
                        self.waiting = False
                        self.photo = None
                        self._release_focus()
                    self._check(error or 0x8D07, "sự kiện chụp ảnh")
                if self.transfer_error:
                    raise self.transfer_error
                if self.photo is not None:
                    return self.photo
                time.sleep(0.02)
            raise AppError("CAM_CAPTURE_TIMEOUT", "Đã gửi lệnh chụp nhưng chưa nhận ảnh. Kiểm tra USB/nguồn và kết nối lại camera trước khi chụp lại.")
        except Exception:
            self.uncertain = self.shutter_accepted
            raise
        finally:
            # Keep late transfers for the SAME photo reservation, without re-firing.
            if not self.uncertain:
                self.waiting = False
                self.photo = None

    def _release_focus(self):
        # These commands release controls only; neither can expose a new photo.
        for command, operation in ((PRESS_SHUTTER, "release_shutter"), (EVF_AF, "stop_af")):
            deadline = time.monotonic() + 1
            while True:
                error = self.sdk.EdsSendCommand(self.camera, command, SHUTTER_OFF)
                if error != BUSY or time.monotonic() >= deadline:
                    break
                self.com.PumpWaitingMessages()
                self.sdk.EdsGetEvent()
                time.sleep(0.05)
            if error:
                # Unsupported cancellation also requires reconnect, rather than
                # reporting a successful AF reset that the body never accepted.
                exc = AppError("CAM_FOCUS_RESET", "Không nhả được trạng thái lấy nét. Đang phục hồi camera.", 503)
                exc.sdk_error, exc.operation = f"0x{error:08X}", operation
                raise exc
        self.capture_error = None

    def soft_recover(self):
        if self.uncertain or not self.health():
            return False
        self.waiting = False
        self._release_focus()
        self.poll()
        self.start_preview()
        return True

    def recover_capture(self, timeout_seconds=5):
        """Drain a late original only; this method NEVER sends a shutter command."""
        self._assert_thread()
        if not self.waiting:
            return None  # A new SDK session cannot identify an old exposure safely.
        deadline = time.monotonic() + timeout_seconds
        while self.health():
            self.poll()
            if self.photo is not None:
                data, self.photo = self.photo, None
                self.uncertain = self.waiting = self.shutter_accepted = False
                return data
            if self.transfer_error or time.monotonic() >= deadline:
                break
            time.sleep(0.02)
        return None

    def disconnect(self, restore=False):
        if self.owner is not None:
            self._assert_thread()
        self.waiting = False
        try:
            if self.sdk and self.session_open:
                if restore and not self.offline:
                    for prop, value in reversed(list(self.saved_properties.items())):
                        data = U32(value)
                        self.sdk.EdsSetPropertyData(self.camera, prop, 0, ct.sizeof(data), ct.byref(data))
                self.sdk.EdsCloseSession(self.camera)
            if self.sdk:
                while self.objects:
                    event, item = self.objects.popleft()
                    if event == TRANSFER_REQUEST:
                        self.sdk.EdsDownloadCancel(item)
                    self.sdk.EdsRelease(item)
                if self.camera:
                    self.sdk.EdsRelease(self.camera)
                if self.initialized:
                    self.sdk.EdsTerminateSDK()
        except Exception:
            logging.getLogger(__name__).warning("CAM_CANON_CLEANUP")
        finally:
            if self.com:
                self.com.CoUninitialize()
            if self.dll_directory:
                self.dll_directory.close()
            self.sdk = self.camera = self.com = self.dll_directory = None
            self.initialized = self.session_open = False
            self.object_callback = self.state_callback = None
            self.saved_properties.clear()
            self.objects.clear()
            self.offline = self.extend_timer = self.uncertain = False
            self.shutter_accepted = False
            self.capture_error = None
            self.last_frame = self.transfer_error = self.photo = None
            self.owner = None
