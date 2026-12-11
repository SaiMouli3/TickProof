#!/usr/bin/env python3
"""TickProof: turn timing requirements into measured evidence on QNX 8.0.

    tickproof.py gen   REQS.md                       # a model rewrites target/work.c for the requirements
    tickproof.py build [--arch aarch64le|x86_64]     # qcc, QNX SDP 8.0
    tickproof.py run   REQS.md --target root@HOST    # deploy, measure on QNX, save evidence, judge
    tickproof.py check REQS.md                       # judge the saved evidence; exit 1 on Failed or Stale

Verdicts come only from what rtloop measured on the target, never from the model.
Standard library only.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "target"
EVIDENCE = ROOT / ".tickproof" / "evidence.json"

UNIT_US = {"s": 1e6, "ms": 1e3, "us": 1.0, "µs": 1.0, "μs": 1.0}
NUM = r"(\d+(?:\.\d+)?)\s*(ms|us|µs|μs|s)\b"
WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}

# (kind, pattern, metric in the evidence, what it means). First match wins, so specific phrasings come first.
RULES = [
    ("consecutive", r"never miss more than (\d+|\w+) \w+ in a row", "max_consecutive_missed", "missed in a row"),
    ("missed", r"never miss (?:a|any) ", "missed", "missed samples"),
    ("jitter", r"jitter\b.*?" + NUM, "jitter_us.max", "worst-case jitter"),
    ("latency", r"latency\b.*?" + NUM, "latency_us.max", "worst-case wake-up latency"),
    ("fault", r"fault.*?" + NUM + r"|within\s+" + NUM + r".*fault", "fault_response_us.max", "worst-case fault response"),
    ("deadline", r"(?:deadline|within|complete)\D*?" + NUM, "completion_us.max", "worst-case completion"),
    ("period", r"(?:every|period\W*)\s*" + NUM, "period_us", "period"),
]
MANUAL = re.compile(r"\b(must|shall|should)\b", re.I)


def parse(text):
    """Requirement lines -> [{kind, limit, text, metric}]. Other must/shall lines become manual sign-offs."""
    reqs = []
    for line in text.splitlines():
        line = line.strip().lstrip("-*0123456789.) ").strip()
        if not line or line.startswith("#"):
            continue
        low = line.lower()
        for kind, pat, metric, label in RULES:
            m = re.search(pat, low)
            if not m:
                continue
            g = [x for x in m.groups() if x is not None]
            if kind == "consecutive":
                limit = float(g[0]) if g[0].isdigit() else float(WORDS[g[0]])
            elif kind == "missed":
                limit = 0.0
            else:
                limit = float(g[0]) * UNIT_US[g[1]]
            reqs.append({"kind": kind, "limit": limit, "text": line, "metric": metric, "label": label})
            break
        else:
            if MANUAL.search(low):
                reqs.append({"kind": "manual", "limit": None, "text": line, "metric": None, "label": "sign-off"})
    return reqs


def fingerprint(r):
    """Kind and limit, so rewording a line keeps the evidence but changing 5 ms to 2 ms does not."""
    return f"{r['kind']}:{r['limit']}" if r["kind"] != "manual" else "manual:" + " ".join(r["text"].lower().split())


def code_hash():
    h = hashlib.sha256()
    for p in sorted(TARGET.glob("*.[ch]")):
        h.update(p.name.encode() + p.read_bytes())
    return h.hexdigest()[:16]


def metric(result, path):
    v = result
    for part in path.split("."):
        v = None if v is None else v.get(part)
    return v


def fmt(kind, v):
    if kind in ("consecutive", "missed"):
        return f"{v:g}"
    return f"{v / 1000:g} ms" if v >= 1000 else f"{v:g} µs"


def judge(r, result):
    """(verdict, detail) for one requirement against one rtloop result."""
    if r["kind"] == "manual":
        return "Awaiting verification", "a person signs this off"
    v = metric(result, r["metric"])
    if r["kind"] == "period":
        ok = v == r["limit"] and result["missed"] == 0
        return ("Passed" if ok else "Failed"), f"ran every {fmt('period', v)}, {result['missed']} missed"
    if v is None:
        return "Failed", f"no {r['label']} measured"
    ok = v <= r["limit"]
    return ("Passed" if ok else "Failed"), f"{r['label']} {fmt(r['kind'], v)} {'≤' if ok else '>'} {fmt(r['kind'], r['limit'])}"


def check(reqs, ev):
    """Rows of (requirement, verdict, detail). Stale when the requirement or the code changed since measuring."""
    rows = []
    for r in reqs:
        if ev is None:
            rows.append((r["text"], "Not measured", "run `tickproof.py run`"))
            continue
        verdict, detail = judge(r, ev["result"])
        if r["kind"] != "manual":
            if ev["code"] != code_hash():
                verdict, detail = "Stale", f"code changed since it was measured; was {verdict}: {detail}"
            elif fingerprint(r) not in ev["requirements"]:
                was = [x for x in ev["snapshot"] if x["kind"] == r["kind"]]
                old = f"was {fmt(r['kind'], was[0]['limit'])}" if was and was[0]["limit"] is not None else "new"
                verdict, detail = "Stale", f"requirement changed ({old}); against the old run: {verdict}: {detail}"
            elif not ev["hardware"]:  # simulator timing proves nothing either way
                verdict, detail = "Awaiting verification", f"QEMU says {verdict}: {detail}; needs real hardware"
        rows.append((r["text"], verdict, detail))
    return rows


def print_rows(rows, ev):
    if ev:
        res = ev["result"]
        where = "hardware" if ev["hardware"] else "QEMU"
        print(f"Evidence: {res['os']} {res['release']} {res['machine']} ({where}), {res['samples']} samples, "
              f"{res['load_threads']} load threads, measured {ev['measured_at']}\n")
    w = max(len(t) for t, _, _ in rows)
    for text, verdict, detail in rows:
        print(f"{text:<{w}}  {verdict:<21}  {detail}")


REPORT_CSS = """
body{margin:0;background:#0d1117;color:#e6edf3;font:16px/1.45 -apple-system,'Segoe UI',Roboto,'DejaVu Sans',sans-serif}
main{max-width:1240px;margin:0 auto;padding:36px 40px}
h1{font-size:34px;margin:0}h1 span{color:#58a6ff}.sub{color:#8b949e;margin:4px 0 24px}
.ev{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:18px}.ev div{background:#161b22;border:1px solid #30363d;
border-radius:8px;padding:8px 14px}.ev b{display:block;font-size:12px;color:#8b949e;font-weight:600;text-transform:uppercase}
.note{background:#2d2a12;border:1px solid #6e5a14;color:#e3c46b;border-radius:8px;padding:10px 14px;margin-bottom:18px}
.sum{display:flex;gap:12px;margin-bottom:20px}.sum div{flex:1;border-radius:10px;padding:14px 18px;font-size:30px;font-weight:700}
.sum small{display:block;font-size:13px;font-weight:600;opacity:.85}
table{width:100%;border-collapse:collapse;background:#161b22;border:1px solid #30363d;border-radius:10px;overflow:hidden}
th{text-align:left;font-size:12px;text-transform:uppercase;color:#8b949e;padding:10px 14px;border-bottom:1px solid #30363d}
td{padding:12px 14px;border-bottom:1px solid #21262d;vertical-align:middle}tr:last-child td{border-bottom:0}
.badge{display:inline-block;border-radius:999px;padding:3px 12px;font-size:13px;font-weight:700;white-space:nowrap}
.Passed{background:#12361f;color:#3fb950}.Failed{background:#3d1418;color:#f85149}
.Awaiting{background:#2d2a12;color:#e3b341}.Stale{background:#30363d;color:#c9d1d9;outline:1px dashed #8b949e}
.Not{background:#30363d;color:#8b949e}.detail{color:#8b949e;font-size:14px}
.bar{position:relative;height:12px;background:#21262d;border-radius:6px;width:260px}
.bar i{position:absolute;left:0;top:0;bottom:0;border-radius:6px}.bar u{position:absolute;left:50%;top:-4px;bottom:-4px;
border-left:2px solid #e6edf3}.lim{font-size:12px;color:#8b949e;margin-top:6px}footer{color:#8b949e;font-size:13px;margin-top:18px}
"""


def report_html(reqs, ev, title):
    """A self-contained HTML evidence report: one row per requirement, measured value against its limit."""
    from html import escape as e
    rows = check(reqs, ev)
    counts = {k: sum(v.startswith(k) for _, v, _ in rows) for k in ("Passed", "Failed", "Awaiting", "Stale")}
    colors = {"Passed": "#12361f;color:#3fb950", "Failed": "#3d1418;color:#f85149",
              "Awaiting": "#2d2a12;color:#e3b341", "Stale": "#30363d;color:#c9d1d9"}
    names = {"Awaiting": "Awaiting verification"}
    out = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{e(title)} · TickProof</title>"
           f"<style>{REPORT_CSS}</style></head><body><main><h1><span>TickProof</span> · {e(title)}</h1>"
           "<p class='sub'>Timing requirements, measured on QNX 8.0</p>"]
    if ev:
        res = ev["result"]
        facts = [("Target OS", f"{res['os']} {res['release']}"), ("Machine", f"{res['machine']} · {res['cpus']} CPUs"),
                 ("Where", "real hardware" if ev["hardware"] else "QEMU (simulator)"),
                 ("Samples", f"{res['samples']:,} at {fmt('period', res['period_us'])}"),
                 ("CPU load", f"{res['load_threads']} busy threads"), ("Missed", str(res["missed"])),
                 ("Measured", ev["measured_at"])]
        out.append("<div class='ev'>" + "".join(f"<div><b>{k}</b>{e(v)}</div>" for k, v in facts) + "</div>")
        if not ev["hardware"]:
            out.append("<div class='note'>Measured in QEMU: a simulator's timing proves nothing either way, so timing "
                       "rows stay <b>Awaiting verification</b> with QEMU's number beside them.</div>")
    out.append("<div class='sum'>" + "".join(f"<div style='background:{colors[k]}'>{n}<small>{names.get(k, k)}</small></div>"
                                             for k, n in counts.items()) + "</div>")
    out.append("<table><tr><th>Requirement</th><th>Verdict</th><th>Measured vs limit</th><th>Details</th></tr>")
    for r, (text, verdict, detail) in zip(reqs, rows):
        bar = ""
        v = metric(ev["result"], r["metric"]) if ev and r["metric"] else None
        if v is not None and r["limit"] and r["kind"] != "period":
            ratio = v / r["limit"]
            color = "#3fb950" if ratio <= 1 else "#f85149"
            bar = (f"<div class='bar'><i style='width:{min(ratio, 2) * 50:.1f}%;background:{color}'></i><u></u></div>"
                   f"<div class='lim'>{fmt(r['kind'], v)} measured · limit {fmt(r['kind'], r['limit'])}</div>")
        out.append(f"<tr><td>{e(text)}</td><td><span class='badge {verdict.split()[0]}'>{e(verdict)}</span></td>"
                   f"<td>{bar}</td><td class='detail'>{e(detail)}</td></tr>")
    out.append("</table><footer>" + (f"Code fingerprint {ev['code']} · " if ev else "") +
               "Verdicts come only from what ran on QNX, never from a model.</footer></main></body></html>")
    return "".join(out)


def cmd_report(a):
    reqs = parse(Path(a.reqs).read_text())
    first = next((l.lstrip("# ").strip() for l in Path(a.reqs).read_text().splitlines() if l.startswith("#")), "Requirements")
    Path(a.out).write_text(report_html(reqs, load_evidence(), first))
    print(f"wrote {a.out}")
    return 0


def load_evidence():
    return json.loads(EVIDENCE.read_text()) if EVIDENCE.exists() else None


def cmd_check(a):
    reqs = parse(Path(a.reqs).read_text())
    ev = load_evidence()
    rows = check(reqs, ev)
    print_rows(rows, ev)
    return 1 if any(v in ("Failed", "Stale", "Not measured") for _, v, _ in rows) else 0


def cmd_build(a):
    return subprocess.call(["make", "-C", str(TARGET), f"ARCH={a.arch}"])


def cmd_run(a):
    reqs = parse(Path(a.reqs).read_text())
    period = next((int(r["limit"]) for r in reqs if r["kind"] == "period"), 1000)
    out = TARGET / "build" / a.arch
    ssh = ["ssh", "-o", "BatchMode=yes"] + (["-p", str(a.port)] if a.port else []) + [a.target]
    for name in ("rtsensor", "rtloop"):  # through ssh, not scp: QNX images may not ship sftp-server
        with open(out / name, "rb") as f:
            # write then rename: a binary still exiting from the last run can't be overwritten in place
            if subprocess.call(ssh + [f"cat > /tmp/{name}.new && chmod +x /tmp/{name}.new && mv -f /tmp/{name}.new /tmp/{name}"], stdin=f):
                print(f"could not copy {name} to {a.target}", file=sys.stderr)
                return 1
    remote = (f"/tmp/rtsensor & S=$!; sleep 1; /tmp/rtloop -p {period} -n {a.samples} -P {a.priority} "
              f"-L {a.load}; R=$?; kill $S; wait $S 2>/dev/null; exit $R")
    p = subprocess.run(ssh + [remote], capture_output=True, text=True)
    sys.stderr.write(p.stderr)
    if p.returncode:
        return p.returncode
    result = json.loads(p.stdout)
    if result.get("os") != "QNX":
        print(f"target reports {result.get('os')!r}, not QNX", file=sys.stderr)
        return 1
    EVIDENCE.parent.mkdir(exist_ok=True)
    ev = {"result": result, "hardware": not a.qemu, "code": code_hash(), "snapshot": reqs,
          "requirements": [fingerprint(r) for r in reqs], "measured_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    EVIDENCE.write_text(json.dumps(ev, indent=2, ensure_ascii=False))
    rows = check(reqs, ev)
    print_rows(rows, ev)
    return 1 if any(v == "Failed" for _, v, _ in rows) else 0


GEN_PROMPT = """You write the per-tick work function of a QNX 8.0 real-time loop.
Implement `int rt_work(const struct rt_sample *s)` from rt_sample.h. It runs at SCHED_FIFO priority once per period:
no blocking calls, no malloc, no printf, no floating point, bounded loops only, and it must finish well inside the
period. Return nonzero when the sample means a fault the loop must react to.
Start the file with one C comment line saying what you changed and why. Reply with the complete work.c in one ```c
block and nothing else.

rt_sample.h:
{header}

Current work.c:
{work}

Requirements:
{reqs}
{feedback}"""


def feedback(reqs, ev):
    """What QNX measured against each timing requirement, for the model to fix. Empty without evidence."""
    if not ev:
        return ""
    lines = [f"- {text}: {detail}" for (text, verdict, detail) in check(reqs, ev)
             if verdict == "Failed" or "says Failed" in detail]
    res = ev["result"]
    head = (f"\nMeasured on QNX {res['release']} with the current work.c ({res['samples']} cycles, "
            f"{res['missed']} missed releases):\n")
    return head + ("\n".join(lines) if lines else "- every timing requirement was met") + "\nFix what failed.\n"


def cmd_gen(a):
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        print("set OPENROUTER_API_KEY", file=sys.stderr)
        return 1
    reqs_text = Path(a.reqs).read_text()
    fb = feedback(parse(reqs_text), load_evidence())
    if fb:
        print("Feedback from QNX:" + fb.rstrip())
    prompt = GEN_PROMPT.format(header=(TARGET / "rt_sample.h").read_text(), work=(TARGET / "work.c").read_text(),
                               reqs=reqs_text, feedback=fb)
    body = {"model": a.model, "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                 {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        text = json.load(r)["choices"][0]["message"]["content"]
    m = re.search(r"```c\n(.*?)```", text, re.S)
    if not m or "rt_work" not in m.group(1):
        print("the model did not return a work.c:\n" + text, file=sys.stderr)
        return 1
    code = m.group(1)
    (TARGET / "work.c").write_text(code)
    print(f"\n{a.model} wrote target/work.c: {code.strip().splitlines()[0]}")
    print("Earlier evidence is now Stale (the code changed): build and run to measure it.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tickproof", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check"); p.add_argument("reqs"); p.set_defaults(f=cmd_check)
    p = sub.add_parser("report"); p.add_argument("reqs"); p.add_argument("-o", "--out", default="tickproof-report.html")
    p.set_defaults(f=cmd_report)
    p = sub.add_parser("build"); p.add_argument("--arch", default="aarch64le"); p.set_defaults(f=cmd_build)
    p = sub.add_parser("run"); p.add_argument("reqs"); p.add_argument("--target", required=True)
    p.add_argument("--arch", default="aarch64le"); p.add_argument("--port", type=int)
    p.add_argument("--qemu", action="store_true", help="the target is QEMU: build-and-run evidence, not timing")
    p.add_argument("-n", "--samples", type=int, default=10000); p.add_argument("--priority", type=int, default=50)
    p.add_argument("-L", "--load", type=int, default=0, help="busy threads below the loop's priority")
    p.set_defaults(f=cmd_run)
    p = sub.add_parser("gen"); p.add_argument("reqs")
    p.add_argument("--model", default=os.environ.get("TICKPROOF_MODEL", "anthropic/claude-sonnet-5.5"))
    p.set_defaults(f=cmd_gen)
    a = ap.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
