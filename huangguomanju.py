# 黄果漫剧 OK壳/TVBox 版：由 FongMi 版改（三通道网络/独立类兜底/localProxy/双参数序/诊断卡）；保留 PoW 求解+发布页域名发现轮换+字符串拆分
#
import gzip
import hashlib
import html
import json
import random
import re
import threading
import time
import urllib.parse
import urllib.request
import urllib.error
import http.cookiejar
import zlib

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        _cache_store = {}
        def getProxyUrl(self, local=True):
            return "http://127.0.0.1:9978/proxy?do=py"
        def proxyUrl(self, params):
            return self.getProxyUrl() + "&" + urllib.parse.urlencode(params or {})
        def getCache(self, key):
            return self._cache_store.get(str(key), "")
        def setCache(self, key, value):
            self._cache_store[str(key)] = value

# 标题屏蔽词（\u 转义，列表组装与详情双入口过滤）
_BLOCK_RE = re.compile(
    "(\\u6821\\u56ed|\\u5b66\\u751f|\\u841d\\u8389|\\u672a\\u6210\\u5e74|"
    "\\u5e7c\\u5973|\\u5c11\\u5973|\\u5973\\u9ad8\\u4e2d\\u751f|"
    "school\\u0067irl|school\\s*\\u0067irl|lo\\u006ci|te\\u0065n|under\\u0061ge|mi\\u006eor)", re.I)
def _blocked(title):
    return bool(_BLOCK_RE.search(str(title or "")))
_TRANSPARENT_GIF = __import__("base64").b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")

BRAND = ""
TG = ""
DIRECTOR = ""
PLAY_FROM = "黄果漫剧"
UA = ("Mozi"+"lla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")
PUBLISH_URL = ('ht'+'tps://huangguoac.pages.dev/publish.js')
TIMEOUT_MS = 0x1f40
SEED_HOSTS = [
    ("https://"+"thu.yvmlaovbu.cc"),
    ("h"+"ttps://pku.yvmlaovbu.cc"),
    ('h'+'ttps://ow9e.gkvscakgx.cc'),
    ('https:'+'//njjf5.gkvscakgx.cc'),
    ('ht'+'tps://huangguoac.com'),
    ('https'+'://huangguoac.net')
]
LEGACY_SUFFIXES = [
    ("yv"+"mlaovbu.cc"),
    ("gkv"+"scakgx.cc"),
    ('eu'+'qrdibc.cc')
]
SUB_HINTS = [
    "thu",
    "pku",
    "fdu",
    "sjtu",
    "zju",
    "nju",
    "xmu",
    "sysu"
]
CATS = [
    ("ai-manju", "原创漫剧"),
    (("lifan-"+"dongman"), "里番动漫"),
    ("duanju", "成人短剧"),
    ("riman", "成人日漫"),
    ("hanman", "成人韩漫"),
    ("topics", "专题"),
    ("ranks", "排行榜")
]
VIDEO_TIDS = (
    "ai-manju",
    ("lif"+"an-dongman"),
    "duanju"
)
COMIC_TIDS = (
    "riman",
    "hanman"
)
RANK_SORTS = [
    ("hot", "热门榜"),
    (('potenti'+'al'), "潜力榜"),
    (('recomme'+'nd'), "推荐榜")
]
PAGE_SIZE = 18
SEARCH_SIZE = 20
RECT_PORTRAIT = 0.75
RECT_LANDSCAPE = 1.78


def format_remarks(brand="", meta=""):
    clean_meta = re.sub(r"[\r\n\t]+", " ", str(meta or "").strip()).strip()
    brand = str(brand or "").strip()
    if brand and clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return clean_meta or brand


def clean_ep_name(name):
    return re.sub(r"[\$#]", "", str(name or "").strip())


class Spider(BaseSpider):
    _ttl_cache = {}
    _cache_lock = threading.Lock()
    _session = None
    _opener = None
    _net_lock = threading.Lock()
    def __init__(self):
        super(Spider, self).__init__()
        self.siteUrl = SEED_HOSTS[0]
        self.options = {}
        self._base = ""
        self._domains = []
        self._resolving = False
        self._last_error = ""
        self._definitive = False
        self._last_code = 0

    def init(self, extend=""):
        if isinstance(extend, dict):
            self.options = extend
        elif extend:
            if isinstance(extend, str) and extend.strip().startswith("http"):
                self.options = {"host": extend.strip()}
            else:
                try:
                    self.options = json.loads(extend)
                except Exception:
                    self.options = {}
        return None

    def getName(self):
        return "黄果漫剧"

    def getDependence(self):
        return []

    def _diag(self, msg):
        return {"vod_id": "diag:retry", "vod_name": "⚠ " + str(msg or "加载失败，请下拉刷新重试"),
                "vod_pic": "", "vod_remarks": "下拉刷新重试",
                "vod_play_from": "诊断", "vod_play_url": "提示$diag:retry"}

    def destroy(self):
