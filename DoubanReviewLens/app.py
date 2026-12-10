import json
import math
import re
import shutil
import subprocess
import unicodedata
from collections import Counter, OrderedDict
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import monotonic
from typing import Optional
from urllib.parse import urlparse

import jieba
import requests
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from snownlp import SnowNLP

ROOT = Path(__file__).resolve().parent
SOURCE = "https://movie.douban.com"

app = FastAPI(title="影像回声")
app.add_middleware(CORSMiddleware, allow_origins=["null"], allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])
CONTENT = ["校园霸凌", "阶级差异", "女性互助", "家庭暴力", "复仇", "平行世界",
           "失踪案", "秘密实验", "小镇", "友情", "梦境嵌套", "多层梦境", "潜意识",
           "开放结局", "陀螺", "家庭记忆", "时间线"]
for phrase in CONTENT:
    jieba.add_word(phrase)
STOP = set("电影 剧集 电视剧 一部 这部 整部 故事 剧情 角色 人物 片段 部分 感觉 觉得 看到 看完 喜欢 好看 好听 有意思 真的 非常 有点 还有 但是 一个 一些 时候 之后 最后 以及 这个 那个 可以 还是 没有 里面 让我 表现 节奏 演技 画面 配乐 印象 选择 过程 贯穿".split())
STOP.update("就是 自己 这么 那么 什么 怎么 这种 不是 为了 知道 完全 哈哈哈 其实 可能 因为 所以 已经 这样 他们 觉得 比较 然后 如果 真的 只是 也是 一直 还有 这个 那个 反正 甚至 竟然 到底 这就 一样 只能 应该 而且 似乎 虽然 还有 这些 那些 现在".split())
GENERIC = re.compile("喜欢|好看|有意思|好评|难看|电影|剧集|演员|演技|导演|画面|配乐|节奏|剪辑|挺好|精彩|一般|无聊")
VERIFIED_TITLES = {
    "36246195": ("蜘蛛侠：崭新之日", ('蜘蛛俠：英雄重生', '蜘蛛侠：英雄重生', '蜘蛛人：重生日', '蜘蛛人：重生之日', '蜘蛛侠：重生日', '蜘蛛侠：崭新之日', '蜘蛛俠：嶄新之日', 'Spider-Man: Brand New Day'), "2026"),
    "36217872": ("我们的蓝调时光", ("我們的藍調時光",), ""),
    "37404933": ("核潜密令", ("三位一体：核灭边缘", "三位一體：核滅邊緣"), "2026")
}
NUMBER = re.compile(r"[0-9]{1,12}")
BROWSER_SNAPSHOTS = OrderedDict()
SNAPSHOT_LOCK = Lock()
SNAPSHOT_TTL = 3600


def browser_snapshot(subject_id):
    with SNAPSHOT_LOCK:
        item = BROWSER_SNAPSHOTS.get(subject_id)
        if item is not None and monotonic() - item[0] < SNAPSHOT_TTL:
            return item[1]
        BROWSER_SNAPSHOTS.pop(subject_id, None)
        return None


