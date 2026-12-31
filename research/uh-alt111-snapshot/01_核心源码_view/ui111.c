/* ui111.c - WinCE/Qt glue between Lysview and the pure-C 111 host coordinator (alt111_host.c).
 *
 * Responsibilities only:
 *  - resolve coredll/toolhelp/WS2 symbols dynamically (no new static EXE imports);
 *  - bind Alt111Ops to real process snapshot, RPM/WPM, VirtualAllocEx and non-blocking TCP sockets;
 *  - feed decrypted 111 H.264 into the second decoder instance (vid2_* from video_second.c);
 *  - run a single background worker thread (4 ms cadence) and expose thread-safe read-only Chinese
 *    readout lines for the on-screen panel plus the DIM plane mode query used by dim_plane_worker.
 *
 * Never writes any file. Optional read-only overrides in data folder:
 *   dim-111.off : if present, independent 111 is disabled (legacy/original plane behavior, zero writes to DiPO).
 *   dim-111.url : optional UTF-8 map URL override for initialURL/showUI (default ALT111_URL_STR when absent).
 */
#include "unit.h"
#include "alt111_host.h"
#include <string.h>

/* ---- Toolhelp32 structures: exact Windows CE ABI (sizes and field offsets verified against components.c) ---- */
typedef struct {
  u32 size, usage, id, heap, module, threads, parent;
  long priority;
  u32 flags;
  wchar_t exe[260];
  u32 base, key;
} ui_proc_ent;
typedef char ui_proc_ent_sz_check[(sizeof(ui_proc_ent) == 564) ? 1 : -1];
typedef char ui_proc_exe_off_check[(__builtin_offsetof(ui_proc_ent, exe) == 36) ? 1 : -1];

typedef struct {
  u32 size, module_id, process_id, global_use, process_use, base, base_size, module;
  wchar_t name[256], path[260];
} ui_mod_ent;
typedef char ui_mod_ent_sz_check[(sizeof(ui_mod_ent) == 1064) ? 1 : -1];
typedef char ui_mod_ent_base_off_check[(__builtin_offsetof(ui_mod_ent, base) == 20) ? 1 : -1];
typedef char ui_mod_ent_name_off_check[(__builtin_offsetof(ui_mod_ent, name) == 32) ? 1 : -1];

typedef HANDLE (*snap_fn)(u32, u32);
typedef BOOL (*close_snap_fn)(HANDLE);
typedef BOOL (*proc_iter_fn)(HANDLE, ui_proc_ent *);
typedef BOOL (*mod_iter_fn)(HANDLE, ui_mod_ent *);

static snap_fn s_snap;
static close_snap_fn s_close_snap;
static proc_iter_fn s_proc_first, s_proc_next;
static mod_iter_fn s_mod_first, s_mod_next;

static HANDLE (*w_open_process)(DWORD, BOOL, DWORD);
static BOOL (*w_read_mem)(HANDLE, const void *, void *, DWORD, DWORD *);
static BOOL (*w_write_mem)(HANDLE, void *, const void *, DWORD, DWORD *);
static void *(*w_alloc_ex)(HANDLE, void *, DWORD, DWORD, DWORD);
static BOOL (*w_free_ex)(HANDLE, void *, DWORD, DWORD);
static BOOL (*w_flush_ic)(HANDLE, const void *, DWORD);

static void ensure_toolhelp(void)
{
  if (s_snap) return;
  HANDLE t = dll_load("toolhelp.dll");
  if (!t) return;
  s_snap = (snap_fn)dll_function(t, "CreateToolhelp32Snapshot");
  s_close_snap = (close_snap_fn)dll_function(t, "CloseToolhelp32Snapshot");
  s_proc_first = (proc_iter_fn)dll_function(t, "Process32First");
  s_proc_next = (proc_iter_fn)dll_function(t, "Process32Next");
  s_mod_first = (mod_iter_fn)dll_function(t, "Module32First");
  s_mod_next = (mod_iter_fn)dll_function(t, "Module32Next");
  if (!s_close_snap) s_close_snap = (close_snap_fn)CloseHandle;
}

