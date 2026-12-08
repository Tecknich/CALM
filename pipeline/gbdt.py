"""Small weighted gradient-boosted trees and isotonic calibration. Standard library only.

Trees are exported in the same array format that app/engine/prototype/phase2.predict() reads
(left, right, feature, threshold, value, with -1 marking a leaf), so the existing engine can score them.
"""
import math


def sigmoid(z):
    return 1.0 / (1.0 + math.exp(-max(-700.0, min(700.0, z))))


def _candidate_thresholds(column, bins):
    values = sorted(set(column))
    if len(values) <= 1:
        return []
    if len(values) - 1 <= bins:
        return [(a + b) / 2.0 for a, b in zip(values, values[1:])]
    step = (len(values) - 1) / float(bins)
    picks = sorted({int(round(step * (i + 1))) for i in range(bins - 1)})
    return [(values[i - 1] + values[i]) / 2.0 for i in picks if 0 < i < len(values)]


class _Builder:
    """Histogram split finder: features are pre-binned once, so each level costs O(rows x features)."""

    def __init__(self, binned, thresholds, max_depth, min_leaf_weight, l2):
        self.binned, self.thresholds = binned, thresholds
        self.max_depth, self.min_leaf_weight, self.l2 = max_depth, min_leaf_weight, l2
        self.left, self.right, self.feature, self.threshold, self.value = [], [], [], [], []

    def build(self, idx, g, h):
        self._grow(idx, g, h, 0)
        return {'left': self.left, 'right': self.right, 'feature': self.feature,
                'threshold': self.threshold, 'value': self.value}

    def _grow(self, idx, g, h, depth):
        node = len(self.left)
        for arr in (self.left, self.right, self.feature, self.threshold, self.value):
            arr.append(None)
        G = sum(g[i] for i in idx)
        H = sum(h[i] for i in idx)
        self.value[node] = -G / (H + self.l2)
        best = None
        if depth < self.max_depth and H >= 2 * self.min_leaf_weight:
            parent = G * G / (H + self.l2)
            for f, cuts in enumerate(self.thresholds):
                if not cuts:
                    continue
                column = self.binned[f]
                hg = [0.0] * (len(cuts) + 1)
                hh = [0.0] * (len(cuts) + 1)
                for i in idx:
                    b = column[i]
                    hg[b] += g[i]
                    hh[b] += h[i]
                gl = hl = 0.0
                for k, t in enumerate(cuts):  # bin k holds values <= cuts[k]
                    gl += hg[k]
                    hl += hh[k]
                    hr = H - hl
                    if hl < self.min_leaf_weight or hr < self.min_leaf_weight:
                        continue
                    gr = G - gl
                    gain = gl * gl / (hl + self.l2) + gr * gr / (hr + self.l2) - parent
                    if gain > 1e-12 and (best is None or gain > best[0]):
                        best = (gain, f, k, t)
        if best is None:
            self.left[node] = self.right[node] = -1
            self.feature[node], self.threshold[node] = -2, -2.0
            return node
        _, f, k, t = best
        self.feature[node], self.threshold[node] = f, t
        column = self.binned[f]
        li = [i for i in idx if column[i] <= k]
        ri = [i for i in idx if column[i] > k]
        self.left[node] = self._grow(li, g, h, depth + 1)
        self.right[node] = self._grow(ri, g, h, depth + 1)
        return node


def _bin(column, cuts):
    import bisect
    return [bisect.bisect_left(cuts, v) for v in column]


def tree_value(tree, x):
    n = 0
    while tree['left'][n] != -1:
        n = tree['left'][n] if x[tree['feature'][n]] <= tree['threshold'][n] else tree['right'][n]
    return tree['value'][n]


def fit(X, y, w, n_trees=300, learning_rate=0.05, max_depth=3, min_leaf_weight=1.0, l2=1.0, bins=32):
    """Binary log-loss boosting. y in {0,1} (1 = TRUE_POSITIVE), w = sample weights."""
    total = sum(w)
    p0 = min(max(sum(wi * yi for wi, yi in zip(w, y)) / total, 1e-6), 1 - 1e-6)
    init = math.log(p0 / (1 - p0))
    scale = len(w) / total  # keep min_leaf_weight in "rows" units whatever the weight scale
    thresholds = [_candidate_thresholds([row[f] for row in X], bins) for f in range(len(X[0]))]
    binned = [_bin([row[f] for row in X], thresholds[f]) for f in range(len(X[0]))]
    score = [init] * len(X)
    trees = []
    idx = list(range(len(X)))
    for _ in range(n_trees):
        p = [sigmoid(s) for s in score]
        g = [w[i] * scale * (p[i] - y[i]) for i in idx]
        h = [max(w[i] * scale * p[i] * (1 - p[i]), 1e-12) for i in idx]
        tree = _Builder(binned, thresholds, max_depth, min_leaf_weight * 0.25, l2).build(idx, g, h)
        trees.append(tree)
        for i in idx:
            score[i] += learning_rate * tree_value(tree, X[i])
    return {'initial_log_odds': init, 'learning_rate': learning_rate, 'trees': trees}


