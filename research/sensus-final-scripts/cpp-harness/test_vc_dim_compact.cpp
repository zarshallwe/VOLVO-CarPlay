#include <cstdio>
#include <cstring>
#include "dim_compact.h"

static unsigned char guarded[64 + 640 * 480 * 3 / 2 + 64];

static void loadSnapshot(const unsigned char *nv) {
    for (int y = 0; y < dim_compact::H; ++y)
        for (int x = 0; x < dim_compact::W; ++x)
            dim_compact::Ys[y * dim_compact::W + x] = nv[y * dim_compact::W + x];
    for (int by = 0; by < dim_compact::H / 2; ++by) {
        for (int bx = 0; bx < dim_compact::W / 2; ++bx) {
            const unsigned char *uv = nv + dim_compact::W * dim_compact::H + by * dim_compact::W + bx * 2;
            dim_compact::Us[by * (dim_compact::W / 2) + bx] = uv[0];
            dim_compact::Vs[by * (dim_compact::W / 2) + bx] = uv[1];
        }
    }
    for (int y = dim_compact::TopY; y < dim_compact::BotY; ++y) {
        for (int x = dim_compact::MinX; x <= dim_compact::MaxX; ++x) {
            int m = 255;
            const int xa = dim_compact::iMax(0, x - 8), xb = dim_compact::iMin(dim_compact::W - 1, x + 8);
            for (int xx = xa; xx <= xb; ++xx) { const int v = dim_compact::Ys[y * dim_compact::W + xx]; if (v < m) m = v; }
            dim_compact::Hm[y * dim_compact::W + x] = (unsigned char)m;
        }
    }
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
        std::printf("PLAN ok=%d twoB=%d cy=%d..%d cx=%d..%d sd=%d,%d,%d,%d b0=%d,%d,%d,%d,%d,%d b1=%d,%d,%d,%d,%d,%d ed=%d,%d,%d,%d drawTop=%d drawEta=%d fillCard=%d fillEta=%d e=%d,%d,%d,%d es=%d,%d\n",
            p.ok ? 1 : 0, p.twoBands ? 1 : 0, p.cy0, p.cy1, p.cx0, p.cx1,
            p.sdx0, p.sdy0, p.sdw, p.sdh,
            p.b0.sx0, p.b0.sy0, p.b0.w, p.b0.h, p.b0.dx, p.b0.dy,
            p.b1.sx0, p.b1.sy0, p.b1.w, p.b1.h, p.b1.dx, p.b1.dy,
            p.edx0, p.edy0, p.edw, p.edh,
            p.drawTop ? 1 : 0, p.drawEta ? 1 : 0, p.fillCard ? 1 : 0, p.fillEta ? 1 : 0,
            p.efx0, p.efy0, p.efx1, p.efy1, p.esx0, p.esy0);
    }

    dim_compact::apply(guarded + 64, 640u, 480u);
    for (int i = 0; i < 64; ++i) {
        if (guarded[i] != 0xA5 || guarded[64 + N + i] != 0xA5) {
            std::printf("CANARY VIOLATION at %d\n", i);
            return 5;
        }
    }
    // Also verify non-matching resolution returns untouched:
    {
        static unsigned char smallBuf[640u * 480u * 3u / 2u];
        std::memset(smallBuf, 0x5A, sizeof smallBuf);
        dim_compact::apply(smallBuf, 768u, 1024u);
        for (size_t k = 0; k < sizeof smallBuf; ++k)
            if (smallBuf[k] != 0x5A) return 7;
    }

    FILE *fo = std::fopen(argv[2], "wb");
    if (!fo) { std::printf("cannot open output\n"); return 6; }
    std::fwrite(guarded + 64, 1, N, fo);
    std::fclose(fo);
    std::printf("OK canaries intact\n");
    return 0;
}