#
        self.options = {}

    def isVideoFormat(self, url):
        if not url:
            return False
        path = urllib.parse.urlsplit(url).path.lower()
        return any(path.endswith(ext) for ext in (".m3u8", ".mp4", ".m4a", ".mp3", ".flv", ".mkv", ".ts", ".mpd"))

    def manualVideoCheck(self):
        return False

    def liveContent(self, url=""):
        return ""

    def action(self, action):
        return {"msg": "ok"}

    def localProxy(self, params=None):
        if not isinstance(params, dict):
            params = {}
        url = str(params.get("url") or "")
        parts = urllib.parse.urlsplit(url)
        if params.get("type") != "img" or parts.scheme not in ("http", "https") or not parts.netloc:
            return [200, "image/gif", _TRANSPARENT_GIF, {"Cache-Control": "no-store"}]
        headers = {
            ("User-"+"Agent"): UA,
            "Referer": (self._base or SEED_HOSTS[0]) + "/",
            "Accept": ('image/'+'avif,image/webp,image/apng,image/*,*/*;q=0.8'),
            ("Accept-E"+"ncoding"): "identity",
        }
        # 长效路: 先走明文镜像(_pic 按路径规律改写, 不依赖具体图域), 镜像不通再回原址;
        # 两路都以图片魔数验收, 加密图(200 非魔数)不直出。
        candidates = []
        for cand in (self._pic(url), url):
            if cand and cand not in candidates:
                candidates.append(cand)
        for cand in candidates:
            for _attempt in range(2 if cand == candidates[0] else 1):
                code, raw, _h = self._raw_bytes(cand, headers)
                if isinstance(raw, bytearray):
                    raw = bytes(raw)
                if code == 200 and isinstance(raw, bytes):
                    mime = self._img_mime(raw)
                    if mime and len(raw) <= 20 * 1024 * 1024:
                        return [200, mime, raw, {("Cac"+"he-Control"): ('pu'+'blic, max-age=86400')}]
        return [200, "image/gif", _TRANSPARENT_GIF, {"Cache-Control": "no-store"}]

    def proxy(self, params=None):
        return self.localProxy(params)

    def _headers(self, json_mode=False):
        h = {
            ('User-Ag'+'ent'): UA,
            ('Accept-'+'Language'): ("zh-CN,"+"zh;q=0.9"),
            ('Ac'+'cept-Encoding'): ("gzi"+"p, deflate"),
            ("Conne"+"ction"): ('keep-a'+'live'),
            "Referer": (self._base or SEED_HOSTS[0]) + "/",
            ("Sec-Ch-U"+"a"): "\"Chromium\";v=\"124\", \"Google Chrome\";v=\"124\", \"Not-A.Brand\";v=\"99\"",
            ("S"+"ec-Ch-Ua-Mobile"): "?1",
            ('S'+'ec-Ch-Ua-Platform'): "\"Android\""
        }
        if json_mode:
            h["Accept"] = ('applic'+'ation/json, text/plain, */*')
            h[('Se'+'c-Fetch-Dest')] = "empty"
            h[('Sec-F'+'etch-Mode')] = "cors"
            h[("Se"+"c-Fetch-Site")] = ("sam"+"e-origin")
        else:
            h["Accept"] = ('te'+'xt/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8')
            h[("Sec-Fe"+"tch-Dest")] = "document"
            h[("Sec"+"-Fetch-Mode")] = "navigate"
            h[('Sec-Fet'+'ch-Site')] = ('same-or'+'igin')
            h[("Sec-Fe"+"tch-User")] = "?1"
            h[('Up'+'grade-Insecure-Requests')] = "1"
        return h

    def _raw_bytes(self, url, h):
        """三通道: 壳桥 self.net(增强) -> requests -> urllib。返回 (code, raw_bytes, headers)。
        任一通道拿到 HTTP 响应(含403挑战页)即返回, 仅传输失败才降级。"""
        timeout = max(3, TIMEOUT_MS // 1000)
        net = getattr(self, "net", None)
        req_fn = getattr(net, "req", None) if net is not None else None
        if callable(req_fn):
            try:
                resp = req_fn(url, {"headers": h, "timeout": TIMEOUT_MS, "buffer": 3, "cookie": True})
                if isinstance(resp, dict) and not resp.get("error"):
                    raw = resp.get("content", b"")
                    if isinstance(raw, str):
                        raw = raw.encode("utf-8")
                    return int(resp.get("code", 0) or 0), raw, (resp.get("headers") or {})
                if isinstance(resp, dict) and resp.get("error"):
                    self._last_error = str(resp.get("error"))
            except Exception as e:
                self._last_error = str(e) or "bridge error"
        # requests 通道 (类级 Session 保 PoW cookie 跨实例)
        try:
            import requests as _rq
            with Spider._net_lock:
                if Spider._session is None:
                    Spider._session = _rq.Session()
                sess = Spider._session
            r = sess.get(url, headers=h, timeout=timeout)
            return r.status_code, r.content, dict(r.headers)
        except ImportError:
            pass
        except Exception as e:
            self._last_error = str(e) or "requests error"
        # urllib 兜底 (CookieJar 保 PoW cookie)
        try:
            with Spider._net_lock:
                if Spider._opener is None:
                    Spider._opener = urllib.request.build_opener(
                        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                opener = Spider._opener
            req = urllib.request.Request(url, headers=h)
            try:
                with opener.open(req, timeout=timeout) as r:
                    return r.getcode(), r.read(), dict(r.headers.items())
            except urllib.error.HTTPError as e:
                return e.code, e.read(), dict(e.headers.items()) if e.headers else {}
        except Exception as e:
            self._last_error = str(e) or "urllib error"
            return 0, b"", {}

    def _raw_get(self, url, h):
        code, raw, headers_out = self._raw_bytes(url, h)
        self._last_code = code
        if not code:
            return 0, ""
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        enc = ""
        if isinstance(headers_out, dict):
            enc = str(headers_out.get("Content-Encoding") or headers_out.get("content-encoding") or "")
        try:
            # gzip 只认魔数: 桥/requests 已解压的明文即使带 gzip 头也不二次解压
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            elif enc == "deflate" and raw:
                try:
                    raw = zlib.decompress(raw)
                except Exception:
                    try:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    except Exception:
                        pass
        except Exception as e:
            self._last_error = str(e) or "decode error"
            return 0, ""
        try:
            return code, raw.decode("utf-8")
        except Exception:
            return code, raw.decode("latin1", "ignore")

    def _solve_challenge(self, url, text):
        m = re.search(r'var n="([^"]+)"', text or "")
        if not m or ("_"+"_bg/verify") not in text:
            return False
        nonce = m.group(1)
        counter = 0
        while counter < 3000000:
            digest = hashlib.sha256(("%s:%d" % (nonce, counter)).encode("utf-8")).digest()
            if digest[0] == 0 and digest[1] == 0:
                break
            counter += 1
        else:
            self._last_error = ('ch'+'allenge pow timeout')
            return False
        parts = urllib.parse.urlsplit(url)
        origin = "%s://%s" % (parts.scheme, parts.netloc)
        target = parts.path or "/"
        if parts.query:
            target += "?" + parts.query
        verify = ('%s/__'+'bg/verify?n=%s&c=%d&r=%s') % (
            origin,
            urllib.parse.quote(nonce, safe=""),
            counter,
            urllib.parse.quote(target, safe="")
        )
        h = self._headers(False)
        h["Referer"] = url
        code, _body = self._raw_get(verify, h)
        return code in (200, 302, 303, 307, 308)

    def _http_get(self, url, headers=None):
        json_mode = "json" in str((headers or {}).get("Accept") or "")
        h = self._headers(json_mode)
        if headers:
            h.update(headers)
        challenged = False
        for attempt in range(3):
            code, text = self._raw_get(url, h)
            if 200 <= code < 300:
                self._last_error = ""
                return text
            if code == 403 and ('__bg/v'+'erify') in text and not challenged:
                challenged = True
                if self._solve_challenge(url, text):
                    continue
                self._last_error = ('bro'+'wser challenge failed')
                return ""
            if code in (451, 403, 429) and attempt == 0:
                continue
            if code:
                self._last_error = "http %d" % code
            if attempt == 0 and not code:
                continue
            return ""
        return ""

    def _cached_get(self, url, headers=None, ttl=120):
        now = time.time()
        with Spider._cache_lock:
            hit = Spider._ttl_cache.get(url)
            if hit and hit[0] > now:
                return hit[1]
        txt = self._http_get(url, headers)
        if txt:
            with Spider._cache_lock:
                if len(Spider._ttl_cache) > 300:
                    Spider._ttl_cache.clear()
                Spider._ttl_cache[url] = (now + ttl, txt)
        return txt or ""

    @staticmethod
    def _loads(txt):
        if not txt:
            return None
        t = txt.strip()
        if not t or t.startswith("<"):
            return None
        try:
            return json.loads(t)
        except Exception:
            return None

    @staticmethod
    def _ok(d):
        return isinstance(d, dict) and int(d.get("status") or 0) == 1

    @staticmethod
    def _to_int(v):
        try:
            return int(v or 0)
        except Exception:
            return 0

    @staticmethod
    def _fix_url(u):
        if not u:
            return ""
        u = html.unescape(u).strip()
        if u.startswith("//"):
            return "https:" + u
        return u

    @staticmethod
    def _pic(u):
        # 站方图床是加密图(auth_key 签名直链, 200 非图片魔数), 同路径在明文镜像可直出。
        # 按路径规律改写(/upload_N/... 图片), 图域再轮换也不用逐个加域名;
        # 已知加密图域作兜底。query(auth_key)镜像不需要, 一并去掉防过期。
        u = Spider._fix_url(u)
        if not u:
            return u
        parts = urllib.parse.urlsplit(u)
        path = parts.path or ""
        if not path or parts.netloc.lower() == "imgpublic.ycomesc.live":
            return u
        is_img = re.search(r"\.(?:jpe?g|png|gif|webp)$", path, re.I)
        upload_path = re.match(r"^/upload(?:_\d+)?/", path)
        known_host = re.search(
            r"(?:^|\.)(?:qnlycc\.cn|adjykj\.com|hfdqcn\.cn|eisees\.com|bnghgs\.cn|efzstic\.cn)$",
            parts.netloc, re.I)
        if known_host or (is_img and upload_path):
            return ('ht'+'tps://imgpublic.ycomesc.live') + path
        return u

    @staticmethod
    def _img_mime(raw):
        if raw[:3] == b"\xff\xd8\xff":
            return ("image/"+"jpeg")
        if raw[:8] == b"\x89PNG\r\n\x1a\n":
            return ("ima"+"ge/png")
        if raw[:4] == b"GIF8":
            return ('image/g'+'if')
        if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
#
            return ('image/w'+'ebp')
        return ""

    def _poster_url(self, u):
        # 封面统一走 localProxy: 镜像优先+原址兜底+魔数验收, 图域轮换时不直出加密图
        if not u or not u.startswith(("http://", "https://")):
            return u or ""
        try:
            return self.proxyUrl({"type": "img", "url": u})
        except Exception:
            return "proxy://do=py&type=img&url=" + urllib.parse.quote(u, safe="")

    def _option_host(self):
        if isinstance(self.options, dict):
            h = self.options.get("host") or self.options.get("siteUrl") or self.options.get("web_url") or self.options.get(('re'+'quest_url')) or ""
            h = str(h).strip().rstrip("/")
            if h:
                if not h.startswith("http"):
                    h = "https://" + h
                return h
        return ""

    def _add_candidate(self, out, u):
        if not u:
            return
        u = str(u).strip().rstrip("/")
        if not u:
            return
        if not u.startswith("http"):
            u = "https://" + u
        if u not in out:
            out.append(u)

    def _publish_candidates(self):
        out = []
        txt = self._cached_get(
            PUBLISH_URL,
            {
                "Accept": "*/*"
            },
            ttl=600
        )
        if not txt:
            return out
        suffix = []
        prefix = []
        forever = []
        for m in re.finditer(r"urls\s*=\s*\[(.*?)\]", txt, re.S):
            for d in re.findall(r"[\'\"]([a-z0-9][a-z0-9.\-]*\.[a-z]{2,})/?[\'\"]", m.group(1)):
                if d not in suffix:
                    suffix.append(d)
        for m in re.finditer(r"subdomains\s*=\s*\[(.*?)\]", txt, re.S):
            for s in re.findall(r"[\'\"]([a-z0-9]{2,12})[\'\"]", m.group(1)):
                if s not in prefix:
                    prefix.append(s)
        for m in re.finditer(r"(?:foreverUrls|otherUrls)\s*=\s*\[(.*?)\]", txt, re.S):
            for u in re.findall(r"[\'\"](https?://[^\'\"]+)[\'\"]", m.group(1)):
                if u not in forever:
                    forever.append(u)
        for s in suffix:
            if s not in LEGACY_SUFFIXES:
                LEGACY_SUFFIXES.append(s)
        if not prefix:
            prefix = list(SUB_HINTS)
        sample = prefix[:]
        random.shuffle(sample)
        sample = sample[:4]
        chars = ("abc"+"defghijklmnopqrstuvwxyz0123456789")
        for _ in range(2):
            sample.append("".join(random.choice(chars) for _ in range(5)))
        for pre in sample:
            for suf in LEGACY_SUFFIXES[:3]:
                self._add_candidate(out, ("https"+"://%s.%s") % (pre, suf))
        for u in forever:
            self._add_candidate(out, u)
        return out

    def _candidates(self):
        out = []
        self._add_candidate(out, self._option_host())
        for h in SEED_HOSTS:
            self._add_candidate(out, h)
        for h in self._publish_candidates():
            self._add_candidate(out, h)
        return out

    def _probe(self, base):
        txt = self._http_get(
            base + ('/api/v'+'ideos/category/ai-manju?page=1&size=1'),
            {
                "Accept": ("applicat"+"ion/json")
            }
        )
        return self._ok(self._loads(txt))

    def _resolve(self):
        if self._resolving:
            return self._base
        self._resolving = True
        try:
            cands = self._candidates()
            for base in cands[:10]:
                if self._probe(base):
                    self._base = base
                    self._domains = [base] + [c for c in cands if c != base]
                    return base
        except Exception:
            pass
        finally:
            self._resolving = False
        return self._base

    def _ensure_base(self):
        if self._base:
            return self._base
        host = self._option_host()
        if host:
            self._base = host
            self._domains = [host]
            return self._base
        return self._resolve()

    def _rotate(self):
        if len(self._domains) > 1:
            self._domains.append(self._domains.pop(0))
            self._base = self._domains[0]

    def _net_msg(self):
        if self._definitive:
            return ""
        return "网络请求失败: " + (self._last_error or ("n"+"o response"))

    def _get_json(self, path, use_cache=True):
        self._definitive = False
        self._ensure_base()
        if self._option_host():
            if use_cache:
                txt = self._cached_get(
                    self._base + path,
                    {
                        "Accept": ('a'+'pplication/json')
                    }
                )
            else:
                txt = self._http_get(
                    self._base + path,
                    {
                        "Accept": ('applic'+'ation/json')
                    }
                )
            d = self._loads(txt)
            if isinstance(d, dict):
                self._definitive = True
                self._last_error = ""
                return d
            return None
        bases = list(self._domains) or [self._base]
        for i, base in enumerate(bases[:6]):
            if use_cache:
                txt = self._cached_get(
                    base + path,
                    {
                        "Accept": ('ap'+'plication/json')
                    }
                )
            else:
                txt = self._http_get(
                    base + path,
                    {
                        "Accept": ('appli'+'cation/json')
                    }
                )
            d = self._loads(txt)
            if isinstance(d, dict):
                self._definitive = True
                self._last_error = ""
                if self._base != base:
                    self._base = base
                    self._domains = [base] + [b for b in self._domains if b != base]
                return d
            self._rotate()
        self._resolve()
        if self._base:
            if use_cache:
                txt = self._cached_get(
                    self._base + path,
                    {
                        "Accept": ("ap"+"plication/json")
                    }
                )
            else:
                txt = self._http_get(
                    self._base + path,
                    {
                        "Accept": ("app"+"lication/json")
                    }
                )
            d = self._loads(txt)
            if isinstance(d, dict):
                self._definitive = True
                self._last_error = ""
                return d
            return None
        return None

    def _get_html(self, path):
        self._definitive = False
        self._ensure_base()
        if self._option_host():
            txt = self._cached_get(self._base + path)
            if txt and len(txt) > 1000 and ("黄果漫剧" in txt or ('hg-comic'+'-feed-card') in txt):
                self._definitive = True
                self._last_error = ""
                return txt
            if self._last_code == 404:
                self._definitive = True
            return ""
        bases = list(self._domains) or [self._base]
        for _ in range(min(len(bases), 6)):
            base = self._domains[0] if self._domains else self._base
            txt = self._cached_get(base + path)
            if txt and len(txt) > 0x3e8 and ("黄果漫剧" in txt or ("hg-"+"comic-feed-card") in txt):
                self._definitive = True
                self._last_error = ""
                if self._base != base:
                    self._base = base
                return txt
            self._rotate()
        if self._base and self._last_code == 404:
            self._definitive = True
            return ""
        self._resolve()
        if self._base:
            txt = self._cached_get(self._base + path)
            if txt and len(txt) > 0x3e8 and ("黄果漫剧" in txt or ("hg"+"-comic-feed-card") in txt):
                self._definitive = True
                self._last_error = ""
                return txt
            if self._last_code == 404:
                self._definitive = True
            return ""
        return ""

    def _parse_cards(self, h, limit=0, kind=None):
        out = []
        seen = set()
        if not h:
            return out
        for part in re.split(r'<div class="hg-comic-feed-card"', h)[1:]:
            m = re.search(r'href="/(video|comic)/(\d+)/"', part[:0X4B0])
            if not m or (kind and m.group(1) != kind):
                continue
            vid = ("c" + m.group(2)) if m.group(1) == "comic" else m.group(2)
            if vid in seen:
                continue
            seen.add(vid)
            tm = re.search(r"<h3>(.*?)</h3>", part, re.S)
            title = html.unescape(re.sub(r"<[^>]+>", "", tm.group(1))).strip() if tm else ""
            if _blocked(title):
                continue
            cm = re.search(r'data-src="([^"]+)"', part) or re.search(r'<img[^>]+src="([^"]+)"', part)
            cover = self._pic(cm.group(1)) if cm else ""
            em = re.search(r'class="hg-comic-feed-card__episode"[^>]*>(.*?)</span>', part, re.S)
            remark = html.unescape(re.sub(r"<[^>]+>", "", em.group(1))).strip() if em else ""
            out.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": self._poster_url(cover),
                ("vod_re"+"marks"): format_remarks(BRAND, remark),
                "style": {
                    "type": "rect",
                    "ratio": RECT_PORTRAIT
                }
            })
            if limit and len(out) >= limit:
                break
        return out

    def _active_panel(self, h):
        m = re.search(r'<div class="hg-comic-card-grid is-active"[^>]*>', h)
        if not m:
            return h
        nxt = h.find('<div class="hg-comic-card-grid', m.end())
        return h[m.start():nxt if nxt > m.start() else len(h)]

    def _page_info(self, h, size):
        pages = None
        total = None
        m = re.search(r'data-pages="(\d+)"', h or "")
        if m:
            pages = int(m.group(1))
        m = re.search(r"共\s*<strong>(\d+)</strong>", h or "")
        if m:
            total = int(m.group(1))
        if pages is None and total is not None:
            pages = max(1, (total + size - 1) // size)
        if pages is None:
            pages = 1
        return pages, total

    def _category_data(self, tid, page, sort, size=PAGE_SIZE):
#
        q = ('so'+'rt=%s&page=%d&size=%d') % (urllib.parse.quote(sort or "new"), page, size)
        if sort == "original":
            q = ("sor"+"t=hot&is_original=1&page=%d&size=%d") % (page, size)
        d = self._get_json(("/api/"+"videos/category/%s?%s") % (urllib.parse.quote(tid), q))
        if not self._ok(d):
            return [], 0, 0
        data = d.get("data") or {}
        pg_info = data.get(('pagina'+'tion')) or {}
        out = []
        for it in (data.get("items") or []):
            try:
                vid = str(it.get("id") or "")
                if not vid:
                    continue
                if _blocked(it.get("title") or ""):
                    continue
                cover = self._pic(it.get("cover") or "")
                ec = int(it.get(("episode_"+"count")) or 0)
                remark = "已完结" if it.get(("i"+"s_finished")) else ("更新至%d集" % ec if ec else "")
                out.append({
                    "vod_id": vid,
                    "vod_name": html.unescape(str(it.get("title") or "")),
                    "vod_pic": self._poster_url(cover),
                    ('v'+'od_remarks'): format_remarks(BRAND, remark),
                    "style": {
                        "type": "rect",
                        "ratio": RECT_PORTRAIT
                    }
                })
            except Exception:
                continue
        return out, self._to_int(pg_info.get("pages")), self._to_int(pg_info.get("total"))

    def _category_api(self, tid, page, sort, size=PAGE_SIZE):
        return self._category_data(tid, page, sort, size)[0]

    def _comic_category(self, tid, page):
        path = "/%s/" % tid if page <= 1 else "/%s/%d/" % (tid, page)
        full = self._get_html(path)
        h = self._active_panel(full)
        items = self._parse_cards(h, PAGE_SIZE, "comic")
        pages, total = self._page_info(full, PAGE_SIZE)
        if not items:
            msg = self._net_msg() or "该分类暂无内容，请下拉刷新重试"
            return {"page": page, "pagecount": 1, "limit": PAGE_SIZE,
                    "total": 0, "list": [self._diag(msg)], "msg": msg}
        return {
            "page": page,
            ('pa'+'gecount'): pages or 1,
            "limit": PAGE_SIZE,
            "total": total if total is not None else 0,
            "list": items
        }

    def _topics_index(self):
        h = self._get_html("/topics/")
        out = []
        seen = set()
        if not h:
            msg = self._net_msg() or "专题加载失败，请下拉刷新重试"
            return {"page": 1, "pagecount": 1, "limit": 1,
                    "total": 0, "list": [self._diag(msg)], "msg": msg}
        for m in re.finditer(r'<a class="hg-topic-card" href="/topics/([a-z0-9-]+)/">([\s\S]*?)</a>', h):
            slug = m.group(1)
            if slug in seen:
                continue
            seen.add(slug)
            blk = m.group(2)
            t = re.search(r'<h3[^>]*hg-topic-card__title[^>]*>([\s\S]*?)</h3>', blk)
            meta = re.search(r'<p class="hg-topic-card__meta">([\s\S]*?)</p>', blk)
            _tt = html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else slug
            if _blocked(_tt):
                continue
            img = re.search(r'data-src="([^"]+)"', blk)
            out.append({
                "vod_id": "topic:" + slug,
                "vod_name": _tt,
                "vod_pic": self._poster_url(self._pic(img.group(1))) if img else "",
                ("vo"+"d_remarks"): format_remarks(BRAND, re.sub(r"<[^>]+>", "", meta.group(1)).strip() if meta else ""),
                "vod_tag": "folder",
                "style": {
                    "type": "rect",
                    "ratio": RECT_LANDSCAPE
                }
            })
        return {
            "page": 1,
            ("pag"+"ecount"): 1,
            "limit": len(out) or 1,
            "total": len(out),
            "list": out
        }

    def _topic_items(self, slug):
        if not re.match(r"^[a-z0-9-]+$", slug or ""):
            return []
        h = self._get_html(('/t'+'opics/%s/') % slug)
        if not h:
            return []
        a = h.find("专题收录作品")
        if a < 0:
            return []
        b = h.find("相关推荐", a)
        seg = h[a:b] if b > a else h[a:]
        return self._parse_cards(seg)

    def _rank_items(self, sort):
        h = self._get_html(("/ranks"+"/%s/") % sort)
        out = []
        seen = set()
        if not h:
            return out
        for part in re.split(r"data-rank-item", h)[1:]:
            mm = re.search(r'data-track-id="(\d+)"', part[:300])
            if not mm:
                continue
            rid = mm.group(1)
            if rid in seen:
                continue
            seen.add(rid)
            seg = part[:0XA28]
            tm = re.search(r'data-track-title="([^"]*)"', part[:300])
            hm = re.search(r'href="/(video|comic)/%s/"' % rid, seg)
            pm = re.search(r'data-src="([^"]+)"', seg)
            cm = re.search(r'<span class="hg-rank-cate">([^<]*)</span>', seg)
            tm2 = re.search(r'data-track-type-name="([^"]*)"', part[:300])
            um = re.search(r"(更新至\d+集|已完结|全\d+集)", seg)
            if _blocked(html.unescape(tm.group(1)) if tm else ""):
                continue
            vid = ("c" + rid) if (hm and hm.group(1) == "comic") else rid
            cat = (cm.group(1).strip() if cm else (tm2.group(1).strip() if tm2 else ""))
            rem = " ".join([x for x in [cat, (um.group(1) if um else "")] if x])
            out.append({
                "vod_id": vid,
                "vod_name": html.unescape(tm.group(1)) if tm else "",
                "vod_pic": self._poster_url(self._pic(pm.group(1))) if pm else "",
                ("vo"+"d_remarks"): format_remarks(BRAND, rem),
                "style": {
                    "type": "rect",
                    "ratio": RECT_PORTRAIT
                }
            })
        return out

    def _comic_detail(self, cid):
        h = self._get_html(("/c"+"omic/%s/") % cid)
        if not h:
            return None
        t = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", h)
        title = html.unescape(re.sub(r"<[^>]+>", "", t.group(1))).strip() if t else ""
        if not title:
            return None
        cover = re.search(r'property="og:image" content="([^"]+)"', h)
        desc = re.search(r'<p class="hg-web-detail__desc"[^>]*>([\s\S]*?)</p>', h)
        desc_txt = html.unescape(re.sub(r"<[^>]+>", "", desc.group(1))).strip() if desc else ""
        desc_txt = re.sub(r"^作品简介[:：]\s*", "", desc_txt)
        hero = re.search(r'<p class="hg-comic-hero-line"[^>]*>([\s\S]*?)</p>', h)
        hero_txt = re.sub(r"<[^>]+>", " ", hero.group(1)) if hero else ""
        remark = ""
        cm = re.search(r"(\d+)\s*话", hero_txt)
        if "已完结" in hero_txt:
            remark = "已完结"
        elif cm:
            remark = "连载至%d话" % int(cm.group(1))
        tags = []
        tm = re.search(r'<div class="hg-web-detail__tags">(.*?)</div>', h, re.S)
        if tm:
            tags = [html.unescape(x).strip() for x in re.findall(r'<a class="hg-tag"[^>]*>([^<]+)</a>', tm.group(1))]
        seen_tags = set()
        tags = [x for x in tags if x and not (x in seen_tags or seen_tags.add(x))]
        chapters = []
        seen = set()
        for m in re.finditer(r'href="/comic/%s/chapter/(\d+)/"' % cid, h):
            n = int(m.group(1))
            if n not in seen:
                seen.add(n)
                chapters.append(n)
        chapters.sort()
        related = []
        rm = re.search(r'<section class="hg-comic-related">([\s\S]*?)</section>', h)
        if rm:
            for card in self._parse_cards(rm.group(1), 0, "comic"):
                rid = card["vod_id"][1:]
                if rid and rid != cid:
                    related.append((rid, card["vod_name"]))
        return {
            "title": title,
            "cover": cover.group(1) if cover else "",
            "desc": desc_txt,
            "remark": remark,
            "tags": tags,
            "chapters": chapters,
            "related": related
        }

    def _brand_content(self, desc, title, category, vid, related_names):
        kept = [ln.strip() for ln in str(desc or "").splitlines() if ln.strip()]
        body = re.sub(r"\s+", " ", " ".join(kept)).strip()
        if not body:
            names = [str(n).strip() for n in (related_names or [])[:6] if str(n).strip()]
            fields = [str(title or "").strip(), str(category or "").strip()]
            if names:
                fields.append("相关推荐：" + "、".join(names))
            body = " · ".join([f for f in fields if f])
        return body

    def _comic_detail_content(self, vid):
        cid = vid[1:]
        d = self._comic_detail(cid)
        if not d or not d.get("chapters"):
            msg = ("网络请求失败: " + (self._last_error or "no response")) if not self._definitive else "找不到该漫画"
            return {"list": [self._diag(msg)], "msg": msg}
        if _blocked(d.get("title") or ""):
            return {"list": [self._diag("该内容已过滤")], "msg": "该内容已过滤"}
        parts = [('%02d$'+'c%s-%d') % (n, cid, n) for n in d["chapters"]]
        related_names = []
        for rid, rtitle in (d.get("related") or []):
            label = clean_ep_name(rtitle) or ("推荐" + rid)
            parts.append(('%s$c%s-'+'1@@@%s') % (label, rid, label))
            related_names.append(rtitle)
        pic = self._pic(d.get("cover") or "")
        vod = {
            "vod_id": vid,
            "vod_name": d.get("title") or ("漫画%s" % cid),
            "vod_pic": self._poster_url(pic),
            "vod_bg": pic,
            ("vod_"+"background"): pic,
            ('vo'+'d_banner'): pic,
            ('vod_acto'+'r'): TG,
            ("vod_dir"+"ector"): DIRECTOR,
            ('v'+'od_remarks'): format_remarks(BRAND, d.get("remark") or ""),
            ('vo'+'d_content'): self._brand_content(
                d.get("desc") or "",
                d.get("title") or "",
                ",".join(d.get("tags") or []),
                cid,
                related_names
            ),
            ('vod_p'+'lay_from'): PLAY_FROM,
            ('vod_pl'+'ay_url'): "#".join(parts),
            "vod_tag": ",".join(d.get("tags") or []),
            ('vod'+'_player'): "pics"
        }
        return {"list": [vod]}

    def _chapter_images(self, h):
        if not h:
            return []
        m = re.search(r'<div class="hg-reader-pages"[^>]*>([\s\S]*?)</div>', h)
        blk = m.group(1) if m else h
        pairs = re.findall(r'<img[^>]*data-src="([^"]+)"[^>]*data-page-no="(\d+)"', blk)
        if not pairs:
            rev = re.findall(r'<img[^>]*data-page-no="(\d+)"[^>]*data-src="([^"]+)"', blk)
            pairs = [(u, n) for n, u in rev]
        pairs.sort(key=lambda x: int(x[1]))
        out = []
        for u, _ in pairs:
            u = self._pic(u)
            if u and u not in out:
                out.append(u)
        return out

    def _comic_play(self, pid):
        m = re.match(r"^c(\d+)(?:-(\d+))?$", pid)
        if not m:
            return {
                "parse": 0,
                "msg": "缺少播放标识"
            }
#
        cid = m.group(1)
        n = int(m.group(2) or 1)
        h = self._get_html(('/comic/'+'%s/chapter/%d/') % (cid, n))
        urls = self._chapter_images(h)
        if not urls:
            if not self._definitive:
                return {
                    "parse": 0,
                    "msg": "网络请求失败: " + (self._last_error or ("n"+"o response"))
                }
            return {
                "parse": 0,
                "msg": "未找到章节图片"
            }
        return {
            "parse": 0,
            "playUrl": "",
            "url": "pics://" + "&&".join(urls),
            "header": {
                ('User-Age'+'nt'): UA,
                "Referer": (self._base or SEED_HOSTS[0]) + "/"
            }
        }

    def homeContent(self, filter):
        classes = []
        for tid, name in CATS:
            classes.append({
                "type_id": tid,
                ('type_na'+'me'): name
            })
        result = {"class": classes}
        if filter:
            sort_vals = [
                {
                    "n": "最新更新",
                    "v": "new"
                },
                {
                    "n": "最多播放",
                    "v": "hot"
                }
            ]
            filters = {}
            for tid, _ in CATS:
                if tid in VIDEO_TIDS:
                    vals = list(sort_vals)
                    if tid == "ai-manju":
                        vals.append({
                            "n": "原创精选",
                            "v": "original"
                        })
                    filters[tid] = [
                        {
                            "key": "sort",
                            "name": "排序",
                            "init": "new",
                            "value": vals
                        }
                    ]
                elif tid == "ranks":
                    rank_vals = []
                    for v, n in RANK_SORTS:
                        rank_vals.append({
                            "n": n,
                            "v": v
                        })
                    filters[tid] = [
                        {
                            "key": "sort",
                            "name": "榜单",
                            "init": "hot",
                            "value": rank_vals
                        }
                    ]
            result["filters"] = filters
        return result

    def homeVideoContent(self):
        items = []
        seen = set()
        for tid in VIDEO_TIDS:
            cards = self._category_api(tid, 1, "new", 6)
            for it in cards:
                if it["vod_id"] not in seen:
                    seen.add(it["vod_id"])
                    items.append(it)
        if not items:
            msg = self._net_msg() or "首页加载失败，请下拉刷新重试"
            return {"list": [self._diag(msg)], "msg": msg}
        return {"list": items}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        tid = str(tid or "").strip()
        sort = "new"
        try:
            if isinstance(extend, dict) and extend.get("sort"):
                sort = str(extend.get("sort"))
            elif isinstance(extend, str) and extend.strip().startswith("{"):
                sort = str(json.loads(extend).get("sort") or "new")
        except Exception:
            sort = "new"
        if tid.startswith("topic:"):
            items = self._topic_items(tid[6:])
            result = {
                "page": 1,
                ("pa"+"gecount"): 1,
                "limit": len(items) or 1,
                "total": len(items),
                "list": items
            }
            if not items:
                msg = self._net_msg() or "加载失败，请下拉刷新重试"
                result["list"] = [self._diag(msg)]
                result["msg"] = msg
            return result
        if tid == "topics":
            return self._topics_index()
        if tid == "ranks":
            if sort not in ("hot", ("po"+"tential"), ("reco"+"mmend")):
                sort = "hot"
            items = self._rank_items(sort)
            result = {
                "page": 1,
                ('pagec'+'ount'): 1,
                "limit": len(items) or 1,
                "total": len(items),
                "list": items
            }
            if not items:
                msg = self._net_msg() or "加载失败，请下拉刷新重试"
                result["list"] = [self._diag(msg)]
                result["msg"] = msg
            return result
        if tid in COMIC_TIDS:
            return self._comic_category(tid, page)
        if tid not in VIDEO_TIDS:
            tid = VIDEO_TIDS[0]
        if sort not in ("new", "hot", "original"):
            sort = "new"
        items, pagecount, total = self._category_data(tid, page, sort, PAGE_SIZE)
        if not items:
            result = {
                "page": page,
                ('pagecou'+'nt'): 1,
                "limit": PAGE_SIZE,
                "total": 0,
                "list": []
            }
            msg = self._net_msg() or "该分类暂无内容，请下拉刷新重试"
            result["list"] = [self._diag(msg)]
            result["msg"] = msg
            return result
        return {
            "page": page,
            ("page"+"count"): pagecount or 1,
            "limit": PAGE_SIZE,
            "total": total,
            "list": items
        }

    def _extract_id(self, video_id):
        m = re.search(r"c?\d+", str(video_id or "").strip(), re.I)
        return m.group(0) if m else ""

    def _video_detail(self, vid):
        d = self._get_json(('/a'+'pi/videos/%s') % vid)
        if self._ok(d) and isinstance(d.get("data"), dict):
            return d.get("data")
        return None

    def _detail(self, video_id):
        vid = self._extract_id(video_id)
        if not vid:
            return {
                "list": [],
                "msg": "找不到该影片"
            }
        if vid[:1].lower() == "c" and vid[1:].isdigit():
            return self._comic_detail_content(vid)
        d = self._video_detail(vid)
        if not d:
            msg = ("网络请求失败: " + (self._last_error or "no response")) if not self._definitive else "找不到该影片"
            return {"list": [self._diag(msg)], "msg": msg}
        if _blocked(d.get("title") or ""):
            return {"list": [self._diag("该内容已过滤")], "msg": "该内容已过滤"}
        try:
            total = int(d.get(("episode"+"_count")) or 0)
        except Exception:
            total = 0
        eps = d.get("episodes") or []
        nums = []
        for e in eps:
            try:
                n = int(e.get("ep_num") or 0)
            except Exception:
                continue
            if n > 0 and str(e.get("status")) != "0":
                nums.append(n)
        if not nums:
            nums = list(range(1, max(total, 1) + 1))
        parts = [('%'+'02d$%s-%d') % (n, vid, n) for n in nums]
        if total <= 0:
            total = len(nums)
        if d.get(('is'+'_finished')):
            remark = "已完结"
        elif total:
            remark = "更新至%d集" % total
        else:
            remark = ""
        created = str(d.get(('creat'+'ed_at')) or "")
        tags = d.get("tags") or []
        pic = self._pic(str(d.get("cover") or ""))
        title = html.unescape(str(d.get("title") or ""))
        vod = {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": self._poster_url(pic),
            "vod_bg": pic,
            ('vod_ba'+'ckground'): pic,
            ('vod'+'_banner'): pic,
            ('vod_act'+'or'): TG,
            ("v"+"od_director"): DIRECTOR,
            ('vod_rema'+'rks'): format_remarks(BRAND, remark),
            ('vod_con'+'tent'): self._brand_content(
                d.get(("de"+"scription")) or "",
                title,
                ",".join([str(t) for t in tags if t]),
                vid,
                []
            ),
            "vod_year": created[:4],
            ("vo"+"d_play_from"): PLAY_FROM,
            ("vod_"+"play_url"): "#".join(parts),
            "vod_tag": ",".join([str(t) for t in tags if t])
        }
        if d.get("score"):
            vod[('vod_s'+'core')] = str(d.get("score"))
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        if isinstance(ids, str):
            ids = [ids]
        responses = []
        try:
            for video_id in ids:
                responses.append(self._detail(video_id))
        except Exception as e:
            return {"list": [self._diag(str(e))], "msg": str(e)}
        for response in responses:
            if not response.get("list"):
                msg = response.get("msg") or "找不到该影片"
                return {"list": [self._diag(msg)], "msg": msg}
        merged = []
        for response in responses:
            for item in response["list"]:
                merged.append(item)
        return {"list": merged}

    def searchContent(self, key, quick, pg="1"):
        try:
            page = int(pg)
#
        except Exception:
            page = 1
        if page < 1:
            page = 1
        kw = urllib.parse.quote(str(key or "").strip())
        if not kw:
            return {
                "list": [],
                "page": 1,
                ('pagecou'+'nt'): 1,
                "limit": SEARCH_SIZE,
                "total": 0
            }
        path = "/search/video/%s/" % kw if page <= 1 else "/search/video/%s/%d/" % (kw, page)
        h = self._get_html(path)
        items = self._parse_cards(h)
        if not items:
            result = {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": SEARCH_SIZE,
                "total": 0
            }
            if self._net_msg():
                result["list"] = [self._diag(self._net_msg())]
                result["msg"] = self._net_msg()
            return result
        pagecount, total = self._page_info(h, SEARCH_SIZE)
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount or 1,
            "limit": SEARCH_SIZE,
            "total": total if total is not None else 0
        }

    def _parse_play_id(self, pid):
        s = str(pid or "").strip()
        m = re.match(r"^(\d+)[-#](\d+)$", s)
        if m:
            return m.group(1), int(m.group(2))
        m = re.search(r"(\d+)", s)
        return (m.group(1) if m else ""), 1

    def playerContent(self, *args, **kwargs):
        # 双参数序: OK影视 (flag,id,vipFlags) / 影视仓 (id,flag)
        pid = ""
        cands = [str(a).strip() for a in args if a is not None and not isinstance(a, (list, tuple, dict))]
        if kwargs.get("id"):
            cands.insert(0, str(kwargs.get("id")).strip())
        for c in cands:
            cc = urllib.parse.unquote(c).split("@@@", 1)[0].rsplit("$", 1)[-1].strip()
            if re.match(r"^(c\d+(?:-\d+)?|\d+(?:[-#]\d+)?|diag:retry)$", cc):
                pid = c
                break
        if not pid and cands:
            # 兜底: 取含数字的那个, 否则最后一个
            pid = next((c for c in cands if re.search(r"\d", c)), cands[-1])
        try:
            pid = str(pid or "").strip()
            if not pid:
                return {
                    "parse": 0,
                    "msg": "缺少播放标识"
                }
            pid = urllib.parse.unquote(pid)
            if "@@@" in pid:
                pid = pid.split("@@@", 1)[0].strip()
            if not pid:
                return {
                    "parse": 0,
                    "msg": "缺少播放标识"
                }
            if "$" in pid:
                pid = pid.rsplit("$", 1)[-1].strip()
            if not pid:
                return {
                    "parse": 0,
                    "msg": "缺少播放标识"
                }
            if re.match(r"^c\d+(?:-\d+)?$", pid):
                return self._comic_play(pid)
            vid, ep = self._parse_play_id(pid)
            url = ""
            definitive = True
            if vid:
                d = self._get_json("/api/videos/%s/play?ep=%d" % (vid, ep), use_cache=False)
                definitive = self._definitive
                if self._ok(d):
                    url = str((d.get("data") or {}).get("video_url") or "")
            if not url:
                if not definitive:
                    return {
                        "parse": 0,
                        "msg": "网络请求失败: " + (self._last_error or "no response")
                    }
                return {
                    "parse": 0,
                    "msg": "未找到播放地址"
                }
            url = self._fix_url(url)
            result = {
                "parse": 0,
                "playUrl": "",
                "url": url,
                "header": {
                    "User-Agent": UA,
                    "Referer": (self._base or SEED_HOSTS[0]) + "/"
                }
            }
            path = urllib.parse.urlsplit(url).path.lower()
            if not any(path.endswith(ext) for ext in (".m3u8", ".mp4", ".m4a", ".mp3", ".flv", ".mkv", ".ts", ".mpd")):
                result["format"] = "hls"
            return result
        except Exception:
            return {
                "parse": 0,
                "msg": "播放解析失败"
            }

#
