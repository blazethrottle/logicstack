#!/usr/bin/env python3
"""Assemble the slide file of a deck from its skeleton, with the standard library only.

    python tools/lt_pptx.py <doc.md> <out.pptx> [--pictures <folder>]

A deck for people outside shows each slide's shown layer and nothing else: the headline, the body lines and the one
table. An internal deck shows each slide's title. The engine's `build` command runs this on a stamped deck and then the
deck check; run alone, it needs no job and no stamp.

The layout is fixed, so every deck looks the same:
- 16:9. The first slide takes the title layout, and so does a last slide with no table and at most two body lines.
- Every other slide: the headline at the top with a short accent bar under it, the body lines below, then the table.
- A body line written as `label: text` shows its label in bold. A line that starts with 출처: or Source: is set small at
  the foot of the slide.
- The footer the skeleton names and the page number sit at the foot of every slide but the title slides.
- A picture for slide n is the file n.png, n.jpg or n.jpeg in the pictures folder. It fills the right half of the slide,
  scaled to fit, and the text moves to the left half; a picture 2.2 times wider than tall goes under the text instead,
  across the slide. Lines break between words, not inside a Korean word. Pictures carry no alt text and no name but "Picture n", because
  the deck check reads alt text. The words inside a picture are not read by anything: look at each one.

The file is the same byte for byte on every run and every system (fixed dates, stored entries), so its sha256 can be
compared with the one the deck check recorded.
"""
from __future__ import annotations

import json
import re
import struct
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "application/vnd.openxmlformats-officedocument.presentationml"
NS = f'xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}"'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
GROUP = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/>'
         '<a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')

IN = 914400                        # EMU per inch
W, H = 12192000, 6858000           # 16:9
M = int(0.6 * IN)                  # side margin
INK, MUTED, ACCENT, RULE, PAPER = "1F2937", "6B7280", "2563EB", "D1D5DB", "FFFFFF"
LATIN, EAST = "Arial", "Malgun Gothic"
PICTURE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
SOURCE = re.compile(r"^\s*(출처|source)\s*:", re.I)
LABEL = re.compile(r"^([^:]{1,16}):\s+(\S.*)$")


class Unusable(ValueError):
    """The skeleton or a picture cannot be made into a slide file; the message says which and why."""


# ---------------------------------------------------------------- what each slide shows

def slides_of(sk: dict) -> list[tuple[str, list[str], list[list[str]]]]:
    """Each slide's (headline, body lines, table rows): the shown layer of a deck for people outside, else the title."""
    slides = [s for s in sk.get("slides") or [] if isinstance(s, dict)] if isinstance(sk.get("slides"), list) else []
    if not slides:
        raise Unusable("the skeleton has no slides.")
    out = []
    for n, s in enumerate(slides, 1):
        shown = s.get("shown")
        if isinstance(shown, dict):
            head = shown.get("headline") if isinstance(shown.get("headline"), str) else ""
            body = [b for b in shown.get("body") or [] if isinstance(b, str) and b.strip()]
            rows = [[c for c in r if isinstance(c, str)] for r in shown.get("table") or [] if isinstance(r, list)]
            out.append((head, body, [r for r in rows if r]))
        else:
            head = s.get("title") if isinstance(s.get("title"), str) else s.get("point") if isinstance(s.get("point"), str) else ""
            out.append((head, [], []))
        if not out[-1][0].strip():
            raise Unusable(f"slide {n} has no headline (shown.headline, or title for an internal deck).")
    return out


def pictures_in(folder: Path, count: int) -> dict[int, Path]:
    """The pictures folder as {slide number: file}. Every file must be n.png, n.jpg or n.jpeg for a slide that exists,
    one per slide, so that nothing in the folder is left out without a word."""
    if not folder.is_dir():
        raise Unusable(f"no pictures folder: {folder.as_posix()}")
    out: dict[int, Path] = {}
    for f in sorted(folder.iterdir()):
        if f.is_dir() or f.name.startswith("."):
            continue
        m = re.fullmatch(r"(\d{1,3})", f.stem)
        if not m or f.suffix.lower() not in PICTURE_TYPES:
            raise Unusable(f"{f.name} in the pictures folder is not named n.png, n.jpg or n.jpeg (n: the slide number).")
        n = int(m.group(1))
        if not 1 <= n <= count:
            raise Unusable(f"{f.name}: the deck has slides 1 to {count}.")
        if n in out:
            raise Unusable(f"slide {n} has two pictures: {out[n].name} and {f.name}.")
        out[n] = f
    return out


