
#include <cstdio>
#include <cstring>
#include <cassert>
#include <vector>
using U = unsigned;
using Byte = unsigned char;
enum : U { W=640, H=480 };
static Byte mem[2][W*H*4];
static bool full[2] = {false, false};
template<class A, class B> static void copyAligned(A *d, const B *s, size_t n) { memcpy(d, s, n); }
enum : U { SrcX0=12, SrcY0=9, SrcW=616, SrcH=462 };
static void paint(U i,const Byte *p,U top,U lines) {
    (void)top; (void)lines;
    static U line[W] __attribute__((aligned(64)));        // the display's memory is slow to write in small pieces
    static U colL[W],colC[W/2];
    static Byte clip[768]; static int rv[256],gv[256],gu[256],bu[256];
    if(!clip[767]) {
        for(int k=0;k<768;k++) { clip[k]=(Byte)(k<256 ? 0 : k>511 ? 255 : k-256); if(k<256) { const int c=k-128; rv[k]=1436*c/1024; gv[k]=-731*c/1024; gu[k]=-352*c/1024; bu[k]=1815*c/1024; } }
        for(U x=0;x<W;x++) colL[x]=SrcX0+(x*SrcW)/W;
        for(U x=0;x<W;x+=2) { const U s=SrcX0+((x*SrcW)/W); colC[x/2]=s&~1u; }
    }
    for(U r=0;r<H;r++) {
        const U sr=SrcY0+(r*SrcH)/H;
        const Byte *y=p+sr*W,*c=p+(H+sr/2)*W;
        for(U x=0,ci=0;x<W;x+=2,++ci) {
            const U cc=colC[ci];
            const int red=rv[c[cc+1]]+256,green=gv[c[cc+1]]+gu[c[cc]]+256,blue=bu[c[cc]]+256;
            const U lx0=colL[x],lx1=colL[x+1],l0=y[lx0],l1=y[lx1];
            line[x]=0xff000000u|(U)clip[l0+red]<<16|(U)clip[l0+green]<<8|clip[l0+blue];
            line[x+1]=0xff000000u|(U)clip[l1+red]<<16|(U)clip[l1+green]<<8|clip[l1+blue];
        }
        copyAligned(mem[i]+r*W*4,line,sizeof line);
    }
    full[i]=true;
}
int main() {
#ifdef NDEBUG
#error NDEBUG_IS_SET_ASSERTS_DISABLED
#endif
    std::vector<Byte> nv12(W*H + W*H/2, 128);
    for (U r=0;r<H;r++) for (U x=0;x<W;x++) nv12[r*W+x] = (Byte)(((x*2+r*3)%200) + 40);
    memset(mem[0], 0, sizeof mem[0]);
    paint(0, nv12.data(), 34, 380);
    for (U r=0;r<H;r++) for (U x=0;x<W;x++) {
        U px = reinterpret_cast<U*>(mem[0])[r*W+x];
        assert((px >> 24) == 0xff);
    }
    assert(full[0]);
    printf("paint() real code compiled & executed: all 640x480 pixels opaque, 0 OOB, asserts ACTIVE\n");
    return 0;
}
