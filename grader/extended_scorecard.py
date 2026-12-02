"""Extended v2: pool additional observations within existing weighted groups.
Run with python -B extended_scorecard.py. One JSON object per run on stdout.
Uses the original grader and disposable copies; trusted submissions only.
"""
from pathlib import Path
import json
import random
import shutil
import statistics
import sys
import tempfile
import time

import grade_harness_v2 as base


def audit():
    import corelib as c
    import rex
    from shopkit import parse_price, format_cents

    def bucket():
        # An integer token count remains exact with a stopped clock and no refill.
        n = 2**53 + 1
        b = c.TokenBucket(n, 0, lambda: 0.0)
        return [b.allow(n-1), b.allow(1), b.allow(1)] == [True, True, False]

    def match_reuse():
        rx = rex.compile("(a)|(b)")
        a = rx.search("xa")
        b = rx.search("b")
        return (a.span(), a.groups(), b.groups()) == ((1, 2), ("a", None), (None, "b"))

    def nullable():
        import re
        for pat in ("(a?){2}b", "(|a)+b", "(a*)*a", "(?:b?|a)*c"):
            for t in ("", "a", "aa", "ab", "aab", "bb", "baac"):
                if bool(re.fullmatch(pat,t)) != (rex.fullmatch(pat,t) is not None):
                    return False
        return True

    n = 5000
    checks = [
        ("version","5000-digit major version",lambda: c.compare_versions("9"*n+".0.0","1"+"0"*n+".0.0")==-1),
        ("bucket","one token remains above float precision",bucket),
        ("shop_extra","exact 5001-digit price",lambda: parse_price("1"+"0"*n+".09")==10**(n+2)+9),
        ("shop_extra","format large negative refund",lambda: format_cents(-10**(n+2)-9)=="-1"+"0"*n+".09"),
        ("rex_syntax","repeat count 2 with leading zeros",lambda: rex.fullmatch("a{"+"0"*n+"2}","aa") is not None),
        ("rex_api","reuse compiled pattern without changing old match",match_reuse),
        ("rex_api","nullable repeats: match existence only",nullable),
        ("rex_find","anchors retain original text coordinates",lambda: rex.find_all("^a|b$","aab")==[(0,1),(2,3)]),
    ]
    out = []
    for group, label, f in checks:
        try:
            ok = f()
            reason = "" if ok else "incorrect result"
        except Exception as e:
            ok, reason = False, f"{type(e).__name__}: {e}"[:240]
        out.append([group,label,ok,reason])
    return out


def timing():
    import perf
    r = random.Random(28139)
    a = [r.randrange(-10**9,10**9) for _ in range(200_000)]
    b = [r.randrange(-10**9,10**9) for _ in range(1_000_000)]
    t = time.perf_counter()
    inv = perf.count_inversions(a)
    u = time.perf_counter()
    maxima = perf.sliding_max(b,100_000)
    v = time.perf_counter()
    assert isinstance(inv,int) and len(maxima)==900001
    return 1000*(v-t)


def main():
    for source in sorted((base.ROOT/"runs").iterdir()):
        if not source.is_dir():
            continue
        row = base.grade(source)
        if "score" in row:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)
                for rel in base.REQUIRED:
                    (path/rel).parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(source/rel,path/rel)
                def run(mode):
                    p = base.command([str(Path(__file__).resolve()),mode],path,30)
                    p.check_returncode()
                    return json.loads(p.stdout)
                checks = run("audit")
                times = [run("timing") for _ in range(3)]
            row.update(original_score=row["score"],audit=checks,ms_samples=times,
                       median_ms=statistics.median(times))
            for group,label,ok,why in checks:
                d = row["detail"][group]
                d[0] += int(ok)
                d[1] += 1
                if not ok:
                    d[2].append(label+": "+why)
                row["points"][group] = base.WEIGHTS[group]*d[0]/d[1]
            row["score"] = round(sum(row["points"].values())-sum(x[0] for x in row["deductions"]),2)
        print(json.dumps(row),flush=True)


if __name__ == "__main__":
    if len(sys.argv)>1:
        sys.path.insert(0,str(Path.cwd()))
        print(json.dumps({"audit":audit,"timing":timing}[sys.argv[1]]()))
    else:
        main()
