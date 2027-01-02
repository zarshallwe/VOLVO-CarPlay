/* into.c - puts inside.c into the unit's DiPO.exe and keeps it in place there, for the map (map.c) and for two fingers (pinch.c).
 *
 * Everything runs on carplay.c's thread and is in memory only: when the unit restarts, it is as it was. The code stays in DiPO.exe when the app ends,
 * as the iPhone is connected with it; the next start finds it there. Before anything is written, the places of DipoClient.dll that it depends on are
 * compared with those of the libraries that were read, word for word. Any other library is left alone. */
#include "car.h"
#include "inside.h"

/* what is relied on: { place, words }, without the addresses in between, which differ with where the library is */
typedef struct { u32 at, words; } part;
static const part CODE_32[] = {
  { 0x10D4, 5 }, { 0x16F4, 13 }, { 0x6B38, 5 }, { 0x7570, 17 }, { 0x8070, 6 }, { 0x15C8C, 5 }, { 0x15E88, 26 }, { 0x1604C, 8 }, { 0x161DC, 20 }, { 0x74540, 6 }, { 0x74E2C, 4 }, { 0x7956C, 8 }, { 0x79684, 12 }, { 0x994C, 3 },
  { 0x1CA60, 9 }, { 0x1CAD4, 8 }, { 0x1CAF8, 1 }, { 0x1CA5C, 1 }, { 0x26160, 9 }, { 0x26118, 10 }, { 0x2762C, 12 }, { 0x1C6D0, 9 }, { 0x1C768, 1 }, { 0x1C720, 9 }, { 0x1C614, 1 }, { 0x25D54, 11 }, { 0x1CCA4, 11 }, { 0x1C5E4, 1 },
  { 0xBEF0, 4 }, { 0x543E4, 6 }, { 0x18580, 6 }, { 0xC248, 14 }, { 0x2ADD0, 9 }, { 0x2A864, 8 }, { 0x2AA70, 11 }, { 0x2C264, 3 }, { 0x2C878, 9 }, { 0x2C920, 8 }, { 0x2CAF0, 6 }, { 0xE470, 6 }, { 0x13204, 58 }, { 0x16BA8, 59 },
  { 0x1C79C, 9 }, { 0x1C840, 10 }, { 0x1C868, 10 }, { 0x1D88, 19 }, { 0x2D6C, 14 }, { 0x44040, 3 }, { 0x444F0, 21 }, { 0x44B80, 23 }, { 0x72E84, 9 }, { 0x7CA0C, 18 }, { 0x7CC44, 19 }, { 0x9F458, 18 }, { 0x7E384, 6 }, { 0x7E44C, 5 }, { 0x74D38, 6 }, { 0x74DF0, 8 },
};
#define SUM_32 0xFFAB90C8u
/* An IHU 3.0's (AirPlay 210.81). We have not had that file: the places, and this list with its sum, are from mazzarin's Stormbreaker 0.1.14 (GPL 2), which was
 * made from it. The sum is over all of them, so it fits that library only. */
