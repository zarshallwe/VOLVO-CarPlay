/* alt111_stub.c - freestanding ARM injection stub linked into a position-independent blob.
 * Injected into DiPO.exe process and hooked into DipoClient.dll. Never owns TCP sockets for 111,
 * never touches DiPO's 110 video context (session+0x14b4); only derives 111 keys via factory KDF and
 * returns {type:111, dataPort:cfg.listen_port} so iPhone streams 111 directly to Lysview.
 *
 * No libc / CRT imports; provide tiny mem* routines just in case clang lowers struct/array ops to them. */
#include "alt111_ipc.h"

typedef unsigned int size_t_u;

void *memcpy(void *dst, const void *src, size_t_u n) {
  unsigned char *d = (unsigned char *)dst;
  const unsigned char *s = (const unsigned char *)src;
  size_t_u i;
  for (i = 0; i < n; i++) d[i] = s[i];
  return dst;
}
void *memmove(void *dst, const void *src, size_t_u n) {
  unsigned char *d = (unsigned char *)dst;
  const unsigned char *s = (const unsigned char *)src;
  size_t_u i;
  if (d < s) {
    for (i = 0; i < n; i++) d[i] = s[i];
  } else {
    for (i = n; i > 0; i--) d[i - 1] = s[i - 1];
  }
  return dst;
}
void *memset(void *dst, int c, size_t_u n) {
  unsigned char *d = (unsigned char *)dst;
  size_t_u i;
  for (i = 0; i < n; i++) d[i] = (unsigned char)c;
  return dst;
}

Alt111Cfg g_cfg;
uint32_t g_target_110;
uint32_t g_target_loop;
uint32_t g_target_unsup;

static uint32_t g_busy;

