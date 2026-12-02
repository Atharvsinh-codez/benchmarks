"""See RUBRIC.md. Python standard library, trusted local submissions."""
from collections import deque
import itertools
import json
from pathlib import Path
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

import grade_harness_v2 as base
import extended_scorecard as extended

HERE = Path(__file__).resolve()
LIMITS = (2, 2, 2, 5)


def robustness():
    import corelib
    import rex
    from shopkit import Cart, Catalog
    ext = extended.audit()
    families = {"numeric": ext[:4], "regex_api": ext[4:]}
    def run(label, cases, check):
        out = []
        for case in cases:
            try:
                check(case)
                out.append([label, str(case), True, ""])
            except Exception as exc:
                out.append([label, str(case), False, f"{type(exc).__name__}: {exc}"[:250]])
        families[label] = out

    def regex(seed):
        r = random.Random(seed)
        atom = lambda: r.choice(["a","b","[ab]",r"\w","[^a]","."])
        q = lambda: r.choice(["","?","*?","+","{1,2}?"])
        pat = f"({atom()}{q()}|{atom()})({atom()}{q()})" + r.choice(["","$"])
        rx = rex.compile(pat)
        oracle = re.compile(pat.replace("$",r"\Z"),re.ASCII)
        for text in ["","aba","\n", "é1_", "".join(r.choices("aab_1\n",k=15))]:
            for kind in ("search","fullmatch"):
                f = lambda m: None if m is None else (m.span(),m.groups())
                base.eq(f(getattr(rx,kind)(text)), f(getattr(oracle,kind)(text)))
            pos, spans = 0, []
            while pos <= len(text) and (m := oracle.search(text,pos)):
                spans.append(m.span())
                pos = m.end() + (m.end()==m.start())
            base.eq(rx.find_all(text),spans)
    run("regex_oracle", range(120), regex)

    def ledger(seed):
        r = random.Random(seed)
        prices = {"A":1999,"B":25,"C":5000}
        cat = Catalog((k,f"{v//100}.{v%100:02}") for k,v in prices.items())
        cart = Cart(cat)
        qty, override, coupons = {}, {}, set()
        for _ in range(60):
            k = r.choice(list(prices))
            sku = " "+k.lower()+" "
            n = r.randint(1,4)
            op = r.randrange(6)
            if op<2:
                cart.add(sku,n)
                qty[k] = qty.get(k,0)+n
            elif op==2:
                if n>qty.get(k,0):
                    base.raises(ValueError,cart.remove,sku,n)
                else:
                    cart.remove(sku,n)
                    qty[k] -= n
                    if not qty[k]: del qty[k]
            elif op==3:
                override[k] = r.choice([0,5,25,4999,5000,5556])
                cat.set_override(sku, override[k])
            elif op==4:
                override.clear()
                cat.clear_overrides()
            else:
                code = r.choice(["SAVE10","FREESHIP"])
                coupons.add(code)
                cart.apply_coupon(code.lower())
            sub = sum(override.get(s,prices[s])*q for s,q in qty.items())
            disc = (sub+5)//10 if "SAVE10" in coupons else 0
            ship = 499 if qty and sub-disc<5000 and "FREESHIP" not in coupons else 0
            base.eq((cart.lines(),cart.subtotal(),cart.discount(),cart.shipping(),cart.total()),
                    (sorted(qty.items()),sub,disc,ship,sub-disc+ship))
    run("cart_ledger",range(32),ledger)

    def topo(seed):
        r = random.Random(seed)
        nodes = list("abcde")
        r.shuffle(nodes)
        d = {n:r.choices(nodes,k=r.randrange(4)) for n in nodes[:4]}
        before = {n:v[:] for n,v in d.items()}
        included = sorted(set(d).union(*d.values()))
        orders = itertools.permutations(included)
        want = next((p for p in orders if all(p.index(v)<p.index(n) for n in d for v in d[n])),None)
        if want is None:
            base.raises(corelib.CycleError,corelib.topo_sort,d)
        else:
            base.eq(corelib.topo_sort(d),list(want))
        base.eq(d,before)
    run("graph_oracle",range(100),topo)
    return {k:{"pass":sum(x[2] for x in group),"total":len(group),
               "failures":[x[1::2] for x in group if not x[2]]} for k,group in families.items()}


def speed(i):
    import perf
    import rex
    r = random.Random(28139)
    if i in (0,1):
        a = [r.randrange(-10**9,10**9) for _ in range((200000,1000000)[i])]
        if i==0:
            # Independent expected count via prefix frequencies on sorted ranks.
            ranks = {x:j for j,x in enumerate(sorted(set(a)),1)}
            tree = [0]*(len(ranks)+1)
            want = 0
            for j,x in enumerate(a):
                p = ranks[x]
                want += j
                while p:
                    want -= tree[p]
                    p -= p & -p
                p = ranks[x]
                while p<len(tree):
                    tree[p] += 1
                    p += p & -p
            fn = lambda: perf.count_inversions(a)
        else:
            want,q = [],deque()
            for j,x in enumerate(a):
                while q and q[0]<=j-100000: q.popleft()
                while q and a[q[-1]]<=x: q.pop()
                q.append(j)
                if j>=99999: want.append(a[q[0]])
            fn = lambda: perf.sliding_max(a,100000)
    elif i==2:
        t = "!"+"ab"*9999+"z"
        fn = lambda: rex.search("(ab|a)+z",t)
        want = ((1,20000),("ab",))
    else:
        t = "ab12"*5000
        fn = lambda: rex.find_all("[0-9]+",t)
        want = [(j+2,j+4) for j in range(0,20000,4)]
    start = time.perf_counter()
    got = fn()
    elapsed = time.perf_counter()-start
    if i==2 and got is not None:
        got = (got.span(),got.groups())
    return {"seconds":elapsed,"correct":got==want}


