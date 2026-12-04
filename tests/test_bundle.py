"""carterkit.bundle keeps the app's rules (CAR-TER Packages/CARTERLayoutFile, BundleV1Tests/SealTests)."""
import base64
import binascii
import json
import os
import random
import struct

import pytest

from carterkit import bundle as cb

HERE = os.path.dirname(__file__)
FIXTURES = os.path.join(HERE, 'fixtures', 'bundles')
LAYOUT = b'{"name":"Boiler Room","version":3,"id":"boiler-room","tabs":[]}'
JPEG = b'\xff\xd8\xff\xe0' + bytes([7]) * 64
PNG = b'\x89PNG\r\n\x1a\n' + bytes(8) + struct.pack('>II', 4, 4) + bytes(8)
DATA = json.dumps({'version': 1, 'collections': [
    {'namespace': 'n', 'collection': 'c', 'declaration': {'fields': {'a': 'text'}},
     'rows': [{'id': '1', 'createdAt': 'x', 'updatedAt': 'x', 'fields': {'a': 'hi'}}]}]}).encode()


def record(scheme, path=None):
    return {'path': path or 'keyart/phone-%s.jpg' % scheme, 'device': 'phone', 'scheme': scheme,
            'canvas': [393, 852], 'pixels': [786, 1704], 'renderVersion': 'showcase-6', 'appCommit': '04d54b86e',
            'layoutSha256': cb.sha256(LAYOUT)}


def bundle(**kw):
    args = dict(bundle={'id': 'net.carterbeaudoin.templates.boiler-room', 'revision': 3, 'title': 'Boiler Room'},
                app={'designedFor': '2.0.2', 'minimum': '2.0.1', 'commit': '04d54b86e'},
                keyart=[(record('dark'), JPEG), (record('light'), JPEG)])
    args.update(kw)
    return cb.write_bundle(LAYOUT, **args)


def png(w, h):
    return b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + struct.pack('>II', w, h) + bytes(20)


def gif(w, h):
    return b'GIF89a' + struct.pack('<HH', w, h) + bytes(10)


def rebuilt(z, change, keep_hashes=False):
    """Re-write bundle `z` after `change(entries_as_lists, manifest)`, with matching digests."""
    entries, comment = cb.read_zip(z)
    es = [list(e) for e in entries]
    m = json.loads(dict(entries)['carter.json'])
    change(es, m)
    if not keep_hashes:
        m['entries'] = {p: cb.sha256(d) for p, d in es if p not in ('mimetype', 'carter.json')}
    es[1][1] = json.dumps(m).encode()
    return cb.write_zip([tuple(e) for e in es], comment)


# -- crc32 -----------------------------------------------------------------------------------------------------------

def test_crc32_known_values_and_pure_matches_binascii():
    assert cb.crc32(b'') == 0 and cb.crc32(b'123456789') == 0xCBF43926
    assert cb._crc32_pure(b'') == 0 and cb._crc32_pure(b'123456789') == 0xCBF43926
    rnd = random.Random(7)
    for n in (1, 5, 300, 4096):
        blob = bytes(rnd.randrange(256) for _ in range(n))
        assert cb._crc32_pure(blob) == binascii.crc32(blob) & 0xFFFFFFFF == cb.crc32(blob)


# -- container -------------------------------------------------------------------------------------------------------

def test_zip_round_trip_is_deterministic_and_keeps_order():
    entries = [('mimetype', cb.MIMETYPE), ('b', b'2'), ('a/c', b'3')]
    z = cb.write_zip(entries, b'note')
    assert z == cb.write_zip(entries, b'note')
    assert cb.read_zip(z) == (entries, b'note')
    assert z[30:38] == b'mimetype' and z[38:38 + len(cb.MIMETYPE)] == cb.MIMETYPE


@pytest.mark.parametrize('name', ['/abs', '../up', 'a/../b', 'a//b', 'a\\b', '', './a'])
def test_unsafe_names_are_refused(name):
    with pytest.raises(cb.BundleError):
        cb.write_zip([(name, b'x')])


def test_trailing_bytes_and_compressed_entries_are_refused():
    z = cb.write_zip([('a', b'hello')])
    with pytest.raises(cb.BundleError):
        cb.read_zip(z + b'junk')
    central = z.index(b'PK\x01\x02')
    bad = z[:central + 10] + struct.pack('<H', 8) + z[central + 12:]
    with pytest.raises(cb.BundleError):
        cb.read_zip(bad)


def test_a_fake_end_record_in_the_comment_does_not_hide_the_directory():
    fake = b'PK\x05\x06' + bytes(16) + b'\x00\x00'
    z = cb.write_zip([('mimetype', cb.MIMETYPE)], b'x' + fake)
    entries, comment = cb.read_zip(z)
    assert entries[0][0] == 'mimetype' and comment == b'x' + fake


def test_overlapping_entries_are_refused():
    z = bytearray(cb.write_zip([('a', b'1'), ('b', b'2')]))
    central = z.index(b'PK\x01\x02')
    second = z.index(b'PK\x01\x02', central + 4)
    struct.pack_into('<I', z, second + 42, 0)
    with pytest.raises(cb.BundleError):
        cb.read_zip(bytes(z))


