# Utilities and prioritized regex engine

`corelib.py` provides dependency ordering, CSV/version helpers, a token bucket, proportional allocation, and text wrapping. `perf.py` contains inversion counting and sliding-window maxima. `rex.py` implements the documented regex subset. `shopkit/` implements exact money, catalogs, carts, and daily reports. The four `test_*.py` files are the unittest suite; run it with `python -m unittest -v`.

Examples (run from this directory):

```console
$ python rex.py 'a+b' xaab
1 4
$ python rex.py '(a|b)+' ab
0 2
$ python rex.py '[z-a]' a
error: reversed character range
```

The matcher parses iteratively and executes a prioritized Thompson-style instruction graph with a worklist/visited-state guard at each input position, so ambiguous paths are merged instead of recursively explored exponentially. Lazy and greedy priorities and capture updates are preserved in the prioritized traversal. Mandatory-character and width checks prune impossible starts; these also avoid repeatedly scanning long failing suffixes.
