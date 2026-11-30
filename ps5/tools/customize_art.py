"""Custom icon, background and name for the PS5 title: makes sce_sys's icon0.png, pic0.dds and pic1.dds from your own pictures.

    python3 -I ps5/tools/customize_art.py --image art.png --out my_art [--icon icon.png] [--pic0 other.png] [--title "My name"]
    python3 -I ps5/tools/customize_art.py --image art.png --apply /data/PPSA99198    (a title folder already built: only its sce_sys changes)
    python3 -I ps5/tools/customize_art.py --from-nup oot.nup --out my_art               (the game's own icon and name, from your .nup)
    python3 -I ps5/tools/customize_art.py --from-nup oot.nup --image shot.png --out my_art   (its icon and name, and your picture as background)

What the console reads from sce_sys/ (the same files ps5/sce_sys/ holds):
    icon0.png   512 x 512, RGB                            the tile on the home screen
    pic0.dds    3840 x 2160, BC7 (DXGI 98), one mip       background
    pic1.dds    3840 x 2160, BC7 (DXGI 98), one mip       background of the game's hub page
    param.json  "titleName" (the name shown); titleId, contentId and conceptId are left alone: the title's paths
                (/data/homebrew/PPSA99198, logs, saves) are fixed by them

--from-nup reads the game's own icon and name from your .nup (the same metadata the builder reads, nx2/game_title.py): the icon
becomes icon0.png, the name the title's name, and, without --image, the backgrounds are made from the icon (blurred, darkened,
with the icon in the middle). Nothing is downloaded; the pictures come from your own copy of the game.

--out makes the three files (and a param.json with the new name, when --title is given and a param.json is found) in a folder, to
give the builder as --art <folder>. --apply writes them straight into a built title folder's sce_sys.

The BC7 encoder here is a small one (mode 6 only: one subset, 7-bit endpoints and 4-bit indices per 4 x 4 block, endpoints on
each block's main colour axis). It needs only Pillow and numpy, and is made for pictures and artwork: a smooth or soft background
comes out near the source; a hard one-pixel line can show colour fringes. It has no GPU or compressor tool behind it.
"""
import argparse
import json
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
STOCK = os.path.join(ROOT, "ps5", "sce_sys")
W, H = 3840, 2160
ICON = 512
NX2_DIR = None   # (the builder points this at the kit's nx2: there is no ROOT/nx2 in a package)
WEIGHTS = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64], np.float32)


def cover(im, w, h):
    """the picture scaled to fill w x h and cropped in the middle"""
    s = max(w / im.width, h / im.height)
    nw, nh = max(w, round(im.width * s)), max(h, round(im.height * s))
    im = im.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - w) // 2, (nh - h) // 2
    return im.crop((x, y, x + w, y + h))


def dds_header():
    """DDS + DX10 headers of a 3840 x 2160 BC7_UNORM texture, one mip: 148 bytes, as the stock pic1.dds has them"""
    pf = struct.pack("<II4sIIIII", 32, 0x4, b"DX10", 0, 0, 0, 0, 0)
    head = struct.pack("<4sIIIIIII44s", b"DDS ", 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | 0x80000, H, W, W * H, 1, 1, b"\0" * 44)
    head += pf + struct.pack("<IIIII", 0x1000, 0, 0, 0, 0)
    head += struct.pack("<IIIII", 98, 3, 0, 1, 1)   # DXGI_FORMAT_BC7_UNORM, texture 2D, no flags, 1 element, straight alpha
    assert len(head) == 148, len(head)
    return head