def test_truncated_archive_and_flipped_byte_are_refused():
    z = bundle()
    with pytest.raises(cb.BundleError):
        cb.read_bundle(z[:len(z) // 2])
    flipped = bytearray(z)
    flipped[z.index(b'Boiler Room') + 2] ^= 1
    with pytest.raises(cb.BundleError):
        cb.read_bundle(bytes(flipped))


# -- bundle ----------------------------------------------------------------------------------------------------------

def test_bundle_round_trip_with_key_art_first():
    z = bundle()
    entries, _ = cb.read_zip(z)
    assert [p for p, _ in entries] == ['mimetype', 'carter.json', 'keyart/phone-dark.jpg', 'keyart/phone-light.jpg',
                                       'layout.json']
    b = cb.read_bundle(z)
    m = b['manifest']
    assert b['layout'] == LAYOUT and [r['scheme'] for r, _ in b['keyart']] == ['dark', 'light']
    assert m['minReader'] == 1 and m['sections'] == {'keyart': {'version': 1}}
    assert m['layoutId'] == 'boiler-room'
    assert m['bundle']['size'] == {'entries': 3, 'bytes': len(LAYOUT) + 2 * len(JPEG)}
    assert set(m['entries']) == {'keyart/phone-dark.jpg', 'keyart/phone-light.jpg', 'layout.json'}


def full(**kw):
    args = dict(info={'title': 'T'}, info_generated={'g': 1}, preview=png(2, 2), data=DATA,
                assets=[('b.png', png(8, 8)), ('a.png', png(4, 4))], history=[('history/index.json', b'[]')],
                sections={'demo': {'version': 1, 'required': False, 'entries': {'demo/z.json': b'{}', 'demo/a.json': b'{}'}}},
                extra={'project': {'name': 'p'}})
    args.update(kw)
    return bundle(**args)


def test_full_round_trip_and_entry_order():
    z = full()
    entries, _ = cb.read_zip(z)
    assert [p for p, _ in entries] == [
        'mimetype', 'carter.json', 'keyart/phone-dark.jpg', 'keyart/phone-light.jpg', 'layout.json', 'info.json',
        'info.generated.json', 'preview.png', 'data/collections.json', 'history/index.json', 'assets/a.png',
        'assets/b.png', 'demo/a.json', 'demo/z.json']
    b = cb.read_bundle(z)
    assert b['data'] == DATA and [n for n, _ in b['assets']] == ['a.png', 'b.png']
    assert b['history'] == [('history/index.json', b'[]')]
    assert b['sections'] == {'demo': {'version': 1, 'required': False,
                                      'entries': {'demo/a.json': b'{}', 'demo/z.json': b'{}'}}}
    assert b['manifest']['project'] == {'name': 'p'} and b['manifest']['sections']['demo'] == {'version': 1}
    assert list(b['entries']) == [p for p, _ in entries]


def test_required_section_is_declared_only_when_true():
    z = bundle(sections={'demo': {'version': 2, 'required': True, 'entries': {}}})
    assert cb.read_zip(z)[0][1][1].count(b'"required": true') == 1
    with pytest.raises(cb.BundleError):
        cb.read_bundle(z)   # demo is not a section this reader knows how to require
    assert b'required' not in cb.read_zip(full())[0][1][1]


def test_writing_is_deterministic_whatever_the_asset_order():
    a = full(assets=[('b.png', png(8, 8)), ('a.png', png(4, 4))])
    assert a == full(assets=[('a.png', png(4, 4)), ('b.png', png(8, 8))]) == full()


def test_given_bundle_size_is_replaced():
    z = bundle(bundle={'id': 'x', 'size': {'entries': 99, 'bytes': 99}})
    assert cb.read_bundle(z)['manifest']['bundle']['size']['entries'] == 3


@pytest.mark.parametrize('still,path', [(JPEG + bytes(cb.KEYART_MAX_BYTES), None), (b'<svg/>', None),
                                        (JPEG, 'keyart/a/b.jpg'), (JPEG, 'assets/x.jpg')])
def test_key_art_caps_on_write(still, path):
    with pytest.raises(cb.BundleError):
        bundle(keyart=[(record('dark', path), still)])


def test_too_many_stills_are_refused():
    with pytest.raises(cb.BundleError):
        bundle(keyart=[(record('s', 'keyart/%d.jpg' % i), JPEG) for i in range(9)])


def test_hostile_key_art_is_refused_on_read():
    for change in (lambda es, m: es.insert(2, ['keyart/extra.jpg', JPEG]),
                   lambda es, m: es[2].__setitem__(1, b'#!/bin/sh'),
                   lambda es, m: m['keyart'][0].__setitem__('path', 'layout.json')):
        with pytest.raises(cb.BundleError):
            cb.read_bundle(rebuilt(bundle(), change))


def test_an_unknown_required_section_and_an_undeclared_entry_are_refused():
    def future(es, m):
        m['sections']['future'] = {'version': 1, 'required': True}
    with pytest.raises(cb.BundleError, match='newer app'):
        cb.read_bundle(rebuilt(bundle(), future))
    with pytest.raises(cb.BundleError, match='no declared section'):
        cb.read_bundle(rebuilt(bundle(), lambda es, m: es.append(['stray/file', b'1'])))
    with pytest.raises(cb.BundleError):
        cb.read_bundle(rebuilt(bundle(), lambda es, m: es.append(['loose', b'1'])))


# -- limits on write -------------------------------------------------------------------------------------------------

def test_too_many_entries_are_refused():
    sec = {'big': {'version': 1, 'entries': {'big/%d' % i: b'' for i in range(4095)}}}
    with pytest.raises(cb.BundleError, match='entries'):
        cb.write_bundle(LAYOUT, sections=sec)


def test_layout_limits():
    with pytest.raises(cb.BundleError):
        cb.write_bundle(b'{"a":"' + bytes(cb.MAX_LAYOUT) + b'"}')
    for bad in (b'[1]', b'not json', b'"s"'):
        with pytest.raises(cb.BundleError):
            cb.write_bundle(bad)


def test_archive_over_max_package_is_refused(monkeypatch):
    monkeypatch.setattr(cb, 'MAX_PACKAGE', 200)
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT)
    z = cb.write_zip([('mimetype', cb.MIMETYPE)] * 1 + [('x', bytes(300))])
    with pytest.raises(cb.BundleError):
        cb.read_bundle(z)


def test_demo_section_over_one_megabyte_is_refused():
    sec = {'demo': {'version': 1, 'entries': {'demo/a': bytes(cb.SECTION_CAPS['demo'] + 1)}}}
    with pytest.raises(cb.BundleError, match='too large'):
        cb.write_bundle(LAYOUT, sections=sec)
    with pytest.raises(cb.BundleError):
        cb.read_bundle(rebuilt(cb.write_bundle(LAYOUT, sections={'demo': {'version': 1, 'entries': {'demo/a': b'1'}}}),
                               lambda es, m: es[-1].__setitem__(1, bytes(cb.SECTION_CAPS['demo'] + 1))))


@pytest.mark.parametrize('name', ['mimetype', 'assets', 'keyart', 'a/b', '', '..'])
def test_bad_section_names_are_refused(name):
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, sections={name: {'version': 1, 'entries': {}}})


