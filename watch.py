import json, os, re, sys, urllib.request
from html.parser import HTMLParser
from pathlib import Path

URL = "https://www.mensa.jp/exam/"
STATE = Path("state.json")
MY_PREF = os.environ.get("MY_PREF", "千葉")

class Page(HTMLParser):
    """「日時…場所…条件」の後に来る状態画像で1枠として区切る"""
    def __init__(self):
        super().__init__()
        self.buf, self.slots = [], {}
    def handle_data(self, data):
        self.buf.append(data)
    def handle_starttag(self, tag, attrs):
        src = dict(attrs).get("src") or ""
        if tag != "img" or "/exam/entry_" not in src:
            return
        text = " ".join(" ".join(self.buf).split())
        self.buf = []
        d = re.findall(r"(\d{4}/\d{1,2}/\d{1,2})\s*\(.\)\s*(\d{1,2}:\d{2})\s*[~～〜]\s*(\d{1,2}:\d{2})", text)
        if not d:
            return
        place = re.search(r"場所\s*[：:]\s*(\S+)", text)
        cond = re.search(r"このテスト.*?(?:申し込めます|いただけます)", text)
        day, start, end = d[-1]
        key = f"{day} {start}-{end} {place.group(1) if place else '?'}"
        # 「満員」画像以外は空きの可能性ありとして扱う
        self.slots[key] = {"open": "entry_quota" not in src,
                           "cond": cond.group(0) if cond else ""}

def parse(html):
    p = Page()
    p.feed(html)
    return p.slots

def eligible(slot):
    c = slot["cond"]
    return not c or "全国" in c or MY_PREF in c

def diff(old, new):
    msgs = []
    for key, s in new.items():
        if not eligible(s):
            continue
        before = old.get(key)
        if s["open"] and not (before and before["open"]):
            msgs.append(f"【空きあり】{key}")
        elif before is None and old:
            msgs.append(f"【新日程・満員】{key}")
    return msgs

def notify(message):
    # 公式アカウントの友だち全員（＝自分だけにする）へ送る
    body = {"messages": [{"type": "text", "text": f"MENSA入会テスト\n{message}\n{URL}"[:5000]}]}
    req = urllib.request.Request(
        "https://api.line.me/v2/bot/message/broadcast", json.dumps(body).encode(),
        {"Content-Type": "application/json",
         "Authorization": f"Bearer {os.environ['LINE_TOKEN']}"})
    urllib.request.urlopen(req, timeout=30)

def main():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (personal exam watcher)"})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    new = parse(html)
    if not new:
        sys.exit("日程が1件も読めません。ページ構造の変更かもしれません")
    first = not STATE.exists()
    old = {} if first else json.loads(STATE.read_text(encoding="utf-8"))
    msgs = diff(old, new)
    if first:
        msgs.insert(0, f"監視を開始しました（{len(new)}枠を取得）")
    if msgs:
        notify("\n".join(msgs))
    STATE.write_text(json.dumps(new, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")

if __name__ == "__main__":
    main()
