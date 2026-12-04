"""`.carter` v1 bundles: write, read and seal, with the app's rules.

The format, in short. A bundle is a stored (uncompressed) zip. The first entry is `mimetype`, the second is
`carter.json` (the manifest: the sha256 of every other entry). Key art stills come right after it, then
`layout.json`, optional `info.json`, `info.generated.json`, `preview.png`, `data/collections.json`, `history/`
entries, `assets/` files, and declared sections. A seal (Ed25519 over carter.json and over layout.json) sits in the
zip's end comment. The reader refuses everything the phone's reader refuses.

Where a package comes from: `with_provenance` writes claims (text -> text) into the manifest's `bundle.provenance`,
which the publisher's seal covers; `author_block` is the author's own signature over the manifest, carried in the
seal record (`seal(..., author=)`); `seal_info` reads both back and says what is proven.

Spec: CAR-TER docs/superpowers/specs/2026-11-25-carter-bundle-v1.md. The phone's reader is
Packages/CARTERLayoutFile (StoredZip, LayoutPackage, LayoutSeal).
"""
import base64
import hashlib
import json
import struct

try:
    from binascii import crc32 as _bcrc
except ImportError:
    _bcrc = None

MIMETYPE = b'application/vnd.carter.package'
SEAL_PREFIX = b'CARTERSEAL1 '
MAX_ENTRIES = 4096
MAX_PACKAGE = 64 << 20
MAX_LAYOUT = 2 << 20
MAX_COMMENT = 0xFFFF
MAX_SEAL = 4096
KEYART_MAX_BYTES = 1 << 20
KEYART_MAX_STILLS = 8
SECTION_CAPS = {'demo': 1 << 20}
BUILT_IN = {'mimetype', 'carter.json', 'layout.json', 'info.json', 'info.generated.json', 'preview.png',
            'history', 'data', 'assets'}
KNOWN_SECTIONS = {'keyart'}
MAX_ASSET_NAME = 128
MAX_IMAGE_SIDE = 8192
MAX_DATA = 16 << 20
MAX_COLLECTIONS = 32
MAX_FIELDS = 64
ASSET_TYPES = {'png': 'image', 'jpg': 'image', 'jpeg': 'image', 'heic': 'image', 'webp': 'image', 'gif': 'image',
               'usdz': 'model', 'glb': 'model', 'm4a': 'sound', 'mp3': 'sound', 'wav': 'sound', 'caf': 'sound',
               'ttf': 'font', 'otf': 'font'}
ASSET_CAPS = {'image': 8 << 20, 'model': 32 << 20, 'sound': 16 << 20, 'font': 4 << 20}
OWNED_KEYS = ('format', 'formatVersion', 'minReader', 'layoutId', 'layoutName', 'entries', 'sections', 'bundle',
              'app', 'keyart')
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'
HEIC_BRANDS = (b'heic', b'heix', b'mif1', b'msf1', b'heim', b'heis', b'hevc', b'hevx')
DOS_DATE = 0x0021  # 1980-01-01
UTF8_FLAG = 0x0800
_TABLE = []


class BundleError(ValueError):
    pass


def _crc32_pure(data):
    if not _TABLE:
        for n in range(256):
            c = n
            for _ in range(8):
                c = (c >> 1) ^ 0xEDB88320 if c & 1 else c >> 1
            _TABLE.append(c)
    crc = 0xFFFFFFFF
    for byte in data:
        crc = _TABLE[(crc ^ byte) & 0xFF] ^ (crc >> 8)
    return (crc ^ 0xFFFFFFFF) & 0xFFFFFFFF


def crc32(data):
    if _bcrc is not None:
        return _bcrc(data) & 0xFFFFFFFF
    return _crc32_pure(data)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def is_safe_name(name):
    """A name that is the same file on every system: no absolute path, backslash, control character, empty,
    `.` or `..` part, and no part that Windows rewrites (one that ends in `.` or a space, or has a `:`, which
    would make `x.py.` or `x.py::$DATA` a .py file there)."""
    if not name or name.startswith('/') or '\\' in name or len(name.encode()) > 1024:
        return False
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in name):
        return False
    return not any(part in ('', '.', '..') or part.endswith(('.', ' ')) or ':' in part
                   for part in name.split('/'))


# -- the zip container (StoredZip) ----------------------------------------------------------------------------------

