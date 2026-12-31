/* alt111_host.c - see alt111_host.h. Pure C, all OS / socket / decoder access via injected ops. */
#include "alt111_host.h"
#include <string.h>

typedef char alt111_cfg_size_check[(sizeof(Alt111Cfg) == 540) ? 1 : -1];

#define RX_CHUNK_BYTES (32u * 1024u)
#define HB_STALE_MS 2500u
#define CMD_TIMEOUT_MS 1500u
#define INJECT_RADIUS (24u * 1024u * 1024u)
#define INJECT_STEP 0x10000u
#define CMD_Q_CAP 24u

typedef struct { uint32_t rva, orig, stub_off, is_bl; } HookSite;
static const HookSite HOOKS[6] = {
  { ALT111_RVA_HOOK_INFO,   ALT111_ORIG_WORD_INFO,   ALT111_OFF_STUB_INFO,        1u },
  { ALT111_RVA_HOOK_SESS,   ALT111_ORIG_WORD_SESS,   ALT111_OFF_STUB_SESS,        1u },
  { ALT111_RVA_HOOK_STREAM, ALT111_ORIG_WORD_STREAM, ALT111_OFF_STUB_STREAM,      0u },
  { ALT111_RVA_CLOSE_SITE1, ALT111_ORIG_WORD_CLOSE1, ALT111_OFF_STUB_SESS_CLOSE,  1u },
  { ALT111_RVA_CLOSE_SITE2, ALT111_ORIG_WORD_CLOSE2, ALT111_OFF_STUB_SESS_CLOSE,  1u },
  { ALT111_RVA_CLOSE_SITE3, ALT111_ORIG_WORD_CLOSE3, ALT111_OFF_STUB_SESS_CLOSE,  1u },
};

static uint32_t branch_word(uint32_t is_bl, uint32_t site_va, uint32_t target_va)
{
  int32_t disp = (int32_t)(target_va - (site_va + 8u));
  return (is_bl ? 0xEB000000u : 0xEA000000u) | (((uint32_t)disp >> 2) & 0x00FFFFFFu);
}

static uint32_t branch_target(uint32_t w, uint32_t site_va)
{
  uint32_t imm = w & 0x00FFFFFFu;
  int32_t simm = (imm & 0x00800000u) ? (int32_t)(imm | 0xFF000000u) : (int32_t)imm;
  return (uint32_t)((int32_t)(site_va + 8u) + simm * 4);
}

static int branch_ok(uint32_t site_va, uint32_t target_va)
{
  int32_t diff = (int32_t)(target_va - (site_va + 8u));
  if (diff < -0x01FF0000 || diff > 0x01FF0000) return 0;
  return (diff & 3) == 0;
}

static int encodable_base(uint32_t client_base, uint32_t remote_base)
{
  for (int i = 0; i < 6; i++) {
    if (!branch_ok(client_base + HOOKS[i].rva, remote_base + HOOKS[i].stub_off)) return 0;
  }
  return 1;
}

static uint32_t gcfg_off(uint32_t field_off) { return ALT111_OFF_G_CFG + field_off; }

static int r_u32(Alt111Host *h, uint32_t addr, uint32_t *val)
{
  return h->ops.read_remote(h->ops.ctx, h->hp, addr, val, 4u) ? 1 : 0;
}

static int w_u32_v(Alt111Host *h, uint32_t addr, uint32_t val)
{
  if (!h->ops.write_remote(h->ops.ctx, h->hp, addr, &val, 4u)) return 0;
  uint32_t got = 0;
  if (!r_u32(h, addr, &got) || got != val) return 0;
  return 1;
}

static void close_tcp_client(Alt111Host *h)
{
  if (h->cfd > 0 && h->ops.tcp_close) h->ops.tcp_close(h->ops.ctx, h->cfd);
  h->cfd = -1;
}

static void close_tcp_all(Alt111Host *h)
{
  close_tcp_client(h);
  if (h->lfd > 0 && h->ops.tcp_close) h->ops.tcp_close(h->ops.ctx, h->lfd);
  h->lfd = -1;
  h->listen_port = 0;
}

static int ensure_listener(Alt111Host *h)
{
  if (h->lfd > 0 && h->listen_port != 0) return 1;
  close_tcp_all(h);
  uint32_t port = 0;
  int fd = h->ops.tcp_listen(h->ops.ctx, &port);
  if (fd <= 0 || port == 0) {
    if (fd > 0 && h->ops.tcp_close) h->ops.tcp_close(h->ops.ctx, fd);
    h->lfd = -1; h->listen_port = 0;
    return 0;
  }
  h->lfd = fd; h->listen_port = port;
  return 1;
}

static void q_clear(Alt111Host *h) { h->q_head = 0; h->q_count = 0; }

static void q_push(Alt111Host *h, uint32_t cmd)
{
  for (uint32_t i = 0; i < h->q_count; i++) {
    if (h->cmd_q[(h->q_head + i) % CMD_Q_CAP] == cmd) return;   /* dedup pending identical commands */
  }
  if (h->q_count >= CMD_Q_CAP) return;
  h->cmd_q[(h->q_head + h->q_count) % CMD_Q_CAP] = cmd;
  h->q_count++;
  h->cmd_local_sent++;
}

static uint32_t q_pop(Alt111Host *h)
{
  if (!h->q_count) return ALT111_CMD_NONE;
  uint32_t c = h->cmd_q[h->q_head];
  h->q_head = (h->q_head + 1u) % CMD_Q_CAP;
  h->q_count--;
  return c;
}

