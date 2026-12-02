# README

`corelib.py` contains the six small utilities: topological sorting, CSV line
parsing, version comparison, a token bucket, exact proportional splitting, and
text wrapping.

`perf.py` contains an O(n log n) inversion counter and an O(n) sliding-window
maximum.

`rex.py` is a standalone regular-expression engine with a Thompson NFA / Pike
VM backend, leftmost-first matching, capturing groups, and a small command-line
interface.

`shopkit/` contains `money.py` (price parsing and formatting), `catalog.py`
(prices and temporary overrides), `cart.py` (quantities, coupons, shipping),
and `report.py` (daily summaries).

Run the tests from this directory with:

```text
python -m unittest -v
```

## rex.py examples

```text
$ python rex.py "a+b" "xaab"
1 4
$ python rex.py "(a|b)+" "ab"
0 2
$ python rex.py "a+" "bbb"
no match
```

The first two commands exit with 0; the last exits with 1.

## Avoiding exponential time

`rex.py` never backtracks over the text. It compiles the pattern to a Thompson
NFA whose instructions are `split`, `jmp`, `save`, consuming class instructions,
assertions, and `match`. Matching uses a Pike VM: at each text position it keeps
a priority-ordered list of threads, adds a new start thread for `search`, and
deduplicates threads that reach the same program counter, so each instruction is
executed at most once per position. Greedy, lazy, and alternation priority are
encoded by the order of the two targets of each `split`; captures are immutable
tuples copied only when a `save` executes, and counted repeats are cloned at
compile time. The running time is therefore bounded by the text length times the
program size, and the parser, compiler, and VM are iterative, so deeply nested
groups and long texts do not hit Python's recursion limit.