static void ensure_proc_api(void)
{
  if (w_open_process) return;
  HANDLE c = dll_load("coredll.dll");
  if (!c) return;
  w_open_process = (HANDLE (*)(DWORD, BOOL, DWORD))dll_function(c, "OpenProcess");
  w_read_mem = (BOOL (*)(HANDLE, const void *, void *, DWORD, DWORD *))dll_function(c, "ReadProcessMemory");
  w_write_mem = (BOOL (*)(HANDLE, void *, const void *, DWORD, DWORD *))dll_function(c, "WriteProcessMemory");
  w_alloc_ex = (void *(*)(HANDLE, void *, DWORD, DWORD, DWORD))dll_function(c, "VirtualAllocEx");
  w_free_ex = (BOOL (*)(HANDLE, void *, DWORD, DWORD))dll_function(c, "VirtualFreeEx");
  w_flush_ic = (BOOL (*)(HANDLE, const void *, DWORD))dll_function(c, "FlushInstructionCache");
}

static int ci_eq_a_w(const char *a, const wchar_t *b)
{
  while (*a && *b) {
    int x = (unsigned char)*a++, y = *b++;
    if (x >= 'A' && x <= 'Z') x += 32;
    if (y >= L'A' && y <= L'Z') y += 32;
    if (x != y) return 0;
  }
  return *a == *b;
}

/* ---- Winsock 2 on WS2.dll (all names verified present in the car's WS2.dll via DipoClient imports) ---- */
typedef struct {
  short sin_family;
  u16 sin_port;
  u32 sin_addr;
  char sin_zero[8];
} ui_sockaddr_in;                       /* 16 bytes on Windows CE */

#define UI_INVALID_SOCK 0xFFFFFFFFu
#define UI_AF_INET 2
#define UI_SOCK_STREAM 1
#define UI_IPPROTO_TCP 6
#define UI_FIONBIO 0x8004667Eu
#define UI_WSAEWOULDBLOCK 10035
#define UI_WSAEINPROGRESS 10036
#define UI_WSAEINTR 10004

static int (*w_socket)(int, int, int);
static int (*w_bind)(int, const ui_sockaddr_in *, int);
static int (*w_listen)(int, int);
static int (*w_accept)(int, ui_sockaddr_in *, int *);
static int (*w_recv)(int, char *, int, int);
static int (*w_closesocket)(int);
static int (*w_shutdown)(int, int);
static int (*w_ioctlsocket)(int, long, u32 *);
static int (*w_getsockname)(int, ui_sockaddr_in *, int *);
static int (*w_getlasterror)(void);
static u16 (*w_htons)(u16);
static int s_wsa_started;

static int ensure_ws(void)
{
  if (!s_wsa_started) {
    HANDLE w = dll_load("WS2.dll");
    if (!w) return 0;
    int (*wsa_startup)(u16, void *) = (int (*)(u16, void *))dll_function(w, "WSAStartup");
    if (!wsa_startup) return 0;
    static u8 wsadata[512];             /* WSADATA on WinCE ARM is ~400 bytes */
    memset(wsadata, 0, sizeof wsadata);
    if (wsa_startup(0x0202, wsadata) != 0) return 0;
    w_socket = (int (*)(int, int, int))dll_function(w, "socket");
    w_bind = (int (*)(int, const ui_sockaddr_in *, int))dll_function(w, "bind");
    w_listen = (int (*)(int, int))dll_function(w, "listen");
    w_accept = (int (*)(int, ui_sockaddr_in *, int *))dll_function(w, "accept");
    w_recv = (int (*)(int, char *, int, int))dll_function(w, "recv");
    w_closesocket = (int (*)(int))dll_function(w, "closesocket");
    w_shutdown = (int (*)(int, int))dll_function(w, "shutdown");
    w_ioctlsocket = (int (*)(int, long, u32 *))dll_function(w, "ioctlsocket");
    w_getsockname = (int (*)(int, ui_sockaddr_in *, int *))dll_function(w, "getsockname");
    w_getlasterror = (int (*)(void))dll_function(w, "WSAGetLastError");
    w_htons = (u16 (*)(u16))dll_function(w, "htons");
    if (!w_socket || !w_bind || !w_listen || !w_accept || !w_recv || !w_closesocket ||
        !w_ioctlsocket || !w_getsockname || !w_getlasterror || !w_htons) return 0;
    s_wsa_started = 1;
  }
  return 1;
}

