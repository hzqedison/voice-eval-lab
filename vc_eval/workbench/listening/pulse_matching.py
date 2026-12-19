"""Ordered crackle attribution on the 16 kHz analysis grid."""

from bisect import bisect_left, bisect_right


PRIMARY = 64
UNCERTAINTY = 161  # 10 ms plus one sample of edge-peak quantization


def _best(a, b):
    # States cover disjoint paths. On equal count and L1 cost prefer the
    # earlier last dry peak, then earlier output peak, recursively.
    if a is None or b is None:
        return b if a is None else a
    if a[:2] != b[:2]:
        return min(a, b)
    return (*min(a, b)[:5], True)


def ordered_pairs(targets, pulses, radius):
    """Return increasing (output, dry) indices and whether the optimum ties.

    Keep one best path per last dry index in the moving window. Earlier
    endpoints are interchangeable for all future extensions. At 80 samples
    minimum spacing there are at most five edges per target even at 10 ms.
    Backlinks cost O(edges), with no target-by-track allocation.
    """
    prefix = (0, 0, -1, -1, -1, False)
    active = {}
    links = []
    for i, sample in enumerate(targets):
        sample = int(sample)
        lo = bisect_left(pulses, sample - radius)
        hi = bisect_right(pulses, sample + radius)
        for j in tuple(active):
            if j < lo:
                prefix = _best(prefix, active.pop(j))
        before = prefix
        for j in range(lo, hi):
            old = active.get(j)
            count, cost, _, _, parent, tied = before
            links.append((i, j, parent))
            path = (count - 1, cost + abs(sample - int(pulses[j])), j, i, len(links) - 1, tied)
            active[j] = _best(old, path)
            # Only paths from previous rows may extend to another dry peak.
            before = _best(before, old)
    for state in active.values():
        prefix = _best(prefix, state)
    index, tied = prefix[-2:]
    pairs = []
    while index >= 0:
        i, j, index = links[index]
        pairs.append((i, j))
    pairs.reverse()
    return pairs, tied


def match_pulses(targets, dry, evidence):
    """Only primary pairs contribute strength. Wider support can veto attribution."""
    pulses = dry["pulses"]
    pairs, tied = ordered_pairs(targets, pulses, PRIMARY)
    possible, wide_tie = pairs, tied
    if len(pairs) < len(targets):
        possible, wide_tie = ordered_pairs(targets, pulses, UNCERTAINTY)

    matched = [0.] * len(targets)
    for i, j in pairs:
        matched[i] = float(dry["strength"][j])
    reason = None
    if len(possible) > len(pairs):
        reason = "timing_uncertain"
    elif tied:
        reason = "equal_cost"
    elif 1 < len(pairs) <= len(targets) / 2:
        # Padding alone could turn comparable peaks into apparent growth.
        # A lone dry click still cannot explain a new burst.
        reason = "partial_support"

    # A coherent translated train outside the uncertainty window can
    # veto attribution, never supply dry strength. The caller validates
    # 101 ms of context. Bound anchor trials by the 80-sample peak spacing.
    if not reason and len(pairs) < len(targets) and len(targets) >= 3:
        first = int(targets[0])
        lo, hi = bisect_left(pulses, first-1601), bisect_right(pulses, first+1601)
        for j in sorted(range(lo, hi), key=lambda j: abs(int(pulses[j])-first)):
            shift = int(pulses[j])-first
            if abs(shift) <= UNCERTAINTY:
                continue
            if all((at := bisect_left(pulses, int(t)+shift-4)) < len(pulses)
                   and int(pulses[at]) <= int(t)+shift+4 for t in targets[1:]):
                reason = "translated_train"
                evidence["train_shift_samples"] = shift
                break

    evidence.update(pulses=len(targets), matched_pulses=len(pairs),
                    possible_pulses=len(possible), pulse_tie=tied, possible_tie=wide_tie,
                    pulse_ambiguity=reason, match_window_samples=PRIMARY,
                    uncertainty_window_samples=UNCERTAINTY)
    # Signed residual = mapped output minus dry. Keep summaries bounded.
    for key, path in (("", pairs), ("possible_", possible)):
        if path:
            residuals = [int(targets[i]) - int(pulses[j]) for i, j in path]
            evidence[key + "residual_min_samples"] = min(residuals)
            evidence[key + "residual_max_samples"] = max(residuals)
            evidence[key + "residual_abs_sum_samples"] = sum(map(abs, residuals))
    return matched
