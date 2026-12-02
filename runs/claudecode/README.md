# Harness v2 implementation

- `corelib.py` implements graph ordering, CSV parsing, version comparison, token-bucket limiting, proportional splitting, and text wrapping.
- `perf.py` provides fast inversion counting and sliding-window maxima.
- `rex.py` implements the documented regular-expression subset and command-line search.
- `shopkit/` contains exact money handling, catalog, cart, and daily-report utilities.
- `test_corelib.py`, `test_perf.py`, `test_rex.py`, and `test_shopkit.py` are the `unittest` suites.
- `NOTICE.txt` is the unchanged starter notice; `RESULTS.md` records fixes and measured runs.

Run all tests from this directory with:

```text
python -m unittest -v
```

Example commands and output:

```text
python rex.py "a+b" "xaab"
1 4

python rex.py "a+?" "aaa"
0 1

python rex.py "<.+?>" "<a><b>"
0 3
```

The engine parses patterns into an ordered Thompson NFA. It tracks reachable states once per input position instead of exploring backtracking paths, so ambiguous nested quantifiers do not generate exponentially many paths; ordered NFA branches preserve greedy/lazy and alternative priority. Search advances all candidate starts together, avoiding a fresh full scan at every position.