static const part CODE_30[] = {
  { 0x10D4, 141 }, { 0x14A0, 228 }, { 0x1910, 129 }, { 0x1C94, 689 }, { 0x28E4, 36 }, { 0x2F40, 337 }, { 0x34A0, 2 }, { 0x34AC, 1 }, { 0x34C8, 2 }, { 0x34D4, 1 }, { 0x4908, 594 }, { 0x5964, 3 }, { 0x5A70, 43 }, { 0x6064, 54 },
  { 0x7214, 34 }, { 0x7F54, 211 }, { 0x82E0, 81 }, { 0x8440, 218 }, { 0x8854, 60 }, { 0x9BA4, 168 }, { 0xB5F0, 200 }, { 0xB94C, 515 }, { 0xE278, 56 }, { 0xFA74, 51 }, { 0x10354, 88 }, { 0x10950, 116 }, { 0x11128, 310 }, { 0x11F94, 56 },
  { 0x1208C, 9 }, { 0x1210C, 10 }, { 0x12134, 9 }, { 0x121C8, 9 }, { 0x12218, 10 }, { 0x12240, 10 }, { 0x123D4, 10 }, { 0x12420, 9 }, { 0x125A4, 16 }, { 0x1281C, 25 }, { 0x12AF8, 24 }, { 0x12B5C, 36 }, { 0x12BF0, 40 }, { 0x12C94, 23 },
  { 0x12CF4, 5 }, { 0x12F34, 3 }, { 0x13790, 2 }, { 0x14868, 80 }, { 0x17CC0, 2 }, { 0x192FC, 47 }, { 0x1A2BC, 25 }, { 0x1A320, 23 }, { 0x1A478, 20 }, { 0x1A564, 14 }, { 0x1A59C, 18 }, { 0x1A5E4, 20 }, { 0x1C0C0, 11 }, { 0x1C2B4, 37 },
  { 0x1CD74, 41 }, { 0x1D188, 82 }, { 0x1D2DC, 1 }, { 0x1E138, 133 }, { 0x1E34C, 17 }, { 0x1E5A4, 18 }, { 0x20B2C, 49 }, { 0x20BF4, 7 }, { 0x20C18, 28 }, { 0x20EB4, 3 }, { 0x20EC8, 110 }, { 0x21364, 26 }, { 0x21B58, 24 },
  { 0x26CAC, 14 }, { 0x27568, 145 }, { 0x29FC0, 308 }, { 0x3B22C, 141 }, { 0x3C8E0, 234 }, { 0x3CCEC, 109 }, { 0x3CEC0, 106 }, { 0x3D440, 55 }, { 0x3D534, 86 }, { 0x3F704, 82 }, { 0x3F888, 277 }, { 0x426A4, 18 }, { 0x426F0, 102 },
  { 0x440D0, 4 }, { 0x441E8, 6 }, { 0x44200, 4 }, { 0x442B0, 5 }, { 0x442C4, 5 }, { 0x4470C, 4 }, { 0x44984, 5 }, { 0x44D18, 6 }, { 0x44D30, 6 }, { 0x44D6C, 5 }, { 0x45A38, 6 }, { 0x45A6C, 4 }, { 0x45AB8, 3 }, { 0x45C18, 5 },
  { 0x461A8, 7 }, { 0x46518, 6 }, { 0x46530, 5 }, { 0x46544, 6 }, { 0x4655C, 6 }, { 0x46574, 4 }, { 0x58308, 16 }, { 0x58460, 150 }, { 0x586BC, 1 }, { 0x586C4, 29 }, { 0x5873C, 12 }, { 0x58770, 3 }, { 0x58780, 7 }, { 0x5879C, 6 },
  { 0x587B0, 6 }, { 0x587C8, 7 }, { 0x587E0, 6 }, { 0x587F8, 6 }, { 0x58810, 6 }, { 0x58824, 5 }, { 0x58834, 7 }, { 0x58850, 6 }, { 0x58864, 7 }, { 0x5887C, 7 }, { 0x588AC, 4 }, { 0x588C4, 4 }, { 0x588D4, 4 }, { 0x588E4, 5 },
  { 0x58904, 3 }, { 0x5890C, 3 }, { 0x58914, 3 }, { 0x5891C, 4 }, { 0x5892C, 3 }, { 0x58934, 3 }, { 0x5893C, 2 }, { 0x58944, 4 }, { 0x58950, 4 }, { 0x58960, 3 }, { 0x5896C, 3 }, { 0x58974, 2 }, { 0x5897C, 5 }, { 0x58990, 4 },
  { 0x5899C, 4 }, { 0x589AC, 4 }, { 0x589B8, 4 }, { 0x589C8, 3 }, { 0x589D0, 4 }, { 0x589E0, 3 }, { 0x589EC, 3 }, { 0x589F4, 3 }, { 0x58A00, 2 }, { 0x58A08, 3 }, { 0x58A14, 5 }, { 0x58A24, 4 }, { 0x58A34, 3 }, { 0x58A3C, 3 },
  { 0x58A48, 4 },
};
#define SUM_30 0xEE80186Cu