def normal(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


@lru_cache(maxsize=256)
def simplified(text):
    if not re.search(r"[\u3400-\u9fff]", text):
        return text
    try:
        from opencc import OpenCC
    except ImportError:
        executable = shutil.which("uconv") or "/opt/homebrew/opt/icu4c/bin/uconv"
        try:
            result = subprocess.run([executable, "-x", "Traditional-Simplified"],
                                    input=text, capture_output=True, text=True, check=True, timeout=2)
            return result.stdout
        except (OSError, subprocess.SubprocessError):
            return text
    return OpenCC("t2s").convert(text)


def get(path, **params):
    response = requests.get(SOURCE + path, params=params, timeout=(3, 5),
                            allow_redirects=False, headers={"User-Agent": "DoubanReviewLens/0.1"})
    if response.status_code in (301, 302, 307, 308):
        target = urlparse(response.headers.get("Location", ""))
        if (not target.netloc or (target.scheme == "https" and target.netloc == "movie.douban.com")) and target.path == path.rstrip("/") + "/":
            response = requests.get(SOURCE + target.path, params=params, timeout=(3, 5),
                                    allow_redirects=False, headers={"User-Agent": "DoubanReviewLens/0.2"})
    if response.status_code != 200:
        raise ValueError(f"豆瓣返回 HTTP {response.status_code}")
    return response


def title_info(subject_id, title, aliases, year, kind="", demo=False):
    return dict(id=subject_id, title=title, aliases=aliases, year=year, kind=kind, demo=demo,
                url=None if demo else f"{SOURCE}/subject/{subject_id}/")


def fetch_title(subject_id):
    soup = BeautifulSoup(get(f"/subject/{subject_id}/").content, "html.parser")
    heading = soup.select_one('[property="v:itemreviewed"]')
    if heading is None:
        raise ValueError("无法解析豆瓣条目")
    year = soup.select_one("h1 .year")
    rating = soup.select_one('[property="v:average"]')
    value = rating.get_text(strip=True) if rating else ""
    score = float(value) if re.fullmatch(r"(?:[0-9](?:\.[0-9]+)?|10(?:\.0+)?)", value) else None
    title = title_info(subject_id, heading.get_text(strip=True), [], year.get_text(strip=True).strip("()") if year else "")
    return title, score


def diagnostic(error):
    if isinstance(error, requests.Timeout):
        return "连接豆瓣超时"
    if isinstance(error, requests.RequestException):
        return "无法连接豆瓣，请检查网络"
    return str(error)


def live_reviews(subject_id):
    warnings = []
    try:
        title, rating = fetch_title(subject_id)
    except (requests.RequestException, ValueError) as error:
        title = title_info(subject_id, "豆瓣条目 " + subject_id, [], "")
        rating = None
        warnings.append(f"未能读取条目详情及评分（{diagnostic(error)}）。")
    comments = []
    for offset in range(0, 200, 20):
        try:
            page = get(f"/subject/{subject_id}/comments", start=offset, limit=20, status="P", sort="new_score")
            soup = BeautifulSoup(page.content, "html.parser")
            items = [node.get_text(" ", strip=True) for node in soup.select(".comment-item span.short")]
            if not items:
                raise ValueError("无法读取本页短评")
        except (requests.RequestException, ValueError) as error:
            status = "未能读取短评" if not comments else "仅分析已读取的部分短评"
            warnings.append(f"{status}（{diagnostic(error)}）。")
            break
        previous = len(comments)
        comments = clean_reviews(comments + items)[:100]
        if len(comments) in (previous, 100):
            break
    return title, rating, comments, warnings


from resolver import resolve

@app.get("/api/titles")
def search(q: str = Query(..., min_length=1,max_length=160), mode: str="live", netflix_id: str=""):
    known = {**VERIFIED_TITLES, **json.loads((ROOT / "aliases.json").read_text())}
    return resolve(q,netflix_id,simplified,known,title_info)

@app.post("/api/lookup")
def lookup(q: str=Query(...,min_length=1,max_length=160),netflix_id:str=""):
    with job_lock:
        for key,(_,started,task) in list(jobs.items()):
            if task.done() and monotonic()-started>360:del jobs[key]
        if sum(not task.done() for _,_,task in jobs.values())>=6:raise HTTPException(429,'搜索繁忙，请稍后重试')
        key=token_hex(16)
        jobs[key]=('lookup',monotonic(),pool.submit(search,q,'live',netflix_id))
        return {'job':key}


def tokenize(text):
    return [token for token in jieba.lcut(text) if len(token) >= 2 and token not in STOP
            and re.fullmatch(r"[\u3400-\u9fff]+", token)]


def keyword_statistics(token_lists):
    term_counts = Counter(token for tokens in token_lists for token in tokens)
    doc_counts = Counter(token for tokens in token_lists for token in set(tokens))
    ranks = sorted(term_counts, key=lambda word: (
        -term_counts[word] * (1 + math.log((1 + len(token_lists)) / (1 + doc_counts[word]))), word))
    cloud = [{"word": word, "count": term_counts[word]} for word,_ in term_counts.most_common(64)]
    recurring = [word for word in ranks if doc_counts[word] >= 2 and not GENERIC.search(word)]
    recurring.sort(key=lambda word: (word not in CONTENT, -doc_counts[word], -term_counts[word], word))
    return cloud, recurring


def clean_reviews(comments):
    return list(dict.fromkeys(text.strip() for text in comments if text.strip()))


def insights(reviews):
    distribution = Counter({"positive": 0, "neutral": 0, "negative": 0})
    for review in reviews:
        score = SnowNLP(review).sentiments
        distribution["positive" if score > .6 else "negative" if score < .4 else "neutral"] += 1
    token_lists = [tokenize(review) for review in reviews]
    cloud, keywords = keyword_statistics(token_lists)
    return distribution, cloud, keywords, topic_groups(token_lists, reviews)


def topic_groups(token_lists, reviews):
    if len({tuple(tokens) for tokens in token_lists if tokens}) < 6:
        return []
    from sklearn.cluster import KMeans
    from sklearn.feature_extraction.text import TfidfVectorizer

    vectorizer = TfidfVectorizer(tokenizer=str.split, token_pattern=None)
    vectors = vectorizer.fit_transform(" ".join(tokens) for tokens in token_lists)
    model = KMeans(n_clusters=2, random_state=42, n_init=5).fit(vectors)
    names = vectorizer.get_feature_names_out()
    groups = []
    for index, center in enumerate(model.cluster_centers_):
        members = [i for i, label in enumerate(model.labels_) if label == index and token_lists[i]]
        if not members:
            continue
        terms = [names[i] for i in center.argsort()[::-1] if center[i] > 0 and not GENERIC.search(names[i])][:3]
        if terms:
            distance = model.transform(vectors[members])[:, index]
            groups.append({"terms": terms, "count": len(members), "example": reviews[members[distance.argmin()]]})
    return groups


def snapshot_title(subject_id, snapshot):
    known = VERIFIED_TITLES.get(subject_id)
    return title_info(subject_id, (snapshot.title if snapshot else None) or (known[0] if known else "豆瓣条目 " + subject_id),
                      list(known[1]) if known else [], known[2] if known else "")


def analyze(title, rating, comments, warnings):
    reviews = clean_reviews(comments)
    distribution, cloud, keywords, topics = insights(reviews)
    return dict(title=title, rating=rating, rating_source="演示评分" if title["demo"] else "豆瓣总体评分",
                count=len(reviews), distribution=distribution, cloud=cloud, keywords=keywords[:3], ranked_keywords=keywords, topics=topics, warnings=warnings)


@app.get("/api/analysis/{subject_id}")
def analysis(subject_id: str):
    if not NUMBER.fullmatch(subject_id):
        raise HTTPException(404, "未找到作品")
    return fresh(subject_id)


from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from secrets import token_hex
from collector import collect

pool=ThreadPoolExecutor(max_workers=2)
jobs={}
job_lock=Lock()

def fresh(subject):
    try:
        name,rating,reviews,warnings=collect(subject)
    except Exception as exc:
        print("采集诊断",type(exc).__name__,str(exc)[:300],flush=True)
        raise HTTPException(503,'后台采集失败，请检查 Chrome 安装和网络。豆瓣要求验证时请稍后重试。') from exc
    result=analyze(title_info(subject,name,[],""),rating,reviews,warnings)
    result['review_source']='豆瓣实时短评'
    return result

@app.post('/api/live/{subject}')
def begin(subject:str):
    if not NUMBER.fullmatch(subject):raise HTTPException(404,'无效条目')
    with job_lock:
        for key,(sid,started,task) in list(jobs.items()):
            if task.done() and monotonic()-started>360:del jobs[key]
            elif sid==subject and not task.done():return {'job':key}
        if sum(not t.done() for _,_,t in jobs.values())>=4:raise HTTPException(429,'采集忙，请稍后重试')
        key=token_hex(16)
        jobs[key]=(subject,monotonic(),pool.submit(fresh,subject))
        return {'job':key}

@app.get('/api/jobs/{key}')
def poll(key:str):
    with job_lock:entry=jobs.get(key)
    if not entry:raise HTTPException(404,'任务已过期')
    return {'result':entry[2].result() if entry[2].done() else None}


class KeywordReviews(BaseModel):
    reviews: list[str] = Field(max_length=100)


class BrowserSnapshot(KeywordReviews):
    title: Optional[str] = Field(default=None, max_length=160)
    rating: Optional[float] = Field(default=None, ge=0, le=10)


@app.post("/api/browser-snapshot/{subject_id}")
def save_browser_snapshot(subject_id: str, data: BrowserSnapshot, request: Request):
    origin = request.headers.get("origin", "")
    if origin and not re.fullmatch(r"chrome-extension://[a-p]{32}", origin):
        raise HTTPException(403, "此接口只接收 Chrome 扩展同步。")
    if not NUMBER.fullmatch(subject_id):
        raise HTTPException(404, "未找到作品")
    if any(len(text) > 2000 for text in data.reviews):
        raise HTTPException(422, "每条短评最多 2000 字。")
    reviews = clean_reviews(data.reviews)
    with SNAPSHOT_LOCK:
        previous = BROWSER_SNAPSHOTS.get(subject_id)
        if previous and monotonic() - previous[0] < SNAPSHOT_TTL:
            old = previous[1]
            data = BrowserSnapshot(title=data.title or old.title,
                                   rating=data.rating if data.rating is not None else old.rating,
                                   reviews=reviews if len(reviews) >= len(old.reviews) else old.reviews)
        else:
            data = BrowserSnapshot(title=data.title, rating=data.rating, reviews=reviews)
        BROWSER_SNAPSHOTS[subject_id] = (monotonic(), data)
        BROWSER_SNAPSHOTS.move_to_end(subject_id)
        if len(BROWSER_SNAPSHOTS) > 30:
            BROWSER_SNAPSHOTS.popitem(last=False)
    return {"review_count": len(data.reviews)}


@app.post("/api/keywords")
def extract_keywords(data: KeywordReviews):
    if any(len(text) > 2000 for text in data.reviews):
        raise HTTPException(422, "每条短评最多 2000 字。")
    reviews = clean_reviews(data.reviews)
    _, keywords = keyword_statistics([tokenize(review) for review in reviews])
    return {"keywords": keywords[:3], "ranked_keywords": keywords}


class ImportedReviews(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    text: str = Field(min_length=1, max_length=50000)


@app.post("/api/import")
def import_reviews(data: ImportedReviews):
    reviews = [line.strip() for line in data.text.splitlines() if line.strip()]
    if not reviews or len(reviews) > 500 or any(len(line) > 2000 for line in reviews):
        raise HTTPException(422, "请输入 1–500 条短评，每行一条，每条最多 2000 字。")
    result = analyze(title_info("import", data.title, [], ""), None, reviews, [])
    result["rating_source"] = "导入短评未附总体评分"
    result["imported"] = True
    return result


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
