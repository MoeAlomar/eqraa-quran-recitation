"""Lesson 1: which vowel follows each consonant?

The model writes down the sounds it hears, such as "بَيلُ" (ba-y-lu). Our app keeps only the consonants, ب ي ل,
so it can't notice a wrong vowel. These two functions will let it.

Write the code where it says TODO, then run:    python learn/test_lesson_1.py
"""
CONSONANTS = "ءبتثجحخدذرزسشصضطظعغفقكلمنهوي"
VOWELS = "\u064e\u064f\u0650"     # fatha, damma, kasra


def pair_vowels(sounds):
    """Every consonant with the vowel right after it, or "" if it has none.

    pair_vowels("بَيلُ")  gives  [("ب", fatha), ("ي", ""), ("ل", damma)]

    Skip every other sign, such as spaces. A consonant repeated side by side, as in "بَللَ", is one long sound, so it
    counts once. With a vowel between them, as in "بَلَلَ", they are two.
    """
    pairs = []
    last = ""                     # the sign before this one
    for sign in sounds:
        # TODO 1: a new consonant? Add (sign, "") to pairs.
        # TODO 2: a vowel? Give it to the last consonant in pairs, if there is one.
        last = sign
    return pairs


def wrong_vowels(want, heard):
    """Places where both have a vowel, but not the same one. Both lists come from pair_vowels and are equally long.

    A missing vowel isn't a mistake here: the model often doesn't hear short ones.
    """
    # TODO 3
    return []
