from concurrent.futures import ThreadPoolExecutor, as_completed
from time import sleep
from os.path import exists as ext
from typing import Literal, overload
from urllib.parse import quote

import requests as rq
import urllib3
from bs4 import BeautifulSoup as bs

from book_struct import HmzedBook
from config import CONFIG, save_json, read_json, TProgressBar, makedir, succeeded

HEADER = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
                        'Chrome/138.0.0.0 Safari/537.36'}

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

MAX_WAORKERS = CONFIG["MAX_THREAD_WORKER"]
IRST = CONFIG["ILLUSTRATION_REQUEST_SLEEP_TIME"]
TRST = CONFIG["TEXT_REQUEST_SLEEP_TIME"]
PROXY_PORT = CONFIG["PROXY_PORT"]


def decode_add(address: str):
    encoded = quote(address, safe='/:')
    return encoded


class GetRq:
    def __init__(self, _url: str):
        self.url = _url

        self.response: rq.Response | None = None
        self.soup = None
        self.numname = ''
        self.copyright = False

    def request(self, gbk=False, proxy_port=-1) -> None:
        proxy = {'http': f'127.0.0.1:{proxy_port}', 'https': f'127.0.0.1:{proxy_port}'}
        if proxy_port == -1:
            proxy = None
        elif proxy_port == 0:
            proxy = {'http': '', 'https': ''}

        self.response = rq.get(url=self.url, headers=HEADER, proxies=proxy)
        if gbk:
            self.response.encoding = 'GBK'

    def book_page_parser(self):
        """
        To get NovelName, Author, Bunko, Genre, Description and NumName from book/*.htm page
        :return: None
        """
        self.soup = bs(self.response.text, 'html.parser')
        bs_content = self.soup.find('div', id='content')
        bs_all_b = bs_content.find_all('b')
        str_all_b = [i.text for i in bs_all_b]
        Genre: list[str] = []
        for i in str_all_b[1:]:
            if '作品Tags：' in i:
                Genre = i[7:].split(' ')
            if 'JAR电子书下载' in i:
                self.copyright = True

        str_head = self.soup.find('title').text.split(' - ')
        NovelName, Author, Bunko = str_head[:3]

        bs_des = bs_content.find_all('span', style='font-size:14px;')
        Description = bs_des[-1].text.replace('\r', '')

        self.numname = self.url.strip('/').split('/')[-1].split('.')[0]

        return NovelName, Author, Description, Genre, Bunko, self.copyright

    def index_page_parser(self):
        """
        To get Numname, AllNet and Allname from */index.htm
        :return: None
        """
        self.soup = bs(self.response.text, 'html.parser')
        dd = self.soup.find_all('td')
        allnet: list[list[str]] = []
        allname: list[list[str]] = []
        book = []
        titles = []
        for i in dd:
            i_class = i.get('class')
            i_text = i.text
            if i_class == ['vcss']:
                if not book:
                    book.append(i_text)
                    titles.append(i_text)
                    continue
                allnet.append(book)
                allname.append(titles)
                book = [i_text]
                titles = [i_text]
            if i_class == ['ccss'] and i_text != '\xa0':
                ia = i.find('a')
                book.append(ia.get('href'))
                titles.append(ia.text)
        if len(book) > 1:
            allnet.append(book)
            allname.append(titles)
        self.numname = self.url.strip('/').split('/')[-2]

        return allnet, allname

    def thumbrail_page_parser(self) -> bytes:
        """
        Check if thumbrail exists. If it does, return instantly; else, download the thumbrail.
        No need for address input.
        :return: bytes
        """
        self.numname = self.url.strip('/').split('/')[-2]
        return self.image_page_parser()

    def image_folder_page_parser(self, search=False) -> list[bytes] | int:
        self.soup = bs(self.response.text, 'html.parser')
        bs_allimg = self.soup.find_all('div', class_='divimage')
        img_net_list: list[str] = [i.find('a').get('href') for i in bs_allimg]
        if not img_net_list:
            if not search:
                print('No available images found!')
            return 42
        if search:
            print('Reachable picture exist, downloading...')
            prg = TProgressBar(len(img_net_list), 30, 'IG')
        with ThreadPoolExecutor(max_workers=MAX_WAORKERS) as executor:
            futures = [executor.submit(GetRq(i).run) for i in img_net_list]
            for i in futures:
                if search:
                    prg.next()
                i.result()

            return [i.result() for i in futures]

    def image_page_parser(self) -> bytes:
        return self.response.content

    def text_page_parser(self):
        self.soup = bs(self.response.text, 'html.parser')
        title = self.soup.find('div', id='title').text
        con_text = self.soup.find('div', id='content').get_text()
        con_text = con_text.strip()[38:-50].replace('\r\n\xa0\xa0\xa0\xa0', '')
        return f'{title}\n{con_text}'

    def book_node_parser(self) -> str:
        self.soup = bs(self.response.text, 'html.parser')
        return self.soup.text.replace('\r', '').replace('\n\n', '\n')

    def test_parser(self):
        self.soup = bs(self.response.text, 'html.parser')
        return self.soup.text

    @overload
    def run(self, _type: Literal['p']) -> bytes:
        ...

    @overload
    def run(self, _type: Literal['i']) -> tuple[list[list[str]], list[list[str]]]:
        ...

    @overload
    def run(self, _type: Literal['b']) -> tuple[str, str, str, list[str], str, bool]:
        ...

    @overload
    def run(self, _type: Literal['f']) -> list[bytes]:
        ...

    @overload
    def run(self, _type: Literal['t']) -> str:
        ...

    @overload
    def run(self, _type: Literal['m']) -> bytes:
        ...

    @overload
    def run(self, _type: Literal['w']) -> str:
        ...

    @overload
    def run(self, _type: Literal['o']) -> None:
        ...

    @overload
    def run(self, _type: Literal['test']) -> bs:
        ...

    @overload
    def run(self, _type: Literal['r']) -> bs:
        ...

    def run(self, _type: Literal['i', 'b', 'f', 't', 'p', 'm', 'w', 'o', 'r', 'test'] = 'p'):
        """
        Run the GetRq object, return the data as the type requests.
        """
        if PROXY_PORT == -1:
            self.request(True)
        if _type == 'p':
            if PROXY_PORT == 0:
                self.request(True)
            elif PROXY_PORT > 0:
                self.request(True, proxy_port=PROXY_PORT)
            sleep(IRST)
            return self.image_page_parser()
        if PROXY_PORT >= 0:
            self.request(gbk=True, proxy_port=PROXY_PORT)

        if _type == 'i':
            sleep(TRST)
            return self.index_page_parser()
        if _type == 'b':
            sleep(TRST)
            return self.book_page_parser()
        if _type == 'f':
            sleep(TRST)
            return self.image_folder_page_parser()
        if _type == 't':
            sleep(TRST)
            return self.text_page_parser()
        if _type == 'm':
            sleep(TRST)
            return self.thumbrail_page_parser()
        if _type == 'w':
            sleep(TRST)
            return self.book_node_parser()
        if _type == 'o':
            sleep(TRST)
            return self.soup
        if _type == 'test':
            sleep(TRST)
            return self.test_parser()
        if _type == 'r':
            sleep(TRST)
            return self.image_folder_page_parser(search=True)
        return None


