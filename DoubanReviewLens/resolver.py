"""Resolve regional titles against public Netflix metadata and Douban movie search."""
import re, unicodedata, sys, shutil
from urllib.parse import urlparse, parse_qs, urlencode
from functools import lru_cache
import requests
from bs4 import BeautifulSoup

def tidy(s):
    return ' '.join(unicodedata.normalize('NFKC',s).strip('《》“”" ').split())

def key(s):
    return re.sub(r'[\W_]+','',tidy(s).casefold())

def subject(link):
    u=urlparse(link)
    if u.hostname in ('www.douban.com','movie.douban.com') and u.path.startswith('/link'):
        u=urlparse(parse_qs(u.query).get('url',[''])[0])
    if u.hostname not in ('movie.douban.com','m.douban.com'):return None
    match=re.fullmatch(r'/(?:movie/|tv/)?subject/(\d{1,12})(?:/.*)?',u.path)
    return match[1] if match else None

@lru_cache(maxsize=256)
def english(nid):
    if not re.fullmatch(r'\d{5,12}',nid):return ''
    r=requests.get('https://www.netflix.com/us/title/'+nid,headers={'Accept-Language':'en-US,en;q=0.9'},timeout=(4,7))
    r.raise_for_status()
    if not urlparse(r.url).path.rstrip('/').endswith('/title/'+nid):return ''
    soup=BeautifulSoup(r.content,'html.parser')
    raw=soup.title.get_text(strip=True) if soup.title else ''
    name=re.sub(r'^(?:Watch|Stream)\s+|\s*[|–-]\s*Netflix.*$','',raw,flags=re.I).strip()
    return name if name.lower() not in ('netflix','netflix official site','sign in') else ''

def parse_full(html):
    soup=BeautifulSoup(html,'html.parser')
    rows=[]
    for box in soup.select('.result, .result-item, .item-root, .item-root .detail'):
        a=box.select_one('.title a[href], h3 a[href], a.title-text[href]')
        if not a:continue
        sid=subject(a['href'])
        if not sid:continue
        meta=box.select_one('.subject-cast, .meta')
        info=meta.get_text(' ',strip=True) if meta else ''
        years=re.findall(r'\b(?:19|20)\d{2}\b',info)
        alias=re.search(r'(?:原名|又名)[:：]\s*([^/]+)',info)
        rows.append((sid,a.get_text(' ',strip=True),[alias[1].strip()] if alias else [],years[-1] if years else ''))
    if not rows and not re.search('没有找到|没有相关|未找到|没有搜到',soup.get_text()):raise ValueError('无法确认搜索结果')
    return rows

def full(term):
    from playwright.sync_api import sync_playwright
    url='https://www.douban.com/search?'+urlencode({'cat':'1002','q':term})
    with sync_playwright() as engine:
        opts={'channel':'chrome'} if sys.platform=='darwin' else {'executable_path':shutil.which('chromium')}
        b=engine.chromium.launch(headless=True,**opts)
        try:
            page=b.new_page()
            page.goto(url,wait_until='domcontentloaded',timeout=15000)
            try:page.locator('.result, .result-item, .item-root, .item-root .detail').first.wait_for(state='attached',timeout=3500)
            except Exception:pass
            try:
                return parse_full(page.content())[:12]
            except ValueError:
                # Some searches only appear in the dedicated movie catalogue.
                if urlparse(page.url).hostname != 'www.douban.com':
                    raise
                catalog='https://search.douban.com/movie/subject_search?'+urlencode({'search_text':term,'cat':'1002'})
                page.goto(catalog,wait_until='domcontentloaded',timeout=15000)
                page.locator('.item-root a.title-text').first.wait_for(state='attached',timeout=6500)
                return parse_full(page.content())[:12]
        finally:b.close()

def resolve(raw,nid,simplify,known,make):
    q=tidy(raw)
    direct=subject(raw.strip()) or (q if re.fullmatch(r'\d{5,12}',q) else None)
    if direct:
        row=make(direct,'豆瓣条目 '+direct,[],'')
        return dict(matches=[dict(row,query_exact=True)],notice='')
    terms=list(dict.fromkeys([simplify(q),q]))
    found={}
    errors=set()
    def add(sid,name,aliases,year,broad=False):
        if not re.fullmatch(r'\d{1,12}',str(sid)) or not name:return
        row=found.setdefault(str(sid),make(str(sid),name,[],str(year or '')))
        row['aliases']=list(dict.fromkeys(row['aliases']+[a for a in [name,*aliases] if a and a!=row['title']]))
        if broad:row.setdefault('candidateOnly',True)
        else:row['candidateOnly']=False
        row['query_exact']=not row['candidateOnly'] and any(key(simplify(a)) in {key(simplify(t)) for t in terms} for a in [row['title'],*row['aliases']])
    def exact():return any(r['query_exact'] for r in found.values())
    def suggest(term,broad=False):
        try:
            r=requests.get('https://movie.douban.com/j/subject_suggest',params={'q':term},timeout=(4,6))
            r.raise_for_status()
            data=r.json()
            if not isinstance(data,list):raise ValueError()
            for x in data[:12]:
                if x.get('type') in (None,'','movie','tv'):add(x.get('id'),x.get('title'),[x.get('sub_title')],x.get('year'),broad)
        except (requests.RequestException,ValueError,AttributeError):errors.add('搜索建议')
    for sid,(name,aliases,year) in known.items():
        if any(key(simplify(a))==key(terms[0]) for a in [name,*aliases]):add(sid,name,aliases,year)
    if not exact():suggest(terms[0])
    if not exact() and nid:
        try:
            en=english(nid)
            if en and en not in terms:terms.append(en)
        except requests.RequestException:errors.add('Netflix 英文片名')
    for t in reversed(terms[1:]):
        if exact():break
        suggest(t)
    if not exact():
        for t in dict.fromkeys([terms[-1],terms[0]]):
            try:
                for row in full(t):add(*row)
            except Exception:errors.add('豆瓣完整搜索')
            if exact() or found:break
    if not found:
        for t in terms:
            base=re.split(r'[:｜|·—]|\s+(?:season|part)\s+\d+|\s*第[一二三四五六七八九十\d]+季',t,flags=re.I)[0].strip()
            if len(base)>=2 and base!=t:suggest(base,True)
            if found:break
    if not found and terms[-1].isascii():
        suggest(terms[-1].lower())
    if not found and len(terms)>1 and terms[-1].isascii():
        # Keep short English fragments as suggestions only.
        words=terms[-1].split()
        if len(words)>1:suggest(max(words,key=len),True)
    rows=sorted(found.values(),key=lambda x:not x['query_exact'])
    if not exact():
        for row in rows:row['candidateOnly']=True
    notice='' if exact() else '请核对片名、年份和季数。' if rows else '未找到对应作品，可粘贴豆瓣条目链接或编号。'
    if errors and not rows:notice='、'.join(sorted(errors))+'暂不可用，无法确认是否有匹配项。可直接输入豆瓣链接或编号。'
    return dict(matches=rows,notice=notice,queries=terms)