def write_zip(entries, comment=b''):
    """`entries`: [(path, bytes)], kept in order. Same entries + comment -> same bytes, always."""
    if len(entries) > MAX_ENTRIES:
        raise BundleError('%d entries' % len(entries))
    if len(comment) > MAX_COMMENT:
        raise BundleError('a %d-byte comment' % len(comment))
    out, central, seen = bytearray(), bytearray(), set()
    for path, data in entries:
        if not is_safe_name(path):
            raise BundleError("unsafe entry name '%s'" % path)
        if path in seen:
            raise BundleError("entry '%s' appears twice" % path)
        seen.add(path)
        name, crc, offset = path.encode(), crc32(data), len(out)
        out += struct.pack('<IHHHHHIIIHH', 0x04034B50, 10, UTF8_FLAG, 0, 0, DOS_DATE, crc, len(data), len(data),
                           len(name), 0) + name + data
        central += struct.pack('<IHHHHHHIIIHHHHHII', 0x02014B50, 20, 10, UTF8_FLAG, 0, 0, DOS_DATE, crc, len(data),
                               len(data), len(name), 0, 0, 0, 0, 0, offset) + name
    if len(out) + len(central) >= 0xFFFFFFFF:
        raise BundleError('archive too large')
    return bytes(out + central + struct.pack('<IHHHHIIH', 0x06054B50, 0, 0, len(entries), len(entries), len(central),
                                             len(out), len(comment)) + comment)


def _end_record(b):
    """The earliest end record whose comment runs exactly to the end of the file (as the app's reader)."""
    found, i = None, len(b) - 22
    lowest = max(0, len(b) - 22 - MAX_COMMENT)
    while i >= lowest:
        if b[i:i + 4] == b'PK\x05\x06' and i + 22 + struct.unpack_from('<H', b, i + 20)[0] == len(b):
            found = i
        i -= 1
    return found


def _directory(b, eocd):
    """Directory records [(name, crc, local, start, usize)] and the directory offset, bounds-checked."""
    count, size, offset = struct.unpack_from('<HII', b, eocd + 10)
    if offset + size > eocd:
        raise BundleError('directory outside the archive')
    if count > MAX_ENTRIES:
        raise BundleError('%d entries' % count)
    records, seen, p = [], set(), offset
    for _ in range(count):
        if p + 46 > eocd or b[p:p + 4] != b'PK\x01\x02':
            raise BundleError('bad directory record')
        flags, method = struct.unpack_from('<HH', b, p + 8)
        crc, csize, usize, nlen, xlen, clen = struct.unpack_from('<IIIHHH', b, p + 16)
        local = struct.unpack_from('<I', b, p + 42)[0]
        if p + 46 + nlen > eocd:
            raise BundleError('directory name past the end')
        name = b[p + 46:p + 46 + nlen].decode('utf-8', 'replace')
        p += 46 + nlen + xlen + clen
        if flags & 1:
            raise BundleError("encrypted entry '%s'" % name)
        if method != 0 or csize != usize:
            raise BundleError("compressed entry '%s'" % name)
        if not is_safe_name(name):
            raise BundleError("unsafe entry name '%s'" % name)
        if name in seen:
            raise BundleError("entry '%s' appears twice" % name)
        seen.add(name)
        if local + 30 > offset or b[local:local + 4] != b'PK\x03\x04':
            raise BundleError("bad local header for '%s'" % name)
        lnlen, lxlen = struct.unpack_from('<HH', b, local + 26)
        start = local + 30 + lnlen + lxlen
        if start + usize > offset:
            raise BundleError("entry '%s' runs past its end" % name)
        records.append((name, crc, local, start, usize))
    return records, offset


def read_zip(data):
    """-> ([(path, bytes)], comment). Refuses what the app refuses: compressed, encrypted, unsafe, overlapping."""
    b = bytes(data)
    if len(b) < 22 or b[:2] != b'PK':
        raise BundleError('not a zip archive')
    eocd = _end_record(b)
    if eocd is None:
        raise BundleError('no end-of-directory record')
    records, offset = _directory(b, eocd)
    nxt = 0
    for name, _, local, start, usize in sorted(records, key=lambda r: r[2]):
        if local != nxt:
            raise BundleError("entries overlap or leave a gap at '%s'" % name)
        nxt = start + usize
    if nxt != offset:
        raise BundleError('entries do not end where the directory begins')
    entries = []
    for name, crc, _, start, usize in records:
        body = b[start:start + usize]
        if crc32(body) != crc:
            raise BundleError("checksum of '%s'" % name)
        entries.append((name, body))
    return entries, b[eocd + 22:]


def replace_comment(data, comment):
    if len(comment) > MAX_COMMENT:
        raise BundleError('a %d-byte comment' % len(comment))
    b = bytes(data)
    eocd = _end_record(b)
    if eocd is None:
        raise BundleError('no end-of-directory record')
    return b[:eocd + 20] + struct.pack('<H', len(comment)) + comment


# -- checks: key art, assets, data ----------------------------------------------------------------------------------

def _no_constant(name):
    raise ValueError('%s is not a finite number' % name)


def _finite_float(text):
    value = float(text)
    if value != value or abs(value) == float('inf'):
        raise ValueError('%s is not a finite number' % text)
    return value


def strict_loads(data, object_hook=None):
    """json.loads that refuses NaN, Infinity and numbers too big for a float (the phone's decoders do)."""
    return json.loads(data, parse_constant=_no_constant, parse_float=_finite_float, object_hook=object_hook)


