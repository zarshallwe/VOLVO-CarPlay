/* shell.cpp - the app's dealings with the unit's HMI: where on the screen it may draw, and when. Also what goes
 * between the page (qml/) and the rest: the buttons, and how things stand.
 *
 * From SPAppstore, view/shell.cpp, by way of SensusAuto and SensusMirror. The sequence follows sls13n's sensus-sdk.
 *
 * Built with ihu/toolchain.py and no Qt headers, so the object that receives Qt signals has its
 * meta-object written out by hand below (what moc would generate for a class with six slots). */
#include "view.h"

/* ---- meta-object of ViewShell ------------------------------------------------ */

static const struct {
  QByteArrayData data[8];
  char chars[56];
} shell_strings = {
  { /* offset = where the text starts, counted from its own entry */
    { -1, 9, 0, 8 * 16 - 0 * 16 + 0 },       /* 0 "ViewShell" */
    { -1, 6, 0, 8 * 16 - 1 * 16 + 10 },      /* 1 "onWill" */
    { -1, 0, 0, 8 * 16 - 2 * 16 + 17 },      /* 2 "" */
    { -1, 5, 0, 8 * 16 - 3 * 16 + 18 },      /* 3 "onDid" */
    { -1, 7, 0, 8 * 16 - 4 * 16 + 24 },      /* 4 "onFrame" */
    { -1, 6, 0, 8 * 16 - 5 * 16 + 32 },      /* 5 "onFull" */
    { -1, 9, 0, 8 * 16 - 6 * 16 + 39 },      /* 6 "onCommand" */
    { -1, 6, 0, 8 * 16 - 7 * 16 + 49 },      /* 7 "onDraw" */
  },
  "ViewShell\0onWill\0\0onDid\0onFrame\0onFull\0onCommand\0onDraw"
};

static const unsigned shell_data[] = {
  7,        /* revision */
  0,        /* class name */
  0, 0,     /* class info */
  6, 14,    /* methods: count, offset */
  0, 0,     /* properties */
  0, 0,     /* enums */
  0, 0,     /* constructors */
  0,        /* flags */
  0,        /* signal count */
  /* slots: name, argc, parameters, tag, flags (public slot) */
  1, 0, 44, 2, 0x0a,
  3, 0, 45, 2, 0x0a,
  4, 0, 46, 2, 0x0a,
  5, 0, 47, 2, 0x0a,
  6, 0, 48, 2, 0x0a,
  7, 0, 49, 2, 0x0a,
  /* parameters: return type only (QMetaType::Void) */
  43, 43, 43, 43, 43, 43,
  0
};

class ViewShell;
static void shell_static_metacall(QObject *o, QMetaObject::Call c, int id, void **a);
static QMetaObject shell_meta = { { 0 /* QObject's, set at start */, &shell_strings, shell_data, shell_static_metacall, 0, 0 } };

/* ---- the collapsed tile ----------------------------------------------------------- */

typedef void (*register_fn)(void *ui, void *name, void *spoken, void *picture, int slider, unsigned, unsigned, unsigned, int);
static register_fn register_app;
static wchar_t tile_picture[320];
typedef void (*pgv_fn)(void *ui, bool enabled);   /* QIVIBuiltInSystemUI::requestPageGroupView(bool): exact-name optional import */
static pgv_fn request_pgv;

static void put_text(void *at, const wchar_t *s) { new (at) QString(QString::fromWCharArray((const ushort_t *)s, (int)ihu_wcslen(s))); }

static void describe(QIVIBuiltInSystemUI *ui, bool collapsed)
{
  void *text[3];
  if (!register_app) return;
  put_text(&text[0], collapsed ? L"Lysview" : L"");
  put_text(&text[1], L"");
  put_text(&text[2], collapsed ? tile_picture : L"");
  register_app(ui, &text[0], &text[1], &text[2], 0, 0, 0, 0, 0);
  LOG("[view] tile: %s", collapsed ? "name and picture given" : "cleared, the app is open");
}

static bool same(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }

/* ---- the handshake --------------------------------------------------------------- */

class ViewShell : public QObject {
public:
  QQuickView *const view;

