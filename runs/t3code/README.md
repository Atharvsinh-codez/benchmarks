# harness v2

`corelib.py` has topo sort, CSV splitting, version comparison, a token bucket, cent splitting, and text wrapping. `perf.py` counts inversions and computes sliding-window maxima. `rex.py` is a regular-expression engine. `shopkit` prices a catalog, totals a cart, and writes a daily report.

Run the tests from this directory:

```
python -m unittest -v
```

Examples from `rex.py` (stdout as observed):

```
python rex.py "a+b" "xaab"
1 4

python rex.py "a+?" "aaa"
0 1

python rex.py "zzz" "abc"
no match
```

The engine compiles a pattern to bytecode and runs a backtracking search. Greedy quantifiers, lazy quantifiers, and left alternatives are tried in that priority order, so the first success is the same one Python's `re` module would take. Every instruction position is memoized, and a repeat that returns to the same instruction without consuming a character is cut off, so nested stars such as `(a+)+` stay polynomial instead of exponential.
