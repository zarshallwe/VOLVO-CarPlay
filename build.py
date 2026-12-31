#!/usr/bin/env python3
"""CarPlay Core - builds an app that is made on it: the example, or yours.

  python build.py [--app FOLDER]                    build/pkg: the app folder as it sits on the unit
  python build.py [--app FOLDER] usb <XX> [part]    the same, then build/usb: the VBF for a USB stick. XX: two capital letters, higher than
                                                    any that were installed before. part: the 8-digit part number it rides on
  python build.py --fake30                          build/fake30/pkg, for the stories of an IHU 3.0 in tests/test_unit.py: a stand-in takes the place of
                                                    the unit's filters

FOLDER has app.conf, icon.png and qml/, as example/ does. Its build/ goes there too. If it has *.cpp or *.c files, they are the program's
window in place of the example's.
Needs `pip install ziglang pillow`."""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "ihu"))
import manifest  # noqa: E402
import toolchain  # noqa: E402

SDK, CORE, EXAMPLE = os.path.join(HERE, "ihu", "openihu"), os.path.join(HERE, "core"), os.path.join(HERE, "example")


def compile_all(cc, flags, sources, objdir):
    """compiles all of them, several at a time; returns the objects"""
    def one(src):
        obj = os.path.join(objdir, os.path.splitext(os.path.basename(src))[0] + ".o")
        r = subprocess.run(cc + flags + ["-c", "-o", obj, src], capture_output=True, text=True)
        return obj, r.returncode, r.stderr.strip()
    with ThreadPoolExecutor(os.cpu_count() or 4) as pool:
        done = list(pool.map(one, sources))
    for _, _, said in done:
        if said: print(said)
    if any(bad for _, bad, _ in done):
        sys.exit("FAILED")
    return [obj for obj, _, _ in done]


def decoder(tc, flags, out):
    """FFmpeg's H.264 decoder (third_party/ffmpeg, unchanged) for the map on the driver display, and h264/, which stands in for the rest of FFmpeg"""
    soft, ff = os.path.join(HERE, "h264"), os.path.join(HERE, "third_party", "ffmpeg")
    sources = [f for f in sorted(glob.glob(ff + "/lib*/*.c") + glob.glob(ff + "/lib*/arm/*.[cS]")) if not f.endswith(("_template.c", "/neon.S", "/asm.S"))]
    objdir = os.path.join(out, "obj-h264")
    shutil.rmtree(objdir, ignore_errors=True)
    os.makedirs(objdir)
    return compile_all(tc.cc, ["-I" + soft, "-I" + os.path.join(soft, "libc"), "-I" + ff] + [f for f in flags if not f.startswith("-W")]
                       + "-w -std=c11 -fno-math-errno -ffunction-sections -fdata-sections -DHAVE_AV_CONFIG_H -mfpu=neon".split(), sources + [os.path.join(soft, "decoder.c"), os.path.join(soft, "back.S")], objdir)


def program(app, conf, out, fake30=False):
    """the core and the app's own sources, in one program"""
    tc = toolchain.Ihu(SDK, out)
    more = [f for f in (os.path.join(CORE, "coredll_more.spec"), os.path.join(app, "coredll_more.spec")) if os.path.exists(f)]
    tc.imports("coredll", [os.path.join(SDK, "spec", "coredll.spec")] + more)
    qt = os.path.join(app, "qt.imports")
    tc.cxx_imports("qt", qt if os.path.exists(qt) else os.path.join(EXAMPLE, "qt.imports"))
    flags = tc.cflags + ["-Wall", "-Wextra", "-Wframe-larger-than=3900", "-I" + os.path.join(HERE, "ihu", "libc"), "-I" + CORE, "-ffile-prefix-map=%s=." % HERE,
                         "-ffile-prefix-map=%s=app" % app, '-DAPP_VERSION="%s"' % conf["VersionName"], '-DAPP_NAME="%s"' % conf["ApplicationName"]]
    own = glob.glob(app + "/*.c") + glob.glob(app + "/*.cpp")
    objs = decoder(tc, flags, out)
    for name, folder in (("core", CORE), ("app", app if own else EXAMPLE)):
        objdir = os.path.join(out, "obj-" + name)
        shutil.rmtree(objdir, ignore_errors=True)
        os.makedirs(objdir)
        neon = os.path.join(CORE, "convert.c")               # it alone uses the processor's vector unit
        sources = set(glob.glob(folder + "/*.c")) - {neon}
        if fake30 and folder == CORE: sources = sources - {os.path.join(CORE, "graph30.c")} | {os.path.join(HERE, "tests", "fake_graph30.c")}
        objs += compile_all(tc.cc, flags, sorted(sources), objdir)
        if folder == CORE: objs += compile_all(tc.cc, flags + ["-mfpu=neon"], [neon], objdir)
        objs += compile_all(tc.cxx, flags + tc.cxxflags, sorted(glob.glob(folder + "/*.cpp")), objdir)
    return tc.link(conf["ViewProcess"], objs, ["coredll", "qt"])


