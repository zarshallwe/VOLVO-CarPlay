/* alt111.h - independent CarPlay cluster screen (stream type 111) pure protocol, crypto and policy.
 * No WinCE / Qt dependencies: compiled both into Lysview and into PC host tests. */
#pragma once
#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define ALT111_UUID_STR "b7e6c5a0-2222-4000-8000-000000000002"
#define ALT111_URL_STR  "maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user"
#define ALT111_HDR_SIZE 128u
#define ALT111_MAX_PAYLOAD (2u * 1024u * 1024u)   /* largest accepted single payload from the phone */
#define ALT111_STREAM_TAIL (128u * 1024u)         /* slack so a full packet plus tail of the next always fits */
#define ALT111_PARSER_BUF_BYTES (ALT111_HDR_SIZE + ALT111_MAX_PAYLOAD + ALT111_STREAM_TAIL)

/* 111 advertised geometry: 640 x 480 is 1:1 with DIM plane 2 (no resampling).
 * Physical size 110x83 mm and safeArea (88,42,464x370) follow SensusCarPlay's on-car verified CarPlay values
 * (close to DiPlay's cluster defaults). DIM visible corridor between cluster gauges is rows [34, 414):
 * rows 0..33 and 414..479 of plane 2 are painted alpha=0 transparent so factory gauge/trip graphics show through. */
#define ALT111_DEF_PX_W 640
#define ALT111_DEF_PX_H 480
#define ALT111_DEF_MM_W 110
#define ALT111_DEF_MM_H 83
#define ALT111_DEF_FPS  30
#define ALT111_SAFE_X   88
#define ALT111_SAFE_Y   42
#define ALT111_SAFE_W   464
#define ALT111_SAFE_H   370
#define ALT111_TOP      34
#define ALT111_LINES    380

/* ---- ChaCha20-Poly1305 (RFC 8439 framing, 12-byte nonce = 00 00 00 00 || nonce8 LE) ---- */
/* Decrypt ct[0..ct_len) with 16-byte tag; returns 1 and writes out[0..ct_len) only when tag matches, else 0. */
int a111_chacha_decrypt(uint8_t *out, const uint8_t *ct, size_t ct_len, const uint8_t tag[16],
                        const uint8_t *aad, size_t aad_len, const uint8_t key[32], const uint8_t nonce8[8]);
/* Test/diagnostic helper: compute tag for ct. */
void a111_chacha_tag(uint8_t tag_out[16], const uint8_t *ct, size_t ct_len,
                     const uint8_t *aad, size_t aad_len, const uint8_t key[32], const uint8_t nonce8[8]);

/* ---- AES-128-CTR continuous stream (counter block starts at iv16, increments big-endian, carries offset) ---- */
typedef struct {
  uint8_t key[16];
  uint8_t ctr[16];
  uint8_t ks[16];
  uint32_t used;   /* bytes of ks[] already consumed: 0..15 */
} Alt111Aes;

void a111_aes_init(Alt111Aes *s, const uint8_t key[16], const uint8_t iv[16]);
void a111_aes_crypt(Alt111Aes *s, uint8_t *out, const uint8_t *in, size_t n);

/* ---- stream decryption context (per SETUP / streamConnectionID) ---- */
typedef struct {
  int mode;               /* 0 = plaintext (unencrypted session), 1 = ChaCha, 2 = AES-CTR */
  uint8_t key[32];
  Alt111Aes aes;          /* used when mode == 2 */
  uint8_t nonce8[8];      /* used when mode == 1: increments LE64 only on successful type-0 auth */
} Alt111Crypto;

void a111_crypto_reset(Alt111Crypto *c, int mode, const uint8_t *key, const uint8_t *iv);

/* ---- AVCC (length-prefixed) <-> Annex-B (00 00 00 01) ---- */
typedef struct {
  uint32_t out_n;
  int has_vcl;
  int has_idr;
  int has_sps;
  int has_pps;
} Alt111AnnexInfo;

/* Convert strict AVCC (nal_len_size big-endian length-prefixed, CarPlay wire format) to Annex-B.
 * Returns 1 on success, 0 on ANY malformed length/NAL header with ZERO bytes written (atomic). */
