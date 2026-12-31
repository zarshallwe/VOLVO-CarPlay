/* decoder.h - H.264 on the processor: FFmpeg's decoder (../ffmpeg) with decoder.c in place of the rest of FFmpeg. One decoder, for one thread. */
#pragma once
enum { SOFT_PADDING = 64, SOFT_WIDEST = 1280, SOFT_HIGHEST = 1024 };
typedef struct { const unsigned char *y, *u, *v; int row, uv_row, w, h; } soft_picture;
int soft_open(void);                                   /* 1: it can begin */
int soft_decode(const unsigned char *p, int n, soft_picture *out);      /* a picture with its start codes and SOFT_PADDING zeros behind it. 1: out, until the next call; 0: only settings; -1: broken, a whole one is needed next */
void soft_close(void);
const char *soft_said(void);                           /* the first complaint of the last call */
