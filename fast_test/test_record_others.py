import json
import re
import unittest
from pathlib import Path

HERE = Path(__file__).parent


def read(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


HTML = (HERE / "record_others.html").read_text(encoding="utf-8")
PAGE = json.JSONDecoder().raw_decode(HTML.split("const PAGE = ", 1)[1])[0]
OLD, NEW = read("items.json"), read("volunteer_items.json")


class VolunteerPage(unittest.TestCase):
    def test_ayat_are_exactly_the_ones_in_the_items_files(self):
        self.assertEqual(PAGE["ayat"], {i["id"]: i["text"] for i in OLD + NEW if i["id"] not in ("f05", "f12", "f15", "f18")})

    def test_text_is_the_one_in_the_file(self):
        self.assertEqual(PAGE["text"], read("volunteer_text.json"))

    def test_every_line_is_in_both_languages(self):
        def walk(x):
            if isinstance(x, dict) and ("en" in x or "ar" in x):
                self.assertTrue(x["en"] and x["ar"])
                self.assertEqual(re.findall(r"{\w}", x["en"]), re.findall(r"{\w}", x["ar"]))
            for y in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []):
                walk(y)
        walk(PAGE["text"])

    def test_nothing_is_loaded_from_the_internet(self):
        self.assertNotRegex(HTML, r"""(src|href)=["']?https?:|url\(["']?https?:|/\*(FONT|RECORDER|PAGE)""")

    def test_own_recorder_asks_for_no_consent(self):
        self.assertNotIn("consent", (HERE / "record.html").read_text(encoding="utf-8"))


class Ayat(unittest.TestCase):
    plan = read("volunteer_ayat.json")

    def test_the_two_files_hold_the_same_ayat(self):
        self.assertEqual([[i["sura"], i["aya"]] for i in NEW], self.plan["train"])
        self.assertEqual([f"{s:03}{a:03}" for s, a in self.plan["train"]], [i["id"] for i in NEW])
        self.assertEqual(len({i["text"] for i in NEW}), len(NEW))

    def test_no_test_ayah_can_be_drawn_for_training(self):
        swap = json.loads((HERE.parent / "swap_test/phrases.json").read_text(encoding="utf-8"))["ayat"]
        test = {(i["sura"], i["aya"]) for i in OLD + swap} | {(5, 109)}
        self.assertFalse(test & {(i["sura"], i["aya"]) for i in NEW})
        self.assertFalse({i["text"] for i in OLD} & {i["text"] for i in NEW})
        self.assertEqual(PAGE["test"], self.plan["test"])
        self.assertLessEqual(set(self.plan["test"]), {i["id"] for i in OLD})

    def test_most_of_the_quran_is_covered(self):
        self.assertGreater(len(NEW), 3000)
        self.assertGreater(len({i["sura"] for i in NEW}), 100)
        self.assertTrue(all(3 <= len(i["text"].split()) <= 12 for i in NEW))


if __name__ == "__main__":
    unittest.main()
