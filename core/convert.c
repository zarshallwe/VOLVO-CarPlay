/* convert.c - a row of a decoded picture (NV12, BT.601, 16 to 235) into blue, green, red and opaque, sixteen dots at a time with the processor's
 * vector unit: dot by dot the map behind the wheel took 23 ms for each picture. Compiled with -mfpu=neon, this file alone. From Lysview 2.0. */
#include <arm_neon.h>
#include "internal.h"

void row_mixed(u8 *to, const u8 *u, const u8 *v, int n)      /* u and v of their own, as FFmpeg has them -> in turn, as the unit's decoder does */
{
  for (; n >= 16; n -= 16, to += 32, u += 16, v += 16) { uint8x16x2_t c = { { vld1q_u8(u), vld1q_u8(v) } }; vst2q_u8(to, c); }
  for (; n > 0; n--) { *to++ = *u++; *to++ = *v++; }
}

void row_colours(u32 *to, const u8 *y, const u8 *uv, int n)      /* one u and v for two dots; what is left of n over a multiple of 16 is not done */
{
  const uint8x8_t black = vdup_n_u8(16), gain = vdup_n_u8(149);
  const int16x8_t middle = vdupq_n_s16(128);
  uint8x16x4_t out;
  out.val[3] = vdupq_n_u8(255);
  for (; n >= 16; n -= 16, to += 16, y += 16, uv += 16) {
    const uint8x16_t l = vld1q_u8(y);
    const uint8x8x2_t c = vld2_u8(uv);
    const int16x8_t u = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(c.val[0])), middle), v = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(c.val[1])), middle);
    const int16x8_t a = vreinterpretq_s16_u16(vshrq_n_u16(vmull_u8(vqsub_u8(vget_low_u8(l), black), gain), 1));      /* all in 1/64 */
    const int16x8_t b = vreinterpretq_s16_u16(vshrq_n_u16(vmull_u8(vqsub_u8(vget_high_u8(l), black), gain), 1));
    const int16x8_t blue = vmulq_n_s16(u, 129), red = vmulq_n_s16(v, 102), green = vmlaq_n_s16(vmulq_n_s16(u, -25), v, -52);
    const int16x8x2_t bb = vzipq_s16(blue, blue), gg = vzipq_s16(green, green), rr = vzipq_s16(red, red);
    out.val[0] = vcombine_u8(vqrshrun_n_s16(vqaddq_s16(a, bb.val[0]), 6), vqrshrun_n_s16(vqaddq_s16(b, bb.val[1]), 6));
    out.val[1] = vcombine_u8(vqrshrun_n_s16(vqaddq_s16(a, gg.val[0]), 6), vqrshrun_n_s16(vqaddq_s16(b, gg.val[1]), 6));
    out.val[2] = vcombine_u8(vqrshrun_n_s16(vqaddq_s16(a, rr.val[0]), 6), vqrshrun_n_s16(vqaddq_s16(b, rr.val[1]), 6));
    vst4q_u8((u8 *)to, out);
  }
}
