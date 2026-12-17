"""
The thickness of the printed lines: how far each part of a line is above the
material printed before it (or the bed), measured on a height map of the print
built in printing order. Nothing assumes flat layers, so non-planar prints are
measured the same way.

How: the bed is a grid of cells (a quarter of the nozzle diameter). Each cell
holds the height of the top of the material printed so far there, and the
height of the layer under that top (a line of the same layer next to a point
covers the layer under the point). The paths are walked in printing order, a
few mm at a time: the line is measured against the grid every ~0.1 mm, then
drawn into it. Material at about the point's own height is beside it (the same
layer), not under it; the part of the same path printed just before is where
the nozzle comes from. Neither is counted. The line rests on the material
straight under it, or on higher material under its opening when that is half
a layer or more higher (on the edge of the layer below, as a wall slopes).
"""

import numpy as np

CHUNK = 5.0             # mm of path measured before it is drawn into the grid
MAX_CELLS = 8_000_000   # the cell size grows for very large prints


def _offsets(radius_cells):
    r = int(np.ceil(radius_cells))
    dy, dx = np.mgrid[-r:r + 1, -r:r + 1]
    keep = dx ** 2 + dy ** 2 <= radius_cells ** 2 + 1e-9
    order = np.argsort((dx ** 2 + dy ** 2)[keep], kind="stable")     # the center first
    return dy[keep][order], dx[keep][order]


class Measured:
    """
    The measurement of one path.

    thickness: (n,) height of each point above the material under it, or the bed.
    Samples along the path (about every 0.1 mm), in printing order:
    along (mm from the path's start), thick (thickness), layer_height, segment
    (index of the point the segment starts at), hit (material printed before is
    above the line: the nozzle would run into it).
    """
    __slots__ = ("thickness", "along", "thick", "layer_height", "segment", "hit")


def measure(paths, layer_heights, nozzle):
    """[Measured] of the paths, printed in this order with these layer_heights."""
    xs = np.concatenate([p.x for p in paths])
    ys = np.concatenate([p.y for p in paths])
    cell = nozzle / 4
    lo = np.array([xs.min(), ys.min()]) - nozzle
    span = np.array([xs.max(), ys.max()]) + nozzle - lo
    cell = max(cell, float(np.sqrt(span[0] * span[1] / MAX_CELLS)))
    nx, ny = (np.ceil(span / cell).astype(int) + 1)
    top = np.zeros(nx * ny)                 # top of the material (the bed is 0)
    under = np.zeros(nx * ny)               # the layer under the top
    owner = np.full(nx * ny, -1)            # the path that made the top
    where = np.zeros(nx * ny)               # how far along that path (mm)
    near_dy, near_dx = _offsets(1.0)                        # just under the nozzle
    wide_dy, wide_dx = _offsets(0.5 * nozzle / cell)        # under its opening
    line_dy, line_dx = _offsets(max(1.0, 0.3 * nozzle / cell))   # what a line covers
    recent = 3 * nozzle

    def cells(x, y, dy, dx):
        cx = np.floor((x - lo[0]) / cell).astype(int)
        cy = np.floor((y - lo[1]) / cell).astype(int)
        return ((cy[:, None] + dy[None, :]).clip(0, ny - 1) * nx
                + (cx[:, None] + dx[None, :]).clip(0, nx - 1))

    def below(c, sz, sa, lh, i, dy, dx):
        """(highest material under each sample, found?) within the offsets."""
        idx = cells(c[0], c[1], dy, dx)
        limit = (sz - 0.25 * lh)[:, None]             # higher than this is beside, not under
        own = (owner[idx] == i) & (sa[:, None] - where[idx] < recent)
        t, u = top[idx], under[idx]
        h = np.where((t < limit) & ~own, t, np.where(u < limit, u, -np.inf))
        best = h.max(axis=1)
        return np.maximum(best, 0.0), best > 0

    out = []
    for i, (path, lh) in enumerate(zip(paths, layer_heights)):
        x, y, z = path.x, path.y, path.z
        n = len(x)
        lh = np.broadcast_to(np.asarray(lh, dtype=float), n)
        m = Measured()
        m.thickness = np.empty(n)
        parts = []
        seg = np.hypot(np.hypot(np.diff(x), np.diff(y)), np.diff(z))
        along = np.concatenate([[0.0], np.cumsum(seg)])
        bounds = np.flatnonzero(np.diff(np.floor(along / CHUNK))) + 1
        bounds = [0] + [int(b) for b in bounds if 0 < b < n - 1] + [n - 1]
        for k in range(len(bounds) - 1):
            a, b = bounds[k], bounds[k + 1]
            # samples along the segments a..b: the start point, then up to each next point
            cnt = np.maximum(1, np.ceil(seg[a:b] / (0.7 * cell))).astype(int)
            j = np.repeat(np.arange(a, b), cnt)
            t = (np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt) + 1) / np.repeat(cnt, cnt)
            j = np.concatenate([[a], j])
            t = np.concatenate([[0.0], t])
            jn = np.minimum(j + 1, n - 1)
            sx, sy = x[j] + (x[jn] - x[j]) * t, y[j] + (y[jn] - y[j]) * t
            sz = z[j] + (z[jn] - z[j]) * t
            sa = along[j] + (along[jn] - along[j]) * t
            slh = lh[j]
            seg_of = np.where(t > 0, j, j - 1)          # the start point belongs to the segment before

            # measure: the material just under the nozzle, unless the opening rests on material
            # half a layer or more higher (a wall sloping in: the cells straight under it may hold
            # a much older layer, as the layer below covers them only partly)
            near, found = below((sx, sy), sz, sa, slh, i, near_dy, near_dx)
            wide, _ = below((sx, sy), sz, sa, slh, i, wide_dy, wide_dx)
            thick = sz - np.where(found & (near > wide - 0.5 * slh), near, wide)
            centre = cells(sx, sy, np.zeros(1, int), np.zeros(1, int))[:, 0]
            hit = (top[centre] > sz + 0.5 * slh) & ~((owner[centre] == i) & (sa - where[centre] < recent))

            at_point = t == 0
            m.thickness[j[at_point]] = thick[at_point]
            ends = t == 1
            m.thickness[jn[ends]] = thick[ends]
            keep = slice(0 if k == 0 else 1, None)       # the start point was the last sample before
            parts.append((sa[keep], thick[keep], slh[keep], np.maximum(seg_of, 0)[keep], hit[keep]))

            # draw: per cell the highest new material, then lift the top / the layer under it
            idx = cells(sx, sy, line_dy, line_dx).ravel()
            hz = np.repeat(sz, len(line_dy))
            ha = np.repeat(sa, len(line_dy))
            order = np.lexsort((hz, idx))
            idx, hz, ha = idx[order], hz[order], ha[order]
            last = np.r_[idx[1:] != idx[:-1], True]       # the highest sample of each cell
            idx, hz, ha = idx[last], hz[last], ha[last]
            old = top[idx]
            new_layer = hz > old + 0.25 * lh.min()
            under[idx] = np.where(new_layer, old, np.where(hz < old, np.maximum(under[idx], hz), under[idx]))
            raise_top = hz >= old
            top[idx] = np.maximum(old, hz)
            owner[idx] = np.where(raise_top, i, owner[idx])
            where[idx] = np.where(raise_top, ha, where[idx])
        m.along, m.thick, m.layer_height, m.segment, m.hit = (np.concatenate(c) for c in zip(*parts))
        out.append(m)
    return out


def runs(mask):
    """(start, stop) index pairs of the runs of True in mask."""
    d = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()))
