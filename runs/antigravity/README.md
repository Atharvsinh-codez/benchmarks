# Harness v2

## Files

- `NOTICE.txt`: starter notice file (unmodified).
- `corelib.py`: bug-fixed implementations of `topo_sort` (`CycleError`), `parse_csv_line`, `compare_versions`, `TokenBucket`, `split_amount`, and `wrap_text`.
- `perf.py`: fast `count_inversions` (divide-and-conquer with `bisect_right` and Timsort) and `sliding_max` (Van Herk prefix/suffix block maxima).
- `rex.py`: from-scratch linear-time regular expression engine (`compile`, `search`, `fullmatch`, `find_all`, `Pattern`, `Match`, `RexError`) with CLI.
- `shopkit/`: shopping utilities package (`money.py`, `catalog.py`, `cart.py`, `report.py`, `__init__.py`) with all support tickets and docstring bugs fixed.
- `test_corelib.py`, `test_perf.py`, `test_rex.py`, `test_shopkit.py`: `unittest` suites covering all modules.
- `README.md`, `RESULTS.md`: project overview and benchmark report.

## Running the tests

```bash
python -m unittest -v
```

## Example `rex.py` commands

Match (exit code 0):

```text
$ python rex.py "a+b" "xaab"
1 4
```

No match (exit code 1):

```text
$ python rex.py "xyz" "abcdef"
no match
```

Invalid pattern (stderr, exit code 2):

```text
$ python rex.py "[z-a]" "abc"
error: reversed character range 'z-a'
```

## How `rex.py` avoids exponential time

`rex.py` compiles every pattern iteratively into a finite NFA bytecode program and executes it in lockstep over the input string rather than using recursive backtracking. At each text position, epsilon-closure deduplicates NFA states with a per-position generation array so every state is expanded at most once per character, bounding execution to O(M * N) time even on nested quantifiers and ambiguous alternations. Unanchored `search` prepends a lazy match-any prefix inside the NFA so it scans the input in a single pass instead of restarting from every offset, and a bounded lazy DFA bitmask pre-filter rejects non-matching inputs in O(N) dictionary lookups.
