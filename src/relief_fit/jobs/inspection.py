"""Check an exported press program and compare it with its immutable order."""

import csv
import io

from ..survey import identifier, integer


def read_program(text):
    if not isinstance(text,str) or len(text)>1048576:
        raise ValueError('invalid tool program size')
    reader = csv.DictReader(io.StringIO(text,newline=''))
    if reader.fieldnames!=['anchor','x','depth']:
        raise ValueError('invalid tool program header')
    points = []
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError('irregular tool program row')
        points.append(dict(anchor=identifier(row['anchor'],'anchor'),x=integer(int(row['x']),'position'),
                           depth=integer(int(row['depth']),'machine depth',0,10000)))
    return points


def verify_program(shop,name,text):
    work = shop.get(name)
    desired = [{key:row[key] for key in ('anchor','x','depth')} for row in work['tool']]
    requested = read_program(text)
    count = max(len(desired),len(requested))
    changed = []
    for index in range(count):
        sent = requested[index] if index<len(requested) else None
        wanted = desired[index] if index<len(desired) else None
        if sent!=wanted:
            changed.append(dict(line=index+2,wanted=wanted,sent=sent))
    return dict(match=not changed,changes=changed,observed=len(requested),expected=len(desired),job=name)


def press_batches(shop,route,capacity):
    capacity = integer(capacity,'batch capacity',1,40000)
    pending = shop.listing(route,limit=500,state='issued')
    divisions = []
    current = []
    total = 0
    oversized = []
    for row in pending:
        count = len(shop.get(row['name'])['tool'])
        if count>capacity:
            oversized.append(row['name'])
            continue
        if count+total>capacity:
            divisions.append(dict(jobs=current,points=total))
            current,total = [],0
        current.append(row['name'])
        total += count
    if current:
        divisions.append(dict(jobs=current,points=total))
    return dict(route=route,capacity=capacity,batches=divisions,oversized=oversized)
