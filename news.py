# -*- coding: utf-8 -*-
"""
ヌルヌルFX ニュース(GitHub Actionsで15分ごとに自動実行)

Google ニュースの検索結果の RSS(新着の一覧)を、QUERIES のことばごとに取ってきて、
同じ見出しをまとめ、新しい順に MAX_ITEMS 件までを news.json に書き出す。
見るのは直近 HOURS 時間のニュースだけ。
全部の取得に失敗したときは、data ブランチにある前回の news.json をそのまま使う。
"""
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

# 検索することば(ふやすときは足す)。Google ニュースの検索と同じ書き方(OR も使える)
QUERIES = [
    "為替 相場",
    "ドル円",
    "ユーロ ドル 為替",
    "日銀 OR FRB 金利",
]
HOURS = 48        # 直近何時間のニュースを出すか
MAX_ITEMS = 60    # 最大何件出すか
# 見出しにこれが入っているものは、ニュースではない(レートの表示ページなど)ので出さない
SKIP = re.compile(r"【[A-Z]{6}(=X)?】|為替レート・相場|為替レート・チャート|リアルタイム為替|リアルタイム表示")
RSS = "https://news.google.com/rss/search?q={q}&hl=ja&gl=JP&ceid=JP:ja"
PREV = "https://raw.githubusercontent.com/nurunuru39/nurunuru-fx/data/news.json"
UA = {"User-Agent": "Mozilla/5.0 (nurunuru-fx news)"}
JST = timezone(timedelta(hours=9))


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read()


def parse(xml_bytes, query):
    """RSS から {title, source, link, ts, query} のリストを作る"""
    out = []
    for it in ET.fromstring(xml_bytes).iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        source = (it.findtext("source") or "").strip()
        try:
            t = parsedate_to_datetime(it.findtext("pubDate") or "")
        except (TypeError, ValueError):
            continue
        if not title or not link or t is None:
            continue
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        # Google ニュースの見出しは「見出し - 出どころ」の形なので、出どころを外す
        if source and title.endswith(" - " + source):
            title = title[: -len(" - " + source)].strip()
        out.append({"title": title, "source": source, "link": link,
                    "ts": int(t.timestamp()), "query": query})
    return out


def key(title):
    """同じニュースをまとめるための見出しの形。転載先が足す後ろの「(配信元)」「| コーナー名」と、空白・記号を外す"""
    title = re.sub(r"\s*[(（][^()（）]{1,20}[)）]\s*$", "", title)
    title = re.sub(r"\s*[|｜].*$", "", title)
    return re.sub(r"[\s　「」『』【】()()、。・:：!！?？\-ー―…]", "", title)


def build(feeds, now=None):
    """feeds は [(ことば, RSS の中身)]。新しい順にまとめたリストを返す"""
    now = now or datetime.now(timezone.utc)
    since = now.timestamp() - HOURS * 3600
    seen, items = set(), []
    for q, body in feeds:
        for x in parse(body, q):
            k = key(x["title"])
            if x["ts"] < since or k in seen or SKIP.search(x["title"]):
                continue
            seen.add(k)
            items.append(x)
    items.sort(key=lambda x: -x["ts"])
    items = items[:MAX_ITEMS]
    for x in items:
        x["time"] = datetime.fromtimestamp(x["ts"], JST).strftime("%m/%d %H:%M")
    return items


def main(out="news.json"):
    feeds = []
    for q in QUERIES:
        try:
            feeds.append((q, get(RSS.format(q=urllib.parse.quote(q)))))
        except Exception as e:  # 1つのことばの失敗で全体を止めない
            print(q, "error:", e, file=sys.stderr)
    items = []
    try:
        items = build(feeds)
    except Exception as e:
        print("parse error:", e, file=sys.stderr)
    if not items:
        # 全部失敗したら前回のものを使う
        try:
            with open(out, "wb") as f:
                f.write(get(PREV))
            print("news: 取得に失敗したので前回の news.json を使う", file=sys.stderr)
            return
        except Exception as e:
            print("prev error:", e, file=sys.stderr)
            sys.exit(1)
    data = {
        "updated": datetime.now(JST).strftime("%Y-%m-%d %H:%M"),
        "updated_ts": int(datetime.now(timezone.utc).timestamp()),
        "hours": HOURS,
        "items": items,
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"news: {len(items)}件")


if __name__ == "__main__":
    main(*sys.argv[1:])