int a111_to_annexb(uint8_t *out, uint32_t out_cap, const uint8_t *in, uint32_t in_len, int nal_len_size, Alt111AnnexInfo *info);
/* Parse SPS NAL (without start code) dimensions; returns 1 and sets *w,*h (>0, <=1920/1080) on success. */
int a111_sps_size(const uint8_t *sps, uint32_t n, int *w, int *h);

/* ---- stream parser (128-byte header + payload over TCP, arbitrary segmentation/coalescing) ---- */
typedef struct {
  void (*on_config)(void *ud, const uint8_t *annexb_cfg, uint32_t cfg_n, int w, int h);   /* SPS/PPS Annex-B */
  void (*on_frame)(void *ud, const uint8_t *annexb, uint32_t n, int keyframe, int has_idr, uint64_t ts);
} Alt111Callbacks;

typedef struct {
  uint8_t *buf;              /* external buffer of at least ALT111_PARSER_BUF_BYTES bytes */
  uint32_t cap;
  uint8_t *work;             /* external Annex-B output scratch of at least ALT111_PARSER_BUF_BYTES bytes */
  uint32_t work_cap;
  uint32_t have;
  Alt111Crypto crypto;
  int nal_len_size;          /* from avcC[4]&3 + 1, default 4 */
  int cfg_ok;
  int w, h;
  uint8_t cfg_ab[4224];
  uint32_t cfg_n;
  uint32_t stat_pkts, stat_cfg, stat_idr, stat_bytes, stat_cfg_in, stat_bad_nal, stat_bad_hdr, stat_auth_err, stat_wait_cfg, stat_ignored, stat_consec_err, stat_resets;
  uint32_t consec_bad;       /* consecutive ChaCha tag failures (stream desync guard) */
  uint32_t last_ts_lo;
} Alt111Parser;

/* cap and work_cap must each be >= ALT111_PARSER_BUF_BYTES. Returns number of input bytes consumed (always n). */
uint32_t a111_parser_feed(Alt111Parser *p, const uint8_t *data, uint32_t n, const Alt111Callbacks *cb, void *ud);
void a111_parser_init(Alt111Parser *p, uint8_t *buf, uint32_t cap, uint8_t *work, uint32_t work_cap, const Alt111Crypto *crypto);

/* ---- push / yield policy: no pixel heuristics, debounced, anti-blackout ---- */
enum {
  A111_MODE_OFF = 0,     /* disabled or hooks not live: do not draw our stream on DIM */
  A111_MODE_YIELD,       /* yield DIM to native: stopUI + release plane */
  A111_MODE_PUSH         /* draw decoded 111 frames onto DIM plane 2 */
};

enum {
  A111_ACT_NONE = 0,
  A111_ACT_STOP_UI = 1,
  A111_ACT_SHOW_UI = 2,
  A111_ACT_KEYFRAME = 4,
  A111_ACT_RELEASE_PLANE = 8
};

typedef struct {
  int mode;
  uint32_t mode_since_ms;
  uint32_t cand_since_ms;
  int cand_valid;
  uint32_t last_key_ms;
  uint32_t show_sent_at_ms;
  int pending_key_after_show;
  uint32_t cooldown_until_ms;
  uint32_t last_yield_stop_ms;
  uint32_t stat_enter_push, stat_enter_yield, stat_keys_sent, stat_fallback_black;
} Alt111Policy;

typedef struct {
  uint32_t now_ms;
  int enabled;          /* user/feature toggle on and module running */
  int hook_live;        /* injection verified installed and heartbeat being accepted by stub */
  int stream_ready;     /* iPhone has SETUP type 111 (stream negotiated, independent of frames currently flowing) */
  int cp_live;          /* iPhone CarPlay session is online (NOT tied to Lysview fullscreen UI; keeps map across Home/pages) */
  int interrupt;        /* reverse camera / phone call active -> always yield to native */
  uint32_t last_decoded_ms; /* GetTickCount when vid2 last produced a decoded 111 frame; 0 = none yet */
} Alt111PolicyIn;

void a111_policy_init(Alt111Policy *p);
/* Returns bitmask of A111_ACT_* actions for the caller to perform now. Never blocks. */
uint32_t a111_policy_step(Alt111Policy *p, const Alt111PolicyIn *in);

#ifdef __cplusplus
}
#endif
