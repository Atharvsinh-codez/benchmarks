"""Unit tests for perf.py."""

import random
import time
import unittest

import perf
from perf import count_inversions, sliding_max


def _slow_count_inversions(nums):
    count = 0
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] > nums[j]:
                count += 1
    return count


def _slow_sliding_max(nums, k):
    if k < 1:
        raise ValueError("k must be at least 1")
    return [max(nums[i : i + k]) for i in range(len(nums) - k + 1)]


class TestCountInversions(unittest.TestCase):
    def test_empty_and_single(self):
        self.assertEqual(count_inversions([]), 0)
        self.assertEqual(count_inversions([42]), 0)

    def test_sorted_and_reversed(self):
        self.assertEqual(count_inversions([1, 2, 3, 4, 5]), 0)
        self.assertEqual(count_inversions([5, 4, 3, 2, 1]), 10)

    def test_duplicates_and_negatives(self):
        self.assertEqual(count_inversions([3, 3, 3, 3]), 0)
        self.assertEqual(count_inversions([-1, -5, 0, -5, 2, -10]), _slow_count_inversions([-1, -5, 0, -5, 2, -10]))

    def test_does_not_mutate_input(self):
        nums = [3, 1, 4, 1, 5, 9, 2]
        copy = list(nums)
        count_inversions(nums)
        self.assertEqual(nums, copy)

    def test_matches_slow_on_random_inputs(self):
        rng = random.Random(2026)
        for trial in range(25):
            n = rng.randint(0, 120)
            lo = -20 if trial % 2 == 0 else -1000
            hi = 20 if trial % 2 == 0 else 1000
            nums = [rng.randint(lo, hi) for _ in range(n)]
            self.assertEqual(count_inversions(nums), _slow_count_inversions(nums))

    def test_speed_200k_under_2_seconds(self):
        rng = random.Random(42)
        nums = [rng.randint(-10**9, 10**9) for _ in range(200_000)]
        t0 = time.perf_counter()
        result = count_inversions(nums)
        elapsed = time.perf_counter() - t0
        self.assertIsInstance(result, int)
        self.assertGreater(result, 0)
        self.assertLess(elapsed, 2.0, f"count_inversions took {elapsed:.3f}s (limit 2.0s)")


class TestSlidingMax(unittest.TestCase):
    def test_invalid_k_raises_value_error(self):
        with self.assertRaises(ValueError):
            sliding_max([1, 2, 3], 0)
        with self.assertRaises(ValueError):
            sliding_max([1, 2, 3], -3)
        with self.assertRaises(ValueError):
            sliding_max([], 0)

    def test_empty_and_k_greater_than_len(self):
        self.assertEqual(sliding_max([], 1), [])
        self.assertEqual(sliding_max([1, 2], 3), [])

    def test_k_equals_1_2_and_len(self):
        nums = [3, -1, 5, 5, 2]
        self.assertEqual(sliding_max(nums, 1), nums)
        self.assertIsNot(sliding_max(nums, 1), nums)
        self.assertEqual(sliding_max(nums, 2), [3, 5, 5, 5])
        self.assertEqual(sliding_max(nums, len(nums)), [5])

    def test_negatives_and_duplicates(self):
        nums = [-10, -3, -3, -20, -1, -5]
        for k in range(1, len(nums) + 2):
            self.assertEqual(sliding_max(nums, k), _slow_sliding_max(nums, k))

    def test_does_not_mutate_input(self):
        nums = [4, 2, 7, 1, 9, 3]
        copy = list(nums)
        sliding_max(nums, 3)
        self.assertEqual(nums, copy)

    def test_matches_slow_on_random_inputs(self):
        rng = random.Random(2027)
        for trial in range(30):
            n = rng.randint(0, 150)
            nums = [rng.randint(-50, 50) for _ in range(n)]
            k = rng.randint(1, max(1, n + 5))
            self.assertEqual(sliding_max(nums, k), _slow_sliding_max(nums, k))

    def test_speed_1m_k100k_under_2_seconds(self):
        rng = random.Random(99)
        nums = [rng.randint(-10**9, 10**9) for _ in range(1_000_000)]
        t0 = time.perf_counter()
        result = sliding_max(nums, 100_000)
        elapsed = time.perf_counter() - t0
        self.assertEqual(len(result), 900_001)
        self.assertEqual(result[0], max(nums[:100_000]))
        self.assertEqual(result[-1], max(nums[-100_000:]))
        self.assertLess(elapsed, 2.0, f"sliding_max took {elapsed:.3f}s (limit 2.0s)")


if __name__ == "__main__":
    unittest.main()
