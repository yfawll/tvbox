# -*- coding: utf-8 -*-
"""86影视 (www.86ys.com) AI短剧源 - OK影视/TVBox Python Spider
接口实测 2026-12-15: /api/v1/short-dramas?productId=1&sortBy=heat|latest&page&size
详情 /api/v1/short-dramas/{id}?productId=1 -> episodes[].videoUrl (m3u8)
搜索 /api/v1/videos/search?q=&page&limit
"""
import json
import sys
import urllib.parse
import urllib.request

sys.path.append("..")
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def init(self, extend=""):
            pass

        def getProxyUrl(self, local=True):
            return ""

HOST = "https://www.86ys.com"
UA = ("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36")
CLASSES = [("latest", "最新"), ("heat", "热门")]


class Spider(BaseSpider):
    def init(self, extend=""):
        self.host = HOST
        if extend:
            try:
                ext = json.loads(extend) if isinstance(extend, str) else extend
                if isinstance(ext, dict) and ext.get("host"):
                    self.host = str(ext["host"]).rstrip("/")
            except Exception:
                pass

    def getName(self):
        return "86影视"

    def getDependence(self):
        return []

    def _api(self, path):
        last = None
        for _ in range(3):
            try:
                req = urllib.request.Request(
                    self.host + path,
                    headers={"User-Agent": UA, "Accept": "application/json",
                             "Referer": self.host + "/media/"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = json.loads(r.read().decode("utf-8", "ignore"))
                return data.get("data") or {}
            except Exception as e:
                last = e
        raise last

    def _card(self, it):
        pic = it.get("coverUrl") or ""
        if pic.startswith("/"):
            pic = self.host + pic
        remarks = ""
        if it.get("episodeCount"):
            remarks = "%s集" % it["episodeCount"]
        if it.get("rating"):
            remarks = (remarks + " 评分%s" % it["rating"]).strip()
        return {"vod_id": str(it.get("id")), "vod_name": it.get("title") or "",
                "vod_pic": pic, "vod_remarks": remarks}

    def homeContent(self, filter=False):
        return {"class": [{"type_id": t, "type_name": n} for t, n in CLASSES],
                "filters": {}}

    def homeVideoContent(self):
        try:
            data = self._api("/api/v1/short-dramas?productId=1&sortBy=heat&page=1&size=30")
            return {"list": [self._card(i) for i in data.get("items", [])]}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        pg = int(pg or 1)
        sort = tid if tid in ("heat", "latest") else "latest"
        try:
            data = self._api("/api/v1/short-dramas?productId=1&sortBy=%s&page=%d&size=30"
                             % (sort, pg))
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg}
        items = data.get("items", [])
        total_pages = data.get("totalPages") or (pg + 1 if len(items) >= 30 else pg)
        return {"list": [self._card(i) for i in items], "page": pg,
                "pagecount": total_pages, "limit": 30,
                "total": data.get("total") or len(items)}

    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        try:
            d = self._api("/api/v1/short-dramas/%s?productId=1" % vid)
        except Exception:
            return {"list": []}
        eps = []
        for e in d.get("episodes", []):
            url = e.get("videoUrl") or ""
            if url.startswith("/"):
                url = self.host + url
            if url:
                eps.append("第%s集$%s" % (e.get("episodeNo") or len(eps) + 1, url))
        pic = d.get("coverUrl") or ""
        if pic.startswith("/"):
            pic = self.host + pic
        return {"list": [{
            "vod_id": vid, "vod_name": d.get("title") or "", "vod_pic": pic,
            "vod_remarks": "%s集" % d.get("episodeCount", len(eps)),
            "vod_content": d.get("description") or "",
            "vod_play_from": "86影视",
            "vod_play_url": "#".join(eps),
        }]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        try:
            data = self._api("/api/v1/videos/search?q=%s&page=%d&limit=30"
                             % (urllib.parse.quote(key), pg))
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg}
        items = data.get("items", [])
        return {"list": [self._card(i) for i in items], "page": pg,
                "pagecount": data.get("totalPages") or pg}

    def playerContent(self, flag, id, vipFlags=None):
        # 兼容两种参数顺序: (flag,id) 与 (id,flag)
        url = id if str(id).startswith("http") else flag
        return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                "header": {"User-Agent": UA, "Referer": self.host + "/"}}

    def localProxy(self, param):
        return [404, "text/plain", b"Not Found"]

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return ".m3u8" in str(url)

    def action(self, action):
        return {}

    def destroy(self):
        return None
