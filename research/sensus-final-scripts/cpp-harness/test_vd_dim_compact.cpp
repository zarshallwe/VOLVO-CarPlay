#include <cstdio>
#include <cstring>
#include "dim_compact.h"

static unsigned char guarded[64 + 640 * 480 * 3 / 2 + 64];

static void loadSnapshot(const unsigned char *nv) {
    for (int i = 0; i < dim_compact::W * dim_compact::H; ++i) dim_compact::Ys[i] = nv[i];
    for (int by = 0; by < dim_compact::H / 2; ++by) {
        for (int bx = 0; bx < dim_compact::W / 2; ++bx) {
            const unsigned char *uv = nv + dim_compact::W * dim_compact::H + by * dim_compact::W + bx * 2;
            dim_compact::Us[by * (dim_compact::W / 2) + bx] = uv[0];
            dim_compact::Vs[by * (dim_compact::W / 2) + bx] = uv[1];
        }
    }
}

static void dumpPlan(const dim_compact::Plan &p) {
    std::printf("PLAN ok=%d top=%d eta=%d twoL=%d nx=%d ny=%d nw=%d nh=%d nr=%d "
                "r1sx=%d r1sy=%d r1sw=%d r1sh=%d r1dx=%d r1dy=%d r1dw=%d r1dh=%d "
                "r2sx=%d r2sy=%d r2sw=%d r2sh=%d r2dx=%d r2dy=%d r2dw=%d r2dh=%d "
                "ex=%d ey=%d edw=%d edh=%d er=%d "
                "cx0=%d cy0=%d cx1=%d cy1=%d bg=%d gy=%d cu=%d bp=%d\n",
        p.ok?1:0, p.drawTop?1:0, p.drawEta?1:0, p.hasLine2?1:0,
        p.nx0,p.ny0,p.nw,p.nh,p.nr,
        p.r1.sx0,p.r1.sy0,p.r1.sw,p.r1.sh,p.r1.dx,p.r1.dy,p.r1.dw,p.r1.dh,
        p.r2.sx0,p.r2.sy0,p.r2.sw,p.r2.sh,p.r2.dx,p.r2.dy,p.r2.dw,p.r2.dh,
        p.ex0,p.ey0,p.edw,p.edh,p.er,
        p.cx0,p.cy0,p.cx1,p.cy1,p.bgY,p.gY,p.cardU,p.bluePct);
}

int main(int argc, char **argv) {
    if (argc < 3) { std::printf("usage: driver in.nv12 out.nv12 [probe]\n"); return 2; }
    FILE *fi = std::fopen(argv[1], "rb");
    if (!fi) { std::printf("cannot open input\n"); return 3; }
    const size_t N = 640u * 480u * 3u / 2u;
    std::memset(guarded, 0xA5, sizeof guarded);
    size_t n = std::fread(guarded + 64, 1, N, fi);
    std::fclose(fi);
    if (n != N) { std::printf("short read %zu\n", n); return 4; }

    if (argc >= 4) {
        loadSnapshot(guarded + 64);
        dim_compact::Plan p;
        dim_compact::buildPlan(p);
        dumpPlan(p);
    }

    dim_compact::apply(guarded + 64, 640u, 480u);
    for (int i = 0; i < 64; ++i) {
        if (guarded[i] != 0xA5 || guarded[64 + N + i] != 0xA5) {
            std::printf("CANARY VIOLATION at %d\n", i);
            return 5;
        }
    }
    {
        static unsigned char smallBuf[640u * 480u * 3u / 2u];
        std::memset(smallBuf, 0x5A, sizeof smallBuf);
        dim_compact::apply(smallBuf, 748u, 856u);
        for (size_t k = 0; k < sizeof smallBuf; ++k) if (smallBuf[k] != 0x5A) return 7;
    }

    FILE *fo = std::fopen(argv[2], "wb");
    if (!fo) { std::printf("cannot open output\n"); return 6; }
    std::fwrite(guarded + 64, 1, N, fo);
    std::fclose(fo);
    std::printf("OK canaries intact\n");
    return 0;
}
