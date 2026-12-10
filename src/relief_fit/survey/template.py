"""Survey templates bind coordinates to named anchors and fabrication pieces."""

from dataclasses import dataclass
import re

NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')


def identifier(value, field):
    if not isinstance(value,str) or not NAME.fullmatch(value):
        raise ValueError(f'invalid {field}')
    return value


def integer(value, field, low=0, high=1000000):
    if type(value) is not int or not low<=value<=high:
        raise ValueError(f'{field} must be an integer in [{low}, {high}]')
    return value


@dataclass(frozen=True, slots=True)
class Anchor:
    name: str
    x: int

    def json(self):
        return dict(name=self.name,x=self.x)


@dataclass(frozen=True, slots=True)
class Route:
    name: str
    anchors: tuple
    pieces: tuple
    cord: str

    @classmethod
    def read(cls, obj):
        name = identifier(obj['name'],'route')
        cord = identifier(obj.get('cord','mm-tenths'),'depth unit')
        if cord != 'mm-tenths':
            raise ValueError('depth unit must be mm-tenths')
        if not isinstance(obj['anchors'],list) or not 2<=len(obj['anchors'])<=4096:
            raise ValueError('route must contain 2–4096 anchors')
        anchors = tuple(Anchor(identifier(row['name'],'anchor'),integer(row['x'],'x position')) for row in obj['anchors'])
        positions = {anchor.name:i for i,anchor in enumerate(anchors)}
        if len(positions)!=len(anchors) or any(a.x>=b.x for a,b in zip(anchors,anchors[1:])):
            raise ValueError('route anchors must have unique names and increasing coordinates')
        spans = []
        identities = set()
        if not isinstance(obj['pieces'],list) or not 1<=len(obj['pieces'])<=2048:
            raise ValueError('route needs 1–2048 pieces')
        for item in obj['pieces']:
            tile = identifier(item['name'],'piece')
            if tile in identities:
                raise ValueError('piece names must be unique')
            first,last = positions.get(item['first']),positions.get(item['last'])
            if first is None or last is None or first>=last:
                raise ValueError('piece must span at least two route anchors')
            identities.add(tile)
            spans.append((tile,first,last))
        spans.sort(key=lambda piece:piece[1])
        if spans[0][1]!=0 or spans[-1][2]!=len(anchors)-1:
            raise ValueError('piece layout must cover the whole route')
        if any(a[2]!=b[1] for a,b in zip(spans,spans[1:])):
            raise ValueError('adjacent pieces must meet at one anchor')
        return cls(name,anchors,tuple(spans),cord)

    def json(self):
        return dict(name=self.name,anchors=[item.json() for item in self.anchors],cord=self.cord,
                    pieces=[dict(name=key,first=self.anchors[a].name,last=self.anchors[b].name) for key,a,b in self.pieces])

    def window(self, piece):
        for key,first,last in self.pieces:
            if key==piece:
                return self.anchors[first:last+1]
        raise ValueError('unknown piece')

    def neighbors(self,piece):
        names = [row[0] for row in self.pieces]
        if piece not in names:
            raise ValueError('unknown piece')
        at = names.index(piece)
        return dict(left=names[at-1] if at>0 else None,right=names[at+1] if at+1<len(names) else None)

    def sketch(self):
        return dict(route=self.name,length=self.anchors[-1].x-self.anchors[0].x,unit=self.cord,
                    pieces=[dict(piece=key,first=self.anchors[a].x,last=self.anchors[b].x,anchors=b-a+1)
                            for key,a,b in self.pieces])
