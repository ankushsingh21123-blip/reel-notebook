"""Turn saved Instagram links into a searchable PDF and local audit trail."""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com"}
ROUTES = {"reel": "Reel", "p": "Post", "tv": "TV"}
BASIS = ("unreviewed", "caption", "visuals", "audio", "audio + visuals")
BLANK = {"basis": "unreviewed", "note": "Add a note after checking this link."}


def parse_url(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing link")
    value = value.strip()
    if re.search(r"[\x00-\x20\x7f\\]", value):
        raise ValueError("invalid characters")
    try:
        url = urlsplit(value)
    except ValueError:
        raise ValueError("invalid URL") from None
    if url.scheme not in ("http", "https") or url.netloc.lower() not in HOSTS:
        raise ValueError("unsupported origin")
    match = re.fullmatch(r"/(reels?|p|tv)/([A-Za-z0-9_-]{1,64})/?", url.path)
    if not match:
        raise ValueError("unsupported path")
    kind, code = match.groups()
    return ("reel" if kind == "reels" else kind), code


def entries(path):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".txt":
        return ((i, line) for i, line in enumerate(text.splitlines(), 1) if line.strip())
    if path.suffix.lower() != ".json":
        raise ValueError("expected .txt or .json input")
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("saved_saved_media")
    if not isinstance(data, list):
        raise ValueError("expected saved_saved_media or a list of links")
    return enumerate(data, 1)


def fields(row):
    if isinstance(row, str):
        return row, "", None
    if not isinstance(row, dict):
        raise ValueError("unsupported entry")
    save = row
    if "string_map_data" in row:
        metadata = row["string_map_data"]
        if not isinstance(metadata, dict):
            raise ValueError("invalid metadata")
        save = metadata.get("Saved on")
        if save is None:
            # Allow a localized key when there is just one possible link.
            choices = [v for v in metadata.values() if isinstance(v, dict) and v.get("href")]
            if len(choices) != 1:
                raise ValueError("missing or ambiguous save")
            save = choices[0]
        if not isinstance(save, dict):
            raise ValueError("invalid save")
    title = row.get("title")
    creator = title if isinstance(title, str) and re.fullmatch(r"[a-zA-Z0-9._]{1,30}", title) else ""
    return save.get("href"), creator, save.get("timestamp")


def saved_day(timestamp):
    if type(timestamp) is int and 0 <= timestamp <= 253402300799:
        try:
            return datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat()
        except (ValueError, OSError, OverflowError):
            pass
    return None


def collect(paths):
    items, errors, count = {}, [], 0
    for source, path in enumerate(paths, 1):
        for row, entry in entries(path):
            count += 1
            ref = {"source": source, "row": row}
            try:
                raw, creator, stamp = fields(entry)
                kind, code = parse_url(raw)
            except ValueError as exc:
                errors.append({**ref, "reason": str(exc)})
                continue
            item = items.setdefault(code, {
                "url": f"https://www.instagram.com/{kind}/{code}/",
                "creator": "", "latest_save_utc": None, "appearances": [],
            })
            item["creator"] = item["creator"] or creator
            day = saved_day(stamp)
            if day and day > (item["latest_save_utc"] or ""):
                item["latest_save_utc"] = day
            item["appearances"].append(ref)
    return {"inputs": count, "duplicates": count - len(errors) - len(items),
            "items": items, "rejected": errors}


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key in the previous ledger or notes")
        result[key] = value
    return result


def compare(previous, items):
    ledger = json.loads((previous/"ledger.json").read_text(encoding="utf-8-sig"),
                        object_pairs_hook=unique_fields)
    old = ledger.get("items") if isinstance(ledger, dict) else None
    if not isinstance(old, dict):
        raise ValueError("expected items in the previous ledger")
    for code, item in old.items():
        if not isinstance(item, dict) or parse_url(item.get("url"))[1] != code:
            raise ValueError("invalid link in the previous ledger")
    prior = load_notes(previous/"notes.json", old)
    changes = {
        "new": [key for key in items if key not in old],
        "retained": [key for key in items if key in old],
        "absent": [key for key in old if key not in items],
    }
    return {key: prior[key] for key in changes["retained"] if key in prior}, changes


def load_notes(path, items):
    if not path:
        return {}
    notes = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    if not isinstance(notes, dict):
        raise ValueError("notes must be keyed by shortcode")
    for key, value in notes.items():
        if key not in items:
            raise ValueError("a note has no matching link in this run")
        if not isinstance(value, dict) or set(value) != {"basis", "note"}:
            raise ValueError("each note needs a basis and note field")
        if value["basis"] not in BASIS:
            raise ValueError("unrecognized evidence label")
        note = value["note"]
        if not isinstance(note, str) or not re.fullmatch(r"[ -~]{1,100}", note):
            raise ValueError("use 1 to 100 printable ASCII characters per note")
    return notes


def render(report, notes, target, links_only=False, new_codes=frozenset()):
    width, height = A4
    pdf = Canvas(str(target), pagesize=A4, invariant=1)
    pdf.setTitle("Reel Notebook")
    pdf.setAuthor("Reel Notebook")
    ink, mint, slate, rule = "#172E36", "#006B5B", "#465F68", "#C9D5D7"
    items = list(report["items"].items())
    pages = max(1, (len(items) + 5) // 6)

    def text(x, y, value, size=10, font="Helvetica", color=ink, right=False):
        pdf.setFillColor(HexColor(color))
        pdf.setFont(font, size)
        draw = pdf.drawRightString if right else pdf.drawString
        draw(x, height-y, value)

    def line(y, color=rule):
        pdf.setStrokeColor(HexColor(color))
        pdf.setLineWidth(0.6)
        pdf.line(42, height-y, width-42, height-y)

    for page in range(pages):
        text(42, 44, "REEL NOTEBOOK    /    INSTAGRAM", 9, "Helvetica-Bold", mint)
        text(width-42, 44, f"{page + 1:02}   /   {pages:02}", 10, "Courier", slate, True)
        text(42, 90, "Saved links", 36, "Times-Bold")
        text(width-42, 89, "LINKS ONLY" if links_only else "PERSONAL INDEX",
             9, "Helvetica-Bold", slate, True)
        line(108, ink)
        text(42, 132, f'{len(items):,} unique     /     {report["inputs"]:,} received     /     '
             f'{report["duplicates"]:,} repeated     /     {len(report["rejected"]):,} rejected',
             11, "Helvetica-Bold")
        line(150)
        start = page * 6
        if not items:
            text(42, 203, "No supported links. Check ledger.json for row numbers.", 12)
        for idx, (code, item) in enumerate(items[start:start+6]):
            y = 178 + idx*100
            url = item["url"]
            text(42, y, f"{start + idx + 1:03}", 10, "Courier", slate)
            if code in new_codes and not links_only:
                text(42, y+22, "NEW", 8, "Helvetica-Bold", mint)
            title = ROUTES[url.split("/")[3]]
            meta = []
            if not links_only:
                if item["creator"]:
                    title += "   /   @" + item["creator"]
                if item["latest_save_utc"]:
                    meta.append(item["latest_save_utc"])
                if len(item["appearances"]) > 1:
                    meta.append(f'{len(item["appearances"])} entries')
            text(87, y, title, 13, "Helvetica-Bold")
            text(width-42, y, "   |   ".join(meta), 9, "Helvetica", slate, True)
            size = min(11, (width-130)/(0.6*len(url)))
            text(87, y+23, url, size, "Courier-Bold", mint)
            pdf.linkURL(url, (87, height-y-28, 87+0.6*size*len(url), height-y-10))
            if links_only:
                summary = "Notes   __________________________________________________________"
            else:
                record = notes.get(code, BLANK)
                summary = f'[{record["basis"]}]  {record["note"]}'
            if pdf.stringWidth(summary, "Helvetica", 10) > width-130:
                text(87, y+42, summary[:60], 8, "Helvetica", slate)
                text(87, y+55, summary[60:], 8, "Helvetica", slate)
            else:
                text(87, y+47, summary, 10, "Helvetica", slate)
            line(y+72)
        text(42, 781, "Open a green link to revisit the original. Availability may change.",
             10, "Helvetica-Bold", mint)
        foot = ("Review all links before sharing." if links_only else
                "Dates show the latest recorded save in UTC. Review labels come from your notes.")
        text(42, 800, foot, 9, "Helvetica", slate)
        pdf.showPage()
    pdf.save()


def build(paths, out, notes_path=None, links_only=False, previous=None):
    if previous is not None and (notes_path is not None or links_only):
        raise ValueError("use --previous on its own, without --notes or --links-only")
    report = collect(paths)
    changes = None
    if previous is not None:
        notes, changes = compare(previous, report["items"])
    else:
        notes = load_notes(notes_path, report["items"])
    out.mkdir(parents=True, exist_ok=False)
    render(report, notes, out/"index.pdf", links_only, set(changes["new"]) if changes else set())
    if changes:
        (out/"changes.json").write_text(json.dumps(changes, indent=2) + "\n", encoding="utf-8")
    for name, data in [("ledger.json", report), ("notes.json", {
        code: notes.get(code, BLANK) for code in report["items"]
    })]:
        (out/name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path, help="saved posts JSON or TXT links")
    parser.add_argument("--out", required=True, type=Path, help="a new output directory")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--notes", type=Path, help="notes.json from an earlier run")
    options.add_argument("--previous", type=Path, help="compare with an earlier output folder and keep matching notes")
    options.add_argument("--links-only", action="store_true", help="omit personal metadata in PDF")
    args = parser.parse_args()
    try:
        report = build(args.inputs, args.out, args.notes, args.links_only, args.previous)
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))
    print(f'{len(report["items"])} unique, {report["duplicates"]} repeated, '
          f'{len(report["rejected"])} rejected. Keep ledger.json and notes.json private.')
    if args.previous:
        print("See changes.json for new, retained and absent shortcodes. Keep this file private too.")
    return 0 if report["items"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
