"""Correctness and speed tests for perf.py."""

import random
import time
import unittest

from perf import count_inversions, sliding_max


def slow_inversions(nums):
    values = list(nums)
    count = 0
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            if values[i] > values[j]:
                count += 1
    return count


def slow_sliding_max(nums, k):
    if k < 1:
        raise ValueError("k must be at least 1")
    values = list(nums)
    if k > len(values):
        return []
    return [max(values[i:i + k]) for i in range(len(values) - k + 1)]


class TestCountInversions(unittest.TestCase):
    def test_empty_and_single(self):
        self.assertEqual(count_inversions([]), 0)
        self.assertEqual(count_inversions([5]), 0)

    def test_duplicates_and_negatives(self):
        self.assertEqual(count_inversions([1, 1, 1]), 0)
        self.assertEqual(count_inversions([3, -1, 3, -2]), slow_inversions([3, -1, 3, -2]))

    def test_reversed_range(self):
        nums = list(range(50, -1, -1))
        self.assertEqual(count_inversions(nums), slow_inversions(nums))

    def test_matches_slow_version_on_random_inputs(self):
        rng = random.Random(0)
        for _ in range(20):
            nums = [rng.randint(-100, 100) for _ in range(40)]
            self.assertEqual(count_inversions(nums), slow_inversions(nums))

    def test_does_not_require_the_input_to_stay_sorted(self):
        nums = [4, 1, 3]
        count_inversions(nums)
        self.assertEqual(nums, [4, 1, 3])

    def test_speed_200k(self):
        rng = random.Random(1)
        nums = [rng.randint(-10**9, 10**9) for _ in range(200_000)]
        start = time.perf_counter()
        count = count_inversions(nums)
        elapsed = time.perf_counter() - start
        self.assertIsInstance(count, int)
        self.assertGreaterEqual(count, 0)
        self.assertLess(elapsed, 2.0)


class TestSlidingMax(unittest.TestCase):
    def test_example_windows(self):
        self.assertEqual(sliding_max([1, 3, 2, 5, 4], 3), [3, 5, 5])

    def test_k_below_one(self):
        with self.assertRaises(ValueError):
            sliding_max([1, 2], 0)

    def test_k_above_length(self):
        self.assertEqual(sliding_max([1, 2], 3), [])

    def test_duplicates_and_negatives(self):
        nums = [-2, -2, -1, -3]
        self.assertEqual(sliding_max(nums, 2), slow_sliding_max(nums, 2))

    def test_matches_slow_version_on_random_inputs(self):
        rng = random.Random(2)
        for k in (1, 3, 7):
            nums = [rng.randint(-50, 50) for _ in range(30)]
            self.assertEqual(sliding_max(nums, k), slow_sliding_max(nums, k))

    def test_speed_one_million(self):
        rng = random.Random(3)
        nums = [rng.randint(-10**9, 10**9) for _ in range(1_000_000)]
        start = time.perf_counter()
        result = sliding_max(nums, 100_000)
        elapsed = time.perf_counter() - start
        self.assertEqual(len(result), 900_001)
        self.assertEqual(result[0], max(nums[:100_000]))
        self.assertEqual(result[-1], max(nums[-100_000:]))
        self.assertLess(elapsed, 2.0)


if __name__ == "__main__":
    unittest.main()