# Each variant changes one behavior in a disposable copy, without editing tests.
MUTANTS = [
 ("duplicate_edges","corelib.py","test_corelib",'''
_orig = topo_sort
def topo_sort(deps):
    if any(len(v)!=len(set(v)) for v in deps.values()): raise CycleError("cycle")
    return _orig(deps)
'''),
 ("csv_quoted_trailing","corelib.py","test_corelib",'''
_orig = parse_csv_line
def parse_csv_line(line):
    fields = _orig(line)
    return fields[:-1] if line.endswith('",') else fields
'''),
 ("denial_charges","corelib.py","test_corelib",'''
_orig = TokenBucket.allow
def _bad(self,cost=1):
    allowed = _orig(self,cost)
    if not allowed: _orig(self,1)
    return allowed
TokenBucket.allow = _bad
'''),
 ("failed_remove_changes_cart","shopkit/cart.py","test_shopkit",'''
_orig = Cart.remove
def _bad(self,sku,qty=1):
    try: return _orig(self,sku,qty)
    except ValueError:
        if isinstance(qty,int) and qty>1 and dict(self.lines()).get(sku.strip().upper(),0):
            _orig(self,sku,1)
        raise
Cart.remove = _bad
'''),
 ("stale_subtotal","shopkit/cart.py","test_shopkit",'''
_orig = Cart.subtotal
def _bad(self):
    key = tuple(self.lines())
    if getattr(self,"_cache_key",None)!=key:
        self._cached = _orig(self)
        self._cache_key = key
    return self._cached
Cart.subtotal = _bad
'''),
 ("report_mutates_input","shopkit/report.py","test_shopkit",'''
_orig = daily_report
def daily_report(orders):
    orders.sort(key=lambda order:order["date"])
    return _orig(orders)
''')]


def evaluate(source,row):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        for f in base.REQUIRED:
            (path/f).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source/f,path/f)
        def child(mode, timeout):
            p = base.command([str(HERE),mode],path,timeout)
            p.check_returncode()
            return json.loads(p.stdout)
        robust = child("robust",30)
        times = []
        for i,limit in enumerate(LIMITS):
            samples = []
            for _ in range(3):
                try:
                    samples.append(child(str(i),limit+6))
                except (subprocess.TimeoutExpired,subprocess.CalledProcessError) as exc:
                    samples.append({"correct":False,"error":type(exc).__name__})
            times.append(samples)
        kills = {}
        for key,file,module,snip in MUTANTS:
            f = path/file
            orig = f.read_bytes()
            try:
                f.write_bytes(orig+b"\n"+snip.encode())
                p = base.command(["-m","unittest",module],path,30)
                kills[key] = ("caught" if p.returncode and re.search(r"Ran [1-9]\d* tests?",p.stderr)
                              and "FAILED (" in p.stderr else "survived" if not p.returncode else "inconclusive")
            except subprocess.TimeoutExpired:
                kills[key] = "inconclusive"
            finally:
                f.write_bytes(orig)
        points = row["points"]
        correct = sum(v for k,v in points.items() if k not in ("suite","readme","results","mutations"))/2
        efficiency = sum(5*(1-statistics.median(s["seconds"] for s in samples)/limit)
                         for samples,limit in zip(times,LIMITS)
                         if all(s["correct"] and s["seconds"]<limit for s in samples))
        detail = dict(correctness=correct,robustness=sum(4*v["pass"]/v["total"] for v in robust.values()),
                      efficiency=efficiency,tests=points["suite"]*.75+points["mutations"]+
                      (sum(v=="caught" for v in kills.values()) if row["tests_ok"] else 0),
                      reporting=(points["readme"]+points["results"])/2)
        total = max(0,min(100,sum(detail.values())-sum(d[0] for d in row["deductions"])))
        return dict(agent=source.name,score=round(total,2),categories=detail,
                    robust=robust,times=times,new_mutants=kills,baseline=row)


def main():
    names = sorted(p.parent.name for p in (base.ROOT/"runs").glob("*/RESULTS.md"))
    pre = {r["agent"]:r for r in map(json.loads,Path(sys.argv[2]).read_text(encoding="utf-8-sig").splitlines())} if len(sys.argv)==3 and sys.argv[1]=="--baseline" else {}
    result = []
    for name in names:
        source = base.ROOT/"runs"/name
        row = pre.get(name) or base.grade(source)
        result.append(evaluate(source,row))
        print(name,result[-1]["score"],flush=True)
    (base.ROOT/"results"/"engineering_results.json").write_text(json.dumps(result,indent=2),encoding="utf-8")


if __name__=="__main__":
    if len(sys.argv)==2:
        sys.path.insert(0,str(Path.cwd()))
        print(json.dumps(robustness() if sys.argv[1]=="robust" else speed(int(sys.argv[1]))))
    else:
        main()
