/* screen.c - the iPhone's picture, two OpenGL ES 2 textures (brightness, and colour in pairs), drawn over Qt's own drawing.
 *
 * It runs inside Qt's afterRendering signal, with Qt's context current, and leaves every setting as it was. The
 * functions are looked up in the library that the unit's Qt itself uses. None that takes a float is called: the
 * unit's libraries want those in other registers than this compiler puts them. From SensusAuto. */
#include "internal.h"

enum {
  TRIANGLE_STRIP = 5, UNSIGNED_BYTE = 0x1401, FLOAT = 0x1406, LUMINANCE = 0x1909, LUMINANCE_ALPHA = 0x190A, TEXTURE_2D = 0x0DE1, LINEAR = 0x2601, CLAMP = 0x812F,
  MAG = 0x2800, MIN = 0x2801, WRAP_S = 0x2802, WRAP_T = 0x2803, BLEND = 0x0BE2, DEPTH = 0x0B71, SCISSOR = 0x0C11, CULL = 0x0B44,
  STENCIL = 0x0B90, VIEWPORT = 0x0BA2, PROGRAM = 0x8B8D, ARRAY_BUFFER = 0x8892, ARRAY_BINDING = 0x8894, TEXTURE0 = 0x84C0,
  ACTIVE = 0x84E0, TEX_BINDING = 0x8069, ATTRIB_ENABLED = 0x8622, FRAGMENT = 0x8B30, VERTEX = 0x8B31, COMPILED = 0x8B81, LINKED = 0x8B82,
  ALIGNMENT = 0x0CF5, NEAREST = 0x2600, RGBA = 0x1908, FRAMEBUFFER = 0x8D40, FRAMEBUFFER_BINDING = 0x8CA6, COLOUR_0 = 0x8CE0, COMPLETE = 0x8CD5
};

#define GL(X) \
  X(unsigned, CreateShader, (unsigned)) X(void, ShaderSource, (unsigned, int, const char *const *, const int *)) \
  X(void, CompileShader, (unsigned)) X(void, GetShaderiv, (unsigned, unsigned, int *)) X(void, GetShaderInfoLog, (unsigned, int, int *, char *)) \
  X(unsigned, CreateProgram, (void)) X(void, AttachShader, (unsigned, unsigned)) X(void, BindAttribLocation, (unsigned, unsigned, const char *)) \
  X(void, LinkProgram, (unsigned)) X(void, GetProgramiv, (unsigned, unsigned, int *)) X(void, UseProgram, (unsigned)) \
  X(int, GetUniformLocation, (unsigned, const char *)) X(void, Uniform1i, (int, int)) X(void, Uniform2fv, (int, int, const float *)) X(void, Uniform3fv, (int, int, const float *)) \
  X(void, GenTextures, (int, unsigned *)) X(void, BindTexture, (unsigned, unsigned)) X(void, ActiveTexture, (unsigned)) \
  X(void, TexParameteri, (unsigned, unsigned, int)) X(void, PixelStorei, (unsigned, int)) \
  X(void, TexImage2D, (unsigned, int, int, int, int, int, unsigned, unsigned, const void *)) \
  X(void, TexSubImage2D, (unsigned, int, int, int, int, int, unsigned, unsigned, const void *)) \
  X(void, Viewport, (int, int, int, int)) X(void, GetIntegerv, (unsigned, int *)) X(unsigned char, IsEnabled, (unsigned)) \
  X(void, Enable, (unsigned)) X(void, Disable, (unsigned)) X(void, BindBuffer, (unsigned, unsigned)) \
  X(void, GetVertexAttribiv, (unsigned, unsigned, int *)) X(void, EnableVertexAttribArray, (unsigned)) X(void, DisableVertexAttribArray, (unsigned)) \
  X(void, VertexAttribPointer, (unsigned, int, unsigned, unsigned char, int, const void *)) X(void, DrawArrays, (unsigned, int, int)) \
  X(unsigned, GetError, (void))
#define GL_MORE(X)                                     /* for shared pictures: without these there are none */ \
  X(void, GenFramebuffers, (int, unsigned *)) X(void, BindFramebuffer, (unsigned, unsigned)) X(void, DeleteFramebuffers, (int, const unsigned *)) \
  X(void, FramebufferTexture2D, (unsigned, unsigned, unsigned, unsigned, int)) X(unsigned, CheckFramebufferStatus, (unsigned)) \
  X(void, ReadPixels, (int, int, int, int, unsigned, unsigned, void *)) X(void, DeleteTextures, (int, const unsigned *)) \
  X(void, EGLImageTargetTexture2DOES, (unsigned, void *))
#define X(ret, name, args) static ret (*gl##name) args;
GL(X) GL_MORE(X)
#undef X