def _json(obj):
    try:
        return (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode()
    except (ValueError, TypeError, UnicodeEncodeError, RecursionError) as e:
        raise BundleError('cannot write JSON: %s' % e)


def check_still(path, data):
    name = path[len('keyart/'):] if path.startswith('keyart/') else ''
    if not name or '/' in name or not is_safe_name(path):
        raise BundleError("key art '%s' is not a file directly under keyart/" % path)
    if len(data) > KEYART_MAX_BYTES:
        raise BundleError("key art '%s' is %d bytes" % (path, len(data)))
    if not (data[:3] == b'\xff\xd8\xff' or data[:8] == PNG_MAGIC):
        raise BundleError("key art '%s' is not a JPEG or PNG" % path)


def _riff(data, kind):
    return data[:4] == b'RIFF' and data[8:12] == kind


def _magic_ok(ext, d):
    if ext == 'png':
        return d[:8] == PNG_MAGIC
    if ext in ('jpg', 'jpeg'):
        return d[:3] == b'\xff\xd8\xff'
    if ext == 'gif':
        return d[:6] in (b'GIF87a', b'GIF89a')
    if ext == 'webp':
        return _riff(d, b'WEBP')
    if ext == 'heic':
        return d[4:8] == b'ftyp' and d[8:12] in HEIC_BRANDS
    if ext == 'usdz':
        return d[:4] == b'PK\x03\x04'
    if ext == 'glb':
        return d[:4] == b'glTF'
    if ext == 'm4a':
        return d[4:8] == b'ftyp'
    if ext == 'mp3':
        return d[:3] == b'ID3' or (len(d) > 1 and d[0] == 0xFF and d[1] & 0xE0 == 0xE0)
    if ext == 'wav':
        return _riff(d, b'WAVE')
    if ext == 'caf':
        return d[:4] == b'caff'
    if ext == 'ttf':
        return d[:4] in (b'\x00\x01\x00\x00', b'true')
    if ext == 'otf':
        return d[:4] == b'OTTO'
    return False


def _jpeg_size(d):
    i, n = 2, len(d)
    while i + 4 <= n:
        if d[i] != 0xFF:
            return None
        marker = d[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if i + 9 > n:
                return None
            return struct.unpack_from('>H', d, i + 7)[0], struct.unpack_from('>H', d, i + 5)[0]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        i += 2 + struct.unpack_from('>H', d, i + 2)[0]
    return None


def _webp_size(d):
    kind = d[12:16]
    if kind == b'VP8 ' and len(d) >= 30:
        return struct.unpack_from('<H', d, 26)[0] & 0x3FFF, struct.unpack_from('<H', d, 28)[0] & 0x3FFF
    if kind == b'VP8L' and len(d) >= 25:
        b0, b1, b2, b3 = d[21], d[22], d[23], d[24]
        return 1 + (b0 | (b1 & 0x3F) << 8), 1 + ((b1 >> 6) | b2 << 2 | (b3 & 0x0F) << 10)
    if kind == b'VP8X' and len(d) >= 30:
        return (1 + (d[24] | d[25] << 8 | d[26] << 16)), (1 + (d[27] | d[28] << 8 | d[29] << 16))
    return None


def image_size(data):
    """(width, height) of a PNG, GIF, JPEG or WebP, or None (HEIC, truncated or unknown)."""
    d = bytes(data)
    if d[:8] == PNG_MAGIC and len(d) >= 24:
        return struct.unpack_from('>II', d, 16)
    if d[:6] in (b'GIF87a', b'GIF89a') and len(d) >= 10:
        return struct.unpack_from('<HH', d, 6)
    if d[:3] == b'\xff\xd8\xff':
        return _jpeg_size(d)
    if _riff(d, b'WEBP'):
        return _webp_size(d)
    return None


def check_asset(name, data):
    """-> the kind ('image', 'model', 'sound', 'font'), or BundleError naming the asset."""
    if not is_safe_name(name) or len(name.encode()) > MAX_ASSET_NAME:
        raise BundleError("asset name '%s'" % name)
    ext = name.rsplit('.', 1)[1].lower() if '.' in name else ''
    kind = ASSET_TYPES.get(ext)
    if kind is None:
        raise BundleError("asset '%s' has an unsupported type" % name)
    if not _magic_ok(ext, data):
        raise BundleError("asset '%s' is not a %s file" % (name, ext))
    if len(data) > ASSET_CAPS[kind]:
        raise BundleError("asset '%s' is %d bytes (at most %d)" % (name, len(data), ASSET_CAPS[kind]))
    if kind == 'image':
        size = image_size(data)
        if size is not None and max(size) > MAX_IMAGE_SIDE:
            raise BundleError("asset '%s' is %dx%d px (at most %d a side)" % (name, size[0], size[1], MAX_IMAGE_SIDE))
    return kind


def _check_collection(c):
    if not isinstance(c, dict) or not isinstance(c.get('namespace'), str) or not isinstance(c.get('collection'), str):
        raise BundleError("data/collections.json: a collection lacks 'namespace' or 'collection'")
    for key in ('layoutId', 'layoutName'):
        if key in c and not isinstance(c[key], str):
            raise BundleError("data/collections.json: '%s' is not text" % key)
    fields = (c.get('declaration') or {}).get('fields') if isinstance(c.get('declaration'), dict) else None
    if not isinstance(fields, dict):
        raise BundleError("data/collections.json: '%s' has no declaration.fields" % c['collection'])
    if len(fields) > MAX_FIELDS:
        raise BundleError("collection '%s' has %d fields (at most %d)" % (c['collection'], len(fields), MAX_FIELDS))
    rows = c.get('rows')
    if not isinstance(rows, list):
        raise BundleError("data/collections.json: '%s' has no rows list" % c['collection'])
    for row in rows:
        ok = isinstance(row, dict) and isinstance(row.get('fields'), dict)
        for key in ('id', 'createdAt', 'updatedAt'):
            ok = ok and isinstance(row.get(key), str)
        if not ok:
            raise BundleError("data/collections.json: a row of '%s' lacks id, createdAt, updatedAt or fields"
                              % c['collection'])


def check_data(data):
    """Rules for data/collections.json (LayoutDataBundle v1)."""
    if len(data) > MAX_DATA:
        raise BundleError('data/collections.json is %d bytes' % len(data))
    try:
        doc = strict_loads(data)
    except (ValueError, RecursionError):
        doc = None
    if not isinstance(doc, dict) or not isinstance(doc.get('collections'), list):
        raise BundleError('unreadable data/collections.json')
    version = doc.get('version', 1)
    if isinstance(version, bool) or not isinstance(version, int) or version > 1:
        raise BundleError('data/collections.json version %s is newer than this reader' % version)
    counts = {}
    for c in doc['collections']:
        _check_collection(c)
        counts[c['namespace']] = counts.get(c['namespace'], 0) + 1
    for ns in sorted(counts):
        if counts[ns] > MAX_COLLECTIONS:
            raise BundleError("namespace '%s' has %d collections (at most %d)" % (ns, counts[ns], MAX_COLLECTIONS))


# -- the bundle (LayoutPackage): write ------------------------------------------------------------------------------

def _keyart_body(keyart, declared):
    if len(keyart) > KEYART_MAX_STILLS:
        raise BundleError('%d stills' % len(keyart))
    for record, still in keyart:
        check_still(record['path'], still)
    declared['keyart'] = {'version': 1}
    return [(r['path'], d) for r, d in keyart]


def _asset_body(assets):
    seen, body = set(), []
    for name, blob in sorted(assets, key=lambda a: a[0]):
        if name in seen:
            raise BundleError("asset '%s' appears twice" % name)
        seen.add(name)
        check_asset(name, blob)
        body.append(('assets/' + name, blob))
    return body


def _section_body(sections, declared):
    body = []
    for name, section in sorted(sections.items()):
        if '/' in name or not is_safe_name(name) or name in BUILT_IN or name in KNOWN_SECTIONS:
            raise BundleError("bad section '%s'" % name)
        entries = section['entries']
        if sum(len(v) for v in entries.values()) > SECTION_CAPS.get(name, MAX_PACKAGE):
            raise BundleError("section '%s' too large" % name)
        block = {'version': section['version']}
        if section.get('required'):
            block['required'] = True
        declared[name] = block
        for path, blob in sorted(entries.items()):
            if not path.startswith(name + '/') or not is_safe_name(path):
                raise BundleError("section '%s': entry '%s' is outside %s/" % (name, path, name))
            body.append((path, blob))
    return body


def _layout_doc(layout):
    if len(layout) > MAX_LAYOUT:
        raise BundleError('layout is %d bytes' % len(layout))
    try:
        doc = strict_loads(layout)
    except (ValueError, RecursionError):
        doc = None
    if not isinstance(doc, dict):
        raise BundleError('layout is not a JSON object')
    return doc


def write_bundle(layout, *, bundle=None, app=None, keyart=(), info=None, info_generated=None, preview=None,
                 data=None, assets=(), history=(), sections=None, extra=None):
    """`keyart`: [(record dict, bytes)]; `assets`: [(name, bytes)]; `history`: [(path, bytes)];
    `sections`: {name: {'version', 'required'?, 'entries'}}; `data`: the bytes of data/collections.json.
    Layout bytes are written as given (they are what the index signs). Same input -> same bytes."""
    doc = _layout_doc(layout)
    for key in (extra or {}):
        if key in OWNED_KEYS:
            raise BundleError("extra block '%s' is written by the writer" % key)
    declared = {}
    body = _keyart_body(keyart, declared) if keyart else []
    body.append(('layout.json', layout))
    if info is not None:
        body.append(('info.json', _json(info)))
    if info_generated is not None:
        body.append(('info.generated.json', _json(info_generated)))
    if preview is not None:
        if preview[:8] != PNG_MAGIC:
            raise BundleError('preview.png is not a PNG')
        body.append(('preview.png', preview))
    if data is not None:
        check_data(data)
        body.append(('data/collections.json', data))
    for path, blob in history:
        if not path.startswith('history/') or not is_safe_name(path):
            raise BundleError("history entry '%s' is outside history/" % path)
        body.append((path, blob))
    body += _asset_body(assets)
    body += _section_body(sections or {}, declared)
    _check_json_entries(dict(body))
    manifest = dict(extra or {})
    manifest.update({'format': 'carter-package', 'formatVersion': 1, 'minReader': 1,
                     'entries': {p: sha256(d) for p, d in body}, 'sections': declared})
    for key, field in (('id', 'layoutId'), ('name', 'layoutName')):
        if isinstance(doc.get(key), str):
            manifest[field] = doc[key]
    if bundle is not None:
        manifest['bundle'] = dict(bundle)
        manifest['bundle']['size'] = {'entries': len(body), 'bytes': sum(len(d) for _, d in body)}
    if app is not None:
        manifest['app'] = app
    if keyart:
        manifest['keyart'] = [r for r, _ in keyart]
    if not _manifest_ok(manifest):
        raise BundleError('the manifest would be unreadable by the app: check the bundle fields and key art records '
                          '(path, device, scheme, renderVersion are text; canvas and pixels are whole numbers)')
    out = write_zip([('mimetype', MIMETYPE), ('carter.json', _json(manifest))] + body)
    if len(out) > MAX_PACKAGE:
        raise BundleError('bundle is %d bytes' % len(out))
    return out


# -- the bundle: read -----------------------------------------------------------------------------------------------

def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_str_list(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _is_str_map(v):
    return isinstance(v, dict) and all(isinstance(k, str) and isinstance(x, str) for k, x in v.items())


def _fields_ok(d, kinds):
    """`d` is a dict whose present fields have these kinds: str, int, bool, strs (list), strmap, int_list."""
    if not isinstance(d, dict):
        return False
    tests = {'str': lambda v: isinstance(v, str), 'int': _is_int, 'bool': lambda v: isinstance(v, bool),
             'strs': _is_str_list, 'strmap': _is_str_map,
             'ints': lambda v: isinstance(v, list) and all(_is_int(x) for x in v)}
    return all(k not in d or tests[kind](d[k]) for k, kind in kinds.items())


def _bundle_block_ok(b):
    kinds = {'id': 'str', 'title': 'str', 'subtitle': 'str', 'licence': 'str', 'created': 'str', 'updated': 'str',
             'revision': 'int', 'provenance': 'strmap'}
    if not _fields_ok(b, kinds):
        return False
    if 'author' in b and not _fields_ok(b['author'], {'name': 'str', 'keyId': 'str'}):
        return False
    if 'requires' in b and not _fields_ok(b['requires'], {'controls': 'strs', 'features': 'strs', 'pro': 'bool'}):
        return False
    return 'size' not in b or _fields_ok(b['size'], {'entries': 'int', 'bytes': 'int'})


def _manifest_ok(m):
    if not isinstance(m.get('format'), str) or not _fields_ok(m, {'formatVersion': 'int', 'minReader': 'int',
                                                                     'layoutId': 'str', 'layoutName': 'str'}):
        return False
    if 'entries' in m and not _is_str_map(m['entries']):
        return False
    if 'sections' in m:
        sec = m['sections']
        if not isinstance(sec, dict) or not all(isinstance(v, dict) and _is_int(v.get('version'))
                                                and ('required' not in v or isinstance(v['required'], bool))
                                                for v in sec.values()):
            return False
    if 'keyart' in m:
        ka = m['keyart']
        kinds = {'path': 'str', 'device': 'str', 'scheme': 'str', 'renderVersion': 'str', 'canvas': 'ints',
                 'pixels': 'ints', 'appCommit': 'str', 'layoutSha256': 'str'}
        if not isinstance(ka, list) or not all(_fields_ok(r, kinds) and all(
                k in r for k in ('path', 'device', 'scheme', 'renderVersion')) for r in ka):
            return False
    if 'bundle' in m and not _bundle_block_ok(m['bundle']):
        return False
    return 'app' not in m or _fields_ok(m['app'], {'designedFor': 'str', 'minimum': 'str', 'commit': 'str'})


def _manifest(entries, by):
    if not entries or entries[0] != ('mimetype', MIMETYPE):
        raise BundleError('the first entry is not the .carter mimetype')
    if 'carter.json' not in by:
        raise BundleError("the package lacks 'carter.json'")
    try:
        manifest = strict_loads(by['carter.json'])
    except (ValueError, RecursionError):
        raise BundleError('unreadable manifest')
    if not isinstance(manifest, dict) or manifest.get('format') != 'carter-package' or not _manifest_ok(manifest):
        raise BundleError('unreadable manifest')
    if manifest.get('minReader', 1) > 1:
        raise BundleError('made by a newer app')
    return manifest


def _check_json_entries(by):
    """info*.json are objects, history/index.json lists its files (as LayoutPackage.read)."""
    for name in ('info.json', 'info.generated.json'):
        if name in by:
            try:
                ok = isinstance(strict_loads(by[name]), dict)
            except (ValueError, RecursionError):
                ok = False
            if not ok:
                raise BundleError("'%s' is not a JSON object" % name)
    if 'history/index.json' in by:
        try:
            index = strict_loads(by['history/index.json'])
        except (ValueError, RecursionError):
            index = None
        if not isinstance(index, list) or not all(
                isinstance(r, dict) and isinstance(r.get('file'), str) and 'version' in r
                and 'history/' + r['file'] in by for r in index):
            raise BundleError("'history/index.json' is not a list of history entries that exist")


def _check_names(entries):
    """Swift compares strings canonically: two names equal after NFC are one entry."""
    try:
        import unicodedata
    except ImportError:
        return
    seen = set()
    for path, _ in entries:
        norm = unicodedata.normalize('NFC', path)
        if norm in seen:
            raise BundleError("entry '%s' appears twice" % path)
        seen.add(norm)


def _check_integrity(entries, by, listed):
    for path, blob in entries:
        if path not in ('mimetype', 'carter.json') and listed.get(path) != sha256(blob):
            raise BundleError("'%s' does not match the package manifest" % path)
    for path in sorted(listed):
        if path not in by:
            raise BundleError("the package lacks '%s'" % path)


def _check_sections(entries, sections, known=()):
    for path, _ in entries:
        top = path.split('/', 1)[0]
        if top in BUILT_IN or path in BUILT_IN:
            continue
        if '/' not in path or top not in sections:
            raise BundleError("entry '%s' belongs to no declared section" % path)
    for name, s in sections.items():
        if s.get('required') and name not in KNOWN_SECTIONS and name not in known:
            raise BundleError("needs a newer app for its '%s' section" % name)
        cap = SECTION_CAPS.get(name)
        if cap and sum(len(b) for p, b in entries if p.startswith(name + '/')) > cap:
            raise BundleError("section '%s' too large" % name)


def _read_keyart(manifest, entries):
    records = manifest.get('keyart') or []
    files = {p: b for p, b in entries if p.startswith('keyart/')}
    if len(records) > KEYART_MAX_STILLS or len(set(r.get('path') for r in records)) != len(records):
        raise BundleError('bad key art records')
    keyart = []
    for r in records:
        if r.get('path') not in files:
            raise BundleError("no still at '%s'" % r.get('path'))
        check_still(r['path'], files[r['path']])
        keyart.append((r, files[r['path']]))
    orphans = sorted(set(files) - set(r['path'] for r in records))
    if orphans:
        raise BundleError("'%s' has no record" % orphans[0])
    return keyart


def read_bundle(data, known=()):
    """The app's reader rules. -> dict(manifest, layout, keyart, entries, assets, data, history, sections, comment).
    `known`: more section names this reader understands, so a `required` one of them does not refuse the file
    (carterkit's own tools pass the project sections; the default is the phone's rule)."""
    if len(data) > MAX_PACKAGE:
        raise BundleError('bundle is %d bytes' % len(data))
    entries, comment = read_zip(data)
    _check_names(entries)
    by = dict(entries)
    manifest = _manifest(entries, by)
    _check_integrity(entries, by, manifest.get('entries') or {})
    layout = by.get('layout.json')
    if layout is None:
        raise BundleError("the package lacks 'layout.json'")
    _layout_doc(layout)
    _check_json_entries(by)
    sections = manifest.get('sections') or {}
    _check_sections(entries, sections, known)
    keyart = _read_keyart(manifest, entries)
    assets = []
    for path, blob in entries:
        if path.startswith('assets/'):
            check_asset(path[len('assets/'):], blob)
            assets.append((path[len('assets/'):], blob))
    if 'data/collections.json' in by:
        check_data(by['data/collections.json'])
    if 'preview.png' in by and by['preview.png'][:8] != PNG_MAGIC:
        raise BundleError('preview.png is not a PNG')
    secs = {}
    for name, s in sections.items():
        if name != 'keyart':
            secs[name] = {'version': s.get('version'), 'required': bool(s.get('required')),
                          'entries': {p: b for p, b in entries if p.startswith(name + '/')}}
    return dict(manifest=manifest, layout=layout, keyart=keyart, entries=by, assets=assets,
                data=by.get('data/collections.json'), history=[(p, b) for p, b in entries if p.startswith('history/')],
                sections=secs, comment=comment)


def summary(data, known=()):
    """The facts `carterkit inspect` prints about a bundle."""
    b = read_bundle(data, known)
    m = b['manifest']
    info = m.get('bundle') or {}
    secs = {}
    for name, s in b['sections'].items():
        secs[name] = {'version': s['version'], 'required': s['required'], 'files': len(s['entries']),
                      'bytes': sum(len(v) for v in s['entries'].values())}
    return {'id': info.get('id'), 'revision': info.get('revision'), 'title': info.get('title'),
            'version': info.get('version'), 'layoutId': m.get('layoutId'), 'layoutName': m.get('layoutName'),
            'entries': len(b['entries']), 'bytes': len(data), 'minReader': m.get('minReader', 1),
            'app': m.get('app'), 'sections': secs, 'assets': len(b['assets']), 'data': b['data'] is not None,
            'keyart': len(b['keyart']),
            'seal': 'sealed' if b['comment'].startswith(SEAL_PREFIX) else 'unsealed',
            'provenance': info.get('provenance') or {}}


# -- the seal (LayoutSeal) ------------------------------------------------------------------------------------------

def key_id(raw_public):
    """The website build's key id: the first 16 hex digits of sha256 of the raw public key."""
    return sha256(raw_public)[:16]


def raw_public(private_key):
    from cryptography.hazmat.primitives import serialization
    return private_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _opened(package):
    """A package to rewrite: its entries and its manifest (read with the reader's rules)."""
    entries, _ = read_zip(package)
    return entries, _manifest(entries, dict(entries))


def _rewritten(entries, manifest, layout=None):
    """The package again with this manifest (and, when given, these layout.json bytes): every other entry as it
    was and in place, written as `write_bundle` writes, no seal (the manifest it signed is gone). The result must
    pass the reader."""
    if not _manifest_ok(manifest):
        raise BundleError('the manifest would be unreadable by the app')
    swap = {'carter.json': _json(manifest)}
    if layout is not None:
        swap['layout.json'] = layout
    out = write_zip([(p, swap.get(p, d)) for p, d in entries])
    read_bundle(out, known=tuple(manifest.get('sections') or ()))
    return out


def with_provenance(package, claims):
    """`package` with `claims` (text -> text) merged into its manifest's `bundle.provenance`: who made it, with
    what, from what. Only carter.json changes (the entries and their sha256 stay), written as `write_bundle`
    writes it; a seal is dropped, because the manifest it signed is gone. Same input -> same bytes."""
    if not _is_str_map(claims):
        raise BundleError('provenance claims are text -> text')
    entries, manifest = _opened(package)
    block = manifest.get('bundle')
    if not isinstance(block, dict):
        raise BundleError("the package has no 'bundle' block to carry provenance")
    merged = dict(block.get('provenance') or {})
    merged.update(claims)
    block['provenance'] = dict(sorted(merged.items()))
    return _rewritten(entries, manifest)


def with_author(package, author):
    """`package` with its manifest's `bundle.author` set to `author` ({"name": text, "keyId": text}) or removed
    (None). Only carter.json changes; a seal is dropped (the caller seals again). Same input -> same bytes."""
    if author is not None and not (isinstance(author, dict) and set(author) == {'name', 'keyId'}
                                   and all(isinstance(v, str) for v in author.values())):
        raise BundleError('author is {name, keyId}, each text')
    entries, manifest = _opened(package)
    block = manifest.get('bundle')
    if not isinstance(block, dict):
        raise BundleError("the package has no 'bundle' block to carry an author")
    block.pop('author', None)
    if author is not None:
        block['author'] = {'name': author['name'], 'keyId': author['keyId']}
    return _rewritten(entries, manifest)


def with_layout(package, layout):
    """`package` with its layout.json replaced by `layout` (a dict: say, the built layout with a person's edits
    on top). The manifest follows: the entry's sha256, layoutId, layoutName, the size and the control types it
    requires. Every other entry stays as built (script/ and source/ keep the hash of what the file itself
    builds). A seal is dropped. Same input -> same bytes."""
    if not isinstance(layout, dict):
        raise BundleError('layout is not a JSON object')
    blob = _json(layout)                                   # as a build writes layout.json
    _layout_doc(blob)
    entries, manifest = _opened(package)
    if 'layout.json' not in (manifest.get('entries') or {}):
        raise BundleError("the package lacks 'layout.json'")
    manifest['entries']['layout.json'] = sha256(blob)
    for key, field in (('id', 'layoutId'), ('name', 'layoutName')):
        if isinstance(layout.get(key), str):
            manifest[field] = layout[key]
        else:
            manifest.pop(field, None)
    block = manifest.get('bundle')
    if isinstance(block, dict):
        body = [blob if p == 'layout.json' else d for p, d in entries if p not in ('mimetype', 'carter.json')]
        block['size'] = {'entries': len(body), 'bytes': sum(len(d) for d in body)}
        if isinstance(block.get('requires'), dict) and 'controls' in block['requires']:
            from .project import control_types
            block['requires']['controls'] = control_types(layout)
    return _rewritten(entries, manifest, blob)


def author_block(package, private_key):
    """The author's own signature for a seal: `{"keyId", "key": base64 of the raw public key, "manifest": base64
    of the Ed25519 signature over the exact bytes of carter.json}`. Sign after `with_provenance`, and name the
    key there (`{"author": keyId}`), so the publisher's seal vouches for the claim."""
    by = dict(read_zip(package)[0])
    if 'carter.json' not in by:
        raise BundleError("the package lacks 'carter.json'")
    raw = raw_public(private_key)
    return {'keyId': key_id(raw), 'key': base64.b64encode(raw).decode(),
            'manifest': base64.b64encode(private_key.sign(by['carter.json'])).decode()}


def _author_ok(a):
    return (isinstance(a, dict) and set(a) == {'keyId', 'key', 'manifest'}
            and all(isinstance(v, str) for v in a.values()))


def seal(package, private_key, author=None):
    """`package` with a seal by `private_key` (an Ed25519PrivateKey) in its end comment. `author`: an
    `author_block` to carry in the seal record (the app's reader ignores members it does not know)."""
    entries, _ = read_zip(package)
    by = dict(entries)
    record = {'alg': 'ed25519', 'keyId': key_id(raw_public(private_key)),
              'layout': base64.b64encode(private_key.sign(by['layout.json'])).decode(),
              'manifest': base64.b64encode(private_key.sign(by['carter.json'])).decode()}
    if author is not None:
        if not _author_ok(author):
            raise BundleError('author is {"keyId", "key", "manifest"}, each text (see author_block)')
        record['author'] = {k: author[k] for k in ('keyId', 'key', 'manifest')}
    comment = SEAL_PREFIX + json.dumps(record, separators=(',', ':')).encode()
    if len(comment) > MAX_SEAL:
        raise BundleError('the seal would be %d bytes' % len(comment))
    return replace_comment(package, comment)


def verify_seal(data, trusted_raw_keys):
    """-> ('unsigned'|'signed'|'unknown'|'broken', detail). Never a reason to refuse: anything but 'signed' opens
    unsigned on the phone."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        entries, comment = read_zip(data)
    except BundleError:
        return 'unsigned', ''
    if not comment.startswith(SEAL_PREFIX):
        return 'unsigned', ''
    if len(comment) > MAX_SEAL:
        return 'broken', 'the seal is %d bytes' % len(comment)
    try:
        record = json.loads(comment[len(SEAL_PREFIX):])
        if not isinstance(record, dict) or record.get('alg') != 'ed25519':
            raise ValueError('not an ed25519 seal')
    except ValueError:
        return 'broken', 'unreadable seal'
    raw = None
    for k in trusted_raw_keys:
        if key_id(k) == record.get('keyId'):
            raw = k
            break
    if raw is None:
        return 'unknown', str(record.get('keyId'))
    by, key = dict(entries), Ed25519PublicKey.from_public_bytes(raw)
    try:
        key.verify(base64.b64decode(record['manifest']), by['carter.json'])
    except (InvalidSignature, KeyError, ValueError):
        return 'broken', 'the manifest changed after it was signed'
    try:
        key.verify(base64.b64decode(record['layout']), by['layout.json'])
    except (InvalidSignature, KeyError, ValueError):
        return 'broken', 'the layout changed after it was signed'
    return 'signed', record['keyId']


def seal_info(data, trusted_raw_keys):
    """What a package says of where it comes from, and what of that is proven. -> `{"state": 'unsigned' |
    'signed' | 'unknown' | 'broken', "detail": text, "keyId": the sealing key's id or None, "provenance": the
    manifest's claims ({} if none), "author": None | {"keyId": text, "valid": bool, "claimed": bool}}`.

    `state` and `detail` are `verify_seal`'s. `author.valid`: the author's signature in the seal holds over
    carter.json with the key beside it, and that key has the id it states. `author.claimed`: the manifest's
    provenance names that id as `author`. The publisher's signature covers the manifest, so when the state is
    'signed', a valid and claimed author is one the publisher vouches for; in any other state it is only a claim."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    state, detail = verify_seal(data, trusted_raw_keys)
    out = {'state': state, 'detail': detail, 'keyId': None, 'provenance': {}, 'author': None}
    try:
        entries, comment = read_zip(data)
    except BundleError:
        return out
    by = dict(entries)
    try:
        claims = (strict_loads(by['carter.json']).get('bundle') or {}).get('provenance')
    except (KeyError, ValueError, AttributeError, RecursionError):
        claims = None
    if _is_str_map(claims):
        out['provenance'] = dict(claims)
    if not comment.startswith(SEAL_PREFIX) or len(comment) > MAX_SEAL:
        return out
    try:
        record = json.loads(comment[len(SEAL_PREFIX):])
    except ValueError:
        return out
    if not isinstance(record, dict) or record.get('alg') != 'ed25519':
        return out
    if isinstance(record.get('keyId'), str):
        out['keyId'] = record['keyId']
    author = record.get('author')
    if author is None:
        return out
    stated = author.get('keyId') if isinstance(author, dict) else None
    stated = stated if isinstance(stated, str) else ''
    valid = False
    if _author_ok(author):
        try:
            raw = base64.b64decode(author['key'], validate=True)
            if key_id(raw) == stated:
                Ed25519PublicKey.from_public_bytes(raw).verify(base64.b64decode(author['manifest'], validate=True),
                                                               by['carter.json'])
                valid = True
        except (InvalidSignature, KeyError, ValueError):
            valid = False
    out['author'] = {'keyId': stated, 'valid': valid, 'claimed': bool(stated) and out['provenance'].get('author') == stated}
    return out
