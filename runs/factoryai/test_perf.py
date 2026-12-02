import random
import subprocess
import sys
import unittest
from pathlib import Path

from perf import count_inversions, sliding_max


def slow_inversions(nums):
    return sum(a > b for i, a in enumerate(nums) for b in nums[i + 1:])


def slow_sliding(nums, k):
    return [max(nums[i:i + k]) for i in range(len(nums) - k + 1)]


class PerfTests(unittest.TestCase):
    def measure(self, setup, call, check):
        result = subprocess.run(
            [sys.executable, "-c", "\n".join((
                "import random,time\nfrom perf import count_inversions, sliding_max",
                setup, "start = time.perf_counter()", "result = " + call,
                "print(time.perf_counter() - start)", check,
            ))],
            cwd=Path(__file__).resolve().parent, capture_output=True, text=True, timeout=7,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(float(result.stdout), 2)

    def test_inversions_against_brute_force(self):
        rng = random.Random(101)
        for _ in range(250):
            nums = rng.choices(range(-8, 9), k=rng.randrange(65))
            with self.subTest(nums=nums):
                self.assertEqual(count_inversions(nums), slow_inversions(nums))

    def test_empty_and_equal_values(self):
        for nums in ([], [5], [3] * 10, list(range(-10, 10))):
            with self.subTest(nums=nums):
                self.assertEqual(count_inversions(nums), 0)

    def test_inverse_order_and_nonmutation(self):
        nums = list(range(99, -1, -1))
        self.assertEqual(count_inversions(nums), 4950)
        self.assertEqual(nums, list(range(99, -1, -1)))

    def test_inversions_with_float_nan(self):
        nums = [5.0, float("nan"), -3.0, 2.0, 2.0, 1.0]
        self.assertEqual(count_inversions(nums), slow_inversions(nums))

    def test_inversions_with_partial_order(self):
        nums = [{1, 2}, {3}, {1}]
        self.assertEqual(count_inversions(nums), slow_inversions(nums))

    def test_sliding_against_brute_force(self):
        rng = random.Random(102)
        for _ in range(250):
            nums = rng.choices(range(-8, 9), k=rng.randrange(80))
            k = rng.randint(1, len(nums) + 5)
            with self.subTest(nums=nums, k=k):
                self.assertEqual(sliding_max(nums, k), slow_sliding(nums, k))

    def test_sliding_oversized_window(self):
        self.assertEqual(sliding_max([], 1), [])
        self.assertEqual(sliding_max([1, 2], 3), [])

    def test_sliding_invalid_window(self):
        for k in (0, -1, -5):
            with self.subTest(k=k), self.assertRaises(ValueError):
                sliding_max([], k)

    def test_sliding_duplicate_maximum_expires(self):
        self.assertEqual(sliding_max([8, 8, 1, 2, 3], 3), [8, 8, 3])

    def test_sliding_prefers_earliest_equal_object(self):
        nums = [[2], [2], [2]]
        self.assertIs(sliding_max(nums, 2)[0], nums[0])
        self.assertIs(sliding_max(nums, 2)[1], nums[1])

    def test_sliding_float_nan_preserves_builtin_max(self):
        nan = float("nan")
        nums = [1.0, nan, 3.0, -4.0, nan, 2.0]
        self.assertEqual(sliding_max(nums, 3), slow_sliding(nums, 3))

    def test_sliding_with_partial_order(self):
        nums = [{1}, {3}, {1, 2}, {2, 3}]
        self.assertEqual(sliding_max(nums, 3), slow_sliding(nums, 3))

    def test_sliding_one_and_whole_window(self):
        nums = [-5, -3, -8]
        result = sliding_max(nums, 1)
        self.assertEqual(result, nums)
        self.assertIsNot(result, nums)
        self.assertEqual(sliding_max(nums, 3), [-3])

    def test_inversion_speed_limit(self):
        self.measure(
            "rng = random.Random(103)\nnums = [rng.randrange(-1000000, 1000001) for _ in range(200000)]",
            "count_inversions(nums)",
            "assert 0 < result < len(nums) * (len(nums) - 1) // 2",
        )

    def test_sliding_speed_limit(self):
        self.measure(
            "rng = random.Random(104)\nnums = [rng.randrange(-1000000, 1000001) for _ in range(1000000)]",
            "sliding_max(nums, 100000)",
            "assert len(result) == 900001\n"
            "for i in (0, 99999, 123456, 345678, 900000):\n"
            "    assert result[i] == max(nums[i:i + 100000])",
        )
