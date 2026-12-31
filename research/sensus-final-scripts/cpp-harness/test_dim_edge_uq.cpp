#include <cstdio>
#include <cstring>
#include "work_final/src/dim_edge.h"
int main(int argc, char **argv) {
    if (argc < 3) return 2;
    FILE *fi = fopen(argv[1], "rb"); if (!fi) return 3;
    FILE *fo = fopen(argv[2], "wb"); if (!fo) { fclose(fi); return 4; }
    static unsigned char buf[dim_edge::DE_BYTES];
    size_t n = fread(buf, 1, sizeof buf, fi); fclose(fi);
    if (n != sizeof buf) { fclose(fo); return 5; }
    dim_edge::apply(buf);
    fwrite(buf, 1, sizeof buf, fo); fclose(fo);
    return 0;
}
