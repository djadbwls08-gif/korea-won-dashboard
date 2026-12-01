#!/usr/bin/env python3
"""Inject data/series.json, data/verification.json and the refresh log into
site/template.html and write docs/index.html (served by GitHub Pages)."""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(path, default=None):
    p = os.path.join(ROOT, path)
    if not os.path.exists(p):
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def js(obj):
    # Safe to embed inside <script>: no "</" sequences can close the tag.
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def main():
    data = load("data/series.json")
    verify = load("data/verification.json")
    log = None
    lp = os.path.join(ROOT, "logs", "refresh_log.csv")
    if os.path.exists(lp):
        with open(lp, encoding="utf-8") as f:
            log = list(csv.reader(f))
    html = open(os.path.join(ROOT, "site", "template.html"), encoding="utf-8").read()
    html = (html.replace("/*__DATA__*/null", js(data))
                .replace("/*__VERIFY__*/null", js(verify))
                .replace("/*__LOG__*/null", js(log)))
    os.makedirs(os.path.join(ROOT, "docs"), exist_ok=True)
    out = os.path.join(ROOT, "docs", "index.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    open(os.path.join(ROOT, "docs", ".nojekyll"), "w").close()
    print(f"wrote {out} ({len(html) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
