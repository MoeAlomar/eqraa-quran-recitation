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
        self.assertEqual(PAGE["ayat"], {i["id"]: i["text"] for i in OLD + NEW})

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


class Sets(unittest.TestCase):
    plan = read("volunteer_ayat.json")
    sounds = {i["id"]: i["sounds"] for i in OLD + NEW}

    def test_everyone_reads_8_and_no_ayah_is_in_two_sets(self):
        rows = [self.plan["shared"], *self.plan["sets"].values()]
        self.assertEqual([len(r) for r in rows], [0] + [8] * 8)
        self.assertEqual(sorted(sum(rows, [])), sorted(set(self.sounds) - {"f05", "f12", "f15", "f18"}))

    def test_no_test_ayah_is_in_a_training_set(self):
        swap = json.loads((HERE.parent / "swap_test/phrases.json").read_text(encoding="utf-8"))["ayat"]
        test = {(i["sura"], i["aya"]) for i in OLD + swap} | {(5, 109)}
        self.assertFalse(test & {(i["sura"], i["aya"]) for i in NEW})
        old = {i["id"] for i in OLD}
        for name, ids in self.plan["sets"].items():
            self.assertEqual(name in self.plan["test_sets"], set(ids) <= old)
            self.assertEqual(name not in self.plan["test_sets"], not set(ids) & old)

    def test_every_training_set_holds_the_sounds_we_care_about(self):
        for name, ids in self.plan["sets"].items():
            if name not in self.plan["test_sets"]:
                for c in "ضظصسع":
                    self.assertTrue(any(c in self.sounds[i] for i in ids), f"set {name} has no {c}")


if __name__ == "__main__":
    unittest.main()
