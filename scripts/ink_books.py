"""Build unencrypted, text-only MOBI 6 editions for older Kindle browsers."""
from hashlib import sha256
from html import escape
from struct import pack, pack_into

WEB = "https://wqs111000.github.io/3d-robotics-insights/ink/"


def make_mobi(title, html):
    data = html.encode("utf-8")
    chunks = []
    start = 0
    while start < len(data):
        end = min(start + 4096, len(data))
        while end < len(data) and data[end] & 0xc0 == 0x80:
            end -= 1
        chunks.append(data[start:end])
        start = end
    n = len(chunks)
    uid = int.from_bytes(sha256(data).digest()[:4], "big")
    name = title.encode("utf-8")
    hdr = bytearray(248)
    pack_into(">HHIHHI", hdr, 0, 1, 0, len(data), n, 4096, 0)
    pack_into(">4s5I", hdr, 16, b"MOBI", 232, 2, 65001, uid, 6)
    for offset in (*range(40, 84, 4), 108, 164, 168, 172, 224, 232, 236, 244):
        pack_into(">I", hdr, offset, 0xffffffff)
    pack_into(">I", hdr, 104, 6)
    pack_into(">I", hdr, 128, 64)
    pack_into(">HH5I", hdr, 192, 1, n, 1, n+2, 1, n+1, 1)
    meta = [(100,b"3D & Robotics Insights"), (501,b"PDOC"), (503,name), (524,b"zh-CN")]
    ext = b"".join(pack(">II", k, 8+len(v))+v for k,v in meta)
    hdr.extend(pack(">4sII", b"EXTH", 12+len(ext), len(meta))+ext)
    hdr.extend(bytes(-len(hdr)%4))
    pack_into(">III", hdr, 84, len(hdr), len(name), 0x0804)
    hdr.extend(name+bytes(256))
    flis = pack(">4sIIHHIIIIHH", b"FLIS",8,65,0,0,0xffffffff,1,3,3,1,0xffff)
    fcis = pack(">4s5IHH4I", b"FCIS",20,16,2,0,len(data),0,0,32,8,0x10001,0)
    records = [hdr, *chunks, flis, fcis, bytes.fromhex("e98e0d0a")]
    pdb = bytearray(78)
    pack_into(">32s", pdb, 0, f"RoroInk-{uid:08x}".encode())
    pack_into(">8sIIH", pdb, 60, b"BOOKMOBI", 2*len(records)+1, 0, len(records))
    pos = 80 + len(records)*8
    for i, record in enumerate(records):
        pdb.extend(pack(">II", pos, 2*i))
        pos += len(record)
    return bytes(pdb)+bytes(2)+b"".join(records)


def edition(issues, title):
    chunks = ['<html><head><meta http-equiv="Content-Type" content="text/html; charset=utf-8"></head><body>']
    marks = {}
    def mark(key):
        marks[key] = sum(len(s.encode("utf8")) for s in chunks)
    def jump(key, label):
        return f'<a filepos="{key:010d}">{escape(label)}</a>'
    mark(0)
    chunks += [f'<h1>{escape(title)}</h1>',
               f'<p><a href="{WEB}">联网查看最新一期</a>　<a href="{WEB}archive.html">全部期刊</a></p>',
               '<p>书内文章可离线阅读。新刊发布后，打开上方链接下载新一期。</p>']
    for idx, issue in enumerate(issues,1):
        chunks.append('<p>'+jump(idx,issue["title"])+'</p>')
    for idx, issue in enumerate(issues,1):
        chunks.append('<mbp:pagebreak/>')
        mark(idx)
        chunks += [f'<h2>{escape(issue["title"])}</h2>',f'<p>{escape(issue["date"])}</p>',
                   f'<p>{escape(issue["focus_summary"])}</p>']
        for j,a in enumerate(issue["snapshots"]):
            chunks.append('<p>'+jump(10000+idx*100+j,a["title"])+'</p>')
        for j,a in enumerate(issue["snapshots"]):
            chunks.append('<mbp:pagebreak/>')
            mark(10000+idx*100+j)
            chunks += [f'<h2>{escape(a["title"])}</h2>', f'<p>{escape(a["summary"])}</p>', '<h3>技术要点</h3>']
            chunks.extend('<p>'+escape(f["text"])+'</p>' for f in a["facts"])
            for k,label in [("judgment","判断"),("limitations","局限"),("experiment","验证建议"),("watch","后续关注")]:
                if a.get(k):
                    chunks.append(f'<h3>{label}</h3><p>{escape(a[k])}</p>')
            chunks.append('<p>'+jump(idx,"本期目录")+'　'+jump(0,"返回首页")+'</p>')
    chunks.append('<p>依据公开资料整理，未独立复现实验结果。</p></body></html>')
    import re
    html = re.sub(r'filepos="(\d{10})"',lambda m: f'filepos="{marks[int(m[1])]:010d}"',"".join(chunks))
    return make_mobi(title,html)
