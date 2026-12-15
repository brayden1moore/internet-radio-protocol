"""Add a batch of daily playlist covers.

    python3 tools/daily_covers.py ~/Downloads/january 2027-01-01

Takes every photo in the folder (HEIC, JPG or PNG), in file-name order (the
order the phone took them), and saves them as assets/daily-covers/<date>.jpg,
one day each, starting from the date given. Square-cropped to 1200x1200.
Existing covers for those dates are replaced.

HEIC needs:  pip3 install pillow pillow-heif
"""
import sys
import datetime
from pathlib import Path
from PIL import Image, ImageOps

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pillow_heif = None

OUT = Path(__file__).resolve().parent.parent / "assets" / "daily-covers"
EXTS = {".heic", ".heif", ".jpg", ".jpeg", ".png"}


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    folder, day = Path(sys.argv[1]).expanduser(), datetime.date.fromisoformat(sys.argv[2])
    photos = sorted(p for p in folder.iterdir() if p.suffix.lower() in EXTS and not p.name.startswith("_"))
    if not photos:
        sys.exit(f"No photos in {folder}")
    if pillow_heif is None and any(p.suffix.lower() in (".heic", ".heif") for p in photos):
        sys.exit("HEIC photos need: pip3 install pillow-heif")
    OUT.mkdir(parents=True, exist_ok=True)
    for p in photos:
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        side = min(im.size)
        left, top = (im.width - side) // 2, (im.height - side) // 2
        im = im.crop((left, top, left + side, top + side)).resize((1200, 1200), Image.LANCZOS)
        dest = OUT / f"{day.isoformat()}.jpg"
        im.save(dest, quality=88, optimize=True)
        print(f"{p.name} -> {dest.name}")
        day += datetime.timedelta(days=1)


if __name__ == "__main__":
    main()
