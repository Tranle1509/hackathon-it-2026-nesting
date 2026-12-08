"""Team NOTE engine: bottom-left placement of pieces on 1 mm bands, with or without hole filling.

Geometry processing, rotation and translation come from nest/blf.py: every orientation of a piece is inflated by just
over half the cutting gap and cut into 1 mm horizontal bands, each with its leftmost and rightmost x. Two inflated
pieces that never share x within a band are at least the gap apart, so collision detection is per band.

The fabric is a strip: x runs along the length, y across the width. Each row keeps its occupied x-intervals, so a
piece may drop into a hole between earlier pieces (Bottom-Left-Fill). With fill=False only the rightmost x of a row
counts (a frontier), which is plain Bottom-Left: holes behind the frontier are lost.

Candidate positions: for every orientation and every integer offset Y across the width, the smallest X at which the
piece is free. They are cached per orientation and only rechecked where a new piece landed (obstacles only grow, so
an old smallest X is a lower bound and a position the new piece does not touch stays the smallest). A scoring rule
picks one candidate:
  mode 0  bottom-left     smallest X, then smallest Y
  mode 1  best-fit        X + width + beta * (mean gap left behind the piece), so tight spots win
  mode 2  right edge      smallest X + width
  learned                 an XGBoost model ranks a short list of candidates (decode_learned, see note/ml.py)
"""
import math

import numpy as np
from numba import njit

from nest import blf

PAD = 4                   # spare rows below and above the fabric
K = 128                   # occupied intervals kept per row; more are merged (conservative)
TOL = 1e-9                # mm of overlap ignored between inflated pieces (the real gap is 1.012 mm)
YSTEP = 2                 # mm between candidate offsets across the width (the top offset is always tried)
REPLAY = 12               # recheck only the touched offsets if at most this many pieces landed since the last look
ANGLES = [k * math.pi / 2 for k in range(4)]
N_FEAT = 29
MAX_CAND = 64


class Tables:
    """Per-instance orientation tables in flat arrays for numba."""

    def __init__(self, inst, angles=ANGLES):
        self.inst = inst
        self.orients = []
        tstart, tcount = [], []
        for ti, pt in enumerate(inst.pieces):
            tstart.append(len(self.orients))
            for a in ([0.0] if pt.is_circle else angles):
                self.orients.append(blf.build_orientation(ti, pt, a))
            tcount.append(len(self.orients) - tstart[-1])
        os_ = self.orients
        self.tstart = np.array(tstart, dtype=np.int64)
        self.tcount = np.array(tcount, dtype=np.int64)
        self.nb = np.array([len(o.left) for o in os_], dtype=np.int64)
        self.off = np.concatenate([[0], np.cumsum(self.nb)[:-1]]).astype(np.int64)
        self.lf = np.concatenate([o.left for o in os_]).astype(np.float64)
        self.rf = np.concatenate([o.right for o in os_]).astype(np.float64)
        self.band0 = np.array([o.band0 for o in os_], dtype=np.int64)
        self.width = np.array([o.width for o in os_], dtype=np.float64)
        self.height = np.array([o.height for o in os_], dtype=np.float64)
        self.area = np.array([inst.pieces[o.type_index].area for o in os_], dtype=np.float64)
        self.H = int(math.floor(inst.W))
        self.nY = np.array([int(math.floor(inst.W - o.height)) + 1 if o.height <= inst.W else 0 for o in os_],
                           dtype=np.int64)
        self.W = float(inst.W)
        self.max_area = float(max(p.area for p in inst.pieces))

    def args(self):
        return (self.tstart, self.tcount, self.nb, self.off, self.lf, self.rf, self.band0, self.width,
                self.height, self.area, self.nY, self.H, self.W, self.max_area)

    def new_state(self):
        R = self.H + 2 * PAD + 2
        nq = len(self.orients)
        return (np.zeros((R, K + 1)), np.zeros((R, K + 1)), np.zeros(R, dtype=np.int64),
                np.full(R, -np.inf), np.zeros(2),                     # meta: [used length, merges]
                np.zeros((nq, self.H + 2)), np.ones((nq, self.H + 2), dtype=np.int8),
                np.full(nq, -1, dtype=np.int64), np.zeros(nq, dtype=np.int64))

    @staticmethod
    def copy_state(st):
        return tuple(a.copy() for a in st)