static void dec_open_or_flush(Alt111Host *h, int w, int hgt)
{
  h->ops.dec_start(h->ops.ctx, w, hgt);
  h->decoder_running = 1;
  h->decoder_w = w;
  h->decoder_h = hgt;
  h->last_pics = h->ops.dec_pictures(h->ops.ctx);
  h->last_dec_restart_ms = h->now_cache;
  h->need_idr = 1;
  h->consec_drop = 0;
}

static void cb_config(void *ud, const uint8_t *cfg, uint32_t cfg_n, int w, int hgt)
{
  Alt111Host *h = (Alt111Host *)ud;
  (void)cfg; (void)cfg_n;
  h->cfg_dirty = 1;
  if (w > 0 && hgt > 0 && h->decoder_running && (w != h->decoder_w || hgt != h->decoder_h)) {
    if (w <= 1920 && hgt <= 1080) dec_open_or_flush(h, w, hgt);
  }
}

static void cb_frame(void *ud, const uint8_t *ab, uint32_t n, int keyframe, int has_idr, uint64_t ts)
{
  Alt111Host *h = (Alt111Host *)ud;
  (void)keyframe;
  if (!h->decoder_running || !ab || !n) return;
  uint32_t ts_ms = ((uint32_t)ts) / 90u;          /* CarPlay 90 kHz -> ms for video_push (32-bit div: inline UDIV, no __rt_udiv64) */
  if (h->need_idr) {
    if (!has_idr) { h->frames_dropped++; return; } /* never feed P-frames before first clean IDR */
    if (h->parser.cfg_n > 0 && h->parser.cfg_n <= 1024u) {
      /* video.c holds the config packet and prepends it to this IDR inside decoder thread */
      h->ops.dec_push(h->ops.ctx, h->parser.cfg_ab, h->parser.cfg_n, ts_ms, 1);
    }
    if (h->ops.dec_push(h->ops.ctx, ab, n, ts_ms, 0)) {
      h->need_idr = 0; h->cfg_dirty = 0; h->consec_drop = 0; h->frames_pushed++;
    } else {
      h->frames_dropped++; h->consec_drop++;
    }
    return;
  }
  if (h->cfg_dirty) {
    if (h->parser.cfg_n > 0 && h->parser.cfg_n <= 1024u)
      h->ops.dec_push(h->ops.ctx, h->parser.cfg_ab, h->parser.cfg_n, ts_ms, 1);
    h->cfg_dirty = 0;
  }
  if (h->ops.dec_push(h->ops.ctx, ab, n, ts_ms, 0)) { h->frames_pushed++; h->consec_drop = 0; }
  else {
    h->frames_dropped++;
    if (++h->consec_drop >= 12u) {                 /* sustained queue backlog: resync on next fresh keyframe */
      h->need_idr = 1; h->consec_drop = 0;
      if (h->policy.mode == A111_MODE_PUSH) q_push(h, ALT111_CMD_KEYFRAME);
    }
  }
}

static void rollback_install(Alt111Host *h, uint32_t base_va, uint32_t orig_iat, uint32_t done_mask)
{
  uint32_t en_off = gcfg_off((uint32_t)offsetof(Alt111Cfg, enable_111));
  uint32_t zero = 0;
  if (h->ops.write_remote(h->ops.ctx, h->hp, base_va + en_off, &zero, 4u)) {
    /* best effort disable */
  }
  uint32_t bad = 0;
  if (done_mask & (1u << 6)) {
    if (!w_u32_v(h, h->client_base + ALT111_RVA_SELECT_IAT, orig_iat)) bad++;
    h->ops.flush_remote(h->ops.ctx, h->hp, (h->client_base + ALT111_RVA_SELECT_IAT) & ~63u, 64u);
  }
  for (int i = 5; i >= 0; i--) {
    if (!(done_mask & (1u << i))) continue;
    uint32_t site = h->client_base + HOOKS[i].rva;
    if (!w_u32_v(h, site, HOOKS[i].orig)) bad++;
    h->ops.flush_remote(h->ops.ctx, h->hp, site & ~63u, 64u);
  }
  if (bad) h->rollback_fails += bad;
  else h->ops.free_remote(h->ops.ctx, h->hp, base_va);   /* only free when nothing points at it anymore */
}

static void finish_injected(Alt111Host *h, uint32_t remote_base, uint32_t orig_select, uint32_t pid, uint32_t client_base, int adopted, uint32_t remote_done_seq, uint32_t now)
{
  h->remote_base = remote_base;
  h->orig_select = orig_select;
  h->dipo_pid = pid;
  h->client_base = client_base;
  h->injected = 1;
  h->adopted = adopted;
  h->ever_injected = 1;
  h->enable_111_remote = 1;
  h->status_code = adopted ? (uint32_t)ALT111_RS_ADOPT_OK : (uint32_t)ALT111_RS_INJECT_OK;
  h->rem_read_fails = 0;
  h->rem_valid = 0;
  h->last_hb_ms = 0;
  h->last_hb_change_ms = now;
  h->last_rem_read_ms = 0;
  h->next_seq = remote_done_seq;
  h->inflight_seq = 0;
  q_clear(h);
  a111_policy_init(&h->policy);
  h->stream_gen_active = 0;
  h->last_session_gen = 0;
  h->need_idr = 1;
  h->cfg_dirty = 0;
  h->last_decoded_ms = 0;
  h->push_plane_ok = 0;
}

