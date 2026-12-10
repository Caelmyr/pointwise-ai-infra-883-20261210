"""Quantify exact fitting work and cross-check optimality on small profiles."""

from fractions import Fraction
from itertools import pairwise
from math import ceil
from statistics import median
from time import perf_counter_ns
import tracemalloc

from ..solver import fit, tool_points
from ..weights import collapse, pair
from .scenarios import generate


def benchmark(count,repeat,seed):
    if type(repeat) is not int or not 3<=repeat<=50:
        raise ValueError('repeat must be 3–50')
    route,rows = generate(count,seed)
    windows = []
    for _ in range(repeat):
        start = perf_counter_ns()
        fitted, points = reduce_work(route,rows)
        windows.append(perf_counter_ns()-start)
        if len(points)!=len(route.anchors):
            raise RuntimeError('tool path lost an anchor')
    tracemalloc.start()
    try:
        reduce_work(route,rows)
        _,peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return dict(data_rows=len(rows),anchors=len(points),repeat=repeat,seed=seed,peak_bytes=peak,
                throughput_rows_s=len(rows)*repeat*1e9/sum(windows), p50_ms=median(windows)/1e6,
                p95_ms=sorted(windows)[ceil(repeat*.95)-1]/1e6,loss=fitted['loss'])


def reduce_work(route,rows):
    fit_result = fit(route.anchors,collapse(route.anchors,rows))
    return fit_result,tool_points(fit_result,1)


def exact_reference(anchors, buckets):
    """Enumerate contiguous partitions for small diagnostic surveys."""
    if not 1<=len(anchors)<=12:
        raise ValueError('reference accepts at most 12 anchors')
    values = [buckets[anchor.name] for anchor in anchors]
    if any(item.weight<=0 for item in values):
        raise ValueError('every reference anchor needs positive weight')
    best = None
    for mask in range(1<<(len(values)-1)):
        starts = [0]+[i for i in range(1,len(values)) if mask & (1<<(i-1))]+[len(values)]
        means = []
        depths = []
        for first,last in pairwise(starts):
            chunk = values[first:last]
            mean = Fraction(sum(item.total for item in chunk),sum(item.weight for item in chunk))
            means.append(mean)
            depths.extend([mean]*(last-first))
        if any(first>second for first,second in pairwise(means)):
            continue
        loss = sum(row.loss(deep) for row,deep in zip(values,depths))
        if best is None or loss<best[0]:
            best = loss,depths
    return dict(loss=pair(best[0]),depths=[pair(depth) for depth in best[1]])


def passes(count,seed):
    route,rows = generate(count,seed)
    buckets = collapse(route.anchors,rows)
    fitted = fit(route.anchors,buckets)
    exact = exact_reference(route.anchors,buckets)
    values = [row['depth'] for row in fitted['points']]
    return dict(count=count,seed=seed,match=values==exact['depths'] and fitted['loss']==exact['loss'],
                fast=fitted['loss'],reference=exact['loss'],fit=values)
