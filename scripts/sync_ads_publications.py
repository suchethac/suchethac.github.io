#!/usr/bin/env python3
"""Sync curated ADS papers into the site bibliography and news page."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = Path(__file__).with_name("ads_publications.json")
ADS_API = "https://api.adsabs.harvard.edu/v1"
MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}
JOURNAL_NAMES = {
    "JAVSO": "JAAVSO",
    "PASJ": "PASJ",
    "MNRAS": "MNRAS",
    "ApJ": "ApJ",
    "ApJS": "ApJS",
    "Entrp": "Entropy",
}
ENTRY_RE = re.compile(r"@(?:article|inproceedings|incollection|book|phdthesis|mastersthesis|techreport|misc|unpublished)\s*\{", re.IGNORECASE)
BRACE_VALUE = r"\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}"
FIELD_RE = re.compile(
    rf"(?P<name>[A-Za-z]+)\s*=\s*(?P<value>{BRACE_VALUE}|\"[^\"]*\"|[^,\n]+)",
    re.MULTILINE,
)


@dataclass
class SyncResult:
    bib_text: str
    news_text: str
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    upgraded: list[str] = field(default_factory=list)


def load_config(path: Path = CONFIG_PATH) -> dict:
    return json.loads(path.read_text())


def split_bib(text: str) -> tuple[str, list[str]]:
    matches = list(ENTRY_RE.finditer(text))
    if not matches:
        return text, []
    preamble = text[: matches[0].start()]
    entries = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        entries.append(text[match.start() : end].strip() + "\n")
    return preamble, entries


def entry_key(entry: str) -> str:
    match = re.match(r"@\w+\s*\{\s*([^,]+),", entry)
    if not match:
        raise ValueError(f"Could not read BibTeX key from: {entry[:80]!r}")
    return match.group(1).strip()


def entry_fields(entry: str) -> dict[str, str]:
    fields = {}
    for match in FIELD_RE.finditer(entry):
        raw = match.group("value").strip().rstrip(",")
        quoted = raw[:1] in "\"'" and raw[-1:] in "\"'"
        if raw[:1] in "{\"" and raw[-1:] in "}\"":
            raw = raw[1:-1]
        if quoted and raw[:1] == "{" and raw[-1:] == "}":
            raw = raw[1:-1]
        fields[match.group("name").lower()] = raw.strip()
    return fields


def replace_field(entry: str, name: str, value: str) -> str:
    pattern = re.compile(
        rf"^(\s*{name}\s*=\s*)({BRACE_VALUE}|\"[^\"]*\")",
        re.IGNORECASE | re.MULTILINE,
    )
    if pattern.search(entry):
        def rewritten(match: re.Match[str]) -> str:
            if name.lower() == "title":
                return f'{match.group(1)}"{{{value}}}"'
            return f"{match.group(1)}{{{value}}}"

        return pattern.sub(rewritten, entry, count=1)
    body = entry.rstrip()
    if body.endswith("}"):
        body = body[:-1].rstrip()
    if not body.endswith(","):
        body += ","
    return body + f"\n       {name} = {{{value}}}\n}}\n"


def normalize_author(entry: str, last_name: str, first_name: str) -> str:
    fields = entry_fields(entry)
    author = fields.get("author")
    if not author:
        return entry
    parts = [part.strip() for part in re.split(r"\s+and\s+", author) if part.strip()]
    updated = []
    for part in parts:
        if re.search(rf"\b{re.escape(last_name)}\b", part, re.IGNORECASE):
            updated.append(f"{{{last_name}}}, {first_name}")
        else:
            updated.append(part)
    return replace_field(entry, "author", " and ".join(updated))


def author_position(entry: str, last_name: str) -> int | None:
    author = entry_fields(entry).get("author", "")
    parts = [part.strip() for part in re.split(r"\s+and\s+", author) if part.strip()]
    for index, part in enumerate(parts, start=1):
        if re.search(rf"\b{re.escape(last_name)}\b", part, re.IGNORECASE):
            return index
    return None


def star_title(entry: str) -> str:
    title = entry_fields(entry).get("title", "")
    if title.startswith("*"):
        return entry
    return replace_field(entry, "title", f"*{title}")


def title_is_starred(entry: str) -> bool:
    return entry_fields(entry).get("title", "").startswith("*")


def rewrite_ads_url(entry: str) -> str:
    return entry.replace("https://scixplorer.org/abs/", "https://ui.adsabs.harvard.edu/abs/")


def ensure_arxiv_doi(entry: str) -> str:
    fields = entry_fields(entry)
    eprint = fields.get("eprint")
    if eprint and not fields.get("doi"):
        return replace_field(entry, "doi", f"10.48550/arXiv.{eprint}")
    return entry


def prepare_entry(entry: str, config: dict, starred: bool) -> str:
    prepared = rewrite_ads_url(entry.strip()) + "\n"
    prepared = normalize_author(prepared, config["author_last_name"], config["author_first_name"])
    prepared = ensure_arxiv_doi(prepared)
    if starred:
        prepared = star_title(prepared)
    return prepared


def is_excluded(doc: dict, config: dict, bibcode: str | None = None) -> bool:
    code = bibcode or doc.get("bibcode", "")
    if code in config["exclude_bibcodes"]:
        return True
    stems = doc.get("bibstem") or []
    if isinstance(stems, str):
        stems = [stems]
    if any(stem in config["exclude_bibstems"] for stem in stems) or "AAS" in code:
        return True
    doctype = (doc.get("doctype") or "").lower()
    return doctype in config["exclude_doctypes"]


def entry_excluded(entry: str, config: dict) -> bool:
    code = entry_key(entry)
    fake_doc = {"bibcode": code, "doctype": "inproceedings" if entry.lstrip().upper().startswith("@INPROCEEDINGS") else "article"}
    if code in config["exclude_bibcodes"] or "AAS" in code:
        return True
    return is_excluded(fake_doc, config, code)


def identifiers(entry: str, doc: dict | None = None) -> set[str]:
    fields = entry_fields(entry)
    found = {entry_key(entry)}
    if fields.get("eprint"):
        found.add(fields["eprint"].lower())
    if fields.get("doi"):
        found.add(fields["doi"].lower())
    if doc:
        found.add(doc.get("bibcode", ""))
        for item in doc.get("identifier") or []:
            found.add(str(item).lower().removeprefix("arxiv:"))
        for item in doc.get("doi") or []:
            found.add(str(item).lower())
    return {item for item in found if item}


def find_existing(entries: list[str], doc: dict, bibtex: str) -> str | None:
    wanted = identifiers(bibtex, doc)
    for entry in entries:
        if identifiers(entry) & wanted:
            return entry_key(entry)
    return None


def is_preprint(entry: str, doc: dict | None = None) -> bool:
    fields = entry_fields(entry)
    journal = fields.get("journal", "").lower()
    code = entry_key(entry)
    if "arxiv" in code.lower() or "arxiv" in journal:
        return True
    if doc and (doc.get("doctype") == "eprint" or "arXiv" in (doc.get("bibstem") or [])):
        return True
    return False


def sort_key(entry: str) -> tuple[int, int]:
    fields = entry_fields(entry)
    year = int(fields.get("year") or 0)
    month = MONTHS.get((fields.get("month") or "").lower()[:3], 0)
    return year, month


def insert_entry(entries: list[str], new_entry: str) -> list[str]:
    key = sort_key(new_entry)
    for index, entry in enumerate(entries):
        if sort_key(entry) < key:
            return entries[:index] + [new_entry] + entries[index:]
    return entries + [new_entry]


def render_bib(preamble: str, entries: list[str]) -> str:
    body = "\n".join(entry.strip() + "\n" for entry in entries)
    text = preamble.rstrip() + "\n\n" + body
    return text if text.endswith("\n") else text + "\n"


def journal_label(entry: str, doc: dict) -> str:
    stems = doc.get("bibstem") or []
    if isinstance(stems, str):
        stems = [stems]
    for stem in stems:
        if stem in JOURNAL_NAMES:
            return JOURNAL_NAMES[stem]
    journal = entry_fields(entry).get("journal", "the journal")
    return journal.strip("\\")


def news_line(entry: str, doc: dict, date: str) -> str:
    fields = entry_fields(entry)
    title = fields.get("title", "").lstrip("*")
    eprint = fields.get("eprint")
    doi = fields.get("doi")
    if eprint:
        link = f"[arxiv:{eprint}](https://arxiv.org/abs/{eprint})"
    elif doi:
        link = f"[doi:{doi}](https://doi.org/{doi})"
    else:
        link = f"[ADS]({fields.get('adsurl', '')})"
    if is_preprint(entry, doc):
        return f'- **{date}** New arXiv preprint: "_{title}_" {link}'
    return f'- **{date}** New paper: "_{title}_", published in {journal_label(entry, doc)}. {link}'


def news_has_paper(news: str, entry: str) -> bool:
    fields = entry_fields(entry)
    needles = [fields.get("eprint"), fields.get("doi"), entry_key(entry)]
    return any(needle and needle in news for needle in needles)


def insert_news(news: str, line: str) -> str:
    if line in news:
        return news
    matched = re.search(r"\*\*(\d{4}/\d{2}/\d{2})\*\*", line)
    if not matched:
        raise ValueError(f"News line is missing a YYYY/MM/DD date: {line}")
    date = matched.group(1)
    lines = news.splitlines(keepends=True)
    insert_at = len(lines)
    for index, current in enumerate(lines):
        match = re.match(r"- \*\*(\d{4}/\d{2}/\d{2})\*\*", current)
        if match and match.group(1) < date:
            insert_at = index
            break
        if match:
            insert_at = index + 1
            while insert_at < len(lines) and lines[insert_at].strip() == "":
                insert_at += 1
    block = line + "\n"
    if insert_at < len(lines) and lines[insert_at].strip() != "":
        block += "\n"
    elif insert_at > 0 and lines[insert_at - 1].strip() != "":
        block = "\n" + block
    lines.insert(insert_at, block)
    return "".join(lines)


def plan_sync(bib_text: str, news_text: str, docs: list[dict], bibtex: dict[str, str], dates: dict[str, str] | None = None, config: dict | None = None) -> SyncResult:
    config = config or load_config()
    dates = dates or {}
    preamble, entries = split_bib(bib_text)
    result = SyncResult(bib_text=bib_text, news_text=news_text)

    kept = []
    for entry in entries:
        if entry_excluded(entry, config):
            result.removed.append(entry_key(entry))
        else:
            kept.append(entry)
    entries = kept

    for doc in docs:
        code = doc["bibcode"]
        if is_excluded(doc, config) or code not in bibtex:
            continue
        raw = bibtex[code]
        existing_key = find_existing(entries, doc, raw)
        prepared_star = (author_position(normalize_author(raw, config["author_last_name"], config["author_first_name"]), config["author_last_name"]) or 99) <= 2
        if existing_key is None:
            prepared = prepare_entry(raw, config, prepared_star)
            entries = insert_entry(entries, prepared)
            result.added.append(code)
            date = dates.get(code) or fallback_date(prepared, doc)
            if not news_has_paper(news_text, prepared):
                news_text = insert_news(news_text, news_line(prepared, doc, date))
            continue

        existing = next(entry for entry in entries if entry_key(entry) == existing_key)
        if existing_key != code and is_preprint(existing) and not is_preprint(raw, doc):
            prepared = prepare_entry(raw, config, title_is_starred(existing) or prepared_star)
            entries = [prepared if entry_key(entry) == existing_key else entry for entry in entries]
            result.upgraded.append(code)
            date = dates.get(code) or fallback_date(prepared, doc)
            if f"published in {journal_label(prepared, doc)}" not in news_text or not news_has_paper(news_text, prepared):
                news_text = insert_news(news_text, news_line(prepared, doc, date))

    result.news_text = news_text if news_text.endswith("\n") else news_text + "\n"
    if result.added or result.removed or result.upgraded:
        result.bib_text = render_bib(preamble, entries)
    else:
        result.bib_text = bib_text
        if result.news_text == news_text or result.news_text == news_text + "\n":
            result.news_text = news_text
    return result


def fallback_date(entry: str, doc: dict) -> str:
    pubdate = doc.get("pubdate") or ""
    match = re.match(r"(\d{4})-(\d{2})-(\d{2})", pubdate)
    if match and match.group(3) != "00":
        return f"{match.group(1)}/{match.group(2)}/{match.group(3)}"
    fields = entry_fields(entry)
    year = fields.get("year") or (match.group(1) if match else "1970")
    month = MONTHS.get((fields.get("month") or "").lower()[:3])
    if month is None and match and match.group(2) != "00":
        month = int(match.group(2))
    return f"{int(year):04d}/{(month or 1):02d}/01"


def ads_request(path: str, token: str, payload: dict | None = None) -> dict:
    url = f"{ADS_API}/{path}"
    headers = {"Authorization": f"Bearer {token}"}
    data = None
    method = "GET"
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
        method = "POST"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"ADS request failed with HTTP {error.code}: {detail}") from error


def fetch_ads(token: str, config: dict) -> tuple[list[dict], dict[str, str]]:
    docs = []
    start = 0
    while True:
        params = urllib.parse.urlencode(
            {
                "q": config["query"],
                "fl": "bibcode,title,author,year,pub,doi,identifier,doctype,bibstem,pubdate",
                "rows": 100,
                "start": start,
                "sort": "date desc",
            }
        )
        payload = ads_request(f"search/query?{params}", token)
        batch = payload["response"]["docs"]
        docs.extend(batch)
        start += len(batch)
        if start >= payload["response"]["numFound"] or not batch:
            break
    bibtex = {}
    codes = [doc["bibcode"] for doc in docs if not is_excluded(doc, config)]
    for index in range(0, len(codes), 25):
        exported = ads_request("export/bibtex", token, {"bibcode": codes[index : index + 25]})["export"]
        _, entries = split_bib(exported)
        for entry in entries:
            bibtex[entry_key(entry)] = entry
    return docs, bibtex


def arxiv_date(eprint: str) -> str | None:
    if not re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?", eprint):
        return None
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"id_list": eprint})
    with urllib.request.urlopen(url, timeout=30) as response:
        root = ET.fromstring(response.read())
    published = root.find("{http://www.w3.org/2005/Atom}entry/{http://www.w3.org/2005/Atom}published")
    if published is None or not published.text:
        return None
    year, month, day = published.text[:10].split("-")
    return f"{year}/{month}/{day}"


def crossref_date(doi: str) -> str | None:
    if doi.lower().startswith("10.48550/arxiv.") or not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
        return None
    url = "https://api.crossref.org/works/" + urllib.parse.quote(doi)
    request = urllib.request.Request(url, headers={"User-Agent": "suchethac.github.io publication sync"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            message = json.loads(response.read().decode())["message"]
    except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError):
        return None
    for key in ("published-online", "published-print", "published", "issued"):
        parts = (message.get(key) or {}).get("date-parts") or []
        if parts and len(parts[0]) == 3:
            year, month, day = parts[0]
            return f"{year:04d}/{month:02d}/{day:02d}"
    return None


def resolve_dates(docs: list[dict], bibtex: dict[str, str]) -> dict[str, str]:
    dates = {}
    for doc in docs:
        code = doc["bibcode"]
        entry = bibtex.get(code)
        if not entry:
            continue
        fields = entry_fields(entry)
        chosen = None
        if is_preprint(entry, doc) and fields.get("eprint"):
            try:
                chosen = arxiv_date(fields["eprint"])
            except (urllib.error.URLError, TimeoutError, ET.ParseError):
                chosen = None
        if chosen is None and fields.get("doi"):
            chosen = crossref_date(fields["doi"])
        dates[code] = chosen or fallback_date(entry, doc)
    return dates


def load_fixture(path: Path) -> tuple[list[dict], dict[str, str], dict[str, str]]:
    payload = json.loads(path.read_text())
    return payload["docs"], payload["bibtex"], payload.get("dates") or {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Write bibliography and news changes")
    parser.add_argument("--bib", type=Path, default=ROOT / "_bibliography" / "papers.bib")
    parser.add_argument("--news", type=Path, default=ROOT / "_pages" / "news.md")
    parser.add_argument("--fixture", type=Path, help="Offline ADS snapshot with docs, bibtex, and optional dates")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    args = parser.parse_args(argv)

    config = load_config(args.config)
    if args.fixture:
        docs, bibtex, dates = load_fixture(args.fixture)
        if not dates:
            dates = resolve_dates(docs, bibtex)
    else:
        token = os.environ.get("ADS_API_TOKEN") or os.environ.get("ADS_DEV_KEY")
        if not token:
            print("Set ADS_API_TOKEN to query NASA ADS.", file=sys.stderr)
            return 2
        docs, bibtex = fetch_ads(token, config)
        dates = resolve_dates(docs, bibtex)

    bib_orig = args.bib.read_text()
    news_orig = args.news.read_text()
    result = plan_sync(bib_orig, news_orig, docs, bibtex, dates=dates, config=config)
    print(f"added: {', '.join(result.added) or 'none'}")
    print(f"removed: {', '.join(result.removed) or 'none'}")
    print(f"upgraded: {', '.join(result.upgraded) or 'none'}")
    if args.write:
        args.bib.write_text(result.bib_text)
        args.news.write_text(result.news_text)
        print(f"wrote {args.bib} and {args.news}")
    elif result.bib_text != bib_orig or result.news_text != news_orig:
        print("dry run: files would change; rerun with --write to apply")
    else:
        print("dry run: already up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
