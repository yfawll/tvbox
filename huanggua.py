# -*- coding: utf-8 -*-
# 黄瓜短剧 OK影视/TVBox Python 源 (2026-12-14)
# 站点: https://9727e.iajsqnlha.cc (AI短剧站, /video/{id}/ep-{n}/ 结构)
# 域名变了改下面 HOST 一行; 也可在接口 extend 里传 {"host":"https://新域名"}
# 接口配置示例:
# {"key":"py_huanggua","name":"黄瓜短剧","type":3,"api":"./py/huanggua.py","searchable":1,"quickSearch":1,"filterable":0}
import base64
import collections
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

HOST = "https://9727e.iajsqnlha.cc"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

CLASSES = [
    ("ai-duanju", "短剧"), ("ai-yuanchuang", "黄瓜原创"),
    ("ai-manju", "漫剧"), ("newest", "最近更新"),
    ("ranks/hot", "排行榜"),
]


class Spider(BaseSpider):
    host = HOST
    fallback_hosts = []

    def getName(self):
        return "黄瓜短剧"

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


    def _proxy_pic(self, url):
        # 封面图是 AES 加密的, 必须走 localProxy 解密后才能显示
        if not url or not url.startswith("http"):
            return url
        try:
            base = self.getProxyUrl()
        except Exception:
            base = ""
        if not base:
            base = "http://127.0.0.1:9978/proxy?do=py&siteKey=py_huanggua"
        enc = base64.urlsafe_b64encode(url.encode("utf-8")).decode("ascii")
        sep = "&" if "?" in str(base) else "?"
        return str(base) + sep + "url=" + urllib.parse.quote(enc, safe="") + "&type=img"

    def _cards(self, page_html):
        vods, seen = [], set()
        pat = re.compile(
            r'<a class="hg-drama-card__cover-link" href="/video/(\d+)/">'
            r'<img[^>]+data-src="([^"]+)"[^>]+alt="([^"]*)"', re.S)
        for m in pat.finditer(page_html):
            if m.group(1) in seen:
                continue
            seen.add(m.group(1))
            vods.append({"vod_id": m.group(1),
                         "vod_name": html_lib.unescape(m.group(3)).strip(),
                         "vod_pic": self._proxy_pic(html_lib.unescape(m.group(2)).strip()),
                         "vod_remarks": ""})
        if not vods:
            for m in re.finditer(
                    r'href="/video/(\d+)/"[^>]*>([^<]{2,60})</a>', page_html):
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
        url = "/%s/" % tid if pg <= 1 else "/%s/%d/" % (tid, pg)
        try:
            vods = self._cards(self._fetch(url))
            return {"list": vods, "page": pg,
                    "pagecount": pg + 1 if vods else pg,
                    "limit": 30, "total": 0}
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 30, "total": 0}

    def detailContent(self, ids, *args, **kwargs):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        vod = {"vod_id": vid, "vod_name": "", "vod_pic": "", "vod_remarks": "",
               "vod_year": "", "vod_area": "", "vod_actor": "",
               "vod_director": "", "vod_content": "", "type_name": "",
               "vod_play_from": "黄瓜短剧", "vod_play_url": ""}
        try:
            page_html = self._fetch("/video/%s/" % vid)
            def og(prop):
                m = re.search(r'property="og:%s" content="([^"]*)"' % prop,
                              page_html)
                return html_lib.unescape(m.group(1)).strip() if m else ""
            vod["vod_name"] = og("title").replace(" - 黄瓜短剧", "")
            vod["vod_pic"] = self._proxy_pic(og("image"))
            vod["vod_content"] = og("description")
            eps = [int(n) for n in re.findall(
                r'href="/video/%s/ep-(\d+)/"' % vid, page_html)]
            total = max(eps) if eps else 1
            # 详情页集数链接从第2集起, 第1集在详情页本身, 这里补齐 1..total
            vod["vod_play_url"] = "#".join(
                "第%d集$/video/%s/ep-%d/" % (n, vid, n)
                for n in range(1, total + 1))
            vod["vod_remarks"] = "共%d集" % total
        except Exception:
            pass
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1", *args, **kwargs):
        pg = int(pg or 1)
        try:
            url = "/search/video/%s/" % urllib.parse.quote(str(key))
            if pg > 1:
                url += "%d/" % pg
            vods = self._cards(self._fetch(url))
            return {"list": vods, "page": pg,
                    "pagecount": pg + 1 if vods else pg,
                    "limit": 30, "total": len(vods)}
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg,
                    "limit": 30, "total": 0}

    def playerContent(self, *args, **kwargs):
        play_path = ""
        for a in args:
            if isinstance(a, str) and ("/video/" in a or a.startswith("http")):
                play_path = a
                break
        if not play_path and args:
            play_path = str(args[1] if len(args) > 1 else args[0])
        if re.search(r"\.m3u8(\?|$)", play_path, re.I):
            return {"parse": 0, "url": play_path, "jx": 0,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        try:
            page_html = self._fetch(play_path)
            urls = re.findall(r'https?://[^"\' ]+\.m3u8[^"\' ]*', page_html)
            if urls:
                # 页面里有多个带 auth_key 的地址, 取出现最多的那个(正片)
                url = collections.Counter(urls).most_common(1)[0][0]
                url = html_lib.unescape(url)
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
        try:
            if isinstance(params, str):
                params = dict(urllib.parse.parse_qsl(params))
            if not isinstance(params, dict):
                return [200, "text/plain", b""]
            url = str(params.get("url") or "")
            try:
                url = base64.urlsafe_b64decode(
                    url + "=" * ((4 - len(url) % 4) % 4)).decode("utf-8")
            except Exception:
                pass
            if not url.startswith("http"):
                return [200, "text/plain", b""]
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Referer": self.host + "/"})
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            import http.client
            data = b""
            for _ in range(4):
                try:
                    req = urllib.request.Request(url, headers={
                        "User-Agent": UA, "Referer": self.host + "/",
                        "Connection": "close"})
                    with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
                        data = resp.read()
                    break
                except http.client.IncompleteRead as e:
                    data = e.partial or b""
                    if len(data) > 2000 and len(data) % 16 == 0:
                        break
                    continue
            if data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG":
                return [200, "image/jpeg", data]
            plain = _aes_cbc_decrypt(data, b"f5d965df75336270",
                                     b"97b60394abc2fbe1")
            return [200, "image/jpeg", plain]
        except Exception:
            return [200, "text/plain", b""]

    def destroy(self):
        pass


# ---------- AES-128-CBC 解密 (封面图) ----------
def _aes_cbc_decrypt(data, key, iv):
    try:
        from Crypto.Cipher import AES
        return AES.new(key, AES.MODE_CBC, iv).decrypt(data)
    except Exception:
        pass
    # 纯 python 实现兜底
    def gf_mul(a, b):
        r = 0
        while b:
            if b & 1:
                r ^= a
            a = ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else (a << 1) & 0xFF
            b >>= 1
        return r
    def gf_pow(a, e):
        r = 1
        while e:
            if e & 1:
                r = gf_mul(r, a)
            a = gf_mul(a, a)
            e >>= 1
        return r
    sbox = []
    for i in range(256):
        inv = 0 if i == 0 else gf_pow(i, 254)
        s = inv
        for shift in (1, 2, 3, 4):
            s ^= ((inv << shift) | (inv >> (8 - shift))) & 0xFF
        sbox.append((s ^ 0x63) & 0xFF)
    inv_sbox = [0] * 256
    for i, v in enumerate(sbox):
        inv_sbox[v] = i
    rcon = [1, 2, 4, 8, 16, 32, 64, 128, 27, 54]
    w = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        temp = list(w[i - 1])
        if i % 4 == 0:
            temp = temp[1:] + temp[:1]
            temp = [sbox[b] for b in temp]
            temp[0] ^= rcon[i // 4 - 1]
        w.append([w[i - 4][j] ^ temp[j] for j in range(4)])
    round_keys = []
    for r in range(11):
        rk = []
        for c in range(4):
            rk.extend(w[r * 4 + c])
        round_keys.append(rk)
    def decrypt_block(block):
        state = [block[i] ^ round_keys[10][i] for i in range(16)]
        for rnd in range(9, 0, -1):
            # InvShiftRows + InvSubBytes
            s = [0] * 16
            for row in range(4):
                for col in range(4):
                    s[col * 4 + row] = inv_sbox[state[((col - row) % 4) * 4 + row]]
            state = [s[i] ^ round_keys[rnd][i] for i in range(16)]
            # InvMixColumns
            out = [0] * 16
            for col in range(4):
                a = state[col * 4:col * 4 + 4]
                out[col * 4 + 0] = gf_mul(a[0], 14) ^ gf_mul(a[1], 11) ^ gf_mul(a[2], 13) ^ gf_mul(a[3], 9)
                out[col * 4 + 1] = gf_mul(a[0], 9) ^ gf_mul(a[1], 14) ^ gf_mul(a[2], 11) ^ gf_mul(a[3], 13)
                out[col * 4 + 2] = gf_mul(a[0], 13) ^ gf_mul(a[1], 9) ^ gf_mul(a[2], 14) ^ gf_mul(a[3], 11)
                out[col * 4 + 3] = gf_mul(a[0], 11) ^ gf_mul(a[1], 13) ^ gf_mul(a[2], 9) ^ gf_mul(a[3], 14)
            state = out
        s = [0] * 16
        for row in range(4):
            for col in range(4):
                s[col * 4 + row] = inv_sbox[state[((col - row) % 4) * 4 + row]]
        return bytes(s[i] ^ round_keys[0][i] for i in range(16))
    out = b""
    prev = iv
    for i in range(0, len(data) - 15, 16):
        block = data[i:i + 16]
        dec = decrypt_block(block)
        out += bytes(dec[j] ^ prev[j] for j in range(16))
        prev = block
    return out