static volatile int px, py, pw, ph, prows, hx, hy, hr;
static int state;                                      /* 0 not set up, 1 ready, -1 it cannot be done */
typedef struct { unsigned id; int part, hole, size, rows; } drawer;
static drawer program[2], sharer[2];                    /* without and with a hole; for shared pictures */
enum { SETS = 3 };
static struct { unsigned y, c; int w, h; } set[SETS];  /* a picture each */
static int in_set;                                     /* where the newest picture is */
static unsigned shared_y[SHARES];                      /* the textures of shared.c's four */
static struct { unsigned texture; void *image; } direct[MOST_LENT];      /* the decoder's own buffers */
static int direct_n, direct_rows, direct_sure;
static unsigned orphan[MOST_LENT];                     /* textures whose images went while nothing was drawn: deleted with the next drawing */
static int orphans;
static volatile int gone;                              /* the decoder waits until they are let go */
static lock drawing;
static int begun, closed;
static void (*gl_finish)(void);
volatile unsigned screen_drawn;

/* ---- where the time goes, and the faster way ----
 * The graphics may still be reading the last picture when the next one is written over it, and then one waits for the other. With a few
 * textures in turn nothing has to. Whether that is so on a unit is tried out: the first pictures go each way in turn, some at a time, and the
 * faster way is kept. The third way is only for the log: it waits until the graphics are done, which says how long they take.
 * After that comes the way without any handing over (shared.c), and stays if it is faster. The next start begins with it at once. */
enum { ONE, TURNS, WAITED, SHARED, DIRECT, WAYS, TRIALS = SHARED, STRETCH = 40, TRIED = TRIALS * STRETCH * 4 };
static const char *const WAY[WAYS] = { "one texture", "three in turn", "three, waited for", "shared memory", "the decoder's own memory" };
enum { TRYING, CHANGING, SHARE_TRIED, SHARE_KNOWN, SETTLED };
static volatile int stage, want_share, want_own;       /* want_...: the drawing thread is to change over */
static int may_share, may_direct, old_way = TURNS;
static u32 old_cost;
static struct { u32 n, wait, give, give_most, draw, finish, swap, swap_most; } took[WAYS];
static u32 pictures_shown, gaps[5], shown_at, drawn_at;
static int way = ONE, drawn_way, swap_due;                      /* swap_due: what screen_draw drew last is new, and not on the screen yet */

static u32 mean(u32 sum, u32 n) { return n ? (sum * 10 + n / 2) / n : 0; }      /* in tenths */
#define TENTHS(sum) mean(sum, took[w].n) / 10, mean(sum, took[w].n) % 10
static void tell(int w)
{
  LOG("[draw] %s: %u pictures. Each waited %u.%u ms to be drawn; handing it over %u.%u (at most %u), drawing %u.%u, the graphics %u.%u, onto the screen %u.%u (at most %u)", WAY[w], took[w].n,
      TENTHS(took[w].wait), TENTHS(took[w].give), took[w].give_most, TENTHS(took[w].draw), TENTHS(took[w].finish), TENTHS(took[w].swap), took[w].swap_most);
}
static u32 cost_of(int w) { return mean(took[w].give + took[w].draw + took[w].swap, took[w].n); }
static void next_way(void)                             /* after each new picture is on the screen */
{
  if (stage == CHANGING) return;
  if (stage == TRYING) {
    if (++pictures_shown < TRIED) { way = (int)(pictures_shown / STRETCH % TRIALS); return; }
    for (int w = 0; w < TRIALS; w++) tell(w);
    way = old_way = cost_of(ONE) < cost_of(TURNS) ? ONE : TURNS;
    old_cost = cost_of(way);
    LOG("[draw] from now on: %s", WAY[way]);
    stage = may_share ? CHANGING : SETTLED;
    want_share = may_share;
  } else if (stage == SHARE_TRIED) {
    if (took[SHARED].n < STRETCH * 4) return;
    u32 cost = cost_of(SHARED);
    int well = cost < old_cost;
    tell(SHARED);
    LOG("[draw] shared memory: %u.%u ms for each picture, it was %u.%u: %s", cost / 10, cost % 10, old_cost / 10, old_cost % 10, well ? "used from now on" : "not used");
    try_found(TRY_SHARED, well); video_more = well && may_direct;
    if (!well) want_own = 1;
    stage = SETTLED;
  } else {
    if (stage == SHARE_KNOWN && took[SHARED].n >= 100) { try_found(TRY_SHARED, 1); stage = SETTLED; }
    if (drawn_way == DIRECT && !direct_sure && took[DIRECT].n >= 100) { direct_sure = 1; try_found(TRY_DIRECT, 1); }
    if (took[drawn_way].n < 600) return;
    tell(drawn_way);
  }
  LOG("[draw] from one picture to the next: %u times up to 20 ms, %u up to 37, %u up to 54, %u up to 100, %u longer", gaps[0], gaps[1], gaps[2], gaps[3], gaps[4]);
  memset(took, 0, sizeof took); memset(gaps, 0, sizeof gaps);
}

