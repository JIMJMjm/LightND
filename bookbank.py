import json
from concurrent.futures.thread import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache
from operator import eq as _eq, ge as _ge, gt as _gt, le as _le, lt as _lt
from os import listdir as ldr, stat as ost
from os.path import abspath as abp, exists as ext, getctime as gct
from re import compile as rcompile
from time import mktime as mkt, sleep
from typing import Literal

from pypinyin import slug

from book_struct import BankedBook, BookLuxury, HmzedBook, average_rating
from config import CONFIG, confirm_name, read_json, find_hmz, save_json, makedir, modify_global_settings
from netwk import get_fullinfo

BANK_PATH = CONFIG['BANK_PATH']
RMZ_EXPORT_PATH = CONFIG['RMZ_EXPORT_PATH']
RMZ_FILENAME_FORMAT = CONFIG['RMZ_FILENAME_FORMAT']
RMZ_FILENAME_SUFFIX = CONFIG['RMZ_FILENAME_SUFFIX']
SIMPLE_BANK_FILE = CONFIG['SIMPLE_BANK_FILE']
ADVANCED_SEARCH_TRIGGER = CONFIG['ADVANCED_SEARCH_TRIGGER']
ENABLE_BANK = CONFIG['ENABLE_BANK']
BANK_UPDATE = CONFIG['BANK_UPDATE']
HMZ_UPDATE = CONFIG['HMZ_UPDATE']

# Operators accepted by the advanced search syntax (see ``parse_srh_unit``).
SRH_COMPARATORS = {'>=': _ge, '<=': _le, '==': _eq, '>': _gt, '<': _lt}
# ``%TAG%`` placeholders used by RMZ filename templates.
RMZ_TAG_PATTERN = rcompile(r'^([A-Z]+)(?:\[(-?\d+)\])?$')

makedir('novel')


def getCreateTime(file: str, return_type: Literal[0, 1] = 1):
    """

    :param file:
    :param return_type: 1 for int time stamp; 0 for time string.
    :return:
    """
    if return_type == 1:
        return int(gct(file))
    return datetime.fromtimestamp(getCreateTime(file)).strftime("%Y/%m/%d %H:%M:%S")


def getTimeStampFromString(timestr: str) -> int:
    big = timestr.split(' ')
    ymd = [int(i) for i in big[0].split('/')]
    hms = [int(i) for i in big[1].split(':')]
    time_tpl = (*ymd, *hms, 0, 0, 0)
    return int(mkt(time_tpl))  # NOQA


def getTimeStringFromStamp(timestamp: int | float) -> str:
    return datetime.fromtimestamp(timestamp).strftime("%Y/%m/%d %H:%M:%S")


def generate_book_bank():
    folders = [item for item in ldr(BANK_PATH) if '.' not in item]
    pre_books = []
    for item in folders:
        folder_path = f'{BANK_PATH}/{item}'
        hmz_file = find_hmz(folder_path)
        if hmz_file is not None:
            pre_books.append(read_hmz_par(f'{folder_path}/{hmz_file}'))
    save_as_bank(pre_books)


_BANK_CACHE = None


def _bank_signature():
    info = ost('bank.json')
    return abp('bank.json'), info.st_mtime_ns, info.st_size


def read_bank_file():
    global _BANK_CACHE
    if not ext('bank.json'):
        generate_book_bank()
    signature = _bank_signature()
    if _BANK_CACHE is not None and _BANK_CACHE[0] == signature:
        return list(_BANK_CACHE[1])
    bookbank = read_json('bank.json')
    newbookbank = [BankedBook(**i) for i in bookbank]
    _BANK_CACHE = (signature, newbookbank)
    return list(newbookbank)


def update_hmz(hmzpath):
    numname = hmzpath[:-4].split('/')[-1]
    print(f"Update Required! Auto updating {numname}...")
    hmzbook = get_fullinfo(numname, return_type=1)
    hmzbook.save_at(hmzpath)
    print("Updated!")
    sleep(0.2)
    return hmzbook