/* Fresh injection into clean factory DipoClient.dll. Returns 1 on success. */
static int do_fresh_inject(Alt111Host *h, uint32_t pid, uint32_t client_base, const uint32_t words[6], uint32_t iat_val, uint32_t now)
{
  uint32_t orig_select = iat_val;
  /* If an orphan select IAT from an earlier partial run points at one of our blobs, recover its real orig_select. */
  if (iat_val >= ALT111_OFF_STUB_SELECT) {
    uint32_t cand2 = iat_val - ALT111_OFF_STUB_SELECT;
    Alt111Cfg rg;
    memset(&rg, 0, sizeof rg);
    if (h->ops.read_remote(h->ops.ctx, h->hp, cand2 + ALT111_OFF_G_CFG, &rg, sizeof rg) &&
        rg.magic == ALT111_CFG_MAGIC && rg.client_base == client_base && rg.orig_select != 0u &&
        !(rg.orig_select >= cand2 && rg.orig_select < cand2 + ALT111_BLOB_SIZE)) {
      orig_select = rg.orig_select;
    }
  }
  if (!orig_select) { h->status_code = ALT111_RS_HOOK_WORDS; return 0; }
  if (!ensure_listener(h)) { h->status_code = ALT111_RS_LISTEN_FAIL; return 0; }

  uint32_t base_va = 0;
  for (int k = 0; k < 768 && !base_va; k++) {
    uint32_t delta = ((uint32_t)(k / 2) + 1u) * INJECT_STEP;
    uint32_t hint = (k & 1) ? (client_base - delta) : (client_base + delta);
    if (k == 0) hint = client_base + INJECT_STEP;
    hint &= ~0xFFFFu;
    if (!encodable_base(client_base, hint)) continue;
    uint32_t got = h->ops.alloc_remote(h->ops.ctx, h->hp, hint, ALT111_BLOB_SIZE);
    if (!got) continue;
    if (!encodable_base(client_base, got)) { h->ops.free_remote(h->ops.ctx, h->hp, got); continue; }
    base_va = got;
  }
  if (!base_va) { h->status_code = ALT111_RS_ALLOC_FAIL; return 0; }

  memcpy(h->blob_work, ALT111_BLOB, ALT111_BLOB_SIZE);
  for (uint32_t i = 0; i < ALT111_ABS_PATCH_COUNT; i++) {
    uint32_t off = ALT111_ABS_PATCH_OFFS[i];
    if ((off & 3u) || off + 4u > ALT111_BLOB_SIZE) {
      h->ops.free_remote(h->ops.ctx, h->hp, base_va);
      h->status_code = ALT111_RS_WRITE_FAIL;
      return 0;
    }
    uint32_t v = (uint32_t)h->blob_work[off] | ((uint32_t)h->blob_work[off + 1] << 8) |
                 ((uint32_t)h->blob_work[off + 2] << 16) | ((uint32_t)h->blob_work[off + 3] << 24);
    v += base_va;
    h->blob_work[off] = (uint8_t)(v & 0xFFu);
    h->blob_work[off + 1] = (uint8_t)((v >> 8) & 0xFFu);
    h->blob_work[off + 2] = (uint8_t)((v >> 16) & 0xFFu);
    h->blob_work[off + 3] = (uint8_t)((v >> 24) & 0xFFu);
  }

  Alt111Cfg cfg;
  memset(&cfg, 0, sizeof cfg);
  cfg.magic = ALT111_CFG_MAGIC;
  cfg.enable_111 = 0;                              /* stays inert until every hook verified */
  cfg.client_base = client_base;
  cfg.orig_select = orig_select;
  cfg.listen_port = h->listen_port;
  memcpy(cfg.uuid_str, ALT111_UUID_STR, sizeof(ALT111_UUID_STR));
  memcpy(cfg.default_url, ALT111_URL_STR, sizeof(ALT111_URL_STR));
  if (h->ops.custom_url) {
    char ub[192];
    memset(ub, 0, sizeof ub);
    h->ops.custom_url(h->ops.ctx, ub, (uint32_t)sizeof ub);
    size_t n = 0; while (n < sizeof(ub) && ub[n]) n++;
    if (n > 10 && n < sizeof(cfg.url_buf)) {
      memcpy(cfg.url_buf, ub, n + 1);
      cfg.use_custom_url = 1;
    }
  }

  int ok = 0;
  uint32_t done_mask = 0;
  do {
    if (!h->ops.write_remote(h->ops.ctx, h->hp, base_va, h->blob_work, ALT111_BLOB_SIZE)) break;
    h->ops.flush_remote(h->ops.ctx, h->hp, base_va, ALT111_BLOB_SIZE);
    if (!h->ops.write_remote(h->ops.ctx, h->hp, base_va + ALT111_OFF_G_CFG, &cfg, sizeof cfg)) break;
    uint32_t t110 = client_base + ALT111_RVA_TGT_110, tloop = client_base + ALT111_RVA_TGT_LOOP, tunsup = client_base + ALT111_RVA_TGT_UNSUP;
    if (!w_u32_v(h, base_va + ALT111_OFF_T110, t110)) break;
    if (!w_u32_v(h, base_va + ALT111_OFF_TLOOP, tloop)) break;
    if (!w_u32_v(h, base_va + ALT111_OFF_TUNSUP, tunsup)) break;

    /* Code hooks in safe order: session-close 3..1, info, session SETUP, stream dispatch last. */
    static const int order[6] = { 5, 4, 3, 0, 1, 2 };
    int hooks_ok = 1;
    for (int k = 0; k < 6; k++) {
      int idx = order[k];
      uint32_t site = client_base + HOOKS[idx].rva;
      uint32_t bw = branch_word(HOOKS[idx].is_bl, site, base_va + HOOKS[idx].stub_off);
      if (!w_u32_v(h, site, bw)) { hooks_ok = 0; break; }
      h->ops.flush_remote(h->ops.ctx, h->hp, site & ~63u, 64u);
      done_mask |= (1u << (uint32_t)idx);
    }
    if (!hooks_ok) break;
    if (!w_u32_v(h, client_base + ALT111_RVA_SELECT_IAT, base_va + ALT111_OFF_STUB_SELECT)) break;
    done_mask |= (1u << 6);
    /* Atomic activation last */
    if (!w_u32_v(h, base_va + gcfg_off((uint32_t)offsetof(Alt111Cfg, enable_111)), 1u)) break;
    ok = 1;
  } while (0);

  if (!ok) {
    rollback_install(h, base_va, orig_select, done_mask);
    h->status_code = ALT111_RS_WRITE_FAIL;
    return 0;
  }
  (void)words;
  finish_injected(h, base_va, orig_select, pid, client_base, 0, 0u, now);
  return 1;
}

