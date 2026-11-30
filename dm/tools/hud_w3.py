"""PEANUTS(personal build fold13): The Witcher 3's HUD anchors at the edges of a taller layer (hud_fill_games.py engine w3)."""
#
# hud_anchors.redswf (startup.bundle entry, zstd -> CR2W CSwfResource -> CFX zlib GFx) places 22 anchor sprites on its root timeline: frame 1 (16:9),
# 2 (4:3, chosen by AspectRatio.getCurrentAspectRatio within 0.1 of 4/3 or 5/4), 3 (21:9), 4 (16:9 variant). The stage (1920x1080) is shown "showAll":
# on a taller W x H layer the visible stage is y0..y1 = 540 -+ 0.75 H * 1920 / 1280 / ... (height 1920 H / W). This rewrites every frame's matrix of each
# anchor to one layout for the layer: the 4:3 frame's layout (H >= 960 on a 1280 width) or the 16:9 one (below), its top anchors (y < 360) moved up and its
# bottom anchors (y > 720) moved down by the extra half height, the ones between kept. Whatever frame the script picks, the anchors are at the edges.
# The entry keeps its size, its CRC32 (forged in the padding after the zlib stream) and its stored zstd size (padding searched / zstd skippable frame), so
# the bundle's TOC and metadata.store stay valid: only the entry's stored bytes change, in place.
import struct, zlib

NAME = b'gameplay\\gui_new\\swf\\hud\\hud_anchors.redswf'
TOP, BOTTOM = 360.0, 720.0


class Error(Exception): pass


def zstd():
    try: from compression import zstd as z
    except ImportError:
        from backports import zstd as z   # noqa
    return z


# ---- bundle (POTATO70) ----
def toc_entry(b):
    if b[:8] != b'POTATO70': raise Error('not a POTATO70 bundle')
    tsz = struct.unpack_from('<I', b, 0x10)[0]
    for i in range(tsz // 0x140):
        e = 0x20 + i * 0x140
        if b[e:e + 0x100].split(b'\0')[0] == NAME:
            size, zsize, off = struct.unpack_from('<III', b, e + 0x114)
            crc, comp = struct.unpack_from('<II', b, e + 0x138)
            return e, off, size, zsize, crc, comp
    raise Error('hud_anchors.redswf is not in this bundle')


# ---- SWF bits ----
class Bits:
    def __init__(s, b, o): s.b = b; s.p = o * 8
    def ub(s, n):
        v = 0
        for _ in range(n): v = (v << 1) | ((s.b[s.p >> 3] >> (7 - (s.p & 7))) & 1); s.p += 1
        return v
    def sb(s, n):
        v = s.ub(n); return v - (1 << n) if n and v & (1 << (n - 1)) else v
    def end(s): return (s.p + 7) >> 3


def read_matrix(b, o):
    r = Bits(b, o); m = [None, None, 0, 0]
    if r.ub(1): n = r.ub(5); m[0] = (r.sb(n), r.sb(n))
    if r.ub(1): n = r.ub(5); m[1] = (r.sb(n), r.sb(n))
    n = r.ub(5); m[2] = r.sb(n); m[3] = r.sb(n)
    return m, r.end()


def nbits(*vs):
    n = 1
    for v in vs:
        while not (-(1 << (n - 1)) <= v < (1 << (n - 1))): n += 1
    return n


def write_matrix(m):
    bits = []
    def put(v, n): bits.extend((v >> (n - 1 - i)) & 1 for i in range(n))
    for pair in (m[0], m[1]):
        if pair is None: put(0, 1)
        else: n = nbits(*pair); put(1, 1); put(n, 5); put(pair[0] & ((1 << n) - 1), n); put(pair[1] & ((1 << n) - 1), n)
    n = nbits(m[2], m[3]) if (m[2] or m[3]) else 0
    put(n, 5)
    if n: put(m[2] & ((1 << n) - 1), n); put(m[3] & ((1 << n) - 1), n)
    bits += [0] * (-len(bits) % 8)
    return bytes(int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))