def read_hmz_par(hmzpath: str, force_refresh=False, init=False) -> HmzedBook:
    if not force_refresh and HMZFILES.get(hmzpath) is not None:
        return HMZFILES[hmzpath]

    if not ext(hmzpath):
        hmzbook = update_hmz(hmzpath)
        update_hmzfiles(hmzpath, hmzbook)
        return hmzbook

    hmzedfile = read_json(hmzpath)
    try:
        hmzedbook = HmzedBook(**hmzedfile)
    except Exception as e:
        print(e)
        hmzedbook = update_hmz(hmzpath)
        return hmzedbook

    if not init:
        update_hmzfiles(hmzpath, hmzedbook)
    return hmzedbook


def save_as_bank(bank: list[BankedBook]):
    global _BANK_CACHE
    # The file is about to change; the next read must parse it again.
    _BANK_CACHE = None
    bank_dict = [i.toDict() for i in bank]
    return save_json('bank.json', bank_dict, format_=1 - SIMPLE_BANK_FILE)


def read_file_as_bank(filename):
    bookbank = read_json(filename)
    newbookbank = [BankedBook(**i) for i in bookbank]
    return newbookbank


def get_global_hmzfiles():
    bank = read_bank_file()
    if not bank:
        return {}
    with ThreadPoolExecutor(max_workers=min(len(bank), 16)) as executor:
        futures = []
        for b in bank:
            path = f'{b.directory}/{b.name}/{b.numname}.hmz'
            ft = executor.submit(read_hmz_par, path, force_refresh=True, init=True)
            futures.append((path, ft))
    return {i[0]: i[1].result() for i in futures}


def getBookFromNumname(numname: str) -> BankedBook | None:
    bank = read_bank_file()
    for i in bank:
        if numname == i.numname:
            return i
    print('Book not found!')
    return None


def add_to_bank(new_book: BankedBook, force_cover: bool = False):
    """
    Add a new book to bank.
    If a book has changed its name, all luxury info will be deleted.
    :param force_cover:
    :param new_book: 'BankedBook'
    :return:
    """
    bank = read_bank_file()
    for i in bank:
        if i.name == new_book.name:
            if not force_cover:
                return 0
            bank.remove(i)
            break
        if i == new_book:
            print(f'Bookname of {i.numname} changed from {i.name} to {new_book.name}, Luxury info will be auto saved '
                  f'as rmz and deleted from bank.')
            save_as_rmz(1, i.toDict(), RMZ_EXPORT_PATH)
            bank.remove(i)
            break

    if new_book.directory == BANK_PATH and SIMPLE_BANK_FILE:
        new_book.directory = ''

    bank.append(new_book)
    save_as_bank(bank)
    return 0


def filter_bank(constraint: tuple[str, str]):
    """
    To get specific book object from bw_list.
    :param constraint: tuple[order, item], as the {item} of the {order}.
    :return: bookbank-like object
    """
    order, item = constraint
    bank = read_bank_file()
    return [i for i in bank if item == i[order]]


def filter_bw(constraint: tuple, bw_list: list) -> list:
    """
    To get specific book object from bw_list.
    :param bw_list: list[bookwidget].
    :param constraint: tuple[order, item], as the {item} of the {order}.
    :return: list[bookwidget]
    """
    if not constraint or not constraint[1]:
        return bw_list
    order, item = constraint
    return [i for i in bw_list if item in i.bankinfo[order]]


def filter_liked_bw(liked: int, bw_list: list) -> list:
    if liked is None:
        return bw_list

    rt = []
    for i in bw_list:
        if i.bankinfo.lux.fav and liked == 1:
            rt.append(i)
        if not i.bankinfo.lux.fav and liked == 2:
            rt.append(i)
    return rt


@lru_cache(maxsize=4096)
def slug_sort_key(name: str) -> str:
    """Pinyin sort key. Bank pages are re-sorted on every filter, so cache it."""
    return slug(name, separator='')


def order_bank(constraint: tuple, bank: list['BankedBook'] = None):
    """
    To order the bw_list as constraint ordered.
    :param bank: the bw_list-like object to order, whole bookbank by default.
    :param constraint: tuple[order, sgn], point out the order. 'sgn' indicates the start with "+" and "-".
    :return:
    """
    if bank is None:
        bank = read_bank_file()

    order = constraint[0]
    sgn = True if constraint[1] == '-' else False

    def get_avg_rtg(bankinfo):
        return average_rating(bankinfo.lux.rtg)

    if not order or order == 3:
        return sorted(bank, key=lambda bk: (int(bk.numname), bk.name), reverse=sgn)
    elif order == 1:
        return sorted(bank, key=lambda bk: (slug_sort_key(bk.name), int(bk.numname)), reverse=sgn)
    elif order == -1:
        return sorted(bank, key=get_avg_rtg, reverse=sgn)
    else:
        return sorted(bank, key=lambda bk: (bk[order], int(bk.numname)), reverse=sgn)