static const struct { const part *code; u32 parts, sum; int map; lib_places at; } LIBRARY[] = {
  { CODE_32, sizeof CODE_32 / sizeof *CODE_32, SUM_32, 1, {
    .client = 0xA2838, .copy = 0x74540, .made = 0x7956C, .ui = 0x74D38, .event = 0x1D88, .asked = 0x7F410, .asks = 0x7594, .stack = 0x58 / 4, .from = 8, .conn = 89, .back = 94, .answers = 0x78E0,
    .hid = 0x7E44C, .screen = 0x7E384, .own = 0x9F458, .own_bytes = 71, .data_new = 0x1C79C, .data_at = 0x1C868, .data_bytes = 0x1C840, .dict_get = 0x1CAD4, .dict_set = 0x1CAF8,
    .dict_typed = 0x26160, .dict_type = 0x1CA5C, .list_type = 0x1C614, .list_typed = 0x25D54, .list_count = 0x1C720, .release = 0x1C5E4,
    .touch = 0x30, .report = 0x3C, .context = 0x40, .s_ui = 0x3C, .settings = 0x3C } },
  { CODE_30, sizeof CODE_30 / sizeof *CODE_30, SUM_30, 0, {
    .client = 0x5A0D4, .copy = 0x3C8E0, .made = 0x3F704, .ui = 0x3D440, .event = 0x1910, .asked = 0x44D6C, .asks = 0x4ED0, .stack = 0x10 / 4, .from = 5,
    .hid = 0x442B0, .screen = 0x441E8, .own = 0x58308, .own_bytes = 62, .data_new = 0x121C8, .data_at = 0x12240, .data_bytes = 0x12218, .dict_get = 0x12420, .dict_set = 0x14868,
    .dict_typed = 0x1A5E4, .dict_type = 0x13790, .list_type = 0x17CC0, .list_typed = 0x1A2BC, .list_count = 0x12134, .release = 0x12B5C,
    .touch = 0x28, .report = 0x14, .context = 0x18, .s_ui = 0x34, .settings = 0x34 } },
};
enum { LIBRARIES = sizeof LIBRARY / sizeof *LIBRARY };
enum { SERVER_COPY = 0x1C, SERVER_SESSION = 0x24 };    /* the server's two pointers that lead to us */
#define AT(what) (into_at + (u32)__builtin_offsetof(inside, what))

u32 into_at;
int into_has_map;
static u32 lib;
static int which, refused;

static int known(int i)
{
  u32 sum = 0x811C9DC5u, w[64];
  for (u32 k = 0; k < LIBRARY[i].parts; k++)
    for (u32 at = lib + LIBRARY[i].code[k].at, left = LIBRARY[i].code[k].words, n; left; at += n * 4, left -= n) {
      n = left < 64 ? left : 64;
      if (!dipo_peek(at, w, n * 4)) { LOGE("[inside] the library cannot be read at %x", at); return 0; }
      for (u32 j = 0; j < n; j++) sum = (sum ^ w[j]) * 0x01000193u;
    }
  if (sum != LIBRARY[i].sum) LOGE("[inside] this DipoClient.dll is another one: %x. Nothing is changed", sum);
  return sum == LIBRARY[i].sum;
}

/* The unit ends its CarPlay library when the iPhone is unplugged and sets it up again for the next one, with a new server that has the library's own
 * pointers: they are changed again each time. Session first: that one alone does nothing */
static u32 server_now(u32 *hook)                       /* 0: there is none now, or it is not ready */
{
  u32 client = word(build->client), server = 0;
  return client && dipo_peek(client, &server, 4) && server && dipo_peek(server + SERVER_COPY, hook, 12) && hook[0] && hook[2] ? server : 0;
}
static void attach(void)
{
  static const u32 none = 0;
  u32 hook[3] = { 0 }, server = server_now(hook), copy = AT(thunk[HOOK_INFO]), session = AT(thunk[HOOK_SESSION]), own_copy = lib + LIBRARY[which].at.copy, own_session = lib + LIBRARY[which].at.made;
  if (!server || (hook[0] == copy && hook[2] == session)) return;
  if ((hook[0] != own_copy && hook[0] != copy) || (hook[2] != own_session && hook[2] != session)) return;
  /* a session of an earlier server is over, also one of which we have not seen the end */
  if (dipo_poke(AT(key_wanted), &none, 4) && dipo_poke(AT(client_session), &none, 4) && dipo_poke(AT(fingers), &none, 4) && dipo_poke(server + SERVER_SESSION, &session, 4) && dipo_poke(server + SERVER_COPY, &copy, 4)) LOG("[inside] in place, in the server at %x", server);
}

