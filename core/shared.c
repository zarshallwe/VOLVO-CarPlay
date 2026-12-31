/* shared.c - memory that both sides can use: the decoder's pictures are copied into it once (video.c), and the graphics read them from there (screen.c).
 * Handing a picture over to OpenGL is a second copy, on Qt's drawing thread; it took 15 to 19 ms of each picture in a car.
 *
 * The memory is that of display.c's driver display, from the unit's GraphicsLib.dll. EGL makes an image of it, and OpenGL a texture of the image. What
 * the unit's EGL takes for a "native pixmap" was read out of its wsegl_usermem.dll: width, height, format, address for programs; a row is as long as
 * the width. GraphicsLib.dll says the same of its memory, but with format 0, two bytes a dot, though it has four (0.3.3, in a car: other memory was
 * read). The decoder's own buffers can be had in the same way, without even the one copy. screen.c draws test pictures with it before it is used, and
 * compares every dot. If a start ends badly twice while it is new, or it turns out to be slower, it is not tried again. */
#include "internal.h"

enum { TWO_BYTES, FIVE_BITS, FOUR_BYTES };              /* 5:6:5, 1:5:5:5, 8:8:8:8 with blue first */
enum { NATIVE_PIXMAP = 0x30B0, PRESERVED = 0x30D2, NONE = 0x3038 };
static struct { void *display; void *(*make)(void *, void *, unsigned, void *, const int *); unsigned (*end)(void *, void *); } egl;
static piece part[SHARES];
static void *image[SHARES];

static const struct { const wchar_t *now, *twice, *good, *bad; } MARK[] = { { L"share-try", L"share-try-2", L"share-good", L"share-bad" }, { L"direct-try", L"direct-try-2", L"direct-good", L"direct-bad" } };
static const char *const NAME[] = { "shared memory", "the decoder's own memory" };
static int marked[2];

void try_mark(int what, int on) { if (marked[what] != on) keep_mark(MARK[what].now, marked[what] = on); }
int try_may(int what)
{
  if (has_mark(MARK[what].now)) {
    int twice = has_mark(MARK[what].twice);
    LOGE("[shared] the last start ended while %s was new to the graphics: %s", NAME[what], twice ? "for the second time, not used any more" : "not used this time");
    keep_mark(MARK[what].now, 0); keep_mark(MARK[what].twice, !twice);
    if (twice) keep_mark(MARK[what].bad, 1);
    return SHARE_NO;
  }
  return has_mark(MARK[what].bad) ? SHARE_NO : has_mark(MARK[what].good) ? SHARE_GOOD : SHARE_NEW;
}
void try_found(int what, int well)
{
  keep_mark(MARK[what].good, well); keep_mark(MARK[what].bad, !well);
  if (well) keep_mark(MARK[what].twice, 0);
  try_mark(what, 0);
}

static int egl_open(void)
{
  if (egl.display) return 1;
  HANDLE dll = dll_load("libEGL.dll");
  void *(*display)(void) = dll_function(dll, "eglGetCurrentDisplay"), *(*find)(const char *) = dll_function(dll, "eglGetProcAddress");
  if (!display || !find) return 0;
  egl.make = find("eglCreateImageKHR"); egl.end = find("eglDestroyImageKHR");      /* not among the library's own names */
  return egl.make && egl.end && (egl.display = display());
}
void *image_make(u32 at, int rows)
{
  static const int keep[] = { PRESERVED, 1, NONE };
  u32 pixmap[4] = { SHARE_ROW / 4, (u32)rows, FOUR_BYTES, at };
  if (!at || at & 15 || !egl_open()) return 0;
  void *r = egl.make(egl.display, 0, NATIVE_PIXMAP, pixmap, keep);
  return r ? r : egl.make(egl.display, 0, NATIVE_PIXMAP, pixmap, 0);
}
void image_end(void *image) { if (image) egl.end(egl.display, image); }

int shared_begin(void)
{
  if (!egl_open()) return 0;
  try_mark(TRY_SHARED, 1);
  for (int i = 0; i < SHARES; i++) {
    if (!piece_make(&part[i], SHARE_ROW, SHARE_ALL)) { LOGE("[shared] no memory for picture %d", i); shared_end(); return 0; }
    const u32 *a = part[i].about;
    LOG("[shared] picture %d: %u KB at %x; %u x %u, %u, %x, %x, %x", i, part[i].bytes >> 10, part[i].at, a[0], a[1], a[2], a[3], a[4], a[5]);
    if (a[0] != SHARE_ROW / 4 || a[1] != SHARE_ALL) { LOG("[shared] that is not what was expected: not used"); shared_end(); return 0; }
    image[i] = image_make(a[3], SHARE_ALL);
    if (!image[i]) { LOG("[shared] EGL makes no image of it"); shared_end(); return 0; }
  }
  return 1;
}

void *shared_image(int which) { return image[which]; }
u8 *shared_memory(int which) { return part[which].va; }
void shared_end(void)
{
  for (int i = 0; i < SHARES; i++) {
    image_end(image[i]);
    image[i] = 0;
    piece_end(&part[i]);
  }
  try_mark(TRY_SHARED, 0);
}