  ViewShell(QQuickView *v, QIVIBuiltInSystemUI *ui)
    : QObject(0), view(v), sysui(ui), timer(0), ticks(0), changing(false), allowed(false), loaded(false), frames(0), blank(0), beat(0),
      described(0), beats(0), seen(0), shown(0), userPaused(false), camPrev(0), mapReqState(0), lastDimView(-99), lastDimMode(-1),
      lastPreset(-99), lastAutoBoot(-1), startTick(GetTickCount()), lastMapTryAt(0), mapReqAt(0), autoEnterPending(false), autoEnterTries(0), lastAutoFsAt(0), last(),
      lastFsReqAt(0), lastPicAt(GetTickCount()), lastPics(0), cidFpsVal(0), pgCount(0), winHides(0), lastKeyVal(0), autoCarAllowed(true), lastPlacedLs(-1) {}

  const QMetaObject *metaObject() const override { return &shell_meta; }
  void *qt_metacast(const char *name) override { return name && same(name, "ViewShell") ? this : QObject::qt_metacast(name); }
  int qt_metacall(QMetaObject::Call c, int id, void **a) override
  {
    id = QObject::qt_metacall(c, id, a);
    if (id < 0) return id;
    if (c == QMetaObject::InvokeMetaMethod) {
      if (id < 6) shell_static_metacall(this, c, id, a);
      id -= 6;
    }
    return id;
  }

  bool eventFilter(QObject *w, QEvent *e) override
  {
    /* Read-only logging of Qt key codes (physical Home / steering keys): never intercept or swallow. */
    if (e && e->type() == QEvent::KeyPress) {
      int k = ((QKeyEvent *)e)->key();
      lastKeyVal = k; set("lastKey", k);
      LOG("[view] UH-V24 Qt key press 0x%x (watched %p)", k, (void *)w);
    }
    return QObject::eventFilter(w, e);
  }

  QObject *root() { return reinterpret_cast<QObject *>(view->rootObject()); }
  void set(const char *name, int v) { if (root()) root()->setProperty(name, QVariant(v)); }
  void set_text(const char *name, const u16 *s) { if (root()) root()->setProperty(name, QVariant(QString::fromWCharArray((const ushort_t *)s, (int)ihu_wcslen((const wchar_t *)s)))); }
  bool bootOffExists() { wchar_t p[320]; wsprintfW(p, L"%sboot.off", g_data); return ihu_file_exists(p) != 0; }

  void onWill()
  {
    LOG("[view] notifyWillSetWidgetState");
    changing = true;
    described = 0;
    watch();
    sysui->reportWillSetWidgetStateCompleted(QIVIBuiltInSystemUI::PausingResultNoCapture);
  }

  void onDid()
  {
    LOG("[view] notifyDidSetWidgetState");
    changing = false;
    applyLayout();
    int ls = (int)last.layoutState;
    /* Hidden HMI states (2/6) draw nothing and must be told DrawingResultNoDraw, or HMI waits on a first frame. */
    QIVIBuiltInSystemUI::DrawingResult dr = (ls == 3 || ls == 4 || ls == 5)
        ? QIVIBuiltInSystemUI::DrawingResultFirstDrawCompleted : QIVIBuiltInSystemUI::DrawingResultNoDraw;
    sysui->reportDidSetWidgetStateCompleted(dr);
    watch();
  }

  void onFrame() { if (!frames++) LOG("[view] first frame drawn"); }

  void onFull()
  {
    LOG("[view] full screen asked for");
    enterCarPlayView();
  }

  void onCommand(void **a)
  {
    if (!a || !a[1] || !a[2]) return;
    int what = *(int *)a[1], v = *(int *)a[2];
    LOG("[view] command %d, %d", what, v);
    if (what == 1) carplay_resize();
    else if (what == 2) {
      if (v) enterCarPlayView();
      else { userPaused = true; set("paused", 1); carplay_show(0); carplay_full(0); applyLayout(); show(); }
    }
    else if (what == 3) carplay_press();
    else if (what == 10) { int pr = dimbig_apply_preset(v); if (pr >= 0) { lastPreset = pr; set("cropPreset", pr); } }
    else if (what == 11) askMapView();
    else if (what == 12) { if (v) enterCarPlayView(); else leaveToCarHome(); }
    else if (what == 13) setAutoBoot(v);
    else if (what == 16 && v == 1) component_copy_start();
    else if (what == 17) ui111_set_user_enabled(v);          /* 111 independent cluster stream runtime toggle */
  }

