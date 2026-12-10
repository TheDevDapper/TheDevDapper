#!/usr/bin/env python3
"""Keeps only the animated 3D contribution blocks from github-profile-3d-contrib's
night-view chart (drops the radar, language pie and star/fork counters), on the
Zikui AI navy background, cropped to the blocks. Writes assets/contrib-3d.svg."""
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "profile-3d-contrib" / "profile-night-view.svg"
DST = ROOT / "assets" / "contrib-3d.svg"
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)

tree = ET.parse(SRC)
root = tree.getroot()
import re
alltext = " ".join(t for t in root.itertext())
m = re.search(r"(\d[\d,]*)\s*contributions", alltext)
total = int(m.group(1).replace(",", "")) if m else None
kept, first_group = [], True
for child in list(root):
    tag = child.tag.split("}")[-1]
    if tag == "style":
        child.text = (child.text or "").replace("#00000f", "#060b1f")
        kept.append(child)
    elif tag == "rect" and not kept[1:]:
        child.set("fill", "#060b1f")
        child.attrib.pop("class", None)
        kept.append(child)
    elif tag == "g" and first_group:
        kept.append(child)
        first_group = False
for child in list(root):
    root.remove(child)
for child in kept:
    root.append(child)
if total:
    g = ET.SubElement(root, f"{{{NS}}}g", {"font-family": "-apple-system, 'Segoe UI', Inter, Helvetica, Arial, sans-serif", "text-anchor": "end"})
    defs = ET.SubElement(root, f"{{{NS}}}defs")
    lg = ET.SubElement(defs, f"{{{NS}}}linearGradient", {"id": "num", "x1": "0", "y1": "0", "x2": "1", "y2": "0"})
    ET.SubElement(lg, f"{{{NS}}}stop", {"offset": "0", "stop-color": "#ffffff"})
    ET.SubElement(lg, f"{{{NS}}}stop", {"offset": "1", "stop-color": "#38bdf8"})
    t1 = ET.SubElement(g, f"{{{NS}}}text", {"x": "1200", "y": "205", "font-size": "92", "font-weight": "800", "fill": "url(#num)", "letter-spacing": "-2"})
    t1.text = f"{total:,}"
    t2 = ET.SubElement(g, f"{{{NS}}}text", {"x": "1200", "y": "250", "font-size": "26", "fill": "#7dd3fc"})
    t2.text = "contributions in the last year"
    t3 = ET.SubElement(g, f"{{{NS}}}text", {"x": "1200", "y": "285", "font-size": "20", "fill": "#64748b"})
    t3.text = "one block per day of building Zikui AI"
root.set("viewBox", "0 95 1240 745")
root.set("width", "1240")
root.set("height", "745")
DST.write_text(ET.tostring(root, encoding="unicode"))
print("wrote", DST, DST.stat().st_size, "bytes")
