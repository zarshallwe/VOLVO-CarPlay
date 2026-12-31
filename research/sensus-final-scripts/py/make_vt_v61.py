# -*- coding: utf-8 -*-
"""VT/V61: based on the user's on-car VQ/V58 (NOT VR/VS, which were never installed).

Change 1 of this version: steering-wheel OK / play-pause reliability.
Root cause found in core/carplay.c media_keys(): the `state` latch was one-shot.
  - 15 failed writes (~15 s) latched state=-1 and the fix was never retried for the rest of
    that ignition cycle -> keys dead until the next start; the next start could succeed -> flaky.
  - After a success it returned early forever, so if DiPO.exe restarted and lost the in-memory
    patch, it was never re-applied -> keys dead until the app restarted.
Fix: failures back off instead of latching, and a verified patch is re-read every 5 s and
re-applied if DiPO lost it. Patch addresses/values and the 0x4971FD1F gate are unchanged.
"""
import pathlib, shutil, sys

R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
src_repo = R / "carplay_core_vq_repo"
dst_repo = R / "carplay_core_vt_repo"
src_app = pathlib.Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VQ_App")
dst_app = pathlib.Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VT_App")

if dst_repo.exists() or dst_app.exists():
    sys.exit("VT tree already exists; refusing to overwrite an unknown state")
shutil.copytree(src_repo, dst_repo)
shutil.copytree(src_app, dst_app, ignore=shutil.ignore_patterns("build"))

# ---- core/carplay.c: self-healing media_keys ----
cp = dst_repo / "core" / "carplay.c"
t = cp.read_text(encoding="utf-8")

old_head = """  static u32 checked;
  static int state;                                    /* 0 checking, 1 patched & verified, -1 unexpected code or gave up */
  static int fails;"""
new_head = """  static u32 checked;
  static int state;                                    /* 0 checking, 1 patched & verified, -1 unexpected code (never written) */
  static int fails;"""
assert old_head in t
t = t.replace(old_head, new_head)

old_gate = """  if (!media_ok || state) return;
  u32 now = GetTickCount();
  if (checked && now - checked < 1000) return;
  checked = now | 1;
  u32 w1 = 0, w2 = 0;
  if (!peek(P1_AT, &w1, 4) || !peek(P2_AT, &w2, 4)) return;
  if ((w1 != P1_OLD && w1 != P1_NEW) || (w2 != P2_OLD && w2 != P2_NEW)) {
    state = -1;
    LOG("[keys] media-key words are %x %x (not expected): left untouched", w1, w2);
    return;
  }
  if (w1 == P1_NEW && w2 == P2_NEW) { state = 1; return; }"""
new_gate = """  /* VT/V61: the latch is no longer one-shot. media_ok (the 0x4971FD1F gate) is still required, and unexpected
   * code is still never written. But a run of failed writes only backs off, and a verified patch is re-read every
   * 5 s: DiPO.exe keeps the patch only in its own memory, so if it restarts the patch is gone and must be written
   * again. This is what makes the wheel keys stop being flaky across ignition cycles and DiPO restarts. */
  if (!media_ok) return;
  u32 now = GetTickCount();
  u32 wait = state == 1 ? 5000 : fails >= 15 ? 30000 : 1000;
  if (checked && now - checked < wait) return;
  checked = now | 1;
  u32 w1 = 0, w2 = 0;
  if (!peek(P1_AT, &w1, 4) || !peek(P2_AT, &w2, 4)) { state = 0; return; }   /* not ready yet: just try again later */
  if ((w1 != P1_OLD && w1 != P1_NEW) || (w2 != P2_OLD && w2 != P2_NEW)) {
    if (state != -1) LOG("[keys] media-key words are %x %x (not expected): left untouched", w1, w2);
    state = -1;                                    /* another build's code: never written, but keep watching for a DiPO restart */
    return;
  }
  if (w1 == P1_NEW && w2 == P2_NEW) { if (state != 1) LOG("[keys] steering media-key fix active (single toggle sender, releases delivered)"); state = 1; fails = 0; return; }
  state = 0;                                       /* back to stock (a DiPO restart): fall through and write it again */"""
assert old_gate in t
t = t.replace(old_gate, new_gate)

old_tail = """  if (peek(P1_AT, &w1, 4) && peek(P2_AT, &w2, 4) && w1 == P1_NEW && w2 == P2_NEW) {
    state = 1;
    LOG("[keys] steering media-key fix active (single toggle sender, releases delivered)");
  } else if (++fails >= 15) {
    state = -1;
    LOG("[keys] media-key fix could not be written: left stock, nothing else changed");
  }"""
new_tail = """  if (peek(P1_AT, &w1, 4) && peek(P2_AT, &w2, 4) && w1 == P1_NEW && w2 == P2_NEW) {
    state = 1; fails = 0;
    LOG("[keys] steering media-key fix active (single toggle sender, releases delivered)");
  } else {
    ++fails;                                       /* VT: no permanent give-up; the wait above backs off after 15 tries */
    if (fails == 15) LOG("[keys] media-key fix not written yet: retrying every 30 s instead of giving up");
  }"""
assert old_tail in t
t = t.replace(old_tail, new_tail)
cp.write_text(t, encoding="utf-8")

# ---- app identity: VQ/V58 -> VT/V61 ----
conf = dst_app / "app.conf"
c = conf.read_text(encoding="utf-8")
c = c.replace("ViewProcess     = CarPlayVQ.exe", "ViewProcess     = CarPlayVT.exe")
c = c.replace("Version         = 58", "Version         = 61")
c = c.replace("VersionName     = 1.0.4-VQ-V58", "VersionName     = 1.0.4-VT-V61")
assert "CarPlayVT.exe" in c and "Version         = 61" in c and "1.0.4-VT-V61" in c
conf.write_text(c, encoding="utf-8")

qml = dst_app / "qml" / "main.qml"
q = qml.read_text(encoding="utf-8")
assert 'appVersion: "VQ-V58"' in q
qml.write_text(q.replace('appVersion: "VQ-V58"', 'appVersion: "VT-V61"'), encoding="utf-8")

print("VT repo:", dst_repo)
print("VT app :", dst_app)
print("MAKE_VT_OK (OK-key self-healing applied; scale/notch not done yet)")