  void askMapView()
  {
    u32 now = GetTickCount();
    if (mapReqState == 1) { set_text("mapViewMsg", (const u16 *)L"正在确认上一次指令，请稍候…"); return; }
    if (lastMapTryAt && now - lastMapTryAt < 5000u) { set_text("mapViewMsg", (const u16 *)L"操作间隔太短，请 5 秒后再点一次。"); return; }
    int rc = dim_try_set_map_view();
    lastMapTryAt = now ? now : 1;
    if (rc == 1) {
      mapReqState = 0;
      set("dimView", 2); lastDimView = 2;
      set_text("mapViewMsg", (const u16 *)L"仪表地图大框已开启（view=2），无需其他操作。");
    } else if (rc == 0) {
      mapReqState = 1; mapReqAt = now;
      set_text("mapViewMsg", (const u16 *)L"已发送开启指令，正在回读仪表设置确认…");
    } else {
      mapReqState = 0;
      set_text("mapViewMsg", (const u16 *)L"本车未开放程序写入，请用下方手动路径开启一次（永久记忆）。");
    }
  }

  void setAutoBoot(int on)
  {
    wchar_t p[320]; wsprintfW(p, L"%sboot.off", g_data);
    if (on) {
      if (ihu_file_exists(p)) DeleteFileW(p);
    } else if (!ihu_file_exists(p)) {
      DWORD put = 0;
      HANDLE h = CreateFileW(p, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL | 0x80000000u, 0);
      if (h != INVALID_HANDLE_VALUE) { WriteFile(h, "off", 3, &put, 0); FlushFileBuffers(h); CloseHandle(h); }
    }
    int en = !bootOffExists();
    lastAutoBoot = en; set("autoBoot", en);
    set_text("mapViewMsg", en ? (const u16 *)L"开机自启已开启：点火后自动拉起并直接进入全屏 CarPlay，仪表同步显示高德大图。"
                               : (const u16 *)L"开机自启已关闭：下次车辆启动不再自动拉起 CarPlay。");
    LOG("[view] autostart enabled=%d (data\\boot.off %s)", en, en ? "absent" : "present");
  }

  void start()
  {
    loaded = true;
    view->object()->installEventFilter(this);
    wchar_t off[320];
    wsprintfW(off, L"%sauto-carplay.off", g_data);
    autoCarAllowed = !ihu_file_exists(off);
    if (!autoCarAllowed) LOG("[view] automatic CarPlay is off: %S", off);
    set("autoCar", autoCarAllowed ? 1 : 0);
    userPaused = false;
    autoEnterPending = autoCarAllowed && !bootOffExists();
    autoEnterTries = 0; lastAutoFsAt = 0;
    set("autoPending", autoEnterPending ? 1 : 0);
    lastAutoBoot = !bootOffExists(); set("autoBoot", lastAutoBoot);
    lastDimView = dim_current_view(); set("dimView", lastDimView);
    lastDimMode = plane_big_mode(); set("dimMode", lastDimMode);
    lastPreset = plane_big_preset(); set("cropPreset", lastPreset);
    camPrev = carplay_interrupt_active(); set("camOn", camPrev);
    set("paused", 0);
    set("pgpSupported", request_pgv ? 1 : 0);
    set("pgLastReq", 0);
    set("pgReqCount", 0);
    set("lastKey", 0);
    set("winHides", 0);
    set("cidFps", 0);
    set("dimFps", 0);
    set("streamLive", (int)carplay_live);
    set("cidShowing", 0);
    set("dipoStatus", carplay_status_word(0));
    set("dipoOwner", carplay_status_word(1));
    set("dipoStream", carplay_status_word(2));
    set("dipoSess", carplay_status_word(3));
    set("dipoTaken", carplay_status_word(4));
    set("touchMapped", carplay_touch_mapped());
    set("cropY0", plane_crop_params(0));
    set("cropNavY0", plane_crop_params(1));
    set("cropH", plane_crop_params(2));
    set("dimDrawing", plane_is_drawing() ? 1 : 0);
    lastPicAt = GetTickCount(); lastPics = video_pictures;
    beat = startTimer(10, Qt::CoarseTimer);
    if (!sysui) {
      last.x = 10; last.y = 56; last.width = 748; last.height = 856; last.layoutState = 4;
      lastPlacedLs = 4;
      place(last);
      render(true);
      return;
    }
    applyLayout();
    watch();
    if (autoEnterPending && last.layoutState != 4) enterCarPlayView();
  }

