"""Command-line workbench for survey analysis and plate fabrication."""

import argparse
import json
from pathlib import Path
import sys

from .application import station
from .httpd import serve
from .probes import benchmark, demo, fuzz


def command_line():
    main = argparse.ArgumentParser(description='Tactile map plate fabrication')
    main.add_argument('--db',default='press.sqlite3')
    commands = main.add_subparsers(dest='command',required=True)
    commands.add_parser('demo')
    request = commands.add_parser('request')
    request.add_argument('route')
    request.add_argument('json',nargs='?',default='{}')
    server = commands.add_parser('serve')
    server.add_argument('--port',type=int,default=8080)
    server.add_argument('--host',default='127.0.0.1')
    csv_import = commands.add_parser('survey-csv')
    csv_import.add_argument('route')
    csv_import.add_argument('source')
    csv_import.add_argument('file',type=Path)
    for name,counter,default in [('bench','repeat',7),('fuzz','trials',15)]:
        command = commands.add_parser(name)
        command.add_argument('--count',type=int,default=1000)
        command.add_argument('--'+counter,type=int,default=default)
        command.add_argument('--seed',type=int,default=17)
    return main


def run(argv=None):
    args = command_line().parse_args(argv)
    try:
        if args.command=='serve':
            serve(args.db,args.host,args.port)
            return 0
        if args.command=='bench':
            output = benchmark(args.count,args.repeat,args.seed)
        elif args.command=='fuzz':
            output = fuzz(args.count,args.trials,args.seed)
        else:
            with station(args.db) as call:
                if args.command=='demo':
                    output = demo(call)
                elif args.command=='request':
                    output = call(args.route,json.loads(args.json))
                else:
                    with args.file.open(encoding='utf-8') as source:
                        text = source.read(1048577)
                    output = call('/survey/csv',dict(route=args.route,source=args.source,text=text))
    except (ValueError,LookupError,OSError) as exc:
        print(str(exc),file=sys.stderr)
        return 2
    print(json.dumps(output,ensure_ascii=False))
    return int(args.command=='fuzz' and output['passed']!=output['trials'])


if __name__=='__main__':
    raise SystemExit(run())
