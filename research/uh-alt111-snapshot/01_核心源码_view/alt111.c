/* alt111.c - stream framing, avcC handling, Annex-B conversion and push/yield policy for type 111. Pure C. */
#include "alt111.h"

static void pm_cpy(uint8_t *d, const uint8_t *s, size_t n) { for (size_t i = 0; i < n; i++) d[i] = s[i]; }
static void pm_move(uint8_t *d, const uint8_t *s, size_t n) { if (d < s) pm_cpy(d, s, n); else { for (size_t i = n; i > 0; i--) d[i - 1] = s[i - 1]; } }
static void pm_zero(uint8_t *d, size_t n) { for (size_t i = 0; i < n; i++) d[i] = 0; }
static uint32_t le32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }
static uint32_t be32(const uint8_t *p) { return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | (uint32_t)p[3]; }

/* ---- Exp-Golomb bit reader over SPS RBSP (emulation-prevention removed) ---- */
typedef struct { const uint8_t *p; uint32_t n; uint32_t bit; int ok; } Br;

static uint32_t br_u(Br *b, int bits)
{
  uint32_t v = 0;
  for (int i = 0; i < bits; i++) {
    if (b->bit >= b->n * 8u) { b->ok = 0; return 0; }
    uint32_t byte = b->p[b->bit >> 3], sh = 7u - (b->bit & 7u);
    v = (v << 1) | ((byte >> sh) & 1u);
    b->bit++;
  }
  return v;
}

static uint32_t br_ue(Br *b)
{
  int z = 0;
  while (b->ok && br_u(b, 1) == 0) { if (++z > 31) { b->ok = 0; return 0; } }
  if (!b->ok || z == 0) return (uint32_t)z;
  return (1u << z) - 1u + br_u(b, z);
}

static int32_t br_se(Br *b)
{
  uint32_t u = br_ue(b);
  return (u & 1u) ? (int32_t)((u + 1u) / 2u) : -(int32_t)(u / 2u);
}

static void skip_scaling_list(Br *b, int size)
{
  int last = 8, next = 8;
  for (int j = 0; j < size && b->ok; j++) {
    if (next != 0) { int delta = br_se(b); next = (last + delta + 256) % 256; }
    last = next == 0 ? last : next;
  }
}

static int parse_sps_rbsp(const uint8_t *rbsp, uint32_t n, int *out_w, int *out_h)
{
  if (n < 4 || rbsp[0] == 0) return 0;
  uint8_t unesc[512];
  uint32_t m = 0;
  for (uint32_t i = 1; i < n && m < sizeof unesc; i++) {
    if (i >= 3 && rbsp[i] == 3 && rbsp[i - 1] == 0 && rbsp[i - 2] == 0) continue;
    unesc[m++] = rbsp[i];
  }
  Br b = { unesc, m, 0, 1 };
  uint32_t profile = br_u(&b, 8);
  (void)br_u(&b, 8); (void)br_u(&b, 8);   /* constraints, level */
  (void)br_ue(&b);                        /* sps id */
  uint32_t chroma = 1;
  if (profile == 100 || profile == 110 || profile == 122 || profile == 244 || profile == 44 ||
      profile == 83 || profile == 86 || profile == 118 || profile == 128 || profile == 138 ||
      profile == 139 || profile == 134 || profile == 135) {
    chroma = br_ue(&b);
    if (chroma == 3) (void)br_u(&b, 1);
    (void)br_ue(&b); (void)br_ue(&b);
    (void)br_u(&b, 1);
    if (br_u(&b, 1)) {
      int cnt = chroma != 3 ? 8 : 12;
      for (int i = 0; i < cnt; i++) {
        if (br_u(&b, 1)) skip_scaling_list(&b, i < 6 ? 16 : 64);
      }
    }
  }
  (void)br_ue(&b);   /* log2_max_frame_num_minus4 */
  uint32_t poc = br_ue(&b);
  if (poc == 0) (void)br_ue(&b);
  else if (poc == 1) {
    (void)br_u(&b, 1); (void)br_se(&b); (void)br_se(&b);
    uint32_t cyc = br_ue(&b);
    if (cyc > 255) return 0;
    for (uint32_t i = 0; i < cyc; i++) (void)br_se(&b);
  }
  (void)br_ue(&b);   /* max_num_ref_frames */
  (void)br_u(&b, 1); /* gaps flag */
  uint32_t w_mbs = br_ue(&b) + 1u;
  uint32_t h_map = br_ue(&b) + 1u;
  uint32_t fmo = br_u(&b, 1);
  if (!fmo) (void)br_u(&b, 1);
  (void)br_u(&b, 1); /* direct_8x8_inference_flag */
  uint32_t w = w_mbs * 16u, h = h_map * 16u * (2u - fmo);
  if (br_u(&b, 1)) {   /* frame_cropping_flag */
    uint32_t cl = br_ue(&b), cr = br_ue(&b), ct = br_ue(&b), cb = br_ue(&b);
    uint32_t ux = (chroma == 0) ? 1u : 2u;
    uint32_t uy = (chroma == 0) ? (2u - fmo) : 2u * (2u - fmo);
    uint32_t dx = (cl + cr) * ux, dy = (ct + cb) * uy;
    if (dx < w) w -= dx;
    if (dy < h) h -= dy;
  }
  if (!b.ok || w < 16 || w > 1920 || h < 16 || h > 1080) return 0;
  *out_w = (int)w; *out_h = (int)h;
  return 1;
}

