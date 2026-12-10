"""Deliver the production point list and measure the tool's actual travel."""

import csv
import hashlib
import io
import json
from math import hypot


def csv_program(records):
    buffer = io.StringIO(newline='')
    writer = csv.DictWriter(buffer, fieldnames=['anchor', 'x', 'depth'],
                            extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    writer.writerows(records)
    return buffer.getvalue()


def build_manifest(order):
    """Seam-continuity contract that travels with the downloadable program."""
    return dict(job=order['job'], route=order['route'], piece=order['piece'],
                unit=order['unit'], step=order['step'], candidate=order['candidate'],
                state=order['state'], profile_digest=order['digest'],
                seam=order.get('seal'), plan=order.get('plan'), mode=order.get('mode'))


def export_program(shop, name):
    order = shop.get(name)
    shop._guard(name, 'download')
    if order['state'] == 'issued':
        raise ValueError('fabricate the order before downloading its program')
    text = csv_program(order['tool'])
    digest = hashlib.sha256(text.encode()).hexdigest()
    manifest = build_manifest(order)
    return dict(name=name, content=text, format='anchor-x-depth csv', unit=order['unit'],
                rows=len(order['tool']), profile_digest=order['digest'], digest=digest,
                manifest=manifest, seal_status=shop.seal_status(name))


def download_manifest(shop, name):
    order = shop.get(name)
    shop._guard(name, 'download')
    return dict(name=name, format='seam manifest json',
                content=json.dumps(build_manifest(order), ensure_ascii=False,
                                   sort_keys=True, separators=(',', ':')),
                seal_status=shop.seal_status(name))


def travel(shop, name):
    order = shop.get(name)
    positions = order['tool']
    spans = []
    for first, last in zip(positions, positions[1:]):
        advance = last['x'] - first['x']
        altitude = last['depth'] - first['depth']
        spans.append(dict(first=first['anchor'], last=last['anchor'], horizontal=advance, vertical=altitude,
                          length_mm=hypot(advance, altitude / 10)))
    return dict(name=name, ticks=len(positions), spans=spans, total_mm=sum(row['length_mm'] for row in spans),
                deepest=max(row['depth'] for row in positions))


def dry_run(shop, name, ceiling, maximum_jump):
    from ..survey import integer

    ceiling = integer(ceiling, 'machine depth limit', 0, 10000)
    maximum_jump = integer(maximum_jump, 'machine movement limit', 0, 10000)
    job = shop.get(name)
    movement = travel(shop, name)
    readings = [dict(anchor=row['anchor'], depth=row['depth']) for row in job['tool'] if row['depth'] > ceiling]
    warnings = [row for row in movement['spans'] if abs(row['vertical']) > maximum_jump]
    return dict(job=name, can_press=not readings and not warnings, depth_failures=readings,
                move_failures=warnings, seal_status=shop.seal_status(name))
