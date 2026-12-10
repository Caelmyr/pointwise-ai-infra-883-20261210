"""Read validated survey measurements and retain the original observation IDs."""

import csv
from dataclasses import asdict, dataclass
import io

from .template import identifier, integer


@dataclass(frozen=True, slots=True)
class Reading:
    id: str
    anchor: str
    depth: int
    weight: int
    pass_name: str

    @classmethod
    def read(cls,row):
        if not isinstance(row,dict):
            raise ValueError('reading must be an object')
        return cls(identifier(row['id'],'observation'),identifier(row['anchor'],'anchor'),
                   integer(row['depth'],'depth',0,5000),integer(row.get('weight',1),'weight',0,10000),
                   identifier(row.get('pass_name','main'),'pass'))

    def json(self):
        return asdict(self)


def csv_read(text):
    if not isinstance(text,str) or len(text)>1048576:
        raise ValueError('CSV text exceeds 1 MiB')
    rows = csv.DictReader(io.StringIO(text,newline=''))
    mandatory = {'id','anchor','depth','weight','pass_name'}
    if not rows.fieldnames or set(rows.fieldnames)!=mandatory or len(rows.fieldnames)!=len(mandatory):
        raise ValueError('CSV requires id,anchor,depth,weight,pass_name')
    parsed = []
    for n,row in enumerate(rows,2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f'irregular CSV shape on line {n}')
        try:
            reading = Reading.read(row | dict(depth=int(row['depth']),weight=int(row['weight'])))
        except ValueError as exc:
            raise ValueError(f'CSV line {n}: {exc}') from exc
        parsed.append(reading.json())
    return parsed


def read_batch(route, values):
    if not isinstance(values,list) or not 1<=len(values)<=20000:
        raise ValueError('survey window needs 1–20000 readings')
    names = {anchor.name for anchor in route.anchors}
    rows = list(map(Reading.read,values))
    for row in rows:
        if row.anchor not in names:
            raise ValueError(f'{row.anchor} is outside the route template')
    return rows


def pass_summary(readings):
    groups = {}
    for sample in readings:
        acc = groups.setdefault(sample.pass_name,dict(rows=0,anchors=set(),minimum=sample.depth,
                                                      maximum=sample.depth,zero_weight=0))
        acc['rows'] += 1
        acc['anchors'].add(sample.anchor)
        acc['minimum'] = min(acc['minimum'],sample.depth)
        acc['maximum'] = max(acc['maximum'],sample.depth)
        acc['zero_weight'] += sample.weight==0
    return [dict(pass_name=key,**(group | dict(anchors=sorted(group['anchors'])))) for key,group in sorted(groups.items())]


def write_csv(rows):
    writer = io.StringIO(newline='')
    columns = ['id','anchor','depth','weight','pass_name']
    out = csv.DictWriter(writer,fieldnames=columns,lineterminator='\n')
    out.writeheader()
    out.writerows(row.json() for row in rows)
    return writer.getvalue()
