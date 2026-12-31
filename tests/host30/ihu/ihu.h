/* tests/host30/ihu/ihu.h - stands in for the unit's header when core/graph30.c is built for the PC (tests/graph30_test.c) */
#pragma once
#include <windows.h>
#include <stdint.h>
#include <string.h>
void *ihu_alloc(size_t n);
void ihu_free(void *p);
void *ihu_read_file(LPCWSTR path, DWORD *size);
BOOL ihu_file_exists(LPCWSTR path);
HANDLE fake_load(const wchar_t *name);
void *fake_function(HANDLE dll, const wchar_t *name);
HANDLE fake_create(const wchar_t *name, DWORD, DWORD, void *, DWORD, DWORD, HANDLE);
BOOL fake_write(HANDLE h, const void *p, DWORD n, DWORD *put, void *o);
BOOL fake_delete(const wchar_t *name);
BOOL fake_close(HANDLE h);
#undef LoadLibraryW
#undef CreateFileW
#undef DeleteFileW
#define LoadLibraryW fake_load
#define GetProcAddressW fake_function
#define CreateFileW fake_create
#define WriteFile fake_write
#define DeleteFileW fake_delete
#define CloseHandle fake_close