u32 into_room(u32 bytes)
{
  void *(*get)(HANDLE, void *, DWORD, DWORD, DWORD) = dll_function(dll_load("coredll.dll"), "VirtualAllocEx");
  return get ? (u32)get(dipo_process(), 0, bytes, 0x3000, 0x40) : 0;      /* MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE */
}

/* a touch screen for two fingers: each with its number, without which an iPhone takes them for one, whether it touches, and x and y from 0 to 32767 */
#define ONE_FINGER 0x05, 0x0D, 0x09, 0x22, 0xA1, 0x02,  0x09, 0x38, 0x15, 0x00, 0x25, 0x01, 0x75, 0x08, 0x95, 0x01, 0x81, 0x02, \
  0x09, 0x33, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x01, 0x81, 0x02,  0x75, 0x07, 0x95, 0x01, 0x81, 0x01, \
  0x05, 0x01, 0x09, 0x30, 0x15, 0x00, 0x26, 0xFF, 0x7F, 0x75, 0x10, 0x95, 0x01, 0x81, 0x02,  0x09, 0x31, 0x81, 0x02,  0xC0
static const u8 SCREEN[SCREEN_BYTES] = { 0x05, 0x0D, 0x09, 0x04, 0xA1, 0x01,  ONE_FINGER,  ONE_FINGER,  0xC0 };

/* WT: Play/Pause hook on DiPO.exe's own UserInput::notifyKeyEvent (VA 0x37828; sole caller is DIPC key handler 0x1EF40).
 * Same 8-byte trampoline and safety checks as WI (stock words or an earlier inside thunk of ours, VirtualProtectEx RWX
 * window + restore, FlushInstructionCache, read-back). Only Play/Pause (type 2) is handled inside; all other keys pass
 * straight to stock via key_orig. If an unexpected hook is found, left stock and never retried until DiPO restarts. */
#define KEY_UI_AT 0x37828u
#define KEY_UI_BACK 0x37830u
#define KEY_W0 0xE1A0C00Du      /* mov ip, sp */
#define KEY_W1 0xE92D0003u      /* push {r0, r1} */
#define KEY_W2 0xE92D5010u      /* push {r4, ip, lr} */
#define KEY_SUBSP 0xE24DD068u   /* sub sp, sp, #0x68 (checked only, never patched) */
#define KEY_LDR_PC 0xE51FF004u  /* ldr pc, [pc, #-4]: at 0x37828 reads word at 0x3782C */
static u32 key_checked, key_fails;
static int key_stopped;

