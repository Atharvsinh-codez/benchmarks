"""Speed and correctness tests for perf.py."""

import random
import threading
import time
import unittest

from perf import count_inversions, sliding_max


def _slow_inversions(nums):
    count = 0
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] > nums[j]:
                count += 1
    return count


def _slow_sliding(nums, k):
    if k < 1:
        raise ValueError("k must be at least 1")
    return [max(nums[i : i + k]) for i in range(len(nums) - k + 1)]


def _within(fn, seconds):
    err = []
    out = []

    def run():
        try:
            out.append(fn())
        except BaseException as exc:  # noqa: BLE001
            err.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise AssertionError("timed out")
    if err:
        raise err[0]
    return out[0]


class TestCountInversions(unittest.TestCase):
    def test_empty_and_single(self):
        self.assertEqual(count_inversions([]), 0)
        self.assertEqual(count_inversions([5]), 0)

    def test_duplicates_are_not_inversions(self):
        self.assertEqual(count_inversions([1, 1, 1]), 0)
        self.assertEqual(count_inversions([2, 2, 1, 2]), 2)

    def test_negatives(self):
        self.assertEqual(count_inversions([-1, -3, -2]), 2)
        self.assertEqual(count_inversions([0, -1, 1]), 1)

    def test_sorted_and_reversed(self):
        self.assertEqual(count_inversions([1, 2, 3, 4]), 0)
        nums = [4, 3, 2, 1]
        self.assertEqual(count_inversions(nums), 6)
        self.assertEqual(nums, [4, 3, 2, 1])

    def test_matches_slow_on_random(self):
        rng = random.Random(7)
        for n in (0, 1, 2, 17, 80, 200):
            nums = [rng.randint(-50, 50) for _ in range(n)]
            self.assertEqual(count_inversions(nums), _slow_inversions(nums))
            self.assertEqual(count_inversions(list(nums)), _slow_inversions(nums))

    def test_matches_slow_with_duplicates_and_negatives(self):
        rng = random.Random(11)
        nums = [rng.choice([-2, -1, 0, 0, 1, 5, 5]) for _ in range(150)]
        self.assertEqual(count_inversions(nums), _slow_inversions(nums))

    def test_speed_200k(self):
        rng = random.Random(0)
        nums = [rng.randrange(-(10**9), 10**9) for _ in range(200_000)]

        def run():
            return count_inversions(nums)

        started = time.perf_counter()
        _within(run, 2.5)
        self.assertLess(time.perf_counter() - started, 2.0)


class TestSlidingMax(unittest.TestCase):
    def test_example_windows(self):
        self.assertEqual(sliding_max([1, 3, 2, 5, 4], 3), [3, 5, 5])

    def test_k_one_and_full(self):
        self.assertEqual(sliding_max([4, 1, 3], 1), [4, 1, 3])
        self.assertEqual(sliding_max([4, 1, 3], 3), [4])

    def test_k_too_big_and_invalid(self):
        self.assertEqual(sliding_max([1, 2], 3), [])
        self.assertEqual(sliding_max([], 5), [])
        with self.assertRaises(ValueError):
            sliding_max([1, 2, 3], 0)
        with self.assertRaises(ValueError):
            sliding_max([1], -1)

    def test_duplicates_and_negatives(self):
        self.assertEqual(sliding_max([5, 5, 5, 4], 2), [5, 5, 5])
        self.assertEqual(sliding_max([-2, -5, -1, -4], 2), [-2, -1, -1])

    def test_does_not_modify_input(self):
        nums = [3, 1, 2]
        sliding_max(nums, 2)
        self.assertEqual(nums, [3, 1, 2])

    def test_matches_slow_on_random(self):
        rng = random.Random(3)
        for n, k in ((0, 1), (1, 1), (10, 1), (10, 10), (40, 7), (25, 30)):
            nums = [rng.randint(-20, 20) for _ in range(n)]
            self.assertEqual(sliding_max(nums, k), _slow_sliding(nums, k))

    def test_speed_one_million(self):
        rng = random.Random(1)
        nums = [rng.randrange(-(10**9), 10**9) for _ in range(1_000_000)]

        def run():
            return sliding_max(nums, 100_000)

        started = time.perf_counter()
        result = _within(run, 2.5)
        self.assertLess(time.perf_counter() - started, 2.0)
        self.assertEqual(len(result), 900_001)
        self.assertEqual(result[0], max(nums[:100_000]))
        self.assertEqual(result[-1], max(nums[-100_000:]))


if __name__ == "__main__":
    unittest.main()
