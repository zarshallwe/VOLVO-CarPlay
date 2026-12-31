#pragma once
// A CarPlay session as the car's side: the control line (RTSP), the line of events, the
// clock and the two screens. After LIVI (stack.rs and its parts, info.rs, hid.rs, timing.rs,
// livi-screen-stream). The pictures of the main screen go to the app through shared.h, those
// of the map to the decoder of this program. Sound goes to the app the same way, and
// the microphone comes from it.
#include "sock.h"
#include "plist.h"
#include "pairing.h"
#include "shared.h"
#include "copy.h"
#include "flow.h"
namespace session {
using sock::S; using sock::None; using sock::Address;
using plist::Big; using plist::Ref; using plist::Node;
enum : unsigned { Control=0, Events, Screen, Map, Clock, Alive, Sound, Doors=Sound+6 };
static S door[Doors];
static unsigned port[Doors];
static check::Status *status;
static unsigned heard;                                    // when the phone last said something
static const char MainId[]="4d6f1f5e-5a0c-4c57-9d5b-0c1b7e2a0001",MapId[]="4d6f1f5e-5a0c-4c57-9d5b-0c1b7e2a0002";
// What the phone draws for the driver display is left to the phone: Google Maps brings its own
// picture there, Apple Maps the map with the route (both seen in the car).
static const char MapUrl[]="maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=user";
static const char ListType[]="application/x-apple-binary-plist";
enum : unsigned { Width=748, Height=856, MapWidth=640, MapHeight=480 };
static bool openDoors() {
    for(unsigned base=52100;base<52200;base+=20) {
        unsigned i=0;
        for(;i<Doors;i++) if((door[i]=sock::door(port[i]=base+i,i>=Clock))==None) break;
        if(i==Doors) return true;
        ihu_log(L"[net] door %u: %d",base+i,sock::fault());
        while(i) { sock::close(door[--i]); door[i]=None; }
    }
    return false;
}
// ---- the clock: seconds since 1900 and a fraction, moved to the phone's
static struct { Big offset,asked; bool set; S out; Address phone; unsigned last; } clock_;
static Big now() {
    static unsigned last; static Big turns;
    const unsigned t=GetTickCount();
    if(t<last) turns+=1;
    last=t;
    // 2^32 ms are 4294967 s and 296 ms
    const unsigned high=(unsigned)turns,ms=t%1000+high*296;
    return ((Big)(t/1000+high*4294967u+ms/1000)<<32|(Big)(ms%1000*4294967u))+clock_.offset;
}
static void putBig(u8 *p,Big v) { for(int i=0;i<8;i++) p[i]=(u8)(v>>(56-8*i)); }
static Big getBig(const u8 *p) { Big v=0; for(int i=0;i<8;i++) v=v<<8|p[i]; return v; }
static void askTime() {
    u8 p[32]={0x80,210,0,7};
    clock_.last=GetTickCount();
    putBig(p+24,clock_.asked=now());
    sock::sendTo(door[Clock],p,32,clock_.phone);
}
static void onTime() {
    static u8 p[512];
    Address from;
    const int n=sock::receiveFrom(door[Clock],p,sizeof p,from);
    if(n<32) return;
    heard=GetTickCount();
    if(p[1]==210) {
        u8 a[32]={0x80,211,0,7};
        memcpy(a+8,p+24,8);
        putBig(a+16,now()); putBig(a+24,now());
        sock::sendTo(door[Clock],a,32,from);
    } else if(p[1]==211 && clock_.asked && getBig(p+8)==clock_.asked) {
        const long long d=(long long)(getBig(p+16)-clock_.asked)/2+(long long)(getBig(p+24)-now())/2;
        clock_.offset+=(Big)(clock_.set ? d/8 : d);
        if(!clock_.set) ihu_log(L"[clock] set by the phone");
        clock_.set=true; clock_.asked=0;
    }
}
// ---- a screen: 128 bytes of head, then a picture or the settings of the decoder
enum : unsigned { MostPicture=1536*1024, MostSettings=512 };
static projection::Flow<(4u<<20)> flow;                   // the map, on its way to the decoder
static unsigned wantMap;                            // the decoder asks for a whole picture
alignas(8) static u8 unit[MostSettings+MostPicture];
struct Bits {
    const u8 *p; unsigned n,at;
    unsigned one() { if(at>=8*n) { at++; return 0; } const unsigned b=p[at/8]>>(7-at%8)&1; at++; return b; }
    unsigned many(unsigned k) { unsigned v=0; while(k--) v=v<<1|one(); return v; }
    unsigned ue() { unsigned z=0; while(z<31 && at<8*n && !one()) z++; return (1u<<z)-1+many(z); }
    int se() { const unsigned v=ue(); return v&1 ? (int)(v/2+1) : -(int)(v/2); }
};
// The size of the picture out of a sequence parameter set
static bool size(const u8 *s,unsigned n,unsigned &w,unsigned &h) {
    static u8 raw[256];
    unsigned k=0;
    for(unsigned i=1;i<n && k<sizeof raw;i++) if(!(i>2 && s[i]==3 && !s[i-1] && !s[i-2])) raw[k++]=s[i];
    Bits b={raw,k,0};
    const unsigned profile=b.many(8);
    b.many(16); b.ue();
    unsigned chroma=1;
    if(profile==100 || profile==110 || profile==122 || profile==244 || profile==44 || profile==83 || profile==86 || profile==118 || profile==128) {
        chroma=b.ue(); if(chroma==3) b.one();
        b.ue(); b.ue(); b.one();
        if(b.one()) for(unsigned i=0;i<(chroma==3?12u:8u);i++) if(b.one()) { int last=8,next=8; for(unsigned j=0;j<(i<6?16u:64u);j++) { if(next) next=(last+b.se()+256)%256; if(next) last=next; } }
    }
    b.ue();
    const unsigned order=b.ue();
    if(!order) b.ue(); else if(order==1) { b.one(); b.se(); b.se(); const unsigned c=b.ue(); for(unsigned i=0;i<c && i<256;i++) b.se(); }
    b.ue(); b.one();
    w=(b.ue()+1)*16; h=(b.ue()+1)*16;
    const unsigned frames=b.one();
    if(!frames) { h*=2; b.one(); }
    b.one();
    if(b.one()) {
        const unsigned x=chroma==1||chroma==2?2:1,y=(chroma==1?2:1)*(frames?1:2);
        const unsigned l=b.ue(),r=b.ue(),t=b.ue(),d=b.ue();
        if((l+r)*x>=w || (t+d)*y>=h) return false;
        w-=(l+r)*x; h-=(t+d)*y;
    }
    return b.at<=8*k && w<=4096 && h<=4096;
}
struct Stream {
    u8 set[MostSettings]; unsigned setSize; bool fresh,lost;    // the decoder's settings, parts with their lengths; lost: wait for a whole picture
    S line; bool wanted; u8 key[32]; unsigned long long count; unsigned n; u8 buf[128+MostPicture];
    unsigned *pictures,*w,*h; bool map;
    void end() { sock::close(line); line=None; wanted=false; n=0; }
    void begin(const u8 *shared,const char *id) {
        char salt[64]="DataStream-Salt";
        unsigned k=15;
        for(;*id && k<63;) salt[k++]=*id++;
        salt[k]=0;
        end();
        pairing::derive(key,shared,32,salt,"DataStream-Output-Encryption-Key");
        count=0; wanted=true; setSize=0; fresh=lost=false;
    }
    void settings(const u8 *b,unsigned size_) {
        // avcC, as it is or inside of its box
        for(unsigned at=0;at+4<size_ && at<200;at++) if(!memcmp(b+at,"avcC",4)) { b+=at+4; size_-=at+4; break; }
        if(size_<8 || b[0]!=1) { ihu_log(L"[screen] %s: settings of %u bytes, not H.264",map?L"map":L"main",size_); return; }
        if((b[4]&3)!=3) ihu_log(L"[screen] lengths of %u bytes",(b[4]&3)+1u);
        unsigned at=6;
        setSize=0;
        for(unsigned which=0,sets=b[5]&31;which<2;which++) {
            for(;sets;sets--) {
                if(at+2>size_) return;
                const unsigned k=b[at]<<8|b[at+1];
                at+=2;
                if(at+k>size_) return;
                if(!which && k && size(b+at,k,*w,*h)) ihu_log(L"[screen] %s: H.264 profile %u, %u x %u",map?L"map":L"main",b[1],*w,*h);
                if(k && setSize+4+k<=MostSettings) { set[setSize]=set[setSize+1]=0; set[setSize+2]=(u8)(k>>8); set[setSize+3]=(u8)k; memcpy(set+setSize+4,b+at,k); setSize+=4+k; }
                at+=k;
            }
            if(!which) { if(at>=size_) return; sets=b[at++]; }
        }
        fresh=true;
    }
    void picture(const u8 *p,unsigned k) {
        if(!(*pictures)++) ihu_log(L"[screen] %s: the first picture, %u bytes",map?L"map":L"main",k);
        bool whole=false;
        for(unsigned at=0;at+5<=k;) {
            const unsigned part=(unsigned)p[at]<<24|p[at+1]<<16|p[at+2]<<8|p[at+3];
            if((p[at+4]&31)==5) { whole=true; break; }
            if(part>k-at-4) break;
            at+=4+part;
        }
        if(map && lost && !whole) return;
        // Every whole picture brings the settings, so that the decoder can start at each.
        const unsigned front=whole || fresh ? setSize : 0;
        memcpy(unit,set,front); memcpy(unit+front,p,k);
        if(!map) { if(shared::put(unit,front+k)) fresh=false; else ihu_log(L"[screen] main: a picture of %u bytes is left out",k); return; }
        if(!projection::startCodes(unit,front+k,front+k)) return;
        lost=!flow.put(unit,front+k);
        if(lost) wantMap=1; else fresh=false;
    }
    void read() {
        const int got=sock::receive(line,buf+n,sizeof buf-n);
        if(got<=0) { ihu_log(L"[screen] %s: closed by the phone",map?L"map":L"main"); sock::close(line); line=None; n=0; return; }
        n+=(unsigned)got; heard=GetTickCount();
        unsigned at=0;
        while(n-at>=128) {
            u8 *m=buf+at;
            const unsigned body=m[0]|m[1]<<8|m[2]<<16|(unsigned)m[3]<<24;
            if(body>MostPicture) { ihu_log(L"[screen] %s: a picture of %u bytes",map?L"map":L"main",body); end(); return; }
            if(n-at<128+body) break;
            if(m[4]==1) settings(m+128,body);
            else if(m[4]==0 && body>=16) {
                u8 nonce[8];
                pairing::counter(nonce,count);
                if(cr_open(key,nonce,m,128,m+128,body-16,m+128+body-16)) { count++; picture(m+128,body-16); }
                else if(!status->broken++) ihu_log(L"[screen] %s: a picture cannot be opened",map?L"map":L"main");
            }
            at+=128+body;
        }
        memmove(buf,buf+at,n-at); n-=at;
    }
};
static Stream screen[2];
// ---- what the car says about itself
static plist::Writer w;
static u8 message[24576];
static Node *resource(unsigned id) {
    Node *r=w.dict();
    w.set(r,"resourceID",id); w.set(r,"transferType",1u); w.set(r,"transferPriority",100u);
    w.set(r,"takeConstraint",100u); w.set(r,"borrowConstraint",100u); w.set(r,"unborrowConstraint",100u);
    return r;
}
static void state(Node *to,unsigned id) { Node *s=w.add(to,w.dict()); w.set(s,"appStateID",id); if(id==1) w.set(s,"speechMode",w.minusOne()); else w.set(s,"state",w.truth(false)); }
static void format(Node *to,unsigned type,const char *name,unsigned out,unsigned in) {
    Node *f=w.add(to,w.dict());
    w.set(f,"type",type); w.set(f,"audioType",name); w.set(f,"audioOutputFormats",out); if(in) w.set(f,"audioInputFormats",in);
}
static void latency(Node *to,unsigned type,const char *name) {
    Node *l=w.add(to,w.dict());
    w.set(l,"type",type); w.set(l,"inputLatencyMicros",0u); w.set(l,"outputLatencyMicros",0u); if(name) w.set(l,"audioType",name);
}
static Node *area(unsigned x,unsigned y,unsigned wide,unsigned high) {
    Node *a=w.dict();
    w.set(a,"widthPixels",wide); w.set(a,"heightPixels",high); w.set(a,"originXPixels",x); w.set(a,"originYPixels",y);
    return a;
}
static void display(Node *to,bool map) {
    Node *d=w.add(to,w.dict());
    const unsigned wide=map?MapWidth:Width,high=map?MapHeight:Height;
    w.set(d,"uuid",map?MapId:MainId); w.set(d,"type",map?111u:110u); w.set(d,"maxFPS",30u);
    w.set(d,"widthPixels",wide); w.set(d,"heightPixels",high);
    w.set(d,"widthPhysical",map?110u:129u); w.set(d,"heightPhysical",map?83u:148u);
    w.set(d,"features",10u); w.set(d,"primaryInputDevice",1u);
    w.set(d,"cornerMasks",w.truth(false)); w.set(d,"adjacentViewAreas",w.array());
    w.set(d,"uiAppearanceMode",0u); w.set(d,"uiAppearanceSetting",0u); w.set(d,"mapAppearanceMode",0u); w.set(d,"mapAppearanceSetting",0u);
    // On the driver display the gauges leave 464 x 380 of the surface free, from line 34 (dim.h). The directions
    // begin 8 lines lower, or they would touch the upper edge of the map.
    Node *v=area(0,0,wide,high);
    Node *safe=w.set(v,"safeArea",map ? area(88,42,464,370) : area(0,0,wide,high));
    w.set(safe,"drawUIOutsideSafeArea",w.truth(false));
    w.set(v,"viewAreaTransitionControl",w.truth(false)); w.set(v,"viewAreaSupportsFocusTransfer",w.truth(false));
    w.add(w.set(d,"viewAreas",w.array()),v);
    w.set(d,"initialViewArea",0u);
    if(map) w.set(d,"initialURL",MapUrl);
}
#define FINGER 0x05,0x0d,0x09,0x22,0xa1,0x02,0x09,0x38,0x75,0x08,0x95,0x01,0x81,0x02,0x15,0x00,0x25,0x01,0x09,0x33,0x75,0x01,0x95,0x01,0x81,0x02,0x95,0x07,0x81,0x03, \
    0x05,0x01,0x26,Width&255,Width>>8,0x09,0x30,0x75,0x10,0x95,0x01,0x81,0x02,0x26,Height&255,Height>>8,0x09,0x31,0x81,0x02,0xc0
static const u8 Touch[]={0x05,0x0d,0x09,0x04,0xa1,0x01,FINGER,FINGER,0xc0};
#undef FINGER
static const u8 Media[]={0x05,0x0c,0x09,0x01,0xa1,0x01,0x15,0x00,0x25,0x06,0x05,0x0c,0x0a,0x00,0x00,0x0a,0xb0,0x00,0x0a,0xb1,0x00,0x0a,0xcd,0x00,0x0a,0xb5,0x00,0x0a,0xb6,0x00,0x0a,0x9e,
    0x02,0x75,0x08,0x95,0x01,0x81,0x00,0xc0};
static void device(Node *to,const char *id,const char *name,const u8 *d,unsigned n) {
    Node *h=w.add(to,w.dict());
    w.set(h,"hidProductID",1u); w.set(h,"hidVendorID",2u); w.set(h,"hidCountryCode",0u); w.set(h,"uuid",id); w.set(h,"name",name);
    w.set(h,"displayUUID",MainId); w.set(h,"hidDescriptor",w.data(d,n));
}
static char macText[18];
static void makeMac() { const char *h="0123456789ABCDEF"; for(int i=0;i<6;i++) { macText[3*i]=h[pairing::me.mac[i]>>4]; macText[3*i+1]=h[pairing::me.mac[i]&15]; macText[3*i+2]=i<5?':':0; } }
static const char Name[]="SensusCarPlay",Version[]="950.7.1";
static const Big Features=0x6144540380ull;
static unsigned info() {
    w.clear();
    Node *r=w.dict();
    w.set(r,"sourceVersion",Version); w.set(r,"features",w.number(Features)); w.set(r,"statusFlags",4u);
    w.set(r,"model",Name); w.set(r,"manufacturer",Name); w.set(r,"deviceID",macText);
    w.add(w.set(r,"bluetoothIDs",w.array()),w.text(macText));
    w.set(r,"name",Name); w.set(r,"nightMode",w.truth(false)); w.set(r,"rightHandDrive",w.truth(false));
    w.set(r,"keepAliveLowPower",w.truth(true)); w.set(r,"keepAliveSendStatsAsBody",w.truth(false));
    Node *m=w.set(r,"modes",w.dict());
    Node *a=w.set(m,"resources",w.array());
    w.add(a,resource(1)); w.add(a,resource(2));
    a=w.set(m,"initialPermanentEntity",w.array());
    Node *e=w.add(a,w.dict());
    w.set(e,"permanentEntity",2u); w.set(e,"resourceID",1u); w.set(e,"takeConstraint",100u); w.set(e,"borrowConstraint",100u);
    e=w.add(a,w.dict());
    w.set(e,"permanentEntity",1u); w.set(e,"resourceID",2u);
    a=w.set(m,"appStates",w.array());
    state(a,2); state(a,1); state(a,3);
    a=w.set(r,"audioLatencies",w.array());
    const char *names[]={0,"default","media","telephony","speechRecognition","alert"};
    for(const char *n:names) latency(a,100,n);
    latency(a,101,0); latency(a,101,"default");
    // Plain samples only: nothing here unpacks AAC or Opus. A call at 8, 16 or 24 kHz, as the radio's own CarPlay offers it: the voices' output takes no other.
    a=w.set(r,"audioFormats",w.array());
    const unsigned pcm=0xffc,mono=0x554;
    format(a,100,"compatibility",pcm,mono); format(a,101,"compatibility",pcm,0); format(a,100,"default",pcm,mono); format(a,100,"alert",pcm,0);
    format(a,100,"media",0x800,0); format(a,100,"telephony",0x54,0x54); format(a,100,"speechRecognition",mono,mono); format(a,101,"default",pcm,0);
    a=w.set(r,"extendedFeatures",w.array());
    w.add(a,w.text("vocoderInfo")); w.add(a,w.text("enhancedRequestCarUI"));
    a=w.set(r,"displays",w.array());
    display(a,false); display(a,true);
    a=w.set(r,"hidDevices",w.array());
    device(a,"2a2a2a2a","Touchscreen",Touch,sizeof Touch); device(a,"2a2a2a2c","Media",Media,sizeof Media);
    return w.finish(r,message,sizeof message);
}
// ---- the lines
static volatile unsigned letGo;                           // the phone has said disableBluetooth
struct Request { const char *method,*path; unsigned methodSize,pathSize,cseq,cseqSize,type; const char *cseqText; const u8 *body; unsigned size; };
static bool begins(const char *s,unsigned n,const char *with) { const unsigned k=plist::length(with); return n>=k && !memcmp(s,with,k); }
static bool ends(const char *s,unsigned n,const char *with) { const unsigned k=plist::length(with); return n>=k && !memcmp(s+n-k,with,k); }
static bool sameWord(const char *s,unsigned n,const char *with) {
    if(n!=plist::length(with)) return false;
    for(unsigned i=0;i<n;i++) if((s[i]>='A' && s[i]<='Z' ? s[i]|32 : s[i])!=with[i]) return false;
    return true;
}
// 1: a whole message, taken bytes long; 0: more is to come; -1: this cannot be
static int parse(const u8 *b,unsigned n,Request &r,unsigned &taken) {
    unsigned end=0;
    while(end+4<=n && memcmp(b+end,"\r\n\r\n",4)) end++;
    if(end+4>n) return n>16384 ? -1 : 0;
    memset(&r,0,sizeof r);
    const char *s=(const char*)b;
    unsigned at=0,size=0;
    r.method=s; while(at<end && s[at]!=' ' && s[at]!='\r') at++;
    r.methodSize=at; while(at<end && s[at]==' ') at++;
    r.path=s+at; while(at<end && s[at]!=' ' && s[at]!='\r') at++;
    r.pathSize=(unsigned)(s+at-r.path);
    while(at<end) {
        while(at<end && s[at]!='\n') at++;
        at++;
        if(at>=end) break;
        const unsigned k=at;
        while(at<end && s[at]!=':' && s[at]!='\r') at++;
        if(at>=end || s[at]!=':') continue;
        const unsigned nameSize=at-k;
        at++; while(at<end && s[at]==' ') at++;
        const unsigned v=at;
        while(at<end && s[at]!='\r') at++;
        if(sameWord(s+k,nameSize,"content-length")) { for(unsigned i=v;i<at && s[i]>='0' && s[i]<='9';i++) { size=size*10+(unsigned)(s[i]-'0'); if(size>1u<<20) return -1; } }
        else if(sameWord(s+k,nameSize,"cseq")) { r.cseqText=s+v; r.cseqSize=at-v<16?at-v:16; }
        else if(sameWord(s+k,nameSize,"x-apple-at")) r.type=1;
    }
    if(n-end-4<size) return 0;
    r.body=b+end+4; r.size=size; taken=end+4+size;
    return 1;
}
struct Text {
    char b[400]; unsigned n;
    void add(const char *s,unsigned k) { for(unsigned i=0;i<k && n<sizeof b;i++) b[n++]=s[i]; }
    void add(const char *s) { add(s,plist::length(s)); }
    void add(unsigned v) { char d[10]; unsigned k=0; do d[k++]=(char)('0'+v%10); while(v/=10); while(k) add(d+--k,1); }
};
static u8 packet[sizeof message+400];
static bool send(S to,pairing::Cipher &c,const Text &head,const u8 *body,unsigned n) {
    memcpy(packet,head.b,head.n); memcpy(packet+head.n,body,n);
    return c.on ? c.send(to,packet,head.n+n) : sock::putAll(to,packet,head.n+n);
}
static bool answer(S to,pairing::Cipher &c,const Request &r,unsigned code,const char *type,const u8 *body,unsigned n) {
    static Text t; t.n=0;
    t.add("RTSP/1.0 "); t.add(code); t.add(code==200?" OK":code==400?" Bad Request":code==470?" Connection Authorization Required":" Internal Server Error"); t.add("\r\n");
    if(type) { t.add("Content-Type: "); t.add(type); t.add("\r\n"); }
    if(r.cseqText) { t.add("CSeq: "); t.add(r.cseqText,r.cseqSize); t.add("\r\n"); }
    t.add("Content-Length: "); t.add(n); t.add("\r\n\r\n");
    return send(to,c,t,body,n);
}
static struct { S line; pairing::Cipher c; u8 box[32768],plain[65536]; unsigned n,pn,cseq; u8 shared[32]; bool wanted; } events;
static void endEvents() { sock::close(events.line); events.line=None; events.n=events.pn=0; events.c.on=false; events.wanted=false; }
static bool command(const char *type,Node *params) {
    if(events.line==None) return false;
    static Text t; t.n=0;
    Node *r=w.dict();
    w.set(r,"type",type); w.set(r,"params",params);
    const unsigned n=w.finish(r,message,sizeof message);
    t.add("POST /command RTSP/1.0\r\nContent-Type: "); t.add(ListType); t.add("\r\nContent-Length: "); t.add(n); t.add("\r\nCSeq: "); t.add(++events.cseq); t.add("\r\n\r\n");
    if(!n || !send(events.line,events.c,t,message,n)) return false;
    return true;
}
static bool wholePicture(const char *id) { w.clear(); Node *p=w.dict(); w.set(p,"uuid",id); return command("forceKeyFrame",p); }
static bool hid(const char *id,const u8 *report,unsigned size) {
    if(events.line==None) return false;
    static Text t; t.n=0;
    w.clear();
    Node *r=w.dict();
    w.set(r,"type","hidSendReport"); w.set(r,"uuid",id); w.set(r,"hidReport",w.data(report,size));
    const unsigned n=w.finish(r,message,sizeof message);
    t.add("POST /command RTSP/1.0\r\nContent-Type: "); t.add(ListType); t.add("\r\nContent-Length: "); t.add(n); t.add("\r\nCSeq: "); t.add(++events.cseq); t.add("\r\n\r\n");
    return n && send(events.line,events.c,t,message,n);
}
// The finger, as the first device in info() describes it: two fingers of six bytes, one is used
static bool finger(unsigned v) {
    const unsigned x=v&1023,y=v>>10&1023;
    const u8 report[12]={0,(u8)(v>>20&1),(u8)x,(u8)(x>>8),(u8)y,(u8)(y>>8),1};
    return hid("2a2a2a2a",report,sizeof report);
}
// Whose the sound is, told in the words of the radio's own CarPlay. When another source gets the car's sound, it is
// borrowed at first: given back soon, the phone goes on by itself. After a while it is taken for good, and then only
// the driver starts the phone again. The numbers: how much it matters, and who may take, borrow and end it (0 nobody
// is told, 100 anybody, 500 only the driver).
enum : unsigned { Take=1, Untake=2, Borrow=3, Unborrow=4 };
static bool change(unsigned type) {
    w.clear();
    Node *p=w.dict(),*o=w.add(w.set(p,"resources",w.array()),w.dict());
    w.set(o,"resourceID",2u); w.set(o,"transferType",type);
    if(type==Take) { w.set(o,"transferPriority",500u); w.set(o,"takeConstraint",500u); w.set(o,"borrowConstraint",100u); }
    if(type==Borrow) { w.set(o,"transferPriority",500u); w.set(o,"unborrowConstraint",500u); }
    return command("changeModes",p);
}
static enum { Theirs, Borrowed, Taken } sound_;           // the phone's, or ours for a while, or ours
static unsigned takenSeen,returnedSeen,fingersDone,keysDone,borrowedAt,patience=30000;
static void owner_() {
    const unsigned t=GetTickCount(),taken=__atomic_load_n(&shared::area->taken,__ATOMIC_ACQUIRE),returned=__atomic_load_n(&shared::area->returned,__ATOMIC_ACQUIRE);
    if(taken!=takenSeen) {
        takenSeen=taken;
        if(sound_==Theirs) { borrowedAt=t; ihu_log(L"[events] the sound is borrowed from the phone: %u",change(Borrow)); sound_=Borrowed; }
    }
    if(returned!=returnedSeen) {
        returnedSeen=returned;
        if(sound_==Borrowed) { ihu_log(L"[events] the phone gets its sound back: %u",change(Unborrow)); sound_=Theirs; }
    }
    if(sound_==Borrowed && t-borrowedAt>patience) { ihu_log(L"[events] the sound is taken from the phone: %u",change(Take)); sound_=Taken; }
}
// The phone plays music again: then it has the sound.
static volatile unsigned played;                         // how often music has begun (route.h)
static void music() { ++played; if(sound_!=Theirs) { ihu_log(L"[events] the phone has taken its sound itself"); sound_=Theirs; } }
// A button of the car, as the second device in info() describes it: its number, then none. After another source had
// the car's sound, the phone gets it back first, and then a play that is not a pause.
static void buttons() {
    const unsigned to=__atomic_load_n(&shared::area->keys,__ATOMIC_ACQUIRE);
    if(to-keysDone>8) keysDone=to-8;
    while(keysDone!=to) {
        u8 k=(u8)shared::area->key[keysDone++%8]; const u8 none=0;
        if(sound_!=Theirs) {
            const unsigned type=sound_==Borrowed ? Unborrow : Untake;
            sound_=Theirs;
            ihu_log(L"[events] a button: the phone gets its sound back, way %u: %u",type,change(type));
            if(k==3) k=1;
        }
        const bool down=hid("2a2a2a2c",&k,1),up=hid("2a2a2a2c",&none,1);
        ihu_log(L"[events] button %u for the phone: %u %u",k,down,up);
    }
}
static void fingers() {
    const unsigned to=__atomic_load_n(&shared::area->fingers,__ATOMIC_ACQUIRE);
    if(to-fingersDone>64) fingersDone=to-64;
    while(fingersDone!=to) {
        const unsigned v=shared::area->finger[fingersDone++%64];
        // Of a row of moves only the last one counts.
        if(fingersDone!=to && (v>>20&3)==3 && (shared::area->finger[fingersDone%64]>>20&3)==3) continue;
        finger(v);
    }
}
static unsigned mapAsked,mapTries,keyAt[2];
static void askMap() {
    w.clear();
    Node *p=w.dict();
    w.set(p,"uuid",MapId); w.set(p,"url",MapUrl);
    const bool shown=command("showUI",p);
    const bool key=wholePicture(MapId);
    ihu_log(L"[events] asked for the driver display: %u %u",shown,key);
    mapAsked=GetTickCount(); ++mapTries;
}
static void onEvents() {
    const int got=sock::receive(events.line,events.box+events.n,sizeof events.box-events.n);
    if(got<=0) { ihu_log(L"[events] closed by the phone"); endEvents(); return; }
    events.n+=(unsigned)got; heard=GetTickCount();
    if(!events.c.open(events.box,events.n,events.plain,events.pn,sizeof events.plain)) { ihu_log(L"[events] cannot be opened"); endEvents(); return; }
    Request r; unsigned taken; int e;
    while((e=parse(events.plain,events.pn,r,taken))==1) {
        if(begins(r.method,r.methodSize,"RTSP/") || begins(r.method,r.methodSize,"HTTP/")) { if(!begins(r.path,r.pathSize,"200")) ihu_log(L"[events] the phone refuses a command: %u%u%u",r.pathSize>2?r.path[0]-'0':0,r.pathSize>2?r.path[1]-'0':0,r.pathSize>2?r.path[2]-'0':0); }
        else answer(events.line,events.c,r,200,0,0,0);
        memmove(events.plain,events.plain+taken,events.pn-taken); events.pn-=taken;
    }
    if(e<0) endEvents();
}
static void wide(wchar_t *to,const char *s,unsigned n) { unsigned i=0; for(;i<n && i<39;i++) to[i]=s[i]>32 && s[i]<127 ? (wchar_t)s[i] : L'?'; to[i]=0; }
struct Sounds {
    unsigned type,rate,first,at,seq,micSeq,micStamp,count,lost,peak,last,unsent; bool going; u8 key[32],micKey[32]; unsigned long long micCount; Address mic; Big id;
    shared::Sound *to;
    void end() { if(type) ihu_log(L"[sound] stream %u: %u packets, %u lost, the loudest %u, the last one %u ms ago, %u from the microphone, %u not sent",type,count,lost,peak,count ? GetTickCount()-last : 0,(unsigned)micCount,unsent); if(type && to) __atomic_store_n(&to->on,0u,__ATOMIC_RELEASE); if(this==list && shared::area) shared::area->micRate=0; type=0; }
    static Sounds list[2];
    // RTP: 12 bytes of head, the samples, 16 bytes of proof, 8 of counter
    void packet(u8 *b,unsigned n) {
        if(!type || n<12+24+2) return;
        const unsigned k=n-36;
        if(!cr_open(key,b+n-8,b+4,8,b+12,k,b+12+k)) { if(!status->broken++) ihu_log(L"[sound] a packet cannot be opened"); return; }
        const unsigned now=(unsigned)b[2]<<8|b[3],stamp=(unsigned)b[4]<<24|b[5]<<16|b[6]<<8|b[7],size=k/2;
        if(!going) { going=true; first=stamp; at=GetTickCount(); seq=now; ihu_log(L"[sound] the first packet: %u samples",size); }
        const unsigned gap=(now-seq)&0xffff;
        if(gap>=0x8000) return;                           // late
        seq=now+1;
        ++status->sounded; ++count; lost+=gap; last=GetTickCount();
        unsigned in=to->in;
        const unsigned room=shared::Sound::Size-(in-__atomic_load_n(&to->out,__ATOMIC_ACQUIRE)),lost=gap<16 ? gap*size : 0;
        if(size+lost>room) return;
        for(unsigned i=0;i<lost;i++) to->data[in++%shared::Sound::Size]=0;
        for(unsigned i=0;i<size;i++) { const short v=(short)(b[12+2*i]<<8|b[13+2*i]); const unsigned a=v<0 ? -v : v; if(a>peak) peak=a; to->data[in++%shared::Sound::Size]=v; }
        __atomic_store_n(&to->in,in,__ATOMIC_RELEASE);
    }
    void speak(S from) {
        auto &a=*shared::area;
        if(!type || !a.micRate) return;
        // 20 ms, or 10 when that would not fit one frame of the cable's network: at 44.1 kHz the
        // packets were cut in two, and the phone heard nothing.
        const unsigned size=a.micRate>32000 ? a.micRate/100 : a.micRate/50;
        while(__atomic_load_n(&a.micIn,__ATOMIC_ACQUIRE)-a.micOut>=size) {
            static u8 b[12+1920+24];
            memset(b,0,12);
            b[0]=0x80; b[1]=(u8)type; b[2]=(u8)(micSeq>>8); b[3]=(u8)micSeq; b[4]=(u8)(micStamp>>24); b[5]=(u8)(micStamp>>16); b[6]=(u8)(micStamp>>8); b[7]=(u8)micStamp;
            for(unsigned i=0;i<size;i++) { const short v=a.mic[(a.micOut+i)%shared::Area::MicSize]; b[12+2*i]=(u8)(v>>8); b[13+2*i]=(u8)v; }
            const unsigned k=2*size;
            pairing::counter(b+12+k+16,micCount);
            cr_seal(micKey,b+12+k+16,b+4,8,b+12,k,b+12+k);
            if(sock::sendTo(from,b,12+k+24,mic)!=(int)(12+k+24) && !unsent++) ihu_log(L"[mic] a packet of %u bytes is not sent, error %d",12+k+24,sock::fault());
            ++micSeq; micStamp+=size; ++micCount; a.micOut+=size;
        }
    }
};
Sounds Sounds::list[2];
static Sounds (&sounds)[2]=Sounds::list;
struct Line {
    S line; Address from; pairing::Cipher c; pairing::Setup setup; pairing::Verify verify;
    u8 box[32768],plain[1<<17]; unsigned n,pn,heardAt; bool good;
    void end();
    bool session(const Request &r);
    bool handle(const Request &r);
    void read();
    bool list(const Request &r,Node *root) { const unsigned k=w.finish(root,message,sizeof message); return k ? answer(line,c,r,200,ListType,message,k) : answer(line,c,r,500,0,0,0); }
};
static Line lines[3];
static Line *owner;
static void endSession() {
    if(owner) ihu_log(L"[session] ends: main %u pictures, map %u",status->main,status->map);
    owner=0;
    status->now=0;
    screen[0].end(); screen[1].end(); endEvents();
    for(Sounds &s:sounds) s.end();
    status->soundKind=0;
    clock_.phone=Address{}; mapAsked=mapTries=0;
}
void Line::end() { if(owner==this) { endSession(); ++status->ended; } sock::close(line); line=None; n=pn=0; c.on=false; good=false; verify.open=setup.open=false; }
static void idText(const plist::Reader &p,Ref r,char out[24]) {
    Big v;
    if(!p.number(r,v)) { if(!p.text(r,out,24)) memcpy(out,"undefined",10); return; }
    // By hand: the radio has no 64-bit division of its own.
    char d[20]; unsigned k=0;
    do { unsigned rest=0; Big q=0; for(int i=63;i>=0;i--) { rest=rest<<1|((unsigned)(v>>i)&1); if(rest>=10) { rest-=10; q|=1ull<<i; } } d[k++]=(char)('0'+rest); v=q; } while(v);
    unsigned o=0;
    while(k) out[o++]=d[--k];
    out[o]=0;
}
bool Line::session(const Request &r) {
    static plist::Reader p;
    if(!p.open(r.body,r.size)) return answer(line,c,r,400,0,0,0);
    const Ref root=p.root(),streams=p.get(root,"streams");
    w.clear();
    Node *out=w.dict();
    if(streams.at) {
        Node *all=w.set(out,"streams",w.array());
        for(unsigned i=0;i<p.items(streams) && i<8;i++) {
            const Ref s=p.item(streams,i),connection=p.get(s,"streamConnectionID");
            const unsigned type=p.small(p.get(s,"type"));
            char id[24];
            idText(p,connection,id);
            ihu_log(L"[session] stream %u",type);
            if(type==110 || type==111) {
                const unsigned map=type-110;
                screen[map].begin(verify.shared,id);
                Node *o=w.add(all,w.dict());
                w.set(o,"type",type); w.set(o,"dataPort",port[Screen+map]);
            } else if(type==100 || type==101) {
                const unsigned f=p.small(p.get(s,"audioFormat")),k=type-100;
                Sounds &o=sounds[k];
                o.end();
                static const unsigned rates[]={8000,16000,24000,32000,44100};
                unsigned bit=0;
                for(unsigned i=0;i<10;i++) if(f>>(i+2)&1) bit=i+1;
                shared::Sound &to=shared::area->sound[k];
                char kind[24]={}; wchar_t wk[40];
                p.text(p.get(s,"audioType"),kind,sizeof kind);
                wide(wk,kind,plist::length(kind));
                const bool music=!memcmp(kind,"media",6),speech=!memcmp(kind,"tele",4) || !memcmp(kind,"spee",4);
                o.type=type; o.rate=bit ? rates[(bit-1)/2] : 44100; o.to=&to; o.going=false; o.id=0; o.count=o.lost=o.peak=o.unsent=0; o.micCount=0;
                p.number(connection,o.id);
                char salt[64]="DataStream-Salt"; unsigned at=15;
                for(const char *c=id;*c && at<63;) salt[at++]=*c++;
                salt[at]=0;
                pairing::derive(o.key,verify.shared,32,salt,"DataStream-Output-Encryption-Key");
                to.rate=o.rate; to.channels=bit && bit&1 ? 1 : 2; to.kind=music ? 1 : speech ? 2 : 3; to.call=!memcmp(kind,"tele",4);
                to.on=1; __atomic_store_n(&to.turn,to.turn+1,__ATOMIC_RELEASE);
                if(!k) status->soundKind=to.kind;
                if(!k && music) session::music();
                const unsigned mic=p.small(p.get(s,"dataPort"));
                ihu_log(L"[sound] stream %u, %s, format %x: %u Hz, %u channels, microphone %u",type,wk,f,o.rate,to.channels,!k && mic && !music);
                if(!k && mic && mic<65536 && !music) {
                    pairing::derive(o.micKey,verify.shared,32,salt,"DataStream-Input-Encryption-Key");
                    o.mic=from; sock::setPort(o.mic,mic); o.micSeq=o.micStamp=0; o.micCount=0;
                    shared::area->micOut=shared::area->micIn; shared::area->micRate=o.rate;
                }
                Node *n=w.add(all,w.dict());
                w.set(n,"type",type); w.set(n,"dataPort",port[Sound+2*k]); w.set(n,"controlPort",port[Sound+2*k+1]);
                w.set(n,"streamConnectionID",w.number(o.id));
            } else ihu_log(L"[session] stream %u is not known here",type);
        }
        return list(r,out);
    }
    endSession();
    owner=this; ++status->session; heard=GetTickCount();
    const Ref offered=p.get(root,"features");
    bool second=false;
    for(unsigned i=0;i<p.items(offered) && i<40;i++) {
        char t[40]; wchar_t wt[40];
        if(!p.text(p.item(offered,i),t,sizeof t)) continue;
        wide(wt,t,plist::length(t));
        ihu_log(L"[session] the phone offers %s",wt);
        second|=p.is(p.item(offered,i),"altScreen");
    }
    status->offers=second?1:2;
    const unsigned time=p.small(p.get(root,"timingPort"));
    if(time && time<65536) { clock_.phone=from; sock::setPort(clock_.phone,time); clock_.set=false; askTime(); }
    memcpy(events.shared,verify.shared,32); events.wanted=true;
    w.set(out,"timingPort",port[Clock]); w.set(out,"eventPort",port[Events]);
    const bool alive=p.truth(p.get(root,"keepAliveLowPower"));
    if(alive) w.set(out,"keepAlivePort",port[Alive]);
    Node *f=w.set(out,"enabledFeatures",w.array());
    w.add(f,w.text("viewAreas")); w.add(f,w.text("altScreen"));
    ihu_log(L"[session] set up: clock %u, keep-alive %u, second screen %u",time!=0,alive,second);
    return list(r,out);
}
bool Line::handle(const Request &r) {
    static u8 out[4096];
    wchar_t method[40],path[40];
    const char *last=r.path; unsigned lastSize=r.pathSize;
    const bool feedback=ends(r.path,r.pathSize,"/feedback");
    // Only the last part of the way: the first may name an address.
    for(unsigned i=0;i<r.pathSize;i++) if(r.path[i]=='/') { last=r.path+i; lastSize=r.pathSize-i; }
    const bool own=begins(r.method,r.methodSize,"SETUP") || begins(r.method,r.methodSize,"RECORD") || begins(r.method,r.methodSize,"TEARDOWN");
    wide(method,r.method,r.methodSize); wide(path,own?"":last,own?0:lastSize);
    if(!feedback && !begins(r.method,r.methodSize,"OPTIONS")) ihu_log(L"[control] %s %s, %u bytes",method,path,r.size);
    const bool pairSetup=ends(r.path,r.pathSize,"/pair-setup"),pairVerify=ends(r.path,r.pathSize,"/pair-verify"),auth=ends(r.path,r.pathSize,"/auth-setup"),about=ends(r.path,r.pathSize,"/info");
    if(!c.on && !pairSetup && !pairVerify && !auth && !about && !begins(r.method,r.methodSize,"OPTIONS")) { ihu_log(L"[control] refused before pairing"); return answer(line,c,r,470,0,0,0); }
    if(begins(r.method,r.methodSize,"SETUP")) return session(r);
    if(begins(r.method,r.methodSize,"RECORD")) { status->live=status->now=1; return answer(line,c,r,200,0,0,0); }
    if(begins(r.method,r.methodSize,"TEARDOWN")) {
        static plist::Reader p;
        const bool read=p.open(r.body,r.size);
        const Ref streams=read ? p.get(p.root(),"streams") : Ref{0};
        for(unsigned i=0;i<p.items(streams) && i<8;i++) {
            const unsigned type=p.small(p.get(p.item(streams,i),"type"));
            ihu_log(L"[session] the phone ends stream %u",type);
            if(type==110 || type==111) screen[type-110].end();
            else if(type==100 || type==101) { sounds[type-100].end(); if(type==100) status->soundKind=0; }
        }
        if(!streams.at && owner==this) { endSession(); ++status->ended; }
        return answer(line,c,r,200,0,0,0);
    }
    if(pairSetup) {
        bool done=false;
        const unsigned k=setup.handle(r.body,r.size,out,done);
        if(done) { status->paired=1; ihu_log(L"[pairing] a phone is paired"); }
        else if(k==6 && out[3]==7) { status->paired=2; ihu_log(L"[pairing] refused at step %u",out[2]); }
        return answer(line,c,r,200,"application/pairing+tlv8",out,k);
    }
    if(pairVerify) {
        bool done=false;
        const unsigned k=verify.handle(r.body,r.size,out,done);
        const bool sent=answer(line,c,r,200,"application/pairing+tlv8",out,k);
        if(done) { status->verified=1; ihu_log(L"[pairing] the phone is verified"); if(!c.on) c.begin(verify.shared,"Control-Salt","Control-Write-Encryption-Key","Control-Read-Encryption-Key"); }
        else if(k==6 && out[3]==7) { status->verified=2; ihu_log(L"[pairing] not verified, step %u",out[2]); }
        return sent;
    }
    if(auth) {
        if(r.type) ihu_log(L"[chip] the phone names a kind of proof");
        const unsigned began=GetTickCount(),k=pairing::prove(r.body,r.size,out,sizeof out);
        ihu_log(L"[chip] proof of %u bytes, %u ms",k,GetTickCount()-began);
        if(k) status->chip=(status->chip&0xffff)+1; else status->chip|=0x10000;
        return k ? answer(line,c,r,200,"application/octet-stream",out,k) : answer(line,c,r,500,0,0,0);
    }
    if(about) { const unsigned k=info(); ihu_log(L"[control] told about the car: %u bytes",k); return k ? answer(line,c,r,200,ListType,message,k) : answer(line,c,r,500,0,0,0); }
    if(feedback) {
        w.clear();
        Node *o=w.dict(),*all=w.set(o,"streams",w.array());
        bool any=false;
        for(const Sounds &s:sounds) if(s.type) {
            any=true;
            Node *e=w.add(all,w.dict());
            w.set(e,"type",s.type); w.set(e,"sampleRate",s.rate);
            if(!s.going) continue;
            // Which sample is heard now: ours are about 150 ms on their way to the loudspeaker.
            const unsigned t=GetTickCount(),went=t-s.at>150 ? t-s.at-150 : 0;
            w.set(e,"streamConnectionID",w.number(s.id)); w.set(e,"timestamp",w.number(session::now())); w.set(e,"timestampRawNs",w.number((Big)t*1000000u));
            w.set(e,"sampleTime",s.first+went/1000*s.rate+went%1000*s.rate/1000);
        }
        return any ? list(r,o) : answer(line,c,r,200,0,0,0);
    }
    if(ends(r.path,r.pathSize,"/command")) {
        static plist::Reader p;
        char t[40]={}; wchar_t wt[40];
        if(p.open(r.body,r.size)) p.text(p.get(p.root(),"type"),t,sizeof t);
        wide(wt,t,plist::length(t));
        ihu_log(L"[control] the phone says %s",wt);
        if(plist::length(t)==12 && !memcmp(t,"modesChanged",12)) {                  // whose is what now: 1 the phone's, 2 ours
            const Ref all=p.get(p.get(p.root(),"params"),"resources");
            for(unsigned i=0;i<p.items(all) && i<4;i++) { const Ref o=p.item(all,i); ihu_log(L"[control]   of the %s: %u, for good %u",p.small(p.get(o,"resourceID"))==2 ? L"sound" : L"screen",p.small(p.get(o,"entity")),p.small(p.get(o,"permanentEntity"))); }
        }
        if(plist::length(t)==16 && !memcmp(t,"disableBluetooth",16)) {               // release.h
            letGo=1;
            char id[40]={}; p.text(p.get(p.get(p.root(),"params"),"deviceID"),id,sizeof id);
            ihu_log(L"[control]   for an address of %u characters, %s",plist::length(id),!memcmp(id,macText,sizeof macText) ? L"the one we gave" : L"another than we gave");
        }
    }
    return answer(line,c,r,200,0,0,0);
}
void Line::read() {
    if(sizeof box==n) { end(); return; }
    const int got=sock::receive(line,box+n,sizeof box-n);
    if(got<=0) { ihu_log(L"[control] closed by the phone"); end(); return; }
    n+=(unsigned)got; heard=heardAt=GetTickCount();
    bool ok=true;
    if(c.on) ok=c.open(box,n,plain,pn,sizeof plain);
    else if(pn+n>sizeof plain) ok=false;
    else { memcpy(plain+pn,box,n); pn+=n; n=0; }
    Request r; unsigned taken; int e=0;
    while(ok && (e=parse(plain,pn,r,taken))==1) {
        ok=handle(r);
        if(line==None) return;
        memmove(plain,plain+taken,pn-taken); pn-=taken;
    }
    if(!ok || e<0) { ihu_log(L"[control] line given up: %s",ok?L"not understood":L"cannot be opened or sent"); end(); }
}
static void begin(check::Status &s) {
    status=&s;
    for(Line &l:lines) l.line=None;
    for(unsigned i=Sound;i<Doors;i++) sock::room(door[i]);
    for(Stream &t:screen) t.line=None;
    events.line=None;
    screen[0].pictures=&s.main; screen[0].w=&s.mainWidth; screen[0].h=&s.mainHeight;
    screen[1].pictures=&s.map; screen[1].w=&s.mapWidth; screen[1].h=&s.mapHeight; screen[1].map=true;
    makeMac();
}
static void step(unsigned ms) {
    enum { Lines=3, Count=Doors+Lines+3 };
    S list[Count]; u8 ready[Count];
    for(unsigned i=0;i<Doors;i++) list[i]=door[i];
    for(unsigned i=0;i<Lines;i++) list[Doors+i]=lines[i].line;
    list[Doors+3]=events.line; list[Doors+4]=screen[0].line; list[Doors+5]=screen[1].line;
    const int n=sock::wait(list,Count,ready,ms);
    if(n<0) { ihu_log(L"[net] waiting: %d",sock::fault()); Sleep(200); }
    const unsigned t=GetTickCount();
    if(clock_.phone.b[0] && t-clock_.last>=1000) askTime();
    if(events.line!=None && status->now && screen[0].wanted && !screen[1].count && mapTries<4 && (!mapTries || t-mapAsked>5000)) askMap();
    if(events.line!=None && status->now) {
        fingers(); buttons();
        owner_();
        sounds[0].speak(door[Sound]);
        unsigned *want[2]={&shared::area->wantMain,&wantMap};
        for(unsigned i=0;i<2;i++) if(screen[i].line!=None && *want[i] && t-keyAt[i]>1000) { *want[i]=0; keyAt[i]=t; wholePicture(i?MapId:MainId); }
    } else { fingersDone=shared::area->fingers; keysDone=shared::area->keys; takenSeen=shared::area->taken; returnedSeen=shared::area->returned; sound_=Theirs; }
    // A cable that is pulled out says nothing. The phone answers for the clock every second.
    if(owner && t-heard>5000) { ihu_log(L"[session] the phone is silent"); owner->end(); }
    for(Line &l:lines) if(l.line!=None && &l!=owner && t-l.heardAt>30000) { ihu_log(L"[control] an idle line is closed"); l.end(); }
    if(n<=0) return;
    // What is open first: a new line may take the place of an old one.
    for(unsigned i=0;i<Lines;i++) if(ready[Doors+i] && lines[i].line==list[Doors+i]) lines[i].read();
    if(ready[Doors+3] && events.line==list[Doors+3]) onEvents();
    for(unsigned i=0;i<2;i++) if(ready[Doors+4+i] && screen[i].line==list[Doors+4+i]) screen[i].read();
    if(ready[Clock]) onTime();
    static u8 junk[2048];
    for(unsigned i=Alive;i<Doors;i++) for(unsigned k=0;ready[i] && k<16;k++) {
        Address a;
        const int got=sock::receiveFrom(door[i],junk,sizeof junk,a);
        if(got>0 && i>=Sound && i<Sound+4) { if(owner && sock::same(a,owner->from)) { heard=GetTickCount(); ++status->audio; if(!((i-Sound)&1)) sounds[(i-Sound)/2].packet(junk,(unsigned)got); } }
        // What else has come in the meantime, or the radio throws it away
        if(sock::wait(&door[i],1,&ready[i],0)<=0) break;
    }
    for(unsigned i=Control;i<=Map;i++) {
        if(!ready[i]) continue;
        Address from;
        const S s=sock::accept(door[i],from);
        if(s==None) continue;
        sock::direct(s);
        if(i==Control) {
            Line *l=0;
            for(Line &k:lines) if(k.line==None) l=&k;
            ++status->joined;
            ihu_log(L"[control] the phone joins, %u",status->joined);
            if(l) { l->line=s; l->from=from; l->heardAt=GetTickCount(); } else sock::close(s);
        } else if(i==Events) {
            if(!events.wanted || events.line!=None) { sock::close(s); continue; }
            events.line=s; events.n=events.pn=events.cseq=0;
            events.c.begin(events.shared,"Events-Salt","Events-Read-Encryption-Key","Events-Write-Encryption-Key");
            status->events=1;
            ihu_log(L"[events] open");
        } else {
            Stream &t2=screen[i-Screen];
            if(!t2.wanted || t2.line!=None) { sock::close(s); continue; }
            t2.line=s; t2.n=0;
            ihu_log(L"[screen] %s: open",i==Map?L"map":L"main");
        }
    }
}
static void finish() { for(Line &l:lines) if(l.line!=None) l.end(); endSession(); for(S &s:door) { sock::close(s); s=None; } }
}
