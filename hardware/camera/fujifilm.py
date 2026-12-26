"""Fujifilm X-T5 USB adapter for XAPI.dll; SDK calls stay in its own process.

ABI: Fujifilm XAPI.h / XAPIOpt.h and X-T5.h. Windows long is 32-bit,
XSDK_HANDLE is pointer-sized, and SDK structures are packed to one byte.
"""
import ctypes as ct
import logging
import hashlib
import io
import os
import shutil
from pathlib import Path
import threading
import time

from hardware.camera.camera import AppError
from core.utils import atomic as atomic_write

I32, U32, Ref = ct.c_int32, ct.c_uint32, ct.c_void_p
START_LIVE, STOP_LIVE = 0x3301, 0x3302
SET_QUALITY, GET_QUALITY = 0x2129, 0x2130
SET_FORMAT, GET_FORMAT = 0x219E, 0x219F
LIVE, JPEG, NONE = 4, 7, 5
MAX_IMAGE_BYTES = 25 * 1024 * 1024
SDK_FILES = ("XAPI.dll", "FF0016API.dll", "FTLPTP.dll", "FTLPTPIP.dll", "XSDK.DAT")
BUSY, AF_FAILED, COMMUNICATION = 0x1006, 0x1007, 0x2001
SHOOT_S1_OFF, CANCEL = 0x0104, 0x000F
RELEASE_ACTIVE = 0x0100 | 0x0200 | 0x0400 | 0x0800


class ImageInfo(ct.Structure):
    _pack_ = 1
    _fields_ = [("name", ct.c_char * 32), ("format", I32), ("size", I32),
                ("height", I32), ("width", I32), ("depth", I32), ("preview_size", I32), ("image", Ref)]


class DeviceInfo(ct.Structure):
    _pack_ = 1
    _fields_ = [(key, ct.c_char * 256) for key in
                ("vendor", "manufacturer", "product", "firmware", "device_type", "serial", "framework")] + [
                    ("device_id", ct.c_ubyte), ("device_name", ct.c_char * 32), ("y_number", ct.c_char * 32)]


