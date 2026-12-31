# coredll functions on top of ihu/openihu/spec/coredll.spec. All of them are in the export table of a 3.2 unit's coredll.dll.
@dll COREDLL.dll
BOOL MoveFileW(LPCWSTR from, LPCWSTR to);
BOOL DeviceIoControl(HANDLE h, DWORD code, void *in, DWORD in_n, void *out, DWORD out_n, DWORD *got, void *ovl);
void InitializeCriticalSection(void *cs);
void EnterCriticalSection(void *cs);
void LeaveCriticalSection(void *cs);
BOOL SetThreadPriority(HANDLE thread, int priority);
void GetLocalTime(void *st);
void GetSystemTime(void *st);
void GlobalMemoryStatus(void *ms);
BOOL GetDiskFreeSpaceExW(LPCWSTR dir, void *avail, void *total, void *free);
BOOL CeGenRandom(DWORD n, BYTE *out);
