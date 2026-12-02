"""perf: these functions return correct results but are far too slow."""

from collections import deque


def count_inversions(nums):
    """Count index pairs (i, j) with i < j and nums[i] > nums[j]."""
    arr = list(nums)
    n = len(arr)
    if n < 2:
        return 0
    temp = [0] * n

    def sort(lo, hi):
        if hi - lo <= 1:
            return 0
        mid = (lo + hi) // 2
        inv = sort(lo, mid) + sort(mid, hi)
        i, j, k = lo, mid, lo
        while i < mid and j < hi:
            if arr[i] <= arr[j]:
                temp[k] = arr[i]
                i += 1
            else:
                temp[k] = arr[j]
                inv += mid - i
                j += 1
            k += 1
        while i < mid:
            temp[k] = arr[i]
            i += 1
            k += 1
        while j < hi:
            temp[k] = arr[j]
            j += 1
            k += 1
        arr[lo:hi] = temp[lo:hi]
        return inv

    return sort(0, n)


def sliding_max(nums, k):
    """Return the maximum of every window of `k` consecutive items.

    The result is [max(nums[i:i + k]) for i in range(len(nums) - k + 1)].
    A `k` below 1 raises ValueError. A `k` above len(nums) returns [].
    """
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError("k must be at least 1")
    n = len(nums)
    if k > n:
        return []
    window = deque()
    out = []
    for i in range(n):
        left = i - k + 1
        if window and window[0] < left:
            window.popleft()
        value = nums[i]
        while window and nums[window[-1]] <= value:
            window.pop()
        window.append(i)
        if left >= 0:
            out.append(nums[window[0]])
    return out
