"""Build the slide file of a deck for people outside from its stamped shown layer, with the standard library only.

    python examples/slides/build_deck.py examples/slides/grocer-proposal.md [out.pptx]

Each slide gets its shown headline, its shown body lines and its one table, if it has one, and nothing else: no speaker
notes, no hidden point. The
file is the same byte for byte on every run and every system (fixed dates, stored entries), so its sha256 can be
compared with the one the engine's deck check recorded in the job. The look is plain on purpose: a designer restyles
the slides, and the deck check is run again on the file that will be sent.
"""
from __future__ import annotations

import json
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
W, H = 12192000, 6858000          # 16:9 in EMU
GROUP = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'


def rels(items: list[tuple[str, str]]) -> str:
    body = "".join(f'<Relationship Id="rId{i}" Type="{R}/{kind}" Target="{target}"/>' for i, (kind, target) in enumerate(items, 1))
    return f'{HEAD}<Relationships xmlns="{PKG}">{body}</Relationships>'


def box(sid: int, name: str, y: int, cy: int, lines: list[str], size: int, bold: bool) -> str:
    weight = ' b="1"' if bold else ""
    paras = "".join(f'<a:p><a:r><a:rPr lang="en-US" sz="{size}"{weight}/><a:t>{escape(t)}</a:t></a:r></a:p>' for t in lines)
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="685800" y="{y}"/><a:ext cx="{W - 2 * 685800}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>{paras}</p:txBody></p:sp>')


def table(sid: int, y: int, rows: list[list[str]]) -> str:
    """The slide's one table as a plain grid: each cell one paragraph of its own text."""
    cols = max(len(r) for r in rows)
    width = (W - 2 * 685800) // cols
    grid = "".join(f'<a:gridCol w="{width}"/>' for _ in range(cols))
    body = "".join('<a:tr h="457200">' + "".join(
        f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang="en-US" sz="2000"/><a:t>{escape(c)}</a:t></a:r></a:p>'
        f'</a:txBody><a:tcPr/></a:tc>' for c in r + [""] * (cols - len(r))) + "</a:tr>" for r in rows)
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{sid}" name="Table"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="685800" y="{y}"/><a:ext cx="{W - 2 * 685800}" cy="{457200 * len(rows)}"/></p:xfrm>'
            f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table"><a:tbl><a:tblGrid>{grid}'
            f'</a:tblGrid>{body}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')


def slide_xml(headline: str, body: list[str], rows: list[list[str]] | None = None) -> str:
    shapes = box(2, "Headline", 1371600, 1371600, [headline], 4400, True)
    if body:
        shapes += box(3, "Body", 3017520, 2743200 if not rows else 457200 * len(body), body, 2800, False)
    if rows:
        shapes += table(4, 3017520 + 457200 * len(body), rows)
    return (f'{HEAD}<p:sld {NS}><p:cSld><p:spTree>{GROUP}{shapes}</p:spTree></p:cSld>'
            f'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def theme_xml() -> str:
    colours = {"dk1": "000000", "lt1": "FFFFFF", "dk2": "1F2937", "lt2": "F3F4F6", "accent1": "2563EB", "accent2": "059669",
               "accent3": "D97706", "accent4": "DC2626", "accent5": "7C3AED", "accent6": "0891B2", "hlink": "2563EB", "folHlink": "7C3AED"}
    scheme = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in colours.items())
    font = '<a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/>'
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    line = f'<a:ln w="9525">{fill}</a:ln>'
    effect = '<a:effectStyle><a:effectLst/></a:effectStyle>'
    return (f'{HEAD}<a:theme xmlns:a="{A}" name="Plain"><a:themeElements><a:clrScheme name="Plain">{scheme}</a:clrScheme>'
            f'<a:fontScheme name="Plain"><a:majorFont>{font}</a:majorFont><a:minorFont>{font}</a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="Plain"><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>{line * 3}</a:lnStyleLst>'
            f'<a:effectStyleLst>{effect * 3}</a:effectStyleLst><a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme>'
            f'</a:themeElements></a:theme>')


