import os
import random
import subprocess
import sys
import unittest

import perf


ROOT = os.path.dirname(os.path.abspath(__file__))


def run_python(code, timeout=10):
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def slow_count_inversions(nums):
    count = 0
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] > nums[j]:
                count += 1
    return count


def slow_sliding_max(nums, k):
    if k < 1:
        raise ValueError("k must be at least 1")
    return [max(nums[i:i + k]) for i in range(len(nums) - k + 1)]


class CountInversionsTests(unittest.TestCase):
    def test_empty_and_single(self):
        self.assertEqual(perf.count_inversions([]), 0)
        self.assertEqual(perf.count_inversions([7]), 0)

    def test_sorted_has_no_inversions(self):
        self.assertEqual(perf.count_inversions([1, 2, 3, 4, 5]), 0)

    def test_reverse_sorted_has_all_pairs(self):
        self.assertEqual(perf.count_inversions([5, 4, 3, 2, 1]), 10)

    def test_duplicates_are_not_inversions(self):
        self.assertEqual(perf.count_inversions([2, 2, 2]), 0)
        self.assertEqual(perf.count_inversions([2, 1, 1]), 2)

    def test_negative_numbers(self):
        self.assertEqual(perf.count_inversions([-1, -3, -2]), 2)

    def test_matches_slow_version_on_random_inputs(self):
        rng = random.Random(1234)
        for _ in range(80):
            nums = [rng.randrange(-5, 6) for _ in range(rng.randrange(0, 25))]
            self.assertEqual(
                perf.count_inversions(nums),
                slow_count_inversions(nums),
                msg=repr(nums),
            )

    def test_does_not_change_input(self):
        nums = [3, 1, 2]
        perf.count_inversions(nums)
        self.assertEqual(nums, [3, 1, 2])

    def test_speed_limit(self):
        result = run_python(
            "import random, time, perf\n"
            "rng = random.Random(4)\n"
            "nums = [rng.randrange(-100000, 100000) for _ in range(200000)]\n"
            "start = time.perf_counter()\n"
            "value = perf.count_inversions(nums)\n"
            "print(time.perf_counter() - start)\n"
            "print(value >= 0)\n",
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        elapsed = float(result.stdout.splitlines()[0])
        self.assertLess(elapsed, 2.0)
        self.assertEqual(result.stdout.splitlines()[1], "True")


class SlidingMaxTests(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(perf.sliding_max([1, 3, -1, -3, 5, 3, 6, 7], 3),
                         [3, 3, 5, 5, 6, 7])

    def test_empty(self):
        self.assertEqual(perf.sliding_max([], 1), [])
        self.assertEqual(perf.sliding_max([], 5), [])

    def test_k_equals_length(self):
        self.assertEqual(perf.sliding_max([4, 1, 9, 2], 4), [9])

    def test_k_one(self):
        self.assertEqual(perf.sliding_max([4, -1, 9], 1), [4, -1, 9])

    def test_k_above_length(self):
        self.assertEqual(perf.sliding_max([1, 2, 3], 4), [])

    def test_k_below_one(self):
        for k in (0, -1):
            with self.assertRaises(ValueError):
                perf.sliding_max([1, 2, 3], k)

    def test_duplicates_and_negatives(self):
        nums = [-2, -2, -5, -1, -1, -7]
        self.assertEqual(
            perf.sliding_max(nums, 2),
            slow_sliding_max(nums, 2),
        )

    def test_matches_slow_version_on_random_inputs(self):
        rng = random.Random(99)
        for _ in range(80):
            nums = [rng.randrange(-10, 11) for _ in range(rng.randrange(0, 30))]
            k = rng.randrange(1, 12)
            expected = slow_sliding_max(nums, k)
            self.assertEqual(
                perf.sliding_max(nums, k), expected, msg=(nums, k)
            )

    def test_speed_limit(self):
        result = run_python(
            "import random, time, perf\n"
            "rng = random.Random(5)\n"
            "nums = [rng.randrange(-1000000000, 1000000000) for _ in range(1000000)]\n"
            "start = time.perf_counter()\n"
            "value = perf.sliding_max(nums, 100000)\n"
            "print(time.perf_counter() - start)\n"
            "print(len(value))\n"
            "print(value[0] == max(nums[:100000]))\n"
            "print(value[-1] == max(nums[-100000:]))\n",
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        elapsed = float(lines[0])
        self.assertLess(elapsed, 2.0)
        self.assertEqual(lines[1], str(1000000 - 100000 + 1))
        self.assertEqual(lines[2], "True")
        self.assertEqual(lines[3], "True")


if __name__ == "__main__":
    unittest.main()