int a111_sps_size(const uint8_t *sps, uint32_t n, int *w, int *h)
{
  if (!sps || n < 4 || (sps[0] & 0x1f) != 7) return 0;
  return parse_sps_rbsp(sps, n, w, h);
}

/* ---- Annex-B scan helpers ---- */
static int is_sc(const uint8_t *p, uint32_t n, uint32_t i, int *sc_len)
{
  if (i + 3 <= n && p[i] == 0 && p[i + 1] == 0 && p[i + 2] == 1) { *sc_len = 3; return 1; }
  if (i + 4 <= n && p[i] == 0 && p[i + 1] == 0 && p[i + 2] == 0 && p[i + 3] == 1) { *sc_len = 4; return 1; }
  return 0;
}

int a111_to_annexb(uint8_t *out, uint32_t out_cap, const uint8_t *in, uint32_t in_len, int nal_len_size, Alt111AnnexInfo *info)
{
  if (!out || !in || !info) return 0;
  info->out_n = 0;
  if (nal_len_size != 1 && nal_len_size != 2 && nal_len_size != 4) nal_len_size = 4;
  /* CarPlay H.264 stream payload is AVCC length-prefixed with nal_len_size negotiated in avcC
   * (SensusCarPlay src/h264.h: "The factory program puts the length of each part in front of it, four bytes").
   * NEVER sniff start codes here: AVCC NAL lengths 256..511 (0x100..0x1FF) begin with bytes 00 00 01 xx!
   * Strict two-pass validation writes nothing to `out` unless the entire chain is valid (atomic rejection). */
  uint32_t pos = 0, total = 0, count = 0;
  uint32_t has_vcl = 0, has_idr = 0, has_sps = 0, has_pps = 0;
  while (pos < in_len) {
    if (in_len - pos < (uint32_t)nal_len_size) {
      /* trailing zero padding is tolerated only if all zero bytes */
      int allz = 1;
      for (uint32_t k = pos; k < in_len; k++) if (in[k]) { allz = 0; break; }
      if (allz) break;
      return 0;
    }
    uint32_t nl = 0;
    for (int k = 0; k < nal_len_size; k++) nl = (nl << 8) | in[pos + (uint32_t)k];
    pos += (uint32_t)nal_len_size;
    if (nl == 0) continue;
    if (nl > in_len - pos) return 0;
    uint8_t h0 = in[pos], nt = h0 & 0x1fu;
    if ((h0 & 0x80u) || nt == 0 || nt >= 31) return 0;
    if (total + 4u + nl > out_cap || total + 4u + nl < total) return 0;
    total += 4u + nl;
    count++;
    if (nt >= 1 && nt <= 5) has_vcl = 1;
    if (nt == 5) has_idr = 1;
    if (nt == 7) has_sps = 1;
    if (nt == 8) has_pps = 1;
    pos += nl;
  }
  if (!count) return 0;
  /* Pass 2: write validated units */
  pos = 0; uint32_t wpos = 0;
  while (pos < in_len) {
    if (in_len - pos < (uint32_t)nal_len_size) break;
    uint32_t nl = 0;
    for (int k = 0; k < nal_len_size; k++) nl = (nl << 8) | in[pos + (uint32_t)k];
    pos += (uint32_t)nal_len_size;
    if (!nl) continue;
    out[wpos++] = 0; out[wpos++] = 0; out[wpos++] = 0; out[wpos++] = 1;
    pm_cpy(out + wpos, in + pos, nl);
    wpos += nl;
    pos += nl;
  }
  info->out_n = wpos; info->has_vcl = (int)has_vcl; info->has_idr = (int)has_idr;
  info->has_sps = (int)has_sps; info->has_pps = (int)has_pps;
  return 1;
}

