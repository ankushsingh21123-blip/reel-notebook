# Reel Notebook

Turn a folder of saved Instagram links into a printable reading list. Search by creator or shortcode, click a link to revisit it, and annotate what you learned. Compare multiple exports without losing track of repeated or malformed rows.

Runs locally with Python and ReportLab. Generation needs no account, API key, server or network connection. Only opening a link contacts Instagram.

![Synthetic reading list with six searchable entries and evidence labels](examples/preview.png)

[Read the illustrated guide and download the sample PDF](https://ankushsingh21123-blip.github.io/reel-notebook/)

## Try a sample

Use Python 3.11 or later. In a fresh virtual environment, run these commands from the repository root.

```sh
python -m pip install -r requirements.txt
python scripts/reel_notebook.py examples/saves.json --notes examples/notes.json --out demo
```

Open `demo/index.pdf` and search for `sketch`. The eight fictional entries produce six unique links, one repeat and one rejected row. The example links are placeholders.

## Index your saves

Select a saved-posts JSON file from an extracted Instagram export, or prepare a UTF-8 text file with one direct link per line. You can combine several files in one command. Use a new output folder for each run to preserve earlier work.

```sh
python scripts/reel_notebook.py saved_posts.json more.txt --out review
```

| File | What you get |
| --- | --- |
| `index.pdf` | Six clickable entries per page. Search names, URLs and notes in a PDF viewer. |
| `ledger.json` | Every appearance with source and row numbers, latest saved date in UTC when available, rejected rows and reasons. |
| `notes.json` | A starting point for annotations keyed by shortcode. |

The source number is the position of each file on the command line. Rows are numbered from one. Blank text lines are ignored but line numbers are preserved. Rejected rows have no raw URL in the ledger. Reconcile totals by adding unique links, repeated entries and rejected rows. Exit status 1 means no valid links were found. Status 2 indicates invalid arguments or input errors.

### What changed since my last export?

After creating `demo` above, compare it with a second fictional export.

```sh
python scripts/reel_notebook.py examples/later.txt --previous demo --out next-review
```

[Open the comparison PDF](docs/comparison.pdf). Three links carry their earlier notes and three have a **NEW** label. The private `changes.json` lists three groups of case-sensitive shortcodes. **New** and **retained** follow the new file's order. **Absent** follows the earlier file's order. Absence can mean that the export was incomplete.

For your own files, point `--previous` at the earlier output folder containing both `ledger.json` and `notes.json`. Each comparison uses just that folder. Keep older folders to retain annotations for links that disappear. Choose one of `--previous`, `--notes` or `--links-only`. Duplicate keys in notes will stop the build so you can resolve them.

### Add notes after reviewing a post

Edit a record in `review/notes.json`. Each note supports 1–100 printable ASCII characters using the built-in PDF fonts. Choose the evidence you actually checked from `unreviewed`, `caption`, `visuals`, `audio` or `audio + visuals`.

```json
{
  "DEMO_bread02": {
    "basis": "caption",
    "note": "Check the flour ratio against the original recipe."
  }
}
```

```sh
python scripts/reel_notebook.py saved_posts.json more.txt --notes review/notes.json --out annotated
```

A mismatched note ID stops the build so you can check the input set. The script does not fetch media, read captions or validate claims. Review labels are supplied by the reader.

### Print a handout

```sh
python scripts/reel_notebook.py saved_posts.json --links-only --out handout
```

This removes creators, timestamps, per-link counts and notes from the PDF. The PDF still reveals which links you saved and the overall totals. Review it before sharing. Keep both JSON outputs and your original exports private.

## Supported inputs

- JSON with `saved_saved_media` records, using `string_map_data` → `Saved on` → `href` and optional Unix timestamps in seconds. A localized metadata field works when it holds the only link. A title resembling an Instagram handle is shown as the creator.
- JSON arrays of URL strings or objects containing `href`, plus optional `title` and `timestamp`.
- Direct HTTP or HTTPS links on `instagram.com`, `www.instagram.com` and `m.instagram.com` under `/p/`, `/reel/`, `/reels/` and `/tv/`. Redirects, alternate hosts and unsupported paths are rejected.
- Links are normalized to HTTPS and stripped of query strings and fragments. The case-sensitive shortcode groups repeated posts across routes. The first route and first usable creator are retained.

Only synthetic fixtures have been tested. Other export layouts may need adaptation. A supported URL shape does not establish that a post exists, is public or can still be viewed.

## Use as a skill

Place the repository folder named `reel-notebook` in a skill directory supported by your agent. Keep `SKILL.md` and `scripts/` together and install the runtime dependency in the Python environment used by the agent. Try asking it to make a links-only PDF from the example and explain the rejected row.

## Reproduce the checks

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python scripts/benchmark.py
```

The benchmark generates 1,000 rows, including 100 duplicates. It times parsing and writing the 150-page PDF and both JSON files, excluding import time and fixture setup. A Windows run on Python 3.14.1 with ReportLab 5.1.3 took a median of **0.773 seconds** across three builds. Timing varies with the machine. Tests reopen PDFs using pypdf to inspect text, page counts and link targets.

## Credits

[Karakeep](https://github.com/karakeep-app/karakeep) and [ArchiveBox](https://github.com/ArchiveBox/ArchiveBox) informed the search and local archive workflow. [Reel Watcher](https://github.com/jakeb144/reel-watcher) documents the saved-post JSON shape used for the synthetic example. This implementation and its fixtures were written independently. [ReportLab](https://www.reportlab.com/) writes PDFs and [pypdf](https://github.com/py-pdf/pypdf) checks them in tests.

MIT license. Instagram is a trademark of its owner. This project is independent.