def parts(shown: list[tuple[str, list[str], list[list[str]]]]) -> dict[str, str]:
    n = len(shown)
    clr = ('<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
           'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>')
    out = {
        "[Content_Types].xml": (
            f'{HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/ppt/presentation.xml" ContentType="{CT}.presentation.main+xml"/>'
            f'<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{CT}.slideMaster+xml"/>'
            f'<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="{CT}.slideLayout+xml"/>'
            '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
            + "".join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="{CT}.slide+xml"/>' for i in range(1, n + 1))
            + "</Types>"),
        "_rels/.rels": rels([("officeDocument", "ppt/presentation.xml")]),
        "ppt/presentation.xml": (
            f'{HEAD}<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            '<p:sldIdLst>' + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 2}"/>' for i in range(1, n + 1)) + '</p:sldIdLst>'
            f'<p:sldSz cx="{W}" cy="{H}"/><p:notesSz cx="{H}" cy="{W}"/></p:presentation>'),
        "ppt/_rels/presentation.xml.rels": rels([("slideMaster", "slideMasters/slideMaster1.xml"), ("theme", "theme/theme1.xml"),
                                                 *[("slide", f"slides/slide{i}.xml") for i in range(1, n + 1)]]),
        "ppt/slideMasters/slideMaster1.xml": (
            f'{HEAD}<p:sldMaster {NS}><p:cSld><p:spTree>{GROUP}</p:spTree></p:cSld>{clr}'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>'),
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": rels([("slideLayout", "../slideLayouts/slideLayout1.xml"),
                                                               ("theme", "../theme/theme1.xml")]),
        "ppt/slideLayouts/slideLayout1.xml": (
            f'{HEAD}<p:sldLayout {NS} type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{GROUP}</p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>'),
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": rels([("slideMaster", "../slideMasters/slideMaster1.xml")]),
        "ppt/theme/theme1.xml": theme_xml(),
    }
    for i, (headline, body, rows) in enumerate(shown, 1):
        out[f"ppt/slides/slide{i}.xml"] = slide_xml(headline, body, rows)
        out[f"ppt/slides/_rels/slide{i}.xml.rels"] = rels([("slideLayout", "../slideLayouts/slideLayout1.xml")])
    return out


def shown_layer(doc: Path) -> list[tuple[str, list[str], list[list[str]]]]:
    sk = json.loads(doc.with_name(doc.stem + ".logic.json").read_text(encoding="utf-8"))
    out = []
    for n, s in enumerate(sk.get("slides") or [], 1):
        shown = s.get("shown") if isinstance(s, dict) else None
        if not isinstance(shown, dict) or not isinstance(shown.get("headline"), str):
            raise SystemExit(f"Slide {n} has no shown layer: only a deck for people outside keeps one.")
        rows = [[c for c in r if isinstance(c, str)] for r in shown.get("table") or [] if isinstance(r, list)]
        out.append((shown["headline"], [b for b in shown.get("body") or [] if isinstance(b, str)], [r for r in rows if r]))
    if not sk.get("stamp"):
        print("Note: the skeleton carries no stamp, so the engine's deck check will refuse this file until it is stamped.", file=sys.stderr)
    return out


def write(path: Path, files: dict[str, str]) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        for name, text in files.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 0
            info.external_attr = 0
            z.writestr(info, text.encode("utf-8"))


def main(argv: list[str]) -> int:
    if not argv or len(argv) > 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    doc = Path(argv[0])
    out = Path(argv[1]) if len(argv) == 2 else doc.with_suffix(".pptx")
    shown = shown_layer(doc)
    write(out, parts(shown))
    print(f"Wrote {out.as_posix()}: {len(shown)} slides, the shown layer only, no speaker notes.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