class FujifilmCamera:
    def __init__(self, settings, root, progress=None, recovery_directory=None):
        self.settings = settings
        self.progress = progress
        self.recovery_directory = Path(recovery_directory) if recovery_directory is not None else Path(root) / "runtime/data/originals/camera-recovery"
        path = (Path(root) / settings.active_sdk_path).resolve()
        if path.name.lower() == "xapi.dll":
            path = path.parent
        elif (path / "64bit" / "XAPI.dll").is_file():
            path = path / "64bit"
        self.directory = path
        self.sdk = self.camera = self.com = self.dll_directory = None
        self.owner = None
        self.initialized = self.live = self.uncertain = False
        self.offline = self.waiting = False
        self.pending_data = None
        self.af_rejected = False
        self.live_needs_delete = True
        self.pending_image = None
        self.last_frame = None
        self.last_frame_at = self.next_poll = 0
        self.saved_properties = []
        self.saved_drive = self.saved_priority = None

    def _assert_thread(self):
        if self.owner != threading.get_ident():
            raise AppError("CAM_THREAD", "Fujifilm SDK phải chạy trong worker camera.")

    def _error_number(self):
        api, error = I32(), I32()
        if self.sdk:
            self.sdk.XSDK_GetErrorNumber(self.camera, ct.byref(api), ct.byref(error))
        return error.value

    def _check(self, result, operation, error=None):
        if result != 0:
            error = self._error_number() if error is None else error
            hint = {0x1006: "Máy ảnh đang bận. Đóng X Acquire, Lightroom và ứng dụng tether khác.",
                    0x1007: "Không lấy nét được. Kiểm tra ánh sáng, khoảng cách hoặc chuyển MF.",
                    0x1011: "Kiểm tra driver USB Fujifilm.",
                    0x1012: "Giữ đầy đủ DLL model và XSDK.DAT trong thư mục SDK.",
                    0x1015: "Chọn USB TETHER SHOOTING FIXED trên máy ảnh.",
                    0x1016: "Máy ảnh chưa sẵn sàng đổi quyền điều khiển. Thoát menu và nhả nút chụp trên máy ảnh.",
                    0x1017: "SDK chưa chấp nhận thao tác trong chế độ điều khiển hiện tại. Kiểm tra chế độ USB tether và trạng thái kết nối.",
                    0x2001: "Mất kết nối USB. Kiểm tra cáp và nguồn máy ảnh."}.get(error, "Kiểm tra USB, nguồn và chế độ USB tether shooting.")
            code = {BUSY: "CAM_BUSY", AF_FAILED: "CAM_AF_FAILED", COMMUNICATION: "CAM_OFFLINE",
                    0x1003: "CAM_OFFLINE", 0x1016: "CAM_BUSY", 0x1017: "CAM_BUSY"}.get(error, "CAM_FUJI_SDK")
            if code == "CAM_OFFLINE":
                self.offline = True
            exc = AppError(code, f"Fujifilm {operation} (0x{error:08X}): {hint}", 503)
            exc.sdk_error, exc.operation = f"0x{error:08X}", operation
            raise exc

    def _bind(self):
        signatures = {
            "XSDK_Init": [Ref], "XSDK_Exit": [],
            "XSDK_Detect": [I32, Ref, Ref, ct.POINTER(I32)],
            "XSDK_OpenEx": [ct.c_char_p, ct.POINTER(Ref), ct.POINTER(I32), Ref],
            "XSDK_Close": [Ref], "XSDK_GetErrorNumber": [Ref, ct.POINTER(I32), ct.POINTER(I32)],
            "XSDK_GetDeviceInfo": [Ref, ct.POINTER(DeviceInfo)],
            "XSDK_GetPriorityMode": [Ref, ct.POINTER(I32)], "XSDK_SetPriorityMode": [Ref, I32],
            "XSDK_GetDriveMode": [Ref, ct.POINTER(I32)], "XSDK_SetDriveMode": [Ref, I32],
            "XSDK_GetReleaseStatus": [Ref, ct.POINTER(I32)],
            "XSDK_Release": [Ref, I32, ct.POINTER(I32), ct.POINTER(I32)],
            "XSDK_ReadImageInfo": [Ref, ct.POINTER(ImageInfo)],
            "XSDK_ReadImage": [Ref, Ref, U32], "XSDK_DeleteImage": [Ref],
            # Fixed arguments of the C varargs functions; extras are explicitly typed.
            "XSDK_SetProp": [Ref, I32, I32], "XSDK_GetProp": [Ref, I32, I32],
        }
        for name, arguments in signatures.items():
            function = getattr(self.sdk, name)
            function.argtypes, function.restype = arguments, I32
            if self.progress:
                def call(*args, native=function, operation=name):
                    self.progress(operation)
                    return native(*args)
                setattr(self.sdk, name, call)

    def _get_prop(self, code):
        value = I32()
        self._check(self.sdk.XSDK_GetProp(self.camera, code, 1, ct.byref(value)), f"đọc cấu hình 0x{code:04X}")
        return value.value

    def _set_prop(self, code, value=None):
        args = () if value is None else (I32(value),)
        self._check(self.sdk.XSDK_SetProp(self.camera, code, len(args), *args), f"đặt cấu hình 0x{code:04X}")

    def _live_view(self, enabled):
        if getattr(self.settings, "fujifilm_preview_source", "usb") == "hdmi":
            return  # HDMI is independently owned; never send USB Start/StopLiveView.
        if self.live != enabled:
            self._set_prop(START_LIVE if enabled else STOP_LIVE)
            self.live = enabled

    def _connection_state(self, stage, **values):
        if self.progress:
            details = " ".join(f"{name}={value}" for name, value in values.items())
            self.progress(f"FUJI_STATE {stage} {details}")

    def connect(self):
        self.disconnect()
        if os.name != "nt" or ct.sizeof(Ref) != 8:
            raise AppError("CAM_SDK_PLATFORM", "Bộ Fujifilm SDK hiện tại cần Windows và Python 64-bit.", 503)
        missing = [name for name in SDK_FILES if not (self.directory / name).is_file()]
        if missing:
            raise AppError("CAM_SDK_MISSING", "Fujifilm SDK thiếu: " + ", ".join(missing) + ". Giữ nguyên thư mục 64bit của SDK.", 503)
        self.owner = threading.get_ident()
        try:
            try:
                import pythoncom
            except ImportError as exc:
                raise AppError("CAM_SDK_DEPENDENCY", "Fujifilm cần pywin32. Cài python -m pip install -e \".[booth]\".", 503) from exc
            pythoncom.CoInitialize()
            self.com = pythoncom
            self.dll_directory = os.add_dll_directory(str(self.directory))
            try:
                self.sdk = ct.CDLL(str(self.directory / "XAPI.dll"))
                self._bind()
            except (OSError, AttributeError) as exc:
                raise AppError("CAM_SDK_LOAD", "Không nạp được Fujifilm XAPI.dll 64-bit hoặc các DLL phụ thuộc.", 503) from exc
            self._check(self.sdk.XSDK_Init(None), "khởi tạo SDK")
            self.initialized = True
            count, mode = I32(), I32()
            self._check(self.sdk.XSDK_Detect(1, None, None, ct.byref(count)), "tìm máy ảnh USB")
            if count.value <= self.settings.fujifilm_index:
                raise AppError("CAM_CONNECT", "Không tìm thấy Fujifilm ở fujifilm_index đã chọn. Bật máy, cắm USB và chọn USB TETHER SHOOTING FIXED.", 503)
            self.camera = Ref()
            device = f"ENUM:{self.settings.fujifilm_index}".encode("ascii")
            self._check(self.sdk.XSDK_OpenEx(device, ct.byref(self.camera), ct.byref(mode), None), "mở kết nối")
            if not self.camera:
                raise AppError("CAM_CONNECT", "Fujifilm SDK chưa trả kết nối máy ảnh.", 503)
            self._connection_state("open", mode=mode.value)
            if mode.value and not mode.value & 0x0001:  # XSDK_DSC_MODE_TETHER; zero means SDK did not report it.
                raise AppError("CAM_USB_MODE", "X-T5 chưa mở ở chế độ tether. Chọn USB TETHER SHOOTING FIXED trên máy ảnh.", 503)
            info = DeviceInfo()
            self._check(self.sdk.XSDK_GetDeviceInfo(self.camera, ct.byref(info)), "đọc model")
            if "X-T5" not in info.product.decode("ascii", errors="replace").upper():
                raise AppError("CAM_MODEL", "Adapter Fujifilm hiện dành cho X-T5. Kiểm tra máy ảnh và fujifilm_index.", 503)
            # A retained original blocks mode changes and StartLiveView in FIXED
            # tether. Persist it before asking the camera to do anything else.
            self._recover_retained_originals()
            priority, drive = I32(), I32()
            self._check(self.sdk.XSDK_GetPriorityMode(self.camera, ct.byref(priority)), "đọc quyền điều khiển")
            self.saved_priority = priority.value
            self._connection_state("priority", current=priority.value)
            if priority.value not in {1, 2}:
                raise AppError("CAM_CONTROL_MODE", "SDK trả chế độ điều khiển X-T5 không hợp lệ.", 503)
            if priority.value != 2:
                self._take_pc_control()
            # Opening a camera is not a shutter operation. Never issue RELEASE
            # CANCEL here: an idle/restarted body may reject it with SHOOT_ERROR.
            self._check(self.sdk.XSDK_GetDriveMode(self.camera, ct.byref(drive)), "đọc chế độ chụp")
            self.saved_drive = drive.value
            self._connection_state("drive", current=drive.value)
            if drive.value == 0x0008:  # XSDK_DRIVE_MODE_MOVIE
                raise AppError("CAM_STILL_MODE", "X-T5 đang ở chế độ quay phim. Chuyển cần STILL/MOVIE sang STILL để chụp ảnh.", 503)
            if drive.value != 4:
                self._check(self.sdk.XSDK_SetDriveMode(self.camera, 4), "chọn chụp từng ảnh")
            for get_code, set_code, value in ((GET_QUALITY, SET_QUALITY, 2), (GET_FORMAT, SET_FORMAT, JPEG)):
                current = self._get_prop(get_code)
                self._connection_state("image_setting", code=f"0x{get_code:04X}", current=current, requested=value)
                self.saved_properties.append((set_code, current))
                if current != value:
                    self._set_prop(set_code, value)
            self._live_view(True)
        except Exception:
            self.disconnect()
            raise

    def _recover_retained_originals(self):
        """Quarantine unclaimed JPEGs; acknowledge only after an intact durable copy exists."""
        from PIL import Image
        for _ in range(4):
            info = self._info()
            if info is None or (info.format & 0xFF) == LIVE:
                return
            kind = info.format & 0xFF
            self._connection_state("retained_original", format=kind, size=info.size)
            if kind != JPEG:
                raise AppError("CAM_PENDING_IMAGE", "Bộ đệm X-T5 còn ảnh RAW/HEIF. Giữ nguyên ảnh và tải ảnh bằng công cụ Fujifilm trước.", 503)
            try:
                self.recovery_directory.mkdir(parents=True, exist_ok=True)
                if shutil.disk_usage(self.recovery_directory).free < info.size + 1024**2:
                    raise OSError("Insufficient recovery storage")
            except OSError as exc:
                raise AppError("CAM_RECOVERY_STORAGE", "Không đủ chỗ lưu ảnh tồn X-T5. Giải phóng dung lượng trước khi kết nối lại.", 503) from exc
            identity = (bytes(info.name), info.image, info.size)
            data = self._read(info)
            digest = hashlib.sha256(data).hexdigest()
            path = self.recovery_directory / (digest[:32] + ".jpg")
            try:
                with Image.open(io.BytesIO(data)) as image:
                    if image.format != "JPEG":
                        raise ValueError("Invalid JPEG")
                    image.verify()
                if not path.exists():
                    atomic_write(path, data)
                if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    raise ValueError("Recovery checksum mismatch")
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                raise AppError("CAM_RECOVERY_STORAGE", "Chưa lưu được ảnh tồn từ X-T5. Giữ nguyên bộ đệm; kiểm tra dung lượng và thư mục lưu ảnh.", 503) from exc
            try:
                current = self._info()
            except AppError as exc:
                if exc.code != "CAM_OFFLINE":
                    raise
                # Some X-T5 transfers consume the original and invalidate the
                # old SDK session. The file is durable; reopen once, never shoot.
                self._connection_state("retained_original_saved_reconnect", checksum=digest, size=len(data))
                raise AppError("CAM_RECOVERY_RECONNECT", "Đã lưu nguyên ảnh tồn. Đang mở lại kết nối SDK X-T5.", 503) from exc
            if current and (bytes(current.name), current.image, current.size) == identity:
                self._check(self.sdk.XSDK_DeleteImage(self.camera), "xác nhận ảnh tồn đã lưu")
            # If ReadImage advanced the queue, do not acknowledge the next image.
            self._connection_state("retained_original_saved", checksum=digest, size=len(data))
            if current is None:
                return
        raise AppError("CAM_RECOVERY_PENDING", "Đã lưu phục hồi 4 ảnh tồn. Kết nối lại để tiếp tục nhận những ảnh còn lại.", 503)

    def _take_pc_control(self):
        """Prefer PC priority, but do not confuse camera priority with disconnection."""
        deadline = time.monotonic() + 3
        while True:
            try:
                self._check(self.sdk.XSDK_SetPriorityMode(self.camera, 2), "chuyển quyền điều khiển PC")
                return
            except AppError as exc:
                if exc.code != "CAM_BUSY":
                    raise
                if time.monotonic() >= deadline:
                    priority = I32()
                    self._check(self.sdk.XSDK_GetPriorityMode(self.camera, ct.byref(priority)), "xác nhận quyền điều khiển")
                    self._connection_state("priority_fallback", current=priority.value, sdk_error=exc.sdk_error)
                    if priority.value in {1, 2}:
                        # CAMERA and PC are both SDK priority modes. Connection
                        # succeeds only if the required settings and Live View
                        # calls below actually succeed in the remaining mode.
                        return
                    raise
                self.com.PumpWaitingMessages()
                time.sleep(0.15)

    def health(self):
        return bool(self.initialized and self.camera and not self.offline)

    def _info(self):
        info = ImageInfo()
        result = self.sdk.XSDK_ReadImageInfo(self.camera, ct.byref(info))
        error = self._error_number() if result else 0
        if error == BUSY:
            return None
        self._check(result, "đọc thông tin ảnh", error)
        return info if info.size > 0 and (info.format & 0xFF) != NONE else None

    def _read(self, info):
        if not 0 < info.size <= MAX_IMAGE_BYTES:
            raise AppError("CAM_IMAGE_SIZE", "Ảnh Fujifilm trống hoặc vượt giới hạn 25 MB. Chọn JPEG Fine.")
        data = ct.create_string_buffer(info.size)
        self._check(self.sdk.XSDK_ReadImage(self.camera, data, info.size), "tải ảnh")
        result = data.raw
        if not result.startswith(b"\xff\xd8"):
            raise AppError("CAM_IMAGE_FORMAT", "Dữ liệu Fujifilm không phải JPEG. Không dùng RAW/HEIF cho phiên chụp.")
        return result

    def _preview_frame(self, info):
        import cv2
        import numpy as np
        if (info.format & 0xFF) != LIVE:
            raise AppError("CAM_PENDING_IMAGE", "Không xử lý ảnh gốc như khung Live View.")
        data = self._read(info)
        frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise AppError("CAM_PREVIEW", "Không giải mã được Live View từ Fujifilm.")
        # The connected X-T5 returns SEQUENCE on DeleteImage after a valid LIVE
        # read. Remember that behavior for this connection only; never suppress
        # an original-photo acknowledgement error.
        if self.live_needs_delete:
            result = self.sdk.XSDK_DeleteImage(self.camera)
            error = self._error_number() if result else 0
            if error == 0x1001:
                self.live_needs_delete = False
            else:
                self._check(result, "giải phóng khung Live View", error)
        self.last_frame, self.last_frame_at = frame, time.monotonic()

    def poll(self):
        if not self.health():
            return
        self._assert_thread()
        self.com.PumpWaitingMessages()
        if time.monotonic() < self.next_poll or self.pending_image or self.waiting:
            return
        self.next_poll = time.monotonic() + 0.15
        info = self._info()
        if info:
            if (info.format & 0xFF) != LIVE:
                raise AppError("CAM_PENDING_IMAGE", "Fujifilm còn ảnh chưa được lưu bởi phiên hiện tại. Không xóa ảnh hoặc chụp đè; nhờ nhân viên kiểm tra bộ đệm máy ảnh.")
            self._preview_frame(info)

    def start_preview(self):
        self._assert_thread()
        if not self.health():
            raise AppError("CAM_OFFLINE", "Fujifilm chưa kết nối. Kiểm tra USB và nguồn máy ảnh.", 503)
        if getattr(self.settings, "fujifilm_preview_source", "usb") == "hdmi":
            return None  # Internal USB recovery can finish without reading an HDMI frame.
        self._live_view(True)
        deadline = time.monotonic() + (8 if self.last_frame is None else 1)
        while time.monotonic() < deadline:
            self.poll()
            if self.last_frame is not None and time.monotonic() - self.last_frame_at < 2:
                return self.last_frame
            time.sleep(0.02)
        raise AppError("CAM_PREVIEW", "Chưa nhận được Live View X-T5. Kiểm tra chế độ USB tether shooting.", 503)

    def capture(self):
        self._assert_thread()
        if not self.health():
            raise AppError("CAM_OFFLINE", "Fujifilm chưa kết nối.", 503)
        if self.uncertain or self.pending_image:
            raise AppError("CAM_CAPTURE_UNKNOWN", "Lần chụp trước chưa được xác nhận lưu. Kiểm tra ảnh và kết nối lại camera trước khi chụp tiếp.")
        self._live_view(False)
        try:
            # Drain only preview frames; never erase an unclaimed original.
            for _ in range(64):
                info = self._info()
                if info is None:
                    break
                if (info.format & 0xFF) != LIVE:
                    raise AppError("CAM_PENDING_IMAGE", "Máy ảnh còn ảnh chưa chuyển. Không gửi thêm lệnh chụp.")
                self._preview_frame(info)
            else:
                raise AppError("CAM_BUSY", "Bộ đệm Live View chưa sẵn sàng. Kết nối lại camera.")
            options, autofocus = I32(0), I32()
            self.waiting = True
            self.uncertain = True  # An ambiguous shutter response must never be retried automatically.
            result = self.sdk.XSDK_Release(self.camera, SHOOT_S1_OFF, ct.byref(options), ct.byref(autofocus))
            if result:
                error = self._error_number()
                if error in {BUSY, AF_FAILED, 0x1016, 0x1017}:
                    self.uncertain = self.waiting = False
                self.af_rejected = error == AF_FAILED
                self._check(result, "chụp ảnh", error)
            if autofocus.value == 0:  # XSDK_RELEASE_AF_FAILURE, not AF_UNCHECK (MF).
                self.uncertain = self.waiting = False
                self.af_rejected = True
                exc = AppError("CAM_AF_FAILED", "Fujifilm không lấy nét được. Bỏ lượt chụp và phục hồi camera.", 503)
                exc.sdk_error, exc.operation = "0x00001007", "release_af_status"
                raise exc
            data = self._collect_original(self.settings.capture_timeout_seconds)
            if data is not None:
                return data
            raise AppError("CAM_CAPTURE_TIMEOUT", "Đã gửi lệnh chụp X-T5 nhưng chưa nhận ảnh. Kiểm tra USB và kết nối lại camera trước khi chụp tiếp.")
        finally:
            if not self.uncertain:
                self.waiting = False
            # Leave AF failures stopped for the worker's bounded recovery flow.

    def _collect_original(self, timeout_seconds):
        if self.pending_data is not None:
            return self.pending_data
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            self.com.PumpWaitingMessages()
            info = self._info()
            if info:
                kind = info.format & 0xFF
                if kind == LIVE:
                    self._preview_frame(info)
                elif kind == JPEG:
                    self.pending_data = self._read(info)
                    self.pending_image = (bytes(info.name), info.image)
                    return self.pending_data
                else:
                    raise AppError("CAM_IMAGE_FORMAT", "X-T5 cần JPEG. Ảnh RAW/HEIF trong bộ đệm được giữ nguyên.")
            time.sleep(0.02)
        return None

    def recover_capture(self, timeout_seconds=5):
        self._assert_thread()
        if not self.waiting or not self.health():
            return None
        return self._collect_original(timeout_seconds)  # Never re-fire the shutter.

    def _cancel_focus(self):
        options, autofocus, status = I32(), I32(), I32()
        self._check(self.sdk.XSDK_GetReleaseStatus(self.camera, ct.byref(status)), "kiểm tra AF/shutter")
        if not status.value & RELEASE_ACTIVE:
            return
        self._check(self.sdk.XSDK_Release(self.camera, CANCEL, ct.byref(options), ct.byref(autofocus)), "nhả AF/shutter")
        deadline = time.monotonic() + 1
        while True:
            self._check(self.sdk.XSDK_GetReleaseStatus(self.camera, ct.byref(status)), "kiểm tra AF/shutter")
            if not status.value & RELEASE_ACTIVE:
                return
            if time.monotonic() >= deadline:
                raise AppError("CAM_FOCUS_RESET", "Fujifilm chưa nhả AF/shutter. Cần kết nối lại camera.", 503)
            self.com.PumpWaitingMessages()
            time.sleep(0.05)

    def soft_recover(self):
        if self.uncertain or self.pending_image or not self.health():
            return False
        self._cancel_focus()
        self._live_view(False)
        if self.af_rejected:
            # Preflight established an empty original queue before this single
            # release. Only its rejected JPEG may be discarded; never RAW/others.
            for _ in range(64):
                info = self._info()
                if info is None:
                    break
                kind = info.format & 0xFF
                if kind not in {LIVE, JPEG}:
                    raise AppError("CAM_PENDING_IMAGE", "Còn ảnh khác trong bộ đệm Fujifilm. Giữ ảnh và nhờ nhân viên hỗ trợ.")
                if kind == LIVE:
                    self._preview_frame(info)
                else:
                    self._check(self.sdk.XSDK_DeleteImage(self.camera), "bỏ lượt chụp lỗi AF")
                if kind == JPEG:
                    break
            else:
                raise AppError("CAM_BUSY", "Chưa giải phóng được lượt chụp lỗi AF.")
            self.af_rejected = False
        self.last_frame = None
        self._live_view(True)
        self.start_preview()
        return True

    def photo_saved(self):
        """Called only after LocalStore has durably saved the original and outbox."""
        if not self.pending_image:
            return
        self._assert_thread()
        try:
            info = self._info()
            if not info or (bytes(info.name), info.image) != self.pending_image:
                raise AppError("CAM_BUFFER_CHANGED", "Bộ đệm Fujifilm đã thay đổi. Không xóa ảnh khác.")
            self._check(self.sdk.XSDK_DeleteImage(self.camera), "xác nhận ảnh đã lưu")
            self.pending_image = None
            self.pending_data = None
            self.uncertain = self.waiting = False
            self._live_view(True)
        except Exception:
            self.uncertain = True
            raise  # Parent retains the saved checksum and retries ACK safely.

    def ack_saved_image(self, expected_checksum):
        """After reconnect, delete only a buffer matching an already durable file."""
        self._assert_thread()
        for _ in range(64):
            info = self._info()
            if info is None:
                self.pending_image = self.pending_data = None
                self.uncertain = self.waiting = False
                self._live_view(True)
                # Empty/BUSY is not proof the old ACK completed. Keep the checksum
                # in the parent so a late original can be reconciled on reconnect.
                return False
            if (info.format & 0xFF) == LIVE:
                self._preview_frame(info)
                continue
            if (info.format & 0xFF) != JPEG or hashlib.sha256(self._read(info)).hexdigest() != expected_checksum:
                raise AppError("CAM_BUFFER_CHANGED", "Bộ đệm còn ảnh khác chưa được lưu. Giữ nguyên ảnh và nhờ nhân viên hỗ trợ.")
            self.pending_image = (bytes(info.name), info.image)
            self.photo_saved()
            return True
        raise AppError("CAM_BUSY", "Bộ đệm Fujifilm chưa sẵn sàng để xác nhận ảnh đã lưu.")

    def disconnect(self, restore=False):
        if self.owner is not None:
            self._assert_thread()
        def cleanup(operation, action):
            # A failed stop/cancel must not skip Close and Exit. Native hangs are
            # still bounded by the parent process deadline.
            try:
                result = action()
                if result not in (None, 0):
                    logging.getLogger("agent").warning("CAM_FUJI_CLEANUP_FAILED", extra={"operation": operation})
            except Exception:
                logging.getLogger("agent").warning("CAM_FUJI_CLEANUP_FAILED", extra={"operation": operation})
        try:
            if self.sdk and self.camera:
                if not self.offline:
                    if self.waiting or self.uncertain or self.af_rejected:
                        cleanup("cancel_release", self._cancel_focus)
                    if self.live:
                        cleanup("stop_live", lambda: self.sdk.XSDK_SetProp(self.camera, STOP_LIVE, 0))
                if restore:
                    for code, value in reversed(self.saved_properties):
                        cleanup("restore_property", lambda: self.sdk.XSDK_SetProp(self.camera, code, 1, I32(value)))
                    if self.saved_drive is not None:
                        cleanup("restore_drive", lambda: self.sdk.XSDK_SetDriveMode(self.camera, self.saved_drive))
                    if self.saved_priority is not None:
                        cleanup("restore_priority", lambda: self.sdk.XSDK_SetPriorityMode(self.camera, self.saved_priority))
                cleanup("XSDK_Close", lambda: self.sdk.XSDK_Close(self.camera))
            if self.sdk and self.initialized:
                cleanup("XSDK_Exit", self.sdk.XSDK_Exit)
        finally:
            if self.com:
                self.com.CoUninitialize()
            if self.dll_directory:
                self.dll_directory.close()
            self.sdk = self.camera = self.com = self.dll_directory = None
            self.initialized = self.live = self.uncertain = False
            self.offline = self.waiting = False
            self.af_rejected = False
            self.live_needs_delete = True
            self.pending_data = None
            self.last_frame = self.pending_image = None
            self.saved_properties.clear()
            self.saved_drive = self.saved_priority = self.owner = None
            self.next_poll = 0
