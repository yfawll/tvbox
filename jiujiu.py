# -*- coding: utf-8 -*-
# 站点一 OK影视/TVBox Python 源 (2026-12-14)
# 站点: https://iegeewiet-4mag.hscwang26y2m.xyz (入口 /jlhs/, 苹果CMS结构)
# 域名变了改下面 HOST 一行即可; 也可在接口 extend 里传 {"host":"https://新域名"}
# 接口配置示例:
# {"key":"py_jiujiu","name":"站点一","type":3,"api":"./py/jiujiu.py","searchable":1,"quickSearch":1,"filterable":0}
# 只用标准库 urllib, OK影视/影视仓参数顺序都兼容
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

HOST = "https://iegeewiet-4mag.hscwang26y2m.xyz"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

CLASSES = [
    ("63", "短剧"), ("49", "国产"), ("50", "日本"),
    ("52", "字幕"), ("51", "日韩"), ("53", "欧美"),
    ("54", "动漫"), ("64", "主播"), ("66", "自拍"),
    ("68", "剧情解说"), ("62", "伦理"), ("59", "明星"),
    ("202", "传媒一"), ("205", "传媒二"), ("206", "传媒三"),
    ("207", "制片厂"), ("208", "传媒四"), ("209", "影业一"),
    ("210", "华人"), ("223", "传媒五"),
    ("45", "视频一区"), ("46", "视频二区"), ("47", "视频三区"),
]


class Spider(BaseSpider):
    host = HOST
    fallback_hosts = ["https://888hscwang10v.mom"]

    def getName(self):
        return "站点一"

    def init(self, extend=""):
        try:
            if isinstance(extend, dict):
                self.host = (extend.get("host") or extend.get("siteUrl")
                             or self.host)
            elif isinstance(extend, str) and extend.strip():
                try:
                    ext = json.loads(extend)
                    if isinstance(ext, dict):
                        self.host = (ext.get("host") or ext.get("siteUrl")
                                     or self.host)
                except Exception:
                    m = re.search(r"(?:host|siteUrl)=([^&;]+)", extend)
                    if m:
                        self.host = urllib.parse.unquote(m.group(1))
        except Exception:
            pass
        self.host = self.host.rstrip("/")
        return []

    # ---------- 抓取 ----------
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
            r'<a class="thumbnail" href="/voddetail/(\d+)/"[^>]*title="([^"]*)"'
            r'.*?<img[^>]+(?:data-original|src)="([^"]+)"', re.S)
        for m in pat.finditer(page_html):
            vid, name, pic = m.group(1), m.group(2), m.group(3)
            if vid in seen:
                continue
            seen.add(vid)
            vods.append({
                "vod_id": vid,
                "vod_name": html_lib.unescape(name).strip(),
                "vod_pic": html_lib.unescape(pic).strip(),
                "vod_remarks": "",
            })
        if not vods:  # 兜底: 任意带 title 的详情链接
            for m in re.finditer(
                    r'href="/voddetail/(\d+)/"[^>]*title="([^"]+)"', page_html):
                if m.group(1) in seen:
                    continue
                seen.add(m.group(1))
                vods.append({
                    "vod_id": m.group(1),
                    "vod_name": html_lib.unescape(m.group(2)).strip(),
                    "vod_pic": "",
                    "vod_remarks": "",
                })
        return vods

    # ---------- 接口 ----------
    def homeContent(self, *args, **kwargs):
        return {
            "class": [{"type_id": tid, "type_name": name}
                      for tid, name in CLASSES],
            "filters": {},
            "list": [],
        }

    def homeVideoContent(self, *args, **kwargs):
        try:
            return {"list": self._cards(self._fetch("/jlhs/"))[:30]}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg=1, *args, **kwargs):
        pg = int(pg or 1)
        tid = str(tid)
        url = "/vodtype/%s/" % tid if pg <= 1 else "/vodtype/%s-%d/" % (tid, pg)
        try:
            page_html = self._fetch(url)
            vods = self._cards(page_html)
            pagecount = pg
            pages = [int(n) for n in re.findall(
                r'href="/vodtype/%s-(\d+)/"' % tid, page_html)]
            if pages:
                pagecount = max(pages + [pg])
            elif vods:
                pagecount = pg + 1
            return {"list": vods, "page": pg, "pagecount": pagecount,
                    "limit": 20, "total": pagecount * 20}
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 20, "total": 0}

    def detailContent(self, ids, *args, **kwargs):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        vod = {"vod_id": vid, "vod_name": "", "vod_pic": "",
               "vod_remarks": "", "vod_year": "", "vod_area": "",
               "vod_actor": "", "vod_director": "", "vod_content": "",
               "type_name": "", "vod_play_from": "", "vod_play_url": ""}
        try:
            page_html = self._fetch("/voddetail/%s/" % vid)
            def og(prop):
                m = re.search(r'property="og:%s" content="([^"]*)"' % prop,
                              page_html)
                return html_lib.unescape(m.group(1)).strip() if m else ""
            vod["vod_name"] = og("title")
            vod["vod_pic"] = og("image")
            vod["vod_content"] = og("description")
            # 播放集数: /vodplay/{id}-{sid}-{nid}/, 按 sid 分线路
            lines = {}
            for m in re.finditer(
                    r'href="(/vodplay/%s-(\d+)-(\d+)/)"[^>]*>(.*?)</a>' % vid,
                    page_html, re.S):
                path, sid, nid = m.group(1), int(m.group(2)), int(m.group(3))
                name = html_lib.unescape(
                    re.sub(r"<[^>]+>", "", m.group(4))).strip()
                if not name:
                    continue
                lines.setdefault(sid, {})[nid] = "%s$%s" % (
                    name.replace("$", " ").replace("#", " "), path)
            if lines:
                froms, urls = [], []
                for sid in sorted(lines):
                    eps = [lines[sid][n] for n in sorted(lines[sid])]
                    froms.append("线路%d" % sid)
                    urls.append("#".join(eps))
                vod["vod_play_from"] = "$$$".join(froms)
                vod["vod_play_url"] = "$$$".join(urls)
        except Exception:
            pass
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1", *args, **kwargs):
        pg = int(pg or 1)
        try:
            url = "/vodsearch/-------------/?wd=" + urllib.parse.quote(str(key))
            vods = self._cards(self._fetch(url))
            # 该站搜索只有一页结果
            return {"list": vods if pg <= 1 else [], "page": pg,
                    "pagecount": 1, "limit": 20, "total": len(vods)}
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 20, "total": 0}

    def playerContent(self, *args, **kwargs):
        # OK影视 (flag, id, vipFlags) / 影视仓 (id, flag, ...) 都兼容:
        # 认含 /vodplay/ 或 http 的那个参数当播放页地址
        play_path = ""
        for a in args:
            if isinstance(a, str) and ("/vodplay/" in a
                                       or a.startswith("http")):
                play_path = a
                break
        if not play_path and args:
            play_path = str(args[1] if len(args) > 1 else args[0])
        if re.search(r"\.(m3u8|mp4)(\?|$)", play_path, re.I):
            return {"parse": 0, "url": play_path, "jx": 0,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        try:
            page_html = self._fetch(play_path)
            m = re.search(r"player_aaaa\s*=\s*(\{.*?\})\s*</script>",
                          page_html, re.S)
            if not m:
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
                        "header": {"User-Agent": UA,
                                   "Referer": self.host + "/"}}
        except Exception:
            pass
        # 拿不到直链就回播放页让壳子自己解析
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
