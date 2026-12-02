# Python utility benchmark

- `NOTICE.txt`: starter notice.
- `corelib.py`: dependency ordering, CSV parsing, version comparison, rate limiting, proportional splitting, and text wrapping.
- `perf.py`: inversion counting and sliding window maxima.
- `rex.py`: regular expression compiler, matcher, and command line tool.
- `shopkit/__init__.py`, `shopkit/money.py`, `shopkit/catalog.py`, `shopkit/cart.py`, `shopkit/report.py`: package exports, money, catalog, cart, and daily reporting.
- `test_corelib.py`, `test_perf.py`, `test_rex.py`, `test_shopkit.py`: unittest coverage.
- `RESULTS.md`: observed measurements, fixes, and assumptions.

Run tests with `python -m unittest -v`.

```text
> python rex.py a+b xaab
1 4
> python rex.py z abc
no match
> python rex.py "(a|b)+" ab
0 2
```

The regex compiler builds an ordered NFA. Matching advances all viable states together, merging paths that reach the same instruction at the same text position while keeping the higher priority path and its captures. Greedy and lazy branches are ordered in the compiled NFA, so nested alternatives do not trigger exponential backtracking.
