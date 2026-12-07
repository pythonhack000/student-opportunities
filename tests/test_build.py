import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import build  # noqa: E402

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def item(**over):
    base = {"kind": "hackathon", "title": "Test Hack", "org": "Org", "url": "https://example.com/a", "mode": "online",
            "location_country": None, "apply_deadline": "2026-12-20T05:00:00+00:00", "funding": "free",
            "prize_usd": None, "themes": ["AI"]}
    return {**base, **over}


class CleanItems(unittest.TestCase):
    def test_drops_rows_without_title_or_with_non_http_links(self):
        rows = [item(title=""), item(url="javascript:alert(1)"), item(url="https://ok.example")]
        self.assertEqual([i["url"] for i in build.clean_items(rows)], ["https://ok.example"])

    def test_keeps_one_row_per_link(self):
        self.assertEqual(len(build.clean_items([item(), item(title="Copy")])), 1)

    def test_collapses_whitespace_in_titles(self):
        self.assertEqual(build.clean_items([item(title="  A \n  B ")])[0]["title"], "A B")


class Readme(unittest.TestCase):
    def test_escapes_table_breaking_characters(self):
        readme = build.render_readme([item(title="A | B [x]")], NOW)
        self.assertIn("[A \\| B \\[x\\]](https://example.com/a)", readme)

    def test_groups_by_kind_with_counts_in_contents(self):
        readme = build.render_readme([item(), item(kind="fellowship", url="https://example.com/f")], NOW)
        self.assertIn("- [Fellowships and funded programs](#fellowships-and-funded-programs) (1)", readme)
        self.assertLess(readme.index("## Fellowships"), readme.index("## Hackathons"))

    def test_sorts_by_deadline_with_rolling_last(self):
        rows = [item(title="Late", url="https://e.x/1", apply_deadline="2027-01-30T00:00:00Z"),
                item(title="Rolling", url="https://e.x/2", apply_deadline=None),
                item(title="Early", url="https://e.x/3", apply_deadline="2026-12-09T00:00:00Z")]
        readme = build.render_readme(rows, NOW)
        self.assertTrue(readme.index("Early") < readme.index("Late") < readme.index("Rolling"))

    def test_marks_deadlines_within_a_week(self):
        self.assertIn("(in 2 days) **(soon)**", build.deadline_cell(datetime(2026, 12, 9, tzinfo=timezone.utc), NOW))
        self.assertNotIn("soon", build.deadline_cell(datetime(2026, 12, 30, tzinfo=timezone.utc), NOW))

    def test_counts_open_and_closing_soon(self):
        rows = [item(url="https://e.x/1", apply_deadline="2026-12-09T00:00:00Z"), item(url="https://e.x/2")]
        self.assertIn("**2 open right now, 1 close within a week.**", build.render_readme(rows, NOW))

    def test_shows_prize_before_funding(self):
        self.assertEqual(build.money_cell(item(prize_usd="512")), "$512 prizes")
        self.assertEqual(build.money_cell(item(funding="fully_funded")), "Fully funded")

    def test_where_shows_country_only_for_onsite(self):
        self.assertEqual(build.where_cell(item(mode="onsite", location_country="CH")), "On site, CH")
        self.assertEqual(build.where_cell(item(mode="online", location_country="US")), "Online")


class Calendar(unittest.TestCase):
    def test_one_event_per_dated_item_with_reminder(self):
        ics = build.render_ics([item(), item(url="https://e.x/r", apply_deadline=None)], NOW)
        self.assertEqual(ics.count("BEGIN:VEVENT"), 1)
        self.assertIn("DTSTART:20261220T050000Z", ics)
        self.assertIn("TRIGGER:-P3D", ics)

    def test_escapes_ics_special_characters(self):
        ics = build.render_ics([item(title="A, B; C")], NOW)
        self.assertIn("SUMMARY:Deadline: A\\, B\\; C", ics)

    def test_uses_crlf_line_endings(self):
        self.assertTrue(build.render_ics([item()], NOW).endswith("END:VCALENDAR\r\n"))


if __name__ == "__main__":
    unittest.main()
