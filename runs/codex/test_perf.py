import random
import time
import unittest

from perf import count_inversions, sliding_max


def slow_inversions(nums):
    return sum(a > b for i, a in enumerate(nums) for b in nums[i + 1:])


class PerfTests(unittest.TestCase):
    def test_inversions_random(self):
        rng = random.Random(13)
        for n in range(20):
            nums = [rng.randrange(-5, 6) for _ in range(n)]
            self.assertEqual(count_inversions(nums), slow_inversions(nums))

    def test_inversions_empty(self):
        self.assertEqual(count_inversions([]), 0)

    def test_inversions_equal(self):
        self.assertEqual(count_inversions([2, 2, 2]), 0)

    def test_inversions_descending(self):
        self.assertEqual(count_inversions([4, 3, 2, 1]), 6)

    def test_inversions_input_unchanged(self):
        nums = [3, 1, 2]
        count_inversions(nums)
        self.assertEqual(nums, [3, 1, 2])

    def test_sliding_random(self):
        rng = random.Random(21)
        for n in range(1, 20):
            nums = [rng.randrange(-4, 5) for _ in range(n)]
            for k in range(1, n + 2):
                self.assertEqual(sliding_max(nums, k), [max(nums[i:i+k]) for i in range(n-k+1)])

    def test_sliding_empty(self):
        self.assertEqual(sliding_max([], 1), [])

    def test_sliding_invalid_k(self):
        with self.assertRaises(ValueError):
            sliding_max([1], 0)

    def test_sliding_duplicates(self):
        self.assertEqual(sliding_max([2, 2, -1, 2], 2), [2, 2, 2])

    def test_inversions_speed(self):
        rng = random.Random(17)
        nums = [rng.randrange(-1000000, 1000000) for _ in range(200000)]
        start = time.perf_counter()
        count_inversions(nums)
        self.assertLess(time.perf_counter() - start, 2)

    def test_sliding_speed(self):
        rng = random.Random(17)
        nums = [rng.randrange(-1000000, 1000000) for _ in range(1000000)]
        start = time.perf_counter()
        sliding_max(nums, 100000)
        self.assertLess(time.perf_counter() - start, 2)
