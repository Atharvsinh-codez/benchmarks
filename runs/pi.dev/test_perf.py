import random
import subprocess
import sys
import unittest

from perf import count_inversions, sliding_max


class PerfTests(unittest.TestCase):
    def test_inversions_random(self):
        rng = random.Random(821)
        for n in range(70):
            vals = [rng.randint(-8, 8) for _ in range(n)]
            expected = sum(x > y for i, x in enumerate(vals) for y in vals[i + 1:])
            with self.subTest(n=n):
                self.assertEqual(count_inversions(vals), expected)

    def test_windows_random(self):
        rng = random.Random(796)
        for n in range(45):
            vals = [rng.randint(-20, 5) for _ in range(n)]
            for k in range(1, n + 2):
                with self.subTest(n=n, k=k):
                    self.assertEqual(sliding_max(vals, k), [max(vals[i:i+k]) for i in range(n-k+1)])

    def test_inversions_no_mutation(self):
        vals = [4, 3, 2, 1, 0]
        self.assertEqual(count_inversions(vals), 10)
        self.assertEqual(vals, [4, 3, 2, 1, 0])

    def test_inversions_strict(self):
        self.assertEqual(count_inversions([2, 2, -1, -1]), 4)
        self.assertEqual(count_inversions([3, 3, 3]), 0)

    def test_windows_no_mutation(self):
        vals = [-1, 3, 3, -4, -5]
        self.assertEqual(sliding_max(vals, 2), [3, 3, 3, -4])
        self.assertEqual(vals, [-1, 3, 3, -4, -5])

    def test_window_expiry(self):
        self.assertEqual(sliding_max([10, 7, 1, 7, 0], 2), [10, 7, 7, 7])

    def test_invalid_window(self):
        for k in [0, -2]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                sliding_max([3], k)

    def test_inversions_speed(self):
        subprocess.run([sys.executable, '-c', '''
from perf import count_inversions
from random import Random
from time import perf_counter
r = Random(42)
a = [r.randrange(-1000000, 1000000) for _ in range(200000)]
t = perf_counter()
result = count_inversions(a)
assert perf_counter() - t < 2
assert result >= 0
'''], check=True, timeout=5)

    def test_windows_speed(self):
        subprocess.run([sys.executable, '-c', '''
from perf import sliding_max
from random import Random
from time import perf_counter
r = Random(42)
a = [r.randrange(-1000000, 1000000) for _ in range(1000000)]
t = perf_counter()
result = sliding_max(a, 100000)
assert perf_counter() - t < 2
assert len(result) == 900001 and result[0] == max(a[:100000])
'''], check=True, timeout=5)
