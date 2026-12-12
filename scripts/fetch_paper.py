"""Fetch the DCLDE 2027 dataset paper and split it into plain-text pieces for Part 1 (table extraction).

Palmer et al. (2025), "A Public Dataset of Annotated Orcinus orca Acoustic Signals for Detection and
Ecotype Classification", Scientific Data 12, doi:10.1038/s41597-025-05281-5, CC BY 4.0.

nature.com answers scripts with a bot challenge, so the full text comes from the Europe PMC REST API
(the open-access JATS XML of PMC12229703), which is meant for programmatic access.

Writes to data/paper/:
  article.xml        raw JATS XML (not in git)
  providers.json     one entry per data provider: heading, intro, Deployment / Processing / Annotation text
  context.json       the other sections (Data Records, Technical Validation, DFO intro, ...)
  table1.csv         Table 1 (deployment summary), provider and location filled down
  table2.csv         Table 2 (annotation counts per class and ecotype)

Run: python scripts/fetch_paper.py [--offline]   (--offline re-parses an existing article.xml)
"""
import csv
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "paper"
PMCID = "PMC12229703"
URL = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{PMCID}/fullTextXML"
SUBSECTIONS = ("Deployment", "Processing", "Annotation")


def text(el) -> str:
    """Plain text of an element without citation markers, whitespace collapsed, Unicode minus -> '-'."""
    parts = [el.text or ""]
    for child in el:
        if not (child.tag == "xref" and child.get("ref-type") == "bibr"):
            parts.append(text(child))
        parts.append(child.tail or "")
    return " ".join("".join(parts).replace("−", "-").replace(" ", " ").split())


def paragraphs(sec) -> str:
    """All paragraph text of a section, including nested sections (their titles become short headers)."""
    chunks = [text(p) for p in sec.findall("p")]
    for sub in sec.findall("sec"):
        chunks.append(f"[{text(sub.find('title'))}] {paragraphs(sub)}")
    return "\n".join(c for c in chunks if c)


def table_rows(table_wrap) -> list[list[str]]:
    """Expand a JATS/HTML table (rowspan/colspan aware) into a rectangular list of rows."""
    grid, pending = [], {}  # pending[(row, col)] = text carried down by a rowspan
    for r, tr in enumerate(table_wrap.iter("tr")):
        row, c = [], 0
        for cell in tr:
            while (r, c) in pending:
                row.append(pending.pop((r, c))); c += 1
            value = text(cell)
            for dc in range(int(cell.get("colspan", 1))):
                row.append(value)
                for dr in range(1, int(cell.get("rowspan", 1))):
                    pending[(r + dr, c + dc)] = value
            c += int(cell.get("colspan", 1))
        while (r, c) in pending:
            row.append(pending.pop((r, c))); c += 1
        grid.append(row)
    return grid


def save_table(table_wrap, path: Path, n_header: int, fill_down: int) -> None:
    rows = table_rows(table_wrap)
    header_rows, body = rows[:n_header], rows[n_header:]
    header = [" ".join(dict.fromkeys(h[i] for h in header_rows if h[i])) for i in range(len(header_rows[-1]))]
    last = [""] * fill_down
    for row in body:  # empty provider / location cells mean "same as above"
        for i in range(fill_down):
            row[i] = row[i] or last[i]
        last = row[:fill_down]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(body)
    print(f"{path.name}: {len(body)} rows, columns {header}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    xml_path = OUT / "article.xml"
    if "--offline" not in sys.argv:
        req = urllib.request.Request(URL, headers={"User-Agent": "dclde-agent-homework/0.1 (research script)"})
        xml_path.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    root = ET.parse(xml_path).getroot()
    body = root.find("body")

    providers, context = [], {}
    for sec in body.findall("sec"):
        title = text(sec.find("title"))
        if title != "Methods":
            context[title] = paragraphs(sec)
            continue
        context["Methods (intro)"] = "\n".join(text(p) for p in sec.findall("p"))
        for prov in sec.findall("sec"):
            heading = text(prov.find("title"))
            entry = {"heading": heading, "intro": "\n".join(text(p) for p in prov.findall("p"))}
            for sub in prov.findall("sec"):
                name = text(sub.find("title"))
                entry[name if name in SUBSECTIONS else f"[{name}]"] = paragraphs(sub)
            if not any(k in entry for k in SUBSECTIONS):  # umbrella heading (e.g. DFO) without its own data
                context[f"{heading} (intro)"] = entry["intro"]
                continue
            providers.append(entry)
    (OUT / "providers.json").write_text(json.dumps(providers, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "context.json").write_text(json.dumps(context, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"providers.json: {len(providers)} provider sections; context.json: {list(context)}")

    tables = {text(tw.find("label")): tw for tw in root.iter("table-wrap")}
    save_table(tables["Table 1"], OUT / "table1.csv", n_header=1, fill_down=2)
    save_table(tables["Table 2"], OUT / "table2.csv", n_header=2, fill_down=1)
    (OUT / "table1_caption.txt").write_text(text(tables["Table 1"].find("caption")), encoding="utf-8")


if __name__ == "__main__":
    main()