void screen_swapped(void)
{
  static const u32 UP_TO[4] = { 20, 37, 54, 100 };     /* one, two and three beats of the display; more than 100 is a still picture, most of the time */
  if (!swap_due) return;
  swap_due = 0;
  u32 t = GetTickCount(), gap = t - shown_at, swap = t - drawn_at;
  int i = 0;
  took[drawn_way].n++; took[drawn_way].swap += swap;
  if (swap > took[drawn_way].swap_most) took[drawn_way].swap_most = swap;
  while (i < 4 && gap > UP_TO[i]) i++;
  if (shown_at) gaps[i]++;
  shown_at = t;
  next_way();
}

int screen_start(void)
{
  HANDLE dll = LoadLibraryW(L"libGLESv2.dll");
  if (!dll) { LOGE("[screen] libGLESv2.dll cannot be loaded, error %u", GetLastError()); return 0; }
#define X(ret, name, args) if (!(gl##name = GetProcAddressW(dll, L"gl" L## #name))) { LOGE("[screen] no gl%s", #name); return 0; }
  GL(X)
#undef X
  gl_finish = dll_function(dll, "glFinish");
  may_share = try_may(TRY_SHARED); may_direct = try_may(TRY_DIRECT);
#define X(ret, name, args) if (!(gl##name = GetProcAddressW(dll, L"gl" L## #name))) { LOG("[screen] no gl%s: no shared memory", #name); may_share = SHARE_NO; }
  GL_MORE(X)
#undef X
  video_more = may_share == SHARE_GOOD && may_direct;
  if (may_share == SHARE_GOOD) { stage = CHANGING; want_share = 1; way = old_way; }      /* an earlier start has found it to be faster */
  lock_init(&drawing);
  begun = 1;
  return 1;
}

static void screen_place(int x, int y, int w, int h, int rows) { pw = 0; px = x; py = y; ph = h; prows = rows; pw = w; }
void screen_hole(int x, int y, int r) { hr = 0; hx = x; hy = y; hr = r; }

static const char vertex_text[] =
  "attribute highp vec2 p; uniform highp vec2 part; varying highp vec2 v;"
  "void main() { v = vec2(p.x * 0.5 + 0.5, 1.0 - (p.y * 0.5 + 0.5) * part.y); gl_Position = vec4(p, 0.0, 1.0); }";
/* BT.601, 16 to 235. The hole has a program of its own: a shader that may leave dots out costs the graphics more, for every dot */
#define VARYING "uniform sampler2D y; uniform sampler2D c; varying highp vec2 v;"
#define HOLE "uniform highp vec3 hole;"
#define LEAVE_OUT "  if (distance(gl_FragCoord.xy, hole.xy) < hole.z) discard;"
#define COLOURS \
  "  l = (l - 0.0627) * 1.1644; d -= 0.502;" \
  "  gl_FragColor = vec4(l + 1.596 * d.y, l - 0.3918 * d.x - 0.813 * d.y, l + 2.0172 * d.x, 1.0);" \
  "}"
#define FROM_TWO "  mediump float l = texture2D(y, v).r; mediump vec2 d = texture2D(c, v).ra;"
static const char *const fragment_text[2] = { VARYING "void main() {" FROM_TWO COLOURS, VARYING HOLE "void main() {" LEAVE_OUT FROM_TWO COLOURS };
/* A shared picture is one texture whose dots are four bytes of the picture side by side: four brightnesses, or two pairs of colours, which lie behind the
 * brightnesses. So the graphics cannot mix neighbours by themselves: the colours are mixed here as they would do it, and the brightness is only good
 * dot for dot. 192: SHARE_ROW / 4. rows: of brightness, and of all. BYTES: how the four come out, in the order of the memory. */
#define SHARE_HEAD "uniform sampler2D y; uniform highp vec2 size; uniform highp vec2 rows; varying highp vec2 v;" \
  "mediump vec4 four(highp float at, highp float row) { return texture2D(y, vec2((at + 0.5) / 192.0, (row + 0.5) / rows.y)).BYTES; }" \
  "mediump vec2 pair(highp vec2 p) {" \
  "  p = clamp(p, vec2(0.0), size * 0.5 - 1.0);" \
  "  highp float at = floor(p.x * 0.5); mediump vec4 t = four(at, rows.x + p.y);" \
  "  return p.x - at * 2.0 < 0.5 ? t.xy : t.zw;" \
  "}"
#define FROM_ONE \
  "  highp vec2 spot = floor(v * size); highp float at = floor(spot.x * 0.25), k = spot.x - at * 4.0;" \
  "  mediump vec4 t = four(at, spot.y); mediump float l = k < 1.5 ? (k < 0.5 ? t.x : t.y) : (k < 2.5 ? t.z : t.w);" \
  "  highp vec2 p = spot * 0.5 - 0.25, p0 = floor(p); mediump vec2 f = p - p0;" \
  "  mediump vec2 d = mix(mix(pair(p0), pair(p0 + vec2(1.0, 0.0)), f.x), mix(pair(p0 + vec2(0.0, 1.0)), pair(p0 + vec2(1.0, 1.0)), f.x), f.y);"