/* Small positive fd table with generation tags so stale fds can never close a newer socket. */
typedef struct { u32 s; u16 gen; } ui_sock_slot;
static ui_sock_slot sock_tab[64];       /* indices 1..63 used; s == UI_INVALID_SOCK (0) marks free below */

static u32 sock_from_fd(int fd)
{
  if (fd <= 0) return UI_INVALID_SOCK;
  u32 idx = (u32)fd & 0xFFu;
  if (idx < 1 || idx > 63) return UI_INVALID_SOCK;
  ui_sock_slot *sl = &sock_tab[idx];
  if (!sl->s || sl->s == UI_INVALID_SOCK) return UI_INVALID_SOCK;
  u32 expect = ((u32)sl->gen << 8) | idx;
  return (u32)fd == expect ? sl->s : UI_INVALID_SOCK;
}

static int fd_from_sock(u32 s)
{
  if (!s || s == UI_INVALID_SOCK) return -1;
  for (u32 i = 1; i < 64; i++) {
    if (sock_tab[i].s == UI_INVALID_SOCK || sock_tab[i].s == 0) {
      u16 g = (u16)(sock_tab[i].gen + 1u);
      if (!g) g = 1;
      sock_tab[i].gen = g;
      sock_tab[i].s = s;
      return (int)(((u32)g << 8) | i);
    }
  }
  w_closesocket((int)s);
  return -1;
}

static void set_nonblock(u32 s)
{
  u32 one = 1;
  w_ioctlsocket((int)s, (long)UI_FIONBIO, &one);
}

/* ---- Alt111Ops callbacks (ctx unused) ---- */
static uint32_t op_now(void *ctx) { (void)ctx; return (uint32_t)GetTickCount(); }
static void op_sleep(void *ctx, uint32_t ms) { (void)ctx; Sleep((u32)ms); }
static void *op_alloc(void *ctx, uint32_t size) { (void)ctx; return ihu_alloc(size); }
static void op_free(void *ctx, void *p) { (void)ctx; if (p) ihu_free(p); }

static int op_feature_on(void *ctx)
{
  (void)ctx;
  wchar_t p[320];
  wsprintfW(p, L"%sdim-111.off", g_data);
  return ihu_file_exists(p) ? 0 : 1;
}

static int op_cp_online(void *ctx)
{
  (void)ctx;
  return carplay_link == LINK_PHONE ? 1 : 0;
}

static int op_interrupt(void *ctx)
{
  (void)ctx;
  return (carplay_interrupt_active() || plane_user_paused()) ? 1 : 0;
}

static char custom_url_ascii[192];

static void op_custom_url(void *ctx, char *buf, uint32_t cap)
{
  (void)ctx;
  if (!buf || !cap) return;
  uint32_t i = 0;
  for (; i + 1 < cap && custom_url_ascii[i]; i++) buf[i] = custom_url_ascii[i];
  buf[i] = 0;
}

static uint32_t op_find_pid(void *ctx, const char *exe_name)
{
  (void)ctx;
  ensure_toolhelp();
  if (!s_snap || !s_proc_first || !s_proc_next || !s_close_snap || !exe_name) return 0;
  HANDLE hp = s_snap(0x02u | 0x40000000u, 0);
  if (!hp || hp == INVALID_HANDLE_VALUE) return 0;
  uint32_t found = 0;
  ui_proc_ent p;
  memset(&p, 0, sizeof p); p.size = (u32)sizeof p;
  for (int ok = s_proc_first(hp, &p); ok; ) {
    p.exe[259] = 0;
    if (p.id && ci_eq_a_w(exe_name, p.exe)) { found = p.id; break; }
    memset(&p, 0, sizeof p); p.size = (u32)sizeof p;
    ok = s_proc_next(hp, &p);
  }
  s_close_snap(hp);
  return found;
}

