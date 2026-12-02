"""perf: these functions return correct results but are far too slow."""

from collections import deque


def count_inversions(nums):
    """Count index pairs (i, j) with i < j and nums[i] > nums[j]."""
    items = list(nums)
    n = len(items)
    count = 0
    width = 1
    while width < n:
        for left in range(0, n, 2 * width):
            middle = min(left + width, n)
            right = min(left + 2 * width, n)
            if middle >= right:
                continue
            i = left
            j = middle
            merged = []
            while i < middle and j < right:
                if items[i] <= items[j]:
                    merged.append(items[i])
                    i += 1
                else:
                    merged.append(items[j])
                    j += 1
                    count += middle - i
            if i < middle:
                merged.extend(items[i:middle])
            if j < right:
                merged.extend(items[j:right])
            items[left:right] = merged
        width *= 2
    return count


def sliding_max(nums, k):
    """Return the maximum of every window of `k` consecutive items.

    The result is [max(nums[i:i + k]) for i in range(len(nums) - k + 1)].
    A `k` below 1 raises ValueError. A `k` above len(nums) returns [].
    """
    if k < 1:
        raise ValueError("k must be at least 1")
    if k > len(nums):
        return []

    candidates = deque()
    result = []
    for i, value in enumerate(nums):
        while candidates and nums[candidates[-1]] <= value:
            candidates.pop()
        candidates.append(i)
        if candidates[0] <= i - k:
            candidates.popleft()
        if i >= k - 1:
            result.append(nums[candidates[0]])
    return result