def test_section_entry_outside_its_folder_is_refused():
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, sections={'demo': {'version': 1, 'entries': {'other/a': b'1'}}})


@pytest.mark.parametrize('key', ['bundle', 'format', 'entries', 'sections', 'keyart', 'app', 'minReader'])
def test_extra_may_not_collide_with_writer_blocks(key):
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, extra={key: {}})


def test_history_must_live_under_history():
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, history=[('elsewhere/x', b'1')])


def test_preview_must_be_a_png():
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, preview=b'GIF89a')


# -- assets ----------------------------------------------------------------------------------------------------------

def test_asset_name_and_type_rules():
    assert cb.check_asset('a' * 124 + '.png', png(1, 1)) == 'image'
    with pytest.raises(cb.BundleError, match='asset'):
        cb.check_asset('a' * 125 + '.png', png(1, 1))        # 129 bytes
    for name in ('x.exe', 'noext', '../x.png', 'x.png/'):
        with pytest.raises(cb.BundleError):
            cb.check_asset(name, png(1, 1))
    assert cb.check_asset('X.PNG', png(1, 1)) == 'image'


@pytest.mark.parametrize('name,data,kind', [
    ('a.jpg', JPEG, 'image'), ('a.gif', gif(1, 1), 'image'), ('a.webp', b'RIFF\0\0\0\0WEBP' + bytes(20), 'image'),
    ('a.heic', bytes(4) + b'ftypheic' + bytes(8), 'image'), ('a.usdz', b'PK\x03\x04', 'model'),
    ('a.glb', b'glTF', 'model'), ('a.m4a', bytes(4) + b'ftypM4A ', 'sound'), ('a.mp3', b'ID3\x04', 'sound'),
    ('b.mp3', b'\xff\xfb\x90', 'sound'), ('a.wav', b'RIFF\0\0\0\0WAVE', 'sound'), ('a.caf', b'caff', 'sound'),
    ('a.ttf', b'\x00\x01\x00\x00', 'font'), ('b.ttf', b'true', 'font'), ('a.otf', b'OTTO', 'font')])
def test_each_asset_kind_with_its_magic(name, data, kind):
    assert cb.check_asset(name, data) == kind
    with pytest.raises(cb.BundleError, match='is not a'):
        cb.check_asset(name, b'nope' * 8)


def test_magic_mismatch_names_the_asset():
    with pytest.raises(cb.BundleError, match="asset 'x.png' is not a png file"):
        cb.check_asset('x.png', JPEG)


@pytest.mark.parametrize('data', [png(8193, 10), png(10, 8193), gif(9000, 1)])
def test_image_over_8192_pixels_is_refused(data):
    name = 'x.png' if data[:3] == b'\x89PN' else 'x.gif'
    with pytest.raises(cb.BundleError, match='8192'):
        cb.check_asset(name, data)
    assert cb.check_asset(name, png(8192, 8192) if name == 'x.png' else gif(8192, 1)) == 'image'


def test_oversize_asset_is_refused(monkeypatch):
    monkeypatch.setattr(cb, 'ASSET_CAPS', {'image': 10, 'model': 10, 'sound': 10, 'font': 10})
    with pytest.raises(cb.BundleError, match='at most 10'):
        cb.check_asset('x.png', png(1, 1))


def test_image_size_by_format():
    assert cb.image_size(png(30, 40)) == (30, 40)
    assert cb.image_size(gif(5, 6)) == (5, 6)
    jpeg = b'\xff\xd8\xff\xe0\x00\x04ab' + b'\xff\xc0\x00\x0b\x08' + struct.pack('>HH', 77, 99) + bytes(5)
    assert cb.image_size(jpeg) == (99, 77)
    vp8x = b'RIFF\0\0\0\0WEBPVP8X' + bytes(4) + bytes(4) + (299).to_bytes(3, 'little') + (199).to_bytes(3, 'little')
    assert cb.image_size(vp8x) == (300, 200)
    vp8 = b'RIFF\0\0\0\0WEBPVP8 ' + bytes(10) + struct.pack('<HH', 123, 45) + b'\0\0'
    assert cb.image_size(vp8) == (123, 45)
    assert cb.image_size(bytes(4) + b'ftypheic' + bytes(8)) is None


@pytest.mark.parametrize('data', [b'', b'\x89PNG\r\n\x1a\n', b'GIF89a', b'\xff\xd8\xff', b'\xff\xd8\xff\xe0\x00',
                                  b'\xff\xd8\xff\xe0\xff\xff', b'RIFF\0\0\0\0WEBPVP8X', b'RIFF\0\0\0\0WEBPVP8L\0'])
