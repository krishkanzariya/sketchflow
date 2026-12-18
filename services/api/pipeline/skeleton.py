"""Trace one-pixel-wide skeletons into ordered polylines."""

from __future__ import annotations

import math

import numpy as np


def _polyline_length(points: list[tuple[float, float]]) -> float:
    return sum(math.hypot(x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in zip(points, points[1:]))


def trace_skeleton(
    skeleton: np.ndarray,
    *,
    min_length: float = 8.0,
    max_paths: int = 400,
) -> list[list[tuple[float, float]]]:
    """Convert a boolean skeleton image into a list of pixel paths.

    Walks skeleton pixels from endpoints (and around loops) using 8-connectivity,
    suppressing diagonal shortcuts so corners do not explode into fake junctions.
    """
    ys, xs = np.nonzero(skeleton)
    pixels = {(int(x), int(y)) for x, y in zip(xs, ys)}
    if not pixels:
        return []

    def neighbours(point: tuple[int, int]) -> list[tuple[int, int]]:
        x, y = point
        out: list[tuple[int, int]] = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                candidate = (x + dx, y + dy)
                if candidate not in pixels:
                    continue
                if dx != 0 and dy != 0:
                    # Skip diagonals that have a 4-connected bridge.
                    if (x + dx, y) in pixels or (x, y + dy) in pixels:
                        continue
                out.append(candidate)
        return out

    adjacency = {point: neighbours(point) for point in pixels}
    degree = {point: len(adj) for point, adj in adjacency.items()}
    visited: set[tuple[tuple[int, int], tuple[int, int]]] = set()

    def edge(a: tuple[int, int], b: tuple[int, int]) -> tuple[tuple[int, int], tuple[int, int]]:
        return (a, b) if a <= b else (b, a)

    def walk(start: tuple[int, int], first: tuple[int, int]) -> list[tuple[int, int]]:
        path = [start, first]
        visited.add(edge(start, first))
        prev, current = start, first
        while True:
            if degree.get(current, 0) != 2:
                break  # endpoint or junction reached
            options = [
                q
                for q in adjacency[current]
                if q != prev and edge(current, q) not in visited
            ]
            if not options:
                break
            # Prefer the neighbour that keeps direction (smoother tracing).
            vx, vy = current[0] - prev[0], current[1] - prev[1]
            options.sort(
                key=lambda q: -((q[0] - current[0]) * vx + (q[1] - current[1]) * vy)
            )
            nxt = options[0]
            visited.add(edge(current, nxt))
            path.append(nxt)
            prev, current = current, nxt
        return path

    paths: list[list[tuple[int, int]]] = []
    for point in sorted(pixels):
        if degree[point] != 1:
            continue
        for nxt in adjacency[point]:
            if edge(point, nxt) not in visited:
                paths.append(walk(point, nxt))

    # Remaining cycles / junction-to-junction segments.
    while len(paths) < max_paths:
        seed: tuple[tuple[int, int], tuple[int, int]] | None = None
        for point in sorted(pixels):
            for nxt in adjacency[point]:
                if edge(point, nxt) not in visited:
                    seed = (point, nxt)
                    break
            if seed:
                break
        if seed is None:
            break
        paths.append(walk(*seed))

    out: list[list[tuple[float, float]]] = []
    for path in paths:
        if len(path) < 2:
            continue
        points = [(float(x), float(y)) for x, y in path]
        if _polyline_length(points) < min_length:
            continue
        out.append(points)
        if len(out) >= max_paths:
            break
    return out
