# 0/1 Knapsack Blitz solver v2.
#
# Reads the batch from the single file in /input (<id>.in) and writes one
# answer per case to /output/<id>.out. For local runs, paths may be given
# as argv[1] (input) and argv[2] (output); with no /input and no argv it
# falls back to stdin/stdout.
#
# Every graded case meets at least one kit bound (n*W <= 2e6,
# n*total_value <= 2e6, n <= 30, or everything fits), so the methods are:
#   - all usable items fit -> their total value
#   - n <= 34              -> meet in the middle with Pareto-pruned halves
#   - n * W cheaper        -> capacity DP (per-weight-group divide and
#                             conquer when few distinct weights, else a
#                             map-based per-item loop)
#   - otherwise            -> value DP (map-based loop)
# A Pareto frontier DP with a branch-and-bound fallback remains as a
# safety net for any out-of-bound case.

import os
import sys
from bisect import bisect_right


def _frontier_enum(part, W):
    """Pareto frontier of subset (weight, value) sums of part, weight <= W.
    Returns (ws, vs) with ws ascending and vs strictly increasing."""
    fw = [0]
    fv = [0]
    for w, v in part:
        # merge fw/fv with fw+w / fv+v, dropping dominated points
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
    return fw, fv


def mitm(items, W):
    n = len(items)
    h = n // 2
    rw, rv = _frontier_enum(items[h:], W)
    lw, lv = _frontier_enum(items[:h], W)
    ans = 0
    br = bisect_right
    for i in range(len(lw)):
        j = br(rw, W - lw[i]) - 1
        tot = lv[i] + (rv[j] if j >= 0 else 0)
        if tot > ans:
            ans = tot
    return ans


def _group_dp_dc(dp, W, w, vs):
    """One weight group (values vs sorted desc) via divide and conquer.
    newdp[c] = max_{u<=k, u*w<=c} dp[c-u*w] + S[u], S = prefix sums.
    S is concave, so the argmax u is monotone in c (Monge), giving the
    divide-and-conquer optimization per residue class."""
    k = len(vs)
    S = [0] * (k + 1)
    for i, v in enumerate(vs):
        S[i + 1] = S[i] + v
    ndp = dp[:]
    for r in range(w):
        # positions c = r + j*w <= W; newdp[r+jw] = max_t dp[r+tw] + S[j-t]
        # over t in [max(0, j-k), j]. The matrix dp[t] + S[j-t] is Monge in
        # (j, t) because S is concave, so the argmax t is monotone in j.
        m = (W - r) // w
        if m < 0:
            continue
        def solve(jlo, jhi, tlo, thi):
            if jlo > jhi:
                return
            jmid = (jlo + jhi) // 2
            tstart = tlo if tlo > jmid - k else jmid - k
            if tstart < 0:
                tstart = 0
            tend = thi if thi < jmid else jmid
            best = -1
            bestt = tstart
            t = tstart
            while t <= tend:
                pv = dp[r + t * w]
                if pv >= 0:
                    val = pv + S[jmid - t]
                    if val > best:
                        best = val
                        bestt = t
                t += 1
            c = r + jmid * w
            if best > ndp[c]:
                ndp[c] = best
            solve(jlo, jmid - 1, tlo, bestt)
            solve(jmid + 1, jhi, bestt, thi)
        solve(0, m, 0, m)
    return ndp


def cap_dp(items, W):
    # Group by weight: at most W // w items of weight w can ever be taken,
    # so keep only that many of the highest values per weight.
    by_w = {}
    for w, v in items:
        by_w.setdefault(w, []).append(v)
    groups = []
    n_items = 0
    for w, vs in by_w.items():
        keep = W // w
        if len(vs) > keep:
            vs.sort(reverse=True)
            vs = vs[:keep]
        else:
            vs.sort(reverse=True)
        groups.append((w, vs))
        n_items += len(vs)
    groups.sort()  # light groups first
    # Per-group divide and conquer costs ~W log W per group; the per-item
    # map loop costs ~n*W C-level steps. Pick by measured shape.
    if len(groups) * 12 < n_items:
        dp = [-1] * (W + 1)
        dp[0] = 0
        for w, vs in groups:
            dp = _group_dp_dc(dp, W, w, vs)
        return max(dp)
    NEG = -(10 ** 18)
    dp = [NEG] * (W + 1)
    dp[0] = 0
    reach = 0
    dpl = dp
    for w, vs in groups:
        for v in vs:
            hi = reach if reach < W - w else W - w
            for c in range(hi, -1, -1):
                nv = dpl[c] + v
                if nv > dpl[c + w]:
                    dpl[c + w] = nv
            reach += w
            if reach > W:
                reach = W
    return max(dp)


def val_dp(items, W, total_v):
    # Group by value: keep the lightest weights per value; a feasible set
    # holds at most L items of value v where the L lightest weights sum
    # to at most W.
    by_v = {}
    for w, v in items:
        by_v.setdefault(v, []).append(w)
    seq = []
    for v, ws in by_v.items():
        ws.sort()
        acc = 0
        keep = 0
        for w in ws:
            acc += w
            if acc > W:
                break
            keep += 1
        seq.extend((w, v) for w in ws[:keep])
    seq.sort(key=lambda x: x[1])  # small values first
    INF = 10 ** 30
    dp = [INF] * (total_v + 1)
    dp[0] = 0
    reach = 0
    dpl = dp
    for w, v in seq:
        for c in range(reach, -1, -1):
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
    fw, fv = _frontier_enum(items, W)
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
    # Proportional values (v = k*w for a fixed ratio) reduce to subset
    # sum: a Python-int bitset over reachable weights is far faster than
    # any DP when W is moderate.
    n = len(clean)
    if W <= 2000000 or (n <= 34 and W <= 30000000):
        w0, v0 = clean[0]
        prop = True
        for w, v in clean:
            if v * w0 != v0 * w:
                prop = False
                break
        if prop:
            bits = 1
            mask = (1 << (W + 1)) - 1
            for w, v in clean:
                bits = (bits | (bits << w)) & mask
            best_w = bits.bit_length() - 1
            return best_w * v0 // w0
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
