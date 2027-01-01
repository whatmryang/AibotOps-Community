"""ip2region v4 xdb 离线归属地查询（vendored 官方 Python binding，纯 stdlib 无第三方依赖）。

上游：github.com/lionsoul2014/ip2region（Apache-2.0 OR MIT，LICENSE.md 随包保留），
app/vendor/ip2region/{util,searcher}.py 为官方 binding/python 原样拷贝，勿改。
数据文件 backend/assets/ip2region_v4.xdb（~11MB，随镜像打包；data/ 是 volume
挂载点会遮蔽镜像内容，勿放 data）。

契约：
- lookup(ip) → "中国|河南省|郑州市|联通|CN" 原始串；非IPv4/未收录/库缺失 → ""（静默，绝不抛）。
- geo_short(ip) → "河南省郑州市·联通"（去掉 0 占位段，截断64字符供 SecEvent.geo）。
- 懒加载 + 锁：首次调用把 xdb 读入内存走 content-buffer 查询（零磁盘IO），
  加载失败记一次日志后永返 ""，绝不影响告警主链路。
"""
import ipaddress
import logging
import threading
from pathlib import Path
log = logging.getLogger('aibotops.sec_geo')
_ASSET = Path(__file__).resolve().parent.parent / 'assets' / 'ip2region_v4.xdb'
_searcher = None
_lock = threading.Lock()

def _get():
    global _searcher
    if _searcher is not None:
        return _searcher
    with _lock:
        if _searcher is not None:
            return _searcher
        try:
            from .vendor import ip2region
            buf = _ASSET.read_bytes()
            _searcher = ip2region.new_with_buffer(ip2region.util.IPv4, buf)
        except Exception:
            log.warning('ip2region xdb 加载失败（归属地将留空）: %s', _ASSET, exc_info=True)
            _searcher = False
    return _searcher

def lookup(ip: str) -> str:
    """原始 region 串；任何失败静默返 ""（归属地是增强信息，绝不能影响主链路）。"""
    try:
        ipaddress.IPv4Address((ip or '').strip())
    except ValueError:
        return ''
    s = _get()
    if not s:
        return ''
    try:
        return s.search(ip.strip()) or ''
    except Exception:
        log.warning('ip2region search failed ip=%s', ip, exc_info=True)
        return ''

def geo_short(ip: str) -> str:
    """展示串：河南省郑州市·联通（≤64字符适配 SecEvent.geo 列宽）。

    实测本 xdb（ip2region_v4 官方库）境内格式为「国家|省|市|ISP|国家码」，
    如 中国|河南省|郑州市|联通|CN；ISP 缺失时为 0（中国|北京市|北京市|0|CN）。
    境外为「国家|省/州|市|ISP|国家码」，如 United States|California|Mountain View|Google LLC|US。
    必须按固定位置取段再剔 0——先滤 0 再按下标取会在 ISP=0 时把国家码顶到
    ISP 位，输出「北京市·CN」错串（OCR r1 high，实测 1.2.4.8 复现）。
    """
    raw = lookup(ip)
    if not raw:
        return ''
    seg = raw.split('|')
    if len(seg) < 5:
        parts = [p for p in seg if p and p != '0']
        return '·'.join(parts)[:64]
    country, prov, city, isp, _cc = seg[:5]
    ok = lambda p: bool(p) and p != '0'
    if ok(country) and country not in ('中国', 'China'):
        out = []
        for p in (country, prov, city, isp):
            if ok(p) and (not out or out[-1] != p):
                out.append(p)
        return '·'.join(out)[:64]
    if ok(prov) and ok(city):
        place = prov if prov == city else prov + city
    elif ok(prov):
        place = prov
    elif ok(city):
        place = city
    else:
        place = country if ok(country) else ''
    s = place + ('·' + isp if ok(isp) else '')
    return s[:64]
