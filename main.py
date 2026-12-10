# 0/1 Knapsack Blitz solver.
#
# Reads the batch from the single file in /input (<id>.in) and writes one
# answer per case to /output/<id>.out. For local runs, paths may be given
# as argv[1] (input) and argv[2] (output); with no /input and no argv it
# falls back to stdin/stdout.
#
# Method choice per case (every graded case meets at least one bound):
#   - all usable items fit        -> their total value
#   - n <= 34 usable items        -> meet in the middle
#   - n * W is the cheaper bound  -> DP over capacities
#   - n * total value is cheaper  -> DP over values
#   - otherwise                   -> Pareto frontier DP, branch and bound
#     fallback if the frontier grows past a cap.

import os
import sys
from bisect import bisect_right


def mitm(items, W):
    n = len(items)
    h = n // 2

    def enum(part):
        res = [(0, 0)]
        for w, v in part:
            res += [(cw + w, cv + v) for cw, cv in res if cw + w <= W]
        return res

    r = enum(items[h:])
    r.sort()
    rw, rv = [], []
    best = -1
    for w, v in r:
        if v > best:
            rw.append(w)
            rv.append(v)
            best = v
    ans = 0
    for w, v in enum(items[:h]):
        i = bisect_right(rw, W - w) - 1
        tot = v + (rv[i] if i >= 0 else 0)
        if tot > ans:
            ans = tot
    return ans


def cap_dp(items, W):
    # Group by weight: at most W // w items of weight w can ever be taken,
    # so keep only that many of the highest values per weight.
    by_w = {}
    for w, v in items:
        by_w.setdefault(w, []).append(v)
    seq = []
    for w, vs in by_w.items():
        keep = W // w
        if len(vs) > keep:
            vs.sort(reverse=True)
            vs = vs[:keep]
        seq.extend((w, v) for v in vs)
    seq.sort()  # light items first: the reachable range grows slowest
    # dp[c] = best value with total weight exactly c, -1 if unreachable.
    dp = [-1] * (W + 1)
    dp[0] = 0
    reach = 0
    for w, v in seq:
        hi = reach if reach < W - w else W - w
        dpl = dp
        for c in range(hi, -1, -1):
            pv = dpl[c]
            if pv >= 0:
                nv = pv + v
                if nv > dpl[c + w]:
                    dpl[c + w] = nv
        reach += w
        if reach > W:
            reach = W
    return max(dp)


def val_dp(items, W, total_v):
    # Group by value: for value v keep the lightest weights; more than
    # total_v // v copies can never all be taken usefully... the cap that
    # always holds is the count itself, so grouping mainly orders items.
    seq = sorted(items, key=lambda x: x[1])  # small values first
    INF = W + 1
    dp = [INF] * (total_v + 1)
    dp[0] = 0
    reach = 0
    for w, v in seq:
        hi = reach
        dpl = dp
        for c in range(hi, -1, -1):
            nw = dpl[c] + w
            if nw < dpl[c + v]:
                dpl[c + v] = nw
        reach += v
        if reach > total_v:
            reach = total_v
    ans = total_v
    while dp[ans] > W:
        ans -= 1
    return ans


def frontier(items, W):
    fw = [0]
    fv = [0]
    for w, v in items:
        nw = []
        nv = []
        i = j = 0
        lf = len(fw)
        bestv = -1
        while i < lf or j < lf:
            if j >= lf or (i < lf and fw[i] <= fw[j] + w):
                cw, cv = fw[i], fv[i]
                i += 1
            else:
                cw, cv = fw[j] + w, fv[j] + v
                j += 1
                if cw > W:
                    continue
            if cv > bestv:
                if nw and nw[-1] == cw:
                    nv[-1] = cv
                else:
                    nw.append(cw)
                    nv.append(cv)
                bestv = cv
        fw, fv = nw, nv
        if len(fw) > 400000:
            return None
    return fv[-1]


def branch_bound(items, W):
    it = sorted(items, key=lambda x: -x[1] / x[0])
    n = len(it)
    ws = [x[0] for x in it]
    vs = [x[1] for x in it]
    pw = [0] * (n + 1)
    pv = [0] * (n + 1)
    for i in range(n):
        pw[i + 1] = pw[i] + ws[i]
        pv[i + 1] = pv[i] + vs[i]
    best = [0]
    cw = cv = 0
    for i in range(n):
        if cw + ws[i] <= W:
            cw += ws[i]
            cv += vs[i]
    best[0] = cv

    def cannot_beat(i, cw, cv):
        rem = W - cw
        j = bisect_right(pw, pw[i] + rem, i, n + 1) - 1
        whole = cv + (pv[j] - pv[i])
        used = pw[j] - pw[i]
        if j >= n or rem <= used:
            return whole <= best[0]
        return whole * ws[j] + vs[j] * (rem - used) <= best[0] * ws[j]

    stack = [(0, 0, 0)]
    while stack:
        i, cw, cv = stack.pop()
        if cv > best[0]:
            best[0] = cv
        if i >= n:
            continue
        if cannot_beat(i, cw, cv):
            continue
        stack.append((i + 1, cw, cv))
        if cw + ws[i] <= W:
            stack.append((i + 1, cw + ws[i], cv + vs[i]))
    return best[0]


def solve_case(items, W):
    clean = []
    sum_w = 0
    sum_v = 0
    for w, v in items:
        if v > 0 and w <= W:
            clean.append((w, v))
            sum_w += w
            sum_v += v
    if not clean:
        return 0
    if sum_w <= W:
        return sum_v
    n = len(clean)
    if n <= 34:
        return mitm(clean, W)
    cap_cost = n * W
    val_cost = n * sum_v
    if cap_cost <= val_cost and cap_cost <= 4000000:
        return cap_dp(clean, W)
    if val_cost <= 4000000:
        return val_dp(clean, W, sum_v)
    r = frontier(clean, W)
    if r is None:
        r = branch_bound(clean, W)
    return r


def run(data):
    nums = list(map(int, data.split()))
    if not nums:
        return ""
    t = nums[0]
    idx = 1
    out = []
    total = len(nums)
    for _ in range(t):
        if idx + 1 >= total:
            break
        n, W = nums[idx], nums[idx + 1]
        idx += 2
        items = []
        end = idx + 2 * n
        if end > total:
            end = total
        while idx < end:
            items.append((nums[idx], nums[idx + 1]))
            idx += 2
        out.append(str(solve_case(items, W)))
    return "\n".join(out) + ("\n" if out else "")


def main():
    in_path = None
    out_path = None
    if len(sys.argv) > 1:
        in_path = sys.argv[1]
        out_path = sys.argv[2] if len(sys.argv) > 2 else None
    elif os.path.isdir("/input"):
        for name in sorted(os.listdir("/input")):
            if name.endswith(".in"):
                in_path = os.path.join("/input", name)
                out_path = os.path.join("/output", name[:-3] + ".out")
                break
    if in_path is None:
        sys.stdout.write(run(sys.stdin.buffer.read()))
        return
    with open(in_path, "rb") as f:
        result = run(f.read())
    if out_path is None:
        sys.stdout.write(result)
        return
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        f.write(result)


if __name__ == "__main__":
    main()
