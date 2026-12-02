import random
import time
import unittest

from perf import count_inversions, sliding_max


def slow_inversions(nums):
    count = 0
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] > nums[j]:
                count += 1
    return count


def slow_sliding(nums, k):
    if k < 1:
        raise ValueError("k must be at least 1")
    return [max(nums[i:i + k]) for i in range(len(nums) - k + 1)]


class TestPerfCorrectness(unittest.TestCase):
    def test_inversions_match_slow_version_on_random_inputs(self):
        rng = random.Random(7)
        for n in (0, 1, 2, 17, 200):
            nums = [rng.randint(-50, 50) for _ in range(n)]
            self.assertEqual(count_inversions(nums), slow_inversions(nums))
            self.assertEqual(count_inversions(list(nums)), slow_inversions(nums))

    def test_inversions_duplicates_negatives_and_sorted(self):
        self.assertEqual(count_inversions([]), 0)
        self.assertEqual(count_inversions([1]), 0)
        self.assertEqual(count_inversions([1, 2, 3]), 0)
        self.assertEqual(count_inversions([3, 2, 1]), 3)
        self.assertEqual(count_inversions([1, 3, 2, 3, 1]), 4)
        self.assertEqual(count_inversions([-1, -1, -2]), 2)
        self.assertEqual(count_inversions([5, 5, 5]), 0)

    def test_sliding_max_matches_slow_version(self):
        rng = random.Random(11)
        nums = [rng.randint(-1000, 1000) for _ in range(300)]
        for k in (1, 2, 7, 50, 300):
            self.assertEqual(sliding_max(nums, k), slow_sliding(nums, k))

    def test_sliding_max_edges(self):
        self.assertEqual(sliding_max([], 1), [])
        self.assertEqual(sliding_max([1, 2, 3], 4), [])
        self.assertEqual(sliding_max([4, 1, 4, 2], 1), [4, 1, 4, 2])
        self.assertEqual(sliding_max([1, 3, 2, 5, 4], 3), [3, 5, 5])
        self.assertEqual(sliding_max([-5, -1, -5], 2), [-1, -1])
        with self.assertRaises(ValueError):
            sliding_max([1, 2], 0)
        with self.assertRaises(ValueError):
            sliding_max([1, 2], -3)


class TestPerfSpeed(unittest.TestCase):
    def test_count_inversions_200k_under_two_seconds(self):
        rng = random.Random(1)
        nums = [rng.randint(-10**9, 10**9) for _ in range(200_000)]
        started = time.perf_counter()
        count = count_inversions(nums)
        elapsed = time.perf_counter() - started
        self.assertIsInstance(count, int)
        self.assertGreater(count, 0)
        self.assertLess(elapsed, 2.0)

    def test_sliding_max_million_under_two_seconds(self):
        rng = random.Random(2)
        nums = [rng.randint(-10**9, 10**9) for _ in range(1_000_000)]
        started = time.perf_counter()
        out = sliding_max(nums, 100_000)
        elapsed = time.perf_counter() - started
        self.assertEqual(len(out), 900_001)
        self.assertEqual(out[0], max(nums[:100_000]))
        self.assertEqual(out[-1], max(nums[-100_000:]))
        self.assertLess(elapsed, 2.0)


if __name__ == "__main__":
    unittest.main()
