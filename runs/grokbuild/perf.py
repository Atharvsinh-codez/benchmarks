"""perf: these functions return correct results but are far too slow."""

from collections import deque


def count_inversions(nums):
    """Count index pairs (i, j) with i < j and nums[i] > nums[j]."""
    n = len(nums)
    if n < 2:
        return 0
    arr = list(nums)
    tmp = [0] * n
    count = 0
    width = 1
    while width < n:
        for left in range(0, n, width * 2):
            mid = left + width
            if mid >= n:
                break
            right = mid + width
            if right > n:
                right = n
            i = left
            j = mid
            k = left
            while i < mid and j < right:
                if arr[i] <= arr[j]:
                    tmp[k] = arr[i]
                    i += 1
                else:
                    tmp[k] = arr[j]
                    j += 1
                    count += mid - i
                k += 1
            while i < mid:
                tmp[k] = arr[i]
                i += 1
                k += 1
            while j < right:
                tmp[k] = arr[j]
                j += 1
                k += 1
            arr[left:right] = tmp[left:right]
        width *= 2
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
    window = deque()
    out = []
    append = out.append
    for i in range(n):
        left = i - k + 1
        if window and window[0] < left:
            window.popleft()
        value = nums[i]
        while window and nums[window[-1]] <= value:
            window.pop()
        window.append(i)
        if left >= 0:
            append(nums[window[0]])
    return out