void a111_parser_init(Alt111Parser *p, uint8_t *buf, uint32_t cap, uint8_t *work, uint32_t work_cap, const Alt111Crypto *crypto)
{
  uint8_t *b_save = buf, *w_save = work;
  uint32_t bc_save = cap, wc_save = work_cap;
  pm_zero((uint8_t *)p, sizeof *p);
  p->buf = b_save; p->cap = bc_save;
  p->work = w_save; p->work_cap = wc_save;
  p->nal_len_size = 4;
  if (crypto) p->crypto = *crypto;
}

static void handle_config_avcc(Alt111Parser *p, const uint8_t *h, uint32_t L, const Alt111Callbacks *cb, void *ud)
{
  const uint8_t *base = h + ALT111_HDR_SIZE;
  /* Real iPhone config payload may start with a header prefix before the "avcC" fourcc (SensusCarPlay on-car note).
   * Search "avcC" within first min(L, 200) bytes and skip past its 4-byte fourcc; fallback to raw avcC at offset 0. */
  uint32_t off = 0;
  uint32_t lim = L < 200u ? L : 200u;
  int found = 0;
  for (uint32_t i = 0; i + 8u < lim; i++) {
    if (base[i] == 'a' && base[i + 1] == 'v' && base[i + 2] == 'c' && base[i + 3] == 'C') {
      off = i + 4u;
      found = 1;
      break;
    }
  }
  if (!found) off = 0;
  const uint8_t *av = base + off;
  uint32_t AL = L - off;
  if (AL < 7 || av[0] != 1) { p->stat_bad_nal++; return; }
  int nls = (av[4] & 3) + 1;
  if (nls == 1 || nls == 2 || nls == 4) p->nal_len_size = nls; else p->nal_len_size = 4;
  uint32_t pos = 6;
  int n_sps = av[5] & 0x1f;
  const uint8_t *sps0 = 0; uint32_t sps0_n = 0;
  for (int i = 0; i < n_sps; i++) {
    if (pos + 2 > AL) { p->stat_bad_nal++; return; }
    uint32_t sl = ((uint32_t)av[pos] << 8) | av[pos + 1];
    pos += 2;
    if (!sl || sl > AL - pos) { p->stat_bad_nal++; return; }
    if (!sps0) { sps0 = av + pos; sps0_n = sl; }
    pos += sl;
  }
  if (pos + 1 > AL) { p->stat_bad_nal++; return; }
  int n_pps = av[pos++];
  if (n_pps < 1 || pos + 2 > AL) { p->stat_bad_nal++; return; }
  uint32_t pl = ((uint32_t)av[pos] << 8) | av[pos + 1];
  pos += 2;
  if (!pl || pl > AL - pos || !sps0 || !sps0_n) { p->stat_bad_nal++; return; }
  if (sps0_n + pl + 8u > sizeof p->cfg_ab) { p->stat_bad_nal++; return; }

  uint32_t o = 0;
  p->cfg_ab[o++] = 0; p->cfg_ab[o++] = 0; p->cfg_ab[o++] = 0; p->cfg_ab[o++] = 1;
  pm_cpy(p->cfg_ab + o, sps0, sps0_n); o += sps0_n;
  p->cfg_ab[o++] = 0; p->cfg_ab[o++] = 0; p->cfg_ab[o++] = 0; p->cfg_ab[o++] = 1;
  pm_cpy(p->cfg_ab + o, av + pos, pl); o += pl;

  int w = 0, hgt = 0;
  if (!a111_sps_size(sps0, sps0_n, &w, &hgt)) {
    w = (int)(be32(h + 0x10) & 0xffff);
    hgt = (int)(be32(h + 0x14) & 0xffff);
    if (w < 16 || w > 1920 || hgt < 16 || hgt > 1080) { p->stat_bad_nal++; return; }
  }
  p->cfg_n = o; p->w = w; p->h = hgt; p->cfg_ok = 1;
  p->stat_cfg_in++; p->stat_cfg++;
  if (cb && cb->on_config) cb->on_config(ud, p->cfg_ab, o, w, hgt);
}