def order_bw(constraint: tuple | None, bw_list: list) -> list:
    """
    To order the bank as constraint ordered.
    :param bw_list: the bank-like object to order, whole bookbank by default.
    :param constraint: tuple[order, sgn], point out the order. 'sgn' indicates the start with "+" and "-".
    :return: Ordered bw_list.
    """
    if not bw_list:
        return []
    if constraint is None:
        return bw_list

    def get_avg_rtg(bw):
        return average_rating(bw.bankinfo.lux.rtg)

    order = constraint[0]
    sgn = not constraint[1]

    if order == 0:
        return sorted(bw_list, key=lambda bk: (int(bk.bankinfo.numname), bk.bankinfo.name), reverse=sgn)
    elif order == 1:
        return sorted(bw_list, key=lambda bk: (slug_sort_key(bk.bankinfo.name), int(bk.bankinfo.numname)),
                      reverse=sgn)
    elif order == 2:
        return sorted(bw_list, key=lambda bk: (int(bk.bankinfo.addtime), bk.bankinfo.name), reverse=sgn)
    elif order == -1:
        return sorted(bw_list, key=get_avg_rtg, reverse=sgn)
    else:
        return sorted(bw_list, key=lambda bk: (bk.bankinfo[order], int(bk.bankinfo.numname)), reverse=sgn)


def parse_srh_unit(unit_str: str) -> tuple | str:
    for symbol in ('>=', '<=', '=', '>', '<'):
        if symbol in unit_str:
            break
    else:
        return unit_str

    cons_pair = unit_str.split(symbol)[:2] + ['==' if symbol == '=' else symbol]
    key = cons_pair[0].strip().lower()
    compare = cons_pair[-1]

    if key == 'liked':
        try:
            value = int(cons_pair[1].strip())
        except ValueError:
            return unit_str
        if value == 0 or value == 1:
            return 'liked', value, compare
        return unit_str

    if key in ('bunko', 'writer', 'tag') and compare == '==':
        return key, cons_pair[1], compare

    if key in ('numname', 'star'):
        convert = int if key == 'numname' else float
        try:
            value = convert(cons_pair[1].strip())
        except ValueError:
            return unit_str
        return key, value, compare

    return unit_str


def search_bank(keyword: str = '', bank=None):
    if not bank:
        return []
    rett = []
    lazy_info = [i[0] + slug(i[1] + i[2], separator='') for i in bank]
    for y, i in enumerate(bank):
        if keyword in lazy_info[y]:
            rett.append(i)
    return rett


def numname_literal(numname):
    """Numeric value of a numname as the former inline ``eval`` produced it.

    Book numbers are plain decimal strings; anything else keeps the legacy
    Python-literal semantics (including its exceptions).
    """
    if isinstance(numname, str):
        if numname.isascii() and numname.isdigit() and not (len(numname) > 1 and numname[0] == '0'):
            return int(numname)
        return eval(numname)
    return numname


def search_value(bk, field):
    """Value compared by the advanced search for a numeric field."""
    if field == 'numname':
        return numname_literal(bk.bankinfo.numname)
    if field == 'star':
        return round(average_rating(bk.lux_info.rtg), 0)
    return bk.bankinfo.lux.fav


def search_bw(keyword: str = '', bw_list=None):
    if not bw_list:
        return []

    if not keyword.startswith(ADVANCED_SEARCH_TRIGGER):
        return [i for i in bw_list if keyword in i.search_str]

    keyword = keyword[len(ADVANCED_SEARCH_TRIGGER):]

    params_ = []
    keywords = []
    for unit in keyword.split(' '):
        uts = parse_srh_unit(unit)
        if isinstance(uts, tuple):
            params_.append(uts)
            continue
        keywords.append(unit)

    for field, value, symbol in params_:
        if field == 'tag':
            field = 'genre'
        if field in ('genre', 'bunko', 'writer'):
            bw_list = [bk for bk in bw_list if value in getattr(bk.bankinfo, field)]
            continue
        compare = SRH_COMPARATORS[symbol]
        bw_list = [bk for bk in bw_list if compare(search_value(bk, field), value)]

    joined = ' '.join(keywords)
    return [i for i in bw_list if joined in i.search_str]


