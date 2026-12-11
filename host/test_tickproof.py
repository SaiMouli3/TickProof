"""python3 host/test_tickproof.py: parser, verdicts and staleness. The numbers in examples/result-pi5.json are a
fixture for this test, not a measurement."""
import json
from pathlib import Path
import tickproof as tp

ROOT = Path(__file__).resolve().parent.parent
reqs = tp.parse((ROOT / "examples/motor-controller.md").read_text())
assert [r["kind"] for r in reqs] == ["period", "latency", "jitter", "deadline", "fault", "consecutive", "manual"], reqs
assert [r["limit"] for r in reqs[:6]] == [1000, 100, 50, 500, 5000, 1], reqs

result = json.loads((ROOT / "examples/result-pi5.json").read_text())
ev = {"result": result, "hardware": True, "code": tp.code_hash(), "snapshot": reqs,
      "requirements": [tp.fingerprint(r) for r in reqs], "measured_at": "test"}
verdicts = [v for _, v, _ in tp.check(reqs, ev)]
assert verdicts == ["Passed"] * 6 + ["Awaiting verification"], verdicts

# Rewording keeps the evidence; tightening a limit makes it Stale and shows the old run against the new limit.
reworded = tp.parse("- The worst-case wake-up latency shall be below 100 us.")
assert tp.check(reworded, ev)[0][1] == "Passed"
tight = tp.parse("- Wake-up latency must stay under 20 us.")
row = tp.check(tight, ev)[0]
assert row[1] == "Stale" and "was 100 µs" in row[2] and "Failed" in row[2], row

# QEMU runs are build-and-run evidence only.
qemu = tp.check(reqs, dict(ev, hardware=False, result=dict(result, latency_us={"max": 180.0})))
assert qemu[1][1] == "Awaiting verification" and "QEMU says Failed" in qemu[1][2], qemu[1]
# Changed code invalidates every measured row.
assert tp.check(reqs, dict(ev, code="other"))[0][1] == "Stale"
# A failing measurement.
assert tp.check(reqs, dict(ev, result=dict(result, latency_us={"max": 180.0})))[1][1] == "Failed"
# gen's feedback names exactly the requirements QNX measured as failing.
fb = tp.feedback(reqs, dict(ev, result=dict(result, latency_us={"max": 180.0})))
assert "latency" in fb and "Fix what failed" in fb and "Jitter" not in fb
assert tp.feedback(reqs, None) == ""
print("ok")
