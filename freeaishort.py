# -*- coding: utf-8 -*-
# 站点四 OK影视/TVBox Python 源 (2026-12-14)
# 站点: https://freeaishort.com (苹果CMS变体, /group/{分类}/ /watchav/{slug} 结构)
# 域名变了改下面 HOST 一行; 也可在接口 extend 里传 {"host":"https://新域名"}
# 接口配置示例:
# {"key":"py_freeaishort","name":"站点四","type":3,"api":"./py/freeaishort.py","searchable":1,"quickSearch":1,"filterable":0}
import base64
import gzip
import html as html_lib
import json
import re
import ssl
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

HOST = "https://freeaishort.com"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

CLASSES = [
    ("watchai", "短剧"), ("watchcc", "国产"),
    ("watchwm", "日系二"), ("watchch", "字幕"),
    ("watchjav", "日系"),
]


class Spider(BaseSpider):
    host = HOST
    fallback_hosts = []

    def getName(self):
        return "站点四"

    def init(self, extend=""):
        try:
            if isinstance(extend, dict):
                self.host = extend.get("host") or extend.get("siteUrl") or self.host
            elif isinstance(extend, str) and extend.strip():
                try:
                    ext = json.loads(extend)
                    if isinstance(ext, dict):
                        self.host = ext.get("host") or ext.get("siteUrl") or self.host
                except Exception:
                    m = re.search(r"(?:host|siteUrl)=([^&;]+)", extend)
                    if m:
                        self.host = urllib.parse.unquote(m.group(1))
        except Exception:
            pass
        self.host = self.host.rstrip("/")
        return []

    def _fetch(self, url):
        # 2026-12-15 修复: 重试 + IncompleteRead 用 partial + 备用域名
        import http.client
        hosts = [self.host] + [h for h in getattr(self, "fallback_hosts", [])
                               if h and h.rstrip("/") != self.host]
        last_err = None
        for host in hosts:
            full = host.rstrip("/") + url if url.startswith("/") else url
            for attempt in range(5):
                try:
                    req = urllib.request.Request(full, headers={
                        "User-Agent": UA, "Referer": host.rstrip("/") + "/",
                        "Accept-Encoding": "gzip" if attempt == 0 else "identity",
                        "Accept-Language": "zh-CN,zh;q=0.9",
                        "Connection": "close"})
                    ctx = ssl.create_default_context()
                    ctx.check_hostname = False
                    ctx.verify_mode = ssl.CERT_NONE
                    try:
                        with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
                            data = resp.read()
                            ce = resp.headers.get("Content-Encoding")
                    except http.client.IncompleteRead as e:
                        data = e.partial or b""
                        ce = None
                        if len(data) < 2000 or (b"</html>" not in data[-2000:].lower()
                                                and attempt < 4):
                            raise
                    if ce == "gzip" or data[:2] == b"\x1f\x8b":
                        try:
                            data = gzip.decompress(data)
                        except Exception:
                            pass
                    for enc in ("utf-8", "gb18030"):
                        try:
                            return data.decode(enc)
                        except Exception:
                            continue
                    return data.decode("utf-8", "ignore")
                except Exception as e:
                    last_err = e
                    continue
            if not url.startswith("/"):
                break
        raise last_err if last_err else Exception("fetch failed")

    def _cards(self, page_html):
        vods, seen = [], set()
        pat = re.compile(
            r'<a href="/watchav/([^"/]+)" class="hg2-card-cover-link"'
            r' aria-label="([^"]*)">\s*<img src="([^"]+)"', re.S)
        for m in pat.finditer(page_html):
            if m.group(1) in seen:
                continue
            seen.add(m.group(1))
            vods.append({"vod_id": m.group(1),
                         "vod_name": html_lib.unescape(m.group(2)).strip(),
                         "vod_pic": html_lib.unescape(m.group(3)).strip(),
                         "vod_remarks": ""})
        if not vods:
            for m in re.finditer(
                    r'href="/watchav/([^"/]+)"[^>]*aria-label="([^"]+)"',
                    page_html):
                if m.group(1) in seen:
                    continue
                seen.add(m.group(1))
                vods.append({"vod_id": m.group(1),
                             "vod_name": html_lib.unescape(m.group(2)).strip(),
                             "vod_pic": "", "vod_remarks": ""})
        return vods

    def homeContent(self, *args, **kwargs):
        return {"class": [{"type_id": t, "type_name": n} for t, n in CLASSES],
                "filters": {}, "list": []}

    def homeVideoContent(self, *args, **kwargs):
        try:
            return {"list": self._cards(self._fetch("/"))[:30]}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg=1, *args, **kwargs):
        pg = int(pg or 1)
        tid = str(tid).strip("/")
        url = ("/group/%s/" % tid if pg <= 1
               else "/vodshow/%s--------%d---/" % (tid, pg))
        try:
            vods = self._cards(self._fetch(url))
            return {"list": vods, "page": pg,
                    "pagecount": pg + 1 if vods else pg,
                    "limit": 36, "total": 0}
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 36, "total": 0}

    def detailContent(self, ids, *args, **kwargs):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        vod = {"vod_id": vid, "vod_name": "", "vod_pic": "", "vod_remarks": "",
               "vod_year": "", "vod_area": "", "vod_actor": "",
               "vod_director": "", "vod_content": "", "type_name": "",
               "vod_play_from": "", "vod_play_url": ""}
        try:
            page_html = self._fetch("/watchav/%s" % vid)
            def og(prop):
                m = re.search(r'property="og:%s" content="([^"]*)"' % prop,
                              page_html)
                return html_lib.unescape(m.group(1)).strip() if m else ""
            vod["vod_name"] = og("title")
            vod["vod_pic"] = og("image")
            vod["vod_content"] = og("description")
            lines = {}
            for m in re.finditer(
                    r'href="(/vodplay/id/%s/sid/(\d+)/nid/(\d+)/)"' % re.escape(vid),
                    page_html):
                sid, nid = int(m.group(2)), int(m.group(3))
                lines.setdefault(sid, {})[nid] = "第%d集$%s" % (nid, m.group(1))
            if not lines:
                lines = {1: {1: "第1集$/vodplay/id/%s/sid/1/nid/1/" % vid}}
            froms, urls = [], []
            for sid in sorted(lines):
                froms.append("线路%d" % sid)
                urls.append("#".join(lines[sid][n] for n in sorted(lines[sid])))
            vod["vod_play_from"] = "$$$".join(froms)
            vod["vod_play_url"] = "$$$".join(urls)
        except Exception:
            pass
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1", *args, **kwargs):
        pg = int(pg or 1)
        try:
            url = "/search/?wd=" + urllib.parse.quote(str(key))
            if pg > 1:
                url += "&page=%d" % pg
            vods = self._cards(self._fetch(url))
            return {"list": vods, "page": pg,
                    "pagecount": pg + 1 if vods else pg,
                    "limit": 36, "total": len(vods)}
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 36, "total": 0}

    def playerContent(self, *args, **kwargs):
        play_path = ""
        for a in args:
            if isinstance(a, str) and ("/vodplay/" in a or a.startswith("http")):
                play_path = a
                break
        if not play_path and args:
            play_path = str(args[1] if len(args) > 1 else args[0])
        if re.search(r"\.(m3u8|mp4)(\?|$)", play_path, re.I):
            return {"parse": 0, "url": play_path, "jx": 0,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        try:
            page_html = self._fetch(play_path)
            m = re.search(r"player_aaaa\s*=\s*(\{[^\n]*\})", page_html)
            data = json.loads(m.group(1))
            url = data.get("url", "")
            encrypt = int(data.get("encrypt", 0) or 0)
            if encrypt == 1:
                url = urllib.parse.unquote(url)
            elif encrypt == 2:
                url = urllib.parse.unquote(
                    base64.b64decode(url).decode("utf-8", "ignore"))
            if url:
                return {"parse": 0, "url": url, "jx": 0,
                        "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception:
            pass
        full = play_path if play_path.startswith("http") else self.host + play_path
        return {"parse": 1, "url": full, "jx": 0,
                "header": {"User-Agent": UA, "Referer": self.host + "/"}}

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|ts)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, params):
        return [200, "text/plain", b""]

    def destroy(self):
        pass