/* Adopt or repair a remote blob of ours (magic + client_base verified). */
static int do_adopt(Alt111Host *h, uint32_t cand, uint32_t pid, uint32_t client_base, const uint32_t words[6], const Alt111Cfg *rg, uint32_t now)
{
  (void)words;
  uint32_t orig_select = rg->orig_select;
  if (!orig_select || (orig_select >= cand && orig_select < cand + ALT111_BLOB_SIZE)) return 0;
  if (!ensure_listener(h)) { h->status_code = ALT111_RS_LISTEN_FAIL; return 0; }

  h->remote_base = cand;
  uint32_t lport = h->listen_port;
  if (!w_u32_v(h, cand + gcfg_off((uint32_t)offsetof(Alt111Cfg, listen_port)), lport)) return 0;
  if (!w_u32_v(h, cand + ALT111_OFF_T110, client_base + ALT111_RVA_TGT_110)) return 0;
  if (!w_u32_v(h, cand + ALT111_OFF_TLOOP, client_base + ALT111_RVA_TGT_LOOP)) return 0;
  if (!w_u32_v(h, cand + ALT111_OFF_TUNSUP, client_base + ALT111_RVA_TGT_UNSUP)) return 0;
  if (!w_u32_v(h, cand + gcfg_off((uint32_t)offsetof(Alt111Cfg, enable_111)), 0u)) return 0;

  for (int i = 0; i < 6; i++) {
    uint32_t site = client_base + HOOKS[i].rva;
    uint32_t bw = branch_word(HOOKS[i].is_bl, site, cand + HOOKS[i].stub_off);
    if (words[i] != bw && !w_u32_v(h, site, bw)) return 0;
    h->ops.flush_remote(h->ops.ctx, h->hp, site & ~63u, 64u);
  }
  uint32_t sel = cand + ALT111_OFF_STUB_SELECT;
  if (!w_u32_v(h, client_base + ALT111_RVA_SELECT_IAT, sel)) return 0;
  if (!w_u32_v(h, cand + gcfg_off((uint32_t)offsetof(Alt111Cfg, enable_111)), 1u)) return 0;

  finish_injected(h, cand, orig_select, pid, client_base, 1, rg->done_seq, now);
  return 1;
}

static void try_inject(Alt111Host *h, uint32_t pid, uint32_t now)
{
  h->inj_tries++;
  h->last_inj_try_ms = now;
  h->client_base = h->ops.find_module(h->ops.ctx, pid, "DipoClient.dll");
  if (!h->client_base) { h->status_code = ALT111_RS_NO_BASE; h->next_inj_try_ms = now + 700u; h->inj_fails++; return; }
  void *hp = h->ops.open_proc(h->ops.ctx, pid);
  if (!hp) { h->status_code = ALT111_RS_OPEN_FAIL; h->next_inj_try_ms = now + 700u; h->inj_fails++; return; }
  h->hp = hp;

  uint32_t words[6];
  uint32_t iat_va = h->client_base + ALT111_RVA_SELECT_IAT, iat_val = 0;
  for (int i = 0; i < 6; i++) {
    if (!r_u32(h, h->client_base + HOOKS[i].rva, &words[i])) {
      h->status_code = ALT111_RS_READ_FAIL; h->inj_fails++; h->next_inj_try_ms = now + 800u;
      h->ops.close_proc(h->ops.ctx, h->hp); h->hp = 0; return;
    }
  }
  if (!r_u32(h, iat_va, &iat_val)) {
    h->status_code = ALT111_RS_READ_FAIL; h->inj_fails++; h->next_inj_try_ms = now + 800u;
    h->ops.close_proc(h->ops.ctx, h->hp); h->hp = 0; return;
  }

  int all_clean = 1;
  for (int i = 0; i < 6; i++) if (words[i] != HOOKS[i].orig) all_clean = 0;

  /* Look for an owned blob candidate from hook 0 (BL/B to STUB_INFO). */
  uint32_t cand = 0;
  if ((words[0] & 0xFE000000u) == 0xEA000000u) {   /* unconditional B (EA) or BL (EB) to STUB_INFO */
    uint32_t t0 = branch_target(words[0], h->client_base + HOOKS[0].rva);
    cand = t0 - HOOKS[0].stub_off;
  }
  Alt111Cfg rg;
  memset(&rg, 0, sizeof rg);
  int owned = 0;
  if (cand && h->ops.read_remote(h->ops.ctx, h->hp, cand + ALT111_OFF_G_CFG, &rg, sizeof rg) &&
      rg.magic == ALT111_CFG_MAGIC && rg.client_base == h->client_base) {
    int sites_fit = 1;
    for (int i = 0; i < 6; i++) {
      if (words[i] == HOOKS[i].orig) continue;
      uint32_t w = words[i];
      if ((w & 0xFE000000u) != 0xEA000000u || branch_target(w, h->client_base + HOOKS[i].rva) != cand + HOOKS[i].stub_off) { sites_fit = 0; break; }
    }
    if (sites_fit) owned = 1;
  }

  int ok = 0;
  if (owned) {
    ok = do_adopt(h, cand, pid, h->client_base, words, &rg, now);
    if (!ok) { h->status_code = ALT111_RS_WRITE_FAIL; h->inj_fails++; }
  } else if (all_clean) {
    ok = do_fresh_inject(h, pid, h->client_base, words, iat_val, now);
    if (!ok) h->inj_fails++;
  } else {
    h->status_code = ALT111_RS_PARTIAL_FOREIGN;
    h->inj_fails++;
  }

  if (ok) {
    /* Keep hp open: used for subsequent heartbeat / mailbox / cfg reads and writes while this DiPO lives. */
    h->next_inj_try_ms = now + 1000u;
  } else {
    h->ops.close_proc(h->ops.ctx, h->hp); h->hp = 0;
    h->remote_base = 0;
    h->next_inj_try_ms = now + 900u;
  }
}

