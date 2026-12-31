/* h264.h - just enough of H.264 to find the settings and the key pictures in what the phone sends. From SensusMirror. */
#pragma once
#include "util.h"
#ifdef __cplusplus
extern "C" {
#endif
typedef struct {
  int starts;                                          /* 1: a start code is at the very front */
  int units;                                           /* NAL units */
  u32 types;                                           /* bit n: there is one of type n (1 picture part, 5 key picture, 7 SPS, 8 PPS) */
  int bad;                                             /* a unit with the forbidden bit set, or an empty one */
  u32 body;                                            /* where the first picture part begins, its start code included; ~0: there is none */
  const u8 *sps; u32 sps_bytes;                        /* without the start code */
  const u8 *pps; u32 pps_bytes;
} h264_info;
typedef struct { int profile, constraints, level, width, height, ref_frames, progressive; } h264_sps;
void h264_look(h264_info *i, const u8 *p, u32 n);      /* reads all of it */
/* what comes from the phone: each unit with its length in front, 4 bytes, the highest first. The decoder wants start codes, which are as long: they
 * take the place of the lengths. Reads no more than the front of each unit; what has no lengths is left as it is, and goes to h264_look */
void h264_take(h264_info *i, u8 *p, u32 n);
int h264_read_sps(h264_sps *s, const u8 *p, u32 n);    /* 1: understood */
#ifdef __cplusplus
}
#endif