def test_image_size_of_truncated_data_is_none(data):
    assert cb.image_size(data) is None


def test_bad_asset_on_write_and_inside_a_hand_made_archive():
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, assets=[('a.png', png(1, 1)), ('a.png', png(1, 1))])
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, assets=[('a.txt', b'x')])
    m = {'format': 'carter-package', 'formatVersion': 1, 'minReader': 1, 'sections': {},
         'entries': {'layout.json': cb.sha256(LAYOUT), 'assets/bad.png': cb.sha256(b'not a png')}}
    z = cb.write_zip([('mimetype', cb.MIMETYPE), ('carter.json', json.dumps(m).encode()), ('layout.json', LAYOUT),
                      ('assets/bad.png', b'not a png')])
    with pytest.raises(cb.BundleError, match='bad.png'):
        cb.read_bundle(z)


# -- data ------------------------------------------------------------------------------------------------------------

def coll(ns='n', name='c', fields=None, rows=None):
    return {'namespace': ns, 'collection': name, 'declaration': {'fields': fields or {}}, 'rows': rows or []}


def doc(*collections, **kw):
    d = {'version': 1, 'collections': list(collections)}
    d.update(kw)
    return json.dumps(d).encode()


def test_data_rules():
    cb.check_data(DATA)
    cb.check_data(b'{"collections": []}')
    for bad in (b'not json', b'[]', b'{"version": 1}', b'{"version": 2, "collections": []}'):
        with pytest.raises(cb.BundleError):
            cb.check_data(bad)


def test_data_over_max_is_refused(monkeypatch):
    monkeypatch.setattr(cb, 'MAX_DATA', 10)
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, data=DATA)


def test_too_many_collections_in_a_namespace():
    cb.check_data(doc(*[coll(name='c%d' % i) for i in range(32)]))
    cb.check_data(doc(*[coll(ns='n%d' % i) for i in range(40)]))
    with pytest.raises(cb.BundleError, match="namespace 'n' has 33 collections \\(at most 32\\)"):
        cb.check_data(doc(*[coll(name='c%d' % i) for i in range(33)]))


def test_too_many_fields_and_bad_rows():
    cb.check_data(doc(coll(fields={'f%d' % i: 'text' for i in range(64)})))
    with pytest.raises(cb.BundleError, match='65 fields'):
        cb.check_data(doc(coll(fields={'f%d' % i: 'text' for i in range(65)})))
    with pytest.raises(cb.BundleError):
        cb.check_data(doc(coll(rows=[{'createdAt': 'x', 'updatedAt': 'x', 'fields': {}}])))
    with pytest.raises(cb.BundleError):
        cb.check_data(doc({'collection': 'c', 'declaration': {'fields': {}}, 'rows': []}))


def test_data_is_written_verbatim():
    z = cb.write_bundle(LAYOUT, data=DATA)
    assert dict(cb.read_zip(z)[0])['data/collections.json'] == DATA


# -- hostile reads ---------------------------------------------------------------------------------------------------

def test_unlisted_and_missing_entries_are_refused():
    with pytest.raises(cb.BundleError, match='does not match'):
        cb.read_bundle(rebuilt(bundle(), lambda es, m: es.append(['assets/x.png', png(1, 1)]), keep_hashes=True))
    with pytest.raises(cb.BundleError, match='lacks'):
        cb.read_bundle(rebuilt(bundle(), lambda es, m: m['entries'].__setitem__('assets/x.png', 'ab') or None,
                               keep_hashes=True))


def test_unsafe_name_in_both_headers_is_refused():
    z = cb.write_zip([('mimetype', cb.MIMETYPE), ('carter.json', b'{}'), ('aa/x', b'1')])
    bad = z.replace(b'aa/x', b'../x')
    assert len(bad) == len(z)
    with pytest.raises(cb.BundleError, match='unsafe'):
        cb.read_bundle(bad)


def test_wrong_mimetype_and_mimetype_not_first():
    entries, _ = cb.read_zip(bundle())
    with pytest.raises(cb.BundleError, match='mimetype'):
        cb.read_bundle(cb.write_zip([('mimetype', b'text/plain')] + entries[1:]))
    with pytest.raises(cb.BundleError, match='mimetype'):
        cb.read_bundle(cb.write_zip([entries[1], entries[0]] + entries[2:]))


def test_future_min_reader_and_missing_layout_are_refused():
    with pytest.raises(cb.BundleError, match='newer app'):
        cb.read_bundle(rebuilt(bundle(), lambda es, m: m.__setitem__('minReader', 2)))
    with pytest.raises(cb.BundleError):
        cb.read_bundle(rebuilt(bundle(), lambda es, m: es.pop(4)))


def test_bad_data_and_preview_inside_an_archive_are_refused():
    with pytest.raises(cb.BundleError):
        cb.read_bundle(rebuilt(bundle(), lambda es, m: es.append(['data/collections.json', b'[]'])))
    with pytest.raises(cb.BundleError, match='PNG'):
        cb.read_bundle(rebuilt(bundle(), lambda es, m: es.append(['preview.png', b'xx'])))


# -- seal ------------------------------------------------------------------------------------------------------------