  void applyLayout()
  {
    if (!sysui) return;
    SystemUI_LayoutInfo l = sysui->getWidgetAttribute();
    int ls = (int)l.layoutState;
    int cam = carplay_interrupt_active();
    int now = (ls == 2 || ls == 6) ? 1 : 2;
    if (described != now) { described = now; describe(sysui, now == 1); }
    /* If the user leaves our tile while a fullscreen request is still pending, cancel it too. */
    if (autoEnterPending && (ls == 2 || ls == 6) && !cam) {
      autoEnterPending = false; set("autoPending", 0);
    }
    if (lastPlacedLs == 4 && ls != 4 && !cam) {
      userPaused = true; autoEnterPending = false;
      set("paused", 1); set("autoPending", 0);
    }
    if (lastPlacedLs != 4 && ls == 4 && !cam) {
      userPaused = false; set("paused", 0);
      carplay_resize(); carplay_full(1); carplay_show(1);
      autoEnterPending = false; set("autoPending", 0);
    }
    if (l.x != last.x || l.y != last.y || l.width != last.width || l.height != last.height || l.secondaryY != last.secondaryY
        || l.layoutState != last.layoutState || ls != lastPlacedLs) {
      last = l; lastPlacedLs = ls; place(l);
    }
    render(ls == 3 || ls == 4 || ls == 5);
    show();
  }

  void place(const SystemUI_LayoutInfo &l)
  {
    int top = l.layoutState == 3 && l.secondaryY > l.y && l.secondaryY < l.y + l.height - 100 ? l.secondaryY : l.y;
    set("safeX", l.x); set("safeY", l.y); set("safeWidth", l.width); set("safeHeight", l.height); set("freeY", top); set("layoutState", (int)l.layoutState);
    show();
  }

  /* CID picture and CarPlay stream are decoupled in UE: `show` only decides what the centre screen displays.
   * Plane 2 (DIM map) belongs exclusively to the DIM worker thread and is never touched from here. */
  void show()
  {
    int cam = carplay_interrupt_active();
    int ls = (int)last.layoutState;
    int wantCid = (ls == 4 && !userPaused && !cam) ? 1 : 0;
    carplay_full(ls == 4 ? 1 : 0);
    carplay_show(wantCid);
    int cidOn = (wantCid && carplay_live == LIVE_YES && carplay_w > 0 && carplay_h > 0) ? 1 : 0;
    shown = cidOn ? carplay_w * 4096 + carplay_h : 0;
    if (cidOn) screen_place(carplay_x, carplay_y, carplay_w, carplay_h);
    else screen_place(0, 0, 0, 0);
    set("camOn", cam); set("cidShowing", cidOn);
    set("streamLive", wantCid ? (int)carplay_live : 0);
    lastLiveProp = wantCid ? (int)carplay_live : 0;
    set("live", lastLiveProp); set("pictureHeight", cidOn ? carplay_h : 0);
    view->quickWindow()->update();
  }

protected:
  void timerEvent(QTimerEvent *e) override
  {
    if (e->timerId() == beat) { onBeat(); return; }
    applyLayout();
    if (allowed && !frames && ++blank % 8 == 0) {
      view->quickWindow()->update();
    }
    if (--ticks <= 0 && timer) { killTimer(timer); timer = 0; LOG("[view] settled: state %u, %u frames drawn", last.layoutState, frames); }
  }

private:
  int lastKeyProp() { return lastKeyVal; }

