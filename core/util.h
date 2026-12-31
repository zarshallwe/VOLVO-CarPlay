/* util.h - small helpers that need neither Windows nor a C library */
#pragma once
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#ifdef __cplusplus
extern "C" {
#endif
void *memcpy(void *d, const void *s, size_t n);
void *memmove(void *d, const void *s, size_t n);
void *memset(void *d, int c, size_t n);
int memcmp(const void *a, const void *b, size_t n);
size_t strlen(const char *s);

/* %d %u %x %s %c %% with an optional zero-padded width (%02x), %S: a 16-bit string. Always terminated. Returns the length. */
int fmt_v(char *out, int cap, const char *f, va_list ap);
int fmt(char *out, int cap, const char *f, ...);
int str_eq(const char *a, const char *b);
int str_int(const char *s, int otherwise);
/* "aa bb cc ..." of at most `most` bytes */
const char *hex_text(char *out, int cap, const u8 *p, u32 n, u32 most);
#ifdef __cplusplus
}
#endif