def raw_score(model, x):
    s = model['initial_log_odds']
    for tree in model['trees']:
        s += model['learning_rate'] * tree_value(tree, x)
    return sigmoid(s)


# ---------------------------------------------------------------- isotonic calibration

def fit_isotonic(scores, y, w):
    """Pool-adjacent-violators. Returns breakpoints {x, y} for a non-decreasing step map."""
    pairs = sorted(zip(scores, y, w))
    blocks = []  # [sum_wy, sum_w, min_x, max_x]
    for s, yi, wi in pairs:
        blocks.append([wi * yi, wi, s, s])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] >= blocks[-1][0] / blocks[-1][1]:
            b = blocks.pop()
            a = blocks[-1]
            a[0] += b[0]
            a[1] += b[1]
            a[3] = b[3]
    xs, ys = [], []
    for wy, ww, lo, hi in blocks:
        value = wy / ww
        xs.extend([lo, hi])
        ys.extend([value, value])
    return {'x': xs, 'y': ys}


def apply_isotonic(cal, s):
    xs, ys = cal['x'], cal['y']
    if s <= xs[0]:
        return ys[0]
    if s >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] <= s:
            lo = mid
        else:
            hi = mid
    if xs[hi] == xs[lo]:
        return ys[hi]
    t = (s - xs[lo]) / (xs[hi] - xs[lo])
    return ys[lo] + t * (ys[hi] - ys[lo])


def fit_platt(scores, y, w, iterations=200):
    """Logistic recalibration on the log-odds of the raw score; used when the calibration set is small."""
    z = [math.log(max(s, 1e-9) / max(1 - s, 1e-9)) for s in scores]
    a, b = 1.0, 0.0
    for _ in range(iterations):
        ga = gb = haa = hab = hbb = 0.0
        for zi, yi, wi in zip(z, y, w):
            p = sigmoid(a * zi + b)
            r = wi * (p - yi)
            q = wi * max(p * (1 - p), 1e-12)
            ga += r * zi
            gb += r
            haa += q * zi * zi
            hab += q * zi
            hbb += q
        det = haa * hbb - hab * hab + 1e-12
        a -= (hbb * ga - hab * gb) / det
        b -= (haa * gb - hab * ga) / det
    return {'a': a, 'b': b}


def apply_platt(cal, s):
    z = math.log(max(s, 1e-9) / max(1 - s, 1e-9))
    return sigmoid(cal['a'] * z + cal['b'])


def calibrated(model, x):
    s = raw_score(model, x)
    cal = model.get('calibration')
    if not cal:
        return s
    return apply_isotonic(cal, s) if cal['method'] == 'isotonic' else apply_platt(cal, s)


# ---------------------------------------------------------------- metrics

def auroc(scores, y):
    pos = [s for s, t in zip(scores, y) if t == 1]
    neg = [s for s, t in zip(scores, y) if t == 0]
    if not pos or not neg:
        return None
    ranked = sorted((s, t) for s, t in zip(scores, y))
    rank_sum, i = 0.0, 0
    while i < len(ranked):
        j = i
        while j < len(ranked) and ranked[j][0] == ranked[i][0]:
            j += 1
        avg = (i + j + 1) / 2.0
        rank_sum += avg * sum(1 for k in range(i, j) if ranked[k][1] == 1)
        i = j
    return (rank_sum - len(pos) * (len(pos) + 1) / 2.0) / (len(pos) * len(neg))


def brier(p, y):
    return sum((pi - yi) ** 2 for pi, yi in zip(p, y)) / len(y)


def ece(p, y, bins=10):
    total, err = len(p), 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        members = [(pi, yi) for pi, yi in zip(p, y) if lo <= pi < hi or (b == bins - 1 and pi == 1.0)]
        if members:
            conf = sum(m[0] for m in members) / len(members)
            acc = sum(m[1] for m in members) / len(members)
            err += len(members) / total * abs(conf - acc)
    return err


def fp_removed_at_tp_retention(p, y, retention=0.95):
    """Share of false positives below the cut that keeps `retention` of true positives (p = P(TP))."""
    tps = sorted(pi for pi, yi in zip(p, y) if yi == 1)
    fps = [pi for pi, yi in zip(p, y) if yi == 0]
    if not tps or not fps:
        return None
    cut = tps[int(math.floor((1 - retention) * len(tps)))]
    return sum(1 for f in fps if f < cut) / len(fps)


def metrics(p, y):
    pred_fp = [pi < 0.5 for pi in p]
    tp_fp = sum(1 for f, yi in zip(pred_fp, y) if f and yi == 0)
    n_pred_fp = sum(pred_fp)
    n_fp = sum(1 for yi in y if yi == 0)
    return {'n': len(y), 'n_fp': n_fp, 'auroc': auroc(p, y), 'brier': brier(p, y), 'ece_10bin': ece(p, y),
            'fp_precision': tp_fp / n_pred_fp if n_pred_fp else None,
            'fp_recall': tp_fp / n_fp if n_fp else None,
            'fp_removed_at_95pct_tp_retention': fp_removed_at_tp_retention(p, y)}
