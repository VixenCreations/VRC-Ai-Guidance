"""Read a screen recording as images: probe it, build labelled contact sheets, tile consecutive full-rate frames, track a coloured blob per frame, and lay still images out on labelled sheets."""

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vixio


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        exe = shutil.which("ffmpeg")
        if exe:
            return exe
    sys.exit("no ffmpeg: pip install imageio-ffmpeg (it bundles one), or put ffmpeg on PATH")


def probe(src):
    err = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", src], capture_output=True, text=True, errors="replace").stderr
    info = {"duration": None, "width": None, "height": None, "fps": None, "codec": None}
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    v = re.search(r"Video: (\w+).*?, (\d{2,5})x(\d{2,5})", err)
    if v:
        info["codec"], info["width"], info["height"] = v.group(1), int(v.group(2)), int(v.group(3))
    f = re.search(r"([\d.]+) fps", err)
    if f:
        info["fps"] = float(f.group(1))
    return info


def box(text):
    vals = [int(round(float(t))) for t in text.split(",")]
    if len(vals) != 4 or vals[2] <= 0 or vals[3] <= 0:
        raise argparse.ArgumentTypeError("a box is x,y,w,h in native video pixels")
    return tuple(vals)


def window(a):
    out = []
    if a.start:
        out += ["-ss", str(a.start)]
    if a.duration:
        out += ["-t", str(a.duration)]
    return out


def crop_filter(b):
    x, y, w, h = b
    return "crop=%d:%d:%d:%d" % (w, h, x, y)


def check_boxes(boxes, info):
    for b in boxes or []:
        if info["width"] and (b[0] + b[2] > info["width"] or b[1] + b[3] > info["height"]):
            sys.exit("box %s falls outside the %dx%d frame. Boxes are native video pixels: scale any coordinate read "
                     "off a downscaled image back up first" % (",".join(map(str, b)), info["width"], info["height"]))


def extract(src, a, fps, tmp):
    subprocess.run([ffmpeg_exe(), "-v", "error"] + window(a) + ["-i", src, "-vf", "fps=%g" % fps,
                    os.path.join(tmp, "f_%05d.png")], check=True)
    return sorted(glob.glob(os.path.join(tmp, "f_*.png")))


def cmd_info(a):
    info = probe(a.video)
    if info["duration"] is None:
        print("not a readable video: %s" % a.video)
        return 2
    print("%s\n  %.2f s, %sx%s, %s fps, %s" % (a.video, info["duration"], info["width"], info["height"], info["fps"], info["codec"]))
    print("  boxes for sheet/tile/track are x,y,w,h in these native pixels")
    return 0


def cmd_frame(a):
    info = probe(a.video)
    check_boxes([a.crop] if a.crop else [], info)
    vf = [crop_filter(a.crop)] if a.crop else []
    if a.width:
        vf.append("scale=%d:-1" % a.width)
    cmd = [ffmpeg_exe(), "-v", "error", "-y", "-ss", str(a.at), "-i", a.video, "-frames:v", "1"]
    if vf:
        cmd += ["-vf", ",".join(vf)]
    subprocess.run(cmd + [a.out], check=True)
    print("wrote %s" % a.out)
    return 0