def test_seal_verdicts():
    pytest.importorskip('cryptography')
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key, other = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    trusted = [cb.raw_public(key)]
    sealed = cb.seal(bundle(), key)
    assert cb.read_bundle(sealed)['layout'] == LAYOUT
    assert cb.verify_seal(sealed, trusted) == ('signed', cb.key_id(trusted[0]))
    assert cb.verify_seal(bundle(), trusted)[0] == 'unsigned'
    assert cb.verify_seal(LAYOUT, trusted)[0] == 'unsigned'
    assert cb.verify_seal(cb.seal(bundle(), other), trusted) == ('unknown', cb.key_id(cb.raw_public(other)))
    assert cb.verify_seal(cb.replace_comment(sealed, b'made on my Mac'), trusted)[0] == 'unsigned'
    assert cb.verify_seal(cb.replace_comment(sealed, cb.SEAL_PREFIX + b'{not json'), trusted)[0] == 'broken'
    entries, comment = cb.read_zip(sealed)
    es = [(p, d.replace(b'Boiler Room', b'Boiler Rooom') if p == 'carter.json' else d) for p, d in entries]
    changed = cb.write_zip(es, comment)
    cb.read_bundle(changed)
    assert cb.verify_seal(changed, trusted)[0] == 'broken'


def _keys():
    pytest.importorskip('cryptography')
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()


def _record(sealed):
    comment = cb.read_zip(sealed)[1]
    return json.loads(comment[len(cb.SEAL_PREFIX):])


def _resealed(sealed, change):
    record = _record(sealed)
    change(record)
    return cb.replace_comment(sealed, cb.SEAL_PREFIX + json.dumps(record, separators=(',', ':')).encode())


def test_with_provenance():
    base = bundle()
    out = cb.with_provenance(base, {'tool': 'carter-cloud 1', 'author': 'abc', 'model': 'x'})
    assert out == cb.with_provenance(base, {'model': 'x', 'author': 'abc', 'tool': 'carter-cloud 1'})   # same bytes
    b = cb.read_bundle(out)
    assert b['manifest']['bundle']['provenance'] == {'author': 'abc', 'model': 'x', 'tool': 'carter-cloud 1'}
    assert b['layout'] == LAYOUT and b['manifest']['entries'] == cb.read_bundle(base)['manifest']['entries']
    before, after = cb.read_zip(base)[0], cb.read_zip(out)[0]
    assert [p for p, _ in before] == [p for p, _ in after] and after[0] == ('mimetype', cb.MIMETYPE)
    assert [p for (p, d), (_, e) in zip(before, after) if d != e] == ['carter.json']
    assert dict(after)['carter.json'] == cb._json(b['manifest'])                  # written as write_bundle writes
    again = cb.with_provenance(out, {'tool': 'other', 'step': '2'})               # merged, later claims win
    assert cb.read_bundle(again)['manifest']['bundle']['provenance'] == {
        'author': 'abc', 'model': 'x', 'step': '2', 'tool': 'other'}
    assert cb.summary(again)['provenance']['step'] == '2'
    for bad in ({'a': 1}, {1: 'a'}, ['a'], None, {'a': None}):
        with pytest.raises(cb.BundleError, match='text -> text'):
            cb.with_provenance(base, bad)
    with pytest.raises(cb.BundleError, match="no 'bundle' block"):
        cb.with_provenance(cb.write_bundle(LAYOUT), {'a': 'b'})
    with pytest.raises(cb.BundleError):
        cb.with_provenance(LAYOUT, {'a': 'b'})


def test_with_layout():
    from carterkit import project
    here = os.path.dirname(HERE)
    base = project.build_bytes(os.path.join(here, 'examples', 'start', 'counter_handler.py'))
    was = cb.read_bundle(base, known=project.SECTIONS)
    layout = json.loads(was['layout'])
    layout['id'], layout['name'] = 'doc-123', 'Zähler'
    layout['tabs'][0]['children'].append({'type': 'gauge', 'id': 'g', 'position': [0, 2]})
    out = cb.with_layout(base, layout)
    assert out == cb.with_layout(base, json.loads(json.dumps(layout)))                    # same bytes
    b = cb.read_bundle(out, known=project.SECTIONS)
    m = b['manifest']
    blob = (json.dumps(layout, indent=2, ensure_ascii=False) + '\n').encode()
    assert b['layout'] == blob and m['entries']['layout.json'] == cb.sha256(blob)
    assert m['layoutId'] == 'doc-123' and m['layoutName'] == 'Zähler'
    assert m['bundle']['requires']['controls'] == sorted(set(was['manifest']['bundle']['requires']['controls'])
                                                         | {'gauge'})
    body = [(p, d) for p, d in cb.read_zip(out)[0] if p not in ('mimetype', 'carter.json')]
    assert m['bundle']['size'] == {'entries': len(body), 'bytes': sum(len(d) for _, d in body)}
    assert all(m['entries'][p] == cb.sha256(d) for p, d in body)
    before, after = cb.read_zip(base)[0], cb.read_zip(out)[0]
    assert [p for p, _ in before] == [p for p, _ in after]
    assert sorted(p for (p, d), (_, e) in zip(before, after) if d != e) == ['carter.json', 'layout.json']
    assert any(p.startswith('script/') for p, _ in after)
    assert {k: v for k, v in m['entries'].items() if k != 'layout.json'} == {
        k: v for k, v in was['manifest']['entries'].items() if k != 'layout.json'}
    assert {k: v for k, v in m['bundle'].items() if k not in ('size', 'requires')} == {
        k: v for k, v in was['manifest']['bundle'].items() if k not in ('size', 'requires')}
    # source/ too (a file nothing of which needs logic keeps its Python there)
    plain = project.build_bytes(os.path.join(here, 'examples', 'start', 'counter.py'))
    src = {p: d for p, d in cb.read_zip(plain)[0] if p.startswith('source/')}
    assert src and {p: d for p, d in cb.read_zip(cb.with_layout(plain, layout))[0] if p.startswith('source/')} == src
    # without an id or a name the manifest names none; a package with no bundle block works
    bare = cb.read_bundle(cb.with_layout(cb.write_bundle(LAYOUT), {'tabs': []}))
    assert 'layoutId' not in bare['manifest'] and 'layoutName' not in bare['manifest']
    # refusals
    for bad in ('x', [], None, b'{}'):
        with pytest.raises(cb.BundleError, match='not a JSON object'):
            cb.with_layout(base, bad)
    with pytest.raises(cb.BundleError):
        cb.with_layout(base, {'x': float('nan')})
    with pytest.raises(cb.BundleError, match='layout is'):
        cb.with_layout(base, {'x': 'a' * (cb.MAX_LAYOUT + 1)})
    with pytest.raises(cb.BundleError):
        cb.with_layout(LAYOUT, layout)
    with pytest.raises(cb.BundleError):
        cb.with_layout(base, {'b': object()})


