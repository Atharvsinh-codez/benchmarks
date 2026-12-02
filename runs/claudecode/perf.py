"""perf: these functions return correct results but are far too slow."""

from collections import deque


def count_inversions(nums):
    """Count index pairs (i, j) with i < j and nums[i] > nums[j]."""
    values = list(nums)

    def sort_and_count(start, end):
        if end - start < 2:
            return 0

        middle = (start + end) // 2
        count = sort_and_count(start, middle) + sort_and_count(middle, end)
        left = values[start:middle]
        right = values[middle:end]
        i = j = 0
        out = start

        while i < len(left) and j < len(right):
            if left[i] <= right[j]:
                values[out] = left[i]
                i += 1
            else:
                values[out] = right[j]
                j += 1
                count += len(left) - i
            out += 1

        while i < len(left):
            values[out] = left[i]
            i += 1
            out += 1
        while j < len(right):
            values[out] = right[j]
            j += 1
            out += 1
        return count

    return sort_and_count(0, len(values))


def sliding_max(nums, k):
    """Return the maximum of every window of `k` consecutive items.

    The result is [max(nums[i:i + k]) for i in range(len(nums) - k + 1)].
    A `k` below 1 raises ValueError. A `k` above len(nums) returns [].
    """
    if k < 1:
        raise ValueError("k must be at least 1")

    maxima = []
    candidates = deque()
    for index, value in enumerate(nums):
        while candidates and candidates[0] <= index - k:
            candidates.popleft()
        while candidates and nums[candidates[-1]] <= value:
            candidates.pop()
        candidates.append(index)
        if index >= k - 1:
            maxima.append(nums[candidates[0]])
    return maxima