static void handle_frame(Alt111Parser *p, const uint8_t *h, uint32_t L, const Alt111Callbacks *cb, void *ud)
{
  uint8_t *pay = (uint8_t *)(h + ALT111_HDR_SIZE);
  uint32_t pt_n = L;
  int hdr_key = (h[6] & 2u) != 0;
  uint64_t ts = (uint64_t)h[8] | ((uint64_t)h[9] << 8) | ((uint64_t)h[10] << 16) | ((uint64_t)h[11] << 24) |
                ((uint64_t)h[12] << 32) | ((uint64_t)h[13] << 40) | ((uint64_t)h[14] << 48) | ((uint64_t)h[15] << 56);

  if (p->crypto.mode == 1) {   /* ChaCha20-Poly1305: verify tag BEFORE touching ciphertext, nonce advances only on success */
    if (L < 16) { p->stat_bad_hdr++; return; }
    pt_n = L - 16u;
    if (!a111_chacha_decrypt(pay, pay, pt_n, pay + pt_n, h, ALT111_HDR_SIZE, p->crypto.key, p->crypto.nonce8)) {
      p->stat_auth_err++; p->consec_bad++;
      return;
    }
    uint32_t carry = 1;
    for (int i = 0; i < 8 && carry; i++) { uint32_t v = (uint32_t)p->crypto.nonce8[i] + carry; p->crypto.nonce8[i] = (uint8_t)v; carry = v >> 8; }
    p->consec_bad = 0;
  } else if (p->crypto.mode == 2) {   /* AES-128-CTR continuous stream across type-0 payloads */
    a111_aes_crypt(&p->crypto.aes, pay, pay, L);
    p->consec_bad = 0;
  }

  if (!p->cfg_ok) { p->stat_wait_cfg++; return; }
  if (p->work_cap < ALT111_HDR_SIZE) { p->stat_bad_nal++; return; }

  Alt111AnnexInfo info;
  if (!a111_to_annexb(p->work, p->work_cap, pay, pt_n, p->nal_len_size, &info)) { p->stat_bad_nal++; return; }
  if (!info.has_vcl && !info.has_sps) { p->stat_ignored++; return; }   /* SEI-only / AUD-only packets carry no picture */

  if (!info.has_vcl && info.has_sps) {
    /* pure parameter-set packet inside video stream: update cached settings, feed decoder as config=1 */
    int w = 0, hgt = 0;
    const uint8_t *q = p->work;
    uint32_t qn = info.out_n, i = 0;
    while (i + 6 < qn) {
      int sl = 0;
      if (is_sc(q, qn, i, &sl)) {
        uint32_t st = i + (uint32_t)sl, en = st + 1;
        while (en < qn) { int sl2 = 0; if (is_sc(q, qn, en, &sl2)) break; en++; }
        if ((q[st] & 0x1f) == 7 && a111_sps_size(q + st, en - st, &w, &hgt)) {
          p->w = w; p->h = hgt;
          uint32_t lim = qn < sizeof p->cfg_ab ? qn : (uint32_t)sizeof p->cfg_ab;
          pm_cpy(p->cfg_ab, q, lim); p->cfg_n = lim;
          if (cb && cb->on_config) cb->on_config(ud, p->cfg_ab, p->cfg_n, w, hgt);
          return;
        }
      }
      i++;
    }
    (void)info;
  }

  p->stat_pkts++; p->stat_bytes += pt_n;
  int is_idr = info.has_idr;
  if (is_idr) p->stat_idr++;
  if (cb && cb->on_frame) cb->on_frame(ud, p->work, info.out_n, hdr_key || is_idr, is_idr, ts);
}

