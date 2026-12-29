import unittest

from run_muaalem import symbols_in_order


class RunMuaalem(unittest.TestCase):
    def test_symbols_are_ordered_by_number_not_by_place_in_the_file(self):
        vocab = {"phonemes": {"[PAD]": 0, "ب": 2, "ء": 1}, "ghonna": {"[PAD]": 0}}
        self.assertEqual(symbols_in_order(vocab, 3), ["", "ء", "ب"])

    def test_vocab_that_does_not_fit_the_model_is_refused(self):
        for phonemes, size in [({"[PAD]": 0, "ء": 1}, 3),        # too few
                               ({"[PAD]": 0, "ء": 2}, 2),        # a gap
                               ({"ء": 0, "[PAD]": 1}, 2)]:       # blank not first
            with self.assertRaises(ValueError):
                symbols_in_order({"phonemes": phonemes}, size)


if __name__ == "__main__":
    unittest.main()