def bc7_mode6(rgb):
    """BC7 blocks (bytes, 16 each, rows of blocks top to bottom) of an opaque image: rgb is (h, w, 3) uint8, h and w multiples of 4"""
    h, w, _ = rgb.shape
    bh, bw = h // 4, w // 4
    blocks = rgb.reshape(bh, 4, bw, 4, 3).transpose(0, 2, 1, 3, 4).reshape(bh * bw, 16, 3)
    out = np.empty((bh * bw, 2), np.uint64)
    step = 1 << 15
    for s in range(0, len(blocks), step):
        b = blocks[s:s + step].astype(np.float32)
        n = len(b)
        mean = b.mean(axis=1, keepdims=True)
        d = b - mean
        cov = np.einsum("npi,npj->nij", d, d) + np.eye(3, dtype=np.float32) * 1e-3
        axis = np.linalg.eigh(cov)[1][:, :, -1]                   # (n, 3): the main colour axis of each block
        t = np.einsum("npi,ni->np", d, axis)                      # each pixel's place on it
        lo, hi = t.min(axis=1), t.max(axis=1)
        e0 = np.clip(mean[:, 0, :] + axis * lo[:, None], 0, 255)
        e1 = np.clip(mean[:, 0, :] + axis * hi[:, None], 0, 255)
        # 7 bits and the p-bit: the alpha channel needs p = 1 (127 << 1 | 1 = 255), which the colours then share: odd values
        q0 = np.clip(np.rint((e0 - 1) / 2), 0, 127).astype(np.int64)
        q1 = np.clip(np.rint((e1 - 1) / 2), 0, 127).astype(np.int64)
        r0, r1 = (q0 * 2 + 1).astype(np.float32), (q1 * 2 + 1).astype(np.float32)
        # the index of each pixel: the weight whose colour (between the two endpoints as stored) is nearest
        pal = r0[:, None, :] + (r1 - r0)[:, None, :] * (WEIGHTS[None, :, None] / 64.0)      # (n, 16, 3)
        idx = ((b[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(axis=3).argmin(axis=2).astype(np.int64)   # (n, 16)
        flip = idx[:, 0] >= 8      # the first pixel's index keeps 3 bits: its top bit must be 0, so the endpoints swap
        idx = np.where(flip[:, None], 15 - idx, idx)
        q0, q1 = np.where(flip[:, None], q1, q0), np.where(flip[:, None], q0, q1)
        lo64 = np.full(n, 0x40, np.uint64)      # mode 6: six zeros, then a one
        shift = 7
        for c in range(3):
            lo64 |= q0[:, c].astype(np.uint64) << np.uint64(shift); shift += 7
            lo64 |= q1[:, c].astype(np.uint64) << np.uint64(shift); shift += 7
        lo64 |= np.uint64(127) << np.uint64(shift); shift += 7     # alpha 0
        lo64 |= np.uint64(127) << np.uint64(shift); shift += 7     # alpha 1
        lo64 |= np.uint64(1) << np.uint64(63)                      # p-bit 0
        hi64 = np.ones(n, np.uint64)                               # p-bit 1, then the 63 index bits
        hi64 |= idx[:, 0].astype(np.uint64) << np.uint64(1)
        for k in range(1, 16):
            hi64 |= idx[:, k].astype(np.uint64) << np.uint64(4 * k)
        out[s:s + n, 0], out[s:s + n, 1] = lo64, hi64
    return out.astype("<u8").tobytes()


def from_nup(path):
    """(name, icon picture) of the game in a .nup, the way the builder reads them (nx2/game_title.py)"""
    sys.path.insert(0, NX2_DIR or os.path.join(ROOT, "nx2"))
    import game_title
    got = game_title.from_nup(path)
    if not got:
        sys.exit("%s has no name or icon in its metadata: use --image" % path)
    name, icon = got
    pic = game_title.picture(icon)
    return name, pic


def card(icon):
    """a 3840 x 2160 background made from a square icon: the icon blurred and darkened to fill, and the icon itself, with rounded
    corners and a soft shadow, in the middle"""
    small = cover(icon.convert("RGB"), 480, 270).filter(ImageFilter.GaussianBlur(14))
    bg = ImageEnhance.Brightness(small.resize((W, H), Image.LANCZOS)).enhance(0.55)
    size = 1000
    pic = icon.convert("RGB").resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=140, fill=255)
    x, y = (W - size) // 2, (H - size) // 2
    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((x, y + 30, x + size, y + size + 30), radius=140, fill=170)
    shadow = shadow.filter(ImageFilter.GaussianBlur(40))
    bg.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), shadow)
    bg.paste(pic, (x, y), mask)
    return bg


def write_dds(path, im):
    im = cover(im.convert("RGB"), W, H)
    with open(path, "wb") as f:
        f.write(dds_header())
        f.write(bc7_mode6(np.asarray(im, dtype=np.uint8)))


def write_icon(path, im):
    cover(im.convert("RGB"), ICON, ICON).save(path, "PNG", optimize=True)


def make(args, dest):
    """the files in dest (a folder, or a title's sce_sys). Any of --from-nup, --image, --icon may be given; with none of them only
    the name (--title) is written"""
    os.makedirs(dest, exist_ok=True)
    name = icon_pic = None
    if args.from_nup:
        name, icon_pic = from_nup(args.from_nup)
    main = Image.open(args.image) if args.image else None
    icon = Image.open(args.icon) if args.icon else (icon_pic if icon_pic is not None else main)
    if icon is not None:
        # (the backgrounds: your picture, else a card made from the icon)
        background = main if main is not None else card(icon)
        write_icon(os.path.join(dest, "icon0.png"), icon)
        write_dds(os.path.join(dest, "pic1.dds"), background)
        write_dds(os.path.join(dest, "pic0.dds"), Image.open(args.pic0) if args.pic0 else background)
    title = args.title or name
    if title:
        src = os.path.join(dest, "param.json")
        if not os.path.exists(src):
            src = os.path.join(STOCK, "param.json")
        if not os.path.exists(src):
            print("no param.json to take the name into: the name is skipped", file=sys.stderr)
            return
        j = json.load(open(src, encoding="utf-8-sig"))
        lang = j["localizedParameters"].get("defaultLanguage", "en-US")
        j["localizedParameters"].setdefault(lang, {})["titleName"] = title
        with open(os.path.join(dest, "param.json"), "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(j, indent=2) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--image", help="the picture for the backgrounds (and the icon, without --icon or --from-nup)")
    ap.add_argument("--from-nup", metavar="FILE", help="take the icon and the name from your game's .nup")
    ap.add_argument("--icon", help="a separate picture for the icon (cropped square from the middle)")
    ap.add_argument("--pic0", help="a separate picture for pic0.dds (the other one stays --image)")
    ap.add_argument("--title", help="the name shown (param.json's titleName)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", help="a folder to put the files in, for the builder's --art")
    g.add_argument("--apply", help="a title folder already built: its sce_sys is changed in place")
    a = ap.parse_args()
    if not (a.image or a.from_nup or a.icon or a.title):
        ap.error("--image, --icon, --from-nup or --title is needed")
    if a.apply:
        sce = os.path.join(a.apply, "sce_sys")
        if not os.path.isfile(os.path.join(sce, "param.json")):
            sys.exit("%s is not a built title folder (no sce_sys/param.json)" % a.apply)
        make(a, sce)
        print("done: " + sce)
    else:
        make(a, a.out)
        print("done: " + a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
