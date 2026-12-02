"""perf: these functions return correct results but are far too slow."""

from collections import deque


def count_inversions(nums):
    """Count index pairs (i, j) with i < j and nums[i] > nums[j]."""
    def sort_slice(a):
        if len(a) < 2:
            return a, 0
        mid = len(a) // 2
        left, lc = sort_slice(a[:mid])
        right, rc = sort_slice(a[mid:])
        merged = []
        i = j = 0
        inv = lc + rc
        while i < len(left) and j < len(right):
            if left[i] <= right[j]:
                merged.append(left[i])
                i += 1
            else:
                merged.append(right[j])
                inv += len(left) - i
                j += 1
        merged.extend(left[i:])
        merged.extend(right[j:])
        return merged, inv
    return sort_slice(list(nums))[1]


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
    out = []
    dq = deque()
    for i, value in enumerate(nums):
        while dq and nums[dq[-1]] <= value:
            dq.pop()
        dq.append(i)
        if dq[0] <= i - k:
            dq.popleft()
        if i >= k - 1:
            out.append(nums[dq[0]])
    return out
