/* tests/host30/posix/windows.h - the little of Win32 that core/graph30.c and its test need, on Linux: threads, mutexes, events with names, the clock.
 * For 32-bit programs only, as graph30.c keeps addresses in 32 bits. One lock and one condition for everything: slow, and simple. */
#pragma once
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <errno.h>
#include <wchar.h>
typedef void *HANDLE; typedef uint32_t DWORD; typedef int BOOL; typedef int LONG; typedef unsigned short WORD; typedef unsigned char BYTE;
typedef const wchar_t *LPCWSTR;
#define WINAPI
#define INFINITE 0xFFFFFFFFu
#define INVALID_HANDLE_VALUE ((HANDLE)-1)
#define GENERIC_WRITE 0x40000000u
#define CREATE_ALWAYS 2
#define FILE_ATTRIBUTE_NORMAL 0x80
#define InterlockedIncrement(p) __sync_add_and_fetch((p), 1)
#define InterlockedDecrement(p) __sync_sub_and_fetch((p), 1)
enum { K_EVENT = 1, K_MUTEX };
typedef struct k_object { int kind, manual, set, held, refs; pthread_t owner; const wchar_t *name; struct k_object *next; } k_object;
static pthread_mutex_t k_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t k_cond = PTHREAD_COND_INITIALIZER;
static k_object *k_named;
static __thread DWORD k_error;
static inline void SetLastError(DWORD e) { k_error = e; }
static inline DWORD GetLastError(void) { return k_error; }
static inline DWORD GetTickCount(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (DWORD)(t.tv_sec * 1000 + t.tv_nsec / 1000000); }
static inline void Sleep(DWORD ms) { struct timespec t = { ms / 1000, (long)(ms % 1000) * 1000000 }; if (ms == INFINITE) for (;;) { t.tv_sec = 1000; nanosleep(&t, 0); } nanosleep(&t, 0); }
static inline HANDLE k_make(int kind, int manual, int set, const wchar_t *name)
{
  pthread_mutex_lock(&k_lock);
  k_object *o = 0;
  k_error = 0;
  if (name) for (o = k_named; o && wcscmp(o->name, name); o = o->next) ;
  if (o) { o->refs++; k_error = 183; }
  else if ((o = calloc(1, sizeof *o))) { o->kind = kind; o->manual = manual; o->set = set; o->refs = 1; o->name = name; if (name) { o->next = k_named; k_named = o; } }
  pthread_mutex_unlock(&k_lock);
  return o;
}
static inline HANDLE CreateEventW(void *a, BOOL manual, BOOL set, const wchar_t *name) { (void)a; return k_make(K_EVENT, manual, set, name); }
static inline HANDLE CreateMutexW(void *a, BOOL held, const wchar_t *name) { (void)a; (void)held; return k_make(K_MUTEX, 0, 0, name); }
static inline BOOL CloseHandle(HANDLE h)
{
  k_object *o = h, **p;
  pthread_mutex_lock(&k_lock);
  if (!--o->refs) { if (o->name) for (p = &k_named; *p; p = &(*p)->next) if (*p == o) { *p = o->next; break; } free(o); }
  pthread_mutex_unlock(&k_lock);
  return 1;
}
static inline BOOL k_set(HANDLE h, int v) { pthread_mutex_lock(&k_lock); ((k_object *)h)->set = v; pthread_cond_broadcast(&k_cond); pthread_mutex_unlock(&k_lock); return 1; }
#define SetEvent(h) k_set((h), 1)
#define ResetEvent(h) k_set((h), 0)
static inline BOOL ReleaseMutex(HANDLE h)
{
  k_object *o = h;
  pthread_mutex_lock(&k_lock);
  int mine = o->held && pthread_equal(o->owner, pthread_self());
  if (mine && !--o->held) pthread_cond_broadcast(&k_cond);
  pthread_mutex_unlock(&k_lock);
  return mine;
}
static inline DWORD WaitForSingleObject(HANDLE h, DWORD ms)
{
  k_object *o = h;
  struct timespec until;
  DWORD r = 0;
  clock_gettime(CLOCK_REALTIME, &until);
  until.tv_sec += ms == INFINITE ? 100000 : ms / 1000; until.tv_nsec += ms == INFINITE ? 0 : (long)(ms % 1000) * 1000000;
  if (until.tv_nsec >= 1000000000) { until.tv_nsec -= 1000000000; until.tv_sec++; }
  pthread_mutex_lock(&k_lock);
  for (;;) {
    if (o->kind == K_MUTEX && (!o->held || pthread_equal(o->owner, pthread_self()))) { o->held++; o->owner = pthread_self(); break; }
    if (o->kind == K_EVENT && o->set) { if (!o->manual) o->set = 0; break; }
    if (pthread_cond_timedwait(&k_cond, &k_lock, &until) == ETIMEDOUT) { r = 258; break; }
  }
  pthread_mutex_unlock(&k_lock);
  return r;
}
typedef struct { DWORD (*fn)(void *); void *arg; k_object *over; } k_start;
static void *k_door(void *p) { k_start s = *(k_start *)p; free(p); s.fn(s.arg); k_set(s.over, 1); CloseHandle(s.over); return 0; }
static inline HANDLE CreateThread(void *a, size_t stack, DWORD (*fn)(void *), void *arg, DWORD flags, DWORD *id)
{
  pthread_t t; pthread_attr_t at; k_start *s = malloc(sizeof *s);
  (void)a; (void)stack; (void)flags; (void)id;
  k_object *o = k_make(K_EVENT, 1, 0, 0);              /* a thread's handle is an event that stays set once it has ended; one reference is the thread's */
  if (!o) return 0;
  o->refs = 2;
  s->fn = fn; s->arg = arg; s->over = o;
  pthread_attr_init(&at); pthread_attr_setdetachstate(&at, PTHREAD_CREATE_DETACHED);
  return pthread_create(&t, &at, k_door, s) ? 0 : o;
}