def get_all_info():
    bank = read_bank_file()
    pre_g = []
    pre_b = []
    for i in bank:
        pre_g += i['genre']
        pre_b.append(i['bunko'])
    return sorted(list(set(pre_g))), sorted(list(set(pre_b)))


def refresh_hmz():
    bank = read_bank_file()
    for i in bank:
        hmzpath = f'{i.directory}/{i.name}/{i.numname}.hmz'
        hmzinfo = read_json(hmzpath)
        HMZ_parser(hmzinfo, save=hmzpath)


class HMZ_parser:
    def __init__(self, hmzinfo: dict, save: str | Literal[False] = False):
        self.hmzinfo = hmzinfo
        if hmzinfo.get('discription'):
            version = 0
        elif hmzinfo.get('description'):
            version = 1
        else:
            version = -1

        self.version = version
        self.result = self.parse()
        if save is not False:
            self.result.save_at(save)

    def parse(self):
        if self.version == 0:
            return HmzedBook(numname=self.hmzinfo['numname'], name=self.hmzinfo['name'], writer=self.hmzinfo['writer'],
                             allname=self.hmzinfo['allname'], allnet=self.hmzinfo['allnet'],
                             description=self.hmzinfo['discription'])
        if self.version == 1:
            return HmzedBook(numname=self.hmzinfo['numname'], name=self.hmzinfo['name'], writer=self.hmzinfo['writer'],
                             allname=self.hmzinfo['allname'], allnet=self.hmzinfo['allnet'],
                             description=self.hmzinfo['description'])
        return 0


class BANK_parser:
    def __init__(self, bank: list, save: bool = False):
        self.bank = bank

        if not bank:
            self.result = []
            if save:
                save_as_bank([])
            return

        book1 = self.bank[0]
        version = -1
        if isinstance(book1, list):
            version = 0
        if isinstance(book1, dict):
            version = 1
            if not book1.get('lux'):
                version = -1

        self.version = version
        self.result = self.parse()
        if save:
            save_as_bank(self.result)

    def parse(self):
        if not self.bank:
            return []
        if self.version == 0:
            banked_list = []
            for i in self.bank:
                if len(i) < 6:
                    new_lux = BookLuxury()
                else:
                    new_lux = i[5]
                    new_lux['lck'] = getTimeStampFromString(new_lux['lck']) if new_lux['lck'] else None
                    new_lux = BookLuxury(**new_lux)

                new_book = BankedBook(numname=i[0], name=i[1], writer=i[2], genre=i[3], bunko=i[4], lux=new_lux,
                                      addtime=getCreateTime(f'{BANK_PATH}/{confirm_name(i[1])}/{i[0]}.hmz'),
                                      directory=f"{BANK_PATH}")
                banked_list.append(new_book)
            return banked_list

        if self.version == 1:
            banked_list = []
            for i in self.bank:
                rtg = i['lux']['rtg']
                if not rtg:
                    continue
                if isinstance(next(iter(rtg.values())), list):
                    self.version = 2
                    break
            for i in self.bank:
                if self.version == 2:
                    break
                rtg = i['lux']['rtg']
                i['lux']['rtg'] = {k: [v, 1] for k, v in rtg.items()}
                banked_list.append(BankedBook(**i))
            return banked_list

        return []


def update():
    if BANK_UPDATE:
        BANK_parser(read_json('bank.json'), save=True)
        CONFIG['BANK_UPDATE'] = False
        modify_global_settings(CONFIG)
    if HMZ_UPDATE:
        refresh_hmz()
        CONFIG['HMZ_UPDATE'] = False
        modify_global_settings(CONFIG)


update()
HMZFILES = get_global_hmzfiles()


def update_hmzfiles(path=None, hmzbook=None):
    global HMZFILES
    if path:
        HMZFILES[path] = hmzbook
        return
    HMZFILES = get_global_hmzfiles()


