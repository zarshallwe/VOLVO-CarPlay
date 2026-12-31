#pragma once
#include <stddef.h>
void abort(void);
static inline int abs(int v) { return v < 0 ? -v : v; }
