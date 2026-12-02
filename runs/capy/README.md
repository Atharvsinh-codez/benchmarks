# Harness v2

Small Python utilities, a shop kit, and a regular-expression engine. Python 3.10+ and the standard library only.

`corelib.py` has topological sort, CSV field splitting, version comparison, a token bucket, largest-remainder money splits, and word wrap. `perf.py` counts inversions and sliding-window maxima. `rex.py` is the regular-expression engine. `shopkit` prices a catalog in integer cents, applies cart coupons, and builds a daily report.

Run the tests from this directory:

```
python -m unittest -v
```

`rex.py` searches from the command line. A match prints the span and exits 0:

```
python rex.py "a+b" "xaab"
```

```
1 4
```

No match prints `no match` and exits 1:

```
python rex.py "a$" "a\n"
```

```
no match
```

An invalid pattern prints `error: ...` to stderr, prints nothing to stdout, and exits 2:

```
python rex.py "*a" "a"
```

```
error: nothing to repeat
```

The engine compiles a pattern to bytecode and runs a memoized search. Each instruction and text position is solved once: the preferred branch (more repeats when greedy, fewer when lazy, the left alternative) is tried first, and a cached success or failure is reused instead of exploring that state again. Work is linear in the text length times the program size, so nested quantifiers such as `(a+)+` cannot go exponential. The matcher uses an explicit stack, so a long text or a deeply nested pattern does not depend on Python's recursion limit.