#define SHARE_TEXTS(bytes) { "#define BYTES " bytes "\n" SHARE_HEAD "void main() {" FROM_ONE COLOURS, "#define BYTES " bytes "\n" SHARE_HEAD HOLE "void main() {" LEAVE_OUT FROM_ONE COLOURS }
static const char *const share_text[2][2] = { SHARE_TEXTS("bgra"), SHARE_TEXTS("rgba") };

static unsigned shader(unsigned kind, const char *text)
{
  static char why[256];
  int ok = 0;
  unsigned s = glCreateShader(kind);
  glShaderSource(s, 1, &text, 0);
  glCompileShader(s);
  glGetShaderiv(s, COMPILED, &ok);
  if (!ok) { glGetShaderInfoLog(s, sizeof why, 0, why); LOGE("[screen] shader: %s", why); }
  return ok ? s : 0;
}

static int make(drawer *d, const char *text)
{
  int ok = 0;
  unsigned v = shader(VERTEX, vertex_text), f = shader(FRAGMENT, text);
  if (!v || !f) { LOGE("[screen] a shader does not compile"); return 0; }
  unsigned p = glCreateProgram();
  glAttachShader(p, v);
  glAttachShader(p, f);
  glBindAttribLocation(p, 0, "p");
  glLinkProgram(p);
  glGetProgramiv(p, LINKED, &ok);
  if (!ok) { LOGE("[screen] the shaders do not link"); return 0; }
  glUseProgram(p);
  glUniform1i(glGetUniformLocation(p, "y"), 0);
  int c = glGetUniformLocation(p, "c");
  if (c >= 0) glUniform1i(c, 1);
  d->id = p; d->part = glGetUniformLocation(p, "part"); d->hole = glGetUniformLocation(p, "hole"); d->size = glGetUniformLocation(p, "size"); d->rows = glGetUniformLocation(p, "rows");
  return 1;
}

static const float corners[] = { -1, -1, 1, -1, -1, 1, 1, 1 };
static void whole_viewport(void)
{
  glBindBuffer(ARRAY_BUFFER, 0);
  glEnableVertexAttribArray(0);
  glVertexAttribPointer(0, 2, FLOAT, 0, 0, corners);
  glDrawArrays(TRIANGLE_STRIP, 0, 4);
}

/* ---- shared pictures, tried out before they are used: test pictures drawn where nobody sees them, by the very program, and every dot compared ---- */
enum { TEST_W = 748, TEST_H = 16 };
static int test_y(int x, int y, int n) { return 16 + (x * 13 + y * 29 + n * 57) % 220; }
static int test_c(int x, int y, int n) { return 64 + (x * 37 + y * 11 + n * 23) % 128; }      /* x: bytes, the first and the second of a pair in turn */
static int limited(int v) { return v < 0 ? 0 : v > 255 ? 255 : v; }
static int far(int a, int b) { return a > b ? a - b : b - a; }

/* what the texture has to show: TEST_H rows, and the colours of those with the row before them */
static u8 want_y[TEST_H][SHARE_ROW] __attribute__((aligned(16))), want_c[TEST_H / 2 + 1][SHARE_ROW] __attribute__((aligned(16)));

