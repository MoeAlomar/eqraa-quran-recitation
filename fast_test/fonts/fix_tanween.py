"""Teach quran.woff2 to draw Tanzil's sequential tanween. Run once, on the font from @fontsource/amiri-quran 6.0.0:

    python fast_test/fonts/fix_tanween.py amiri-quran-arabic-400-normal.woff2 fast_test/fonts/quran.woff2

Our text writes a sequential tanween as a normal tanween and a small meem (https://tanzil.net/docs/me_quran_font). Only the
me_quran font draws that pair correctly. Others draw a real meem, which a reader takes for iqlab. Amiri Quran has the right
sign under another code, so this adds one rule to the font: draw that sign for the pair. The text itself stays unchanged.
The other pairs (fathatan or dammatan and a high meem, kasratan and a low one) are iqlab, and keep their meem.
"""
import sys

from fontTools.otlLib.builder import buildLigatureSubstSubtable, buildLookup
from fontTools.ttLib import TTFont

PAIRS = {(0x064B, 0x06ED): 0x08F0, (0x064C, 0x06ED): 0x08F1, (0x064D, 0x06E2): 0x08F2}


def main(source, target):
    font = TTFont(source)
    names, table = font.getBestCmap(), font["GSUB"].table
    lookup = buildLookup([buildLigatureSubstSubtable({tuple(names[c] for c in pair): names[to] for pair, to in PAIRS.items()})])
    table.LookupList.Lookup.append(lookup)
    table.LookupList.LookupCount += 1
    for r in table.FeatureList.FeatureRecord:
        if r.FeatureTag == "ccmp":
            r.Feature.LookupListIndex.append(len(table.LookupList.Lookup) - 1)
            r.Feature.LookupCount += 1
    font.save(target)


if __name__ == "__main__":
    main(*sys.argv[1:])