def remove_from_bank(numname: str) -> bool:
    """Remove a book from bank.json by numname. Returns True if removed."""
    bank = read_bank_file()
    for i, book in enumerate(bank):
        if book.numname == numname:
            bank.pop(i)
            save_as_bank(bank)
            return True
    return False


def delete_book_files(book: BankedBook) -> bool:
    """Delete a book's directory and thumbnail from disk."""
    from shutil import rmtree
    book_dir = f'{book.directory}/{confirm_name(book.name)}'
    thumbnail = f'images/thumbnails/{book.numname}.jpg'
    deleted = False
    if ext(book_dir):
        rmtree(book_dir)
        deleted = True
    if ext(thumbnail):
        from os import remove as rm
        rm(thumbnail)
        deleted = True
    return deleted


def compare_banks(old_bank: list[BankedBook], new_bank_data: list[BankedBook]) -> tuple[list, list]:
    """Compare two bank lists by numname. Returns (added_dicts, removed_BankedBooks)."""
    old_names = set(old_bank)
    new_names = set(new_bank_data)
    added = new_names - old_names
    removed = old_names - new_names
    return added, removed


# ================================================================================================
# from prg_export.py (RMZ export / import)
# ================================================================================================

def tag_replace(tag: str, _data: BankedBook):
    mrt = RMZ_TAG_PATTERN.match(tag)
    if not mrt:
        return ''
    match_list = [mrt.group(1), None if mrt.group(2) is None else int(mrt.group(2))]
    match match_list:
        case ['TMSTAMP', num]:
            string = str(int(datetime.now().timestamp()))
        case ['NUMNAME', num]:
            string = _data.numname
        case ['BKNAME', num]:
            string = _data.name
        case ['DATETIME', num]:
            string = datetime.now().strftime("%Y_%m_%d_%H_%M_%S")
        case _:
            return ''

    return string if num is None else string[:num] if num > 0 else string[num:]


def parse_rmz_format(_format: str, _data: BankedBook) -> str:
    parts = []
    cursor = 0
    while True:
        start = _format.find('%', cursor)
        if start < 0:
            parts.append(_format[cursor:])
            return ''.join(parts)
        end = _format.find('%', start + 1)
        parts.append(_format[cursor:start])
        if end < 0:
            # Unterminated tag: everything after the opening '%' is discarded.
            return ''.join(parts)
        temp = _format[start + 1:end]
        replacement = tag_replace(temp, _data)
        parts.append(f'%{temp}%' if not replacement else replacement)
        cursor = end + 1


def save_as_rmz(_type: Literal[1, 2, 3], _data: BankedBook, path, filename: str = None) -> str:
    """
    Export bank data as (.rmz) files. Numname and name must be given.
    :param path: the path data exported to.
    :param filename: the rmz filename. Default is int(time() * 1000)
    :param _type: indicate the type of data received.
                  1 -> whole bank entry; 2 -> luxury data; 3 -> 'prg' and 'rtg' data.
    :param _data: data to be exported.
    :return: None.
    """
    if filename is None:
        filename = str(int(datetime.now().timestamp()))
    filename = parse_rmz_format(filename, _data)

    suffix = 0
    pfilename = filename

    while ext(f'{path}/{pfilename}.rmz'):
        suffix += 1
        pfilename = f'{filename}{RMZ_FILENAME_SUFFIX.replace("%NUM%", f'{suffix}')}'

    type_byte = None
    if _type == 1:
        type_byte = b'BANK'
    if _type == 2:
        type_byte = b'LUXU'
    if _type == 3:
        type_byte = b'PRRT'
    with open(f'{path}/{pfilename}.rmz', 'wb') as f:
        f.write(b'RHMZ')
        f.write(type_byte)
        f.write(json.dumps(_data.toDict()).encode('utf-8'))
    return filename


def read_from_rmz(filename) -> tuple[list, int]:
    _type = 0
    with open(filename, 'rb') as f:
        f.read(4)
        tp = f.read(4)
        if tp == b'BANK':
            _type = 1
        if tp == b'LUXU':
            _type = 2
        if tp == b'PRRT':
            _type = 3
        content = f.read().decode('utf-8')
    return json.loads(content), _type


if __name__ == '__main__':
    if CONFIG['HMZ_UPDATE']:
        refresh_hmz()
