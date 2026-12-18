# -*- coding: utf-8 -*-
"""Δοκιμές για την «Εύρεση όμοιων και αντικατάσταση». Χρήση: python3 tests/test_omoia.py"""
from lo_helper import start, stop, desktop
from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK
from doccheck import similar, textmap

FAILS = []
FULL = "Πανελλήνια Ένωση Εργαστηριακών Κέντρων Φυσικών Επιστημών"


def check(cond, label):
    print(("  OK   " if cond else "  ΛΑΘΟΣ ") + label)
    if not cond:
        FAILS.append(label)


def main():
    proc, ctx = start(port=2011)
    try:
        doc = desktop(ctx).loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
        text = doc.getText()
        cur = text.createTextCursor()
        paras = [
            "Η ΠΑΝΕΚΦΕ διοργανώνει συνέδριο. Τα μέλη της Πανέκφε συμμετέχουν.",
            "Η Π.Α.Ν.Ε.Κ.Φ.Ε. και η πανεκφε συνεργάζονται, όπως και η πανέκφη (τυπογραφικό).",
            "Το πανεπιστήμιο και η παν/μιο δεν είναι το ίδιο. Η λέξη πανέκφε.",
            "Το εργαστήριο φυσικών επιστημών εξυπηρετεί τα σχολεία της περιοχής κάθε χρόνο.",
            "Το εργαστήριο φυσικών επιστημών εξυπηρετεί όλα τα σχολεία της περιοχής κάθε χρόνο.",
            "Μια εντελώς διαφορετική παράγραφος για τον καιρό και τη θάλασσα του καλοκαιριού.",
        ]
        for s in paras:
            text.insertString(cur, s, False)
            text.insertControlCharacter(cur, PARAGRAPH_BREAK, False)
        P = textmap.load_paragraphs(doc)

        print("1. Λέξη «πανέκφε»")
        m = similar.find_similar(P, "πανέκφε", 0.75)
        found = [x.text for x in m]
        print("     βρέθηκαν:", found)
        for w in ("ΠΑΝΕΚΦΕ", "Πανέκφε", "Π.Α.Ν.Ε.Κ.Φ.Ε.", "πανεκφε", "πανέκφη", "πανέκφε"):
            check(w in found, "βρίσκει «%s»" % w)
        check("πανεπιστήμιο" not in found, "δεν βρίσκει «πανεπιστήμιο»")
        check(not any(f.endswith("φε.") and "." not in f[:-1] for f in found),
              "η τελεία τέλους πρότασης δεν ανήκει στη λέξη")

        print("2. Αντικατάσταση με προσαρμογή κεφαλαίων")
        for x in m:
            up = similar.upper_context(x.para.text, x.start, x.end)
            x.rng.setString(similar.adapt_case(x.text, FULL, up))
        t = doc.getText().getString()
        check(t.count(FULL) >= 3, "η πλήρης ονομασία μπήκε (%d φορές)" % t.count(FULL))
        check(t.count(FULL) == 6, "και οι 6 εμφανίσεις έγιναν «%s…»" % FULL[:20])
        check(similar.adapt_case("ΠΑΝΕΚΦΕ", FULL, True).startswith("ΠΑΝΕΛΛΗΝΙΑ ΕΝΩΣΗ"),
              "σε τίτλο με ΚΕΦΑΛΑΙΑ → ΚΕΦΑΛΑΙΑ χωρίς τόνους")
        check(similar.upper_context("ΣΥΝΕΔΡΙΟ ΤΗΣ ΠΑΝΕΚΦΕ ΣΤΗΝ ΑΘΗΝΑ", 13, 20),
              "αναγνωρίζει τίτλο με κεφαλαία")
        check(similar.adapt_case("πανεκφε", "η ΠΑΝΕΚΦΕ") == "η ΠΑΝΕΚΦΕ", "δεν αλλάζει πεζά")
        check(similar.adapt_case("Πανεκφε", "η ένωση") == "Η ένωση", "αρχή πρότασης → κεφαλαίο")
        check("πανεκφε" not in similar.key(t), "δεν έμεινε καμία μορφή της λέξης")
        check("Η λέξη %s." % FULL in t, "διατηρήθηκε η τελεία στο τέλος της πρότασης")

        print("3. Παράγραφος")
        P = textmap.load_paragraphs(doc)
        m = similar.find_similar(P, paras[3], 0.7)
        print("     ομοιότητες:", [round(x.score, 2) for x in m])
        check(len(m) == 2, "βρίσκει την ίδια και την παρόμοια παράγραφο (όχι τη διαφορετική)")

        print("4. Φράση δύο λέξεων")
        m = similar.find_similar(P, "φυσικής επιστήμης", 0.75)
        print("     βρέθηκαν:", [x.text for x in m])
        check(len(m) >= 2 and all("φυσικ" in x.text.lower() for x in m), "βρίσκει «φυσικών επιστημών»")
        doc.close(True)
    finally:
        stop(proc, ctx)
    print("\nΑποτυχίες: %d" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