def icon(picture, side, share):
    """share: how much of the canvas it takes"""
    inner = round(side * share)
    canvas = Image.new("RGBA", (side, side))
    canvas.paste(picture.resize((inner, inner), Image.LANCZOS), ((side - inner) // 2,) * 2)
    return canvas


def package(app, conf, out, fake30=False):
    exe, pkg = program(app, conf, out, fake30), os.path.join(out, "pkg")
    shutil.rmtree(pkg, ignore_errors=True)
    shutil.copytree(os.path.join(app, "qml"), os.path.join(pkg, "qml"))
    picture = Image.open(os.path.join(app, "icon.png")).convert("RGBA")
    for name, side, share in (("app_pane", 84, 0.68), ("icon", 84, 0.68), ("mini", 80, 0.8), ("tile_icon", 176, 0.8)):
        icon(picture, side, share).save(os.path.join(pkg, name + ".png"))
    shutil.copy(exe, pkg)
    licenses = os.path.join(pkg, "licenses")
    os.makedirs(licenses)
    for source, name in ((os.path.join(HERE, "LICENSE"), "GPL-2.0.txt"), (os.path.join(SDK, "LICENSE"), "openihu.txt"), (os.path.join(HERE, "NOTICE.txt"), "carplay-core.txt"),
                         (os.path.join(HERE, "third_party", "ffmpeg", "COPYING.LGPLv2.1"), "ffmpeg-COPYING.LGPLv2.1"), (os.path.join(HERE, "third_party", "ffmpeg", "CREDITS"), "ffmpeg-CREDITS"),
                         (os.path.join(app, "NOTICE.txt"), "NOTICE.txt")):
        if os.path.exists(source): shutil.copy(source, os.path.join(licenses, name))
    manifest.write_manifest(conf, os.path.join(pkg, "ManifestFile.ini"))
    print("package folder %s (%d kB)" % (pkg, sum(os.path.getsize(f) for f in glob.glob(pkg + "/**/*.*", recursive=True)) // 1024))
    return pkg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", default=EXAMPLE)
    ap.add_argument("--fake30", action="store_true")
    ap.add_argument("usb", nargs="*", help="usb <XX> [part]")
    a = ap.parse_args()
    if a.usb and (a.fake30 or not re.fullmatch(r"usb [A-Z]{2}( \d{8})?", " ".join(a.usb))): sys.exit(__doc__)
    app = os.path.abspath(a.app)
    out = os.path.join(HERE if app == EXAMPLE else app, "build", *(["fake30"] if a.fake30 else []))
    conf = manifest.read_conf(os.path.join(app, "app.conf"))
    pkg = package(app, conf, out, a.fake30)
    if a.usb:
        to = os.path.join(out, "usb")
        shutil.rmtree(to, ignore_errors=True)
        subprocess.check_call([sys.executable, os.path.join(HERE, "ihu", "vbf.py"), "pack", pkg, to, "--sw-version", a.usb[1], "--app-version", conf["VersionName"],
                               *(["--part", a.usb[2]] if a.usb[2:] else [])])


if __name__ == "__main__":
    main()
