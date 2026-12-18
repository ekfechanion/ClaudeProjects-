# -*- coding: utf-8 -*-
"""Δοκιμές για: συλλαβισμό, προσθήκη στο λεξικό, αγνόηση, διαγραφή λέξης,
συνδέσμους χωρίς https://. Χρήση: python3 tests/test_diorthoseis.py"""
import uno
from lo_helper import start, stop, desktop
from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK, LINE_BREAK
from doccheck import grammar, links, runner, ignores, textmap, settings as S
from doccheck.common import delete_range

FAILS = []


def check(cond, label):
    print(("  OK   " if cond else "  ΛΑΘΟΣ ") + label)
    if not cond:
        FAILS.append(label)


def new_doc(ctx, parts):
    doc = desktop(ctx).loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
    text = doc.getText()
    cur = text.createTextCursor()
    for kind, val in parts:
        if kind == "t":
            text.insertString(cur, val, False)
        elif kind == "br":
            text.insertControlCharacter(cur, LINE_BREAK, False)
        elif kind == "p":
            text.insertControlCharacter(cur, PARAGRAPH_BREAK, False)
        elif kind == "link":
            label, url = val
            start_ = cur.getEnd()
            text.insertString(cur, label, False)
            r = text.createTextCursorByRange(start_)
            r.gotoRange(cur.getEnd(), True)
            r.HyperLinkURL = url
            cur.gotoEnd(False)
            cur.HyperLinkURL = ""
    return doc


def spell_words(ctx, doc):
    st = S.defaults()
    st["grammar"]["builtin_rules"] = False
    f, _n = grammar.check(ctx, textmap.load_paragraphs(doc), st)
    return [x.word for x in f if x.kind == "spell"]


def main():
    proc, ctx = start(port=2010)
    try:
        print("1. Συλλαβισμός")
        doc = new_doc(ctx, [
            ("t", "Η επι-"), ("br", None), ("t", "στήμη και η φυσι-κή μελετούν το εργα\u00adστήριο. "),
            ("t", "Οι μαθη-"), ("p", None), ("t", "τές έγραψαν μια λάθο-"), ("br", None),
            ("t", "ς λέξη και την πολυ σημαντικη."),
        ])
        words = spell_words(ctx, doc)
        print("     ορθογραφικά ευρήματα:", words)
        for ok_word in ("επι", "στήμη", "φυσι", "κή", "εργα", "στήριο", "μαθη", "τές"):
            check(ok_word not in words, "δεν θεωρείται λάθος το «%s»" % ok_word)
        check("πολυ" in words and "σημαντικη" in words, "βρίσκει τα πραγματικά λάθη")
        check(any(w and w.startswith("λάθος") or w == "λάθος" for w in words) is False,
              "η «λάθο-ς» ενώνεται σε «λάθος» (σωστή)")

        print("2. Προσθήκη στο λεξικό")
        word = "Χανιώτικοςδοκιμή"
        print("    ", grammar.add_to_dictionary(ctx, word))
        doc2 = new_doc(ctx, [("t", "Η λέξη %s και η λέξη σημαντικη." % word)])
        words = spell_words(ctx, doc2)
        check(word not in words, "η λέξη του λεξικού δεν θεωρείται λάθος")
        check("σημαντικη" in words, "οι υπόλοιπες ελέγχονται κανονικά")
        grammar.dictionary_list(ctx).getDictionaryByName("standard.dic").remove(word)

        print("3. Αγνόηση")
        st = S.defaults()
        st["checks"] = {"grammar": True, "dates": False, "links": False, "pagination": False}
        doc3 = new_doc(ctx, [("t", "Το πολυ καλό και το πολυ ωραίο, και το σημαντικη.")])
        rep = runner.run(ctx, doc3, st)
        spell = [f for f in rep.findings if f.kind == "spell"]
        check(len(spell) == 3, "3 ορθογραφικά ευρήματα πριν την αγνόηση (%d)" % len(spell))
        ignores.ignore_once(spell[0])                       # μόνο η 1η εμφάνιση του «πολυ»
        rep = runner.run(ctx, doc3, st)
        check(len([f for f in rep.findings if f.kind == "spell"]) == 2, "«Αγνόηση»: μένουν 2")
        ignores.ignore_all([f for f in rep.findings if f.word == "πολυ"][0])
        rep = runner.run(ctx, doc3, st)
        left = [f.word for f in rep.findings if f.kind == "spell"]
        check(left == ["σημαντικη"], "«Αγνόηση όλων»: μένει μόνο το σημαντικη (%s)" % left)
        ignores.clear_session()

        print("4. Διαγραφή λέξης")
        rep = runner.run(ctx, doc3, st)
        f = [f for f in rep.findings if f.word == "σημαντικη"][0]
        check(f.can_delete, "η διαγραφή επιτρέπεται για ορθογραφικό λάθος")
        delete_range(f.rng)
        txt = doc3.getText().getString()
        check(txt == "Το πολυ καλό και το πολυ ωραίο, και το.", "σωστό κείμενο μετά: «%s»" % txt)

        print("5. Σύνδεσμοι χωρίς https://")
        doc4 = new_doc(ctx, [("link", ("ΕΚΦΕ", "www.ekfe.gr")), ("t", " "),
                             ("link", ("σελίδα", "site.gr/selida")), ("t", " "),
                             ("link", ("αναφορά", "anafora.pdf")), ("t", " απλό: www.test.gr.")])
        st4 = S.defaults()
        st4["links"]["check_status"] = False
        fl, _n = links.check(None, doc4, textmap.load_paragraphs(doc4), st4)
        by = {f.snippet: f for f in fl}
        for name in ("ΕΚΦΕ", "σελίδα"):
            g = by[name]
            check(g.severity != "error" and g.url.startswith("https://"),
                  "«%s» → %s, %s (όχι σφάλμα αρχείου)" % (name, g.url, g.severity))
            check(any("Συμπλήρωση" in a.label for a in g.actions), "προσφέρει συμπλήρωση https://")
        print("     αναφορά:", by["αναφορά"].details.splitlines()[-1])
        check("αρχείο" in by["αναφορά"].details or "αποθηκευμένο" in by["αναφορά"].details,
              "το «anafora.pdf» ελέγχεται ως αρχείο")
        check(by["www.test.gr"].url == "https://www.test.gr", "απλό κείμενο → https://")
        for d in (doc, doc2, doc3, doc4):
            d.close(True)
    finally:
        stop(proc, ctx)
    print("\nΑποτυχίες: %d" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
