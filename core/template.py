from dataclasses import dataclass
from functools import lru_cache
import cv2
import numpy as np
from PIL import Image


@dataclass
class Frame:
    artwork: Image.Image
    slots: list


def detect(path, cfg):
    return _detect(path, path.stat().st_mtime_ns, cfg.alpha_threshold,
                   cfg.min_slot_area_ratio, cfg.row_tolerance_ratio)


@lru_cache(maxsize=3)
def _detect(path, revision, threshold, minimum, tolerance):
    with Image.open(path) as source:
        if source.format != 'PNG' or source.mode != 'RGBA':
            raise ValueError('Expected RGBA PNG')
        artwork = source.copy()
    w, h = artwork.size
    alpha = np.array(artwork.getchannel('A'))
    count, labels, stats, _ = cv2.connectedComponentsWithStats((alpha < threshold).astype('uint8'), connectivity=8)
    slots = []
    for i in range(1, count):
        x, y, width, height, area = map(int, stats[i])
        if area < w*h*minimum or min(width, height) < 8:
            continue
        if x*y == 0 or x+width >= w or y+height >= h:
            raise ValueError('Opening touches edge')
        region = (labels[y:y+height, x:x+width] == i).astype('uint8')
        # Extend the photo under antialiased edges. Apply frame alpha only once.
        mask = cv2.dilate(region, np.ones((3, 3), np.uint8))*255
        slots.append((x, y, Image.fromarray(mask)))
    if not slots:
        raise ValueError('No valid openings')
    rows = []
    for slot in sorted(slots, key=lambda s: s[1]):
        if not rows or slot[1]-rows[-1][0][1] > tolerance*h:
            rows.append([])
        rows[-1].append(slot)
    return Frame(artwork, [slot for row in rows for slot in sorted(row, key=lambda s: s[0])])
