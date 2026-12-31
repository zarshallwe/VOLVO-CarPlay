#include "alt111.h"
/* test-only shim: encrypt using same ChaCha20 keystream (ctr=1) as decryption */
void t_chacha_enc(uint8_t *out, const uint8_t *in, size_t n, const uint8_t key[32], const uint8_t nonce8[8]) {
  /* a111_chacha_decrypt verifies tag; here we want raw stream xor. Use a111_chacha_tag's keystream indirectly:
   * simplest: compute keystream by decrypting zero bytes? We link alt111_crypto.c so write our own 6-line call via tag is not stream.
   * Instead declare extern not possible (static). So XOR with keystream derived by decrypting zero-block with tag computed for it? no.
   * Cleaner: test shim calls a111_chacha_decrypt on a buffer where we first compute tag of ct? circular.
   * We include a tiny ChaCha20 copy here for test encryption (independent 2nd implementation is fine for cross-check). */
  extern void t_chacha_raw_xor(uint8_t *out, const uint8_t *in, size_t n, const uint8_t key[32], const uint8_t nonce8[8]);
  t_chacha_raw_xor(out, in, n, key, nonce8);
}
