# -*- coding: utf-8 -*-
"""
XXXOOAV - 安卓影视 / TVBox 类应用 Python 爬虫源 (type=3)

设计要点:
- 分类完整: 动态解析 /label/sort999/ 的 h2 分组 + /t/<id>/ 子分类 (约140个),
  子分类带组名前缀防重名、按 id 去重; 另加伪分类「每日最新」(/topic/) 置顶;
  分类长缓存 3600 秒, sort999 失败时回退首页 dt/dd 导航解析。
- 详情完整: 标题/日期/面包屑分类/繁简播放线路/多线路选集; 详情页无真封面,
  vod_pic 由列表/搜索/首页卡片缓存带入, 未命中时 suggest 按 id 补图。
- 剔除广告: 只接受同站相对路径且匹配 /voddetail/、/t/、/v/、/label/、/topic/
  的链接, 站外链接一律丢弃, 含 /ad/ 的图片不用作封面, 不硬编码广告域名;
  播放直出直链绕开嵌套 iframe 与贴片; 可选 localProxy 清洗 m3u8 (默认关)。
- 起播快: 首页 /xxoo 一次请求出推荐, 分类缓存后不重复抓; quick 搜索走
  suggest JSON; playerContent 一次请求提取直链 parse=0 直出; 实例缓存。
- 只用标准库, app 内若带 requests 则作兜底; host 可由 ext.host 覆盖 (域名轮换
  改配置即可, 首页路径 /xxoo)。
- 网络层: 兼容 fetch 返回 bytes/str 与 gbk 页面, 关闭证书校验, 支持 gzip 与失败重试;
  可选 ext.proxy 走 HTTP 代理 (如 Clash: {"proxy":"http://127.0.0.1:7890"}),
  ext.timeout 改超时(秒), ext.proxy_media=1 让 m3u8 也经 localProxy 取。
"""

import sys
import re
import json
import html
import base64
import time
import urllib.parse
import urllib.request

sys.path.append('..')


class _Resp(object):
    """本地调试用最小响应对象, 只提供 .text。"""

    def __init__(self, text):
        self.text = text


try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        from BaseSpider import BaseSpider as _BaseSpider
    except Exception:
        class _BaseSpider(object):
            """本地最小基类: fetch/post 用 urllib 实现, 仅供本地调试。"""

            def fetch(self, url, headers=None, timeout=10):
                req = urllib.request.Request(url, headers=headers or {})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read()
                return _Resp(raw.decode('utf-8', 'ignore'))

            def post(self, url, data=None, headers=None, timeout=10):
                body = None
                if data is not None:
                    if isinstance(data, dict):
                        body = urllib.parse.urlencode(data).encode('utf-8')
                    elif isinstance(data, str):
                        body = data.encode('utf-8')
                    else:
                        body = data
                req = urllib.request.Request(url, data=body, headers=headers or {})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read()
                return _Resp(raw.decode('utf-8', 'ignore'))

            def getProxyUrl(self):
                return ''


_DEFAULT_HOST = 'https://hexi-bqal-xleq.xxxooav-108.com'
_UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
       '(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36')


_AD_URI_RE = re.compile(
    r'(?i:(?:^|[/._\-])(?:ad|ads|adv|advert|advertisement|gg|preroll|promo|sponsor)(?:[/._\-]|$)'
    r'|(?:advert|preroll))')