def picture_size(data: bytes, name: str) -> tuple[int, int]:
    """Width and height in pixels of a PNG or a JPEG, read from its header."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            length = struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + length
    raise Unusable(f"{name} is not a PNG or JPEG file whose size can be read.")


# ---------------------------------------------------------------- drawing

def run(text: str, size: int, colour: str, bold: bool = False) -> str:
    b = ' b="1"' if bold else ""
    return (f'<a:r><a:rPr lang="ko-KR" altLang="en-US" sz="{size}"{b} dirty="0"><a:solidFill><a:srgbClr val="{colour}"/></a:solidFill>'
            f'<a:latin typeface="{LATIN}"/><a:ea typeface="{EAST}"/></a:rPr><a:t>{escape(text)}</a:t></a:r>')


def para(runs: str, after: int = 0, align: str = "l") -> str:
    space = f'<a:spcAft><a:spcPts val="{after}"/></a:spcAft>' if after else ""
    return f'<a:p><a:pPr algn="{align}" latinLnBrk="0">{space}</a:pPr>{runs}</a:p>'


def body_para(line: str, size: int, after: int) -> str:
    """A body line; a short label before a colon is set in bold, the text after it stays as written."""
    m = LABEL.match(line)
    if m:
        return para(run(m.group(1) + ": ", size, ACCENT, bold=True) + run(m.group(2), size, INK), after)
    return para(run(line, size, INK), after)


def text_box(sid: int, name: str, x: int, y: int, cx: int, cy: int, paras: str, anchor: str = "t") -> str:
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            f'<a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" anchor="{anchor}"><a:noAutofit/>'
            f'</a:bodyPr><a:lstStyle/>{paras}</p:txBody></p:sp>')


def bar(sid: int, x: int, y: int, cx: int, cy: int, colour: str) -> str:
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="Bar {sid}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm>'
            f'<a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{colour}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="ko-KR"/></a:p></p:txBody></p:sp>')


ROW = int(0.48 * IN)
WIDE = 2.2                         # a picture this many times wider than tall goes under the text, across the slide


def table(sid: int, x: int, y: int, cx: int, rows: list[list[str]]) -> str:
    """The slide's one table: the first row is the header, set white on the accent colour; the rest are plain rows with
    a thin rule under each."""
    cols = max(len(r) for r in rows)
    width = cx // cols
    grid = "".join(f'<a:gridCol w="{width}"/>' for _ in range(cols))
    line = f'<a:lnB w="9525"><a:solidFill><a:srgbClr val="{RULE}"/></a:solidFill></a:lnB>'
    none = "".join(f"<a:{e}><a:noFill/></a:{e}>" for e in ("lnL", "lnR", "lnT"))
    trs = ""
    for n, r in enumerate(rows):
        head = n == 0
        cells = ""
        for c in r + [""] * (cols - len(r)):
            fill = f'<a:solidFill><a:srgbClr val="{ACCENT}"/></a:solidFill>' if head else "<a:noFill/>"
            text = run(c, 1600, PAPER if head else INK, bold=head) if c else ""
            cells += (f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>{para(text)}</a:txBody>'
                      f'<a:tcPr marL="91440" marR="91440" marT="45720" marB="45720" anchor="ctr">{none}{line}{fill}</a:tcPr></a:tc>')
        trs += f'<a:tr h="{ROW}">{cells}</a:tr>'
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{sid}" name="Table"/><p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/>'
            f'</p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{width * cols}" cy="{ROW * len(rows)}"/>'
            f'</p:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblPr firstRow="1"/>'
            f'<a:tblGrid>{grid}</a:tblGrid>{trs}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')


def picture(sid: int, n: int, box: tuple[int, int, int, int], size: tuple[int, int]) -> str:
    """The picture of slide n, scaled to fit the box and centred in it. No alt text: the deck check reads alt text."""
    x, y, cx, cy = box
    pw, ph = size
    scale = min(cx / pw, cy / ph)
    w, h = int(pw * scale), int(ph * scale)
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="Picture {n}"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/>'
            f'</p:nvPicPr><p:blipFill><a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm>'
            f'<a:off x="{x + (cx - w) // 2}" y="{y + (cy - h) // 2}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>'
            f'</a:prstGeom></p:spPr></p:pic>')


def lines_of(text: str, size: int, width: int) -> int:
    """How many lines text set at size (hundredths of a point) takes in a box width EMU wide: a Hangul or CJK character is
    about one em wide, anything else about half. An estimate that errs high, so boxes below never sit on wrapped text."""
    em = size / 100 * 12700
    wide = sum(1.0 if ord(ch) >= 0x2E80 else 0.56 for ch in text) * em * 1.08
    return max(1, -(-int(wide) // max(width, 1)))


def height(lines: int, size: int) -> int:
    """The height in EMU of that many lines at size, with PowerPoint's single line spacing (1.2 em)."""
    return int(lines * size / 100 * 1.2 * 12700)