def get_alllist(numname: str, typ: str = 'allnet'):
    alllist = GetRq(f'https://www.wenku8.cc/novel/{int(numname) // 1000}/{numname}/index.htm').run(_type='i')
    if typ == 'allnet':
        return alllist[0]
    elif typ == 'allname':
        return alllist[1]
    else:
        return alllist


@overload
def get_fullinfo(numname: str, return_type: Literal[0]) -> dict: ...


@overload
def get_fullinfo(numname: str, return_type: Literal[1]) -> HmzedBook: ...


def get_fullinfo(numname: str, return_type: Literal[0, 1]):
    """

    :param numname:
    :param return_type: 1 for hmzBook, 0 for dict.
    :return:
    """
    modl = numname[0] if len(numname) > 3 else '0'
    allnet, allname = GetRq(f'https://www.wenku8.cc/novel/{modl}/{numname}/index.htm').run('i')
    name, writer, descrp, genre, bunko, cy = GetRq(f'https://www.wenku8.cc/book/{numname}.htm').run('b')

    if not return_type:
        return {'numname': numname, 'name': name, 'writer': writer,
                'allnet': allnet, 'allname': allname, 'description': descrp,
                'genre': genre, 'bunko': bunko, 'copyright': cy, }

    return HmzedBook(numname=numname, name=name, writer=writer,
                     allnet=allnet, allname=allname, description=descrp)


def get_sample_spots(numname):
    r1 = rq.get(f'https://www.wenku8.cc/novel/{int(numname)//1000}/{numname}/index.htm', headers=HEADER)
    soup = bs(r1.content, 'html.parser')
    chaps = soup.find_all('td', class_='ccss')
    base_url = f'https://www.wenku8.cc/novel/{int(numname)//1000}/{numname}/'
    spots = []
    for i in chaps:
        a = i.find('a')
        if not a:
            continue
        chap_name = a.text
        if chap_name != '插图':
            continue
        chap_href = a.get('href')
        heml_num = int(chap_href.split('.')[0])
        if not chap_href:
            continue
        r2 = rq.get(base_url + chap_href, headers=HEADER)
        s2 = [i.find('a').get('href') for i in bs(r2.content, 'html.parser').find_all('div', class_='divimage')]
        res = [int(i.split('/')[-1].split('.')[0]) for i in s2]
        spots.append((heml_num, round(sum(res) / len(res), 1)))

    return spots