  void enterCarPlayView()
  {
    userPaused = false; autoEnterPending = true; autoEnterTries = 0;
    set("paused", 0); set("autoCar", 1); set("autoPending", 1);
    if (sysui) {
      SystemUI_LayoutInfo cur = sysui->getWidgetAttribute();
      if (cur.layoutState != 4) {
        u32 now = GetTickCount();
        if (!lastFsReqAt || now - lastFsReqAt >= 1500u) {
          lastFsReqAt = now ? now : 1; lastAutoFsAt = lastFsReqAt; autoEnterTries++;
          sysui->requestFullScreenView();
        }
      } else if (!carplay_interrupt_active()) {
        carplay_resize(); carplay_full(1); carplay_show(1);
        autoEnterPending = false; set("autoPending", 0);
      }
    } else {
      last.layoutState = 4; lastPlacedLs = 4;
      carplay_resize(); carplay_full(1); carplay_show(1);
      autoEnterPending = false; set("autoPending", 0); place(last);
    }
    render(true); applyLayout(); show();
  }

  void leaveToCarHome()
  {
    userPaused = true; autoEnterPending = false;
    set("paused", 1); set("autoPending", 0);
    carplay_show(0); carplay_full(0);
    screen_place(0, 0, 0, 0); shown = 0;
    set("cidShowing", 0); set("live", 0); set("pictureHeight", 0); set("streamLive", 0);
    if (sysui && request_pgv) {
      pgCount++; request_pgv(sysui, true);
      set("pgpSupported", 1); set("pgLastReq", 1); set("pgReqCount", pgCount);
    } else set("pgpSupported", 0);
    render(true); show();
  }

  void onBeat()
  {
    int camNow = carplay_interrupt_active();
    if (camNow != camPrev) {
      camPrev = camNow;
      set("camOn", camNow);
      LOG("[view] UH-V24 car interruption %s: %s", camNow ? "reverse/call START" : "reverse/call END", camNow ? "yielding CID now, keeping DIM map" : "restoring CID fullscreen per state");
      applyLayout();
      show();
    }
    if (carplay_take_native_cancel()) {
      userPaused = true; autoEnterPending = false;
      set("paused", 1); set("autoPending", 0);
    }
    int wantShown = (!userPaused && !camNow && last.layoutState == 4 && carplay_live == LIVE_YES) ? carplay_w * 4096 + carplay_h : 0;
    int wantLiveProp = (last.layoutState == 4 && !userPaused && !camNow) ? (int)carplay_live : 0;
    if (shown != wantShown || lastLiveProp != wantLiveProp) show();
    int cy0Now = plane_crop_params(0), ny0Now = plane_crop_params(1);
    if (cy0Now != lastCropY0Prop) { lastCropY0Prop = cy0Now; set("cropY0", cy0Now); }
    if (ny0Now != lastCropNavY0Prop) { lastCropNavY0Prop = ny0Now; set("cropNavY0", ny0Now); }
    if (shown && allowed && !camNow && seen != video_pictures) { seen = video_pictures; view->quickWindow()->update(); }
    {
      wchar_t u0[192], u1[192], u2[192], u3[192];
      ui111_panel_text(0, u0, 192); set_text("a111StatusText", (const u16 *)u0);
      ui111_panel_text(1, u1, 192); set_text("a111Line1", (const u16 *)u1);
      ui111_panel_text(2, u2, 192); set_text("a111Line2", (const u16 *)u2);
      ui111_panel_text(3, u3, 192); set_text("a111Line3", (const u16 *)u3);
      set("a111Drawing", (plane_is_drawing() && ui111_dimplane_mode() == 1) ? 1 : 0);
    }
    if (beats++ % 20) return;

    u32 tick = GetTickCount();
    if (!lastPicAt || tick - lastPicAt >= 1000u) {
      cidFpsVal = lastPicAt ? (int)((video_pictures - lastPics) * 1000u / (tick - lastPicAt)) : 0;
      lastPics = video_pictures; lastPicAt = tick ? tick : 1;
    }
    if (beats % 200 == 0) {
      wchar_t off2[320]; wsprintfW(off2, L"%sauto-carplay.off", g_data);
      autoCarAllowed = !ihu_file_exists(off2);
    }
    if (autoEnterPending && !userPaused && !bootOffExists() && autoCarAllowed) {
      if (!camNow && last.layoutState != 4 && autoEnterTries < 15 && GetTickCount() - lastAutoFsAt >= 2000u) {
        lastAutoFsAt = GetTickCount(); autoEnterTries++;
        if (sysui) sysui->requestFullScreenView();
      }
      if (last.layoutState == 4) {
        autoEnterPending = false; set("autoPending", 0);
        carplay_resize(); carplay_full(1); carplay_show(1); show();
      } else if (autoEnterTries >= 15) {
        autoEnterPending = false; set("autoPending", 0);
      }
    }

    set("car", carplay_link); set("size", carplay_size);
    set("streamLive", (!userPaused && !camNow && last.layoutState == 4) ? (int)carplay_live : 0);
    int en = !bootOffExists();
    if (en != lastAutoBoot) { lastAutoBoot = en; set("autoBoot", en); }
    int cm = plane_big_mode();
    if (cm != lastDimMode) { lastDimMode = cm; set("dimMode", cm); }
    int pr = plane_big_preset();
    if (pr != lastPreset) { lastPreset = pr; set("cropPreset", pr); }
    int v = dim_current_view();
    if (v != lastDimView) { lastDimView = v; set("dimView", v); }
    if (mapReqState == 1 && GetTickCount() - mapReqAt >= 1000u) {
      mapReqState = 0;
      v = dim_current_view(); lastDimView = v; set("dimView", v);
      if (v == 2) set_text("mapViewMsg", (const u16 *)L"已开启成功：仪表已是地图模式（view=2），大框地图生效。");
      else set_text("mapViewMsg", (const u16 *)L"自动设置未生效：请手动到「设置 → 我的汽车 → 显示屏 → 驾驶员显示屏信息」选「导航」。");
      LOG("[view] UH-V24 map view readback after 1s: dimView=%d", v);
    }
    /* Read-only vehicle state numbers for the on-screen diagnostic panel (photo-friendly, never guesses). */
    set("cidFps", cidFpsVal);
    set("dimFps", plane_dim_fps());
    set("dipoStatus", carplay_status_word(0));
    set("dipoOwner", carplay_status_word(1));
    set("dipoStream", carplay_status_word(2));
    set("dipoSess", carplay_status_word(3));
    set("dipoTaken", carplay_status_word(4));
    set("touchMapped", carplay_touch_mapped());
    set("cropY0", plane_crop_params(0));
    set("cropNavY0", plane_crop_params(1));
    set("cropH", plane_crop_params(2));
    set("dimDrawing", plane_is_drawing() ? 1 : 0);
    set("componentRunning", component_copy_running());
    set_text("componentText", (const u16 *)component_copy_status());
    set("winHides", winHides);
  }