def cmd_sheet(a):
    from PIL import Image, ImageDraw
    info = probe(a.video)
    check_boxes(a.crop, info)
    os.makedirs(a.out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="vf_")
    try:
        frames = extract(a.video, a, a.fps, tmp)
        if not frames:
            print("no frames in that window")
            return 2
        t0 = float(a.start or 0)
        tiles = []
        for i, path in enumerate(frames):
            im = Image.open(path).convert("RGB")
            parts = [im.crop((b[0], b[1], b[0] + b[2], b[1] + b[3])) for b in (a.crop or [(0, 0, im.width, im.height)])]
            h = int(parts[-1].height * a.width / parts[-1].width)
            parts = [p.resize((max(1, int(p.width * h / p.height)), h)) for p in parts]
            w = sum(p.width for p in parts) + 4 * (len(parts) - 1)
            tile = Image.new("RGB", (w, h + 18), (20, 20, 20))
            x = 0
            for p in parts:
                tile.paste(p, (x, 18))
                x += p.width + 4
            ImageDraw.Draw(tile).text((4, 3), "t=%.2fs  #%d" % (t0 + i / a.fps, i), fill=(255, 255, 0))
            tiles.append(tile)
        written = []
        for s in range(0, len(tiles), a.per_sheet):
            chunk = tiles[s:s + a.per_sheet]
            tw, th = chunk[0].size
            rows = (len(chunk) + a.cols - 1) // a.cols
            sheet = Image.new("RGB", (tw * a.cols, th * rows))
            for k, t in enumerate(chunk):
                sheet.paste(t, ((k % a.cols) * tw, (k // a.cols) * th))
            name = os.path.join(a.out, "%s_%02d.jpg" % (a.prefix, s // a.per_sheet))
            sheet.save(name, quality=85)
            written.append((name, sheet.size))
        print("%d frames at %g fps -> %d sheet(s)" % (len(frames), a.fps, len(written)))
        for name, size in written:
            print("  %s %dx%d" % (name, size[0], size[1]))
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tga", ".tif", ".tiff")


def gather_images(items):
    found, missing = [], []
    for item in items:
        if os.path.isdir(item):
            hits = sorted(os.path.join(item, f) for f in os.listdir(item) if f.lower().endswith(IMAGE_EXTS))
        elif any(c in item for c in "*?["):
            hits = sorted(p for p in glob.glob(item, recursive=True) if p.lower().endswith(IMAGE_EXTS))
        else:
            hits = [item] if os.path.isfile(item) else []
        if not hits:
            missing.append(item)
        found.extend(h for h in hits if h not in found)
    return found, missing


def cmd_stills(a):
    from PIL import Image, ImageDraw
    files, missing = gather_images(a.images)
    for m in missing:
        print("no match: %s" % m)
    name_of = lambda p: os.path.splitext(os.path.basename(p))[0]
    if a.match:
        files = [f for f in files if any(m.lower() in name_of(f).lower() for m in a.match)]
    if a.skip:
        files = [f for f in files if not any(s.lower() in os.path.basename(f).lower() for s in a.skip)]
    if not files:
        print("no images to lay out")
        return 2
    if a.flipped_dir:
        os.makedirs(a.flipped_dir, exist_ok=True)
    label_h = 0 if a.no_labels else 18
    cells = []
    for f in files:
        im = Image.open(f)
        size = im.size
        im = im.convert("RGBA")
        if a.flip:
            im = im.transpose(Image.FLIP_TOP_BOTTOM)
            if a.flipped_dir:
                im.save(os.path.join(a.flipped_dir, os.path.splitext(os.path.basename(f))[0] + ".png"))
        scale = a.width / im.width
        if a.height:
            scale = min(scale, a.height / im.height)
        if scale < 1 or a.grow:
            im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
        cells.append((f, size, im))
    bg = a.bg if a.bg.startswith("#") else "#" + a.bg
    root, ext = os.path.splitext(a.out)
    ext = ext.lower() or ".jpg"
    parent = os.path.dirname(os.path.abspath(a.out))
    os.makedirs(parent, exist_ok=True)
    chunks = [cells[s:s + a.per_sheet] for s in range(0, len(cells), a.per_sheet)]
    written = []
    for n, chunk in enumerate(chunks):
        cw = max(c[2].width for c in chunk)
        cols = max(1, min(a.cols, len(chunk)))
        heights = [max(c[2].height for c in chunk[r:r + cols]) + label_h for r in range(0, len(chunk), cols)]
        tops = [sum(heights[:r]) + 4 * r for r in range(len(heights))]
        sheet = Image.new("RGB", (cw * cols + 4 * (cols - 1), tops[-1] + heights[-1]), bg)
        draw = ImageDraw.Draw(sheet)
        for k, (f, size, im) in enumerate(chunk):
            x, y = (k % cols) * (cw + 4), tops[k // cols]
            sheet.paste(im, (x + (cw - im.width) // 2, y + label_h), im)
            if label_h:
                text = "%s  %dx%d" % (name_of(f), size[0], size[1])
                draw.text((x + 3, y + 3), text[:max(4, cw // 6)], fill=(255, 255, 0))
        name = a.out if len(chunks) == 1 else "%s_%02d%s" % (root, n, ext)
        if ext in (".jpg", ".jpeg"):
            sheet.save(name, quality=88)
        else:
            sheet.save(name)
        written.append((name, sheet.size, len(chunk)))
    print("%d image(s) -> %d sheet(s)%s" % (len(cells), len(written), ", flipped upright" if a.flip else ""))
    for name, size, count in written:
        print("  %s %dx%d (%d)" % (name, size[0], size[1], count))
    return 0 if not missing else 1


def cmd_tile(a):
    info = probe(a.video)
    check_boxes([a.crop] if a.crop else [], info)
    rows = (a.frames + a.cols - 1) // a.cols
    vf = []
    if a.every > 1:
        vf.append("select='not(mod(n\\,%d))'" % a.every)
    if a.crop:
        vf.append(crop_filter(a.crop))
    vf += ["scale=%d:-1" % a.width, "tile=%dx%d" % (a.cols, rows)]
    cmd = [ffmpeg_exe(), "-v", "error", "-y", "-ss", str(a.start or 0), "-i", a.video, "-vf", ",".join(vf),
           "-frames:v", "1", "-fps_mode", "passthrough", a.out]
    subprocess.run(cmd, check=True)
    step = a.every / info["fps"] if info["fps"] else None
    print("wrote %s: %d consecutive frames%s, left to right, top to bottom" % (
        a.out, a.frames, " %.3f s apart" % step if step else ""))
    return 0


def cmd_track(a):
    from PIL import Image
    info = probe(a.video)
    check_boxes([a.box], info)
    lo = [int(v) for v in a.rgb_min.split(",")]
    hi = [int(v) for v in a.rgb_max.split(",")]
    tmp = tempfile.mkdtemp(prefix="vf_")
    try:
        frames = extract(a.video, a, a.fps, tmp)
        x0, y0, w, h = a.box
        t0 = float(a.start or 0)
        points = []
        for i, path in enumerate(frames):
            im = Image.open(path).convert("RGB").crop((x0, y0, x0 + w, y0 + h))
            px = im.load()
            sx = sy = n = 0
            for y in range(h):
                for x in range(w):
                    r, g, b = px[x, y]
                    if lo[0] <= r <= hi[0] and lo[1] <= g <= hi[1] and lo[2] <= b <= hi[2]:
                        sx += x
                        sy += y
                        n += 1
            t = t0 + i / a.fps
            if n >= a.min_pixels:
                cx, cy = x0 + sx / n, y0 + sy / n
                points.append((t, cx, cy))
                print("t=%7.2f  px=%5d  centroid=(%7.1f, %7.1f)" % (t, n, cx, cy))
            else:
                print("t=%7.2f  px=%5d  none" % (t, n))
        if len(points) > 1:
            (ta, xa, ya), (tb, xb, yb) = points[0], points[-1]
            d = ((xb - xa) ** 2 + (yb - ya) ** 2) ** 0.5
            print("net %.1f px over %.2f s = %.1f px/s (dx %+.1f, dy %+.1f)" % (d, tb - ta, d / max(tb - ta, 1e-6), xb - xa, yb - ya))
        print("a centroid averages every matching pixel in the box: keep gizmos, UI and other blobs of that colour out of it")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    vixio.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("info", help="duration, size, frame rate and codec")
    p.add_argument("video")
    p.set_defaults(fn=cmd_info)

    p = sub.add_parser("frame", help="one frame as an image")
    p.add_argument("video")
    p.add_argument("--at", type=float, default=0.0, help="seconds")
    p.add_argument("--crop", type=box, help="x,y,w,h in native pixels")
    p.add_argument("--width", type=int, help="scale the output to this width")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_frame)

    p = sub.add_parser("sheet", help="labelled contact sheets, sampled at --fps, one row tile per frame")
    p.add_argument("video")
    p.add_argument("--out", required=True, help="folder for the sheets")
    p.add_argument("--fps", type=float, default=2.0, help="samples per second (default 2: an overview, never a motion test)")
    p.add_argument("--start", type=float)
    p.add_argument("--duration", type=float)
    p.add_argument("--crop", type=box, action="append", help="x,y,w,h native; repeat to place regions side by side")
    p.add_argument("--width", type=int, default=420, help="width of the last region in each tile")
    p.add_argument("--cols", type=int, default=2)
    p.add_argument("--per-sheet", type=int, default=12)
    p.add_argument("--prefix", default="sheet")
    p.set_defaults(fn=cmd_sheet)

    p = sub.add_parser("tile", help="consecutive frames at the full recorded rate in one image, for judging motion")
    p.add_argument("video")
    p.add_argument("--out", required=True, help="image path")
    p.add_argument("--start", type=float)
    p.add_argument("--frames", type=int, default=16)
    p.add_argument("--every", type=int, default=1, help="keep every Nth frame (1 = every frame)")
    p.add_argument("--crop", type=box)
    p.add_argument("--width", type=int, default=330, help="width of each tile")
    p.add_argument("--cols", type=int, default=4)
    p.set_defaults(fn=cmd_tile)

    p = sub.add_parser("stills", help="labelled contact sheets of still images (captures, covers, renders); no video or ffmpeg needed")
    p.add_argument("images", nargs="+", help="image files, folders or globs (on Windows write globs with forward slashes, not Git Bash /c/ paths)")
    p.add_argument("--out", required=True, help="sheet image path (.jpg, .png, .webp); past --per-sheet, _00, _01 ... go before the extension")
    p.add_argument("--match", action="append", help="keep only images whose name holds this text; repeatable")
    p.add_argument("--skip", action="append", help="drop images whose file name holds this text; repeatable")
    p.add_argument("--flip", action="store_true", help="turn each image upside down first (raw Unity ReadPixels or RenderTexture grabs)")
    p.add_argument("--flipped-dir", help="with --flip, also save each upright image here as PNG under its own name")
    p.add_argument("--cols", type=int, default=3)
    p.add_argument("--width", type=int, default=480, help="cell width; larger images shrink to it (default 480)")
    p.add_argument("--height", type=int, help="cell height cap; images shrink to fit both")
    p.add_argument("--grow", action="store_true", help="also enlarge smaller images to the cell")
    p.add_argument("--per-sheet", type=int, default=24)
    p.add_argument("--no-labels", action="store_true", help="no name and native size strip above each cell")
    p.add_argument("--bg", default="#222222", help="background colour (default #222222)")
    p.set_defaults(fn=cmd_stills)

    p = sub.add_parser("track", help="centroid per frame of the pixels inside --box that pass an RGB range")
    p.add_argument("video")
    p.add_argument("--box", type=box, required=True, help="x,y,w,h native")
    p.add_argument("--fps", type=float, default=10.0)
    p.add_argument("--start", type=float)
    p.add_argument("--duration", type=float)
    p.add_argument("--rgb-min", default="0,200,0", help="r,g,b lower bounds (default: bright green)")
    p.add_argument("--rgb-max", default="170,255,170", help="r,g,b upper bounds")
    p.add_argument("--min-pixels", type=int, default=5)
    p.set_defaults(fn=cmd_track)

    a = ap.parse_args()
    if getattr(a, "video", None) is not None and not os.path.isfile(a.video):
        print("no such file: %s" % a.video)
        return 2
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
