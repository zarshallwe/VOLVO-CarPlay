#include "h264.h"

static void unit(h264_info *i, const u8 *p, u32 from, u32 to)      /* from: behind its start code */
{
  while (to > from && !p[to - 1]) to--;                /* zeros in front of the next start code */
  if (to == from || p[from] & 0x80) { i->bad++; return; }
  int type = p[from] & 31;
  i->units++;
  i->types |= 1u << type;
  if (type >= 1 && type <= 5 && i->body == ~0u) i->body = from >= 4 && !p[from - 4] ? from - 4 : from - 3;
  if (type == 7 && !i->sps) { i->sps = p + from; i->sps_bytes = to - from; }
  if (type == 8 && !i->pps) { i->pps = p + from; i->pps_bytes = to - from; }
}

void h264_look(h264_info *i, const u8 *p, u32 n)
{
  u32 at = 0, from = 0;
  int open = 0;
  memset(i, 0, sizeof *i);
  i->body = ~0u;
  i->starts = n > 4 && !p[0] && !p[1] && (p[2] == 1 || (!p[2] && p[3] == 1));
  for (;;) {
    int code = at + 3 <= n && !p[at] && !p[at + 1] && p[at + 2] == 1;
    if (code || at >= n) {
      if (open) unit(i, p, from, at < n ? at : n);
      if (!code) return;
      open = 1;
      at += 3;
      from = at;
    } else at++;
  }
}

/* The lengths say where the units are. To look for start codes afterwards was 92 % of all code that ran for a picture. */
void h264_take(h264_info *i, u8 *p, u32 n)
{
  u32 at, k;
#define UNIT_BYTES (k = (u32)p[at] << 24 | p[at + 1] << 16 | p[at + 2] << 8 | p[at + 3])
  for (at = 0; n - at > 4 && UNIT_BYTES && k <= n - at - 4; at += 4 + k) ;
  if (!n || at != n) { h264_look(i, p, n); return; }   /* those are no lengths: nothing is changed */
  memset(i, 0, sizeof *i);
  i->body = ~0u; i->starts = 1;
  for (at = 0; at < n; at += 4 + k) {
    UNIT_BYTES;
    p[at] = p[at + 1] = p[at + 2] = 0; p[at + 3] = 1;
    unit(i, p, at + 4, at + 4 + k);
  }
}

typedef struct { u8 b[256]; u32 bits, at; int over; } bitr;
static u32 bit(bitr *r) { if (r->at >= r->bits) { r->over = 1; return 0; } u32 v = r->b[r->at >> 3] >> (7 - (r->at & 7)) & 1; r->at++; return v; }
static u32 bits(bitr *r, int n) { u32 v = 0; while (n--) v = v << 1 | bit(r); return v; }
static u32 ue(bitr *r) { int z = 0; while (!bit(r)) if (r->over || ++z > 31) { r->over = 1; return 0; } return z ? (1u << z) - 1 + bits(r, z) : 0; }
static int se(bitr *r) { u32 v = ue(r); return v & 1 ? (int)((v + 1) / 2) : -(int)(v / 2); }

int h264_read_sps(h264_sps *s, const u8 *p, u32 n)
{
  bitr r;
  u32 zeros = 0, k = 0, chroma = 1;
  memset(s, 0, sizeof *s);
  memset(&r, 0, sizeof r);
  if (n < 5 || (p[0] & 31) != 7) return 0;
  for (u32 i = 1; i < n && k < sizeof r.b; i++) {      /* without the 3 of "0 0 3" */
    if (zeros >= 2 && p[i] == 3) { zeros = 0; continue; }
    zeros = p[i] ? 0 : zeros + 1;
    r.b[k++] = p[i];
  }
  r.bits = k * 8;
  s->profile = (int)bits(&r, 8); s->constraints = (int)bits(&r, 8); s->level = (int)bits(&r, 8);
  ue(&r);
  switch (s->profile) {
  case 100: case 110: case 122: case 244: case 44: case 83: case 86: case 118: case 128:
    chroma = ue(&r);
    if (chroma > 3) return 0;
    if (chroma == 3) bit(&r);
    ue(&r); ue(&r); bit(&r);
    if (bit(&r)) for (int i = 0; i < (chroma == 3 ? 12 : 8); i++) if (bit(&r)) {
      int last = 8, next = 8;
      for (int j = 0; j < (i < 6 ? 16 : 64) && !r.over; j++) { if (next) next = (last + se(&r)) & 255; if (next) last = next; }
    }
  }
  ue(&r);
  u32 order = ue(&r);
  if (order == 0) ue(&r);
  else if (order == 1) { bit(&r); se(&r); se(&r); u32 c = ue(&r); if (c > 255) return 0; while (c--) se(&r); }
  else if (order > 2) return 0;
  s->ref_frames = (int)ue(&r);
  bit(&r);
  u32 w = ue(&r) + 1, h = ue(&r) + 1;
  s->progressive = (int)bit(&r);
  if (!s->progressive) { bit(&r); h *= 2; }
  bit(&r);
  u32 l = 0, rt = 0, t = 0, b = 0;
  if (bit(&r)) { l = ue(&r); rt = ue(&r); t = ue(&r); b = ue(&r); }
  if (r.over || w > 256 || h > 256 || l > 4096 || rt > 4096 || t > 4096 || b > 4096) return 0;
  u32 cx = chroma == 1 || chroma == 2 ? 2 : 1, cy = (chroma == 1 ? 2 : 1) * (s->progressive ? 1u : 2u);
  s->width = (int)(w * 16) - (int)(cx * (l + rt)); s->height = (int)(h * 16) - (int)(cy * (t + b));
  return s->width > 0 && s->height > 0;
}