static uint32_t op_find_module(void *ctx, uint32_t pid, const char *mod_name)
{
  (void)ctx;
  ensure_toolhelp();
  if (!s_snap || !s_mod_first || !s_mod_next || !s_close_snap || !pid || !mod_name) return 0;
  HANDLE hm = s_snap(0x08u | 0x80000000u, pid);          /* TH32CS_SNAPMODULE | TH32CS_GETALLMODS (not 0x10) */
  if (!hm || hm == INVALID_HANDLE_VALUE) return 0;
  uint32_t found = 0;
  ui_mod_ent m;
  /* m.base (modBaseAddr, offset 20) is explicitly zeroed before EVERY snapshot call. */
  memset(&m, 0, sizeof m); m.size = (u32)sizeof m;
  for (int ok = s_mod_first(hm, &m); ok; ) {
    m.name[255] = 0;
    if (m.base && ci_eq_a_w(mod_name, m.name)) { found = m.base; break; }
    memset(&m, 0, sizeof m); m.size = (u32)sizeof m;
    ok = s_mod_next(hm, &m);
  }
  s_close_snap(hm);
  return found;
}

static void *op_open_proc(void *ctx, uint32_t pid)
{
  (void)ctx;
  ensure_proc_api();
  if (!w_open_process) return 0;
  HANDLE hp = w_open_process(0x1F0FFFu, 0, pid);
  if (!hp && w_open_process) hp = w_open_process(0, 0, pid);
  return hp;
}

static void op_close_proc(void *ctx, void *h)
{
  (void)ctx;
  if (h) CloseHandle(h);
}

static int op_read_remote(void *ctx, void *hp, uint32_t addr, void *dst, uint32_t n)
{
  (void)ctx;
  ensure_proc_api();
  DWORD got = 0;
  if (!w_read_mem || !hp || !dst || !n) return 0;
  return w_read_mem(hp, (const void *)(size_t)addr, dst, n, &got) && got == n ? 1 : 0;
}

static int op_write_remote(void *ctx, void *hp, uint32_t addr, const void *src, uint32_t n)
{
  (void)ctx;
  ensure_proc_api();
  DWORD put = 0;
  if (!w_write_mem || !hp || !src || !n) return 0;
  return w_write_mem(hp, (void *)(size_t)addr, src, n, &put) && put == n ? 1 : 0;
}

static uint32_t op_alloc_remote(void *ctx, void *hp, uint32_t hint_addr, uint32_t size)
{
  (void)ctx;
  ensure_proc_api();
  if (!w_alloc_ex || !hp) return 0;
  void *p = w_alloc_ex(hp, (void *)(size_t)hint_addr, size, 0x3000u /* MEM_COMMIT|MEM_RESERVE */, 0x40u /* PAGE_EXECUTE_READWRITE */);
  return (uint32_t)(size_t)p;
}

static void op_free_remote(void *ctx, void *hp, uint32_t addr)
{
  (void)ctx;
  ensure_proc_api();
  if (w_free_ex && hp && addr) w_free_ex(hp, (void *)(size_t)addr, 0, 0x8000u /* MEM_RELEASE */);
}

static void op_flush_remote(void *ctx, void *hp, uint32_t addr, uint32_t size)
{
  (void)ctx;
  ensure_proc_api();
  if (w_flush_ic && hp && addr && size) w_flush_ic(hp, (const void *)(size_t)addr, size);
}

/* ---- non-blocking TCP over WS2.dll ---- */
static int op_tcp_listen(void *ctx, uint32_t *out_port)
{
  (void)ctx;
  if (out_port) *out_port = 0;
  if (!ensure_ws()) return -1;
  u32 s = (u32)w_socket(UI_AF_INET, UI_SOCK_STREAM, UI_IPPROTO_TCP);
  if (s == UI_INVALID_SOCK || s == 0) return -1;
  ui_sockaddr_in sa;
  memset(&sa, 0, sizeof sa);
  sa.sin_family = UI_AF_INET;
  sa.sin_addr = 0;                                  /* INADDR_ANY */
  sa.sin_port = w_htons(0);                         /* let Winsock pick a free ephemeral port */
  if (w_bind((int)s, &sa, (int)sizeof sa) != 0 || w_listen((int)s, 4) != 0) {
    w_closesocket((int)s);
    return -1;
  }
  set_nonblock(s);
  u16 port = 0;
  int salen = 16;
  if (w_getsockname((int)s, &sa, &salen) == 0) {
    u16 np = sa.sin_port;
    port = (u16)((np << 8) | (np >> 8));            /* network byte order -> host */
  }
  if (!port) { w_closesocket((int)s); return -1; }
  int fd = fd_from_sock(s);
  if (fd <= 0) return -1;
  if (out_port) *out_port = (uint32_t)port;
  return fd;
}

