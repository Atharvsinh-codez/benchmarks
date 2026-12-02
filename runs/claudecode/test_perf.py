import random
import time
import unittest

from perf import count_inversions, sliding_max


def slow_inversions(nums):
    return sum(nums[i] > nums[j] for i in range(len(nums)) for j in range(i + 1, len(nums)))


def slow_sliding_max(nums, k):
    if k < 1:
        raise ValueError
    return [max(nums[i:i + k]) for i in range(len(nums) - k + 1)]


class InversionTests(unittest.TestCase):
    def test_empty(self): self.assertEqual(count_inversions([]), 0)
    def test_one_item(self): self.assertEqual(count_inversions([4]), 0)
    def test_sorted(self): self.assertEqual(count_inversions([1, 2, 3, 4]), 0)
    def test_reverse(self): self.assertEqual(count_inversions([4, 3, 2, 1]), 6)
    def test_duplicates_not_counted(self): self.assertEqual(count_inversions([2, 2, 2]), 0)
    def test_negative_numbers(self): self.assertEqual(count_inversions([0, -1, -2]), 3)
    def test_mixed(self): self.assertEqual(count_inversions([3, 1, 2]), 2)
    def test_random_small_against_slow(self):
        rng = random.Random(11)
        for n in range(35):
            nums = [rng.randint(-5, 5) for _ in range(n)]
            self.assertEqual(count_inversions(nums), slow_inversions(nums))
    def test_random_medium_against_slow(self):
        rng = random.Random(18)
        nums = [rng.randint(-100, 100) for _ in range(200)]
        self.assertEqual(count_inversions(nums), slow_inversions(nums))
    def test_does_not_mutate(self):
        nums = [5, -1, 3, 3]; old = nums[:]; count_inversions(nums); self.assertEqual(nums, old)
    def test_large_performance(self):
        rng = random.Random(0); nums = [rng.randrange(1_000_000) for _ in range(200_000)]
        start = time.perf_counter(); result = count_inversions(nums); elapsed = time.perf_counter() - start
        self.assertGreaterEqual(result, 0); self.assertLess(elapsed, 2.0, f'{elapsed:.3f}s')


class SlidingMaxTests(unittest.TestCase):
    def test_empty_window_valid_range(self): self.assertEqual(sliding_max([], 1), [])
    def test_k_one(self): self.assertEqual(sliding_max([3, 1, 4], 1), [3, 1, 4])
    def test_k_equal_length(self): self.assertEqual(sliding_max([2, 7, 1], 3), [7])
    def test_k_above_length(self): self.assertEqual(sliding_max([1, 2], 3), [])
    def test_k_zero_invalid(self):
        with self.assertRaises(ValueError): sliding_max([1], 0)
    def test_k_negative_invalid(self):
        with self.assertRaises(ValueError): sliding_max([1], -1)
    def test_duplicates(self): self.assertEqual(sliding_max([4, 4, 1, 4], 2), [4, 4, 4])
    def test_negative(self): self.assertEqual(sliding_max([-5, -2, -7, -1], 2), [-2, -2, -1])
    def test_mixed(self): self.assertEqual(sliding_max([1, 3, -1, -3, 5, 3, 6, 7], 3), [3, 3, 5, 5, 6, 7])
    def test_random_against_slow(self):
        rng = random.Random(21)
        for n in range(30):
            nums = [rng.randint(-20, 20) for _ in range(n)]
            for k in range(1, n + 2): self.assertEqual(sliding_max(nums, k), slow_sliding_max(nums, k))
    def test_large_performance(self):
        rng = random.Random(3); nums = [rng.randrange(-1_000_000, 1_000_000) for _ in range(1_000_000)]
        start = time.perf_counter(); result = sliding_max(nums, 100_000); elapsed = time.perf_counter() - start
        self.assertEqual(len(result), 900_001); self.assertLess(elapsed, 2.0, f'{elapsed:.3f}s')


if __name__ == '__main__':
    unittest.main()
