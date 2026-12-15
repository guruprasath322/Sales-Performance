import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import load_workbook
from pypdf import PdfReader


def input_path(folder, *names):
    for name in names:
        path = folder / name
        if path.is_file():
            return path
    raise FileNotFoundError(f"No matching input in {folder}. Expected one of {', '.join(names)}.")


def playbook_path(folder):
    return input_path(folder, "Sales Playbook.pdf", "sales_playbook.pdf", "Fictional_Sales_Playbook.pdf",
                      "Sales Playbook.docx", "sales_playbook.docx")


def playbook_sections(path):
    if path.suffix.casefold() == ".pdf":
        for page_number, page in enumerate(PdfReader(path).pages, 1):
            yield f"{path.name}, page {page_number}", (page.extract_text() or "").splitlines()
        return
    # A Word document has no fixed pagination. Use its headings for references.
    try:
        with ZipFile(path) as archive:
            document = ElementTree.fromstring(archive.read("word/document.xml"))
    except (KeyError, ElementTree.ParseError) as error:
        raise ValueError(f"Cannot read the Word document in {path.name}.") from error
    paragraphs = ["".join(piece.text or "" for piece in p.findall(".//{*}t"))
                  for p in document.findall(".//{*}p")]
    yield path.name, paragraphs


def checked_month(value):
    if not re.fullmatch(r"\d{4}-\d{2}", value):
        raise ValueError("Use a month in YYYY-MM format.")
    date.fromisoformat(f"{value}-01")
    return value


def previous_month(value):
    day = date.fromisoformat(f"{value}-01")
    if day == date.min:
        raise ValueError("There is no earlier month in the supported calendar.")
    return f"{day.year - (day.month == 1):04d}-{day.month - 1 or 12:02d}"


def numbers(row, fields):
    result = {}
    for field in fields:
        value = row[field]
        if not re.fullmatch(r"\d+", str(value)):
            raise ValueError(f"{field} must be a non-negative whole number.")
        result[field] = int(value)
    return result


def key_for(row):
    key = tuple(str(row[name]).strip() for name in ("region", "product", "month"))
    if any(value in {"", "None"} for value in key):
        raise ValueError("Region, product and month are required in each record.")
    checked_month(key[2])
    return key


class Records:
    def __init__(self):
        self.rows = {}
        self.conflicts = {}

    def add(self, key, row, source):
        existing = self.rows.get(key)
        if existing and existing["values"] != row:
            conflict = self.conflicts.setdefault(
                key, [{"source": ref, "values": existing["values"]} for ref in existing["sources"]]
            )
            conflict.append({"source": source, "values": row})
        if existing is None:
            self.rows[key] = {"values": row, "sources": [source]}
        elif existing["values"] == row and key not in self.conflicts:
            existing["sources"].append(source)

    def get(self, key, label):
        if key in self.conflicts:
            alternatives = "; ".join(
                f"{entry['source']} has {entry['values']}" for entry in self.conflicts[key]
            )
            return None, f"Conflicting {label}. Ask the reviewer to confirm the source. {alternatives}"
        record = self.rows.get(key)
        return (record, None) if record else (None, f"Missing {label} for {key}.")


def csv_records(path, fields, validate=None):
    records = Records()
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"month", "region", "product", *fields}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(f"{path.name} is missing columns: {sorted(required - set(reader.fieldnames or ()))}")
        for row in reader:
            source = f"{path.name}, row {reader.line_num}"
            try:
                values = numbers(row, fields)
                if validate:
                    validate(values)
                records.add(key_for(row), values, source)
            except ValueError as error:
                raise ValueError(f"{source}: {error}") from error
    return records


def workbook_rows(path, columns):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook:
            header = None
            for line, values in enumerate(sheet.values, 1):
                if header is None:
                    normalized = [str(value).strip().casefold() for value in values]
                    if set(columns).issubset(normalized):
                        header = {name: normalized.index(name) for name in columns}
                elif any(value is not None for value in values):
                    yield {name: values[i] if i < len(values) else None for name, i in header.items()}, f"{path.name}, {sheet.title}, row {line}"
            if header is not None:
                return
        raise ValueError(f"{path.name} needs these columns: {', '.join(columns)}")
    finally:
        workbook.close()


def validate_sales(row):
    if row["returns"] > row["units"]:
        raise ValueError("Returns cannot exceed units sold under the demo definition.")


