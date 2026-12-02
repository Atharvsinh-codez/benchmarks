# Harness v2

- `NOTICE.txt`: unmodified starter notice.
- `corelib.py`: dependency sorting, CSV and version parsing, token buckets, amount splitting, and text wrapping.
- `perf.py`: inversion counting by merge sort and sliding maxima by monotonic deque.
- `rex.py`: regular expression compiler, matcher, and command-line interface.
- `shopkit/__init__.py`: public package exports.
- `shopkit/money.py`, `catalog.py`, `cart.py`, `report.py`: exact cents, SKU prices and overrides, cart totals and coupons, and daily order summaries, respectively.
- `test_corelib.py`, `test_perf.py`, `test_rex.py`, `test_shopkit.py`: corresponding `unittest` suites.
- `RESULTS.md`: bug fixes, measurements, and the final test output.

Run `python -m unittest -v` from this directory with Python 3.10 or newer.

```text
> python rex.py "a+b" "xaab"
1 4
> python rex.py "z" "abc"
no match
> python rex.py "a{3,2}" "aaa"
error: reversed repeat counts
```

The examples exit with codes 0, 1, and 2, respectively. The error goes to stderr.

The regex engine compiles patterns to a prioritized nondeterministic finite automaton. It visits each instruction at each text position at most once per counter state, except at boundaries where a new non-overlapping match may begin. It reuses failed states across start positions, so overlapping choices do not cause exponential backtracking or a restart over the entire suffix for every character.
