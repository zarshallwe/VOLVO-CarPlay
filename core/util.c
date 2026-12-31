#include "util.h"

int fmt_v(char *out, int cap, const char *f, va_list ap)
{
  int o = 0;
#define PUT(c) do { if (o < cap - 1) out[o] = (char)(c); o++; } while (0)
  for (; *f; f++) {
    if (*f != '%') { PUT(*f); continue; }
    int zero = 0, width = 0;
    f++;
    if (*f == '0') zero = 1;
    while (*f >= '0' && *f <= '9') width = width * 10 + *f++ - '0';
    if (!*f) break;
    if (*f == 's') { const char *s = va_arg(ap, const char *); if (!s) s = "(null)"; while (*s) { PUT(*s); s++; } }
    else if (*f == 'S') { const u16 *s = va_arg(ap, const u16 *); if (s) while (*s) { PUT(*s < 127 && *s > 31 ? *s : '?'); s++; } }
    else if (*f == 'c') { int c = va_arg(ap, int); PUT(c); }
    else if (*f == 'd' || *f == 'u' || *f == 'x') {
      u32 v = va_arg(ap, u32), base = *f == 'x' ? 16 : 10;
      char t[12]; int n = 0, neg = *f == 'd' && (int)v < 0;
      if (neg) v = 0u - v;
      do { u32 d = v % base; t[n++] = (char)(d < 10 ? '0' + d : 'a' + d - 10); v /= base; } while (v);
      if (neg) PUT('-');
      for (int k = n + neg; k < width; k++) PUT(zero ? '0' : ' ');
      while (n) { n--; PUT(t[n]); }                    /* PUT leaves out its argument once the line is full */
    } else PUT(*f);
  }
#undef PUT
  if (o > cap - 1) o = cap - 1;
  if (cap > 0) out[o] = 0;
  return o;
}

int fmt(char *out, int cap, const char *f, ...)
{
  va_list ap;
  va_start(ap, f);
  int n = fmt_v(out, cap, f, ap);
  va_end(ap);
  return n;
}

int str_eq(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }

int str_int(const char *s, int otherwise)
{
  int neg = 0, v = 0, any = 0;
  while (*s == ' ') s++;
  if (*s == '-') { neg = 1; s++; }
  for (; *s >= '0' && *s <= '9'; s++) { v = v * 10 + *s - '0'; any = 1; }
  return any ? neg ? -v : v : otherwise;
}

const char *hex_text(char *out, int cap, const u8 *p, u32 n, u32 most)
{
  int o = 0;
  u32 i;
  out[0] = 0;
  for (i = 0; i < n && i < most && o < cap - 8; i++) o += fmt(out + o, cap - o, i ? " %02x" : "%02x", p[i]);
  if (i < n) fmt(out + o, cap - o, " ...");
  return out;
}