static int op_tcp_accept(void *ctx, int lfd)
{
  (void)ctx;
  if (!ensure_ws() || lfd <= 0) return -1;
  u32 ls = sock_from_fd(lfd);
  if (ls == UI_INVALID_SOCK) return -1;
  u32 s = (u32)w_accept((int)ls, 0, 0);
  if (s == UI_INVALID_SOCK || s == 0) return -1;
  set_nonblock(s);
  return fd_from_sock(s);
}

static int op_tcp_recv(void *ctx, int fd, uint8_t *buf, uint32_t cap)
{
  (void)ctx;
  if (!ensure_ws() || fd <= 0 || !buf || !cap) return -1;
  u32 s = sock_from_fd(fd);
  if (s == UI_INVALID_SOCK) return -1;
  int n = w_recv((int)s, (char *)buf, (int)cap, 0);
  if (n > 0) return n;
  if (n == 0) return -1;                            /* peer closed gracefully */
  int err = w_getlasterror ? w_getlasterror() : 0;
  if (err == UI_WSAEWOULDBLOCK || err == UI_WSAEINPROGRESS || err == UI_WSAEINTR) return 0;
  return -1;                                        /* connection reset / closed */
}

static void op_tcp_close(void *ctx, int fd)
{
  (void)ctx;
  if (fd <= 0) return;
  u32 idx = (u32)fd & 0xFFu;
  if (idx < 1 || idx > 63) return;
  ui_sock_slot *sl = &sock_tab[idx];
  u32 expect = ((u32)sl->gen << 8) | idx;
  if ((u32)fd != expect || !sl->s || sl->s == UI_INVALID_SOCK) return;
  u32 s = sl->s;
  sl->s = UI_INVALID_SOCK;
  if (ensure_ws()) {
    if (w_shutdown) w_shutdown((int)s, 2);
    if (w_closesocket) w_closesocket((int)s);
  }
}

/* ---- second H.264 decoder instance (vid2_*, compiled in video_second.c) ---- */
static void op_dec_start(void *ctx, int w, int h)
{
  (void)ctx;
  if (w < 32 || h < 32 || w > 1920 || h > 1080) { w = 640; h = 480; }
  vid2_video_start(w, h, 0, 0, w, h);
}
static void op_dec_stop(void *ctx) { (void)ctx; vid2_video_stop(); }
static int op_dec_push(void *ctx, const uint8_t *p, uint32_t n, uint32_t ts_ms, int is_config)
{
  (void)ctx;
  if (!p || !n || n > (2u * 1024u * 1024u)) return 0;
  if (vid2_video_room() <= 0) return 0;
  vid2_video_push((const u8 *)p, (u32)n, ts_ms, is_config);
  return 1;
}
static uint32_t op_dec_pictures(void *ctx) { (void)ctx; return (uint32_t)vid2_video_pictures; }
static int op_dec_failed(void *ctx) { (void)ctx; return vid2_video_failed; }

/* ---- lifecycle, seqlock-protected status snapshot and readout strings ---- */
static Alt111Host *g_h;
static HANDLE ui111_thread;
static volatile u32 ui_seq;             /* even = stable, odd = writer in progress */
static Alt111Status ui_snap;
static Alt111Status ui_last_good;
static volatile int ui111_ready;
static volatile int ui111_exited;
static volatile int ui111_ui_enabled = 1;

static void load_url_file(void)
{
  memset(custom_url_ascii, 0, sizeof custom_url_ascii);
  wchar_t path[320];
  wsprintfW(path, L"%sdim-111.url", g_data);
  if (!ihu_file_exists(path)) return;
  DWORD n = 0;
  char *t = (char *)ihu_read_file(path, &n);
  if (!t) return;
  uint32_t o = 0;
  for (DWORD i = 0; i < n && o < sizeof(custom_url_ascii) - 1; i++) {
    unsigned char c = (unsigned char)t[i];
    if (c == '\r' || c == '\n') break;
    if (c >= 0x20 && c < 0x7F) custom_url_ascii[o++] = (char)c;
  }
  custom_url_ascii[o] = 0;
  ihu_free(t);
  /* Only accept plausible maps/carplay URLs, otherwise fall back to default. */
  if (o < 12 || memcmp(custom_url_ascii, "maps:", 5) != 0) custom_url_ascii[0] = 0;
}

