import cv2


class Webcam:
    def __init__(self, settings, quality):
        self.index = settings.device_index
        self.quality = quality
        self.device = None

    def connect(self):
        self.device = cv2.VideoCapture(self.index, cv2.CAP_DSHOW)
        if not self.health():
            self.disconnect()
            self.device = cv2.VideoCapture(self.index)
        if not self.health():
            raise ConnectionError('Webcam offline')

    def health(self):
        return self.device is not None and self.device.isOpened()

    def start_preview(self):
        ok, image = self.device.read()
        if not ok:
            raise ConnectionError('Webcam frame unavailable')
        return image

    def capture(self):
        ok, encoded = cv2.imencode('.jpg', self.start_preview(), [cv2.IMWRITE_JPEG_QUALITY, self.quality])
        if not ok:
            raise ValueError('JPEG encoding failed')
        return encoded.tobytes()

    def disconnect(self):
        if self.device is not None:
            self.device.release()