def save_samples(sample_list: list):
    cur_sam = read_json('NEW_samples.json')
    sample_list += cur_sam
    save_json('NEW_samples.json', sample_list)


# ================================================================================================
# from image_search.py (illustration search, ENABLE_ISF)
# ================================================================================================

BORDER_TOLERANCE = CONFIG['BORDER_TOLERANCE']
SEARCH_RANGE = CONFIG['SEARCH_RANGE']
RLM_NEIGHBOR_RANGE = CONFIG['RLM_NEIGHBOR_RANGE']

header = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 '
                  'Safari/537.36'}
DONE = False
BREAKPOINT = 0
INTERVAL = (22284, 27476, 103972, 105781)
pos = []
history = None


def _isf_history() -> dict:
    """Load ``srhistory.json`` on first use, i.e. only when the ISF is used."""
    global history
    if history is None:
        if not ext('srhistory.json'):
            save_json('srhistory.json', {}, 0)
        history = read_json('srhistory.json')
    return history


def rlm_line_fit(x, y, max_iter=50, tol=1e-8):
    n = len(x)

    def median(arr):
        sorted_arr = sorted(arr)
        m = len(sorted_arr)
        if m % 2 == 1:
            return sorted_arr[m // 2]
        else:
            return (sorted_arr[m // 2 - 1] + sorted_arr[m // 2]) / 2.0

    def mad_scale(residuals_):
        """中位数绝对偏差 * 1.4826"""
        med = median(residuals_)
        abs_dev = [abs(r - med) for r in residuals_]
        mad_val = median(abs_dev)
        if mad_val == 0:
            return 1e-10
        return mad_val * 1.4826

    def huber_weights(resid_std_, c=1.345):
        weights_ = []
        for r in resid_std_:
            r_abs = abs(r)
            weights_.append(1.0 if r_abs <= c else c / (r_abs * r_abs))
        return weights_

    def weighted_line_fit(x_, y_, weights_):
        n_ = len(x_)
        sum_w = sum(weights_)
        sum_wx = 0.0
        sum_wy = 0.0
        sum_wx2 = 0.0
        sum_wxy = 0.0

        for i in range(n_):
            w = weights_[i]
            xi = x_[i]
            yi = y_[i]
            sum_wx += w * xi
            sum_wy += w * yi
            sum_wx2 += w * xi * xi
            sum_wxy += w * xi * yi

        denom = sum_w * sum_wx2 - sum_wx * sum_wx

        if abs(denom) < 1e-15:
            b = 0.0
            a = sum_wy / sum_w if sum_w != 0 else 0.0
            return a, b

        b = (sum_w * sum_wxy - sum_wx * sum_wy) / denom
        a = (sum_wy - b * sum_wx) / sum_w
        return a, b

    def calc_residuals(x_, y_, slope_, intercept_):
        residuals_ = []
        for i in range(len(x_)):
            residuals_.append(y_[i] - (intercept_ + slope_ * x_[i]))
        return residuals_

    init_weights = [1.0] * n
    intercept, slope = weighted_line_fit(x, y, init_weights)
    residuals = calc_residuals(x, y, slope, intercept)
    scale = mad_scale(residuals)

    for iteration in range(max_iter):
        resid_std = [r / scale for r in residuals]

        weights = huber_weights(resid_std)

        new_intercept, new_slope = weighted_line_fit(x, y, weights)

        param_change = max(abs(new_intercept - intercept), abs(new_slope - slope))

        intercept, slope = new_intercept, new_slope
        residuals = calc_residuals(x, y, slope, intercept)
        scale = mad_scale(residuals)

        if param_change < tol:
            break

    return {
        'slope': slope,
        'intercept': intercept
    }


def save_history(html_num: int):
    global BREAKPOINT
    srhistory = _isf_history()
    srhistory[f'{html_num}'] = BREAKPOINT
    save_json('srhistory.json', srhistory, 0)


def save_history_on_exception(func):
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:  # NOQA
            save_history(kwargs.get('html_num', args[2]))
    return wrapper


def fillter(pots, barrier, loose=RLM_NEIGHBOR_RANGE):
    re = []
    le, ri = barrier - loose, barrier + loose
    for i in INTERVAL:
        if le < i < barrier:
            le = i
        if barrier < i < ri:
            ri = i

    for pot in pots:
        if le <= pot[0] <= ri:
            re.append(pot)
    return re


def fitting(num):
    global pos, history
    if not pos:
        pos = read_json('samples.json')
    dd = rlm_line_fit(*zip(*fillter(pos, num)))
    evaluation = num * dd['slope'] + dd['intercept']
    print([dd['slope'], dd['intercept']], '\n', f'Anticipation: {evaluation}')
    return evaluation


@save_history_on_exception
def check_crite(inpu, numname: str, html_num: int):
    global DONE, BREAKPOINT
    if DONE:
        return False
    print(inpu, end='/')
    url = f'https://pic.777743.xyz/{int(numname)//1000}/{numname}/{html_num}/{inpu}.jpg'
    r1 = rq.head(url, headers=header)
    sleep(0.05)
    BREAKPOINT += 1
    if r1:
        DONE = True
        return bool(r1)
    return False


@save_history_on_exception
def download_t(inpu, numname: str, html_num: int, adr):
    url = f'https://pic.777743.xyz/{int(numname)//1000}/{numname}/{html_num}/{inpu}.jpg'
    r1 = rq.get(url, headers=header)
    cont = r1.content
    if r1:
        with open(adr, 'wb') as f:
            f.write(cont)
        return True
    return False


@save_history_on_exception
def process_srh(anchor, numname: str, html_num: int, /, limits=SEARCH_RANGE):
    global history, BREAKPOINT
    depth = 0
    for i in range(1, 12):
        if 2**i * 2 >= 2*limits + 1:
            depth = i
            break

    BREAKPOINT = _isf_history().get(f'{html_num}', 0)
    if BREAKPOINT:
        print(f'Continue the search for {html_num} at the {BREAKPOINT}th attempt.')
    c = generate_sequence(depth)
    sequence = [int(round(anchor+(2*limits+1)*(i-0.5), 0)) for i in c][max(0, BREAKPOINT-10):]

    with ThreadPoolExecutor(max_workers=3) as executor:
        future_to_i = {executor.submit(check_crite, i, numname, html_num): i for i in sequence}

        for future in as_completed(future_to_i):
            if future.result():
                executor.shutdown(wait=False, cancel_futures=True)
                return future_to_i[future]

    return -1


def generate_sequence(depth: int):
    seq = [0, 1] + [i*0.003 for i in range(-5, 6) if i]

    for d in range(1, depth + 1):
        denominator = 2 ** d
        candidates = [k / denominator for k in range(1, denominator, 2)]
        candidates.sort(key=lambda x: (abs(x - 0.5), x))
        seq.extend(candidates)

    return seq


@save_history_on_exception
def search_for(numname: str, goal_folder='images/dt', html_num: int = 0, results=0):
    global DONE, history, BREAKPOINT
    trial = GetRq(f'https://www.wenku8.cc/novel/{int(numname)//1000}/{numname}/{html_num}.htm').run('r')
    if not isinstance(trial, int):
        makedir(goal_folder)
        for y, i in enumerate(trial):
            with open(f'{goal_folder}/{y + 1}.jpg', 'wb') as f:
                f.write(i)
        return True

    eva_num = fitting(html_num)
    result = results
    if not results:
        result = process_srh(int(round(eva_num, 0)), numname, html_num)

    srhistory = _isf_history()
    srhistory[f'{html_num}'] = BREAKPOINT
    save_json('srhistory.json', srhistory, 0)
    DONE = False
    if result == -1:
        print(1)
        return 'Failed'

    makedir(goal_folder)
    print('\nFirst Image Found!', result)
    download_t(result, numname, html_num=html_num, adr=f'{goal_folder}/{result}.jpg')
    imglist = [result]

    cur = result
    tolerance = BORDER_TOLERANCE
    while tolerance > 0:
        if not download_t(cur-1, numname, html_num=html_num, adr=f'{goal_folder}/{cur - 1}.jpg'):
            tolerance -= 1
            cur -= 1
            continue
        print(cur, end=' ')
        tolerance = BORDER_TOLERANCE
        imglist.append(cur-1)
        cur -= 1

    cur = result
    tolerance = BORDER_TOLERANCE
    while tolerance > 0:
        if not download_t(cur + 1, numname, html_num=html_num, adr=f'{goal_folder}/{cur + 1}.jpg'):
            tolerance -= 1
            cur += 1
            continue
        print(cur, end=' ')
        tolerance = BORDER_TOLERANCE
        imglist.append(cur + 1)
        cur += 1

    imglist.sort()
    print('\n', imglist)
    succeeded()
    return imglist
