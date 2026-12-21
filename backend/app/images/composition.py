from io import BytesIO

from PIL import Image, ImageDraw, ImageOps

from .provider import Failure


def decode(raw: bytes) -> Image.Image:
    try:
        with Image.open(BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width * im.height > 16_000_000 or getattr(im, "is_animated", False):
                raise Failure("invalid")
            image = ImageOps.exif_transpose(im).convert("RGBA")
            image.info.clear()
            return image
    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        EOFError,
        OverflowError,
    ):
        raise Failure("invalid") from None


def prepare_reference(raw: bytes) -> bytes:
    with decode(raw) as image:
        image.thumbnail((496, 496), Image.Resampling.LANCZOS)
        out = BytesIO()
        image.save(out, "PNG")
        return out.getvalue()


def compose(raw: bytes, size: tuple[int, int], logo: bytes | None) -> bytes:
    # Contain the complete design even for ratios outside the inference range.
    with decode(raw) as artwork:
        canvas = ImageOps.pad(
            artwork.convert("RGB"),
            size,
            method=Image.Resampling.LANCZOS,
            color=artwork.getpixel((0, 0))[:3],
        )
    draw = ImageDraw.Draw(canvas)
    if logo:
        unit = min(size)
        margin = round(unit * 0.065)
        side = round(unit * 0.125)
        mark = decode(logo)
        ratio = side / max(mark.size)
        mark = mark.resize(
            tuple(max(1, round(v * ratio)) for v in mark.size), Image.Resampling.LANCZOS
        )
        draw.rounded_rectangle(
            (margin, margin, margin + side, margin + side),
            radius=side // 7,
            fill="white",
        )
        canvas.paste(
            mark,
            (margin + (side - mark.width) // 2, margin + (side - mark.height) // 2),
            mark,
        )
    output = BytesIO()
    canvas.save(output, "PNG", dpi=(300, 300))
    return output.getvalue()
