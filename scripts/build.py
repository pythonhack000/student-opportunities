"""Rebuild README.md, data/opportunities.json and deadlines.ics from the T-minus catalogue.

Usage: python3 scripts/build.py            (fetches from SUPABASE_URL with SUPABASE_KEY)
       python3 scripts/build.py data.json  (builds from a saved JSON file, for local checks)
"""
import hashlib
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FETCH_TIMEOUT_S = 30
MAX_THEMES = 3
CLOSING_SOON_DAYS = 7

SECTIONS = (
    ("fellowship", "Fellowships and funded programs"),
    ("internship", "Internships"),
    ("summer_school", "Summer schools"),
    ("hackathon", "Hackathons and CTFs"),
    ("conference", "Conferences"),
    ("course", "Free courses"),
    ("job", "Remote jobs"),
    ("other", "Other"),
)
FUNDING_LABELS = {"fully_funded": "Fully funded", "partial": "Partly funded", "free": "Free"}
MODE_LABELS = {"online": "Online", "onsite": "On site", "hybrid": "Hybrid"}


def fetch(base_url, key):
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/rest/v1/rpc/public_catalogue",
        data=b"{}",
        method="POST",
        headers={"apikey": key, "authorization": f"Bearer {key}", "content-type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT_S) as res:
        rows = json.load(res)
    if not isinstance(rows, list):
        raise ValueError(f"catalogue answered with {type(rows).__name__}, expected a list")
    return rows


def clean_items(rows):
    """Keep only rows with a title and an http(s) link; one row per link."""
    seen, items = set(), []
    for r in rows:
        url = (r.get("url") or "").strip()
        title = " ".join((r.get("title") or "").split())
        if not title or not url.startswith(("https://", "http://")) or url in seen:
            continue
        seen.add(url)
        items.append({**r, "url": url, "title": title})
    return items


def parse_deadline(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def md(text):
    """Escape text for a markdown table cell."""
    return (text or "").replace("\\", "\\\\").replace("|", "\\|").replace("[", "\\[").replace("]", "\\]").replace("\n", " ")


def deadline_cell(deadline, now):
    if deadline is None:
        return "Rolling"
    days = (deadline.date() - now.date()).days
    when = "today" if days <= 0 else "tomorrow" if days == 1 else f"in {days} days"
    mark = " **(soon)**" if days <= CLOSING_SOON_DAYS else ""
    return f"{deadline:%b %d, %Y} ({when}){mark}"


def where_cell(item):
    mode = MODE_LABELS.get(item.get("mode") or "", "")
    country = item.get("location_country") or ""
    if mode == "Online" or not country:
        return mode or "?"
    return f"{mode}, {country}"


def money_cell(item):
    prize = item.get("prize_usd")
    if prize:
        return f"${float(prize):,.0f} prizes"
    return FUNDING_LABELS.get(item.get("funding") or "", "")


def row(item, now):
    name = f"[{md(item['title'])}]({item['url']})"
    org = md(item.get("org") or "")
    themes = ", ".join(md(t) for t in (item.get("themes") or [])[:MAX_THEMES])
    cells = (name, org, deadline_cell(parse_deadline(item.get("apply_deadline")), now), where_cell(item), money_cell(item), themes)
    return "| " + " | ".join(cells) + " |"


def sort_key(item):
    deadline = parse_deadline(item.get("apply_deadline"))
    return (deadline is None, deadline or datetime.max.replace(tzinfo=timezone.utc), item["title"].lower())


def render_readme(items, now):
    by_kind = {kind: sorted((i for i in items if i.get("kind") == kind), key=sort_key) for kind, _ in SECTIONS}
    known = {kind for kind, _ in SECTIONS}
    by_kind["other"] += sorted((i for i in items if i.get("kind") not in known), key=sort_key)
    soon = sum(1 for i in items if (d := parse_deadline(i.get("apply_deadline"))) and (d - now).days < CLOSING_SOON_DAYS)

    out = [
        "# Student Opportunities",
        "",
        "Free and funded hackathons, CTFs, fellowships, internships, summer schools and remote jobs for students. "
        "Nothing here asks you to pay a fee. The list rebuilds itself every day, and anything past its deadline "
        "drops off. Check who can apply on each official page.",
        "",
        f"**{len(items)} open right now, {soon} close within a week.** Last update: {now:%B %d, %Y}.",
        "",
        "- Add every deadline to your calendar: subscribe to "
        "[`deadlines.ics`](https://raw.githubusercontent.com/pythonhack000/student-opportunities/main/deadlines.ics) "
        "in Google Calendar (Other calendars, From URL) or Apple Calendar.",
        "- Use the data in your own project: [`data/opportunities.json`](data/opportunities.json).",
        "",
        "## Contents",
        "",
    ]
    present = [(kind, title) for kind, title in SECTIONS if by_kind[kind]]
    out += [f"- [{title}](#{title.lower().replace(' ', '-')}) ({len(by_kind[kind])})" for kind, title in present]
    for kind, title in present:
        out += ["", f"## {title}", "", "| Name | Organizer | Deadline | Where | Funding | Tags |", "|---|---|---|---|---|---|"]
        out += [row(i, now) for i in by_kind[kind]]
    out += [
        "",
        "## Add an opportunity",
        "",
        "Know one that is free to join and open to students worldwide? "
        "[Open an issue](https://github.com/pythonhack000/student-opportunities/issues/new?template=add-opportunity.yml) "
        "with the link. See [CONTRIBUTING.md](CONTRIBUTING.md).",
        "",
        "Collected by [T-minus](https://github.com/pythonhack000/tminus). Always check the official page before you apply: "
        "rules and deadlines change.",
        "",
    ]
    return "\n".join(out)


def ics_text(text):
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def render_ics(items, now):
    stamp = f"{now:%Y%m%dT%H%M%SZ}"
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//student-opportunities//EN", "CALSCALE:GREGORIAN",
           "X-WR-CALNAME:Student opportunity deadlines"]
    for item in sorted(items, key=sort_key):
        deadline = parse_deadline(item.get("apply_deadline"))
        if deadline is None:
            continue
        uid = hashlib.sha1(item["url"].encode()).hexdigest()
        out += [
            "BEGIN:VEVENT",
            f"UID:{uid}@student-opportunities",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{deadline:%Y%m%dT%H%M%SZ}",
            f"DTEND:{deadline:%Y%m%dT%H%M%SZ}",
            f"SUMMARY:{ics_text('Deadline: ' + item['title'])}",
            f"URL:{item['url']}",
            f"DESCRIPTION:{ics_text(item['url'])}",
            "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-P3D", f"DESCRIPTION:{ics_text(item['title'])} closes in 3 days", "END:VALARM",
            "END:VEVENT",
        ]
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


def write(path, text):
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def main(argv):
    if len(argv) > 1:
        with open(argv[1], encoding="utf-8") as f:
            rows = json.load(f)
    else:
        base_url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_KEY")
        if not base_url or not key:
            sys.exit("SUPABASE_URL and SUPABASE_KEY must be set")
        rows = fetch(base_url, key)
    items = clean_items(rows)
    if not items:
        sys.exit("catalogue is empty: refusing to wipe the list")
    now = datetime.now(timezone.utc)
    write("README.md", render_readme(items, now))
    write("deadlines.ics", render_ics(items, now))
    write("data/opportunities.json", json.dumps(sorted(items, key=sort_key), indent=2, ensure_ascii=False) + "\n")
    print(f"built {len(items)} opportunities")


if __name__ == "__main__":
    main(sys.argv)
