#pragma once
double rint(double), exp2(double), log2(double), pow(double, double), exp(double), log(double), floor(double), ceil(double), sqrt(double), fabs(double), hypot(double, double), trunc(double), round(double);
float rintf(float), log2f(float), powf(float, float), truncf(float), roundf(float), sqrtf(float), fabsf(float);
long lrint(double), lrintf(float);
long long llrint(double), llrintf(float);
#define M_PI 3.14159265358979323846
#define NAN __builtin_nanf("")
#define INFINITY __builtin_inff()
#define isnan __builtin_isnan
#define isinf __builtin_isinf
#define isfinite __builtin_isfinite
