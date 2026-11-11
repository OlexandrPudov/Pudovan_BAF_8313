"""1C v8 container (format 8.2/8.3: 0x7fffffff, page 0x200) — read and write.

Used for an ordinary form's Form.bin: a container with two plain (not deflated) entries,
`form` (layout, brace text, UTF-8 BOM) and `module` (BSL, UTF-8 BOM)."""
import datetime
import struct

END = 0x7fffffff


def _block_header(buf, addr):
    hdr = buf[addr:addr + 31]
    if hdr[:2] != b'\r\n' or hdr[29:31] != b'\r\n':
        raise ValueError('not a 1C container block at offset %d' % addr)
    return int(hdr[2:10], 16), int(hdr[11:19], 16), int(hdr[20:28], 16)


def _read_doc(buf, addr):
    doc_len, blk_len, nxt = _block_header(buf, addr)
    data = bytearray(buf[addr + 31: addr + 31 + blk_len])
    while nxt != END:
        a = nxt
        _, blk_len, nxt = _block_header(buf, a)
        data += buf[a + 31: a + 31 + blk_len]
    return bytes(data[:doc_len])


def unpack(buf):
    """-> list of (name, header20, data)"""
    if struct.unpack('<I', buf[:4])[0] != END:
        raise ValueError('not a 1C container')
    toc = _read_doc(buf, 16)
    files = []
    for i in range(0, len(toc) - 11, 12):
        h, d, _ = struct.unpack('<III', toc[i:i + 12])
        if h == END:
            continue
        hd = _read_doc(buf, h)
        name = hd[20:].decode('utf-16-le').split('\x00')[0]
        files.append((name, hd[:20], _read_doc(buf, d)))
    return files


def _block(data, page=0):
    blk = max(len(data), page)
    return (b'\r\n%08x %08x %08x \r\n' % (len(data), blk, END)) + data + b'\x00' * (blk - len(data))


def pack(files):
    """files: list of (name, header20 or None, data) -> bytes. Entries are stored plain."""
    out = bytearray(struct.pack('<IIII', END, 0x200, 0, 0))
    pos = 16 + 31 + max(12 * len(files), 0x200)
    ts = int((datetime.datetime.now() - datetime.datetime(1, 1, 1)).total_seconds() * 10000)
    body, toc = bytearray(), []
    for name, hdr, data in files:
        hd = (hdr or struct.pack('<QQI', ts, ts, 0)) + name.encode('utf-16-le') + b'\x00\x00\x00\x00'
        hblk = _block(hd)
        dblk = _block(data, 0x200)
        toc.append((pos, pos + len(hblk)))
        pos += len(hblk) + len(dblk)
        body += hblk + dblk
    out += _block(b''.join(struct.pack('<III', h, d, END) for h, d in toc), 0x200)
    out += body
    return bytes(out)


def read_form_bin(path):
    """-> (form_text, module_text) without BOM"""
    files = {n: d for n, h, d in unpack(open(path, 'rb').read())}
    if 'form' not in files:
        raise ValueError('%s: no "form" entry — not an ordinary form' % path)
    return files['form'].decode('utf-8-sig'), files.get('module', b'').decode('utf-8-sig')


def write_form_bin(path, form_text, module_text):
    def enc(t):
        t = t.replace('\r\n', '\n').replace('\n', '\r\n')
        return b'\xef\xbb\xbf' + t.encode('utf-8')
    data = pack([('form', None, enc(form_text)), ('module', None, enc(module_text))])
    open(path, 'wb').write(data)
    f2, m2 = read_form_bin(path)   # verify
    assert f2 == form_text.replace('\r\n', '\n').replace('\n', '\r\n')
    return len(data)