/* ---- typed function pointer helpers ---- */
typedef uint32_t (*fn0_t)(void);
typedef uint32_t (*fn1_t)(uint32_t);
typedef uint32_t (*fn2_t)(uint32_t, uint32_t);
typedef uint32_t (*fn3_t)(uint32_t, uint32_t, uint32_t);
typedef uint32_t (*fn4_t)(uint32_t, uint32_t, uint32_t, uint32_t);
typedef uint64_t (*fn3_u64_t)(uint32_t, uint32_t, uint32_t);
typedef uint32_t (*fn6_t)(uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
typedef uint32_t (*fn7_t)(uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
typedef uint32_t (*select_fn_t)(uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);

static uint32_t cb_base(void) { return g_cfg.client_base; }

static uint32_t cfstr_new(const char *s) {
  return ((fn3_t)(cb_base() + ALT111_RVA_CF_STR_NEW))(0u, (uint32_t)s, 0x08000100u);
}
static void cf_release(uint32_t r) {
  if (r) ((fn1_t)(cb_base() + ALT111_RVA_CF_RELEASE))(r);
}
static uint32_t dict_new(void) {
  uint32_t b = cb_base();
  return ((fn4_t)(b + ALT111_RVA_CF_DICT_NEW))(0u, 0u, b + ALT111_RVA_CF_DICT_KCB, b + ALT111_RVA_CF_DICT_VCB);
}
static uint32_t arr_new(void) {
  uint32_t b = cb_base();
  return ((fn3_t)(b + ALT111_RVA_CF_ARR_NEW))(0u, 0u, b + ALT111_RVA_CF_ARR_CB);
}
static void dict_set(uint32_t d, const char *key, uint32_t val) {
  uint32_t k = cfstr_new(key);
  if (k) {
    ((fn3_t)(cb_base() + ALT111_RVA_CF_DICT_SET))(d, k, val);
    cf_release(k);
  }
}
static void dict_set_str(uint32_t d, const char *key, const char *val) {
  uint32_t v = cfstr_new(val);
  if (v) {
    dict_set(d, key, v);
    cf_release(v);
  }
}
static void dict_set_u32(uint32_t d, const char *key, uint32_t val) {
  uint32_t k = cfstr_new(key);
  uint32_t hi = ((int32_t)val < 0) ? 0xffffffffu : 0u;
  if (k) {
    ((fn4_t)(cb_base() + ALT111_RVA_DICT_SET_I64))(d, k, val, hi);
    cf_release(k);
  }
}
static void dict_set_bool(uint32_t d, const char *key, int is_true) {
  uint32_t b = cb_base();
  uint32_t kcf = *(volatile uint32_t *)(b + (is_true ? 0xa1630u : 0xa1634u));
  dict_set(d, key, kcf);
}
static uint32_t dict_get_array(uint32_t d, const char *key) {
  uint32_t b = cb_base();
  uint32_t tid = ((fn0_t)(b + ALT111_RVA_CF_ARR_TYPEID))();
  uint32_t k = cfstr_new(key);
  uint32_t r = 0;
  if (k) {
    r = ((fn4_t)(b + ALT111_RVA_DICT_GET_TYPED))(d, k, tid, 0u);
    cf_release(k);
  }
  return r;
}

static uint32_t build_area_dict(uint32_t x, uint32_t y, uint32_t w, uint32_t h) {
  uint32_t a = dict_new();
  if (!a) return 0;
  dict_set_u32(a, "widthPixels", w);
  dict_set_u32(a, "heightPixels", h);
  dict_set_u32(a, "originXPixels", x);
  dict_set_u32(a, "originYPixels", y);
  return a;
}

/* Build d111 matching SensusCarPlay session.h on-car verified structure (lines 210-233),
 * with features=0 / primaryInputDevice=0 because 111 is display-only (never controlled). */
static uint32_t build_display_111(void) {
  uint32_t b = cb_base();
  uint32_t d = dict_new();
  uint32_t v = 0, safe = 0, vas = 0, adj = 0;
  if (!d) return 0;
  dict_set_str(d, "uuid", g_cfg.uuid_str[0] ? g_cfg.uuid_str : "b7e6c5a0-2222-4000-8000-000000000002");
  dict_set_u32(d, "type", 111u);
  dict_set_u32(d, "maxFPS", 30u);
  dict_set_u32(d, "widthPixels", 640u);
  dict_set_u32(d, "heightPixels", 480u);
  dict_set_u32(d, "widthPhysical", 110u);
  dict_set_u32(d, "heightPhysical", 83u);
  dict_set_u32(d, "features", 0u);
  dict_set_u32(d, "primaryInputDevice", 0u);
  dict_set_bool(d, "cornerMasks", 0);
  adj = arr_new();
  if (adj) { dict_set(d, "adjacentViewAreas", adj); cf_release(adj); }
  dict_set_u32(d, "uiAppearanceMode", 0u);
  dict_set_u32(d, "uiAppearanceSetting", 0u);
  dict_set_u32(d, "mapAppearanceMode", 0u);
  dict_set_u32(d, "mapAppearanceSetting", 0u);

  v = build_area_dict(0u, 0u, 640u, 480u);
  safe = build_area_dict(88u, 42u, 464u, 370u);
  if (safe) {
    dict_set_bool(safe, "drawUIOutsideSafeArea", 0);
    if (v) dict_set(v, "safeArea", safe);
    cf_release(safe);
  }
  if (v) {
    dict_set_bool(v, "viewAreaTransitionControl", 0);
    dict_set_bool(v, "viewAreaSupportsFocusTransfer", 0);
    vas = ((fn3_t)(b + ALT111_RVA_CF_ARR_NEW))(0u, 0u, b + ALT111_RVA_CF_ARR_CB);
    if (vas) {
      ((fn2_t)(b + ALT111_RVA_CF_ARR_APPEND))(vas, v);
      dict_set(d, "viewAreas", vas);
      cf_release(vas);
    }
    cf_release(v);
  }
  dict_set_u32(d, "initialViewArea", 0u);
  dict_set_str(d, "initialURL", (g_cfg.use_custom_url && g_cfg.url_buf[0]) ? g_cfg.url_buf : g_cfg.default_url);
  return d;
}

/* Hook 1 C body: executes original CFArrayAppendValue(displays, d110) then appends d111. */
void hook_info_c(uint32_t displays, uint32_t d110) {
  uint32_t b = cb_base();
  ((fn2_t)(b + ALT111_RVA_CF_ARR_APPEND))(displays, d110);   /* original instruction's exact action */
  g_cfg.hook_info_hits = g_cfg.hook_info_hits + 1u;
  if (g_cfg.enable_111 && g_cfg.magic == ALT111_CFG_MAGIC) {
    uint32_t d111 = build_display_111();
    if (d111) {
      ((fn2_t)(b + ALT111_RVA_CF_ARR_APPEND))(displays, d111);
      cf_release(d111);
      g_cfg.info_added_111 = g_cfg.info_added_111 + 1u;
    }
  }
}

static int arr_contains_str(uint32_t arr, uint32_t target_str, uint32_t str_tid) {
  uint32_t b = cb_base();
  uint32_t i, n;
  if (!arr) return 0;
  n = ((fn1_t)(b + ALT111_RVA_CF_ARR_COUNT))(arr);
  for (i = 0; i < n; i++) {
    uint32_t item = ((fn2_t)(b + ALT111_RVA_CF_ARR_AT))(arr, i);
    if (item && ((fn1_t)(b + ALT111_RVA_CF_GET_TYPEID))(item) == str_tid) {
      if (((fn2_t)(b + ALT111_RVA_CF_EQUAL))(item, target_str)) return 1;
    }
  }
  return 0;
}

static uint32_t merge_one_feature(uint32_t out, const char *feat) {
  uint32_t b = cb_base();
  uint32_t s = cfstr_new(feat);
  uint32_t added = 0;
  if (!s) return 0;
  {
    uint32_t tid = ((fn1_t)(b + ALT111_RVA_CF_GET_TYPEID))(s);
    if (!arr_contains_str(out, s, tid)) {
      ((fn2_t)(b + ALT111_RVA_CF_ARR_APPEND))(out, s);
      added = 1u;
    }
  }
  cf_release(s);
  return added;
}

static uint32_t merge_enabled_features(uint32_t reqDict, uint32_t respDict) {
  uint32_t b = cb_base();
  uint32_t src = dict_get_array(respDict, "enabledFeatures");
  uint32_t out, i, n, added = 0;
  if (!src) src = dict_get_array(reqDict, "features");
  out = arr_new();
  if (!out) return 0;
  if (src) {
    n = ((fn1_t)(b + ALT111_RVA_CF_ARR_COUNT))(src);
    for (i = 0; i < n; i++) {
      uint32_t item = ((fn2_t)(b + ALT111_RVA_CF_ARR_AT))(src, i);
      if (item) ((fn2_t)(b + ALT111_RVA_CF_ARR_APPEND))(out, item);
    }
  }
  added += merge_one_feature(out, "viewAreas");
  added += merge_one_feature(out, "altScreen");
  dict_set(respDict, "enabledFeatures", out);
  cf_release(out);
  return added;
}

/* Hook 2: BL replacement at 0x15d88 -> args r0=session, r1=reqDict, r2=respDict, returns rc in r0. */
uint32_t stub_sess_setup_c(uint32_t session, uint32_t reqDict, uint32_t respDict) {
  uint32_t b = cb_base();
  uint32_t rc = ((fn3_t)(b + ALT111_RVA_ORIG_SESS_SETUP))(session, reqDict, respDict);
  g_cfg.hook_sess_hits = g_cfg.hook_sess_hits + 1u;
  g_cfg.sess_last_rc = (int32_t)rc;
  if (rc == 0u && session != 0u) {
    if (g_cfg.session != session) g_cfg.session_gen = g_cfg.session_gen + 1u;
    g_cfg.session = session;
  }
  if (rc == 0u && g_cfg.enable_111 && g_cfg.magic == ALT111_CFG_MAGIC) {
    g_cfg.features_added = merge_enabled_features(reqDict, respDict);
  }
  return rc;
}

/* Hook 3 C body for r4 == 111 only (called from stub_stream asm shim). Never touches [sp,#0x24]. */
void hook_stream_c(uint32_t session, uint32_t reqStream, uint32_t respDict) {
  uint32_t b = cb_base();
  uint32_t lo, hi, rc, arc, i;
  uint64_t conn;
  uint32_t k;
  uint32_t keybuf[8];
  uint32_t ivbuf[4];
  int is_chacha;

  g_cfg.stream_seen = g_cfg.stream_seen + 1u;
  if (!g_cfg.enable_111 || g_cfg.magic != ALT111_CFG_MAGIC || !session || !reqStream || !respDict || !g_cfg.listen_port) {
    g_cfg.stream_last_rc = -1000;
    return;
  }

  k = cfstr_new("streamConnectionID");
  conn = 0;
  if (k) {
    conn = ((fn3_u64_t)(b + ALT111_RVA_DICT_GET_I64))(reqStream, k, 0u);
    cf_release(k);
  }
  lo = (uint32_t)conn;
  hi = (uint32_t)(conn >> 32);
  if ((lo | hi) == 0u) {   /* factory 0x131f0 rejects streamConnectionID == 0 too */
    g_cfg.stream_last_rc = -1001;
    return;
  }

  for (i = 0; i < 8; i++) keybuf[i] = 0;
  for (i = 0; i < 4; i++) ivbuf[i] = 0;
  is_chacha = (*(volatile uint32_t *)(session + ALT111_SESS_OFF_CHACHA_KEY)) != 0u ? 1 : 0;

  if (is_chacha) {
    rc = ((fn7_t)(b + ALT111_RVA_KDF_CHACHA))(session, lo, hi, 0u, 0u, 0x20u, (uint32_t)keybuf);
    if (rc != 0u) {
      for (i = 0; i < 8; i++) keybuf[i] = 0;
      g_cfg.stream_last_rc = (int32_t)rc;
      return;
    }
    for (i = 0; i < 8; i++) g_cfg.key[i] = keybuf[i];
    for (i = 0; i < 4; i++) g_cfg.iv[i] = 0u;
    g_cfg.enc_mode = 1u;
  } else {
    ((fn6_t)(b + ALT111_RVA_KDF_AES))(session + ALT111_SESS_OFF_AES_MASTER, 0x10u, lo, hi, (uint32_t)keybuf, (uint32_t)ivbuf);
    for (i = 0; i < 4; i++) g_cfg.key[i] = keybuf[i];
    for (i = 4; i < 8; i++) g_cfg.key[i] = 0u;
    for (i = 0; i < 4; i++) g_cfg.iv[i] = ivbuf[i];
    g_cfg.enc_mode = 2u;
  }
  for (i = 0; i < 8; i++) keybuf[i] = 0;
  for (i = 0; i < 4; i++) ivbuf[i] = 0;

  {
    uint32_t sd = dict_new();
    if (!sd) {
      g_cfg.stream_last_rc = -1002;
      return;
    }
    dict_set_u32(sd, "type", 111u);
    dict_set_u32(sd, "dataPort", g_cfg.listen_port);
    arc = ((fn2_t)(b + ALT111_RVA_APPEND_STREAM))(respDict, sd);
    cf_release(sd);   /* 0xbef0 retained sd inside respDict["streams"] */
    g_cfg.stream_last_rc = (int32_t)arc;
    if (arc == 0u) {
      g_cfg.stream_ok = g_cfg.stream_ok + 1u;
      __asm__ volatile("" ::: "memory");
      g_cfg.stream_gen = g_cfg.stream_gen + 1u;   /* publish key/iv/mode only after stream appended */
    }
  }
}

/* Hook 4 C body: BL replacements for factory session_close (0xa28c). Clears g_cfg.session on close. */
uint32_t stub_sess_close_c(uint32_t session) {
  uint32_t b = cb_base();
  uint32_t rc = ((fn1_t)(b + ALT111_RVA_SESS_CLOSE_FN))(session);
  if (g_cfg.session == session) {
    g_cfg.session = 0u;
    g_cfg.session_gen = g_cfg.session_gen + 1u;
  }
  return rc;
}

/* ---- command mailbox via select() IAT hook ---- */
static int try_lock_busy(void) {
  uint32_t old;
  uint32_t one = 1u;
  uint32_t *p = &g_busy;
  __asm__ volatile("swp %0, %1, [%2]" : "=&r"(old) : "r"(one), "r"(p) : "memory");
  return old == 0u;
}
static void unlock_busy(void) {
  uint32_t old;
  uint32_t zero = 0u;
  uint32_t *p = &g_busy;
  __asm__ volatile("swp %0, %1, [%2]" : "=&r"(old) : "r"(zero), "r"(p) : "memory");
}

static void process_mailbox_once(void) {
  uint32_t b, seq, cmd, sess, cd, pr;
  int rc;
  if (!try_lock_busy()) return;   /* another network thread is handling it; never block select() */
  b = cb_base();
  seq = g_cfg.want_seq;
  cmd = g_cfg.want_cmd;
  sess = g_cfg.session;
  if (seq != g_cfg.done_seq) {
    rc = -2;
    if (sess != 0u && cmd >= ALT111_CMD_SHOW_UI && cmd <= ALT111_CMD_KEYFRAME &&
        (*(volatile uint8_t *)(sess + ALT111_SESS_OFF_CMD_LIVE)) != 0u) {
      cd = dict_new();
      pr = dict_new();
      if (cd && pr) {
        dict_set_str(pr, "uuid", g_cfg.uuid_str);
        if (cmd == ALT111_CMD_SHOW_UI) {
          dict_set_str(pr, "url", (g_cfg.use_custom_url && g_cfg.url_buf[0]) ? g_cfg.url_buf : g_cfg.default_url);
          dict_set_str(cd, "type", "showUI");
        } else if (cmd == ALT111_CMD_STOP_UI) {
          dict_set_str(cd, "type", "stopUI");
        } else {
          dict_set_str(cd, "type", "forceKeyFrame");
        }
        dict_set(cd, "params", pr);
        cf_release(pr);
        pr = 0u;
        rc = (int)((fn4_t)(b + ALT111_RVA_SEND_CMD))(sess, cd, 0u, 0u);
        cf_release(cd);
        cd = 0u;
        g_cfg.cmd_sent_count = g_cfg.cmd_sent_count + 1u;
      } else {
        if (pr) cf_release(pr);
        if (cd) cf_release(cd);
        rc = -3;
      }
    } else {
      g_cfg.cmd_dropped_count = g_cfg.cmd_dropped_count + 1u;
    }
    g_cfg.cmd_rc = (int32_t)rc;
    g_cfg.done_seq = seq;   /* published last inside critical section */
  }
  unlock_busy();
}

uint32_t stub_select_c(uint32_t nfds, uint32_t r, uint32_t w, uint32_t e, uint32_t tv) {
  g_cfg.stub_heartbeat = g_cfg.stub_heartbeat + 1u;
  if (g_cfg.want_seq != g_cfg.done_seq) process_mailbox_once();
  return ((select_fn_t)g_cfg.orig_select)(nfds, r, w, e, tv);
}

/* ARM entry shims for non-standard register locations.
 * Both stubs must be placed in ARM mode at 4-byte aligned addresses (all blob symbols 4-aligned). */
__asm__(
  ".text\n"
  ".syntax unified\n"
  ".arm\n"
  ".balign 4\n"
  ".global stub_info\n"
  "stub_info:\n"
  "  stmfd sp!, {r4, r5, r6, lr}\n"   /* 16B keeps sp 8-byte aligned */
  "  mov r0, r4\n"                    /* arg0 = displays (r4) */
  "  mov r1, r5\n"                    /* arg1 = d110 (r5) */
  "  bl hook_info_c\n"                /* C does original append + 111 append; never releases d110 */
  "  ldmfd sp!, {r4, r5, r6, pc}\n"   /* restore r4/r5 and jump to original lr (client_base+0x2034) */
  "\n"
  ".balign 4\n"
  ".global stub_stream\n"
  "stub_stream:\n"
  "  bne .Lst_not_110\n"              /* FIRST instruction consumes Z flag from `cmp r4, #0x6e` (110): */
  "  ldr ip, .Lst_t110\n"             /* r4 == 110 (Z=1, fall through): */
  "  ldr ip, [ip]\n"
  "  bx ip\n"                         /*   jump to client_base + 0x15f28 (factory 110 path), lr untouched */
  ".Lst_not_110:\n"
  "  cmp r4, #0x6f\n"                 /* 0x6f = 111 */
  "  bne .Lst_unsup\n"
  "  stmfd sp!, {r4, r5, r6, lr}\n"   /* save caller scratch regs we restore + lr; 16B keeps sp 8-aligned */
  "  mov r0, r7\n"                    /* session (r7 callee-saved) */
  "  mov r1, r5\n"                    /* reqStream dict (r5 callee-saved) */
  "  mov r2, sl\n"                    /* respDict (sl=r10 callee-saved, preserved by C) */
  "  bl hook_stream_c\n"              /* derives 111 key, appends {type:111,dataPort}; never writes [sp,#0x24] */
  "  ldmfd sp!, {r4, r5, r6, lr}\n"   /* restore sp, r4/r5/r6 and outer lr exactly */
  "  ldr ip, .Lst_tloop\n"
  "  ldr ip, [ip]\n"
  "  bx ip\n"                         /* jump to client_base + 0x15fcc (loop step), NEVER error exit 0x16230 */
  ".Lst_unsup:\n"
  "  ldr ip, .Lst_tunsup\n"           /* non-110 non-111 -> factory log path 0x15f8c with r4=type, r8 intact */
  "  ldr ip, [ip]\n"
  "  bx ip\n"
  ".balign 4\n"
  ".Lst_t110:\n"
  "  .word g_target_110\n"
  ".Lst_tloop:\n"
  "  .word g_target_loop\n"
  ".Lst_tunsup:\n"
  "  .word g_target_unsup\n"
);
