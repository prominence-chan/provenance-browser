"""Render the extension's toolbar icons from one square source image.

    python3 scripts/make_icons.py <source.png> [extension dir]

icon128 keeps 96 px of art inside 16 px transparent padding (what the Chrome Web Store asks for); icon48 has a 2 px
margin; icon16 is full-bleed with a light unsharp mask so it stays crisp in the toolbar."""
import os, sys

from PIL import Image, ImageFilter

SIZES = ((16, 16), (48, 44), (128, 96))  # (canvas, art)


def tile(im, size, art):
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    a = im.resize((art, art), Image.LANCZOS)
    if art <= 48:
        a = a.filter(ImageFilter.UnsharpMask(radius=0.6, percent=60, threshold=1))
    o = (size - art) // 2
    canvas.alpha_composite(a, (o, o))
    return canvas


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    out = argv[1] if len(argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                     "src", "provenance_browser", "extension")
    im = Image.open(argv[0]).convert("RGBA")
    if im.width != im.height:
        raise SystemExit("the source must be square")
    for size, art in SIZES:
        path = os.path.join(out, f"icon{size}.png")
        tile(im, size, art).save(path, optimize=True)
        print("wrote", path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