def test_with_layout_drops_the_seal():
    key, _ = _keys()
    sealed = cb.seal(bundle(), key)
    out = cb.with_layout(sealed, {'id': 'other', 'name': 'Other', 'tabs': []})
    assert cb.read_zip(out)[1] == b'' and cb.verify_seal(out, [cb.raw_public(key)])[0] == 'unsigned'
    assert cb.read_bundle(out)['manifest']['layoutId'] == 'other'
    assert cb.read_bundle(out)['manifest']['keyart'] == cb.read_bundle(sealed)['manifest']['keyart']


def test_with_provenance_drops_the_seal():
    key, _ = _keys()
    sealed = cb.seal(bundle(), key)
    out = cb.with_provenance(sealed, {'a': 'b'})
    assert cb.read_zip(out)[1] == b'' and cb.verify_seal(out, [cb.raw_public(key)])[0] == 'unsigned'


def test_with_author_sets_and_drops_the_maker():
    pkg = bundle(bundle={'id': 'net.carterbeaudoin.templates.boiler-room', 'revision': 3, 'title': 'Boiler Room',
                         'author': {'name': 'CAR-TER'}})
    named = cb.with_author(pkg, {'name': 'Alex', 'keyId': 'k1'})
    assert cb.read_bundle(named)['manifest']['bundle']['author'] == {'name': 'Alex', 'keyId': 'k1'}
    assert 'author' not in cb.read_bundle(cb.with_author(pkg, None))['manifest']['bundle']
    assert cb.with_author(pkg, {'name': 'Alex', 'keyId': 'k1'}) == named                 # same bytes
    before, after = cb.read_zip(pkg)[0], cb.read_zip(named)[0]
    assert [p for (p, d), (_, e) in zip(before, after) if d != e] == ['carter.json']      # only carter.json moved
    assert [p for p, _ in before] == [p for p, _ in after]


def test_with_author_drops_a_seal_and_refuses_bad_authors():
    key, _ = _keys()
    sealed = cb.seal(bundle(), key)
    out = cb.with_author(sealed, None)
    assert cb.read_zip(out)[1] == b'' and cb.verify_seal(out, [cb.raw_public(key)])[0] == 'unsigned'
    for bad in ({'name': 'Alex'}, {'name': 1, 'keyId': 'k'}, {'name': 'A', 'keyId': 'k', 'x': 'y'}, 'Alex'):
        with pytest.raises(cb.BundleError, match='author is'):
            cb.with_author(sealed, bad)


def test_seal_with_an_author_round_trip():
    publisher, author = _keys()
    trusted = [cb.raw_public(publisher)]
    author_id = cb.key_id(cb.raw_public(author))
    package = cb.with_provenance(bundle(), {'author': author_id, 'tool': 'carter-cloud 1'})
    block = cb.author_block(package, author)
    assert sorted(block) == ['key', 'keyId', 'manifest'] and block['keyId'] == author_id
    assert base64.b64decode(block['key']) == cb.raw_public(author)
    sealed = cb.seal(package, publisher, author=block)
    assert cb.read_bundle(sealed)['layout'] == LAYOUT
    assert cb.verify_seal(sealed, trusted) == ('signed', cb.key_id(trusted[0]))          # the contract is unchanged
    record = _record(sealed)
    assert list(record) == ['alg', 'keyId', 'layout', 'manifest', 'author'] and record['author'] == block
    assert cb.read_zip(sealed)[1] == cb.SEAL_PREFIX + json.dumps(record, separators=(',', ':')).encode()
    assert len(cb.read_zip(sealed)[1]) <= cb.MAX_SEAL
    assert cb.seal_info(sealed, trusted) == {
        'state': 'signed', 'detail': cb.key_id(trusted[0]), 'keyId': cb.key_id(trusted[0]),
        'provenance': {'author': author_id, 'tool': 'carter-cloud 1'},
        'author': {'keyId': author_id, 'valid': True, 'claimed': True}}
    # an unknown publisher: the author's own signature still checks out, the state says how far to believe it
    info = cb.seal_info(sealed, [])
    assert info['state'] == 'unknown' and info['author'] == {'keyId': author_id, 'valid': True, 'claimed': True}
    # no author, no seal
    plain = cb.seal(package, publisher)
    assert 'author' not in _record(plain) and cb.seal_info(plain, trusted)['author'] is None
    assert cb.seal_info(plain, trusted)['state'] == 'signed'
    assert cb.seal_info(package, trusted) == {'state': 'unsigned', 'detail': '', 'keyId': None, 'author': None,
                                              'provenance': {'author': author_id, 'tool': 'carter-cloud 1'}}
    assert cb.seal_info(LAYOUT, trusted) == {'state': 'unsigned', 'detail': '', 'keyId': None, 'author': None,
                                             'provenance': {}}
    assert cb.seal_info(bundle(), trusted)['provenance'] == {}
    # an author the manifest does not name is valid but not claimed
    unnamed = cb.with_provenance(bundle(), {'tool': 'x'})
    info = cb.seal_info(cb.seal(unnamed, publisher, author=cb.author_block(unnamed, author)), trusted)
    assert info['state'] == 'signed' and info['author'] == {'keyId': author_id, 'valid': True, 'claimed': False}


