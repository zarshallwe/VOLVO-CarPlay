FFmpeg 7.1.6, the files its H.264 decoder needs and no others, unmodified, in their own folders.

  from     https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz
  SHA-256  d1406dea139dba8b99409d78222272fe25fe30cc5dad7e11c70874f45e4ed17f
  signed   by the FFmpeg release signing key, FCF9 86EA 15E6 E293 A564 4F10 B432 2F04 D676 58D8

Licence: LGPL 2.1 or later, COPYING.LGPLv2.1. None of the files is one of those that LICENSE.md names as GPL.

There is no configure here: ihu/h264/config.h says what is on, ihu/h264/h264.c stands in for the rest of FFmpeg, and
FF_C and FF_ARM in build.py are the files that are compiled. The others are included by them.