static void publish_snap(void)
{
  Alt111Status s;
  if (!g_h) return;
  alt111_host_snapshot(g_h, &s);
  ui_seq++;
  __sync_synchronize();
  memcpy(&ui_snap, &s, sizeof s);
  ui_last_good = s;
  __sync_synchronize();
  ui_seq++;
}

static void read_snap(Alt111Status *out)
{
  for (int i = 0; i < 4; i++) {
    u32 a = ui_seq;
    if (a & 1u) { for (volatile int k = 0; k < 64; k++) {} continue; }
    __sync_synchronize();
    memcpy(out, &ui_snap, sizeof *out);
    __sync_synchronize();
    u32 b = ui_seq;
    if (a == b && !(b & 1u)) return;
  }
  memcpy(out, &ui_last_good, sizeof *out);
}

static DWORD ui111_worker(void *arg)
{
  (void)arg;
  while (g_h && !g_h->stop_flag) {
    alt111_host_step(g_h);
    publish_snap();
    Sleep(4);
  }
  ui111_ready = 0;
  ui111_exited = 1;
  return 0;
}

int ui111_user_enabled(void)
{
  return ui111_ui_enabled ? 1 : 0;
}

void ui111_set_user_enabled(int on)
{
  ui111_ui_enabled = on ? 1 : 0;
  if (g_h && g_h->injected) alt111_host_set_enabled(g_h, on ? 1 : 0);
}

static void free_host_bufs(void)
{
  if (!g_h) return;
  if (g_h->pbuf) { g_h->ops.heap_free(g_h->ops.ctx, g_h->pbuf); g_h->pbuf = 0; }
  if (g_h->wbuf) { g_h->ops.heap_free(g_h->ops.ctx, g_h->wbuf); g_h->wbuf = 0; }
  if (g_h->rx_buf) { g_h->ops.heap_free(g_h->ops.ctx, g_h->rx_buf); g_h->rx_buf = 0; }
  if (g_h->blob_work) { g_h->ops.heap_free(g_h->ops.ctx, g_h->blob_work); g_h->blob_work = 0; }
}

void ui111_start(void)
{
  if (ui111_thread || g_h) return;
  g_h = (Alt111Host *)ihu_alloc(sizeof(Alt111Host));
  if (!g_h) return;
  memset(g_h, 0, sizeof *g_h);
  Alt111Ops ops;
  memset(&ops, 0, sizeof ops);
  ops.ctx = 0;
  ops.now_ms = op_now;
  ops.sleep_ms = op_sleep;
  ops.heap_alloc = op_alloc;
  ops.heap_free = op_free;
  ops.feature_on = op_feature_on;
  ops.cp_online = op_cp_online;
  ops.interrupt_on = op_interrupt;
  ops.custom_url = op_custom_url;
  ops.find_pid = op_find_pid;
  ops.find_module = op_find_module;
  ops.open_proc = op_open_proc;
  ops.close_proc = op_close_proc;
  ops.read_remote = op_read_remote;
  ops.write_remote = op_write_remote;
  ops.alloc_remote = op_alloc_remote;
  ops.free_remote = op_free_remote;
  ops.flush_remote = op_flush_remote;
  ops.tcp_listen = op_tcp_listen;
  ops.tcp_accept = op_tcp_accept;
  ops.tcp_recv = op_tcp_recv;
  ops.tcp_close = op_tcp_close;
  ops.dec_start = op_dec_start;
  ops.dec_stop = op_dec_stop;
  ops.dec_push = op_dec_push;
  ops.dec_pictures = op_dec_pictures;
  ops.dec_failed = op_dec_failed;

  load_url_file();
  memset(&ui_snap, 0, sizeof ui_snap);
  memset(&ui_last_good, 0, sizeof ui_last_good);
  ui_seq = 0;
  for (u32 i = 0; i < 64; i++) sock_tab[i].s = UI_INVALID_SOCK;
  if (!alt111_host_init(g_h, &ops)) {
    ihu_free(g_h);
    g_h = 0;
    return;
  }
  ui111_ui_enabled = 1;
  ui111_exited = 0;
  alt111_host_set_enabled(g_h, 1);
  ui111_thread = thread_start("ui111", ui111_worker, 0, 64 * 1024, 248);
  if (!ui111_thread) {
    alt111_host_stop(g_h);
    free_host_bufs();
    ihu_free(g_h);
    g_h = 0;
    return;
  }
  ui111_ready = 1;
}