static void drop_injection(Alt111Host *h, int close_proc_too)
{
  close_tcp_client(h);
  if (close_proc_too && h->hp) { h->ops.close_proc(h->ops.ctx, h->hp); h->hp = 0; }
  h->injected = 0;
  h->adopted = 0;
  h->enable_111_remote = 0;
  h->remote_base = 0;
  h->dipo_pid = 0;
  h->rem_valid = 0;
  h->rem_read_fails = 0;
  h->stream_gen_active = 0;
  h->last_session_gen = 0;
  h->last_decoded_ms = 0;
  h->need_idr = 1;
  h->push_plane_ok = 0;
  h->q_head = 0; h->q_count = 0;
  h->inflight_seq = 0;
  a111_policy_init(&h->policy);
  if (h->decoder_running) { h->ops.dec_stop(h->ops.ctx); h->decoder_running = 0; }
  h->next_inj_try_ms = h->now_cache + 200u;   /* next DiPO (or same recovering process) re-injected promptly */
}

static void pump_tcp(Alt111Host *h, uint32_t now)
{
  if (h->lfd <= 0) return;
  /* Key-sync gate: phone starts streaming nonce-0 packets within milliseconds of stream SETUP response,
   * earlier than our 25 ms g_cfg snapshot refresh. Do NOT accept/read TCP before section 3 synced current
   * stream_gen keys into parser (a111_parser_init set nonce=0). Bytes stay safely in kernel TCP recv queue
   * via TCP flow control, so no partial packets are discarded and no old-key/plaintext misdecrypt occurs. */
  if (h->stream_gen_active == 0u) return;
  if (h->cfd <= 0 && h->injected) {
    int fd = h->ops.tcp_accept(h->ops.ctx, h->lfd);
    if (fd > 0) {
      close_tcp_client(h);
      h->cfd = fd;
      h->need_idr = 1;
      h->last_rx_ms = now;
      /* ask phone immediately for a fresh IDR on the newly accepted socket so cluster does not wait a full GOP */
      if (h->policy.mode == A111_MODE_PUSH && !h->ops.interrupt_on(h->ops.ctx) && h->ops.cp_online(h->ops.ctx)) {
        q_push(h, ALT111_CMD_KEYFRAME);
      }
    }
  }
  if (h->cfd > 0) {
    for (int k = 0; k < 8; k++) {
      int got = h->ops.tcp_recv(h->ops.ctx, h->cfd, h->rx_buf, RX_CHUNK_BYTES);
      if (got > 0) {
        h->last_rx_ms = now;
        a111_parser_feed(&h->parser, h->rx_buf, (uint32_t)got, &h->cbs, h);
      } else if (got == 0) {
        break;
      } else {
        close_tcp_client(h);
        h->need_idr = 1;
        break;
      }
    }
  }
}

static void pump_mailbox(Alt111Host *h, uint32_t now, int hook_live, int cp_ok, int intr)
{
  if (!hook_live || !h->injected || !h->hp) {
    q_clear(h);
    if (h->inflight_seq && !h->injected) h->inflight_seq = 0;
    return;
  }
  if ((int32_t)(now - h->last_pump_ms) < 8) return;
  h->last_pump_ms = now;

  /* Read want_seq / done_seq / want_cmd / cmd_rc (4 contiguous u32 words) in one ReadProcessMemory. */
  uint32_t wb[4] = { 0, 0, 0, 0 };
  uint32_t base_seq = h->remote_base + gcfg_off((uint32_t)offsetof(Alt111Cfg, want_seq));
  if (h->ops.read_remote(h->ops.ctx, h->hp, base_seq, wb, sizeof wb)) {
    h->remote_want_seq = wb[0];
    h->remote_done_seq = wb[1];
    h->remote_cmd_rc = wb[3];
  }

  if (h->inflight_seq) {
    if (h->remote_done_seq == h->inflight_seq) {
      h->inflight_seq = 0;
      h->inflight_cmd = 0;
    } else if ((int32_t)(now - h->inflight_since_ms) >= (int32_t)CMD_TIMEOUT_MS) {
      h->inflight_seq = 0;
      h->inflight_cmd = 0;
      h->cmd_timeouts++;
    }
  }

  if (!h->inflight_seq && h->q_count > 0) {
    /* Drop stale commands that must never execute in the current safety mode (e.g. showUI during reverse). */
    for (uint32_t guard = 0; guard < CMD_Q_CAP && h->q_count > 0; guard++) {
      uint32_t c = h->cmd_q[h->q_head];
      int stale = 0;
      if (c == ALT111_CMD_STOP_UI && h->policy.mode == A111_MODE_PUSH) stale = 1;
      else if ((c == ALT111_CMD_SHOW_UI || c == ALT111_CMD_KEYFRAME) &&
               (h->policy.mode != A111_MODE_PUSH || !cp_ok || intr || !hook_live)) stale = 1;
      if (!stale) break;
      q_pop(h);
      h->cmd_stale_dropped++;
    }
  }

  if (!h->inflight_seq && h->q_count > 0) {
    uint32_t cmd = q_pop(h);
    uint32_t seq = h->next_seq + 1u;
    if (seq == 0u) seq = 1u;
    h->next_seq = seq;
    uint32_t a_cmd = gcfg_off((uint32_t)offsetof(Alt111Cfg, want_cmd));
    uint32_t a_seq = gcfg_off((uint32_t)offsetof(Alt111Cfg, want_seq));
    int w1 = h->ops.write_remote(h->ops.ctx, h->hp, h->remote_base + a_cmd, &cmd, 4u);
    int w2 = w1 ? h->ops.write_remote(h->ops.ctx, h->hp, h->remote_base + a_seq, &seq, 4u) : 0;
    if (w2) {
      h->inflight_seq = seq;
      h->inflight_cmd = cmd;
      h->inflight_since_ms = now;
    } else {
      /* Submission write failed: retry on a later pass after a short backoff, never tight-loop. */
      h->last_pump_ms = now + 40u;
    }
  }
}

