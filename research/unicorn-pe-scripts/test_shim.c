/* Test-only shim: include implementation to access internal helpers for independent vector tests. */
#include "alt111_crypto.c"

void t_chacha_enc(uint8_t *out, const uint8_t *in, size_t n, const uint8_t key[32], const uint8_t nonce8[8]) {
  chacha_xor_nonce(out, in, n, key, nonce8, 1);
}

/* Test Poly1305 primitive directly on a pre-concatenated RFC 8439 buffer with explicit 32-byte one-time key */
int t_poly1305_raw(uint8_t out[16], const uint8_t *msg, size_t n, const uint8_t key32[32]) {
  Poly p;
  poly_init(&p, key32);
  size_t pos = 0;
  while (n - pos >= 16) { poly_block(&p, msg + pos, 1u << 24); pos += 16; }
  if (pos < n) {
    uint8_t tail[16];
    cm_set(tail, 0, sizeof tail);
    cm_cpy(tail, msg + pos, n - pos);
    tail[n - pos] = 1;   /* standalone Poly1305 partial-block rule (RFC 8439 section 2.5) */
    poly_block(&p, tail, 0);
  }
  poly_finish(&p, out);
  return 1;
}

/* Test exact RFC 8439 section 2.8.2 AEAD with full 12-byte nonce (including nonzero prefix word) */
int t_rfc8439_seal(uint8_t *ct_out, uint8_t tag_out[16], const uint8_t *pt, size_t pt_n,
                   const uint8_t *aad, size_t aad_n, const uint8_t key[32], const uint8_t nonce12[12]) {
  uint32_t st[16], blk[16];
  uint8_t pk[32], block[64], nonce12b[12];
  chacha_state(st, key, nonce12, 0);
  chacha_block(blk, st);
  for (int i = 0; i < 8; i++) st32le(pk + 4 * i, blk[i]);
  cm_cpy(nonce12b, nonce12, 12);
  chacha_state(st, key, nonce12b, 1);
  size_t off = 0;
  while (off < pt_n) {
    uint32_t m = (pt_n - off) < 64 ? (uint32_t)(pt_n - off) : 64u;
    chacha_block(blk, st);
    st[12]++;
    for (int j = 0; j < 16; j++) st32le(block + 4 * j, blk[j]);
    for (uint32_t j = 0; j < m; j++) ct_out[off + j] = pt[off + j] ^ block[j];
    off += m;
  }
  poly_mac(tag_out, aad, aad_n, ct_out, pt_n, pk);
  return 1;
}