static void test_write(int which, int n)
{
  u8 *to = shared_memory(which);
  for (int y = 0; y < TEST_H; y++) { for (int x = 0; x < TEST_W; x++) want_y[y][x] = (u8)test_y(x, y, n); copy_large(to + y * SHARE_ROW, want_y[y], TEST_W); }
  for (int y = 0; y < TEST_H / 2; y++) { for (int x = 0; x < TEST_W; x++) want_c[y + 1][x] = (u8)test_c(x, y, n); copy_large(to + (SHARE_ROWS + y) * SHARE_ROW, want_c[y + 1], TEST_W); }
  memcpy(want_c[0], want_c[1], TEST_W);
  (void)*(volatile u8 *)(to + (SHARE_ROWS + TEST_H / 2 - 1) * SHARE_ROW);
}
static int test_colour(int x, int y, int second)       /* mixed of four pairs, 9 : 3 : 3 : 1, in 1/16 */
{
  int px = x / 2, py = y / 2 + 1, qx = x & 1 ? px + 1 : px - 1, qy = y & 1 ? py + 1 : py - 1;
  if (qx < 0 || qx >= TEST_W / 2) qx = px;
  if (qy > TEST_H / 2) qy = py;
  return 9 * want_c[py][px * 2 + second] + 3 * want_c[py][qx * 2 + second] + 3 * want_c[qy][px * 2 + second] + want_c[qy][qx * 2 + second] - 128 * 16;
}
/* draws the TEST_H rows above row `end` of a texture where nobody sees them, and says whether they came out as they should */
static int test_right(unsigned texture, int end, int rows, u8 *got)
{
  const float part[2] = { 1.0f, (float)TEST_H / (float)end }, size[2] = { TEST_W, (float)end }, of[2] = { (float)rows, (float)(rows * 3 / 2) };
  int wrong = 0, most = 0;
  glUseProgram(sharer[0].id);
  glUniform2fv(sharer[0].part, 1, part);
  glUniform2fv(sharer[0].size, 1, size);
  glUniform2fv(sharer[0].rows, 1, of);
  glBindTexture(TEXTURE_2D, texture);
  glViewport(0, 0, TEST_W, TEST_H);
  whole_viewport();
  memset(got, 0, TEST_W * TEST_H * 4);
  glReadPixels(0, 0, TEST_W, TEST_H, RGBA, UNSIGNED_BYTE, got);
  for (int y = 0; y < TEST_H; y++) for (int x = 0; x < TEST_W; x++) {
    const u8 *g = got + ((TEST_H - 1 - y) * TEST_W + x) * 4;      /* OpenGL counts from the bottom */
    int l = (want_y[y][x] - 16) * 298, u = test_colour(x, y, 0), v = test_colour(x, y, 1);
    int a = far(g[0], limited((l + 409 * v / 16) / 256)), b = far(g[1], limited((l - (100 * u + 208 * v) / 16) / 256)), c = far(g[2], limited((l + 516 * u / 16) / 256));
    if (b > a) a = b;
    if (c > a) a = c;
    if (a > 8) wrong++;
    if (a > most) most = a;
  }
  if (wrong) LOG("[shared] a test picture: %u of %u dots are wrong, by %d at most; the first is %u %u %u", wrong, TEST_W * TEST_H, most, got[(TEST_H - 1) * TEST_W * 4], got[(TEST_H - 1) * TEST_W * 4 + 1], got[(TEST_H - 1) * TEST_W * 4 + 2]);
  return !wrong;
}

static void plain_texture(unsigned *t)
{
  glGenTextures(1, t);
  glBindTexture(TEXTURE_2D, *t);
  glTexParameteri(TEXTURE_2D, MIN, NEAREST);
  glTexParameteri(TEXTURE_2D, MAG, NEAREST);
  glTexParameteri(TEXTURE_2D, WRAP_S, CLAMP);
  glTexParameteri(TEXTURE_2D, WRAP_T, CLAMP);
}
static struct { unsigned into, frame; int was; u8 *got; } aside;      /* where the test pictures are drawn */
static int aside_begin(void)
{
  if (!(aside.got = ihu_alloc(TEST_W * TEST_H * 4))) return 0;
  glGetIntegerv(FRAMEBUFFER_BINDING, &aside.was);
  plain_texture(&aside.into);
  glTexImage2D(TEXTURE_2D, 0, RGBA, TEST_W, TEST_H, 0, RGBA, UNSIGNED_BYTE, 0);
  glGenFramebuffers(1, &aside.frame);
  glBindFramebuffer(FRAMEBUFFER, aside.frame);
  glFramebufferTexture2D(FRAMEBUFFER, COLOUR_0, TEXTURE_2D, aside.into, 0);
  if (glCheckFramebufferStatus(FRAMEBUFFER) == COMPLETE) return 1;
  LOG("[shared] cannot be tried out");
  return 0;
}
static void aside_end(void)
{
  if (!aside.got) return;
  glBindFramebuffer(FRAMEBUFFER, (unsigned)aside.was);
  glDeleteFramebuffers(1, &aside.frame);
  glDeleteTextures(1, &aside.into);
  ihu_free(aside.got);
  aside.got = 0;
}
static unsigned old_errors(void) { unsigned e = 0; for (int i = 0; i < 10; i++) { unsigned k = glGetError(); if (!k) break; e = k; } return e; }

static int share_set_up(void)                          /* 1: from now on the decoder's pictures can go there */
{
  int good = 0;
  if (!shared_begin()) return 0;
  old_errors();
  glActiveTexture(TEXTURE0);
  for (int i = 0; i < SHARES; i++) { plain_texture(&shared_y[i]); glEGLImageTargetTexture2DOES(TEXTURE_2D, shared_image(i)); }
  unsigned e = old_errors();
  if (e) LOG("[shared] OpenGL does not take the images: error %x", e);
  else if (aside_begin()) for (int order = 0; order < 2 && !good; order++) {
    if (!make(&sharer[0], share_text[order][0])) break;
    test_write(0, 0);
    if (!test_right(shared_y[0], TEST_H, SHARE_ROWS, aside.got)) continue;
    good = 1;                                          /* the others, and the first with something else in it: is it read anew each time? */
    for (int i = 1; i <= SHARES && good; i++) { test_write(i % SHARES, i); good = test_right(shared_y[i % SHARES], TEST_H, SHARE_ROWS, aside.got); }
    if (good) good = make(&sharer[1], share_text[order][1]);
    if (good) LOG("[shared] the graphics read it as they should, order %d", order);
    break;
  }
  aside_end();
  e = old_errors();
  if (e) { LOG("[shared] OpenGL error %x", e); good = 0; }
  if (!good) {
    glDeleteTextures(SHARES, shared_y);
    if (gl_finish) gl_finish();
    shared_end();
  }
  return good;
}