def test_seal_with_an_author_tamper_cases():
    publisher, author = _keys()
    other = _keys()[0]
    trusted = [cb.raw_public(publisher)]
    author_id = cb.key_id(cb.raw_public(author))
    package = cb.with_provenance(bundle(), {'author': author_id})
    sealed = cb.seal(package, publisher, author=cb.author_block(package, author))
    entries, comment = cb.read_zip(sealed)

    def changed(path, old, new):
        out = cb.write_zip([(p, d.replace(old, new) if p == path else d) for p, d in entries], comment)
        assert out != sealed
        return out

    # the layout changed (the manifest's hash of it no longer holds: the reader refuses; the seal is broken too)
    bad = changed('layout.json', b'Boiler Room', b'Boiler Rooom')
    with pytest.raises(cb.BundleError):
        cb.read_bundle(bad)
    info = cb.seal_info(bad, trusted)
    assert info['state'] == 'broken' and 'layout' in info['detail'] and cb.verify_seal(bad, trusted)[0] == 'broken'
    # the manifest changed: neither signature holds
    bad = changed('carter.json', b'Boiler Room', b'Boiler Rooom')
    info = cb.seal_info(bad, trusted)
    assert info['state'] == 'broken' and 'manifest' in info['detail']
    assert info['author'] == {'keyId': author_id, 'valid': False, 'claimed': True}
    # the provenance was re-pointed at another author after sealing: broken, and no longer this author's claim
    bad = changed('carter.json', author_id.encode(), cb.key_id(cb.raw_public(other)).encode())
    info = cb.seal_info(bad, trusted)
    assert info['state'] == 'broken' and info['author'] == {'keyId': author_id, 'valid': False, 'claimed': False}
    # an author signature over other bytes (another package's manifest)
    elsewhere = cb.author_block(cb.with_provenance(bundle(), {'author': author_id, 'x': 'y'}), author)
    info = cb.seal_info(cb.seal(package, publisher, author=elsewhere), trusted)
    assert info['state'] == 'signed' and info['author'] == {'keyId': author_id, 'valid': False, 'claimed': True}
    # the key beside the signature is not the key the id names: someone signing as the claimed author
    forged = dict(cb.author_block(package, other), keyId=author_id)
    info = cb.seal_info(cb.seal(package, publisher, author=forged), trusted)
    assert info['state'] == 'signed' and info['author'] == {'keyId': author_id, 'valid': False, 'claimed': True}
    # the author member swapped after sealing: the publisher's seal does not cover the comment, so the author
    # must stand on its own signature and on the manifest's claim
    swapped = _resealed(sealed, lambda r: r.update(author=cb.author_block(package, other)))
    info = cb.seal_info(swapped, trusted)
    assert info['state'] == 'signed'
    assert info['author'] == {'keyId': cb.key_id(cb.raw_public(other)), 'valid': True, 'claimed': False}
    # malformed author members never raise
    for junk in ('x', 5, [], {}, {'keyId': author_id}, {'keyId': 5, 'key': 'a', 'manifest': 'b'},
                 {'keyId': author_id, 'key': '!!', 'manifest': '!!'},
                 {'keyId': author_id, 'key': base64.b64encode(b'short').decode(), 'manifest': ''}):
        info = cb.seal_info(_resealed(sealed, lambda r: r.update(author=junk)), trusted)
        assert info['state'] == 'signed' and info['author']['valid'] is False, junk
        assert cb.verify_seal(_resealed(sealed, lambda r: r.update(author=junk)), trusted)[0] == 'signed'
    # shape and size are checked when sealing
    for junk in ('x', {}, {'keyId': author_id}, dict(cb.author_block(package, author), extra='1'),
                 dict(cb.author_block(package, author), key=5)):
        with pytest.raises(cb.BundleError, match='author is'):
            cb.seal(package, publisher, author=junk)
    with pytest.raises(cb.BundleError, match='the seal would be'):
        cb.seal(package, publisher, author=dict(cb.author_block(package, author), key='A' * cb.MAX_SEAL))
    oversize = cb.replace_comment(sealed, comment + b' ' * (cb.MAX_SEAL + 1 - len(comment)))
    info = cb.seal_info(oversize, trusted)
    assert info['state'] == 'broken' and info['keyId'] is None and info['author'] is None
    assert info['provenance'] == {'author': author_id}


def test_key_id_matches_the_app():
    assert cb.key_id(bytes(32)) == '66687aadf862bd77'


def fixture(name):
    with open(os.path.join(FIXTURES, name), 'rb') as f:
        return f.read()


def test_shared_fixture_reads_and_verifies():
    pytest.importorskip('cryptography')
    z = fixture('python-sealed.carter')
    raw = base64.b64decode(fixture('python-sealed.pub'))
    assert cb.read_bundle(z)['layout']
    assert cb.verify_seal(z, [raw]) == ('signed', cb.key_id(raw))
    flipped = bytearray(z)
    flipped[z.index(b'"name"') + 8] ^= 1
    with pytest.raises(cb.BundleError):
        cb.read_bundle(bytes(flipped))


