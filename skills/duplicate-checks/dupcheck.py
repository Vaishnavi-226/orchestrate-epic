"""Approximate Sonar-style duplication check on NEW code. Read-only on the repo (uses git archive / git diff by ref).

usage: python3 -I dupcheck.py <repo> <ref> <base> [min_tokens=100] [min_lines=10]

New code  = lines added in Sources/**/*.swift between <base> and <ref>, after `sonar.exclusions`.
Duplicate = a window of <min_tokens> tokens spanning >= <min_lines> lines that occurs at least twice in the
            Sources at <ref> (files in `sonar.cpd.exclusions` are skipped). Only NEW lines count as duplicated.
Tests are not scanned. Imports and comments are ignored. The result is an APPROXIMATION of Sonar, not its verdict.
"""
import collections
import fnmatch
import io
import os
import re
import subprocess
import sys
import tarfile

if len(sys.argv) < 4:
    sys.exit(__doc__)
repo, ref, base = sys.argv[1], sys.argv[2], sys.argv[3]
min_tokens = int(sys.argv[4]) if len(sys.argv) > 4 else 100
min_lines = int(sys.argv[5]) if len(sys.argv) > 5 else 10


def git(*a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True, check=True).stdout


def props():
    path = os.path.join(repo, "sonar-project.properties")
    if not os.path.exists(path):
        return {}
    txt = open(path).read().replace("\\\n", "")
    out = {}
    for line in txt.splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = [p.strip() for p in v.split(",") if p.strip()]
    return out


P = props()


def excluded(path, key):
    for pat in P.get(key, []):
        rx = fnmatch.translate(pat.replace("**/", "*").replace("/**", "*"))
        if re.match(rx, path) or fnmatch.fnmatch(path, pat.replace("**/", "*")):
            return True
    return False


new = collections.defaultdict(set)
diff = git("diff", "-U0", base, ref, "--", "Sources").decode("utf8", "ignore")
cur = None
for line in diff.splitlines():
    if line.startswith("+++ b/"):
        cur = line[6:]
    elif line.startswith("@@") and cur:
        m = re.search(r"\+(\d+)(?:,(\d+))?", line)
        s, c = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
        new[cur].update(range(s, s + c))
new = {f: l for f, l in new.items() if f.endswith(".swift") and not excluded(f, "sonar.exclusions")}
if not new:
    print("NOT APPLICABLE: no new Swift files under Sources/ between the base and the ref. "
          "This check only reads Swift code under Sources/, so it says nothing about this change. "
          "Do not treat this as a clean result.")
    sys.exit(0)

files = {}
tf = tarfile.open(fileobj=io.BytesIO(git("archive", ref, "Sources")))
for m in tf.getmembers():
    if m.isfile() and m.name.endswith(".swift") and not excluded(m.name, "sonar.exclusions") \
            and not excluded(m.name, "sonar.cpd.exclusions"):
        files[m.name] = tf.extractfile(m).read().decode("utf8", "ignore")

TOK = re.compile(r'"(?:\\.|[^"\\])*"|[A-Za-z_][A-Za-z_0-9]*|\d[\w.]*|==|!=|<=|>=|&&|\|\||->|\?\?|\.\.\.|[^\s]')


def tokens(text):
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        line = re.sub(r"//.*", "", line)
        if re.match(r"\s*import\s", line):
            continue
        for t in TOK.findall(line):
            out.append((t, n))
    return out


windows = collections.defaultdict(list)
toks = {}
for f, text in files.items():
    t = tokens(text)
    toks[f] = t
    for i in range(len(t) - min_tokens + 1):
        if t[i + min_tokens - 1][1] - t[i][1] + 1 < min_lines:
            continue
        windows[hash(tuple(x[0] for x in t[i:i + min_tokens]))].append((f, i))

dup = collections.defaultdict(set)
partners = collections.defaultdict(collections.Counter)
for occ in windows.values():
    if len(occ) < 2:
        continue
    for f, i in occ:
        if f not in new:
            continue
        hit = set(range(toks[f][i][1], toks[f][i + min_tokens - 1][1] + 1)) & new[f]
        if hit:
            dup[f] |= hit
            for g, _ in occ:
                if g != f:
                    partners[f][os.path.basename(g)] += 1


def ranges(lines):
    out, start, prev = [], None, None
    for n in sorted(lines):
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append((start, prev))
            start = prev = n
    if start is not None:
        out.append((start, prev))
    return ", ".join(f"{a}-{b}" if a != b else str(a) for a, b in out)


total_new = sum(len(v) for v in new.values())
total_dup = sum(len(v) for v in dup.values())
print(f"ref={ref[:9]} base={base[:9]} window={min_tokens}tok/{min_lines}lines: "
      f"new lines={total_new}, duplicated new lines={total_dup}, density={100 * total_dup / max(total_new, 1):.1f}% (approximation)")
for f, v in sorted(dup.items(), key=lambda kv: -len(kv[1])):
    top = ", ".join(n for n, _ in partners[f].most_common(3))
    print(f"  {f}: {len(v)} dup lines at {ranges(v)} | also in: {top}")
