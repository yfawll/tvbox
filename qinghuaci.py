# -*- coding: utf-8 -*-
from __future__ import annotations
import hashlib
import json
import time
import uuid
from urllib.parse import parse_qsl
import requests
from base.spider import Spider

DEFAULT_HOST = "https://m.cj1nym.com"
DEFAULT_KEY = "cb808529bae6b6be45ecfab29a4889bc"
UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"

CLASSES = [
    {"type_id": "1", "type_name": "电影"},
    {"type_id": "2", "type_name": "电视剧"},
    {"type_id": "3", "type_name": "综艺"},
    {"type_id": "4", "type_name": "动漫"},
    {"type_id": "88", "type_name": "短剧"},
    {"type_id": "rank", "type_name": "排行榜"},
]

RANK_TITLE = {
    "movieRank": "电影",
    "tvRank": "电视剧",
    "showRank": "综艺",
    "animRank": "动漫",
    "playletRank": "短剧",
}

RANK_ORDER = ["movieRank", "tvRank", "showRank", "animRank", "playletRank"]

SORTS = [
    {"n": "上映时间", "v": "sort=1&sortBy=1"},
    {"n": "人气高低", "v": "sort=3&sortBy=1"},
    {"n": "评分高低", "v": "sort=4&sortBy=1"},
]


