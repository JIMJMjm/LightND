from dataclasses import dataclass, field

from typing_extensions import overload

from config import save_json, CONFIG, confirm_name


class Book:
    def __init__(self, *, numname: str, name: str, writer: str):
        self.name = confirm_name(name)
        self.numname = numname
        self.writer = writer

    def __str__(self):
        return f'{self.numname}-{self.writer}-{self.name}'

    def __repr__(self):
        return f'{self.numname}-{self.writer}-{self.name}'

    def __eq__(self, other):
        return self.numname == other.numname

    def hasSameName(self, other: 'Book'):
        return self.name == other.name

    def __contains__(self, item):
        return self.numname == item or self.name == item or self.writer == item

    def strictlyEqual(self, other: 'Book'):
        return self.numname == other.numname and self.writer == other.writer and self.name == other.name

    def __hash__(self):
        return hash(self.numname)


@dataclass
class BookLuxury:
    prg: list = field(default_factory=list)
    rtg: dict = field(default_factory=dict)
    fav: int = 0
    lck: int = 0

    def __bool__(self):
        return bool(self.prg) or bool(self.rtg) or bool(self.fav) or bool(self.lck)

    def toDict(self):
        return {
            'prg': self.prg,
            'rtg': self.rtg,
            'fav': self.fav,
            'lck': self.lck
        }

    def __hash__(self):
        return hash(tuple(self.prg))


def rating_entry(value) -> tuple:
    """Return ``(score, weight)`` for one luxury rating value.

    Since the weighted rating system volumes store ``[score, weight]``; older
    data (and imported RMZ files) store a plain score, which counts as weight 1.
    """
    if isinstance(value, (list, tuple)):
        return value[0], value[1]
    return value, 1


def average_rating(rtg: dict) -> float:
    """Weighted average of a luxury rating dict; 0.0 when nothing is rated."""
    if not rtg:
        return 0.0
    if all(isinstance(v, (list, tuple)) for v in rtg.values()):
        total_weight = sum(v[1] for v in rtg.values())
        if not total_weight:
            return 0.0
        return sum(v[0] * v[1] for v in rtg.values()) / total_weight
    if any(isinstance(v, (list, tuple)) for v in rtg.values()):
        total_weight = sum(rating_entry(v)[1] for v in rtg.values())
        if not total_weight:
            return 0.0
        return sum(rating_entry(v)[0] * rating_entry(v)[1] for v in rtg.values()) / total_weight
    return sum(rtg.values()) / len(rtg)


# ``BankedBook`` fields addressable by name or by legacy tuple index.
BANK_ITEM_FIELDS = {
    'numname': 'numname', 0: 'numname',
    'name': 'name', 1: 'name',
    'writer': 'writer', 2: 'writer',
    'bunko': 'bunko', 3: 'bunko',
    'genre': 'genre', 4: 'genre',
    'addtime': 'addtime', 5: 'addtime',
}


class BankedBook(Book):
    @overload
    def __init__(self, *, numname, name, writer,
                 bunko: str, genre: list[str], addtime: int, lux: dict | None, directory=''): ...

    @overload
    def __init__(self, *, numname, name, writer,
                 bunko: str, genre: list[str], addtime: int, lux: BookLuxury, directory=''): ...

    def __init__(self, *, numname, name, writer,
                 bunko: str, genre: list[str], addtime: int, lux: BookLuxury | dict,
                 directory=''):
        """
        The book data to be stored in ``book.json``
        :param bunko:
        :param genre:
        :param addtime: The addtime of the book
        :param lux: Luxury data. Input as dict or BookLuxury.
        :param directory: The directory ``{{numname}}.hmz`` is at.
        """
        super().__init__(numname=numname, name=name, writer=writer)
        self.bunko = bunko
        self.genre = genre
        self.addtime = addtime
        if lux is None:
            lux = {}
        if isinstance(lux, BookLuxury):
            self.lux = lux
        else:
            self.lux = BookLuxury(**lux)

        if not directory:
            directory = CONFIG['BANK_PATH']
        self.directory = directory

    def toDict(self):
        return {
            'numname': self.numname,
            'name': self.name,
            'writer': self.writer,
            'bunko': self.bunko,
            'genre': self.genre,
            'addtime': self.addtime,
            'lux': {} if not self.lux and CONFIG['SIMPLE_BANK_FILE'] else self.lux.toDict(),
            'directory': '' if self.directory == CONFIG['BANK_PATH'] and CONFIG['SIMPLE_BANK_FILE'] else self.directory
        }

    def __getitem__(self, item: str | int):
        try:
            field = BANK_ITEM_FIELDS.get(item)
        except TypeError:  # unhashable item: report it like any other invalid key
            field = None
        if field is not None:
            return getattr(self, field)
        print('Invalid book item:', item)
        return None


class HmzedBook(Book):
    def __init__(self, *, numname, name, writer,
                 allnet, allname, description=''):
        super().__init__(numname=numname, name=name, writer=writer)
        self.allnet = allnet
        self.allname = allname
        self.description = description

    def toDict(self):
        return {
            'numname': self.numname,
            'name': self.name,
            'writer': self.writer,
            'allnet': self.allnet,
            'allname': self.allname,
            'description': self.description,
        }

    def save_at(self, directory: str) -> None:
        save_json(directory, self.toDict())


if __name__ == '__main__':
    a = Book(numname='11', writer='123', name='2211')
    bank = [Book(numname='11', writer='123', name='2211'), Book(numname='12', writer='321', name='2222')]
    bank[1].numname = '1'
    print(bank)