void ui111_stop(void)
{
  if (!g_h) return;
  g_h->stop_flag = 1;
  for (int i = 0; i < 20 && !ui111_exited; i++) Sleep(10);   /* worker loop is <=4 ms nonblocking; bounded cooperative join */
  if (ui111_thread) {
    WaitForSingleObject(ui111_thread, 0);
    CloseHandle(ui111_thread);
    ui111_thread = 0;
  }
  alt111_host_stop(g_h);
  free_host_bufs();
  ihu_free(g_h);
  g_h = 0;
  ui111_ready = 0;
  publish_snap();
}

int ui111_dimplane_mode(void)
{
  if (!ui111_ready || !g_h || g_h->stop_flag) return 0;
  return alt111_host_dimplane_mode(g_h);
}

/* Chinese photo-friendly readout lines; wsprintfW on WinCE only receives 32-bit integers. */
void ui111_panel_text(int line, wchar_t *out, int cap)
{
  if (!out || cap < 16) return;
  out[0] = 0;
  if (!ui111_ready || !g_h) {
    wsprintfW(out, L"独立111仪表流：模块未启动（不影响原生仪表）");
    return;
  }
  Alt111Status s;
  read_snap(&s);

  if (line == 0) {
    if (!s.local_on) {
      if (!ui111_ui_enabled)
        wsprintfW(out, L"独立111仪表流：已在面板关闭（原生/旧逻辑接管）");
      else
        wsprintfW(out, L"独立111仪表流：已关闭（data\\dim-111.off 生效）");
    } else if (s.status_code == ALT111_RS_NO_PID) {
      wsprintfW(out, L"独立111仪表流：待 CarPlay 启动（连 iPhone 后自动注入）");
    } else if (s.status_code == ALT111_RS_HOOK_WORDS || s.status_code == ALT111_RS_PARTIAL_FOREIGN) {
      wsprintfW(out, L"独立111仪表流：钩点字节非原厂版，已拒改保护（码%u）", (u32)s.status_code);
    } else if (!s.injected) {
      if (s.status_code == ALT111_RS_INJECT_OK || s.status_code == ALT111_RS_ADOPT_OK)
        wsprintfW(out, L"独立111仪表流：钩子就绪，正在恢复监听…（码%u）", (u32)s.status_code);
      else
        wsprintfW(out, L"独立111仪表流：注入准备中（码%u，尝试%u次）", (u32)s.status_code, (u32)s.inj_tries);
    } else if (!s.hook_live) {
      wsprintfW(out, L"独立111仪表流：心跳超时%u毫秒，已让位原生保护", (u32)s.hb_age_ms);
    } else if (s.policy_mode == A111_MODE_PUSH && s.push_plane_ok) {
      wsprintfW(out, L"独立111仪表流：推流中（独立type=111画面，切页不断）");
    } else {
      wsprintfW(out, L"独立111仪表流：已让位原生仪表（倒车/来电/待首帧）");
    }
  } else if (line == 1) {
    wsprintfW(out, L"111读数① 会话=%u 信息钩=%u 加111=%u 特性=%u 流见=%u 流成=%u",
              s.session, s.info_hits, s.info_added_111, s.features_added, s.stream_seen, s.stream_ok);
  } else if (line == 2) {
    wsprintfW(out, L"111读数② 端口=%u 连接=%d 加密=%u 收包=%u 出图=%u 推帧=%u",
              s.listen_port, (int)s.tcp_connected, s.enc_mode, s.pkt_ok, s.vid2_pictures, s.frames_pushed);
  } else {
    wsprintfW(out, L"111读数③ 模式=%d 队列=%u 已发令=%u 超时=%u 解密错=%u 心跳龄=%u",
              (int)s.policy_mode, s.q_count, s.cmd_local_sent, s.cmd_timeouts, s.auth_err, s.hb_age_ms);
  }
}