int alt111_host_init(Alt111Host *h, const Alt111Ops *ops)
{
  if (!h || !ops) return 0;
  memset(h, 0, sizeof *h);
  h->ops = *ops;
  h->user_enabled = 1;
  h->lfd = -1;
  h->cfd = -1;
  h->status_code = ALT111_RS_STARTING;
  h->need_idr = 1;
  h->decoder_w = ALT111_DEF_PX_W;
  h->decoder_h = ALT111_DEF_PX_H;
  h->cbs.on_config = cb_config;
  h->cbs.on_frame = cb_frame;
  a111_policy_init(&h->policy);

  const Alt111Ops *o = &h->ops;
  int ops_ok = o->now_ms && o->heap_alloc && o->heap_free && o->feature_on && o->cp_online && o->interrupt_on &&
               o->find_pid && o->find_module && o->open_proc && o->close_proc && o->read_remote && o->write_remote &&
               o->alloc_remote && o->free_remote && o->flush_remote && o->tcp_listen && o->tcp_accept && o->tcp_recv &&
               o->tcp_close && o->dec_start && o->dec_stop && o->dec_push && o->dec_pictures && o->dec_failed;
  if (!ops_ok) { h->status_code = ALT111_RS_NOMEM; return 0; }

  h->pbuf = (uint8_t *)o->heap_alloc(o->ctx, ALT111_PARSER_BUF_BYTES);
  h->wbuf = (uint8_t *)o->heap_alloc(o->ctx, ALT111_PARSER_BUF_BYTES);
  h->rx_buf = (uint8_t *)o->heap_alloc(o->ctx, RX_CHUNK_BYTES);
  h->blob_work = (uint8_t *)o->heap_alloc(o->ctx, ALT111_BLOB_SIZE);
  if (!h->pbuf || !h->wbuf || !h->rx_buf || !h->blob_work) {
    if (h->pbuf) o->heap_free(o->ctx, h->pbuf);
    if (h->wbuf) o->heap_free(o->ctx, h->wbuf);
    if (h->rx_buf) o->heap_free(o->ctx, h->rx_buf);
    if (h->blob_work) o->heap_free(o->ctx, h->blob_work);
    h->pbuf = h->wbuf = h->rx_buf = h->blob_work = 0;
    h->status_code = ALT111_RS_NOMEM;
    return 0;
  }

  Alt111Crypto tc;
  memset(&tc, 0, sizeof tc);
  a111_parser_init(&h->parser, h->pbuf, ALT111_PARSER_BUF_BYTES, h->wbuf, ALT111_PARSER_BUF_BYTES, &tc);
  h->last_hb_change_ms = o->now_ms(o->ctx);
  return 1;
}

