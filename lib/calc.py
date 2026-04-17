SNT_655 = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53}

SNT_645 = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43}

XX_655 = {11, 22, 33, 44, 55}


def calc_decade_counts(nums: list[int]) -> str:
    """
    Đếm số lượng số theo hàng chục (0x,1x,2x,3x,4x,5x).
    Ví dụ: [8,16,22,35,39,47] → '1-1-1-2-1-0'
    Số 1–9  → hàng 0x
    Số 10–19 → hàng 1x ... Số 50–55 → hàng 5x
    """
    counts = [0] * 6
    for n in nums:
        decade = (n - 1) // 10  # 1-9→0, 10-19→1, ... 50-55→5
        decade = min(decade, 5)
        counts[decade] += 1
    return "-".join(str(c) for c in counts)


def calc_dd(nums: list[int]) -> str:
    """
    Ghép Chẵn/Lẻ của số nhỏ nhất (N1) và lớn nhất (N6).
    C = Chẵn, L = Lẻ.
    Ví dụ: 8→C, 47→L → 'CL'
    """
    if not nums:
        return ""
    n1 = min(nums)
    n6 = max(nums)
    c1 = "C" if n1 % 2 == 0 else "L"
    c6 = "C" if n6 % 2 == 0 else "L"
    return f"{c1}{c6}"


def calc_sc(nums: list[int]) -> int:
    """Đếm số chẵn trong N1-N6."""
    return sum(1 for n in nums if n % 2 == 0)


def calc_cam(nums: list[int]) -> str:
    """
    Hàng chục không xuất hiện trong dãy số.
    Ví dụ: nếu không có số nào thuộc hàng 5x → trả '5'
    """
    present = set()
    for n in nums:
        present.add((n - 1) // 10)
    missing = [str(d) for d in range(6) if d not in present]
    return ",".join(missing) if missing else ""


def calc_snt(nums: list[int]) -> str:
    """Liệt kê các số nguyên tố trong dãy."""
    primes = [n for n in nums if n in SNT_655]
    return "-".join(str(p) for p in sorted(primes)) if primes else ""


def calc_snt_cnt(nums: list[int]) -> int:
    """Đếm số nguyên tố trong dãy."""
    return sum(1 for n in nums if n in SNT_655)


def calc_xx(nums: list[int]) -> str:
    """
    Hiển thị nếu có các số dạng 11,22,33,44,55 (số đôi).
    """
    XX = [n for n in nums if n in XX_655]
    return "-".join(str(d) for d in sorted(XX)) if XX else ""


def calc_ke(nums: list[int]):
    v_ke = 0

    for i in range(len(nums) - 1):
        if nums[i + 1] - nums[i] == 1:
            v_ke += 1

    return v_ke


def calc_t1_g0_p1(cur_nums: list[int], prev_nums: list[int]) -> tuple[int, int, int]:
    """
    So sánh dãy hiện tại với dãy kỳ trước (tuyệt đối trong DB).
    T1: số nào trong cur có (số đó - 1) trong prev → lệch trái +1
    G0: số nào trùng nhau giữa cur và prev
    P1: số nào trong cur có (số đó + 1) trong prev → lệch phải -1
    """
    if not prev_nums:
        return 0, 0, 0
    prev_set = set(prev_nums)
    t1 = sum(1 for n in cur_nums if (n - 1) in prev_set)
    g0 = sum(1 for n in cur_nums if n in prev_set)
    p1 = sum(1 for n in cur_nums if (n + 1) in prev_set)
    return t1, g0, p1


def calc_mod(nums: list[int]) -> str:
    """
    Hiển thị nếu có các số dạng 11,22,33,44,55 (số đôi).
    """
    XX = [n for n in nums if n in XX_655]
    return "-".join(str(d) for d in sorted(XX)) if XX else ""


def calc_sum(nums: list[int]) -> int:
    """Tổng N1-N6."""
    return sum(nums)


a = [2, 13, 15, 16, 26, 27]


# print(calc_snt(a))

print(calc_ke(a))