class Spider(_BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = _DEFAULT_HOST
        self.clean_m3u8 = False
        self.proxy = ''            # ext.proxy: 如 http://127.0.0.1:7890
        self.proxy_media = False   # ext.proxy_media: 播放 m3u8 也经代理
        self.timeout = 15          # ext.timeout: 单次请求超时(5~60 秒)
        self._cache = {}  # key -> (timestamp, ttl, value)
        self._pic_cache = {}  # vod_id -> pic (详情页无真封面, 由卡片带入)

    # ------------------------------------------------------------------ 协议
    def init(self, extend=''):
        ext = extend
        try:
            if isinstance(ext, str):
                s = ext.strip()
                if s.startswith('{'):
                    try:
                        ext = json.loads(s)
                    except Exception:
                        ext = s
                elif '=' in s and not s.startswith('http://') and \
                        not s.startswith('https://'):
                    # 支持 host=xxx&proxy=127.0.0.1:7890 这种裸写法
                    d = {}
                    for part in re.split(r'[&;,\s]+', s):
                        if '=' in part:
                            k, v = part.split('=', 1)
                            d[k.strip().lower()] = v.strip()
                    ext = d
                elif s.startswith('http://') or s.startswith('https://'):
                    self.host = s.rstrip('/')
                    ext = ''
                elif '.' in s and ' ' not in s:
                    self.host = s.rstrip('/')
                    ext = ''
            if isinstance(ext, dict):
                host = ext.get('host') or ext.get('url') or ext.get('site')
                if host:
                    host = str(host).strip().rstrip('/')
                    if host and '://' not in host:
                        host = 'https://' + host
                    self.host = host
                p = (ext.get('proxy') or ext.get('http_proxy')
                     or ext.get('https_proxy') or ext.get('httpproxy'))
                if p:
                    p = str(p).strip()
                    if p and '://' not in p:
                        p = 'http://' + p
                    self.proxy = p
                t = ext.get('timeout')
                if t is not None:
                    try:
                        t = int(t)
                        if 5 <= t <= 60:
                            self.timeout = t
                    except Exception:
                        pass
                cm = ext.get('clean_m3u8')
                if cm is not None:
                    self.clean_m3u8 = str(cm).strip().lower() in ('1', 'true', 'yes', 'on')
                pm = ext.get('proxy_media')
                if pm is not None:
                    self.proxy_media = str(pm).strip().lower() in ('1', 'true', 'yes', 'on')
        except Exception:
            pass
        self._cache = {}
        self._pic_cache = {}

    def getName(self):
        return 'XXXOOAV'

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self._cache = {}
        self._pic_cache = {}

    # ------------------------------------------------------------------ 基础
    def _referer(self):
        return self.host + '/'

    def _headers(self, referer=None):
        return {
            'User-Agent': _UA,
            'Referer': referer or self._referer(),
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Accept': 'text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8',
        }

    @staticmethod
    def _charset_of(raw, headers=None):
        """从响应头/页面 meta 里取 charset, 取不到给 utf-8。"""
        try:
            if headers is not None:
                ct = ''
                try:
                    ct = headers.get('Content-Type') or headers.get('content-type') or ''
                except Exception:
                    ct = ''
                m = re.search(r'charset\s*=\s*["\']?([\w-]+)', ct or '', re.I)
                if m:
                    return m.group(1).lower()
            m = re.search(rb'charset\s*=\s*["\']?\s*([\w-]+)', (raw or b'')[:4096], re.I)
            if m:
                return m.group(1).decode('ascii', 'ignore').lower()
        except Exception:
            pass
        return 'utf-8'

    def _decode(self, raw, headers=None):
        """bytes -> str: 按声明编码解, 失败依次退 utf-8/gb18030/big5, 保留原意不吞字。"""
        if raw is None:
            return ''
        if isinstance(raw, str):
            return raw
        try:
            raw = bytes(raw)
        except Exception:
            return ''
        if not raw:
            return ''
        encs = []
        for enc in (self._charset_of(raw, headers), 'utf-8', 'gb18030', 'gbk', 'big5'):
            if enc and enc not in encs:
                encs.append(enc)
        for enc in encs:
            try:
                return raw.decode(enc)
            except Exception:
                continue
        return raw.decode('utf-8', 'ignore')

    def _read_resp(self, resp, headers=None):
        """兼容各种 fetch 返回: str / bytes / 带 .text / 带 .content 的对象。"""
        if resp is None:
            return ''
        if isinstance(resp, (bytes, bytearray)):
            return self._decode(resp, headers)
        if isinstance(resp, str):
            return resp
        for attr in ('text', 'content', 'body', 'data'):
            try:
                val = getattr(resp, attr, None)
            except Exception:
                val = None
            if isinstance(val, str):
                return val
            if isinstance(val, (bytes, bytearray)):
                return self._decode(bytes(val), headers)
        return ''

    def _urllib_opener(self, proxy=None):
        """urllib opener: 关证书校验 (安卓 Python 常缺 CA 包), 可选代理。"""
        handlers = []
        if proxy:
            handlers.append(urllib.request.ProxyHandler({'http': proxy, 'https': proxy}))
        try:
            import ssl
            handlers.append(urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
        except Exception:
            pass
        try:
            return urllib.request.build_opener(*handlers)
        except Exception:
            return urllib.request.build_opener()

    def _urllib_get(self, url, headers, timeout, proxy=None):
        """urllib 兜底: 不验证证书, 支持代理/gzip; 失败返回 ''。"""
        try:
            opener = self._urllib_opener(proxy)
            req = urllib.request.Request(url, headers=headers)
            resp = opener.open(req, timeout=timeout)
            raw = resp.read()
            try:
                enc = (resp.headers.get('Content-Encoding') or '').lower()
                if 'gzip' in enc:
                    import gzip
                    raw = gzip.decompress(raw)
                elif 'deflate' in enc:
                    import zlib
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
            except Exception:
                pass
            return self._decode(raw, getattr(resp, 'headers', None))
        except Exception:
            return ''

    def _requests_get(self, url, headers, timeout, proxy=None):
        """requests 兜底 (app 运行时一般内置); 无 requests 时返回 ''。"""
        try:
            import requests
        except Exception:
            return ''
        try:
            try:
                import urllib3
                urllib3.disable_warnings()
            except Exception:
                pass
            kw = {'headers': headers, 'timeout': timeout, 'verify': False}
            if proxy:
                kw['proxies'] = {'http': proxy, 'https': proxy}
            r = requests.get(url, **kw)
            if r.status_code >= 400:
                return ''
            return self._decode(r.content, r.headers)
        except Exception:
            return ''

    def _fetch_via_app(self, url, headers, timeout):
        """app 自带 fetch (OkHttp 封装); 按 timeout/headers 逐级降级调用, 失败返回 ''。"""
        fetch = getattr(self, 'fetch', None)
        if not callable(fetch):
            return ''
        attempts = (
            lambda: fetch(url, headers=headers, timeout=timeout),
            lambda: fetch(url, headers=headers),
            lambda: fetch(url),
        )
        for call in attempts:
            try:
                return self._read_resp(call())
            except TypeError:
                continue  # 该签名不支持, 换下一种
            except Exception:
                return ''
        return ''

    def _try_get(self, url, headers, timeout):
        # 配了代理就先走代理 (Clash 等只能给 HTTP 代理时靠它);
        # 代理失败再回退 app fetch / 直连, 避免配错代理就全站不可用。
        if self.proxy:
            text = self._requests_get(url, headers, timeout, self.proxy)
            if text:
                return text
            text = self._urllib_get(url, headers, timeout, self.proxy)
            if text:
                return text
        text = self._fetch_via_app(url, headers, timeout)
        if text:
            return text
        text = self._requests_get(url, headers, timeout)
        if text:
            return text
        return self._urllib_get(url, headers, timeout)

    def _http_get(self, url, referer=None, timeout=None):
        """统一抓取入口: 失败重试一次; 全部失败返回 ''。"""
        target = self._abs(url)
        if not target:
            return ''
        headers = self._headers(referer)
        timeout = timeout or self.timeout
        for attempt in (0, 1):
            text = self._try_get(target, headers, timeout)
            if text:
                return text
            if attempt == 0:
                try:
                    time.sleep(0.4)
                except Exception:
                    pass
        return ''

    def _fetch_text(self, url):
        """兼容旧调用名。"""
        return self._http_get(url)

    def _abs(self, url):
        if not url:
            return ''
        url = html.unescape(str(url)).strip()
        if url.startswith('//'):
            scheme = urllib.parse.urlparse(self.host).scheme or 'https'
            return scheme + ':' + url
        return urllib.parse.urljoin(self.host + '/', url)

    def _cache_get(self, key):
        try:
            ts, ttl, value = self._cache[key]
            if time.time() - ts < ttl:
                return value
            del self._cache[key]
        except Exception:
            pass
        return None

    def _cache_set(self, key, value, ttl):
        try:
            self._cache[key] = (time.time(), ttl, value)
        except Exception:
            pass
        return value

    @staticmethod
    def _clean_text(fragment):
        if not fragment:
            return ''
        text = re.sub(r'(?is)<script.*?</script>|<style.*?</style>', ' ', fragment)
        text = re.sub(r'(?s)<[^>]+>', ' ', text)
        text = html.unescape(text)
        return re.sub(r'\s+', ' ', text).strip()

    @staticmethod
    def _attr(tag, name):
        m = re.search(r'(?i)\b%s\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))'
                      % re.escape(name), tag or '')
        if not m:
            return ''
        for g in m.groups():
            if g is not None:
                return html.unescape(g).strip()
        return ''

    @staticmethod
    def _anchors(fragment):
        """返回 [(href, inner_html, open_tag), ...]"""
        out = []
        for m in re.finditer(r'(?is)<a\b([^>]*)>(.*?)</a>', fragment or ''):
            href = Spider._attr(m.group(1), 'href')
            out.append((href, m.group(2), m.group(1)))
        return out

    # ------------------------------------------------------------------ 分类
    @staticmethod
    def _topic_class():
        return {'type_id': 'topic', 'type_name': '每日最新'}

    def _parse_classes_sort999(self, page):
        """解析 /label/sort999/: h2 为组, 其后 a[href=/t/<id>/] 为子分类。"""
        classes = []
        seen = set()
        group = ''
        try:
            token_re = re.compile(
                r'(?is)<h2\b[^>]*>(.*?)</h2>'
                r'|<a\b([^>]*)>(.*?)</a>')
            for m in token_re.finditer(page or ''):
                if m.group(1) is not None:
                    group = self._clean_text(m.group(1))
                    continue
                href = self._attr(m.group(2), 'href')
                mm = re.match(r'^/t/(\d+)/?$', href or '')
                if not mm:
                    continue  # 站外广告/友链剔除
                cid = mm.group(1)
                if cid in seen:
                    continue
                name = self._clean_text(m.group(3))
                if not name:
                    continue
                seen.add(cid)
                if group and name != group:
                    name = '%s·%s' % (group, name)
                classes.append({'type_id': cid, 'type_name': name})
        except Exception:
            pass
        return classes

    def _parse_classes_nav(self, page):
        """回退: 解析首页 dt/dd 文字导航中的 /t/<id>/ 链接。"""
        classes = []
        seen = set()
        group = ''
        try:
            for m in re.finditer(r'(?is)<(dt|dd)\b[^>]*>(.*?)</\1>', page or ''):
                tag, inner = m.group(1).lower(), m.group(2)
                if tag == 'dt':
                    anchors = self._anchors(inner)
                    group = self._clean_text(anchors[0][1]) if anchors else self._clean_text(inner)
                    # dt 本身若是 /t/<id>/ 也入分类
                    for href, a_inner, _t in anchors:
                        mm = re.match(r'^/t/(\d+)/?$', href or '')
                        if mm and mm.group(1) not in seen:
                            name = self._clean_text(a_inner)
                            if name:
                                seen.add(mm.group(1))
                                classes.append({'type_id': mm.group(1), 'type_name': name})
                else:
                    for href, a_inner, _t in self._anchors(inner):
                        mm = re.match(r'^/t/(\d+)/?$', href or '')
                        if not mm or mm.group(1) in seen:
                            continue
                        name = self._clean_text(a_inner)
                        if not name:
                            continue
                        seen.add(mm.group(1))
                        if group and name != group:
                            name = '%s·%s' % (group, name)
                        classes.append({'type_id': mm.group(1), 'type_name': name})
        except Exception:
            pass
        return classes

    def _classes_data(self, home_page=''):
        cached = self._cache_get('classes')
        if cached is not None:
            return cached
        classes = []
        try:
            page = self._fetch_text(self.host + '/label/sort999/')
            classes = self._parse_classes_sort999(page)
        except Exception:
            classes = []
        if not classes:
            try:
                if not home_page:
                    home_page = self._fetch_text(self.host + '/xxoo')
                classes = self._parse_classes_nav(home_page)
            except Exception:
                classes = []
        result = [self._topic_class()] + classes
        # 成功解析才长缓存; 失败只缓存短时间以便重试
        ttl = 3600 if classes else 60
        return self._cache_set('classes', result, ttl)


    # ------------------------------------------------------------------ 卡片
    def _valid_pic(self, pic):
        if not pic:
            return ''
        if '/ad/' in pic:
            return ''  # 广告图不用作封面
        return self._abs(pic)

    def _remember_pic(self, vid, pic):
        if vid and pic:
            try:
                self._pic_cache[str(vid)] = pic
            except Exception:
                pass

    def _parse_cards(self, page):
        """解析 /voddetail/<id>/ 卡片, 按 id 去重合并封面卡与标题卡。"""
        vods = []
        by_id = {}
        page = page or ''
        try:
            matches = list(re.finditer(r'(?is)<a\b([^>]*)>(.*?)</a>', page))
            for idx, m in enumerate(matches):
                href = self._attr(m.group(1), 'href')
                mm = re.match(r'^/voddetail/(\d+)/?$', href or '')
                if not mm:
                    continue  # 只接受同站详情相对路径, 站外广告丢弃
                vid = mm.group(1)
                inner = m.group(2)
                name = ''
                pic = ''
                img_m = re.search(r'(?is)<img\b([^>]*)>', inner or '')
                if img_m:
                    attrs = img_m.group(1)
                    name = self._attr(attrs, 'alt')
                    pic = (self._attr(attrs, 'data-original')
                           or self._attr(attrs, 'data-src')
                           or self._attr(attrs, 'src'))
                    pic = self._valid_pic(pic)
                if not name:
                    name = self._clean_text(inner)
                    # 标题卡文本可能混入日期/HD标记, 做轻清理
                    name = re.sub(r'\bHD\b|高清', '', name).strip()
                    name = re.sub(r'\d{4}-\d{2}-\d{2}.*$', '', name).strip()
                # 卡片后随文本 (到下一个详情链接为止): 日期/主演/分类
                seg_end = m.end() + 600
                nxt = page.find('/voddetail/', m.end())
                if nxt != -1:
                    seg_end = min(seg_end, nxt)
                seg = self._clean_text(page[m.end():seg_end])
                remarks = ''
                dm = re.search(r'(\d{4}-\d{2}-\d{2})', seg)
                if dm:
                    remarks = dm.group(1)
                actor = ''
                am = re.search(r'主演\s*[:：]\s*([^\s,，/]+(?:\s+[^\s,，/]+)?)', seg)
                if am:
                    actor = am.group(1).strip()
                    # 去掉误吞的后续标签词
                    actor = re.split(r'分类\s*[:：]|更新', actor)[0].strip()
                if vid in by_id:
                    vod = by_id[vid]
                    if (not vod['vod_name'] or len(name) > len(vod['vod_name'])) and name:
                        vod['vod_name'] = name
                    if not vod['vod_pic'] and pic:
                        vod['vod_pic'] = pic
                    if not vod['vod_remarks'] and remarks:
                        vod['vod_remarks'] = remarks
                    if actor and not vod.get('vod_actor'):
                        vod['vod_actor'] = actor
                    self._remember_pic(vid, vod['vod_pic'])
                    continue
                if not name and not pic:
                    continue
                vod = {
                    'vod_id': vid,
                    'vod_name': name,
                    'vod_pic': pic,
                    'vod_remarks': remarks,
                }
                if actor:
                    vod['vod_actor'] = actor
                by_id[vid] = vod
                vods.append(vod)
                self._remember_pic(vid, pic)
        except Exception:
            pass
        return vods

    @staticmethod
    def _max_page_link(page, pattern):
        try:
            nums = [int(x) for x in re.findall(pattern, page or '')]
            return max(nums) if nums else None
        except Exception:
            return None

    @staticmethod
    def _parse_total(page):
        try:
            m = re.search(r'共\s*(\d+)\s*(?:个视频|条|部|個|个)', page or '')
            if m:
                return int(m.group(1))
        except Exception:
            pass
        return None

    # ------------------------------------------------------------------ 首页
    def _home_page(self):
        cached = self._cache_get('home_page')
        if cached is not None:
            return cached
        page = self._fetch_text(self.host + '/xxoo')
        return self._cache_set('home_page', page, 300)

    def _home_data(self):
        cached = self._cache_get('home')
        if cached is not None:
            return cached
        page = self._home_page()
        classes = self._classes_data(home_page=page)
        vods = self._parse_cards(page)
        return self._cache_set('home', (classes, vods), 300)

    def homeContent(self, filter=True):
        try:
            classes, vods = self._home_data()
            return {'class': classes, 'filters': {}, 'list': vods}
        except Exception:
            return {'class': [self._topic_class()], 'filters': {}, 'list': []}

    def homeVideoContent(self):
        try:
            _classes, vods = self._home_data()
            return {'list': vods}
        except Exception:
            return {'list': []}

    # ------------------------------------------------------------------ 分类列表
    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        tid = str(tid).strip()
        key = 'cat:%s:%d' % (tid, pg)
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        try:
            if tid == 'topic':
                if pg > 1:
                    result = {'list': [], 'page': pg, 'pagecount': 1,
                              'limit': 300, 'total': 0}
                else:
                    page = self._fetch_text(self.host + '/topic/')
                    vods = self._parse_cards(page)
                    result = {'list': vods, 'page': 1, 'pagecount': 1,
                              'limit': 300, 'total': len(vods)}
                return self._cache_set(key, result, 300)
            m = re.search(r'(\d+)', tid)
            tid_num = m.group(1) if m else tid
            if pg == 1:
                url = '%s/t/%s/' % (self.host, tid_num)
            else:
                url = '%s/t/%s/page/%d/' % (self.host, tid_num, pg)
            page = self._fetch_text(url)
            vods = self._parse_cards(page)
            pagecount = self._max_page_link(
                page, r'/t/%s/page/(\d+)/' % re.escape(tid_num))
            if pagecount is None:
                pagecount = pg + 1 if len(vods) >= 50 else pg
            total = self._parse_total(page)
            if total is None:
                total = pagecount * 50  # 估算: 页面无确切总数时
            result = {'list': vods, 'page': pg, 'pagecount': pagecount,
                      'limit': 50, 'total': total}
        except Exception:
            result = {'list': [], 'page': pg, 'pagecount': pg,
                      'limit': 50, 'total': 0}
        return self._cache_set(key, result, 300)


    # ------------------------------------------------------------------ 详情
    def _field_value(self, page, labels):
        """通用字段解析: 标签[:：]值, 到下一个标签/块结束为止; 缺失返回 ''。"""
        try:
            label_pat = '|'.join(re.escape(x) for x in labels)
            stop_pat = (r'(?:影片类型|类型|集数|更新时间|更新|标签|年份|上映年份|地区|国家|'
                        r'主演|演员|导演|简介|剧情简介|内容简介|状态|语言|时长)')
            m = re.search(
                r'(?is)(?:%s)\s*[:：]\s*(.*?)(?=%s\s*[:：]|</(?:p|li|div|dd|tr)>|<br\s*/?>|$)' 
                % (label_pat, stop_pat), page or '')
            if m:
                value = self._clean_text(m.group(1))
                return value[:1000]
        except Exception:
            pass
        return ''

    def _parse_detail(self, vid, page):
        vod = {
            'vod_id': str(vid),
            'vod_name': '',
            'vod_pic': '',
            'type_name': '',
            'vod_year': '',
            'vod_area': '',
            'vod_actor': '',
            'vod_director': '',
            'vod_content': '',
            'vod_remarks': '',
            'vod_tag': '',
            'vod_play_from': '',
            'vod_play_url': '',
        }
        page = page or ''
        # 标题
        m = re.search(r'(?is)<h1\b[^>]*>(.*?)</h1>', page)
        if m:
            vod['vod_name'] = self._clean_text(m.group(1))
        if not vod['vod_name']:
            m = re.search(r'(?is)<title>(.*?)</title>', page)
            if m:
                vod['vod_name'] = re.split(r'[-_|]', self._clean_text(m.group(1)))[0].strip()
        # 封面: 详情页封面位是广告图标, 优先卡片缓存带入的 pic
        vod['vod_pic'] = self._pic_cache.get(str(vid), '')
        if not vod['vod_pic']:
            m = re.search(r'(?is)<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', page)
            if m and '/upload/' in m.group(1):
                vod['vod_pic'] = self._valid_pic(m.group(1))
        # 分类: 面包屑 /t/<id>/ 链接文本优先
        for href, inner, _tag in self._anchors(page):
            if re.match(r'^/t/\d+/?$', href or ''):
                name = self._clean_text(inner)
                if name:
                    vod['type_name'] = name
                    break
        if not vod['type_name']:
            for hm in re.finditer(r'(?is)<h2\b[^>]*>(.*?)</h2>', page):
                name = self._clean_text(hm.group(1))
                if name and not re.search(r'推荐|相關|相关|猜你|熱門|热门|播放', name):
                    vod['type_name'] = name
                    break
        # 日期 -> remarks (h6 优先)
        remarks = ''
        m = re.search(r'(?is)<h6\b[^>]*>(.*?)</h6>', page)
        if m:
            dm = re.search(r'(\d{4}-\d{2}-\d{2})', self._clean_text(m.group(1)))
            if dm:
                remarks = dm.group(1)
        if not remarks:
            m = re.search(r'(?:更新时间|更新時間|日期)\s*[:：]\s*(\d{4}-\d{2}-\d{2})', page)
            if m:
                remarks = m.group(1)
        m = re.search(r'集数\s*[:：]\s*(更新至\s*\d+\s*集|共\s*\d+\s*集)', page)
        if m:
            ep = re.sub(r'\s+', '', m.group(1))
            remarks = (ep + ' ' + remarks).strip() if remarks else ep
        vod['vod_remarks'] = remarks
        # 通用字段兜底 (本站多缺失, 缺失填空)
        vod['vod_year'] = self._field_value(page, ['上映年份', '年份'])
        if vod['vod_year']:
            ym = re.search(r'(\d{4})', vod['vod_year'])
            vod['vod_year'] = ym.group(1) if ym else ''
        vod['vod_area'] = self._field_value(page, ['地区', '地區', '国家', '國家'])
        vod['vod_actor'] = self._field_value(page, ['主演', '演员', '演員'])
        vod['vod_director'] = self._field_value(page, ['导演', '導演'])
        vod['vod_content'] = self._field_value(page, ['剧情简介', '劇情簡介', '内容简介', '簡介', '简介'])
        # 播放线路名 (繁/简): 播放線路：<名> 按出现顺序对应 sid
        line_names = []
        for lm in re.finditer(r'播放[線线]路\s*[:：]\s*([^\s<]+)', page):
            name = self._clean_text(lm.group(1)).replace('$', '').replace('#', '').strip()
            if name and name not in line_names:
                line_names.append(name)
        # 选集: 只认同站 /v/<id>-<sid>-<nid>/, 站外广告外链剔除
        lines = {}
        order = []
        for href, inner, _tag in self._anchors(page):
            mm = re.match(r'^/v/(\d+)-(\d+)-(\d+)/?$', href or '')
            if not mm:
                continue
            sid, nid = mm.group(2), int(mm.group(3))
            ep = self._clean_text(inner) or ('第%d集' % nid)
            ep = ep.replace('$', '').replace('#', '').strip() or ('第%d集' % nid)
            path = '/v/%s-%s-%d/' % (mm.group(1), sid, nid)
            if sid not in lines:
                lines[sid] = []
                order.append(sid)
            if all(pth != path for _n, _e, pth in lines[sid]):
                lines[sid].append((nid, ep, path))
        if not order:
            vod['vod_play_from'] = line_names[0] if line_names else '线路1'
            vod['vod_play_url'] = '正片$/v/%s-1-1/' % vid
        else:
            froms = []
            urls = []
            for idx, sid in enumerate(order):
                eps = sorted(lines[sid], key=lambda x: x[0])
                if len(eps) == 1 and eps[0][1] == '播放影片':
                    eps = [(eps[0][0], '正片', eps[0][2])]
                elif len(eps) > 1:
                    eps = [(n, ('第%d集' % n if e == '播放影片' else e), pth)
                           for n, e, pth in eps]
                froms.append(line_names[idx] if idx < len(line_names)
                             else '线路%s' % sid)
                urls.append('#'.join('%s$%s' % (ep, path) for _n, ep, path in eps))
            vod['vod_play_from'] = '$$$'.join(froms)
            vod['vod_play_url'] = '$$$'.join(urls)
        return vod

    def detailContent(self, ids):
        result = []
        try:
            if isinstance(ids, (list, tuple)):
                id_list = list(ids)
            else:
                id_list = [ids]
            for raw_id in id_list:
                vid = str(raw_id).strip()
                m = re.search(r'(\d+)', vid)
                vid = m.group(1) if m else vid
                key = 'detail:%s' % vid
                cached = self._cache_get(key)
                if cached is not None:
                    result.append(cached)
                    continue
                page = self._fetch_text('%s/voddetail/%s/' % (self.host, vid))
                vod = self._parse_detail(vid, page)
                if not vod.get('vod_pic') and vod.get('vod_name'):
                    # 详情无真封面: suggest 按标题查一次, 按 id 匹配补 pic
                    try:
                        sug = self._search_suggest(vod['vod_name'], 1)
                        if sug:
                            for item in sug.get('list') or []:
                                if str(item.get('vod_id')) == str(vid) and item.get('vod_pic'):
                                    vod['vod_pic'] = item['vod_pic']
                                    break
                    except Exception:
                        pass
                self._cache_set(key, vod, 300)
                result.append(vod)
        except Exception:
            pass
        return {'list': result}

    # ------------------------------------------------------------------ 搜索
    def _search_suggest(self, key_word, pg):
        url = '%s/index.php/ajax/suggest?mid=1&wd=%s' % (
            self.host, urllib.parse.quote(key_word, safe=''))
        text = self._fetch_text(url)
        try:
            data = json.loads(text)
        except Exception:
            return None
        vods = []
        for item in data.get('list') or []:
            try:
                vid = str(item.get('id') or '').strip()
                if not vid:
                    continue
                pic = self._valid_pic(item.get('pic') or '')
                self._remember_pic(vid, pic)
                vods.append({
                    'vod_id': vid,
                    'vod_name': str(item.get('name') or ''),
                    'vod_pic': pic,
                    'vod_remarks': '',
                })
            except Exception:
                continue
        if not vods:
            return None
        def _int(v, default):
            try:
                return int(v)
            except Exception:
                return default
        return {
            'list': vods,
            'page': _int(data.get('page'), pg),
            'pagecount': _int(data.get('pagecount'), pg),
            'limit': _int(data.get('limit'), 20),
            'total': _int(data.get('total'), len(vods)),
        }

    def _search_page(self, key_word, pg):
        if pg == 1:
            url = '%s/s/?wd=%s' % (self.host, urllib.parse.quote(key_word, safe=''))
        else:
            url = '%s/s/page/%d/?wd=%s' % (
                self.host, pg, urllib.parse.quote(key_word, safe=''))
        page = self._fetch_text(url)
        vods = self._parse_cards(page)
        if not vods:
            return None
        pagecount = self._max_page_link(page, r'/s/page/(\d+)/')
        if pagecount is None:
            pagecount = pg + 1 if len(vods) >= 25 else pg
        total = self._parse_total(page)
        if total is None:
            total = pagecount * 25  # 估算
        return {'list': vods, 'page': pg, 'pagecount': pagecount,
                'limit': 25, 'total': total}

    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        key_word = str(key or '').strip()
        empty = {'list': [], 'page': pg, 'pagecount': pg, 'limit': 25, 'total': 0}
        if not key_word:
            return empty
        cache_key = 'search:%s:%s:%d' % (key_word, bool(quick), pg)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached
        result = None
        try:
            if quick:
                # 快搜优先 suggest JSON (一次请求, 无 HTML 解析)
                result = self._search_suggest(key_word, pg)
                if result is None:
                    result = self._search_page(key_word, pg)
            else:
                result = self._search_page(key_word, pg)
                if result is None:
                    result = self._search_suggest(key_word, pg)
        except Exception:
            result = None
        if result is None:
            result = empty
        return self._cache_set(cache_key, result, 120)

    # ------------------------------------------------------------------ 播放
    @staticmethod
    def _extract_js_object(page, var_names):
        """用括号配平提取 var xxx = {...}; 的 JSON 对象, 不跨 script 贪婪匹配。"""
        for name in var_names:
            for m in re.finditer(r'(?:var\s+)?%s\s*=\s*\{' % re.escape(name), page or ''):
                start = page.index('{', m.start())
                depth = 0
                in_str = False
                quote = ''
                escape = False
                for i in range(start, len(page)):
                    ch = page[i]
                    if in_str:
                        if escape:
                            escape = False
                        elif ch == '\\':
                            escape = True
                        elif ch == quote:
                            in_str = False
                        continue
                    if ch in ('"', "'"):
                        in_str = True
                        quote = ch
                    elif ch == '{':
                        depth += 1
                    elif ch == '}':
                        depth -= 1
                        if depth == 0:
                            raw = page[start:i + 1]
                            try:
                                return json.loads(raw)
                            except Exception:
                                try:
                                    return json.loads(raw.replace("'", '"'))
                                except Exception:
                                    break
                # 本变量解析失败则继续找下一个出现位置
        return None

    def _decode_player_url(self, url, encrypt):
        if not url:
            return ''
        url = html.unescape(str(url)).strip().replace('\\/', '/')
        try:
            encrypt = int(encrypt)
        except Exception:
            encrypt = 0
        try:
            if encrypt == 1:
                url = urllib.parse.unquote(url)
            elif encrypt == 2:
                padded = url + '=' * (-len(url) % 4)
                decoded = base64.b64decode(padded).decode('utf-8', 'ignore')
                url = urllib.parse.unquote(decoded)
        except Exception:
            return ''
        return url.strip()

    def _direct_from_page(self, page):
        """从播放页 HTML 提取直链: ①player_aaaa 等 JS 变量 ②明文 m3u8/mp4。"""
        if not page:
            return ''
        # ① JS 变量
        data = self._extract_js_object(
            page, ['player_aaaa', 'player_data', 'playerconfig', 'player_config'])
        if isinstance(data, dict):
            url = self._decode_player_url(data.get('url') or '', data.get('encrypt', 0))
            if url and ('.m3u8' in url or '.mp4' in url or url.startswith('http')):
                return self._abs(url)
        # ② 明文直链 (处理 \/ 转义), m3u8 优先, 跳过疑似广告地址
        text = page.replace('\\/', '/')
        candidates = re.findall(
            r'https?://[^\s"\'<>\\]+?\.(?:m3u8|mp4)(?:\?[^\s"\'<>]*)?', text)
        candidates += re.findall(
            r'(?<![\w/])/(?:[^\s"\'<>\\]+?)\.(?:m3u8|mp4)(?:\?[^\s"\'<>]*)?', text)
        m3u8s = [c for c in candidates if '.m3u8' in c]
        for cand in m3u8s + candidates:
            if _AD_URI_RE.search(urllib.parse.urlparse(cand).path):
                continue
            return self._abs(cand)
        return ''

    def _play_result(self, direct, referer=None):
        header = {'User-Agent': _UA, 'Referer': referer or self._referer()}
        url = direct
        if (self.clean_m3u8 or self.proxy_media) and '.m3u8' in direct:
            try:
                proxy = self.getProxyUrl()
            except Exception:
                proxy = ''
            if proxy:
                sep = '&' if '?' in proxy else '?'
                url = (proxy + sep + 'url=' + urllib.parse.quote(direct, safe='')
                       + '&referer=' + urllib.parse.quote(header['Referer'], safe=''))
        result = {'parse': 0, 'url': url, 'header': header}
        if '.m3u8' in direct:
            result['format'] = 'application/x-mpegURL'
        return result

    def playerContent(self, flag, id, vipFlags=None):
        play_id = str(id or '').strip()
        # id 本身已是直链时直接出
        if re.search(r'\.(?:m3u8|mp4)(?:\?|$)', play_id):
            return self._play_result(self._abs(play_id))
        cache_key = 'play:%s' % play_id
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached
        play_url = self._abs(play_id)
        direct = ''
        try:
            page = self._fetch_text(play_url)  # 只发一次请求
            direct = self._direct_from_page(page)
            if not direct:
                # ③ iframe 兜底: 再抓一层
                m = re.search(r'(?is)<iframe\b[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']',
                              page or '')
                if m:
                    iframe_url = self._abs(m.group(1))
                    if iframe_url and iframe_url != play_url:
                        inner = self._fetch_text(iframe_url)
                        direct = self._direct_from_page(inner)
        except Exception:
            direct = ''
        if direct:
            result = self._play_result(direct, referer=play_url)
            return self._cache_set(cache_key, result, 120)
        # 提取失败才回退嗅探
        return {'parse': 1, 'url': play_url,
                'header': {'User-Agent': _UA, 'Referer': play_url}}

    # ------------------------------------------------------------------ m3u8 清洗
    def _clean_m3u8(self, body, base_url):
        lines = [ln.rstrip('\r') for ln in (body or '').split('\n')]
        if not any(ln.startswith('#EXTM3U') for ln in lines):
            return body
        # 切成: 头部标签 + [(前置标签列表, URI, 时长)]
        header_lines = []
        segments = []
        pending = []
        for ln in lines:
            s = ln.strip()
            if not s:
                continue
            if s.startswith('#'):
                pending.append(s)
            else:
                duration = 0.0
                for tag in pending:
                    mm = re.match(r'#EXTINF:([\d.]+)', tag)
                    if mm:
                        try:
                            duration = float(mm.group(1))
                        except Exception:
                            duration = 0.0
                if segments or any(t.startswith('#EXTINF') or
                                   t.startswith('#EXT-X-STREAM-INF')
                                   for t in pending):
                    segments.append([pending, s, duration])
                else:
                    header_lines.extend(pending)
                    segments.append([[], s, duration])
                pending = []
        tail_lines = pending  # 如 #EXT-X-ENDLIST

        def is_ad(uri):
            path = urllib.parse.urlparse(uri).path
            return bool(_AD_URI_RE.search(path))

        remove = [False] * len(segments)
        # 单个广告分片直接剔除
        for i, (_tags, uri, _dur) in enumerate(segments):
            if is_ad(uri):
                remove[i] = True
        # 被 DISCONTINUITY 包裹的短孤立区块: 含广告特征则整块剔除
        blocks = []
        start = 0
        for i, (tags, _uri, _dur) in enumerate(segments):
            if i > start and any(t.startswith('#EXT-X-DISCONTINUITY') for t in tags):
                blocks.append((start, i))
                start = i
        blocks.append((start, len(segments)))
        for b_start, b_end in blocks:
            block = segments[b_start:b_end]
            total_dur = sum(d for _t, _u, d in block)
            if 0 < total_dur <= 30 and any(is_ad(u) for _t, u, _d in block):
                for i in range(b_start, b_end):
                    remove[i] = True
        if all(remove) and segments:
            return body  # 全删光说明误判, 回退原文

        def abs_uri(uri):
            return urllib.parse.urljoin(base_url, uri)

        def rewrite_tag(tag):
            # EXT-X-KEY / EXT-X-MAP 等的 URI="..." 改绝对
            def _rep(m):
                return 'URI="%s"' % abs_uri(m.group(1))
            return re.sub(r'URI="([^"]+)"', _rep, tag)

        out = []
        seen_extm3u = False
        for tag in header_lines:
            if tag.startswith('#EXTM3U'):
                seen_extm3u = True
            out.append(rewrite_tag(tag))
        if not seen_extm3u:
            out.insert(0, '#EXTM3U')
        for i, (tags, uri, _dur) in enumerate(segments):
            if remove[i]:
                # 保留 KEY/MAP, 后续分片可能依赖
                for tag in tags:
                    if tag.startswith('#EXT-X-KEY') or tag.startswith('#EXT-X-MAP'):
                        out.append(rewrite_tag(tag))
                continue
            for tag in tags:
                out.append(rewrite_tag(tag))
            out.append(abs_uri(uri))
        for tag in tail_lines:
            out.append(rewrite_tag(tag))
        # 清理连续/结尾的 DISCONTINUITY
        cleaned = []
        for ln in out:
            if ln.startswith('#EXT-X-DISCONTINUITY') and cleaned and \
                    cleaned[-1].startswith('#EXT-X-DISCONTINUITY'):
                continue
            cleaned.append(ln)
        while cleaned and cleaned[-1].startswith('#EXT-X-DISCONTINUITY'):
            cleaned.pop()
        if not any(not ln.startswith('#') for ln in cleaned):
            return body
        return '\n'.join(cleaned) + '\n'

    def localProxy(self, param):
        try:
            url = ''
            referer = ''
            if isinstance(param, dict):
                url = param.get('url') or ''
                referer = param.get('referer') or ''
            elif isinstance(param, str):
                s = param.lstrip('?')
                if s.startswith('url=') or '&url=' in s:
                    qs = urllib.parse.parse_qs(s, keep_blank_values=True)
                    url = (qs.get('url') or [''])[0]
                    referer = (qs.get('referer') or [''])[0]
                else:
                    url = s
            url = html.unescape(str(url or '')).strip()
            if not url:
                return []
            body = self._http_get(url, referer=referer or None)
            if not body:
                return []
            path = urllib.parse.urlparse(url).path.lower()
            if path.endswith('.m3u8') or '#EXTM3U' in body[:64]:
                try:
                    cleaned = self._clean_m3u8(body, url)
                except Exception:
                    cleaned = body  # 清洗失败回退原文
                return [200, 'application/vnd.apple.mpegurl', cleaned]
            return [200, 'text/plain', body]
        except Exception:
            return []
