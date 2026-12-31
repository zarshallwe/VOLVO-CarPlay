
#include <stdint.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
#define W 640
#define H 480
#define ALT111_TOP 34
#define ALT111_LINES 380
static void *copy_fast(void *d, const void *s, size_t n) { return memcpy(d, s, n); }

static void paint_111(u8 *to, const u8 *y, const u8 *uv, int w, int h)
{
  static u32 line[W] __attribute__((aligned(64)));
  static u8 clip[768];
  static int rv[256], gv[256], gu[256], bu[256];
  static int ready;
  if (!ready) {
    for (int k = 0; k < 768; k++) {
      clip[k] = (u8)(k < 256 ? 0 : k > 511 ? 255 : k - 256);
      if (k < 256) {
        int c = k - 128;
        rv[k] = 1436 * c / 1024; gv[k] = -731 * c / 1024;
        gu[k] = -352 * c / 1024; bu[k] = 1815 * c / 1024;
      }
    }
    ready = 1;
  }
  memset(line, 0, sizeof line);                         /* transparent everywhere by default */
  for (int r = 0; r < ALT111_TOP; r++) copy_fast(to + (size_t)r * W * 4, line, sizeof line);
  int direct = (w == W && h == H);
  for (int r = ALT111_TOP; r < ALT111_TOP + ALT111_LINES; r++) {
    u8 *dst_row = to + (size_t)r * W * 4;               /* never advance base pointer: bottom band indexes to directly */
    if (direct) {
      const u8 *yp = y + (size_t)r * W, *up = uv + (size_t)(r >> 1) * W;
      for (int x = 0; x < W; x += 2) {
        unsigned u0 = up[x], v0 = up[x + 1];              /* raw chroma 0..255 indexes tables built with c = k-128 */
        int red = rv[v0] + 256, green = gv[v0] + gu[u0] + 256, blue = bu[u0] + 256;
        int l0 = yp[x], l1 = yp[x + 1];
        line[x]     = 0xFF000000u | ((u32)clip[l0 + red] << 16) | ((u32)clip[l0 + green] << 8) | clip[l0 + blue];
        line[x + 1] = 0xFF000000u | ((u32)clip[l1 + red] << 16) | ((u32)clip[l1 + green] << 8) | clip[l1 + blue];
      }
    } else {
      int sy = ((r - ALT111_TOP) * h) / ALT111_LINES;
      if (sy < 0) sy = 0; if (sy >= h) sy = h - 1;
      const u8 *yp = y + (size_t)sy * w, *up = uv + (size_t)(sy >> 1) * w;
      for (int x = 0; x < W; x++) {
        int sx = (x * w) / W;
        if (sx < 0) sx = 0; if (sx >= w) sx = w - 1;
        int c0 = sx & ~1;
        unsigned u0 = up[c0], v0 = up[c0 + 1];            /* raw chroma 0..255 */
        int red = rv[v0] + 256, green = gv[v0] + gu[u0] + 256, blue = bu[u0] + 256, l0 = yp[sx];
        line[x] = 0xFF000000u | ((u32)clip[l0 + red] << 16) | ((u32)clip[l0 + green] << 8) | clip[l0 + blue];
      }
    }
    copy_fast(dst_row, line, sizeof line);
  }
  memset(line, 0, sizeof line);
  for (int r = ALT111_TOP + ALT111_LINES; r < H; r++) copy_fast(to + (size_t)r * W * 4, line, sizeof line);
}


void test_paint(uint8_t *to, const uint8_t *y, const uint8_t *uv, int w, int h) {
  paint_111(to, y, uv, w, h);
}