static uint32_t consume_avail(Alt111Parser *p, const Alt111Callbacks *cb, void *ud)
{
  uint32_t pos = 0;
  while (p->have - pos >= ALT111_HDR_SIZE) {
    const uint8_t *h = p->buf + pos;
    uint32_t L = le32(h), type = h[4];
    int ok_hdr = 0;
    if (type == 0) ok_hdr = (L >= (p->crypto.mode == 1 ? 16u : 1u) && L <= ALT111_MAX_PAYLOAD);
    else if (type == 1) ok_hdr = (L >= 1 && L <= 65536u);
    else if (type >= 2 && type <= 5) ok_hdr = (L <= 65536u);  /* keepalive/aux packets, small bounded payload */
    else ok_hdr = 0;                                          /* implausible type from noise -> slide 1 byte */
    if (!ok_hdr) { pos++; p->stat_bad_hdr++; continue; }
    uint32_t need = ALT111_HDR_SIZE + L;
    if (p->have - pos < need) break;
    if (type == 1) handle_config_avcc(p, h, L, cb, ud);
    else if (type == 0) handle_frame(p, h, L, cb, ud);
    else p->stat_ignored++;
    pos += need;
  }
  uint32_t rem = p->have - pos;
  if (pos) { pm_move(p->buf, p->buf + pos, rem); p->have = rem; }
  return rem;
}

uint32_t a111_parser_feed(Alt111Parser *p, const uint8_t *data, uint32_t n, const Alt111Callbacks *cb, void *ud)
{
  if (!p || !data || !p->buf || p->cap < ALT111_HDR_SIZE + 65536u) return 0;
  uint32_t in_pos = 0;
  while (in_pos < n) {
    consume_avail(p, cb, ud);
    if (p->have >= p->cap) { p->have = 0; p->stat_resets++; continue; }
    uint32_t space = p->cap - p->have;
    uint32_t chunk = (n - in_pos) < space ? (n - in_pos) : space;
    pm_cpy(p->buf + p->have, data + in_pos, chunk);
    p->have += chunk; in_pos += chunk;
  }
  consume_avail(p, cb, ud);
  return n;
}

/* ---- push / yield policy ---- */
static int elapsed(uint32_t now, uint32_t since, uint32_t span) { return (int32_t)(now - since) >= (int32_t)span; }

void a111_policy_init(Alt111Policy *p)
{
  pm_zero((uint8_t *)p, sizeof *p);
  p->mode = A111_MODE_OFF;
}

static void set_mode(Alt111Policy *p, int mode, uint32_t now)
{
  if (p->mode == mode) return;
  if (mode == A111_MODE_PUSH) p->stat_enter_push++;
  if (mode == A111_MODE_YIELD && p->mode == A111_MODE_PUSH) p->stat_enter_yield++;
  p->mode = mode; p->mode_since_ms = now;
  p->cand_valid = 0;
  if (mode == A111_MODE_YIELD) p->last_yield_stop_ms = 0;
}