/* ---- the decoder's own buffers ---- */
static void direct_drop(int with_gl)
{
  if (with_gl) { for (int i = 0; i < direct_n; i++) glDeleteTextures(1, &direct[i].texture); if (gl_finish) gl_finish(); }
  else for (int i = 0; i < direct_n && orphans < MOST_LENT; i++) orphan[orphans++] = direct[i].texture;
  for (int i = 0; i < direct_n; i++) { image_end(direct[i].image); direct[i].image = 0; direct[i].texture = 0; }
  if (direct_n) try_mark(TRY_DIRECT, 0);
  direct_n = 0;
}

static int direct_test(unsigned texture, const u8 *from)                 /* 1: read as it should be; 0: not; -1: this picture does not tell */
{
  int end = 0, most = 40, good = 0;
  for (int e = TEST_H; e <= direct_rows - 16; e += TEST_H) {      /* where most is to be seen */
    const u8 *row = from + (e - 13) * SHARE_ROW;
    int low = 255, high = 0;
    for (int x = 0; x < TEST_W; x += 5) { int v = row[x]; if (v < low) low = v; if (v > high) high = v; }
    if (high - low > most) { most = high - low; end = e; }
  }
  if (!end) return -1;
  for (int y = 0; y < TEST_H; y++) copy_large(want_y[y], from + (end - TEST_H + y) * SHARE_ROW, TEST_W);
  for (int y = 0; y <= TEST_H / 2; y++) { int r = end / 2 - TEST_H / 2 - 1 + y; copy_large(want_c[y], from + (direct_rows + (r < 0 ? 0 : r)) * SHARE_ROW, TEST_W); }
  if (aside_begin()) good = test_right(texture, end, direct_rows, aside.got);
  aside_end();
  return good && !old_errors();
}

static void direct_try(void)                           /* on the drawing thread, after a picture from shared memory: one step each time */
{
  static u32 done, number;
  static int looks;
  u8 *data[MOST_LENT];
  u32 t = GetTickCount(), is = 0;
  int rows = 0, n = video_buffers(data, &rows, &is), good;
  if (!n || is == done) return;
  if (!direct_n) {
    old_errors();
    if (!direct_sure) try_mark(TRY_DIRECT, 1);         /* known since this start: a power cut later on says nothing against it */
    glActiveTexture(TEXTURE0);
    direct_rows = rows; number = is; looks = 0;
    for (int i = 0; i < n; i++) {
      if (!(direct[i].image = image_make((u32)data[i], rows * 3 / 2))) break;
      direct_n = i + 1;
      plain_texture(&direct[i].texture);
      glEGLImageTargetTexture2DOES(TEXTURE_2D, direct[i].image);
    }
    unsigned e = old_errors();
    if (direct_n == n && !e) { LOG("[shared] %d textures of the decoder's own buffers, after %u ms", n, GetTickCount() - t); video_lend(LEND_ONE, number); return; }
    LOG("[shared] the decoder's own buffers cannot be textures: %d of %d, OpenGL error %x", direct_n, n, e);
    good = 0;
  } else {
    int k = video_held();
    if (k < 0 || k >= direct_n) return;
    good = direct_test(direct[k].texture, data[k]);
    if (good < 0 && ++looks < 600) { video_lend(LEND_ONE, number); return; }
    LOG("[shared] the decoder's own buffers: %s, after %u ms", good > 0 ? "read as they should be, used from now on" : good ? "no picture that tells" : "not used", GetTickCount() - t);
  }
  done = is;
  if (good > 0) { video_lend(LEND_ALL, number); return; }
  video_lend(LEND_NONE, number);
  direct_drop(1);
  try_mark(TRY_DIRECT, 0);
  if (!good) video_more = 0;
}

void screen_buffers_gone(void)
{
  if (!begun) return;
  lock_in(&drawing); int any = direct_n; lock_out(&drawing);
  if (!any) return;
  gone = 1;
  if (video_came) video_came();                        /* so that there is a drawing */
  for (int i = 0; i < 25 && gone && !closed; i++) Sleep(10);
  if (gone) Sleep(50);                                 /* nothing is drawn, as when the page is not on the screen: what was, is done by then */
  lock_in(&drawing); direct_drop(0); gone = 0; lock_out(&drawing);
}

static int set_up(void)
{
  if (!make(&program[0], fragment_text[0]) || !make(&program[1], fragment_text[1])) return -1;
  for (int i = 0; i < SETS * 2; i++) {
    unsigned t;
    glGenTextures(1, &t);
    if (i & 1) set[i / 2].c = t; else set[i / 2].y = t;
    glBindTexture(TEXTURE_2D, t);
    glTexParameteri(TEXTURE_2D, MIN, LINEAR);
    glTexParameteri(TEXTURE_2D, MAG, LINEAR);
    glTexParameteri(TEXTURE_2D, WRAP_S, CLAMP);
    glTexParameteri(TEXTURE_2D, WRAP_T, CLAMP);
  }
  LOG("[screen] set up, OpenGL error %u", glGetError());
  return 1;
}

