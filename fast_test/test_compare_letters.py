import unittest

from compare_letters import ITEMS, answer_key, distance, plain, wrong_letters


class SameLettersForEveryModel(unittest.TestCase):
    def test_perfect_transcripts_have_no_wrong_letters(self):
        for i in ITEMS.values():
            self.assertEqual(wrong_letters(i, i["sounds"], True), [], i["id"])
            self.assertEqual(wrong_letters(i, i["text"], False), [], i["id"])
            self.assertEqual(wrong_letters(i, " ".join(plain(i["text"])), False), [], i["id"])

    def test_both_answer_keys_hold_the_same_letters(self):
        for i in ITEMS.values():
            written, said, pairs = answer_key(i)
            self.assertEqual([written[a] for a, _ in pairs], [said[b] for _, b in pairs])
            self.assertGreater(len(pairs), 4)

    def test_one_changed_letter_is_one_error_in_both(self):
        # Changed in memory only, to test the scorer. Never saved or shown.
        i = ITEMS["f12"]                       # has exactly one ج
        self.assertEqual(wrong_letters(i, i["text"].replace("ج", "ش"), False), [("ج", "ش")])
        self.assertEqual(wrong_letters(i, i["sounds"].replace("ج", "ش"), True), [("ج", "ش")])

    def test_letters_that_are_not_said_are_not_judged(self):
        written, _, pairs = answer_key(ITEMS["f16"])   # the lam of a "sun letter" word is silent
        self.assertLess(len(pairs), len(written))

    def test_an_empty_transcript_gets_every_letter_wrong(self):
        for i in ITEMS.values():
            self.assertEqual(len(wrong_letters(i, "", False)), len(answer_key(i)[2]))
            self.assertEqual(len(wrong_letters(i, "", True)), len(answer_key(i)[2]))


class Words(unittest.TestCase):
    def test_plain_and_distance(self):
        self.assertEqual(plain("أَقُولُ، الآن."), ["اقول", "الان"])
        self.assertEqual(distance(["a", "b"], ["a", "c", "d"]), 2)


if __name__ == "__main__":
    unittest.main()