class SalesData:
    def __init__(self, folder):
        self.sales = csv_records(input_path(folder, "synthetic_sales.csv", "sales.csv"),
                                 ("units", "revenue", "returns"), validate_sales)
        self.targets = csv_records(input_path(folder, "synthetic_targets.csv", "targets.csv"), ("target_revenue",))
        self.costs = Records()
        for row, source in workbook_rows(input_path(folder, "synthetic_margins.xlsx", "margins.xlsx"), ("product", "unit_cost")):
            if not row["product"]:
                raise ValueError(f"{source}: product is required.")
            try:
                values = numbers(row, ("unit_cost",)) if row["unit_cost"] not in (None, "") else {"unit_cost": None}
            except ValueError as error:
                raise ValueError(f"{source}: {error}") from error
            self.costs.add(str(row["product"]).strip(), values, source)
        self.campaigns = Records()
        fields = ("campaign_id", "region", "product", "month", "channel", "campaign_units", "campaign_revenue")
        for row, source in workbook_rows(input_path(folder, "synthetic_campaigns.xlsx", "campaigns.xlsx"), fields):
            if not row["channel"] or not row["campaign_id"]:
                raise ValueError(f"{source}: campaign ID and channel are required.")
            values = numbers(row, fields[-2:])
            self.campaigns.add((*key_for(row), str(row["channel"]).strip(), str(row["campaign_id"]).strip()), values, source)
        self.channels = sorted({key[3] for key in self.campaigns.rows})
        self.keys = self.sales.rows.keys() | self.targets.rows.keys()
        self.regions = sorted({r for r, _, _ in self.keys})
        self.products = sorted({p for _, p, _ in self.keys} | self.costs.rows.keys())

    def lookup(self, scope):
        current, prior = scope["month"], scope["comparison"]
        selected = {
            (region, product) for region, product, month in self.keys
            if month in (current, prior)
            and scope["region"] in (region, "all")
            and scope["product"] in (product, "all")
        }
        return [
            {
                "region": region,
                "product": product,
                "sales": self.sales.get((region, product, current), "current sales"),
                "prior": self.sales.get((region, product, prior), "comparison sales"),
                "target": self.targets.get((region, product, current), "sales target"),
                "cost": self.costs.get(product, "unit cost"),
            }
            for region, product in sorted(selected)
        ]

    def lookup_campaigns(self, scope):
        if not scope.get("channel"):
            return {"gap": "Choose a channel to compare campaign results.", "rows": [], "coverage": []}
        rows = defaultdict(dict)
        conflicts = defaultdict(list)
        for key in sorted(self.campaigns.rows):
            region, product, month, channel, cid = key
            if (scope["region"] in ("all", region) and scope["product"] in ("all", product)
                    and scope["channel"] == channel and month in (scope["month"], scope["comparison"])):
                record, conflict = self.campaigns.get(key, "campaign results")
                if conflict:
                    conflicts[(region, product)].append(conflict)
                else:
                    rows[(region, product)].setdefault(month, []).append({**record, "id": cid})
        periods = (scope["month"], scope["comparison"])
        channel = scope["channel"]
        matched = rows.keys() | conflicts.keys()
        if not matched:
            return {"gap": f"No {channel} campaign records match your filters for {periods[0]} or {periods[1]}.",
                    "rows": [], "coverage": []}
        results = []
        coverage = []
        partial = 0
        expected = {(row["region"], row["product"]) for row in self.lookup(scope)}
        for region, product in sorted(matched):
            if (region, product) in conflicts:
                for conflict in conflicts[(region, product)]:
                    coverage.append(f"{region} / {product}: {conflict}")
                continue
            months = rows.get((region, product), {})
            missing = [month for month in periods if month not in months]
            if missing:
                partial += 1
                coverage.append(f"{region} / {product}: No {channel} campaign records for {', '.join(missing)}.")
                continue
            results.append({
                "region": region, "product": product, "channel": scope["channel"],
                "periods": {
                    month: {
                        "campaign_units": sum(r["values"]["campaign_units"] for r in months[month]),
                        "campaign_revenue": sum(r["values"]["campaign_revenue"] for r in months[month]),
                        "sources": [ref for r in months[month] for ref in r["sources"]],
                    } for month in periods
                },
            })
        summary = []
        if partial == 1:
            summary.append("One campaign comparison is missing a period.")
        elif partial:
            summary.append(f"{partial} campaign comparisons are missing a period.")
        if conflicts:
            summary.append(f"Conflicting records prevent comparison for {len(conflicts)} product-region groups.")
        if absent := len(expected - matched):
            summary.append(f"{absent} selected product-region groups have no {channel} campaign records in either month.")
        return {"gap": " ".join(summary) or None, "rows": results, "coverage": coverage}