  void watch()
  {
    ticks = 24;
    if (!timer) timer = startTimer(250, Qt::CoarseTimer);
  }

  void render(bool on)
  {
    if (on == allowed || (on && !loaded)) return;
    allowed = on;
    LOG("[view] window %s", on ? "shown" : "hidden");
    if (!on) { winHides++; set("winHides", winHides); view->window()->hide(); return; }
    view->window()->show();
    view->window()->requestActivate();
  }

  QIVIBuiltInSystemUI *sysui;
  int timer, ticks;
  bool changing, allowed, loaded;
  unsigned frames, blank;
  int beat;
  int described;
  unsigned beats, seen;
  int shown;
  bool userPaused;
  int camPrev, mapReqState, lastDimView, lastDimMode, lastPreset, lastAutoBoot;
  int lastLiveProp = -99, lastCropY0Prop = -1, lastCropNavY0Prop = -1;
  u32 startTick, lastMapTryAt, mapReqAt;
  bool autoEnterPending;
  int autoEnterTries;
  u32 lastAutoFsAt;
  SystemUI_LayoutInfo last;
  u32 lastFsReqAt, lastPicAt, lastPics;
  int cidFpsVal, pgCount, winHides;
  int lastKeyVal;
  bool autoCarAllowed;
  int lastPlacedLs;

};