void alt111_host_step(Alt111Host *h)
{
  if (!h || h->stop_flag) return;
  uint32_t now = h->ops.now_ms(h->ops.ctx);
  h->now_cache = now;
  int local_on = (h->user_enabled && h->ops.feature_on(h->ops.ctx)) ? 1 : 0;

  if (!local_on) {
    if (h->injected && h->hp) {
      if (h->enable_111_remote) {
        uint32_t en_off = gcfg_off((uint32_t)offsetof(Alt111Cfg, enable_111)), z = 0;
        if (h->ops.write_remote(h->ops.ctx, h->hp, h->remote_base + en_off, &z, 4u)) h->enable_111_remote = 0;
      }
      drop_injection(h, 1);
    } else {
      close_tcp_all(h);
      q_clear(h);
      h->inflight_seq = 0;
      a111_policy_init(&h->policy);
      if (h->decoder_running) { h->ops.dec_stop(h->ops.ctx); h->decoder_running = 0; }
    }
    h->stream_gen_active = 0;
    h->last_session_gen = 0;
    h->last_decoded_ms = 0;
    h->need_idr = 1;
    h->rem_valid = 0;
    h->push_plane_ok = 0;
    h->dim111_mode_out = 0;                       /* feature off: restore legacy / native dimplane behavior */
    h->status_code = ALT111_RS_DISABLED;
    return;
  }

  /* ---- 1. process supervision / injection (throttled) ---- */
  if (!h->last_pid_check_ms || (int32_t)(now - h->last_pid_check_ms) >= 100) {
    h->last_pid_check_ms = now ? now : 1u;
    uint32_t pid = h->ops.find_pid(h->ops.ctx, "DiPO.exe");
    if (h->injected && (pid == 0u || pid != h->dipo_pid)) drop_injection(h, 1);
    if (!h->injected) {
      if (!pid) { h->status_code = ALT111_RS_NO_PID; h->next_inj_try_ms = now + 500u; }
      else if ((int32_t)(now - h->next_inj_try_ms) >= 0) try_inject(h, pid, now);
    }
  }

  /* ---- 2. remote config snapshot (one 540-byte RPM every 25 ms) ---- */
  int hook_live = 0;
  if (h->injected && h->hp) {
    if (!h->rem_valid || (int32_t)(now - h->last_rem_read_ms) >= 25) {
      h->last_rem_read_ms = now;
      Alt111Cfg tmp;
      if (h->ops.read_remote(h->ops.ctx, h->hp, h->remote_base + ALT111_OFF_G_CFG, &tmp, sizeof tmp)) {
        memcpy(&h->rem, &tmp, sizeof h->rem);
        h->rem_valid = 1;
        h->rem_read_fails = 0;
        if (tmp.stub_heartbeat != h->last_hb_ms) {
          h->last_hb_ms = tmp.stub_heartbeat;
          h->last_hb_change_ms = now;
        }
      } else {
        h->rem_read_fails++;
        if (h->rem_read_fails >= 3u) {
          drop_injection(h, 1);
          h->status_code = ALT111_RS_READ_FAIL;
        }
      }
    }
    hook_live = (h->injected && (uint32_t)(now - h->last_hb_change_ms) < HB_STALE_MS) ? 1 : 0;
  }
  if (h->injected) {
    h->status_code = hook_live ? (h->adopted ? (uint32_t)ALT111_RS_ADOPT_OK : (uint32_t)ALT111_RS_INJECT_OK) : (uint32_t)ALT111_RS_HB_LOST;
  }

  /* ---- 3. session / 111 stream key + IV sync via stream_gen seqlock ---- */
  if (h->injected && h->rem_valid) {
    if (h->rem.session == 0u && h->stream_gen_active != 0u) {
      h->stream_gen_active = 0;
      h->need_idr = 1;
      close_tcp_client(h);
    }
    if (h->rem.session_gen != h->last_session_gen) {
      h->last_session_gen = h->rem.session_gen;
      h->stream_gen_active = 0;
      h->need_idr = 1;
      h->last_decoded_ms = 0;
      q_clear(h);
      close_tcp_client(h);   /* drop old session's socket so stale-key bytes can never enter new session parser */
    }
    if (h->rem.session != 0u && h->rem.stream_gen != 0u && h->rem.stream_gen != h->stream_gen_active &&
        (h->rem.enc_mode == 1u || h->rem.enc_mode == 2u)) {
      uint32_t g2 = 0;
      uint32_t saddr = h->remote_base + gcfg_off((uint32_t)offsetof(Alt111Cfg, stream_gen));
      if (r_u32(h, saddr, &g2) && g2 == h->rem.stream_gen) {
        uint8_t key32[32], iv16[16];
        memcpy(key32, (const void *)h->rem.key, 32);
        memcpy(iv16, (const void *)h->rem.iv, 16);
        Alt111Crypto tc;
        a111_crypto_reset(&tc, (int)h->rem.enc_mode, key32, iv16);
        a111_parser_init(&h->parser, h->pbuf, ALT111_PARSER_BUF_BYTES, h->wbuf, ALT111_PARSER_BUF_BYTES, &tc);
        h->stream_gen_active = h->rem.stream_gen;
        h->cfg_dirty = 1;
        close_tcp_client(h);   /* atomic socket boundary on key switch: old socket closed before parser reset, new stream uses fresh socket */
        h->need_idr = 1;
        dec_open_or_flush(h, ALT111_DEF_PX_W, ALT111_DEF_PX_H);
      }
    }
  }

  /* ---- 4. TCP accept / non-blocking receive -> parser -> vid2 ---- */
  if (h->injected) pump_tcp(h, now);

  /* ---- 5. decoded-frame tracking and decoder failure recovery ---- */
  uint32_t pics = h->ops.dec_pictures(h->ops.ctx);
  if (h->decoder_running && pics != h->last_pics) {
    h->last_pics = pics;
    h->last_decoded_ms = now ? now : 1u;
  }
  if (h->decoder_running && h->ops.dec_failed(h->ops.ctx) && (int32_t)(now - h->last_dec_restart_ms) >= 2000) {
    dec_open_or_flush(h, h->decoder_w > 0 ? h->decoder_w : ALT111_DEF_PX_W, h->decoder_h > 0 ? h->decoder_h : ALT111_DEF_PX_H);
    if (h->policy.mode == A111_MODE_PUSH) q_push(h, ALT111_CMD_KEYFRAME);
  }

  /* ---- 6. policy ---- */
  int cp_ok = h->ops.cp_online(h->ops.ctx) ? 1 : 0;
  int intr = h->ops.interrupt_on(h->ops.ctx) ? 1 : 0;
  Alt111PolicyIn in;
  memset(&in, 0, sizeof in);
  in.now_ms = now;
  in.enabled = 1;
  in.hook_live = hook_live;
  in.stream_ready = (h->stream_gen_active != 0u) ? 1 : 0;
  in.cp_live = cp_ok;
  in.interrupt = intr;
  /* Only count frames decoded inside the current PUSH period; 0 enables policy's 3.5 s fresh-start grace. */
  in.last_decoded_ms = (h->policy.mode == A111_MODE_PUSH && h->last_decoded_ms != 0u &&
                        h->last_decoded_ms >= h->policy.mode_since_ms) ? h->last_decoded_ms : 0u;

  uint32_t act = a111_policy_step(&h->policy, &in);
  if (act & A111_ACT_SHOW_UI) { h->need_idr = 1; q_push(h, ALT111_CMD_SHOW_UI); }
  if (act & A111_ACT_KEYFRAME) q_push(h, ALT111_CMD_KEYFRAME);
  if (act & A111_ACT_STOP_UI) q_push(h, ALT111_CMD_STOP_UI);
  if (act & A111_ACT_RELEASE_PLANE) h->release_plane_req = 1;
  h->push_plane_ok = (h->policy.mode == A111_MODE_PUSH && !intr && cp_ok && hook_live) ? 1 : 0;
  h->dim111_mode_out = h->push_plane_ok ? 1 : ((h->injected || h->ever_injected) ? 2 : 0);

  /* ---- 7. serial command mailbox ---- */
  pump_mailbox(h, now, hook_live, cp_ok, intr);
}

