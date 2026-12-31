/* alt111_crypto.c - self-contained ChaCha20-Poly1305 (RFC 8439) and AES-128-CTR. No external dependencies. */
#include "alt111.h"

static void cm_set(uint8_t *d, uint8_t v, size_t n) { while (n--) *d++ = v; }
static void cm_cpy(uint8_t *d, const uint8_t *s, size_t n) { while (n--) *d++ = *s++; }

static uint32_t rotl32(uint32_t x, int n) { return (x << n) | (x >> (32 - n)); }
static uint32_t ld32le(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }
static void st32le(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }

#define QR(a, b, c, d) do { a += b; d ^= a; d = rotl32(d, 16); c += d; b ^= c; b = rotl32(b, 12); a += b; d ^= a; d = rotl32(d, 8); c += d; b ^= c; b = rotl32(b, 7); } while (0)

static void chacha_block(uint32_t out[16], const uint32_t st[16])
{
  uint32_t x[16];
  for (int i = 0; i < 16; i++) x[i] = st[i];
  for (int r = 0; r < 10; r++) {
    QR(x[0], x[4], x[8], x[12]);
    QR(x[1], x[5], x[9], x[13]);
    QR(x[2], x[6], x[10], x[14]);
    QR(x[3], x[7], x[11], x[15]);
    QR(x[0], x[5], x[10], x[15]);
    QR(x[1], x[6], x[11], x[12]);
    QR(x[2], x[7], x[8], x[13]);
    QR(x[3], x[4], x[9], x[14]);
  }
  for (int i = 0; i < 16; i++) out[i] = x[i] + st[i];
}

static void chacha_state(uint32_t st[16], const uint8_t key[32], const uint8_t nonce12[12], uint32_t counter)
{
  st[0] = 0x61707865u; st[1] = 0x3320646eu; st[2] = 0x79622d32u; st[3] = 0x6b206574u;
  for (int i = 0; i < 8; i++) st[4 + i] = ld32le(key + 4 * i);
  st[12] = counter;
  st[13] = ld32le(nonce12);
  st[14] = ld32le(nonce12 + 4);
  st[15] = ld32le(nonce12 + 8);
}

/* ---- Poly1305 (26-bit limbs, 5 limbs) ---- */
typedef struct { uint32_t r[5], h[5], pad[4]; } Poly;

static void poly_init(Poly *p, const uint8_t k[32])
{
  uint32_t r0 = ld32le(k + 0), r1 = ld32le(k + 4), r2 = ld32le(k + 8), r3 = ld32le(k + 12);
  p->r[0] = r0 & 0x3ffffffu;
  p->r[1] = ((r0 >> 26) | (r1 << 6)) & 0x3ffff03u;
  p->r[2] = ((r1 >> 20) | (r2 << 12)) & 0x3ffc0ffu;
  p->r[3] = ((r2 >> 14) | (r3 << 18)) & 0x3f03fffu;
  p->r[4] = (r3 >> 8) & 0x00fffffu;
  for (int i = 0; i < 5; i++) p->h[i] = 0;
  for (int i = 0; i < 4; i++) p->pad[i] = ld32le(k + 16 + 4 * i);
}