static int last_which, hold;                           /* see draw() */
static void change_over(int rect_ok)                   /* between two pictures, on the drawing thread */
{
  if (want_share) {
    u32 t = GetTickCount();
    int ok = rect_ok && share_set_up();
    LOG("[shared] %s, after %u ms", ok ? "begins" : "not used", GetTickCount() - t);
    want_share = 0;
    if (ok) {
      u8 *to[SHARES];
      for (int i = 0; i < SHARES; i++) to[i] = shared_memory(i);
      hold = 1;
      video_share(to, SHARE_ROW, SHARE_ROWS);
      memset(took, 0, sizeof took); memset(gaps, 0, sizeof gaps);
      way = SHARED;
      stage = may_share == SHARE_GOOD ? SHARE_KNOWN : SHARE_TRIED;
    } else { stage = pictures_shown ? SETTLED : TRYING; way = pictures_shown ? old_way : ONE; }
  }
  if (want_own) {
    u8 *data[MOST_LENT];
    int rows;
    u32 number;
    if (video_buffers(data, &rows, &number)) video_lend(LEND_NONE, number);
    video_more = 0;
    want_own = 0; stage = SETTLED; way = old_way;
    hold = last_which < SHARES;                        /* the decoder writes in its own again */
    video_share(0, 0, 0);
  }
}

static void draw(void)
{
  static const unsigned switches[] = { BLEND, DEPTH, SCISSOR, CULL, STENCIL };
  static u32 told, slow;
  static int last_w, last_h;
  int fresh = 0, w = pw, h = ph, rows = prows, cw = 0, ch = 0, which = -1, view[4], prog, buffer, unit, bound, bound1, attrib, align;
  unsigned char on[5];
  const u8 *uv = 0;
  if (gone) { direct_drop(1); hold = 0; gone = 0; }
  if (orphans) { glDeleteTextures(orphans, orphan); orphans = 0; }
  if (state < 0 || w <= 0 || h <= 0) return;
  const u8 *luma = video_take(&uv, &cw, &ch, &fresh, &which);
  if (luma) hold = 0;
  else if (hold && last_w) { cw = last_w; ch = last_h; which = last_which; }      /* just changed over: the last picture until the next one comes */
  else return;
  last_w = cw; last_h = ch; last_which = which;
  const int way_now = which >= SHARES ? DIRECT : which >= 0 ? SHARED : way == SHARED ? old_way : way;
  u32 t = GetTickCount(), given = t, waited = 0;
  if (fresh) { drawn_way = way_now; took[way_now].wait += video_waited(); swap_due = 0; }

  glGetIntegerv(VIEWPORT, view);
  glGetIntegerv(PROGRAM, &prog);
  glGetIntegerv(ARRAY_BINDING, &buffer);
  glGetIntegerv(ACTIVE, &unit);
  glGetIntegerv(ALIGNMENT, &align);
  glActiveTexture(TEXTURE0 + 1);
  glGetIntegerv(TEX_BINDING, &bound1);
  glActiveTexture(TEXTURE0);
  glGetIntegerv(TEX_BINDING, &bound);
  glGetVertexAttribiv(0, ATTRIB_ENABLED, &attrib);
  for (int i = 0; i < 5; i++) if ((on[i] = glIsEnabled(switches[i]))) glDisable(switches[i]);

  int first = !state;
  if (first) state = set_up();
  if (state > 0) {
    int holed = hr > 0;
    const drawer *d = which >= 0 ? &sharer[holed] : &program[holed];
    glUseProgram(d->id);
    glPixelStorei(ALIGNMENT, 4);
    if (which >= 0) {
      const float size[2] = { (float)cw, (float)ch }, of[2] = { (float)(which >= SHARES ? direct_rows : SHARE_ROWS), (float)((which >= SHARES ? direct_rows : SHARE_ROWS) * 3 / 2) };
      glUniform2fv(d->size, 1, size);
      glUniform2fv(d->rows, 1, of);
      glActiveTexture(TEXTURE0);
      glBindTexture(TEXTURE_2D, which >= SHARES ? direct[which - SHARES].texture : shared_y[which]);
    } else {
      if (fresh && way_now != ONE) in_set = (in_set + 1) % SETS;
      int s = in_set, news = luma && (cw != set[s].w || ch != set[s].h);
      glActiveTexture(TEXTURE0 + 1);
      glBindTexture(TEXTURE_2D, set[s].c);
      if (news) glTexImage2D(TEXTURE_2D, 0, LUMINANCE_ALPHA, cw / 2, ch / 2, 0, LUMINANCE_ALPHA, UNSIGNED_BYTE, uv);
      else if (fresh) glTexSubImage2D(TEXTURE_2D, 0, 0, 0, cw / 2, ch / 2, LUMINANCE_ALPHA, UNSIGNED_BYTE, uv);
      glActiveTexture(TEXTURE0);
      glBindTexture(TEXTURE_2D, set[s].y);
      if (news) glTexImage2D(TEXTURE_2D, 0, LUMINANCE, cw, ch, 0, LUMINANCE, UNSIGNED_BYTE, luma);
      else if (fresh) glTexSubImage2D(TEXTURE_2D, 0, 0, 0, cw, ch, LUMINANCE, UNSIGNED_BYTE, luma);
      if (news) { set[s].w = cw; set[s].h = ch; LOG("[screen] textures of %dx%d, OpenGL error %u", cw, ch, glGetError()); }
    }
    given = GetTickCount();
    const float part[2] = { 1.0f, rows > 0 && rows < ch ? (float)rows / (float)ch : 1.0f };
    glUniform2fv(d->part, 1, part);
    if (holed) {
      const float hole[3] = { (float)hx, (float)(view[3] - hy), (float)hr };
      glUniform3fv(d->hole, 1, hole);
    }
    glViewport(px, view[3] - py - h, w, h);            /* OpenGL counts from the bottom */
    whole_viewport();
    if (fresh && way_now == WAITED && gl_finish) { waited = GetTickCount(); gl_finish(); waited = GetTickCount() - waited; took[way_now].finish += waited; }
    if (fresh) { screen_drawn++; video_drawn(); }
    if (first) LOG("[screen] first picture drawn at %d,%d %dx%d, window %dx%d, OpenGL error %u", px, py, w, h, view[2], view[3], glGetError());
    int exact = w == cw && h == (rows > 0 && rows < ch ? rows : ch);      /* dot for dot */
    if (which >= 0 && !exact && !want_own) { LOG("[shared] the picture is shown %dx%d instead of %dx%d: the other way", w, h, cw, ch); want_own = 1; }
    if (want_share || want_own) change_over(exact);
    else if (fresh && way_now == SHARED && stage == SETTLED) direct_try();
  }

  if (!attrib) glDisableVertexAttribArray(0);
  for (int i = 0; i < 5; i++) if (on[i]) glEnable(switches[i]);
  glPixelStorei(ALIGNMENT, align);
  glActiveTexture(TEXTURE0 + 1);
  glBindTexture(TEXTURE_2D, (unsigned)bound1);
  glActiveTexture(TEXTURE0);
  glBindTexture(TEXTURE_2D, (unsigned)bound);
  glActiveTexture((unsigned)unit);
  glBindBuffer(ARRAY_BUFFER, (unsigned)buffer);
  glUseProgram((unsigned)prog);
  glViewport(view[0], view[1], view[2], view[3]);
  u32 end = GetTickCount();
  if (fresh && state > 0) {
    u32 give = given - t;
    took[way_now].give += give; took[way_now].draw += end - given - waited;
    if (give > took[way_now].give_most) took[way_now].give_most = give;
    drawn_at = end; swap_due = 1;
  }
  t = end - t;
  if (t > 25) slow++;
  if (++told == 600) { LOGD("[screen] of 600 pictures %u took more than 25 ms to hand to OpenGL", slow); told = slow = 0; }
}

