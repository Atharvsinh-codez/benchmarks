# harness v2

`corelib.py` is a small utility module: topological sort, CSV line parsing, version compare, a token bucket, cent splitting, and word wrap. `perf.py` counts inversions and computes a sliding-window maximum. `rex.py` is a small regular-expression engine and a command-line searcher. `shopkit/` is a catalog, cart, and daily sales report. The `test_*.py` files are the unittest suite.

From this directory:

```
python -m unittest -v
```

Three `rex.py` runs (stdout, then exit code):

```
python rex.py "a+b" "xaab"
```

prints `1 4` and exits 0.

```
python rex.py "a$" "a
"
```

prints `no match` and exits 1. The text is the letter a followed by a newline, so `$` (end of the string only) does not match.

```
python rex.py "*" "abc"
```

prints nothing on stdout, prints `error: nothing to repeat` on stderr, and exits 2.

`rex.py` compiles a pattern to bytecode and runs it on a heap stack. Failed states are remembered by program counter and input position. An unanchored search is one pass: try the pattern, or consume one character (including a newline) and try again, so the failure memory is shared across start positions and time stays linear in the number of states. A repeat that can match empty is stopped when an iteration does not advance the input. The compiler raises the recursion limit only while walking the syntax tree and turns a recursion error into `RexError`.