static void poly_block(Poly *p, const uint8_t m[16], uint32_t hibit)
{
  uint64_t d[5];
  uint32_t t0 = ld32le(m + 0), t1 = ld32le(m + 4), t2 = ld32le(m + 8), t3 = ld32le(m + 12);
  uint32_t h[5];
  uint32_t c;
  p->h[0] += t0 & 0x3ffffffu;
  p->h[1] += ((t0 >> 26) | (t1 << 6)) & 0x3ffffffu;
  p->h[2] += ((t1 >> 20) | (t2 << 12)) & 0x3ffffffu;
  p->h[3] += ((t2 >> 14) | (t3 << 18)) & 0x3ffffffu;
  p->h[4] += (t3 >> 8) | hibit;

  d[0] = (uint64_t)p->h[0] * p->r[0] + (uint64_t)p->h[1] * (p->r[4] * 5) + (uint64_t)p->h[2] * (p->r[3] * 5) + (uint64_t)p->h[3] * (p->r[2] * 5) + (uint64_t)p->h[4] * (p->r[1] * 5);
  d[1] = (uint64_t)p->h[0] * p->r[1] + (uint64_t)p->h[1] * p->r[0] + (uint64_t)p->h[2] * (p->r[4] * 5) + (uint64_t)p->h[3] * (p->r[3] * 5) + (uint64_t)p->h[4] * (p->r[2] * 5);
  d[2] = (uint64_t)p->h[0] * p->r[2] + (uint64_t)p->h[1] * p->r[1] + (uint64_t)p->h[2] * p->r[0] + (uint64_t)p->h[3] * (p->r[4] * 5) + (uint64_t)p->h[4] * (p->r[3] * 5);
  d[3] = (uint64_t)p->h[0] * p->r[3] + (uint64_t)p->h[1] * p->r[2] + (uint64_t)p->h[2] * p->r[1] + (uint64_t)p->h[3] * p->r[0] + (uint64_t)p->h[4] * (p->r[4] * 5);
  d[4] = (uint64_t)p->h[0] * p->r[4] + (uint64_t)p->h[1] * p->r[3] + (uint64_t)p->h[2] * p->r[2] + (uint64_t)p->h[3] * p->r[1] + (uint64_t)p->h[4] * p->r[0];

  c = (uint32_t)(d[0] >> 26); h[0] = (uint32_t)d[0] & 0x3ffffffu; d[1] += c;
  c = (uint32_t)(d[1] >> 26); h[1] = (uint32_t)d[1] & 0x3ffffffu; d[2] += c;
  c = (uint32_t)(d[2] >> 26); h[2] = (uint32_t)d[2] & 0x3ffffffu; d[3] += c;
  c = (uint32_t)(d[3] >> 26); h[3] = (uint32_t)d[3] & 0x3ffffffu; d[4] += c;
  c = (uint32_t)(d[4] >> 26); h[4] = (uint32_t)d[4] & 0x3ffffffu;
  h[0] += c * 5;
  c = h[0] >> 26; h[0] &= 0x3ffffffu; h[1] += c;
  for (int i = 0; i < 5; i++) p->h[i] = h[i];
}

/* RFC 8439 AEAD framing: AAD || pad16(AAD) || CT || pad16(CT) || le64(aad_len) || le64(ct_len)
 * is fed to Poly1305 as ONE 16-aligned stream: pad16 pads with pure zero bytes (NO 0x01 byte),
 * and every 16-byte block (including the zero-padded tail) is absorbed as a full block (hibit = 2^24).
 * Verified against Windows CNG bcrypt.dll and real DipoClient.dll (0x2c878/0x2c920/0x2caf0) machine code. */
static void poly_absorb_pad16(Poly *p, const uint8_t *m, size_t n)
{
  while (n >= 16) { poly_block(p, m, 1u << 24); m += 16; n -= 16; }
  if (n) {
    uint8_t tail[16];
    cm_set(tail, 0, sizeof tail);
    cm_cpy(tail, m, n);
    poly_block(p, tail, 1u << 24);
  }
}

static void poly_finish(Poly *p, uint8_t out[16])
{
  uint32_t h0, h1, h2, h3, h4, c, g0, g1, g2, g3, g4, mask;
  uint64_t f;
  c = p->h[1] >> 26; p->h[1] &= 0x3ffffffu; p->h[2] += c;
  c = p->h[2] >> 26; p->h[2] &= 0x3ffffffu; p->h[3] += c;
  c = p->h[3] >> 26; p->h[3] &= 0x3ffffffu; p->h[4] += c;
  c = p->h[4] >> 26; p->h[4] &= 0x3ffffffu; p->h[0] += c * 5;
  c = p->h[0] >> 26; p->h[0] &= 0x3ffffffu; p->h[1] += c;

  h0 = p->h[0]; h1 = p->h[1]; h2 = p->h[2]; h3 = p->h[3]; h4 = p->h[4];
  g0 = h0 + 5; c = g0 >> 26; g0 &= 0x3ffffffu;
  g1 = h1 + c; c = g1 >> 26; g1 &= 0x3ffffffu;
  g2 = h2 + c; c = g2 >> 26; g2 &= 0x3ffffffu;
  g3 = h3 + c; c = g3 >> 26; g3 &= 0x3ffffffu;
  g4 = h4 + c - (1u << 26);
  mask = (g4 >> 31) - 1u;
  h0 = (h0 & ~mask) | (g0 & mask);
  h1 = (h1 & ~mask) | (g1 & mask);
  h2 = (h2 & ~mask) | (g2 & mask);
  h3 = (h3 & ~mask) | (g3 & mask);
  h4 = (h4 & ~mask) | (g4 & mask);

  f = (uint64_t)(h0 | (h1 << 26)) + p->pad[0]; st32le(out + 0, (uint32_t)f);
  f = (uint64_t)((h1 >> 6) | (h2 << 20)) + p->pad[1] + (f >> 32); st32le(out + 4, (uint32_t)f);
  f = (uint64_t)((h2 >> 12) | (h3 << 14)) + p->pad[2] + (f >> 32); st32le(out + 8, (uint32_t)f);
  f = (uint64_t)((h3 >> 18) | (h4 << 8)) + p->pad[3] + (f >> 32); st32le(out + 12, (uint32_t)f);
}

