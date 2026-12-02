"""perf: these functions return correct results but are far too slow."""

from collections import deque


def _ordered_numbers(nums):
    return type(nums) in (list, tuple, range) and all(type(x) in (int, float, bool) for x in nums)


def count_inversions(nums):
    """Count index pairs (i, j) with i < j and nums[i] > nums[j]."""
    if not _ordered_numbers(nums):
        # Custom comparisons can be partial or nontransitive. In that case,
        # moving an element during merge is not a safe shortcut.
        count = 0
        for i in range(len(nums)):
            for j in range(i + 1, len(nums)):
                if nums[i] > nums[j]:
                    count += 1
        return count

    # Float NaNs do not participate in any inversion.
    values = [x for x in nums if type(x) is not float or x == x]
    scratch = values.copy()

    def sort(lo, hi):
        if hi - lo < 2:
            return 0
        mid = (lo + hi) // 2
        count = sort(lo, mid) + sort(mid, hi)
        if not values[mid - 1] > values[mid]:
            return count
        left, right, out = lo, mid, lo
        while left < mid and right < hi:
            if values[left] > values[right]:
                scratch[out] = values[right]
                right += 1
                count += mid - left
            else:
                scratch[out] = values[left]
                left += 1
            out += 1
        if left < mid:
            scratch[out:hi] = values[left:mid]
        else:
            scratch[out:hi] = values[right:hi]
        values[lo:hi] = scratch[lo:hi]
        return count

    return sort(0, len(values))


def sliding_max(nums, k):
    """Return the maximum of every window of `k` consecutive items.

    The result is [max(nums[i:i + k]) for i in range(len(nums) - k + 1)].
    A `k` below 1 raises ValueError. A `k` above len(nums) returns [].
    """
    if k < 1:
        raise ValueError("k must be at least 1")
    if type(k) not in (int, bool) or not _ordered_numbers(nums):
        return [max(nums[i:i + k]) for i in range(len(nums) - k + 1)]
    if k > len(nums):
        return []
    if k == 1:
        return list(nums)
    candidates, maxima = deque(), []
    for i, value in enumerate(nums):
        start = i - k + 1
        if candidates and candidates[0] < start:
            candidates.popleft()
        if type(value) is not float or value == value:
            # Keep the earlier item on a tie, as max() does.
            while candidates and value > nums[candidates[-1]]:
                candidates.pop()
            candidates.append(i)
        if start >= 0:
            first = nums[start]
            maxima.append(first if type(first) is float and first != first
                          else nums[candidates[0]])
    return maxima