uint32_t a111_policy_step(Alt111Policy *p, const Alt111PolicyIn *in)
{
  if (!in) return A111_ACT_NONE;
  uint32_t now = in->now_ms, act = A111_ACT_NONE;

  if (!in->enabled || !in->hook_live) {
    int was_push = (p->mode == A111_MODE_PUSH);
    set_mode(p, A111_MODE_OFF, now);
    p->pending_key_after_show = 0;
    /* Only send stopUI when the stub is alive enough to deliver it; OFF just releases our plane. */
    if (was_push && in->hook_live) act |= A111_ACT_STOP_UI;
    act |= A111_ACT_RELEASE_PLANE;
    return act;
  }

  int want_push = in->stream_ready && in->cp_live && !in->interrupt;

  if (p->mode == A111_MODE_PUSH) {
    if (in->interrupt) want_push = 0;   /* immediate yield on camera / call */

    /* Anti-blackout watchdog: decoded frames must keep arriving (or arrive soon after entering PUSH). */
    int no_frame_yet = (in->last_decoded_ms == 0);
    uint32_t silent_ms = no_frame_yet ? (now - p->mode_since_ms) : (now - in->last_decoded_ms);
    int in_post_show_grace = no_frame_yet && !elapsed(now, p->mode_since_ms, 3500u);
    int watchdog_fire = 0;
    if (!in_post_show_grace && elapsed(now, in->last_decoded_ms ? in->last_decoded_ms : p->mode_since_ms, 10000u)) {
      want_push = 0;
      watchdog_fire = 1;
      p->cooldown_until_ms = now + 12000u;   /* back off 12 s, then retry cleanly */
      p->stat_fallback_black++;
    }

    if (!want_push) {
      if (in->interrupt || in->stream_ready == 0 || watchdog_fire) {
        set_mode(p, A111_MODE_YIELD, now);
        p->pending_key_after_show = 0;
        p->last_yield_stop_ms = now;
        return A111_ACT_STOP_UI | A111_ACT_RELEASE_PLANE;
      }
      if (!p->cand_valid) { p->cand_valid = 1; p->cand_since_ms = now; }
      if (elapsed(now, p->cand_since_ms, 500u)) {
        set_mode(p, A111_MODE_YIELD, now);
        p->pending_key_after_show = 0;
        p->last_yield_stop_ms = now;
        return A111_ACT_STOP_UI | A111_ACT_RELEASE_PLANE;
      }
    } else p->cand_valid = 0;

    /* In PUSH: send delayed keyframe after showUI, and repeat forceKeyFrame if frames have not arrived yet. */
    if (p->pending_key_after_show && elapsed(now, p->show_sent_at_ms, 250u)) {
      p->pending_key_after_show = 0;
      p->last_key_ms = now;
      p->stat_keys_sent++;
      act |= A111_ACT_KEYFRAME;
    } else if (silent_ms > 1800u && !in_post_show_grace && elapsed(now, p->last_key_ms, 3500u)) {
      p->last_key_ms = now;
      p->stat_keys_sent++;
      act |= A111_ACT_KEYFRAME;
    }
    return act;
  }

  /* OFF or YIELD */
  if (want_push && elapsed(now, p->cooldown_until_ms, 0)) {
    if (!p->cand_valid) { p->cand_valid = 1; p->cand_since_ms = now; }
    uint32_t need_hold = (p->mode == A111_MODE_OFF) ? 0u : 250u;
    if (elapsed(now, p->cand_since_ms, need_hold)) {
      set_mode(p, A111_MODE_PUSH, now);
      p->show_sent_at_ms = now;
      p->pending_key_after_show = 0;
      p->last_key_ms = now;
      return A111_ACT_SHOW_UI | A111_ACT_KEYFRAME;   /* DiPlay & SensusCarPlay both send showUI+forceKeyFrame together */
    }
    return A111_ACT_NONE;
  }
  p->cand_valid = 0;

  /* Stay in YIELD: keep sending stopUI at a polite 5 s cadence so a late phone-initiated push never overlaps native. */
  if (p->mode != A111_MODE_YIELD) set_mode(p, A111_MODE_YIELD, now);
  if (in->stream_ready && (p->last_yield_stop_ms == 0 || elapsed(now, p->last_yield_stop_ms, 5000u))) {
    p->last_yield_stop_ms = now ? now : 1;
    return A111_ACT_STOP_UI | A111_ACT_RELEASE_PLANE;
  }
  return A111_ACT_RELEASE_PLANE;
}
