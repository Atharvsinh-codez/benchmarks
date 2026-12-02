"""perf: these functions return correct results but are far too slow."""


from collections import deque


def count_inversions(nums):
    """Count index pairs (i, j) with i < j and nums[i] > nums[j]."""
    src = list(nums)
    size = len(src)
    dst = src.copy()
    count = 0
    width = 1
    while width < size:
        for start in range(0, size, 2 * width):
            mid = min(start + width, size)
            end = min(mid + width, size)
            i, j, out = start, mid, start
            while i < mid and j < end:
                if src[i] > src[j]:
                    count += mid - i
                    dst[out] = src[j]
                    j += 1
                else:
                    dst[out] = src[i]
                    i += 1
                out += 1
            dst[out:end] = src[i:mid] if i < mid else src[j:end]
        src, dst = dst, src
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
    # Store only candidates that can still become a window maximum.
    candidates = deque()
    result = []
    for i, value in enumerate(nums):
        if candidates and candidates[0] <= i - k:
            candidates.popleft()
        while candidates and nums[candidates[-1]] < value:
            candidates.pop()
        candidates.append(i)
        if i >= k - 1:
            result.append(nums[candidates[0]])
    return result