static void poly_mac(uint8_t out[16], const uint8_t *aad, size_t aad_len, const uint8_t *ct, size_t ct_len, const uint8_t poly_key[32])
{
  Poly p;
  uint8_t le[16];
  poly_init(&p, poly_key);
  poly_absorb_pad16(&p, aad, aad_len);
  poly_absorb_pad16(&p, ct, ct_len);
  st32le(le + 0, (uint32_t)((uint64_t)aad_len & 0xffffffffu));
  st32le(le + 4, (uint32_t)((uint64_t)aad_len >> 32));
  st32le(le + 8, (uint32_t)((uint64_t)ct_len & 0xffffffffu));
  st32le(le + 12, (uint32_t)((uint64_t)ct_len >> 32));
  poly_block(&p, le, 1u << 24);   /* full 16-byte length block: hibit 2^24 as usual full block */
  poly_finish(&p, out);
}

static void poly_key_for(const uint8_t key[32], const uint8_t nonce8[8], uint8_t pk[32])
{
  uint32_t st[16], out[16];
  uint8_t nonce12[12] = { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };
  cm_cpy(nonce12 + 4, nonce8, 8);
  chacha_state(st, key, nonce12, 0);
  chacha_block(out, st);
  for (int i = 0; i < 8; i++) st32le(pk + 4 * i, out[i]);
}

static void chacha_xor_nonce(uint8_t *out, const uint8_t *in, size_t n, const uint8_t key[32], const uint8_t nonce8[8], uint32_t counter)
{
  uint32_t st[16], ks[16];
  uint8_t block[64], nonce12[12] = { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 };
  cm_cpy(nonce12 + 4, nonce8, 8);
  chacha_state(st, key, nonce12, counter);
  while (n) {
    uint32_t i, m = n < 64 ? (uint32_t)n : 64u;
    chacha_block(ks, st);
    st[12]++;
    for (int j = 0; j < 16; j++) st32le(block + 4 * j, ks[j]);
    for (i = 0; i < m; i++) out[i] = (uint8_t)(in[i] ^ block[i]);
    out += m; in += m; n -= m;
  }
}

void a111_chacha_tag(uint8_t tag_out[16], const uint8_t *ct, size_t ct_len,
                     const uint8_t *aad, size_t aad_len, const uint8_t key[32], const uint8_t nonce8[8])
{
  uint8_t pk[32];
  poly_key_for(key, nonce8, pk);
  poly_mac(tag_out, aad, aad_len, ct, ct_len, pk);
}

int a111_chacha_decrypt(uint8_t *out, const uint8_t *ct, size_t ct_len, const uint8_t tag[16],
                        const uint8_t *aad, size_t aad_len, const uint8_t key[32], const uint8_t nonce8[8])
{
  uint8_t want[16];
  uint8_t diff = 0;
  a111_chacha_tag(want, ct, ct_len, aad, aad_len, key, nonce8);
  for (int i = 0; i < 16; i++) diff |= (uint8_t)(want[i] ^ tag[i]);
  if (diff != 0) return 0;
  chacha_xor_nonce(out, ct, ct_len, key, nonce8, 1);
  return 1;
}