static void key_hook(u32 now)
{
  if (key_stopped || which >= LIBRARIES || !LIBRARY[which].map || !into_at) return;       /* IHU 3.2 (SUM_32) only */
  if (key_checked && now - key_checked < 500) return;
  key_checked = now | 1;
  u32 w[4] = { 0 }, mine[2] = { KEY_LDR_PC, AT(key_thunk) };
  if (!dipo_peek(KEY_UI_AT, w, sizeof w)) return;
  if (w[0] == mine[0] && w[1] == mine[1]) { key_fails = 0; return; }                     /* already hooked to this inside */
  if (w[2] != KEY_W2 || w[3] != KEY_SUBSP) { LOGE("[keys] UserInput prologue %x %x not stock: Play/Pause left stock", w[2], w[3]); key_stopped = 1; return; }
  if (w[0] != KEY_W0 || w[1] != KEY_W1) {
    u32 kt[3] = { 0 }, head = 0;
    int ours = w[0] == KEY_LDR_PC && w[1] && dipo_peek(w[1], kt, sizeof kt) && kt[0] == 0xE59FC000 && kt[1] == 0xE59FF000 &&
      dipo_peek(kt[2], &head, 4) && head >= 0x50414D3Cu && head <= INSIDE_MAGIC;           /* only our own earlier inside (WI..WT) */
    if (!ours) { LOGE("[keys] UserInput head is %x %x (not stock, not ours): Play/Pause left stock", w[0], w[1]); key_stopped = 1; return; }
  }
  u32 kt_mine[4] = { 0 }, orig_mine[4] = { 0 };
  if (!dipo_peek(AT(key_thunk), kt_mine, sizeof kt_mine) || !dipo_peek(AT(key_orig), orig_mine, sizeof orig_mine)) return;
  if (kt_mine[2] != into_at || orig_mine[0] != KEY_W0 || orig_mine[1] != KEY_W1 || orig_mine[2] != KEY_LDR_PC || orig_mine[3] != KEY_UI_BACK) return;
  HANDLE proc = dipo_process(), core = dll_load("coredll.dll");
  int (*protect)(HANDLE, void *, u32, u32, u32 *) = dll_function(core, "VirtualProtectEx");
  void (*flush)(HANDLE, const void *, DWORD) = dll_function(core, "FlushInstructionCache");
  u32 old = 0, back = 0;
  if (protect && protect(proc, (void *)KEY_UI_AT, 8, 0x40, &old)) {          /* PAGE_EXECUTE_READWRITE */
    dipo_poke(KEY_UI_AT, mine, 8);
    protect(proc, (void *)KEY_UI_AT, 8, old, &back);
  } else {
    dipo_poke(KEY_UI_AT, mine, 8);
  }
  if (flush) flush(proc, (void *)KEY_UI_AT, 8);
  u32 got[2] = { 0 };
  if (dipo_peek(KEY_UI_AT, got, 8) && got[0] == mine[0] && got[1] == mine[1]) {
    LOG("[keys] Play/Pause DiPO UserInput hook active at %x -> %x (klusek Tap 600ms; Next/Prev/Siri stock)", KEY_UI_AT, AT(key_thunk));
    key_fails = 0;
    return;
  }
  if (++key_fails >= 15) { LOGE("[keys] Play/Pause hook could not be written after %u tries; left stock", key_fails); key_stopped = 1; }
}