void alt111_host_stop(Alt111Host *h)
{
  if (!h) return;
  h->stop_flag = 1;
  h->push_plane_ok = 0;
  h->dim111_mode_out = 0;
  h->user_enabled = 0;
  if (h->injected && h->hp && h->enable_111_remote) {
    uint32_t en_off = gcfg_off((uint32_t)offsetof(Alt111Cfg, enable_111)), z = 0;
    h->ops.write_remote(h->ops.ctx, h->hp, h->remote_base + en_off, &z, 4u);
  }
  drop_injection(h, 1);
  close_tcp_all(h);
  h->ever_injected = 0;
}

void alt111_host_set_enabled(Alt111Host *h, int on)
{
  if (!h) return;
  h->user_enabled = on ? 1 : 0;
}

int alt111_host_dimplane_mode(const Alt111Host *h)
{
  return h ? (int)h->dim111_mode_out : 0;
}

void alt111_host_snapshot(const Alt111Host *h, Alt111Status *out)
{
  if (!h || !out) return;
  memset(out, 0, sizeof *out);
  uint32_t now = h->ops.now_ms ? h->ops.now_ms(h->ops.ctx) : h->now_cache;
  int hook_live = (h->injected && (uint32_t)(now - h->last_hb_change_ms) < HB_STALE_MS) ? 1 : 0;
  out->status_code = h->injected ? (hook_live ? (h->adopted ? ALT111_RS_ADOPT_OK : ALT111_RS_INJECT_OK) : ALT111_RS_HB_LOST) : (int32_t)h->status_code;
  out->injected = h->injected;
  out->hook_live = hook_live;
  out->local_on = (h->user_enabled && !h->stop_flag) ? 1 : 0;
  out->inj_tries = h->inj_tries;
  out->inj_fails = h->inj_fails;
  out->rollback_fails = h->rollback_fails;
  out->next_retry_in_ms = (int32_t)(h->next_inj_try_ms - now) > 0 ? (h->next_inj_try_ms - now) : 0u;
  out->hb_age_ms = (uint32_t)(now - h->last_hb_change_ms);
  out->policy_mode = h->policy.mode;
  out->policy_since_ms = h->policy.mode_since_ms;
  out->push_plane_ok = h->push_plane_ok;
  out->release_plane_req = h->release_plane_req;
  out->session = h->rem.session;
  out->session_gen = h->rem.session_gen;
  out->info_hits = h->rem.hook_info_hits;
  out->info_added_111 = h->rem.info_added_111;
  out->sess_hits = h->rem.hook_sess_hits;
  out->sess_last_rc = (uint32_t)h->rem.sess_last_rc;
  out->features_added = h->rem.features_added;
  out->stream_seen = h->rem.stream_seen;
  out->stream_ok = h->rem.stream_ok;
  out->stream_last_rc = (uint32_t)h->rem.stream_last_rc;
  out->stream_gen_active = h->stream_gen_active;
  out->enc_mode = h->rem.enc_mode;
  out->listen_port = h->listen_port;
  out->tcp_connected = (h->cfd > 0) ? 1u : 0u;
  out->pkt_ok = h->parser.stat_pkts;
  out->cfg_ok_cnt = h->parser.stat_cfg;
  out->idr_cnt = h->parser.stat_idr;
  out->bytes_rx = h->parser.stat_bytes;
  out->auth_err = h->parser.stat_auth_err;
  out->bad_hdr = h->parser.stat_bad_hdr;
  out->bad_nal = h->parser.stat_bad_nal;
  out->wait_cfg = h->parser.stat_wait_cfg;
  out->consec_bad = h->parser.consec_bad;
  out->vid2_pictures = h->ops.dec_pictures ? h->ops.dec_pictures(h->ops.ctx) : 0u;
  out->vid2_failed = h->ops.dec_failed ? (uint32_t)h->ops.dec_failed(h->ops.ctx) : 0u;
  out->last_decoded_age_ms = h->last_decoded_ms ? (uint32_t)(now - h->last_decoded_ms) : 0xFFFFFFFFu;
  out->frames_pushed = h->frames_pushed;
  out->frames_dropped = h->frames_dropped;
  out->consec_drop = h->consec_drop;
  out->q_count = h->q_count;
  out->inflight_seq = h->inflight_seq;
  out->inflight_cmd = h->inflight_cmd;
  out->remote_want_seq = h->remote_want_seq;
  out->remote_done_seq = h->remote_done_seq;
  out->cmd_want_seq_host = h->next_seq;
  out->cmd_local_sent = h->cmd_local_sent;
  out->cmd_remote_ok = h->rem.cmd_sent_count;
  out->cmd_dropped_remote = h->rem.cmd_dropped_count;
  out->cmd_timeouts = h->cmd_timeouts;
  out->cmd_stale_dropped = h->cmd_stale_dropped;
  out->cmd_last_rc = (uint32_t)h->rem.cmd_rc;
  out->dim111_mode_out = h->dim111_mode_out;
}