/* ---- AES-128 (only ECB block encrypt needed for CTR) ---- */
static const uint8_t sbox[256] = {
  0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
  0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
  0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
  0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
  0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
  0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
  0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
  0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
  0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
  0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
  0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
  0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
  0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
  0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
  0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
  0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16
};
static const uint8_t rcon[10] = { 0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36 };

typedef struct { uint8_t rk[176]; } AesKey;

static void aes_expand(AesKey *k, const uint8_t key[16])
{
  cm_cpy(k->rk, key, 16);
  uint32_t bytes = 16, r = 0;
  uint8_t t[4];
  while (bytes < 176) {
    for (int i = 0; i < 4; i++) t[i] = k->rk[bytes - 4 + i];
    if ((bytes & 15u) == 0) {
      uint8_t tmp = t[0]; t[0] = sbox[t[1]] ^ rcon[r++]; t[1] = sbox[t[2]]; t[2] = sbox[t[3]]; t[3] = sbox[tmp];
    }
    for (int i = 0; i < 4; i++) { k->rk[bytes] = k->rk[bytes - 16] ^ t[i]; bytes++; }
  }
}

static uint8_t xtime(uint8_t x) { return (uint8_t)((x << 1) ^ ((x >> 7) * 0x1b)); }

static void aes_encrypt_block(uint8_t out[16], const uint8_t in[16], const AesKey *k)
{
  uint8_t s[16], t[16];
  for (int i = 0; i < 16; i++) s[i] = in[i] ^ k->rk[i];
  for (int round = 1; round <= 10; round++) {
    for (int i = 0; i < 16; i++) s[i] = sbox[s[i]];
    /* shift rows */
    t[0]=s[0]; t[1]=s[5]; t[2]=s[10]; t[3]=s[15];
    t[4]=s[4]; t[5]=s[9]; t[6]=s[14]; t[7]=s[3];
    t[8]=s[8]; t[9]=s[13]; t[10]=s[2]; t[11]=s[7];
    t[12]=s[12]; t[13]=s[1]; t[14]=s[6]; t[15]=s[11];
    for (int i = 0; i < 16; i++) s[i] = t[i];
    if (round != 10) {
      for (int c = 0; c < 4; c++) {
        uint8_t *col = s + 4 * c;
        uint8_t a0=col[0], a1=col[1], a2=col[2], a3=col[3], x = a0 ^ a1 ^ a2 ^ a3;
        col[0] ^= x ^ xtime(a0 ^ a1);
        col[1] ^= x ^ xtime(a1 ^ a2);
        col[2] ^= x ^ xtime(a2 ^ a3);
        col[3] ^= x ^ xtime(a3 ^ a0);
      }
    }
    for (int i = 0; i < 16; i++) s[i] ^= k->rk[round * 16 + i];
  }
  cm_cpy(out, s, 16);
}

void a111_aes_init(Alt111Aes *s, const uint8_t key[16], const uint8_t iv[16])
{
  cm_cpy(s->key, key, 16);
  cm_cpy(s->ctr, iv, 16);
  cm_set(s->ks, 0, 16);
  s->used = 16;   /* first crypt call generates keystream for initial ctr */
}

void a111_aes_crypt(Alt111Aes *s, uint8_t *out, const uint8_t *in, size_t n)
{
  AesKey k;
  aes_expand(&k, s->key);
  for (size_t i = 0; i < n; i++) {
    if (s->used == 16) {
      aes_encrypt_block(s->ks, s->ctr, &k);
      /* big-endian 128-bit counter increment */
      for (int j = 15; j >= 0; j--) { s->ctr[j] = (uint8_t)(s->ctr[j] + 1); if (s->ctr[j] != 0) break; }
      s->used = 0;
    }
    out[i] = (uint8_t)(in[i] ^ s->ks[s->used++]);
  }
}

void a111_crypto_reset(Alt111Crypto *c, int mode, const uint8_t *key, const uint8_t *iv)
{
  cm_set((uint8_t *)c, 0, sizeof *c);
  c->mode = mode;
  if (key) cm_cpy(c->key, key, mode == 1 ? 32 : 16);
  if (mode == 2 && iv) a111_aes_init(&c->aes, c->key, iv);
}