static void shell_static_metacall(QObject *o, QMetaObject::Call c, int id, void **a)
{
  ViewShell *s = static_cast<ViewShell *>(o);
  if (c != QMetaObject::InvokeMetaMethod) return;
  if (id == 0) s->onWill();
  else if (id == 1) s->onDid();
  else if (id == 2) s->onFrame();
  else if (id == 3) s->onFull();
  else if (id == 4) s->onCommand(a);
  else if (id == 5) screen_draw();                     /* on Qt's drawing thread: touches nothing of the object */
}

static bool link_signal(QObject *sender, const char *signal, QObject *receiver, const char *slot, const char *what, Qt::ConnectionType how = Qt::AutoConnection)
{
  /* "2" and "1" are what Qt's SIGNAL() and SLOT() macros put in front */
  QMetaObject::Connection c = QObject::connect(sender, signal, receiver, slot, how);
  LOG("[view] connect %s: %s", what, c.d_ptr ? "ok" : "FAILED");
  return c.d_ptr != 0;
}

/* ---- IVIExtension.dll, loaded while running ------------------------------------------ */

struct LateImport { void **slot; const char *name; };
extern "C" LateImport late_IVIExtension[];                /* made by ihu/toolchain.py from qt.imports */

static bool load_ivi()
{
  HANDLE m = LoadLibraryW(L"IVIExtension.dll");
  if (!m) { LOG("[view] IVIExtension.dll cannot be loaded, error %u", GetLastError()); return false; }
  for (LateImport *f = late_IVIExtension; f->slot; f++) {
    wchar_t w[200];
    int i = 0;
    for (; f->name[i] && i < 199; i++) w[i] = (wchar_t)f->name[i];
    w[i] = 0;
    *f->slot = GetProcAddressW(m, w);
    if (!*f->slot) { LOG("[view] IVIExtension.dll has no %s", f->name); return false; }
  }
  register_app = (register_fn)GetProcAddressW(m, L"?registerAppDescriptions@QIVIBuiltInSystemUI@@QAAXVQString@@00W4SliderType@1@III_N@Z");
  if (!register_app) LOG("[view] IVIExtension.dll cannot register a name for the tile");
  request_pgv = (pgv_fn)GetProcAddressW(m, L"?requestPageGroupView@QIVIBuiltInSystemUI@@QAAX_N@Z");
  LOG("[view] IVIExtension requestPageGroupView %s (optional, exact name)", request_pgv ? "resolved" : "not exported; will keep visible panel");
  wsprintfW(tile_picture, L"%sapp\\tile_icon.png", g_base);
  LOG("[view] IVIExtension.dll loaded");
  return true;
}

/* ---- setting it up ------------------------------------------------------------------- */

ViewShell *shell_start(QQuickView *view)
{
  QIVIBuiltInSystemUI *sysui = load_ivi() ? new (ihu_alloc(1024)) QIVIBuiltInSystemUI() : 0;
  shell_meta.d.superdata = qobject_meta_import;
  ViewShell *shell = new (ihu_alloc(sizeof(ViewShell) + 64)) ViewShell(view, sysui);
  link_signal(view->object(), "2frameSwapped()", shell, "1onFrame()", "frameSwapped");
  if (screen_start()) link_signal(view->object(), "2afterRendering()", shell, "1onDraw()", "afterRendering", Qt::DirectConnection);
  if (sysui) {
    link_signal(sysui->object(), "2notifyWillSetWidgetState()", shell, "1onWill()", "notifyWillSetWidgetState");
    link_signal(sysui->object(), "2notifyDidSetWidgetState()", shell, "1onDid()", "notifyDidSetWidgetState");
    SystemUI_StartUpInfo st = sysui->requestGetStartUpInformation();
    LOG("[view] start-up info: resume=%u category=%u audio=%u", st.isResume, st.appCategory, st.audioPriority);
    sysui->requestSwitchImageOperationOnTile(true);
  }
  return shell;
}

void shell_qml_loaded(ViewShell *shell)
{
  QObject *root = reinterpret_cast<QObject *>(shell->view->rootObject());
  if (root) {
    link_signal(root, "2fullScreenAsked()", shell, "1onFull()", "fullScreenAsked");
    link_signal(root, "2command(int,int)", shell, "1onCommand()", "command");
  }
  else LOG("[view] the QML did not load");
  shell->start();
}