@dataclass(frozen=True)
class Passage:
    topic: str
    text: str
    source: str
    product: str | None = None
    channel: str | None = None


class Playbook:
    headings = {
        "3. definitions": "definitions",
        "5. evidence checks": "evidence",
        "evidence checks": "evidence",
        "low revenue": "low revenue",
        "low margin": "low margin",
        "high returns": "high returns",
        "discount requests": "discount",
        "6. process steps": "process",
        "7. exceptions and escalation": "exceptions",
        "8. records or evidence to retain": "records",
    }
    threshold_patterns = {
        "low revenue": r"achievement below (\d+(?:\.\d+)?)\s*%",
        "low margin": r"margin is below (\d+(?:\.\d+)?)\s*%",
        "high returns": r"return rate is above (\d+(?:\.\d+)?)\s*%",
        "discount": r"\bcap is (\d+(?:\.\d+)?)\s*%",
    }

    def __init__(self, path):
        self.passages = []
        self.demo = False
        for location, raw_lines in playbook_sections(path):
            lines = [line.strip() for line in raw_lines if line.strip()]
            self.demo |= any("NOT AN APPROVED POLICY" in line or "fictional training draft" in line.casefold()
                             for line in lines)
            headings = []
            for index, line in enumerate(lines):
                title, _, tags = line.partition(" [")
                topic = self.headings.get(title.casefold())
                # Numbered policy headings end a passage, including headings we do not index.
                if topic or re.match(r"^[1-9]\. (Document|Purpose|Roles|Policy|Review)\b", line):
                    headings.append((index, title, topic, tags))
            for offset, (start, title, topic, tags) in enumerate(headings):
                if not topic:
                    continue
                end = headings[offset + 1][0] if offset + 1 < len(headings) else len(lines)
                body = " ".join(" ".join(lines[start + 1:end]).split())
                fields = dict(re.findall(r"(product|channel)=([^;\]]+)", tags))
                source = f"{location}, {title}"
                self.passages.append(Passage(topic, body, source, fields.get("product"), fields.get("channel")))
                if topic == "process":
                    campaign = re.search(r"3\. (For a campaign comparison,.*?)(?=Illustrative demo rule|4\. |$)", body)
                    if campaign:
                        self.passages.append(Passage("campaign", campaign[1].strip(), source + ", step 3",
                                                     fields.get("product"), fields.get("channel")))
        if not self.passages:
            raise ValueError(f"No readable policy sections were found in {path.name}.")

    def retrieve(self, topic, product=None, channel=None):
        terms = [token for token in (product, channel) if token and token != "all"]
        attempts = [" ".join([topic, *terms])]
        if terms:
            attempts.append(topic)
        candidates = []
        for passage in self.passages:
            if passage.topic != topic:
                continue
            if any(required and required.strip().casefold() != (chosen or "").casefold()
                   for required, chosen in ((passage.product, product), (passage.channel, channel))):
                continue
            rank = bool(passage.product) + bool(passage.channel)
            candidates.append((rank, passage))
        if not candidates:
            return {"grade": "missing", "queries": attempts, "source": None}
        best_rank = max(rank for rank, _ in candidates)
        shortlisted = [item for rank, item in candidates if rank == best_rank]
        rule_pattern = self.threshold_patterns.get(topic)
        limits = []
        if rule_pattern:
            for item in shortlisted:
                values = re.findall(rule_pattern, item.text, re.I)
                limits.append(float(values[0]) if len(set(values)) == 1 else None)
            if (None in limits or len({item.text for item in shortlisted}) != 1
                    or not 0 <= limits[0] <= (100 if topic != "low revenue" else 1000)):
                return {"grade": "unverified", "queries": attempts, "source": None,
                        "conflicting_sources": [item.source for item in shortlisted]}
        elif len({item.text for item in shortlisted}) != 1:
            return {"grade": "unverified", "queries": attempts, "source": None,
                    "conflicting_sources": [item.source for item in shortlisted]}
        match = shortlisted[0]
        return {"grade": "scoped" if best_rank else "general", "queries": attempts[:1] if best_rank else attempts,
                "source": match.source, "text": match.text, "limit": limits[0] if limits else None}
