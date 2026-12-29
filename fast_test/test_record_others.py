import json
import unittest
from pathlib import Path

HERE = Path(__file__).parent


def page_data(name):
    html = (HERE / name).read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(html.split("const PAGE = ", 1)[1])[0]


class VolunteerPage(unittest.TestCase):
    page = page_data("record_others.html")

    def test_ayat_are_exactly_the_ones_in_items(self):
        items = json.loads((HERE / "items.json").read_text(encoding="utf-8"))
        want = [(f"{i['id']}_{speed}", i["text"]) for i in items for speed in ("normal", "fast")]
        self.assertEqual([(c["name"], c["text"]) for c in self.page["clips"]], want)

    def test_consent_text_is_the_one_in_the_file(self):
        self.assertEqual(self.page["consent"], json.loads((HERE / "consent_text.json").read_text(encoding="utf-8")))

    def test_every_line_is_in_both_languages(self):
        c = self.page["consent"]
        for x in [*c["points"], c["agree"], c["adult"], c["sex"], c["start"], c["noise"], c["microphone"],
                  *c["microphone"]["choices"].values()]:
            self.assertTrue(x["ar"] and x["en"])

    def test_own_recorder_asks_for_no_consent(self):
        self.assertNotIn("consent", page_data("record.html"))


if __name__ == "__main__":
    unittest.main()