# ---------------------------------------------------------------- numba core

@njit(cache=True)
def _first_after(arr, c, v):
    """First index k < c with arr[k] > v (arr sorted ascending), c if none."""
    lo, hi = 0, c
    while lo < hi:
        mid = (lo + hi) >> 1
        if arr[mid] > v:
            hi = mid
        else:
            lo = mid + 1
    return lo


@njit(cache=True)
def _need(ivA, ivB, cnt, F, fill, r, l, rr, X):
    """Smallest X' >= X at which one band fits in row r: past the frontier, or into the first gap wide enough."""
    if not fill:
        v = F[r] - l
        return v if v > X else X
    c = cnt[r]
    k = _first_after(ivB[r], c, X + l + TOL)        # TOL: (B - l) + l may round just below B
    while k < c and ivA[r, k] < X + rr - TOL:
        X = ivB[r, k] - l
        k += 1
    return X


@njit(cache=True)
def _scan(ivA, ivB, cnt, F, fill, r0, lf, rf, o, nb, rlo, rhi, X, xmax, xstop):
    """Smallest X' >= X where all bands (rows r0 + j) are free. Bands are checked round-robin until nb in a row need
    no move. Returns (X', exact): (inf, True) past xmax; (a lower bound, False) once past xstop."""
    if nb == 0:
        return X, True
    calm, j = 0, 0
    while calm < nb:
        r = r0 + j
        l = lf[o + j]
        if rlo <= r < rhi and l != np.inf:
            X2 = _need(ivA, ivB, cnt, F, fill, r, l, rf[o + j], X)
            if X2 > X:
                X = X2
                calm = 0
                if X > xmax:
                    return np.inf, True
                if X > xstop:
                    return X, False
        calm += 1
        j += 1
        if j == nb:
            j = 0
            if not fill:
                return X, True
    return X, True


@njit(cache=True)
def n_offsets(nY, ystep):
    """Offsets Y = 0, ystep, 2 ystep, ... and always the top one (nY - 1)."""
    if nY <= 0:
        return 0
    return (nY - 2 + ystep) // ystep + 1 if nY > 1 else 1


@njit(cache=True)
def offset(k, nY, ystep):
    y = k * ystep
    return y if y < nY - 1 else nY - 1