def test_summary():
    s = cb.summary(full())
    assert s['id'] == 'net.carterbeaudoin.templates.boiler-room' and s['revision'] == 3 and s['title'] == 'Boiler Room'
    assert s['layoutId'] == 'boiler-room' and s['layoutName'] == 'Boiler Room' and s['minReader'] == 1
    assert s['app']['designedFor'] == '2.0.2' and s['assets'] == 2 and s['data'] is True and s['keyart'] == 2
    assert s['sections'] == {'demo': {'version': 1, 'required': False, 'files': 2, 'bytes': 4}}
    assert s['seal'] == 'unsealed' and s['bytes'] == len(full()) and s['entries'] == 14
    assert cb.summary(fixture('python-sealed.carter'))['seal'] == 'sealed'


# -- hostile input (aif-r7532.2) ------------------------------------------------------------------------------------

def remanifest(data, mutate):
    entries, _ = cb.read_zip(data)
    by = dict(entries)
    m = json.loads(by['carter.json'])
    mutate(m)
    by['carter.json'] = json.dumps(m).encode()
    return cb.write_zip([(k, by[k]) for k, _ in entries])


def reentry(data, name, blob):
    """The bundle with `name` replaced (or added) and the manifest hash fixed up."""
    entries, _ = cb.read_zip(data)
    by = dict(entries)
    by[name] = blob
    m = json.loads(by['carter.json'])
    m['entries'][name] = cb.sha256(blob)
    by['carter.json'] = json.dumps(m).encode()
    order = [k for k, _ in entries] + ([name] if name not in dict(entries) else [])
    return cb.write_zip([(k, by[k]) for k in order])


@pytest.mark.parametrize('mutate', [
    lambda m: m.update(entries=[1]), lambda m: m.update(entries={'a': 1}), lambda m: m.update(sections=[]),
    lambda m: m.update(sections={'x': 'y'}), lambda m: m.update(sections={'x': {'version': True}}),
    lambda m: m.update(sections={'x': {'version': 1, 'required': 1}}), lambda m: m.update(keyart={'a': 1}),
    lambda m: m.update(keyart=[1]), lambda m: m.update(keyart=[{'path': ['x']}]),
    lambda m: m['keyart'][0].update(canvas=['a']), lambda m: m['keyart'][0].update(pixels=5),
    lambda m: m.update(minReader=None), lambda m: m.update(minReader=True), lambda m: m.update(formatVersion='1'),
    lambda m: m.update(format=5), lambda m: m.update(layoutId=3), lambda m: m.update(bundle=[]),
    lambda m: m['bundle'].update(author='x'), lambda m: m['bundle'].update(id=5),
    lambda m: m['bundle'].update(revision='3'), lambda m: m['bundle'].update(revision=True),
    lambda m: m['bundle'].update(provenance={'a': 1}), lambda m: m['bundle'].update(requires={'pro': 'y'}),
    lambda m: m['bundle'].update(requires={'controls': [1]}), lambda m: m['bundle'].update(size={'bytes': 'x'}),
    lambda m: m.update(app=[]), lambda m: m['app'].update(minimum=2),
])
def test_manifest_types_the_phone_would_reject(mutate):
    with pytest.raises(cb.BundleError, match='unreadable manifest'):
        cb.read_bundle(remanifest(bundle(), mutate))


def test_manifest_unknown_keys_are_allowed():
    cb.read_bundle(remanifest(bundle(), lambda m: m.update(whatever={'x': [1]})))


def test_nan_and_infinity_refused():
    with pytest.raises(cb.BundleError):
        cb.write_bundle(b'{"id":"a","name":"A","x":NaN}')
    data = b'{"version":1,"collections":[{"namespace":"n","collection":"c","declaration":{"fields":{}},"rows":' \
           b'[{"id":"1","createdAt":"a","updatedAt":"b","fields":{"x":Infinity}}]}]}'
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, data=data)
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, info={'x': float('nan')})
    with pytest.raises(cb.BundleError):
        cb.write_bundle(LAYOUT, data=data.replace(b'Infinity', b'1e999'))
    with pytest.raises(cb.BundleError):
        cb.read_bundle(reentry(cb.write_bundle(LAYOUT), 'layout.json', b'{"id":"a","name":"A","x":-Infinity}'))
    with pytest.raises(cb.BundleError):
        cb.read_bundle(reentry(cb.write_bundle(LAYOUT), 'info.json', b'{"x":NaN}'))


def test_info_must_be_an_object():
    for name in ('info.json', 'info.generated.json'):
        with pytest.raises(cb.BundleError):
            cb.read_bundle(reentry(cb.write_bundle(LAYOUT), name, b'"str"'))


def test_history_index_must_list_existing_files():
    for index in (b'not json', b'{}', b'[1]', b'[{"file": 3, "version": 1}]', b'[{"file": "a.json"}]',
                  b'[{"file": "a.json", "version": 1}]'):
        with pytest.raises(cb.BundleError):
            cb.write_bundle(LAYOUT, history=[('history/index.json', index)])
        with pytest.raises(cb.BundleError):
            cb.read_bundle(reentry(cb.write_bundle(LAYOUT), 'history/index.json', index))
    good = cb.write_bundle(LAYOUT, history=[('history/index.json', b'[{"file": "a.json", "version": 1}]'),
                                            ('history/a.json', b'{}')])
    assert cb.read_bundle(good)['history']


def test_names_equal_after_nfc_are_duplicates():
    nfc, nfd = 'assets/é.png', 'assets/é.png'
    with pytest.raises(cb.BundleError, match='twice'):
        cb.read_bundle(cb.write_zip([('mimetype', cb.MIMETYPE), ('x', b''), (nfc, b''), (nfd, b'')]))


def test_control_characters_are_unsafe_names():
    for bad in ('a\x00b', 'a\nb', 'a\x1fb', 'a\x7fb'):
        assert not cb.is_safe_name(bad)
        assert not cb.is_safe_name('assets/' + bad)
    assert cb.is_safe_name('assets/ok name é.png')
