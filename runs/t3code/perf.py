"""perf: these functions return correct results but are far too slow."""

from collections import deque


def count_inversions(nums):
    """Count index pairs (i, j) with i < j and nums[i] > nums[j]."""
    # Merge-sort based counting: O(n log n) for every input, unlike a
    # quadratic scan.  Values may be arbitrary Python numbers with duplicates.
    values = list(nums)
    length = len(values)
    if length < 2:
        return 0

    def sort_count(low, high):
        if high - low < 2:
            return 0, values[low:high]
        middle = (low + high) // 2
        left_count, left = sort_count(low, middle)
        right_count, right = sort_count(middle, high)
        total = left_count + right_count
        merged = []
        i = j = 0
        while i < len(left) and j < len(right):
            if left[i] <= right[j]:
                merged.append(left[i])
                i += 1
            else:
                merged.append(right[j])
                j += 1
                total += len(left) - i
        merged.extend(left[i:])
        merged.extend(right[j:])
        return total, merged

    return sort_count(0, length)[0]


def sliding_max(nums, k):
    """Return the maximum of every window of `k` consecutive items.

    The result is [max(nums[i:i + k]) for i in range(len(nums) - k + 1)].
    A `k` below 1 raises ValueError. A `k` above len(nums) returns [].
    """
    if k < 1:
        raise ValueError("k must be at least 1")
    values = list(nums)
    if k > len(values):
        return []

    # Monotonic deque of candidate indexes: every value is pushed and popped
    # at most once, giving O(n) total work instead of O(n*k).
    candidates = deque()
    result = []
    for index, value in enumerate(values):
        while candidates and candidates[0] <= index - k:
            candidates.popleft()
        while candidates and values[candidates[-1]] <= value:
            candidates.pop()
        candidates.append(index)
        if index >= k - 1:
            result.append(values[candidates[0]])
    return result