@njit(cache=True)
def refresh(q, t, Xc, St, sync, msync, meta, logQ, logX, logY, fill, ystep, nb_, off, lf, rf, band0, nY, H, F):
    """Brings the cached X of orientation q (one per offset) up to date after t placements, lazily: Xc is a lower
    bound on the smallest free X, exact where St == 0. Obstacles only grow, so old values stay lower bounds."""
    o, nb = off[q], nb_[q]
    rlo, rhi = PAD, PAD + H
    s = sync[q]
    kc = n_offsets(nY[q], ystep)
    if s < 0 or t - s > REPLAY or msync[q] != meta[1]:
        for k in range(kc):
            if s < 0:
                Xc[q, k] = 0.0
            St[q, k] = 1
    else:
        for p in range(s, t):
            qp, Xp = logQ[p], logX[p]
            op, pr0 = off[qp], PAD + logY[p] + band0[qp]
            pr1 = pr0 + nb_[qp]
            ylo = max(0, pr0 - PAD - band0[q] - nb + 1)
            yhi = min(nY[q], pr1 - PAD - band0[q])
            if ylo >= yhi:
                continue
            for k in range(ylo // ystep, min(kc, (yhi - 1) // ystep + 2)):
                Y = offset(k, nY[q], ystep)
                if Y < ylo or Y >= yhi:
                    continue
                x0 = Xc[q, k]
                if x0 == np.inf:
                    continue
                r0 = PAD + Y + band0[q]
                hit = False
                x1 = x0
                for r in range(max(r0, pr0, rlo), min(r0 + nb, pr1, rhi)):
                    l, lp = lf[o + r - r0], lf[op + r - pr0]
                    if l == np.inf or lp == np.inf:
                        continue
                    if fill:
                        bp = Xp + rf[op + r - pr0]
                        if x0 + l < bp - TOL and Xp + lp < x0 + rf[o + r - r0] - TOL:
                            hit = True               # every X in [x0, bp - l) still overlaps the new piece here
                            if bp - l > x1:
                                x1 = bp - l
                    elif F[r] - l > x1:          # frontier: only these rows changed, so exact stays exact
                        x1 = F[r] - l
                Xc[q, k] = x1
                if hit:
                    St[q, k] = 1
    sync[q] = t
    msync[q] = meta[1]


@njit(cache=True)
def _exact(q, k, xstop, Xc, St, ivA, ivB, cnt, F, fill, Lmax, ystep, nb_, off, lf, rf, band0, width, nY, H):
    """Makes entry (q, k) exact unless it passes xstop; returns its X (inf if it no longer fits)."""
    if St[q, k] == 0:
        return Xc[q, k]
    Y = offset(k, nY[q], ystep)
    X, exact = _scan(ivA, ivB, cnt, F, fill, PAD + Y + band0[q], lf, rf, off[q], nb_[q], PAD, PAD + H,
                     Xc[q, k], Lmax - width[q], xstop)
    Xc[q, k] = X
    if exact:
        St[q, k] = 0
    return X


@njit(cache=True)
def _gaps(ivA, ivB, cnt, F, fill, r0, lf, o, nb, rlo, rhi, X):
    """(mean gap between the piece and whatever is left of it per band, share of bands touching, bands)."""
    tot, touch, n = 0.0, 0, 0
    for j in range(nb):
        r = r0 + j
        if r < rlo or r >= rhi:
            continue
        l = lf[o + j]
        if l == np.inf:
            continue
        lo = X + l
        if fill:
            k = _first_after(ivB[r], cnt[r], lo + TOL)
            prev = ivB[r, k - 1] if k > 0 else 0.0
        else:
            prev = F[r] if F[r] > 0.0 else 0.0
        g = lo - prev
        if g < 0.0:
            g = 0.0
        tot += g
        if g < 0.5:
            touch += 1
        n += 1
    if n == 0:
        return 0.0, 0.0, 0
    return tot / n, touch / n, n


@njit(cache=True)
def _row_free(ivA, ivB, cnt, F, fill, r, a, b):
    if fill:
        c = cnt[r]
        k = _first_after(ivB[r], c, a + TOL)
        return not (k < c and ivA[r, k] < b - TOL)
    return F[r] <= a


@njit(cache=True)
def _vertical_room(ivA, ivB, cnt, F, fill, r0, lf, rf, o, nb, rlo, rhi, X, up):
    """Free rows (up to 40) below the lowest band or above the highest band, over that band's x-range."""
    j = nb - 1 if up else 0
    while 0 <= j < nb and lf[o + j] == np.inf:
        j += -1 if up else 1
    if j < 0 or j >= nb:
        return 0.0
    a, b = X + lf[o + j], X + rf[o + j]
    room = 0
    r = r0 + j
    for s in range(1, 41):
        rr = r + s if up else r - s
        if rr < rlo or rr >= rhi:
            break
        if not _row_free(ivA, ivB, cnt, F, fill, rr, a, b):
            break
        room += 1
    return float(room)


@njit(cache=True)
def _insert(ivA, ivB, cnt, meta, r, a, b):
    c = cnt[r]
    k = _first_after(ivA[r], c, a)
    for m in range(c, k, -1):
        ivA[r, m] = ivA[r, m - 1]
        ivB[r, m] = ivB[r, m - 1]
    ivA[r, k] = a
    ivB[r, k] = b
    c += 1
    if c > K:   # merge the two intervals with the smallest gap between them (covers the gap: still safe)
        bg, bk = np.inf, 0
        for m in range(c - 1):
            g = ivA[r, m + 1] - ivB[r, m]
            if g < bg:
                bg, bk = g, m
        ivB[r, bk] = ivB[r, bk + 1]
        for m in range(bk + 1, c - 1):
            ivA[r, m] = ivA[r, m + 1]
            ivB[r, m] = ivB[r, m + 1]
        c -= 1
        meta[1] += 1     # cached positions may now sit in a merged gap: recheck them all
    cnt[r] = c


@njit(cache=True)
def place(ivA, ivB, cnt, F, meta, q, X, Y, nb_, off, lf, rf, band0, width, H):
    o, nb = off[q], nb_[q]
    r0 = PAD + Y + band0[q]
    for j in range(nb):
        r = r0 + j
        if r < PAD or r >= PAD + H:
            continue
        l = lf[o + j]
        if l == np.inf:
            continue
        a, b = X + l, X + rf[o + j]
        if b > F[r]:
            F[r] = b
        _insert(ivA, ivB, cnt, meta, r, a, b)
    if X + width[q] > meta[0]:
        meta[0] = X + width[q]


@njit(cache=True)
def best_move(ti, gene, mode, beta, fill, Lmax, ystep, t, ivA, ivB, cnt, F, meta, Xc, St, sync, msync, logQ, logX,
              logY, tstart, tcount, nb_, off, lf, rf, band0, width, nY, H):
    """Best candidate (q, X, Y) for one piece of type ti under scoring mode 0, 1 or 2; q = -1 if none fits."""
    q_lo, q_hi = tstart[ti], tstart[ti] + tcount[ti]
    if 0 < gene <= tcount[ti]:
        q_lo = tstart[ti] + gene - 1
        q_hi = q_lo + 1
    best, bq, bX, bY = np.inf, -1, 0.0, 0
    m = 0
    for q in range(q_lo, q_hi):
        refresh(q, t, Xc, St, sync, msync, meta, logQ, logX, logY, fill, ystep, nb_, off, lf, rf, band0, nY, H, F)
        m += n_offsets(nY[q], ystep)
    lbq = np.empty(m, dtype=np.int64)
    lbk = np.empty(m, dtype=np.int64)
    lbv = np.empty(m)
    m = 0
    for q in range(q_lo, q_hi):
        for k in range(n_offsets(nY[q], ystep)):
            X = Xc[q, k]
            if X == np.inf:
                continue
            Y = offset(k, nY[q], ystep)
            if mode == 0:
                key = X * 1e4 + Y
            elif mode == 1:
                key = X + width[q]
            else:
                key = X + width[q] + 1e-4 * Y
            if St[q, k] == 1 or mode == 1:      # best-fit needs the gaps: treat its keys as bounds too
                lbq[m], lbk[m], lbv[m] = q, k, key
                m += 1
            elif key < best:
                best, bq, bX, bY = key, q, X, Y
    idx = np.argsort(lbv[:m])
    for i in idx:
        if lbv[i] >= best:
            break
        q, k = lbq[i], lbk[i]
        if mode == 0:
            xstop = bX if bq >= 0 else np.inf
        else:
            xstop = best - width[q]
        X = _exact(q, k, xstop, Xc, St, ivA, ivB, cnt, F, fill, Lmax, ystep, nb_, off, lf, rf, band0, width, nY, H)
        if X == np.inf or St[q, k] == 1:
            continue
        Y = offset(k, nY[q], ystep)
        if mode == 0:
            key = X * 1e4 + Y
        elif mode == 1:
            g, _, _ = _gaps(ivA, ivB, cnt, F, fill, PAD + Y + band0[q], lf, off[q], nb_[q], PAD, PAD + H, X)
            key = X + width[q] + beta * g
        else:
            key = X + width[q] + 1e-4 * Y
        if key < best:
            best, bq, bX, bY = key, q, X, Y
    return bq, bX, bY


@njit(cache=True)
def decode(order, genes, mode, beta, fill, Lmax, ystep, t0, t1, ivA, ivB, cnt, F, meta, Xc, St, sync, msync,
           outQ, outX, outY, tstart, tcount, nb_, off, lf, rf, band0, width, nY, H):
    """Places order[t0:t1] one by one; returns the used length (inf if a piece does not fit in Lmax)."""
    for t in range(t0, t1):
        q, X, Y = best_move(order[t], genes[t], mode, beta, fill, Lmax, ystep, t, ivA, ivB, cnt, F, meta,
                            Xc, St, sync, msync, outQ, outX, outY, tstart, tcount, nb_, off, lf, rf, band0, width, nY,
                            H)
        if q < 0:
            return np.inf
        place(ivA, ivB, cnt, F, meta, q, X, Y, nb_, off, lf, rf, band0, width, H)
        outQ[t], outX[t], outY[t] = q, X, Y
    return meta[0]


@njit(cache=True)
def mean_frontier(F, H):
    s = 0.0
    for r in range(PAD, PAD + H):
        s += F[r] if F[r] > 0.0 else 0.0
    return s / H


# ---------------------------------------------------------------- candidates and features for the learned rule

@njit(cache=True)
def candidates(ti, gene, t, N, fill, Lmax, ystep, ivA, ivB, cnt, F, meta, Xc, St, sync, msync, logQ, logX, logY,
               cq, cx, cy, feats, tstart, tcount, nb_, off, lf, rf, band0, width, height, area, nY, H, W, max_area):
    """Short list of candidates for one piece: per orientation the best by bottom-left, by best-fit (beta 0.5 and 2)
    and by right edge, without duplicates. Fills feats[i, :N_FEAT]; returns the number of candidates."""
    rlo, rhi = PAD, PAD + H
    n = 0
    cur = meta[0]
    q_lo, q_hi = tstart[ti], tstart[ti] + tcount[ti]
    if 0 < gene <= tcount[ti]:
        q_lo = tstart[ti] + gene - 1
        q_hi = q_lo + 1
    for q in range(q_lo, q_hi):
        refresh(q, t, Xc, St, sync, msync, meta, logQ, logX, logY, fill, ystep, nb_, off, lf, rf, band0, nY, H, F)
        o, nb = off[q], nb_[q]
        kc = n_offsets(nY[q], ystep)
        b0, b1, b4, b2 = np.inf, np.inf, np.inf, np.inf
        c0 = c1 = c4 = c2 = -1
        lb = np.empty(kc)
        for k in range(kc):
            lb[k] = Xc[q, k]
        for k in np.argsort(lb):
            thr = max(b0 / 1e4, b1, b4, b2 - width[q])
            if lb[k] == np.inf or lb[k] >= thr:      # sorted lower bounds: nothing later can win
                break
            X = _exact(q, k, thr, Xc, St, ivA, ivB, cnt, F, fill, Lmax, ystep, nb_, off, lf, rf, band0, width, nY, H)
            if X == np.inf or St[q, k] == 1:
                continue
            Y = offset(k, nY[q], ystep)
            k0, k2 = X * 1e4 + Y, X + width[q] + 1e-4 * Y
            if k0 < b0:
                b0, c0 = k0, k
            if k2 < b2:
                b2, c2 = k2, k
            if X < b1 or X < b4:
                g, _, _ = _gaps(ivA, ivB, cnt, F, fill, PAD + Y + band0[q], lf, o, nb, rlo, rhi, X)
                if X + 0.5 * g < b1:
                    b1, c1 = X + 0.5 * g, k
                if X + 2.0 * g < b4:
                    b4, c4 = X + 2.0 * g, k
        for kc_ in (c0, c1, c4, c2):
            if kc_ < 0 or n >= MAX_CAND:
                continue
            Yc = offset(kc_, nY[q], ystep)
            dup = False
            for m in range(n):
                if cq[m] == q and cy[m] == Yc:
                    dup = True
            if dup:
                continue
            cq[n], cx[n], cy[n] = q, Xc[q, kc_], Yc
            n += 1
    for i in range(n):
        q, X, Y = cq[i], cx[i], cy[i]
        o, nb = off[q], nb_[q]
        r0 = PAD + Y + band0[q]
        g, touch, _ = _gaps(ivA, ivB, cnt, F, fill, r0, lf, o, nb, rlo, rhi, X)
        f = feats[i]
        f[0] = q - tstart[ti]
        f[1] = width[q]
        f[2] = height[q]
        f[3] = area[q]
        f[4] = X
        f[5] = Y
        f[6] = Y + height[q]
        f[7] = X + width[q]
        f[8] = cur
        f[9] = X + width[q] - cur
        f[10] = X / cur if cur > 1.0 else 0.0
        f[11] = g
        f[12] = touch
        f[13] = 1.0 if Y == 0 else 0.0
        f[14] = 1.0 if Y + height[q] >= W - 1.0 else 0.0
        f[15] = _vertical_room(ivA, ivB, cnt, F, fill, r0, lf, rf, o, nb, rlo, rhi, X, False)
        f[16] = _vertical_room(ivA, ivB, cnt, F, fill, r0, lf, rf, o, nb, rlo, rhi, X, True)
        f[17] = t / N
        f[18] = area[q] / max_area
        f[19] = width[q] / max(height[q], 1e-6)
        f[20] = nb
    if n > 0:     # features relative to the rest of the short list
        mx, mg, mr, m05, m2 = np.inf, np.inf, np.inf, np.inf, np.inf
        for i in range(n):
            mx = min(mx, feats[i, 4])
            mg = min(mg, feats[i, 11])
            mr = min(mr, feats[i, 7])
            m05 = min(m05, feats[i, 7] + 0.5 * feats[i, 11])
            m2 = min(m2, feats[i, 7] + 2.0 * feats[i, 11])
        for i in range(n):
            feats[i, 21] = feats[i, 4] - mx
            feats[i, 22] = feats[i, 11] - mg
            feats[i, 23] = feats[i, 7] - mr
            feats[i, 24] = n
            feats[i, 25] = feats[i, 4] * feats[i, 2] / max(feats[i, 3], 1.0)
            feats[i, 26] = feats[i, 11] * feats[i, 20] / max(feats[i, 3], 1.0)
            feats[i, 27] = feats[i, 7] + 0.5 * feats[i, 11] - m05      # 0 for the best-fit (beta 0.5) choice
            feats[i, 28] = feats[i, 7] + 2.0 * feats[i, 11] - m2
    return n


@njit(cache=True)
def tree_predict(x, roots, feat, thr, left, right, dleft, value):
    """Sum of leaf values of an XGBoost tree ensemble flattened into arrays (go left if x < thr, compared in
    float32 like XGBoost)."""
    s = 0.0
    for t in range(len(roots)):
        nd = roots[t]
        while left[nd] >= 0:
            v = np.float32(x[feat[nd]])
            if np.isnan(v):
                nd = left[nd] if dleft[nd] else right[nd]
            elif v < thr[nd]:
                nd = left[nd]
            else:
                nd = right[nd]
        s += value[nd]
    return s


@njit(cache=True)
def decode_learned(order, genes, fill, Lmax, ystep, t0, t1, w_bf, ivA, ivB, cnt, F, meta, Xc, St, sync, msync,
                   outQ, outX, outY, roots, feat, thr, left, right, dleft, value,
                   tstart, tcount, nb_, off, lf, rf, band0, width, height, area, nY, H, W, max_area):
    """Like decode, but every piece goes to the candidate with the lowest learned score plus w_bf times its
    best-fit key above the best one (feature 27, in % of the fabric length; w_bf = 0 is the model alone)."""
    N = len(order)
    cq = np.zeros(MAX_CAND, dtype=np.int64)
    cx = np.zeros(MAX_CAND)
    cy = np.zeros(MAX_CAND, dtype=np.int64)
    fe = np.zeros((MAX_CAND, N_FEAT))
    for t in range(t0, t1):
        n = candidates(order[t], genes[t], t, N, fill, Lmax, ystep, ivA, ivB, cnt, F, meta, Xc, St, sync, msync,
                       outQ, outX, outY, cq, cx, cy, fe, tstart, tcount, nb_, off, lf, rf, band0, width, height,
                       area, nY, H, W, max_area)
        if n == 0:
            return np.inf
        best, bi = np.inf, 0
        for i in range(n):
            s = tree_predict(fe[i], roots, feat, thr, left, right, dleft, value) + w_bf * fe[i, 27] / Lmax * 300.0
            if s < best:
                best, bi = s, i
        place(ivA, ivB, cnt, F, meta, cq[bi], cx[bi], cy[bi], nb_, off, lf, rf, band0, width, H)
        outQ[t], outX[t], outY[t] = cq[bi], cx[bi], cy[bi]
    return meta[0]


# ---------------------------------------------------------------- python helpers

class Layout:
    """One packing in progress: the engine state plus the placements so far."""

    def __init__(self, tb, N, fill=True, Lmax=None, ystep=YSTEP):
        self.tb, self.fill, self.ystep = tb, fill, ystep
        self.Lmax = 3 * tb.inst.L if Lmax is None else Lmax
        self.st = tb.new_state()
        self.Q, self.X, self.Y = np.zeros(N, dtype=np.int64), np.zeros(N), np.zeros(N, dtype=np.int64)
        self.t = 0

    def copy(self):
        c = Layout.__new__(Layout)
        c.tb, c.fill, c.Lmax, c.t, c.ystep = self.tb, self.fill, self.Lmax, self.t, self.ystep
        c.st = Tables.copy_state(self.st)
        c.Q, c.X, c.Y = self.Q.copy(), self.X.copy(), self.Y.copy()
        return c

    def decode(self, order, genes, mode, beta, t1, model=None, w_bf=0.0):
        """Places order[self.t:t1] with rule `mode` (or the learned model); returns the used length."""
        ivA, ivB, cnt, F, meta, Xc, St, sync, msync = self.st
        tb = self.tb
        if model is not None:
            length = decode_learned(order, genes, self.fill, self.Lmax, self.ystep, self.t, t1, w_bf, ivA, ivB, cnt, F,
                                    meta, Xc, St, sync, msync, self.Q, self.X, self.Y, *model, *tb.args())
        else:
            length = decode(order, genes, mode, beta, self.fill, self.Lmax, self.ystep, self.t, t1, ivA, ivB, cnt,
                            F, meta, Xc, St, sync, msync, self.Q, self.X, self.Y, tb.tstart, tb.tcount, tb.nb,
                            tb.off, tb.lf, tb.rf, tb.band0, tb.width, tb.nY, tb.H)
        self.t = t1
        return length

    def candidates(self, order, gene, cq, cx, cy, feats):
        ivA, ivB, cnt, F, meta, Xc, St, sync, msync = self.st
        return candidates(order[self.t], gene, self.t, len(order), self.fill, self.Lmax, self.ystep, ivA, ivB, cnt,
                          F, meta, Xc, St, sync, msync, self.Q, self.X, self.Y, cq, cx, cy, feats, *self.tb.args())

    def place(self, q, X, Y):
        ivA, ivB, cnt, F, meta, Xc, St, sync, msync = self.st
        tb = self.tb
        place(ivA, ivB, cnt, F, meta, q, X, Y, tb.nb, tb.off, tb.lf, tb.rf, tb.band0, tb.width, tb.H)
        self.Q[self.t], self.X[self.t], self.Y[self.t] = q, X, Y
        self.t += 1

    @property
    def length(self):
        return self.st[4][0]

    @property
    def mean_frontier(self):
        return mean_frontier(self.st[3], self.tb.H)


def run(tb, order, genes=None, mode=0, beta=1.0, fill=True, Lmax=None, model=None, ystep=None, w_bf=0.0):
    """Packs a whole order on a long strip. Returns (length, mean frontier, Q, X, Y)."""
    order = np.asarray(order, dtype=np.int64)
    N = len(order)
    genes = np.zeros(N, dtype=np.int64) if genes is None else np.asarray(genes, dtype=np.int64)
    lay = Layout(tb, N, fill, Lmax, YSTEP if ystep is None else ystep)
    length = lay.decode(order, genes, mode, beta, N, model, w_bf)
    return length, lay.mean_frontier, lay.Q, lay.X, lay.Y


def order_by(tb, n, rule):
    """All pieces of n sets, sorted by a rule (identical sets: pieces of one type stay together)."""
    inst = tb.inst
    keys = []
    for ti, pt in enumerate(inst.pieces):
        qs = range(tb.tstart[ti], tb.tstart[ti] + tb.tcount[ti])
        w = min(tb.width[q] for q in qs)
        hgt = min(tb.height[q] for q in qs)
        long_side = max(max(tb.width[q], tb.height[q]) for q in qs)
        keys.append({"area": pt.area, "long": long_side, "wide": hgt, "box": w * hgt, "per": 2 * (w + hgt)}[rule])
    types = sorted(range(len(inst.pieces)), key=lambda ti: -keys[ti])
    return np.array([ti for ti in types for _ in range(n * inst.pieces[ti].quantity)], dtype=np.int64)


def to_solution(tb, order, Q, X, Y):
    """Placements as the output JSON; the k-th piece of a type goes to set k // quantity + 1."""
    seen = {}
    placed = []
    for ti, q, x, y in zip(order, Q, X, Y):
        k = seen.get(int(ti), 0)
        seen[int(ti)] = k + 1
        placed.append((k // tb.inst.pieces[ti].quantity + 1, int(ti), tb.orients[q], float(x), float(y)))
    return blf.to_solution(tb.inst, placed, {s for s, *_ in placed})
