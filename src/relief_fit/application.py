"""Core use cases exposed to the command line and shop's HTTP clients."""

from contextlib import contextmanager
import sqlite3

from .jobs import (Ledger, Shop, download_manifest, dry_run, export_program,
                   press_batches, travel, verify_program)
from .layout import Installed, adjacency, changes, seams, surface, traverse
from .probes import passes, station_load
from .solver import compare_profiles, gauge, staircase, interpolate, largest_moves, slopes
from .survey import RoundBook, pass_summary, survey_window, write_csv
from .tile import Candidates, Desk, Plans, compare_support, report
from .weights import compare_passes, pass_balance, source_contributions


class Station:
    def __init__(self, db):
        self.desk = desk = Desk(db)
        self.rounds = rounds = RoundBook(db, desk)
        self.candidates = candidates = Candidates(db, desk, rounds)
        self.layout = layout = Installed(db, desk)
        self.ledger = ledger = Ledger(db)
        self.plans = plans = Plans(db, candidates, layout)
        self.shop = shop = Shop(db, candidates, layout, ledger, plans)
        self.endpoints = {
            '/routes/define': lambda **data: desk.register(data),
            '/routes/measure-window': lambda route, center, radius: survey_window(desk.route(route), center, radius),
            '/survey/compare-passes': lambda route, source, first, last: compare_passes(
                desk.route(route).anchors, desk.observations(route, source)[0], first, last),
            '/fit/gauge': lambda name, interval: gauge(candidates.get(name)['fit'], interval),
            '/fit/staircase': self.staircase,
            '/fit/inspect': lambda name: report(candidates, name),
            '/fit/support-delta': lambda **query: compare_support(desk, **query),
            '/map/traverse': lambda **query: traverse(layout, **query),
            '/work/check-program': lambda **query: verify_program(shop, **query),
            '/work/batches': lambda **query: press_batches(shop, **query),
            '/diagnostics/window-load': station_load,
            '/routes/drawing': lambda route: desk.route(route).sketch(),
            '/survey/import': desk.survey,
            '/survey/csv': desk.survey_csv,
            '/survey/export': lambda route, source: dict(csv=write_csv(desk.observations(route, source)[0])),
            '/survey/list': desk.listing,
            '/survey/window': desk.describe,
            '/survey/duplicate-check': desk.compare,
            '/survey/passes': self.by_pass,
            '/survey/coverage': self.by_source,
            '/survey/reduce-check': lambda **query: rounds.check(**query),
            '/survey/reduce': rounds.save,
            '/survey/rounds': rounds.listing,
            '/survey/round': rounds.get,
            '/fit/preview': self.preview,
            '/fit/route-preview': self.route_preview,
            '/fit/validate': self.preflight,
            '/fit/save': self.save_candidate,
            '/fit/read': candidates.get,
            '/fit/list': candidates.listing,
            '/fit/compare': lambda first, second: compare_profiles(
                candidates.get(first)['fit'], candidates.get(second)['fit']),
            '/fit/slopes': lambda name: slopes(candidates.get(name)['fit']),
            '/fit/changes': lambda name, limit=10: largest_moves(candidates.get(name)['fit'], limit),
            '/fit/sample': lambda name, x: dict(x=x, depth=interpolate(candidates.get(name)['fit']['points'], x)),
            '/fit/join-preview': lambda name: adjacency(layout, candidates.get(name)),
            '/plan/build': plans.build,
            '/plan/read': plans.get,
            '/plan/list': plans.listing,
            '/work/issue': shop.issue,
            '/work/produce': shop.produce,
            '/work/receive': shop.receive,
            '/work/read': shop.get,
            '/work/seal-status': shop.seal_status,
            '/work/supersede': shop.supersede,
            '/work/install': shop.install,
            '/work/install-plan': shop.install_plan,
            '/work/list': shop.listing,
            '/work/download': lambda **args: export_program(shop, **args),
            '/work/manifest': lambda **args: download_manifest(shop, **args),
            '/work/travel': lambda **args: travel(shop, **args),
            '/work/dry-run': lambda **args: dry_run(shop, **args),
            '/map/current': layout.snapshot,
            '/map/history': layout.history,
            '/map/retire': layout.retire,
            '/map/ledger': ledger.history,
            '/map/changes': lambda **args: changes(layout, **args),
            '/map/seams': lambda **args: seams(layout, **args),
            '/map/surface': lambda **args: surface(layout, **args),
            '/diagnostics/verify-solver': passes,
        }

    def staircase(self, name):
        curve = self.candidates.get(name)
        return dict(name=name, sections=staircase(curve['tool'], curve['step']))

    def preview(self, route, piece, source=None, step=1, round=None):
        return self.candidates.preview(route, piece, source, step, round)

    def route_preview(self, route, step=1, source=None, round=None):
        return self.candidates.preview_route(route, step, source, round)

    def preflight(self, route, piece, source=None, minimum=1, threshold=10, round=None):
        return self.candidates.preflight(route, piece, source, minimum, threshold, round)

    def save_candidate(self, name, route, piece, source=None, step=1, round=None):
        return self.candidates.create(name, route, piece, source, step, round)

    def by_pass(self, route, source):
        template = self.desk.route(route)
        rows, _ = self.desk.observations(route, source)
        return dict(route=route, source=source, pass_samples=pass_summary(rows),
                    by_anchor=pass_balance(template.anchors, rows))

    def by_source(self, route, sources):
        if not isinstance(sources, list) or not 1 <= len(sources) <= 100:
            raise ValueError('sources must list 1–100 windows')
        grid = self.desk.route(route)
        coverage = source_contributions(grid.anchors, {
            key: self.desk.observations(route, key)[0] for key in sources})
        return dict(route=route, coverage=coverage)

    def __call__(self, path, payload=None):
        if path == '/healthz':
            return dict(ok=True)
        if path == '/routes':
            return dict(routes=sorted(self.endpoints))
        if path not in self.endpoints:
            raise LookupError('unknown route')
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            raise ValueError('request must be a JSON object')
        try:
            return self.endpoints[path](**payload)
        except (KeyError, TypeError) as exc:
            raise ValueError(f'invalid parameters: {exc}') from exc


@contextmanager
def station(path):
    db = sqlite3.connect(path, timeout=10)
    try:
        yield Station(db)
    finally:
        db.close()