def tags(d):
    nb = d[8] >> 3; o = 8 + (5 + 4 * nb + 7) // 8 + 4
    out = []
    while o < len(d):
        h = struct.unpack_from('<H', d, o)[0]; t, l = h >> 6, h & 63; hs = 2
        if l == 63: l = struct.unpack_from('<I', d, o + 2)[0]; hs = 6
        out.append([t, d[o + hs:o + hs + l], d[o:o + hs]]); o += hs + l
        if t == 0: break
    return d[:8 + (5 + 4 * nb + 7) // 8 + 4], out


def place_parts(body):
    """PlaceObject2 body -> (prefix up to the matrix, matrix, suffix) or None without a matrix"""
    fl = body[0]; o = 3
    if fl & 2: o += 2
    if not fl & 4: return None
    m, e = read_matrix(body, o)
    return body[:o], m, body[e:]


def layout(tl, W, H):
    """{depth: (x, y, sx, sy) twips/16.16} for a W x H layer from the root timeline's frames"""
    fr, pos, name = 1, {}, {}
    for t, body, _h in tl:
        if t == 1: fr += 1
        elif t == 26:
            fl = body[0]; dp = struct.unpack_from('<H', body, 1)[0]
            p = place_parts(body)
            if p: pos.setdefault(dp, {})[fr] = p[1]
            if fl & 32:
                o = len(body) - len(p[2]) if p else (5 if fl & 2 else 3)
                if fl & 8:   # CXFORMWITHALPHA
                    r = Bits(body, o); ha = r.ub(1); hm = r.ub(1); n = r.ub(4)
                    for _ in range((4 if hm else 0) + (4 if ha else 0)): r.sb(n)
                    o = r.end()
                if fl & 16: o += 2
                name[dp] = body[o:].split(b'\0')[0].decode('latin1')
    vis = H * 1920.0 / W                                    # visible stage height (showAll, scale W / 1920)
    base_f, base_h = (2, 1440.0) if vis >= 1440.0 else (1, 1080.0)
    e = (vis - base_h) / 2 * 20                               # extra half height in twips
    out = {}
    for dp, fs in pos.items():
        if not name.get(dp, '').startswith('mcAnchor'): continue
        m = fs.get(base_f) or fs[1]
        y = m[3] / 20.0
        dy = -e if y < TOP else e if y > BOTTOM else 0
        out[dp] = [m[0], m[1], m[2], int(round(m[3] + dy))]
    return out, name, (base_f, vis)


def rewrite_swf(g, W, H, log):
    head, tl = tags(g)
    lay, name, (bf, vis) = layout(tl, W, H)
    log.append(f'  hud_anchors: visible stage {vis:.0f} px high, layout of frame {bf} at the edges')
    for dp in sorted(lay, key=lambda d: name[d]):
        m = lay[dp]; log.append(f'    {name[dp]}: ({m[2] / 20:.1f}, {m[3] / 20:.1f})')
    for tg in tl:
        if tg[0] == 26:
            p = place_parts(tg[1]); dp = struct.unpack_from('<H', tg[1], 1)[0]
            if p and dp in lay: tg[1] = p[0] + write_matrix(lay[dp]) + p[2]
        if tg[0] == 77: tg[1] = b''                         # Metadata (XMP): room for the padding
    body = bytearray(head)
    for t, b, h in tl:
        if t == 77 and not b: continue
        if len(h) == 6 or len(b) >= 63: h = struct.pack('<HI', (t << 6) | 63, len(b))   # keeps a long header long
        else: h = struct.pack('<H', (t << 6) | len(b))
        body += h + b
    struct.pack_into('<I', body, 4, len(body))
    return bytes(body)


CRC_TABLE = [0] * 256
for i in range(256):
    c = i
    for _ in range(8): c = (c >> 1) ^ 0xEDB88320 if c & 1 else c >> 1
    CRC_TABLE[i] = c


def forge_crc(buf, pos, target):
    """set buf[pos:pos+4] so that crc32(buf) == target"""
    buf[pos:pos + 4] = b'\0\0\0\0'
    # crc state before pos
    pre = zlib.crc32(bytes(buf[:pos])) ^ 0xffffffff
    # state needed after the 4 bytes: run the suffix backwards from the target
    st = target ^ 0xffffffff
    inv = {CRC_TABLE[i] >> 24: i for i in range(256)}
    for c in reversed(bytes(buf[pos + 4:])):
        i = inv[st >> 24]; st = ((st ^ CRC_TABLE[i]) << 8 | (i ^ c)) & 0xffffffff
    # four bytes taking pre to st
    for k in range(4):
        i = inv[st >> 24]; st = ((st ^ CRC_TABLE[i]) << 8 | i) & 0xffffffff
    # st is now the state the 4 bytes must start from with xor'd low bytes: solve forward
    want = st
    x = pre ^ want
    buf[pos:pos + 4] = struct.pack('<I', x)
    assert zlib.crc32(bytes(buf)) == target, 'crc forge'


def rewrite_cr2w(cr, W, H, log):
    i = cr.find(b'CFX')
    alen = struct.unpack_from('<I', cr, i - 4)[0]
    if alen < 16 or i + alen > len(cr): raise Error('hud_anchors: CFX array not where expected')
    do = zlib.decompressobj(); g = b'GFX' + cr[i + 3:i + 8] + do.decompress(cr[i + 8:i + alen])
    if not do.eof: raise Error('hud_anchors: zlib stream does not end in the array')
    new = rewrite_swf(g, W, H, log)
    z = zlib.compress(new[8:], 9)
    room = alen - 8 - len(z)
    if room < 64: raise Error(f'hud_anchors: new zlib stream {len(z)} bytes, {room} left in the array')
    arr = bytearray(b'CFX' + new[3:8] + z + b'\0' * room)
    out = bytearray(cr[:i]) + arr + cr[i + alen:]
    return out, i + 8 + len(z), room


def w3anchors(raw, size, log, what):
    import hud_fill
    W, H = hud_fill.size_of(size)
    if W * 1080 >= H * 1920: return raw, 0                   # wider: the 21:9 frame does it
    b = bytearray(raw)
    e, off, size_, zsize, crc, comp = toc_entry(b)
    if comp != 7: raise Error(f'hud_anchors: compression {comp}, not zstd')
    z = zstd()
    cr = z.decompress(bytes(b[off:off + zsize]))
    if len(cr) != size_ or zlib.crc32(cr) != crc: raise Error('hud_anchors: entry size or CRC32 is not the TOC\'s')
    out, pad, room = rewrite_cr2w(cr, W, H, log)
    # the padding: k random-ish bytes then zeros then the 4 CRC bytes, k searched for the stored zstd size
    import random
    rnd = random.Random(1); noise = bytes(rnd.getrandbits(8) for _ in range(room))
    def build(k):
        o = bytearray(out); o[pad:pad + k] = noise[:k]
        forge_crc(o, pad + room - 4, crc); return bytes(o)
    def comp_(k): return z.compress(build(k), 19)
    lo, hi = 0, room - 4; best = None
    while lo <= hi:
        k = (lo + hi) // 2; c = comp_(k)
        if len(c) == zsize: best = c; break
        if len(c) < zsize: lo = k + 1
        else: hi = k - 1
    if best is None:
        for k in range(max(0, hi - 16), min(room - 4, hi + 16) + 1):
            c = comp_(k)
            if len(c) == zsize: best = c; break
    if best is None:   # a zstd skippable frame fills the rest
        c = comp_(0)
        if len(c) + 8 > zsize: raise Error(f'hud_anchors: zstd {len(c)} bytes, the entry has {zsize}')
        best = c + struct.pack('<II', 0x184D2A50, zsize - len(c) - 8) + b'\0' * (zsize - len(c) - 8)
    assert len(best) == zsize
    chk = z.decompress(best)
    if len(chk) != size_ or zlib.crc32(chk) != crc: raise Error('hud_anchors: check failed')
    b[off:off + zsize] = best
    log.append(f'  {what}: hud_anchors entry rewritten in place ({zsize} bytes at {off:#x}, CRC {crc:08x} kept)')
    return bytes(b), 21
