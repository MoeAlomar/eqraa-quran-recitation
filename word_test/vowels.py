"""Which vowel follows each consonant?

The model writes down the sounds it hears, such as "بَيلُ" (ba-y-lu). Our app keeps only the consonants, ب ي ل,
so it can't notice a wrong vowel. These two functions let it. app/follow.js has the same rule.

Test it with:    python word_test/test_vowels.py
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
        if sign in CONSONANTS and sign != last:
            pairs.append((sign, ""))
        elif sign in VOWELS and pairs:
            consonant, _ = pairs[-1]
            pairs[-1] = (consonant, sign)
        last = sign
    return pairs


def wrong_vowels(want, heard):
    """Places where both have a vowel, but not the same one. Both lists come from pair_vowels and are equally long.

    A missing vowel isn't a mistake here: the model often doesn't hear short ones.
    """
    places = []
    for place in range(len(want)):
        right = want[place][1]
        said = heard[place][1]
        if right and said and right != said:
            places.append(place)
    return places
