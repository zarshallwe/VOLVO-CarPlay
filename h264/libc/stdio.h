#pragma once
#include <stddef.h>
#include <stdarg.h>
typedef struct FILE FILE;
int snprintf(char *, size_t, const char *, ...);
enum { SEEK_SET, SEEK_CUR, SEEK_END };
