"""Small reproducible transcripts for the press and survey workflow."""

from random import Random

from ..solver import fit
from ..survey import Reading, Route
from ..weights import collapse, combine_buckets


def fixture():
    route = dict(name='hall', anchors=[dict(name=key,x=i*25) for i,key in enumerate('ABCD')],
                 pieces=[dict(name='west',first='A',last='B'),dict(name='east',first='B',last='D')])
    observations = [dict(id=f'obs{key}',anchor=key,depth=depth,weight=1) for key,depth in zip('ABCD',[0,2,6,8])]
    return route,observations


def demo(call):
    route,points = fixture()
    call('/routes/define',route)
    call('/survey/import',dict(route='hall',source='west-normal',rows=points[:2]))
    call('/survey/import',dict(route='hall',source='east-normal',rows=points[1:]))
    finished = []
    for piece in ('west','east'):
        name = 'normal-'+piece
        job = 'press-'+piece
        call('/fit/save',dict(name=name,route='hall',piece=piece,source=piece+'-normal'))
        call('/work/issue',dict(name=job,candidate=name))
        call('/work/produce',dict(name=job))
        payload = call('/work/download',dict(name=job))
        installed = call('/work/install',dict(name=job))
        finished.append(dict(payload=payload,installed=installed))
    return dict(outputs=finished,joined=call('/map/seams',dict(route='hall')))


def generate(count,seed):
    if type(count) is not int or not 1<=count<=20000:
        raise ValueError('count must be 1–20000')
    random = Random(seed)
    size = min(count+1,80)
    names = [f'x{i:02d}' for i in range(size)]
    anchors = [dict(name=name,x=i*10) for i,name in enumerate(names)]
    route = Route.read(dict(name='generated',anchors=anchors,pieces=[dict(name='strip',first=names[0],last=names[-1])]))
    rows = [Reading(f'check{i}',key,i*25,1,'initial') for i,key in enumerate(names)]
    for index in range(count):
        target = random.randrange(len(names))
        height = max(0, target*25+random.randint(-100,100))
        rows.append(Reading(f'r{index}',names[target],height,random.randint(0,7),'survey'))
    return route,rows


def partitions(rows,width):
    if type(width) is not int or width<=0:
        raise ValueError('partition width must be a positive integer')
    return [rows[first:first+width] for first in range(0,len(rows),width)]


def fuzz(count,trials,seed):
    if type(trials) is not int or not 1<=trials<=150:
        raise ValueError('trials must be 1–150')
    route,rows = generate(count,seed)
    mass = collapse(route.anchors,rows)
    control = fit(route.anchors,mass)
    outcomes = []
    random = Random(seed+1)
    for trial in range(trials):
        arranged = list(rows)
        random.shuffle(arranged)
        width = random.randrange(1,min(len(rows),97)+1)
        batches = partitions(arranged,width)
        merged = collapse(route.anchors,[])
        for batch in batches:
            merged = combine_buckets(merged,collapse(route.anchors,batch))
        result = fit(route.anchors,merged)
        outcomes.append(dict(trial=trial,width=width,windows=len(batches),same_moments=mass==merged,same_fit=control==result))
    return dict(seed=seed,rows=len(rows),trials=trials,passed=sum(row['same_fit'] and row['same_moments'] for row in outcomes),cases=outcomes)


def station_load(count,seed,window):
    route,rows = generate(count,seed)
    grouped = partitions(rows,window)
    full = collapse(route.anchors,rows)
    missing = []
    sums = 0
    for index,part in enumerate(grouped):
        data = collapse(route.anchors,part)
        absent = [anchor for anchor,mass in data.items() if mass.weight==0]
        missing.append(dict(index=index,rows=len(part),missing=len(absent),first_absent=absent[0] if absent else None))
        sums += sum(mass.weight for mass in data.values())
    control = sum(mass.weight for mass in full.values())
    return dict(total_weight=sums,verified=sums==control,windows=missing,anchors=len(full))