class Spider(Spider):
    def getName(self):
        return "青花瓷"

    def init(self, extend=""):
        self.host = DEFAULT_HOST
        self.key = DEFAULT_KEY
        self.dev = str(uuid.uuid4())
        if isinstance(extend, dict):
            extend = json.dumps(extend, ensure_ascii=False)
        if isinstance(extend, str) and extend.strip():
            s = extend.strip()
            if s.startswith("{"):
                try:
                    c = json.loads(s)
                    self.host = str(c.get("host") or self.host).rstrip("/")
                    self.key = str(c.get("key") or self.key)
                except Exception:
                    pass
            elif "://" in s:
                self.host = s.split()[0].rstrip("/")
        self.host = self.host or DEFAULT_HOST
        self.headers = {
            "User-Agent": UA,
            "client-type": "3",
            "Accept": "application/json",
            "Referer": self.host + "/",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        self._flt = None
        self._flt_ts = 0
        self._rank = None
        self._rank_ts = 0

    def _hosts(self):
        out = []
        for h in [self.host, DEFAULT_HOST]:
            if h and h not in out:
                out.append(h)
        return out

    def _sig(self, params):
        p = {}
        for k, v in (params or {}).items():
            if v is None:
                continue
            sv = str(v)
            if sv in ("", "null", "undefined"):
                continue
            p[k] = sv
        t = str(int(time.time() * 1000))
        q = "&".join("%s=%s" % (k, p[k]) for k in sorted(p))
        # sign = sha1(md5(排序参数 & key=<signKey> & t=<毫秒>))
        raw = (q + "&" if q else "") + "key=%s&t=%s" % (self.key, t)
        sg = hashlib.sha1(hashlib.md5(raw.encode("utf-8")).hexdigest().encode("utf-8")).hexdigest()
        return p, {"t": t, "sign": sg, "deviceId": self.dev, "authorization": ""}

    def _api(self, path, params=None):
        p, extra = self._sig(params)
        h = dict(self.headers)
        h.update(extra)
        for host in self._hosts():
            try:
                r = self.session.get(host + path, params=p, headers=h, timeout=20, verify=False)
                if r.status_code != 200:
                    continue
                d = r.json()
                if isinstance(d, dict) and d.get("code") == 200:
                    if host != self.host:
                        self.host = host
                        self.headers["Referer"] = host + "/"
                    return d
            except Exception:
                continue
        return {}

    def _filters(self):
        now = time.time()
        if self._flt is not None and now - self._flt_ts < 1800:
            return self._flt
        d = self._api("/mw-movie/anonymous/v1/get/filer/list")
        data = d.get("data") or {}
        fl = {}
        for tid in ["1", "2", "3", "4", "88"]:
            g = data.get(tid) or {}
            if not g:
                continue
            f = {}
            tl = g.get("typeList") or []
            pl = g.get("plotList") or []
            dl = g.get("districtList") or []
            yl = g.get("yearList") or []
            ll = g.get("languageList") or []
            if tid == "1":
                if tl:
                    f["类型"] = [{"n": "全部", "v": ""}] + [
                        {"n": i.get("itemText"), "v": "v_class=" + str(i.get("itemText"))} for i in tl
                    ]
            else:
                if tl:
                    f["子类"] = [{"n": "全部", "v": ""}] + [
                        {"n": i.get("itemText"), "v": "type=" + str(i.get("itemValue"))} for i in tl
                    ]
                src = pl if pl else []
                if src:
                    f["题材"] = [{"n": "全部", "v": ""}] + [
                        {"n": i.get("itemText"), "v": "v_class=" + str(i.get("itemText"))} for i in src
                    ]
            if dl:
                f["地区"] = [{"n": "全部", "v": ""}] + [
                    {"n": i.get("itemText"), "v": "area=" + str(i.get("itemText"))} for i in dl
                ]
            if yl:
                f["年份"] = [{"n": "全部", "v": ""}] + [
                    {"n": i.get("itemText"), "v": "year=" + str(i.get("itemText"))} for i in yl
                ]
            if ll:
                f["语言"] = [{"n": "全部", "v": ""}] + [
                    {"n": i.get("itemText"), "v": "lang=" + str(i.get("itemText"))} for i in ll
                ]
            f["排序"] = [{"n": "默认", "v": ""}] + list(SORTS)
            fl[tid] = f
        if fl:
            self._flt = fl
            self._flt_ts = now
        return fl or {}

    def _pic(self, url):
        u = (url or "").strip()
        if not u:
            return ""
        if "obs." in u and u.lower().split("?")[0].endswith((".webp", ".avif")) and "x-image-process" not in u:
            return u + "?x-image-process=image/format,jpg"
        return u

    def _vod(self, it):
        vid = it.get("vodId")
        if vid is None:
            return None
        pic = self._pic(it.get("vodPic") or it.get("vodPicSlide") or "")
        rem = it.get("vodRemarks") or ""
        if not rem:
            rem = it.get("vodVersion") or ""
        year = it.get("vodYear") or ""
        if not year:
            pub = it.get("vodPubdate") or ""
            year = pub[:4] if len(pub) >= 4 else ""
        return {
            "vod_id": str(vid),
            "vod_name": it.get("vodName") or "",
            "vod_pic": pic,
            "vod_remarks": rem,
            "vod_year": str(year),
        }

    def _vods(self, lst):
        out = []
        seen = set()
        for it in lst or []:
            v = self._vod(it)
            if not v or not v["vod_name"]:
                continue
            if v["vod_id"] in seen:
                continue
            seen.add(v["vod_id"])
            out.append(v)
        return out

    def _page(self, d, key=None, pg=1):
        data = d.get("data") or {}
        if key:
            data = data.get(key) or {}
        lst = self._vods(data.get("list") or [])
        total = data.get("totalCount") or 0
        pc = data.get("totalPage") or 0
        try:
            total = int(total)
        except Exception:
            total = 0
        try:
            pc = int(pc)
        except Exception:
            pc = 0
        if pc <= 0:
            pc = pg + 1 if len(lst) >= 20 else pg
            if pc < 1:
                pc = 1
        params = {"page": pg, "pagecount": pc, "limit": 20, "total": total if total else len(lst) * pc}
        return params, lst

    def homeContent(self, filter=False):
        res = {"class": CLASSES, "filters": {}}
        try:
            fl = self._filters()
            if isinstance(filter, dict):
                pass
            res["filters"] = fl
        except Exception:
            res["filters"] = {}
        return res

    def homeVideoContent(self):
        try:
            d = self._api("/mw-movie/anonymous/v1/home/all/list")
            data = d.get("data") or {}
            out = []
            seen = set()
            for k in [
                "homeManagerPageData",
                "homeNewMoviePageData",
                "homeBroadcastPageData",
                "newestTvPageData",
                "newestVarietyPageData",
                "newestCartoonPageData",
                "newestShortTvPageData",
            ]:
                for v in self._vods((data.get(k) or {}).get("list") or []):
                    if v["vod_id"] in seen:
                        continue
                    seen.add(v["vod_id"])
                    out.append(v)
            if not out:
                d2 = self._api("/mw-movie/anonymous/home/hotSearch")
                out = self._vods(d2.get("data") or [])
            return {"page": 1, "pagecount": 1, "limit": len(out), "total": len(out), "list": out}
        except Exception:
            return {"page": 1, "pagecount": 1, "limit": 0, "total": 0, "list": []}

    def _ext(self, extend):
        e = {}
        if isinstance(extend, dict):
            for k, v in extend.items():
                if v is None:
                    continue
                sv = str(v)
                if sv not in ("", "null", "undefined"):
                    e[str(k)] = sv
        else:
            s = str(extend or "").strip()
            if s.startswith("{"):
                try:
                    for k, v in (json.loads(s) or {}).items():
                        if v is None:
                            continue
                        sv = str(v)
                        if sv not in ("", "null", "undefined"):
                            e[str(k)] = sv
                except Exception:
                    pass
            elif s:
                for k, v in parse_qsl(s.lstrip("?&")):
                    if v not in ("", "null", "undefined"):
                        e[k] = v
        return e

    def _rank_data(self):
        now = time.time()
        if self._rank is not None and now - self._rank_ts < 600:
            return self._rank
        d = self._api("/mw-movie/anonymous/rank/all")
        data = d.get("data") or {}
        if not data:
            d = self._api("/mw-movie/anonymous/v1/rank/all")
            data = d.get("data") or {}
        if data:
            self._rank = data
            self._rank_ts = now
        return data

    def _rank_list(self, key):
        grp = (self._rank_data() or {}).get(key)
        out = []
        if isinstance(grp, list):
            out = list(grp)
        elif isinstance(grp, dict):
            for g in ["1", "2", "3"]:
                out.extend(grp.get(g) or [])
        seen = set()
        res = []
        for it in out:
            vid = it.get("vodId")
            if vid is None or vid in seen:
                continue
            seen.add(vid)
            res.append(it)
        return res

    def _rank_cards(self):
        out = []
        for key in RANK_ORDER:
            lst = self._rank_list(key)
            if not lst:
                continue
            title = RANK_TITLE.get(key, key)
            pic = lst[0].get("vodPic") or ""
            out.append(
                {
                    "vod_id": "rk$%s" % key,
                    "vod_name": title + "榜",
                    "vod_pic": pic,
                    "vod_remarks": "%d部" % len(lst),
                    "vod_tag": "folder",
                }
            )
        return out

    def categoryContent(self, tid, pg, filter=False, extend=None):
        tid = str(tid or "")
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        if tid == "rank":
            cards = self._rank_cards()
            return {"page": 1, "pagecount": 1, "limit": 20, "total": len(cards), "list": cards}
        if tid.startswith("rk$"):
            key = tid.split("$")[1] if "$" in tid else ""
            vods = self._vods(self._rank_list(key))
            return {"page": 1, "pagecount": 1, "limit": 20, "total": len(vods), "list": vods}
        ext = self._ext(extend)
        params = {"type1": tid, "pageNum": pg, "pageSize": 20}
        for k in ["type", "v_class", "area", "year", "lang", "sort", "sortBy"]:
            if ext.get(k):
                params[k] = ext[k]
        if "sort" not in params:
            params["sort"] = "1"
            params["sortBy"] = "1"
        d = self._api("/mw-movie/anonymous/video/list", params)
        p, lst = self._page(d, None, pg)
        return {"page": p["page"], "pagecount": p["pagecount"], "limit": p["limit"], "total": p["total"], "list": lst}

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, list) else ids).strip()
        if not vid:
            return {"list": []}
        d = self._api("/mw-movie/anonymous/video/detail", {"id": vid})
        v = d.get("data") or {}
        if not v:
            return {"list": []}
        eps = v.get("episodeList") or []
        lines = []
        names = []
        if eps:
            first = eps[0].get("nid")
            pd = self._api("/mw-movie/anonymous/v2/video/episode/url", {"id": vid, "sid": 1, "nid": first})
            resl = ((pd.get("data") or {}).get("list")) or []
            resl = [x for x in resl if str(x.get("url") or "").startswith("http")]
            resl.sort(key=lambda x: int(x.get("resolution") or 0), reverse=True)
            for r in resl:
                rn = r.get("resolutionName") or ("%sp" % (r.get("resolution") or ""))
                res = r.get("resolution") or 0
                seg = []
                for e in eps:
                    nid = e.get("nid")
                    name = e.get("name") or e.get("sort") or ""
                    if nid is None:
                        continue
                    seg.append("%s$%s|%s|%s" % (name, vid, nid, res))
                if not seg:
                    continue
                names.append(rn)
                lines.append("#".join(seg))
        if not lines:
            seg = ["%s$%s|%s|0" % (e.get("name") or e.get("sort") or "", vid, e.get("nid")) for e in eps if e.get("nid") is not None]
            if seg:
                names.append(v.get("vodVersion") or "线路")
                lines.append("#".join(seg))
        vod = {
            "vod_id": str(v.get("vodId") or vid),
            "vod_name": v.get("vodName") or "",
            "vod_pic": self._pic(v.get("vodPic") or ""),
            "vod_year": str(v.get("vodYear") or ""),
            "vod_area": v.get("vodArea") or "",
            "vod_lang": v.get("vodLang") or "",
            "vod_remarks": v.get("vodRemarks") or v.get("vodVersion") or "",
            "vod_actor": v.get("vodActor") or "",
            "vod_director": v.get("vodDirector") or "",
            "vod_content": v.get("vodContent") or v.get("vodBlurb") or "",
            "vod_play_from": "$$$".join(names),
            "vod_play_url": "$$$".join(lines),
        }
        if v.get("typeName"):
            vod["vod_remarks"] = (vod["vod_remarks"] + " " + str(v.get("typeName"))).strip()
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        kw = str(key or "").strip()
        if not kw:
            return {"page": 1, "pagecount": 1, "limit": 20, "total": 0, "list": []}
        d = self._api(
            "/mw-movie/anonymous/video/searchByWord",
            {"keyword": kw, "pageNum": pg, "pageSize": 20},
        )
        data = d.get("data") or {}
        res = data.get("result") or {}
        lst = self._vods(res.get("list") or [])
        total = res.get("totalCount") or 0
        pc = res.get("totalPage") or 0
        try:
            total = int(total)
        except Exception:
            total = 0
        try:
            pc = int(pc)
        except Exception:
            pc = 0
        if pc <= 0:
            pc = pg + 1 if len(lst) >= 20 else pg
            if pc < 1:
                pc = 1
        return {"page": pg, "pagecount": pc, "limit": 20, "total": total if total else len(lst) * pc, "list": lst}

    def _probe(self, url):
        try:
            r = self.session.get(url, headers={"User-Agent": UA, "Referer": self.host + "/"}, timeout=12, stream=True, verify=False)
            data = next(r.iter_content(2048), b"") or b""
            ctype = (r.headers.get("Content-Type") or "").lower()
            r.close()
            if not data:
                return ""
            if b"#EXTM3U" in data:
                return url
            if "video/" in ctype or data[4:12].find(b"ftyp") >= 0:
                return url
            return ""
        except Exception:
            return ""

    def playerContent(self, flag, id, vipFlags=None):
        hdr = {
            "User-Agent": UA,
            "Referer": self.host + "/",
            "Origin": self.host,
        }
        parts = str(id or "").split("|")
        if len(parts) < 3:
            return {"parse": 0, "playUrl": "", "url": "", "header": hdr}
        vid, nid, res = parts[0], parts[1], parts[2]
        try:
            resv = int(res)
        except Exception:
            resv = 0
        d = self._api("/mw-movie/anonymous/v2/video/episode/url", {"id": vid, "sid": 1, "nid": nid})
        lst = ((d.get("data") or {}).get("list")) or []
        cand = [x for x in lst if str(x.get("url") or "").startswith("http")]
        if resv:
            cand.sort(key=lambda x: 0 if int(x.get("resolution") or 0) == resv else 1)
        else:
            cand.sort(key=lambda x: int(x.get("resolution") or 0), reverse=True)
        for x in cand:
            u = x.get("url") or ""
            if not u:
                continue
            if self._probe(u):
                return {"parse": 0, "playUrl": "", "url": u, "header": hdr}
            if "sign=" in u or "token=" in u:
                return {"parse": 0, "playUrl": "", "url": u, "header": hdr}
        return {"parse": 0, "playUrl": "", "url": "", "header": hdr}
