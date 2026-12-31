// Minimal falsification harness for SensusCarPlay's REAL session.h Line::read / Line::handle / Cipher.
// Reuses tests/receiver.cpp's POSIX-backed WinCE/ws2.dll shims and ihu_log capture verbatim.
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <unistd.h>
#include <sys/time.h>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#define main orig_receiver_main
#include "receiver_linux.cpp"
#undef main

static std::string esc(const unsigned char *p, size_t n) {
    std::string o;
    for (size_t i = 0; i < n; i++) {
        unsigned char c = p[i];
        if (c == '\r') o += "\\r";
        else if (c == '\n') o += "\\n";
        else if (c >= 32 && c < 127) o += (char)c;
        else { char b[8]; snprintf(b, sizeof b, "\\x%02x", c); o += b; }
    }
    return o;
}

struct CaseOpt {
    const char *label;
    std::string req;
    bool channelEncrypted;   // sets Line::c.on via Cipher::begin (as after pair-verify at session.h:645)
    bool wireEncrypted;      // if true, client uses matching Cipher::send (pairing.h:194); else raw ::send plaintext
};

static void runCase(const CaseOpt &opt) {
    // Fresh real TCP connection over IPv6 loopback
    int ls = ::socket(AF_INET6, SOCK_STREAM, 0);
    int one = 1; setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    sockaddr_in6 sa{}; sa.sin6_family = AF_INET6; sa.sin6_addr = in6addr_loopback; sa.sin6_port = 0;
    if (::bind(ls, (sockaddr*)&sa, sizeof sa) != 0) { perror("bind"); exit(2); }
    if (::listen(ls, 4) != 0) { perror("listen"); exit(2); }
    socklen_t sl = sizeof sa; getsockname(ls, (sockaddr*)&sa, &sl);
    unsigned short port = ntohs(sa.sin6_port);

    sockaddr_in6 ca{}; ca.sin6_family = AF_INET6; ca.sin6_addr = in6addr_loopback; ca.sin6_port = htons(port);
    int cs = ::socket(AF_INET6, SOCK_STREAM, 0);
    if (::connect(cs, (sockaddr*)&ca, sizeof ca) != 0) { perror("connect"); exit(2); }
    int sv = ::accept(ls, 0, 0);
    if (sv < 0) { perror("accept"); exit(2); }

    session::owner = 0;
    session::Line &l = session::lines[0];
    l.line = (sock::S)sv;
    memset(&l.c, 0, sizeof l.c);
    l.n = l.pn = 0; l.heardAt = GetTickCount(); l.good = false;
    memset(l.box, 0, 256); memset(l.plain, 0, 256);

    u8 sharedKey[32]; for (int i = 0; i < 32; i++) sharedKey[i] = (u8)(0x30 + i);
    pairing::Cipher client_c;
    memset(&client_c, 0, sizeof client_c);
    if (opt.channelEncrypted) {
        // Exactly as session.h:645 (server side: r="Control-Write...", w="Control-Read...")
        l.c.begin(sharedKey, "Control-Salt", "Control-Write-Encryption-Key", "Control-Read-Encryption-Key");
        // Client side swapped: client writes what server reads, reads what server writes
        client_c.begin(sharedKey, "Control-Salt", "Control-Read-Encryption-Key", "Control-Write-Encryption-Key");
    }

    said.clear();
    if (opt.wireEncrypted) {
        bool ok = client_c.send((sock::S)cs, (const u8*)opt.req.data(), (unsigned)opt.req.size());
        printf("  client Cipher::send returned: %s\n", ok ? "true" : "false");
    } else {
        ssize_t s = ::send(cs, opt.req.data(), opt.req.size(), 0);
        printf("  raw plaintext sent on wire: %zd bytes\n", s);
    }

    // Call SensusCarPlay's REAL Line::read()
    l.read();

    // Read whatever server put on the wire (timeout 600 ms)
    timeval tv{}; tv.tv_sec = 0; tv.tv_usec = 600000;
    setsockopt(cs, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    unsigned char rbuf[16384];
    ssize_t got = ::recv(cs, rbuf, sizeof rbuf, 0);
    printf("=== %s ===\n", opt.label);
    printf("  l.c.on(after)=%d, l.line(open=%s), l.n(leftover box)=%u, l.pn(pending plain)=%u\n",
           (int)l.c.on, (l.line == (sock::S)sv ? "yes" : "no (closed)"), l.n, l.pn);
    printf("  recv on client socket: ");
    if (got > 0) {
        printf("%zd raw bytes", got);
        if (opt.channelEncrypted && opt.wireEncrypted) {
            u8 box[16384]; memcpy(box, rbuf, (size_t)got);
            unsigned bn = (unsigned)got;
            u8 plain[65536]; unsigned pn = 0;
            bool openOk = client_c.open(box, bn, plain, pn, sizeof plain);
            printf("\n  client Cipher::open ok=%s, decrypted plain size=%u\n    DECRYPTED RESPONSE: \"%s\"\n",
                   openOk ? "true" : "false", pn, esc(plain, pn).c_str());
        } else {
            printf("\n    RAW WIRE RESPONSE: \"%s\"\n", esc(rbuf, (size_t)got).c_str());
            // If positive control /info has body, find header/body split and show body length and whether displays key appears
            std::string all((const char*)rbuf, (size_t)got);
            size_t hdrEnd = all.find("\r\n\r\n");
            if (hdrEnd != std::string::npos) {
                size_t bodyLen = all.size() - (hdrEnd + 4);
                bool hasDisplays = all.find("displays", hdrEnd) != std::string::npos;
                bool has111Uuid = all.find("4d6f1f5e-5a0c-4c57-9d5b-0c1b7e2a0002", hdrEnd) != std::string::npos;
                printf("    body_bytes=%zu, body_has_'displays'=%s, body_has_MapId(uuid)=%s\n",
                       bodyLen, hasDisplays ? "true" : "false", has111Uuid ? "true" : "false");
            }
        }
    } else if (got == 0) {
        printf("0 bytes (TCP EOF: peer closed connection)\n");
    } else {
        printf("0 bytes (recv timeout after 600 ms, no bytes received)\n");
    }
    printf("  ihu_log lines:\n");
    if (said.empty()) printf("    <none>\n");
    else {
        std::string tmp = said;
        size_t pos = 0;
        while (pos < tmp.size()) {
            size_t nl = tmp.find('\n', pos);
            if (nl == std::string::npos) nl = tmp.size();
            printf("    %s\n", tmp.substr(pos, nl - pos).c_str());
            pos = nl + 1;
        }
    }
    printf("\n");

    // Cleanup sockets directly (Line state reset manually)
    ::close(cs);
    if (l.line != sock::None) ::close((int)l.line);
    l.line = sock::None; l.n = l.pn = 0; l.c.on = false;
    ::close(ls);
}

int main() {
    setvbuf(stdout, NULL, _IONBF, 0);
    if(!sock::start()) { printf("sock::start failed\n"); return 3; }
    printf("sock::start OK\n");
    shared::open();
    check::Status st;
    memset(&st, 0, sizeof st);
    session::begin(st);

    const std::string sensusGetHttp11 =
        "GET /ctrl-int/1/connect HTTP/1.1\r\n"
        "Host: 127.0.0.1\r\n"
        "User-Agent: AirPlay/950.7.1\r\n"
        "AirPlay-Receiver-Device-ID: 12345678901234\r\n"
        "Connection: close\r\n\r\n";

    std::vector<CaseOpt> cases = {
        {"S1: SensusCarPlay finder.h exact GET /ctrl-int/1/connect (HTTP/1.1, no CSeq) -> Line::read BEFORE pairing (c.on=false, raw plaintext)",
         sensusGetHttp11, false, false},
        {"S2: GET /ctrl-int/1/connect (RTSP/1.0, CSeq: 1) -> Line::read BEFORE pairing (c.on=false, raw plaintext)",
         "GET /ctrl-int/1/connect RTSP/1.0\r\nCSeq: 1\r\nHost: 127.0.0.1\r\n\r\n", false, false},
        {"S3 [POSITIVE CONTROL]: GET /info (RTSP/1.0, CSeq: 2) -> Line::read BEFORE pairing (whitelisted at session.h:617-618,656)",
         "GET /info RTSP/1.0\r\nCSeq: 2\r\n\r\n", false, false},
        {"S4: AFTER pair-verify channel (c.on=true), RAW PLAINTEXT SensusCarPlay GET /ctrl-int/1/connect on wire",
         sensusGetHttp11, true, false},
        {"S5: AFTER pair-verify channel (c.on=true), PROPERLY ENCRYPTED GET /ctrl-int/1/connect on wire",
         sensusGetHttp11, true, true},
    };
    for (const auto &c : cases) runCase(c);
    return 0;
}
