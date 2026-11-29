"""连续空号发放的纯逻辑：在被占用区间集合中找最靠前的连续空号段。

调用方只负责把「已登记编号」和「已领未到期号段」两类占用源取成闭区间列表，
本模块不接触数据库、不逐页扫目录，只做区间归并与缺口计算。
"""

from collections.abc import Sequence

# 占用区间为 (起点, 终点) 闭区间，均为正整数
Interval = tuple[int, int]


def merge_intervals(intervals: Sequence[Interval]) -> list[Interval]:
    """把可能重叠、相邻、乱序的闭区间归并成互不相交、按起点升序的区间列表。

    相邻区间（例如 [1,3] 与 [4,5]）也合并，因为中间没有任何空号。
    """
    ordered = sorted(intervals)
    merged: list[Interval] = []
    for start, end in ordered:
        if start > end:
            raise ValueError('占用区间起点不能大于终点')
        if not merged or start > merged[-1][1] + 1:
            merged.append([start, end])  # type: ignore[arg-type]
        else:
            merged[-1][1] = max(merged[-1][1], end)  # type: ignore[index]
    return [(s, e) for s, e in merged]


def earliest_free_segment(occupied: Sequence[Interval], quantity: int,
                          lower: int, upper: int) -> int | None:
    """返回能容纳 ``quantity`` 个连号的最靠前空号段起点；空间不足返回 ``None``。

    只沿归并后的占用区间顺序计算缺口，缺口长度即可用连号个数，
    不枚举也不扫描任何单个编号或目录页。
    """
    if quantity <= 0:
        raise ValueError('领取个数必须为正整数')
    cursor = lower
    for start, end in merge_intervals(occupied):
        if end < cursor:
            continue
        if start > cursor:
            gap = start - cursor
            if gap >= quantity:
                return cursor
        cursor = max(cursor, end + 1)
        if cursor > upper:
            return None
    if upper - cursor + 1 >= quantity:
        return cursor
    return None


def overlaps(intervals: Sequence[Interval], start: int, end: int) -> bool:
    """判断闭区间 [start, end] 是否与任一占用区间相交。"""
    for occupied_start, occupied_end in merge_intervals(intervals):
        if occupied_start <= end and occupied_end >= start:
            return True
        if occupied_start > end:
            break
    return False
