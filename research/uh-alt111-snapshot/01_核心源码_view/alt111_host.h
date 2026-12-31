/* alt111_host.h - host-side 111 coordinator for Lysview: remote stub injection transaction,
 * TCP receive + 111 decrypt/parser feeding vid2 (second decoder instance), and policy-driven
 * FIFO command mailbox. Pure C with all OS/network/decoder calls injected via Alt111Ops, so the
 * exact same source compiles into Lysview and runs inside PC-side end-to-end tests. */
#pragma once
#include <stdint.h>
#include <stddef.h>
#include "alt111.h"
#include "alt111_ipc.h"
#include "alt111_blob.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Numeric status codes shown on the on-screen readout (no log files needed). */
enum {
  ALT111_RS_STARTING = 0,        /* module initialized, waiting for first pass */
  ALT111_RS_INJECT_OK = 1,       /* fresh injection verified, enable_111 = 1 */
  ALT111_RS_ADOPT_OK = 2,        /* existing stub from earlier run adopted/repaired and verified */
  ALT111_RS_NO_PID = 10,         /* DiPO.exe process not found */
  ALT111_RS_OPEN_FAIL = 11,      /* OpenProcess failed */
  ALT111_RS_NO_BASE = 12,        /* DipoClient.dll module base not found */
  ALT111_RS_READ_FAIL = 13,      /* ReadProcessMemory failed before injection */
  ALT111_RS_HOOK_WORDS = 14,     /* hook site bytes differ from verified factory words (unknown DiPO build) */
  ALT111_RS_PARTIAL_FOREIGN = 15,/* partially modified sites that do not belong to a verified own blob */
  ALT111_RS_LISTEN_FAIL = 16,    /* local TCP listen socket failed */
  ALT111_RS_ALLOC_FAIL = 18,     /* VirtualAllocEx could not reserve range within B/BL reach */
  ALT111_RS_WRITE_FAIL = 19,     /* WriteProcessMemory or readback verify failed (rolled back) */
  ALT111_RS_HB_LOST = 20,        /* stub select heartbeat stopped (>2500 ms): policy yields to native */
  ALT111_RS_DISABLED = 21,       /* feature switched off (dim-111.off or UI toggle): enable_111 = 0, native/legacy */
  ALT111_RS_NOMEM = 22           /* host work buffers could not be allocated */
};

typedef struct {
  void *ctx;                                                              /* opaque user pointer passed to all ops */
  uint32_t (*now_ms)(void *ctx);
  void (*sleep_ms)(void *ctx, uint32_t ms);                                 /* short <=20 ms backoffs during verify only */
  void *(*heap_alloc)(void *ctx, uint32_t size);
  void (*heap_free)(void *ctx, void *p);

  int (*feature_on)(void *ctx);                                            /* 1 unless data\dim-111.off exists */
  int (*cp_online)(void *ctx);                                             /* carplay_link == LINK_PHONE */
  int (*interrupt_on)(void *ctx);                                          /* reverse camera / call / paused */
  void (*custom_url)(void *ctx, char *buf, uint32_t cap);                   /* optional; buf[0]=0 when no override */

  uint32_t (*find_pid)(void *ctx, const char *exe_name);
  uint32_t (*find_module)(void *ctx, uint32_t pid, const char *mod_name);
  void *(*open_proc)(void *ctx, uint32_t pid);
  void (*close_proc)(void *ctx, void *h);
  int (*read_remote)(void *ctx, void *hp, uint32_t addr, void *dst, uint32_t n);        /* 1 ok, 0 fail */
  int (*write_remote)(void *ctx, void *hp, uint32_t addr, const void *src, uint32_t n); /* 1 ok, 0 fail */
  uint32_t (*alloc_remote)(void *ctx, void *hp, uint32_t hint_addr, uint32_t size);     /* RWX VA or 0 */
  void (*free_remote)(void *ctx, void *hp, uint32_t addr);
  void (*flush_remote)(void *ctx, void *hp, uint32_t addr, uint32_t size);

  int (*tcp_listen)(void *ctx, uint32_t *out_port);                         /* fd > 0 and port > 0, or -1 */
  int (*tcp_accept)(void *ctx, int lfd);                                    /* non-blocking: fd > 0 or -1 */
  int (*tcp_recv)(void *ctx, int fd, uint8_t *buf, uint32_t cap);           /* non-blocking: >0, 0 now none, <0 closed */
  void (*tcp_close)(void *ctx, int fd);

  void (*dec_start)(void *ctx, int w, int h);
  void (*dec_stop)(void *ctx);
  int (*dec_push)(void *ctx, const uint8_t *p, uint32_t n, uint32_t ts_ms, int is_config); /* 1 queued, 0 no room */
  uint32_t (*dec_pictures)(void *ctx);
  int (*dec_failed)(void *ctx);
} Alt111Ops;

