import pathlib, subprocess

root = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
p = root / "run_mapwake_test.py"
t = p.read_text(encoding="utf-8")

t = t.replace(
'''        CHECK(acts.size() == 4, "S1 expected exactly 4 actions (AskTarget, AskRoot, AskTarget, then none after live)");
        CHECK(acts[0].first == 0 && acts[0].second == MapWake::AskTarget, "S1 first ask immediate target");
        CHECK(acts[1].first == 3500 && acts[1].second == MapWake::AskRoot, "S1 retry2 root at 3500ms");
        CHECK(acts[2].first == 4000 && acts[2].second == MapWake::AskTarget, "S1 retry2 target at 4000ms (500ms gap)");''',
'''        for (auto &pr : acts) std::printf("  S1 act at %u ms: type %u\\n", pr.first, pr.second);
        CHECK(acts.size() == 3, "S1 expected exactly 3 actions (AskTarget, AskRoot, AskTarget), then silent once live");
        CHECK(acts[0].first == 0 && acts[0].second == MapWake::AskTarget, "S1 first ask immediate target");
        CHECK(acts[1].first == 3500 && acts[1].second == MapWake::AskRoot, "S1 retry2 root at 3500ms");
        CHECK(acts[2].first == 4000 && acts[2].second == MapWake::AskTarget, "S1 retry2 target at 4000ms (500ms gap)");'''
)

t = t.replace(
'''        CHECK(asksAfterConfirm >= 1 && asksAfterConfirm <= 8, "S2 rewake bounded and keeps retrying during continued drought");''',
'''        CHECK(asksAfterConfirm >= 12 && asksAfterConfirm <= 24, "S2 rewake keeps bounded retry cadence during continued 60s drought");'''
)

p.write_text(t, encoding="utf-8")
r = subprocess.run([r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe", "-X", "utf8", str(p)], capture_output=True, text=True)
print(r.stdout)
print(r.stderr)
assert r.returncode == 0
