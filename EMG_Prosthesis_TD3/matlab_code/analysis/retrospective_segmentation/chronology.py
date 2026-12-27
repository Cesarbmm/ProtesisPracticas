"""Chronology of stored rows. No condition, direction, level or target enters this module."""
from itertools import combinations, groupby

import numpy as np

STEP = 0.005
TOL = 0.0005
EPS = 1e-9
COPY_ROWS = 8


def local_spans(source, arrival, raw):
    """Return 1-based inclusive spans, never sorting or filling source rows."""
    good = np.isfinite(source) & np.isfinite(arrival) & np.isfinite(raw).all(axis=1)
    adjacent = (np.abs(np.diff(source) - STEP) <= TOL) & (np.diff(arrival) >= 0)
    linked = adjacent & good[:-1] & good[1:]
    starts = np.flatnonzero(good & ~np.r_[False, linked]) if len(good) else []
    ends = np.flatnonzero(good & ~np.r_[linked, False]) if len(good) else []
    return [(int(a + 1), int(b + 1)) for a, b in zip(starts, ends, strict=True)]


def suffix_prefix(a, b):
    """Longest exact common suffix/prefix of eight-channel rows."""
    n = min(len(a), len(b))
    if n:
        for start in np.flatnonzero(np.all(a[-n:] == b[0], axis=1)):
            k = n - int(start)
            if np.array_equal(a[-k:], b[:k]):
                return k
    return 0


def opaque_rows(x):
    contiguous = np.ascontiguousarray(x)
    return contiguous.view(np.dtype((np.void, contiguous.dtype.itemsize * contiguous.shape[1]))).ravel()


def shared_windows(arrays):
    """One exact witness and number of shared distinct windows per file pair in one capture."""
    width = COPY_ROWS
    sizes = [len(x) for x in arrays]
    # Encode identical RAW rows with the same integer; window keys compare all eight row codes.
    _, codes = np.unique(opaque_rows(np.vstack(arrays)), return_inverse=True)
    pieces = np.split(codes.astype(np.int32), np.cumsum(sizes)[:-1])
    keys, owners, indices = [], [], []
    for i, piece in enumerate(pieces):
        if len(piece) >= width:
            windows = np.lib.stride_tricks.sliding_window_view(piece, width)
            keys.append(opaque_rows(windows))
            owners.append(np.full(len(windows), i, dtype=int))
            indices.append(np.arange(len(windows)))
    hits = {}
    if not keys:
        return hits
    keys, owners, indices = map(np.concatenate, (keys, owners, indices))
    order = np.argsort(keys, kind='stable')
    matched = keys[order[:-1]] == keys[order[1:]]
    duplicated = order[np.r_[matched, False] | np.r_[False, matched]]
    for _, group in groupby(duplicated, key=lambda p: keys[p].tobytes()):
        positions = {}
        for p in group:
            positions.setdefault(int(owners[p]), int(indices[p]))
        for a, b in combinations(sorted(positions), 2):
            hit = hits.setdefault((a, b), dict(left_first=positions[a]+1, right_first=positions[b]+1, distinct_windows=0))
            hit['distinct_windows'] += 1
    return hits


def boundary(a, b, breaks, suspect):
    flags = []
    gap = b['source_first'] - a['source_last']
    arrival_step = b['arrival_first'] - a['arrival_last']
    host_step = b['host_start'] - (a['host_start'] + a['duration'])
    if b['trial_id'] != a['trial_id'] + 1:
        flags.append('TRIAL_ID')
    if b['protocol_index'] != a['protocol_index'] + 1:
        flags.append('PROTOCOL_STEP')
    if a['status'] != 'COMPLETED':
        flags.append('PARTIAL_ATTEMPT')
    if any(a['protocol_index'] < index < b['protocol_index'] for index in breaks):
        flags.append('BLOCK_BREAK')
    if not np.isfinite(gap) or abs(gap - STEP) > TOL:
        flags.append('SOURCE_OVERLAP_OR_RESET' if gap <= 0 else 'SOURCE_STEP')
    if not np.isfinite(arrival_step) or arrival_step < 0:
        flags.append('ARRIVAL_ORDER')
    if not np.isfinite(host_step) or host_step < -EPS:
        flags.append('HOST_ORDER')
    if a['file_id'] in suspect or b['file_id'] in suspect:
        flags.append('CONFLICT')
    return dict(source_step_s=gap, arrival_step_s=arrival_step, host_step_s=host_step,
                compatible=not flags, reasons='|'.join(flags))


def feasibility(raw, spans, linked):
    usable = raw[np.isfinite(raw).all(axis=1)]
    if len(usable) < 2 or not np.any(np.ptp(usable, axis=0)):
        return 4
    varying = any(b > a and np.any(np.ptp(raw[a-1:b], axis=0)) for a, b in spans)
    if not varying:
        return 3
    return 1 if linked and spans == [(1, len(raw))] else 2
