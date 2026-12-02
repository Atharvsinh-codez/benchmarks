"""perf: fast implementations of count_inversions and sliding_max."""

from bisect import bisect_right
from itertools import accumulate, islice, repeat


def count_inversions(nums):
    """Count index pairs (i, j) with i < j and nums[i] > nums[j]."""
    arr = list(nums)
    n = len(arr)
    if n < 2:
        return 0

    count = 0

    def sort_and_count(sub):
        nonlocal count
        m = len(sub)
        if m <= 1:
            return sub
        if m == 2:
            if sub[0] > sub[1]:
                count += 1
                return [sub[1], sub[0]]
            return sub
        mid = m >> 1
        left = sort_and_count(sub[:mid])
        right = sort_and_count(sub[mid:])
        if left[-1] <= right[0]:
            left.extend(right)
            return left
        if left[0] > right[-1]:
            count += len(left) * len(right)
            right.extend(left)
            return right
        count += len(left) * len(right) - sum(map(bisect_right, repeat(left), right))
        left.extend(right)
        left.sort()
        return left

    sort_and_count(arr)
    return count


def sliding_max(nums, k):
    """Return the maximum of every window of `k` consecutive items.

    The result is [max(nums[i:i + k]) for i in range(len(nums) - k + 1)].
    A `k` below 1 raises ValueError. A `k` above len(nums) returns [].
    """
    if k < 1:
        raise ValueError("k must be at least 1")
    n = len(nums)
    if k > n:
        return []
    if k == 1:
        return list(nums)
    if k == 2:
        return list(map(max, nums, islice(nums, 1, None)))
    if k == n:
        return [max(nums)]

    prefix = []
    suffix = []
    limit = n - k
    for start in range(0, n, k):
        block = nums[start:start + k]
        prefix.extend(accumulate(block, max))
        if start <= limit:
            rev = list(accumulate(reversed(block), max))
            rev.reverse()
            suffix.extend(rev)
    return list(map(max, suffix, islice(prefix, k - 1, None)))