def title_slide(head: str, body: list[str], pic: tuple[int, int] | None, n: int) -> str:
    """The title layout: an accent band on the left, the headline large, the body lines under it. The headline grows
    upward from the middle of the slide, at 40 points, or 32 when it would take more than two lines."""
    text_w = (W // 2 - M) if pic else (W - 2 * M - int(0.4 * IN))
    x = M + int(0.4 * IN)
    size = 4000 if lines_of(head, 4000, text_w) <= 2 else 3200
    cy = height(lines_of(head, size, text_w), size)
    shapes = bar(2, 0, 0, int(0.18 * IN), H, ACCENT)
    shapes += text_box(3, "Headline", x, int(3.6 * IN) - cy, text_w, cy, para(run(head, size, INK, bold=True)), anchor="b")
    if body:
        lines = "".join(para(run(b, 1800, MUTED), after=600) for b in body)
        shapes += text_box(4, "Body", x, int(3.85 * IN), text_w, int(2.4 * IN), lines)
    if pic:
        shapes += picture(5, n, (W // 2 + int(0.3 * IN), M, W // 2 - int(0.3 * IN) - M, H - 2 * M), pic)
    return shapes


def content_slide(head: str, body: list[str], rows: list[list[str]], pic: tuple[int, int] | None, n: int,
                  footer: str) -> str:
    """The headline at the top (28 points, 24 when it wraps), the accent bar under it, then the body lines, the table and
    a wide picture, each placed under the measured height of what is above it."""
    foot = int(6.95 * IN)
    wide = pic is not None and pic[0] >= WIDE * pic[1]
    text_w = (W // 2 - M - int(0.2 * IN)) if pic and not wide else (W - 2 * M)
    size = 2800 if lines_of(head, 2800, W - 2 * M) == 1 else 2400
    head_h = height(lines_of(head, size, W - 2 * M), size)
    y0 = int(0.45 * IN)
    shapes = text_box(2, "Headline", M, y0, W - 2 * M, head_h, para(run(head, size, INK, bold=True)))
    bar_y = y0 + head_h + int(0.12 * IN)
    shapes += bar(3, M, bar_y, int(0.7 * IN), int(0.06 * IN), ACCENT)
    top = bar_y + int(0.3 * IN)
    lines = [b for b in body if not SOURCE.match(b)]
    notes = [b for b in body if SOURCE.match(b)]
    y = top
    if lines:
        bsize = 2000 if len(lines) <= 4 else 1600
        cy = sum(height(lines_of(b, bsize, text_w), bsize) + 9 * 12700 for b in lines)
        shapes += text_box(4, "Body", M, y, text_w, cy, "".join(body_para(b, bsize, 900) for b in lines))
        y += cy + int(0.2 * IN)
    if rows:
        shapes += table(5, M, y, text_w, rows)
        y += ROW * len(rows) + int(0.2 * IN)
    if notes:
        shapes += text_box(6, "Note", M, int(6.35 * IN), text_w, int(0.4 * IN), "".join(para(run(b, 1100, MUTED)) for b in notes), anchor="b")
    if wide:
        bottom = int(6.25 * IN) if notes else foot - int(0.2 * IN)
        shapes += picture(7, n, (M, y, W - 2 * M, max(bottom - y, int(1 * IN))), pic)
    elif pic:
        shapes += picture(7, n, (W // 2 + int(0.2 * IN), top, W // 2 - int(0.2 * IN) - M, foot - top - int(0.3 * IN)), pic)
    if footer:
        shapes += text_box(8, "Footer", M, foot, int(8 * IN), int(0.3 * IN), para(run(footer, 1000, MUTED)))
    shapes += text_box(9, "Page", W - M - int(1 * IN), foot, int(1 * IN), int(0.3 * IN), para(run(str(n), 1000, MUTED), align="r"))
    return shapes


def is_title(n: int, count: int, body: list[str], rows: list[list[str]]) -> bool:
    return n == 1 or (n == count and count > 1 and not rows and len(body) <= 2)


# ---------------------------------------------------------------- the package

def rels(items: list[tuple[str, str]]) -> str:
    body = "".join(f'<Relationship Id="rId{i}" Type="{R}/{kind}" Target="{target}"/>' for i, (kind, target) in enumerate(items, 1))
    return f'{HEAD}<Relationships xmlns="{PKG}">{body}</Relationships>'


def theme_xml() -> str:
    colours = {"dk1": "000000", "lt1": "FFFFFF", "dk2": INK, "lt2": "F3F4F6", "accent1": ACCENT, "accent2": "059669",
               "accent3": "D97706", "accent4": "DC2626", "accent5": "7C3AED", "accent6": "0891B2", "hlink": ACCENT, "folHlink": "7C3AED"}
    scheme = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in colours.items())
    font = f'<a:latin typeface="{LATIN}"/><a:ea typeface="{EAST}"/><a:cs typeface=""/>'
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    line = f'<a:ln w="9525">{fill}</a:ln>'
    effect = '<a:effectStyle><a:effectLst/></a:effectStyle>'
    return (f'{HEAD}<a:theme xmlns:a="{A}" name="logicstack"><a:themeElements><a:clrScheme name="logicstack">{scheme}</a:clrScheme>'
            f'<a:fontScheme name="logicstack"><a:majorFont>{font}</a:majorFont><a:minorFont>{font}</a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="logicstack"><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>{line * 3}</a:lnStyleLst>'
            f'<a:effectStyleLst>{effect * 3}</a:effectStyleLst><a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme>'
            f'</a:themeElements></a:theme>')


def package(slides: list[tuple[str, list[str], list[list[str]]]], footer: str, pictures: dict[int, Path]) -> dict[str, bytes]:
    """Every part of the .pptx, by its name in the zip."""
    count = len(slides)
    clr = ('<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
           'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>')
    media: dict[int, tuple[str, bytes, tuple[int, int]]] = {}
    for n, f in sorted(pictures.items()):
        data = f.read_bytes()
        ext = "png" if f.suffix.lower() == ".png" else "jpeg"
        media[n] = (f"image{n}.{ext}", data, picture_size(data, f.name))
    defaults = "".join(f'<Default Extension="{e}" ContentType="image/{e}"/>' for e in sorted({m[0].rsplit(".", 1)[1] for m in media.values()}))
    out = {
        "[Content_Types].xml": (
            f'{HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            f'<Default Extension="xml" ContentType="application/xml"/>{defaults}'
            f'<Override PartName="/ppt/presentation.xml" ContentType="{CT}.presentation.main+xml"/>'
            f'<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{CT}.slideMaster+xml"/>'
            f'<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="{CT}.slideLayout+xml"/>'
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
            + "".join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="{CT}.slide+xml"/>' for i in range(1, count + 1))
            + "</Types>"),
        "_rels/.rels": rels([("officeDocument", "ppt/presentation.xml")]),
        "ppt/presentation.xml": (
            f'{HEAD}<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            '<p:sldIdLst>' + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 2}"/>' for i in range(1, count + 1)) + '</p:sldIdLst>'
            f'<p:sldSz cx="{W}" cy="{H}"/><p:notesSz cx="{H}" cy="{W}"/></p:presentation>'),
        "ppt/_rels/presentation.xml.rels": rels([("slideMaster", "slideMasters/slideMaster1.xml"), ("theme", "theme/theme1.xml"),
                                                 *[("slide", f"slides/slide{i}.xml") for i in range(1, count + 1)]]),
        "ppt/slideMasters/slideMaster1.xml": (
            f'{HEAD}<p:sldMaster {NS}><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{PAPER}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
            f'<p:spTree>{GROUP}</p:spTree></p:cSld>{clr}'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>'),
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": rels([("slideLayout", "../slideLayouts/slideLayout1.xml"),
                                                               ("theme", "../theme/theme1.xml")]),
        "ppt/slideLayouts/slideLayout1.xml": (
            f'{HEAD}<p:sldLayout {NS} type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{GROUP}</p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'),
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": rels([("slideMaster", "../slideMasters/slideMaster1.xml")]),
        "ppt/theme/theme1.xml": theme_xml(),
    }
    for n, (head, body, rows) in enumerate(slides, 1):
        pic = media[n][2] if n in media else None
        shapes = (title_slide(head, body, pic, n) if is_title(n, count, body, rows)
                  else content_slide(head, body, rows, pic, n, footer))
        out[f"ppt/slides/slide{n}.xml"] = (f'{HEAD}<p:sld {NS}><p:cSld><p:spTree>{GROUP}{shapes}</p:spTree></p:cSld>'
                                           f'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
        links = [("slideLayout", "../slideLayouts/slideLayout1.xml")] + ([("image", f"../media/{media[n][0]}")] if n in media else [])
        out[f"ppt/slides/_rels/slide{n}.xml.rels"] = rels(links)
    parts = {k: v.encode("utf-8") for k, v in out.items()}
    parts.update({f"ppt/media/{name}": data for name, data, _ in media.values()})
    return parts


def write(path: Path, parts: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        for name, data in parts.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 0
            z.writestr(info, data)


def build(sk: dict, out: Path, pictures: Path | None = None) -> dict[int, Path]:
    """Write the slide file of the skeleton sk to out, and return the pictures it placed, by slide number."""
    slides = slides_of(sk)
    placed = pictures_in(pictures, len(slides)) if pictures is not None else {}
    footer = sk.get("footer") if isinstance(sk.get("footer"), str) and sk.get("exposure") == "external" else ""
    write(out, package(slides, footer.strip(), placed))
    return placed


def main(argv: list[str]) -> int:
    args = list(argv)
    pictures = None
    if "--pictures" in args:
        i = args.index("--pictures")
        if i + 1 >= len(args):
            print("--pictures needs a folder.", file=sys.stderr)
            return 2
        pictures = Path(args[i + 1])
        del args[i:i + 2]
    if len(args) != 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    doc, out = Path(args[0]), Path(args[1])
    sk_path = doc.with_name(doc.stem + ".logic.json") if doc.suffix != ".json" else doc
    try:
        sk = json.loads(sk_path.read_text(encoding="utf-8"))
        placed = build(sk, out, pictures)
    except (OSError, ValueError) as e:
        print(f"lt_pptx: {e}", file=sys.stderr)
        return 2
    if not sk.get("stamp"):
        print("Note: the skeleton carries no stamp, so the engine's deck check refuses this file until it is stamped.", file=sys.stderr)
    print(f"Wrote {out.as_posix()}: {len(slides_of(sk))} slides" + (f", pictures on slides {sorted(placed)}" if placed else "") + ".")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