void screen_draw(void)
{
  if (!begun) return;
  lock_in(&drawing);
  if (!closed) draw();
  lock_out(&drawing);
}
void screen_end(void)                                  /* the app ends: the shared memory goes back to the unit, once nobody uses it */
{
  if (!begun) return;
  u8 *data[MOST_LENT];
  int rows;
  u32 number;
  lock_in(&drawing);
  closed = 1;
  if (video_buffers(data, &rows, &number)) video_lend(LEND_NONE, number);
  video_share(0, 0, 0);
  lock_out(&drawing);
  for (int i = 0; i < 50 && video_writes(); i++) Sleep(4);
  if (way != SHARED && !shared_image(0) && !direct_n) return;
  Sleep(50);                                           /* the graphics may be reading the last one still */
  lock_in(&drawing); direct_drop(0); lock_out(&drawing);
  shared_end();
}

int carplay_place(int place, int x, int y, int w, int h)
{
  int cw = carplay_w, ch = carplay_h;                  /* the other thread takes carplay_w away first */
  carplay_on(place);
  if (carplay_plane) return place == PLACE_FULL && carplay_live == LIVE_YES && cw;      /* the unit draws it, where carplay.c says; nothing here */
  if (place == PLACE_NONE || carplay_live != LIVE_YES || !cw || w <= 0 || h <= 0) { screen_place(0, 0, 0, 0, 0); return 0; }
  if (place == PLACE_FULL) { screen_place(carplay_x, carplay_y, cw, ch, 0); return 1; }
  int rows = (int)((u32)(h * cw) / (u32)w);
  if (rows > ch) { rows = ch; h = (int)((u32)(w * ch) / (u32)cw); }
  screen_place(x, y, w, h, rows);
  return 1;
}