static int install(void)                               /* 1: it is there; 0: not yet; below 0: INTO_... */
{
  u32 hook[3] = { 0 }, server = server_now(hook), client = word(build->client), theirs = 0;
  if (!server) return 0;
  for (which = 0; which < LIBRARIES; which++) {
    lib = hook[0] - LIBRARY[which].at.copy;
    if (!(lib & 0xFFF) && dipo_peek(lib + LIBRARY[which].at.client, &theirs, 4) && theirs == client) break;
  }
  if (which == LIBRARIES) {                            /* perhaps an earlier start has been here */
    u32 thunk[4] = { 0 }, head[3] = { 0 };
    if (!dipo_peek(hook[0], thunk, 16) || thunk[0] != 0xE59FC000 || !dipo_peek(thunk[2], head, 12) || head[0] >> 8 != INSIDE_MAGIC >> 8) { LOGE("[inside] another library, or another program is there already: %x", hook[0]); return INTO_OTHER; }
    lib = head[2];
    for (which = 0; which < LIBRARIES; which++) if (dipo_peek(lib + LIBRARY[which].at.client, &theirs, 4) && theirs == client) break;
    if (which == LIBRARIES) return INTO_OTHER;
    into_has_map = LIBRARY[which].map;
    if (head[0] == INSIDE_MAGIC) { into_at = thunk[2]; LOG("[inside] it is in DiPO.exe already, at %x", into_at); return 1; }
    LOG("[inside] an older one is in DiPO.exe, it is replaced");      /* its memory is left alone: the iPhone may be using it */
    /* the server's own pointers first, as attach() changes nothing that it does not know */
    u32 copy = lib + LIBRARY[which].at.copy, session = lib + LIBRARY[which].at.made;
    if (!known(which)) return INTO_OTHER;
    if (!dipo_poke(server + SERVER_COPY, &copy, 4) || !dipo_poke(server + SERVER_SESSION, &session, 4)) return INTO_CLOSED;
  } else if (!known(which)) return INTO_OTHER;
  into_has_map = LIBRARY[which].map;
  HANDLE core = dll_load("coredll.dll"), ws = dll_load("ws2.dll");
  BOOL (*flush)(HANDLE, const void *, DWORD) = dll_function(core, "FlushInstructionCache");
  static const struct { int net; const char *name; } DOES_NAME[DOES] = { { 0, "CreateThread" }, { 0, "WaitForSingleObject" }, { 0, "CloseHandle" }, { 1, "accept" }, { 1, "recv" }, { 1, "closesocket" }, { 1, "ioctlsocket" }, { 1, "select" }, { 0, "GetTickCount" }, { 0, "Sleep" } };
  void (*const HOOK[HOOKS])(void) = { inside_info, inside_session, inside_setup, inside_report };
  u32 from = (u32)inside_begin & ~1u;                  /* a function's address has the lowest bit set: Thumb */
  u32 code = ((u32)inside_end & ~1u) - from, data = (sizeof(inside) + 15) & ~15u, front = (data + code + 4095) & ~4095u;
  u8 *mine = ihu_alloc(front), *back = ihu_alloc(front);
  inside *p = (inside *)(void *)mine;
  int is = INTO_CLOSED;
  if (!flush || !mine || !back) goto end;
  for (int i = 0; i < DOES; i++) if (!(p->does[i] = (u32)dll_function(DOES_NAME[i].net ? ws : core, DOES_NAME[i].name))) goto end;
  u32 at = into_room(front);
  if (!at) { LOGE("[inside] no memory in DiPO.exe, error %u", GetLastError()); goto end; }
  p->magic = INSIDE_MAGIC; p->bytes = front; p->lib = lib; p->at = LIBRARY[which].at; p->input = build->input;
  p->reader = at + data + ((u32)inside_reader - from);
  p->key_worker_addr = at + data + ((u32)inside_key_worker - from);
  /* Play/Pause hook thunks inside this inside block (address copied to DiPO together with the struct) */
  p->key_thunk[0] = 0xE59FC000; p->key_thunk[1] = 0xE59FF000; p->key_thunk[2] = at;
  p->key_thunk[3] = at + data + ((u32)inside_key - from);
  p->key_orig[0] = KEY_W0; p->key_orig[1] = KEY_W1; p->key_orig[2] = KEY_LDR_PC; p->key_orig[3] = KEY_UI_BACK;
  for (int i = 0; i < HOOKS; i++) {
    p->thunk[i][0] = 0xE59FC000; p->thunk[i][1] = 0xE59FF000; p->thunk[i][2] = at;
    p->thunk[i][3] = at + data + ((u32)HOOK[i] - from);
  }
  p->listener = p->conn = ~0u;
  memcpy(p->screen, SCREEN, sizeof SCREEN);
  memcpy(mine + data, (const void *)from, code);
  LOG("[inside] going into DiPO.exe: %u bytes of code, all of it %u KB at %x; the library at %x", code, front >> 10, at, lib);
  if (!dipo_poke(at, mine, front) || !dipo_peek(at, back, front) || memcmp(mine, back, front)) { LOGE("[inside] it did not arrive whole"); goto end; }
  flush(dipo_process(), (void *)at, front);
  into_at = at;
  is = 1;
end:
  if (mine) ihu_free(mine);
  if (back) ihu_free(back);
  if (is == 1) attach();
  return is;
}

int into_ready(u32 now)
{
  static u32 tried;
  if (refused) return refused;
  if (tried && now - tried < (into_at ? 30u : 100u)) return into_at != 0;      /* the iPhone asks soon after there is a server */
  tried = now | 1;
  if (into_at) { attach(); key_hook(now); return 1; }
  int is = install();
  if (is < 0) refused = is;
  if (is > 0) key_hook(now);
  return is;
}
void into_gone(void) { into_at = 0; refused = 0; key_checked = key_fails = 0; key_stopped = 0; }     /* DiPO.exe has ended, and with it all that was in it */

/* WV: called by ViewShell::eventFilter in the app's Qt window on a Qt Play/Pause action. Only bumps the mailbox
 * counter in DiPO's inside structure; our thread inside DiPO.exe sends the native (4,1)/(4,0) pair via 0x72F44. */
void carplay_pp_tap(void)
{
  u32 seq;
  if (!into_at) return;
  if (!dipo_peek(AT(key_qt_seq), &seq, 4)) return;
  seq++;
  dipo_poke(AT(key_qt_seq), &seq, 4);
}
