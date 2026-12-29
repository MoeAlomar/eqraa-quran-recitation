"""Turn our models' output into the 68 sound symbols that the Iqra'Eval challenge uses.

The rules were read from the challenge's own converter, github.com/Iqra-Eval/MSA_phonetiser
at e47da9b, and its symbol list, github.com/Iqra-Eval/interspeech_IqraEval at 12ebde7.
Our side comes from the symbol table in github.com/obadx/quran-transcript.
They were fixed before any QuranMB score was seen. Don't change them to improve a score.
"""
import re

CONSONANT = dict(zip("ءبتثجحخدذرزسشصضطظعغفقكلمنهوي", "<bt^jHxd*rzs$SDTZEgfqklmnhwy", strict=True))
CONSONANT |= {"ٲ": "<",   # eased hamza: they have one hamza
              "ں": "n",   # hidden noon: they always write n
              "۾": "m"}   # hidden meem. It may also stand for a noon that turned to m: see README
SHORT = {"َ": "a", "ُ": "u", "ِ": "i", "ؙ": "u"}
LONG = {"ا": "aa", "ۥ": "uu", "ۦ": "ii"}
SILENT = "ڇۜ"             # the echo of qalqala, and a silent pause: nothing on their side
UNKNOWN = {"۪": "?a", "ـ": "?aa"}   # imala: they have no such vowel, so it never matches
VOWELS = {v for s in ("a", "u", "i") for v in (s, s * 2, s.upper(), s.upper() * 2)}
INVENTORY = VOWELS | set(CONSONANT.values()) | {c * 2 for c in CONSONANT.values()}

HEAVY = set("DSTZgxq")            # a vowel after one of these is written with a capital
HEAVY_AHEAD = set("DSTZq")        # and so is a vowel right before one of these


def from_muaalem(text):
    """The 120 MB model's transcript as a list of the challenge's symbols."""
    text = "".join(c for c in text if c not in SILENT and not c.isspace())
    out = []
    for run in re.finditer(r"(.)\1*", text):
        c, n = run[1], len(run[0])
        if c in SHORT:
            out.append(SHORT[c])
        elif c in LONG:                       # the length in counts is lost: theirs is long or short
            if out and out[-1] == LONG[c][0]:
                out.pop()                     # we write the short vowel before the long one
            out.append(LONG[c])
        elif c in UNKNOWN:
            out.append(UNKNOWN[c])
        elif c in CONSONANT:
            s = CONSONANT[c]
            if n > 1 and out and (out[-1], s) in {("i", "y"), ("u", "w")}:
                out[-1:] = [out[-1] * 2, s]   # their converter writes iyy as "ii y", uww as "uu w"
            else:
                out.append(s * (1 if c in "ں۾" else min(n, 2)))   # these two are held, not doubled
        else:
            raise ValueError(f"No rule for {c!r}")
    return [heavy(out, k) for k in range(len(out))]


def heavy(symbols, k):
    s = symbols[k]
    if s not in VOWELS:
        return s
    before = symbols[k - 1][0] if k else ""
    after = symbols[k + 1][0] if k + 1 < len(symbols) else ""
    return s.upper() if before in HEAVY or after in HEAVY_AHEAD else s


def light(symbol):
    """Ignore the capital: it follows from the neighbouring consonant and isn't its own mistake."""
    return symbol.lower() if symbol in VOWELS else symbol


# TinyASR writes ordinary spelling. These consonants can't be judged from it:
#   hamza  the same letter also stands for a long vowel, and it is often left out
#   w, y   the same letters also stand for long vowels
#   n      tanween is spoken but not written
#   l      the l of "al" is written even where it isn't spoken
# Doubling and vowels aren't written either.
HIDDEN = set("<wynl")
CANT_TELL = "t?"          # ة is spoken as t, or not at all


def visible(symbol):
    """The consonant as spelling can show it, or None."""
    if symbol is None or symbol in VOWELS or symbol[0] in HIDDEN or symbol[0] == "?":
        return None
    return symbol[0]


def from_spelling(text):
    """TinyASR's transcript as consonants that spelling can show."""
    out = []
    for c in text:
        s = CANT_TELL if c == "ة" else visible(CONSONANT.get(c))
        if s:
            out.append(s)
    return out
