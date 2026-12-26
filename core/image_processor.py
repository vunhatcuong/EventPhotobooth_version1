from io import BytesIO
from PIL import Image, ImageOps


def compose(frame, paths, quality, dpi):
    canvas = Image.new('RGB', frame.artwork.size, 'white')
    for (x, y, mask), path in zip(frame.slots, paths, strict=True):
        with Image.open(path) as source:
            photo = ImageOps.exif_transpose(source).convert('RGB')
            fitted = ImageOps.fit(photo, mask.size, method=Image.Resampling.LANCZOS)
            canvas.paste(fitted, (x, y), mask)
    canvas.paste(frame.artwork, mask=frame.artwork.getchannel('A'))
    buf = BytesIO()
    canvas.save(buf, 'JPEG', quality=quality, subsampling=0, dpi=(dpi, dpi))
    return buf.getvalue()