/* All fields 32-bit ints: identical layout on 32-bit ARM and 64-bit PC hosts. */
typedef struct {
  int32_t status_code, injected, hook_live, local_on;
  uint32_t inj_tries, inj_fails, rollback_fails, next_retry_in_ms, hb_age_ms;
  int32_t policy_mode;
  uint32_t policy_since_ms, push_plane_ok, release_plane_req;
  uint32_t session, session_gen, info_hits, info_added_111, sess_hits, sess_last_rc, features_added;
  uint32_t stream_seen, stream_ok, stream_last_rc, stream_gen_active, enc_mode, listen_port, tcp_connected;
  uint32_t pkt_ok, cfg_ok_cnt, idr_cnt, bytes_rx, auth_err, bad_hdr, bad_nal, wait_cfg, consec_bad;
  uint32_t vid2_pictures, vid2_failed, last_decoded_age_ms, frames_pushed, frames_dropped, consec_drop;
  uint32_t q_count, inflight_seq, inflight_cmd, remote_want_seq, remote_done_seq, cmd_want_seq_host;
  uint32_t cmd_local_sent, cmd_remote_ok, cmd_dropped_remote, cmd_timeouts, cmd_stale_dropped, cmd_last_rc;
  uint32_t dim111_mode_out;
} Alt111Status;

typedef struct {
  Alt111Ops ops;
  volatile int user_enabled;          /* toggled from UI; feature_on() also consulted */
  volatile int stop_flag;             /* set by alt111_host_stop */
  volatile int dim111_mode_out;       /* 0 = legacy dimplane, 1 = PUSH 111, 2 = 111 active and yielding native */
  volatile int push_plane_ok;
  volatile int release_plane_req;

  uint8_t *pbuf, *wbuf, *rx_buf, *blob_work;
  void *hp;
  uint32_t dipo_pid, client_base, remote_base;
  uint32_t orig_select;
  int injected, enable_111_remote, adopted, ever_injected;

  int lfd, cfd;
  uint32_t listen_port;

  uint32_t now_cache;
  uint32_t status_code;
  uint32_t inj_tries, inj_fails, rollback_fails;
  uint32_t last_inj_try_ms, inj_backoff_ms, next_inj_try_ms;
  uint32_t last_rem_read_ms, last_pid_check_ms, last_hb_ms, last_hb_change_ms, hb_stale_since;
  uint32_t rem_read_fails, last_dec_restart_ms;

  Alt111Cfg rem;                      /* local snapshot of remote g_cfg (read every ~30 ms) */
  uint32_t rem_valid;

  Alt111Parser parser;
  Alt111Callbacks cbs;
  uint32_t stream_gen_active, last_session_gen;
  int need_idr, cfg_dirty, decoder_running, decoder_w, decoder_h;
  uint32_t last_pics, last_decoded_ms, consec_drop, last_rx_ms;
  uint32_t frames_pushed, frames_dropped;

  Alt111Policy policy;
  uint32_t cmd_q[24];
  uint32_t q_head, q_count;
  uint32_t inflight_seq, inflight_cmd, inflight_since_ms, next_seq;
  uint32_t cmd_local_sent, cmd_timeouts, cmd_stale_dropped, last_pump_ms;
  uint32_t remote_want_seq, remote_done_seq, remote_cmd_sent, remote_cmd_drop, remote_cmd_rc;
} Alt111Host;

/* Returns 1 on success (buffers allocated). On failure returns 0 and frees partial allocations. */
int alt111_host_init(Alt111Host *h, const Alt111Ops *ops);
void alt111_host_step(Alt111Host *h);
/* Disables remote enable_111 (never frees remote code still hooked), closes local sockets, stops vid2. */
void alt111_host_stop(Alt111Host *h);
void alt111_host_set_enabled(Alt111Host *h, int on);
int  alt111_host_dimplane_mode(const Alt111Host *h);
void alt111_host_snapshot(const Alt111Host *h, Alt111Status *out);

#ifdef __cplusplus
}
#endif
