# -*- coding: utf-8 -*-
"""Δοκιμές για την «Αυτόματη μορφοποίηση». Χρήση: python3 tests/test_morfopoiisi.py"""
import os

import uno
from lo_helper import start, stop, desktop, HERE
from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK
from com.sun.star.text.TextContentAnchorType import AS_CHARACTER, AT_PARAGRAPH
from com.sun.star.awt.FontWeight import BOLD, NORMAL
from com.sun.star.awt.FontSlant import ITALIC, NONE as UPRIGHT
from doccheck import formatting as F

FAILS = []
IMG = uno.systemPathToFileUrl(os.path.join(HERE, "eikona.png"))
LONG1 = ("Η ΠΑΝΕΚΦΕ διοργανώνει κάθε χρόνο συνέδριο για τα εργαστηριακά κέντρα φυσικών "
         "επιστημών, με εργαστήρια, ομιλίες και παρουσιάσεις από όλη τη χώρα.")
LONG2 = ("Οι συμμετέχοντες εκπαιδευτικοί έχουν την ευκαιρία να γνωρίσουν νέα πειράματα και "
         "να ανταλλάξουν εμπειρίες με συναδέλφους από άλλα κέντρα της χώρας.")
LONG3 = ("Η τελευταία παράγραφος του σώματος έχει γραφτεί με άλλη γραμματοσειρά και με "
         "διαφορετικές αποστάσεις, όπως συμβαίνει συχνά μετά από επικόλληση κειμένου.")


def check(cond, label):
    print(("  OK   " if cond else "  ΛΑΘΟΣ ") + label)
    if not cond:
        FAILS.append(label)


def near(a, b, tol=5):
    """Τα μήκη στρογγυλεύονται εσωτερικά (twips), π.χ. 200 → 199."""
    return abs(a - b) <= tol


def build(doc):
    T = doc.getText()
    c = T.createTextCursor()

    def para(s, adjust=0, font="Liberation Serif", size=12.0, bold=False, italic=False,
             indent=0, top=0, bottom=0, spacing=100, numbering=""):
        c.setPropertyValue("NumberingStyleName", numbering)
        c.ParaAdjust, c.ParaFirstLineIndent = adjust, indent
        c.ParaTopMargin, c.ParaBottomMargin = top, bottom
        ls = c.ParaLineSpacing
        ls.Mode, ls.Height = 0, spacing
        c.ParaLineSpacing = ls
        c.CharFontName, c.CharHeight = font, size
        c.CharWeight = BOLD if bold else NORMAL
        c.CharPosture = ITALIC if italic else UPRIGHT
        T.insertString(c, s, False)
        T.insertControlCharacter(c, PARAGRAPH_BREAK, False)

    def image_para(adjust):
        c.setPropertyValue("NumberingStyleName", "")
        c.ParaAdjust, c.ParaFirstLineIndent, c.ParaTopMargin, c.ParaBottomMargin = adjust, 0, 0, 0
        g = doc.createInstance("com.sun.star.text.TextGraphicObject")
        g.GraphicURL = IMG
        g.AnchorType = AS_CHARACTER
        T.insertTextContent(c, g, False)
        T.insertControlCharacter(c, PARAGRAPH_BREAK, False)

    def anchored(hori, margin, s):
        g = doc.createInstance("com.sun.star.text.TextGraphicObject")
        g.GraphicURL = IMG
        g.AnchorType = AT_PARAGRAPH
        T.insertTextContent(c, g, False)
        g.HoriOrient, g.TopMargin, g.BottomMargin = hori, margin, margin
        para(s, adjust=2, indent=1000, bottom=200, spacing=115)
        return g

    def table(hori):
        t = doc.createInstance("com.sun.star.text.TextTable")
        t.initialize(2, 2)
        T.insertTextContent(c, t, False)
        t.HoriOrient = hori
        if hori != 6:
            t.Width = 8000
        return t

    para("Χανιά, 18 Δεκεμβρίου 2026", adjust=1, font="DejaVu Sans", size=11)
    para("ΕΙΣΑΓΩΓΗ", adjust=3, size=14, bold=True, top=400, bottom=200)
    para(LONG1, adjust=2, indent=1000, bottom=200, spacing=115)
    para(LONG2, adjust=0, font="DejaVu Sans", size=11, indent=0, bottom=0, spacing=100)
    # μια έντονη λέξη μέσα στο 2ο σώμα: πρέπει να μείνει έντονη
    para("Μέθοδος", adjust=0, size=13, bold=True, top=0, bottom=0)
    para("Υλικά και όργανα", adjust=0, size=12, bold=True, top=200, bottom=100)
    para("Διαδικασία", adjust=3, size=12, bold=True, italic=True, top=0, bottom=0)
    image_para(3)
    para("Εικόνα 1: Η πειραματική διάταξη", adjust=3, size=10, italic=True)
    image_para(0)
    para("Εικόνα 2: Οι μετρήσεις", adjust=0, size=11)
    para("πρώτο στοιχείο λίστας με κουκκίδα", numbering="List 1", size=12, bottom=0)
    para("δεύτερο στοιχείο λίστας με κουκκίδα", numbering="List 1", font="DejaVu Sans",
         size=10, bottom=300)
    g1 = anchored(2, 300, "Παράγραφος με την πρώτη αγκυρωμένη εικόνα, στο κέντρο της σελίδας.")
    g2 = anchored(3, 0, "Παράγραφος με τη δεύτερη αγκυρωμένη εικόνα, που είναι αριστερά.")
    t1 = table(2)
    t2 = table(6)
    para(LONG3, adjust=0, font="DejaVu Sans", size=11, spacing=150, top=300)
    para("", adjust=0)
    para("", adjust=0)
    para("Ο Υπεύθυνος", adjust=3, font="DejaVu Sans", size=12)
    # έντονη λέξη στο LONG2
    paras = list(_paragraphs(doc))
    p2 = [p for p in paras if p.getString() == LONG2][0]
    w = T.createTextCursorByRange(p2.getStart())
    w.goRight(len("Οι συμμετέχοντες "), False)
    w.goRight(len("εκπαιδευτικοί"), True)
    w.CharWeight = BOLD
    return g1, g2, t1, t2


def _paragraphs(doc):
    en = doc.getText().createEnumeration()
    while en.hasMoreElements():
        e = en.nextElement()
        if e.supportsService("com.sun.star.text.Paragraph"):
            yield e


def find(doc, start):
    for p in _paragraphs(doc):
        if p.getString().startswith(start):
            return p
    raise KeyError(start)


def main():
    proc, ctx = start(port=2012)
    try:
        doc = desktop(ctx).loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
        g1, g2, t1, t2 = build(doc)

        print("1. Ανάλυση και πρότυπα")
        items, tpls = F.analyze(doc)
        for t in tpls:
            print("     πρότυπο %-16s «%s» — %s" % (t.label, t.text[:30], F.describe(t)))
        for it in items:
            print("     αλλαγή  %-16s «%s» → %s" % (it.kind_label, it.text[:30], ", ".join(it.labels)))
        tk = {t.key: t for t in tpls}
        check(tk["body"].text == LONG1, "πρότυπο κειμένου = η πρώτη κανονική παράγραφος")
        check(tk["heading:1"].text == "ΕΙΣΑΓΩΓΗ", "πρότυπο επικεφαλίδας 1 = «ΕΙΣΑΓΩΓΗ»")
        check(tk.get("heading:2") is not None and tk["heading:2"].text == "Υλικά και όργανα",
              "πρότυπο επικεφαλίδας 2 = «Υλικά και όργανα»")
        check(tk["caption"].text.startswith("Εικόνα 1"), "πρότυπο λεζάντας = «Εικόνα 1…»")
        check("imgpara" in tk and "image" in tk and "table" in tk and "list" in tk,
              "πρότυπα για εικόνες, πίνακες και λίστες")
        kinds = {it.text[:12]: it.kind_label for it in items}
        check(kinds.get("Μέθοδος") == "Επικεφαλίδα 1", "«Μέθοδος» (13 pt) → επικεφαλίδα 1")
        check(kinds.get("Διαδικασία") == "Επικεφαλίδα 2", "«Διαδικασία» → επικεφαλίδα 2")
        check(kinds.get("Χανιά, 18 Δε") == "Σύντομη γραμμή", "η ημερομηνία είναι σύντομη γραμμή")
        check(kinds.get("Εικόνα 2: Οι") == "Λεζάντα", "«Εικόνα 2» είναι λεζάντα")
        check(not any(it.kind == "empty" for it in items), "κενές παράγραφοι: όχι χωρίς επιλογή")
        n_before = len(items)

        print("2. Εφαρμογή όλων")
        n = F.apply_items(doc, items)
        check(n == n_before, "εφαρμόστηκαν όλες οι αλλαγές (%d)" % n)
        p = find(doc, "Οι συμμετέχοντες")
        check(p.ParaAdjust == 2 and near(p.ParaFirstLineIndent, 1000), "2η παράγραφος: πλήρης, εσοχή 1 cm")
        check(near(p.ParaBottomMargin, 200) and p.ParaLineSpacing.Height == 115,
              "2η παράγραφος: αποστάσεις και διάστιχο του προτύπου")
        w = doc.getText().createTextCursorByRange(p.getStart())
        w.goRight(len("Οι συμμετέχοντες "), False)
        w.goRight(3, True)
        check(w.CharFontName == "Liberation Serif" and abs(w.CharHeight - 12) < 0.01,
              "2η παράγραφος: γραμματοσειρά/μέγεθος του προτύπου")
        check(w.CharWeight >= 150, "η έντονη λέξη έμεινε έντονη")
        p = find(doc, "Η τελευταία")
        check(p.ParaAdjust == 2 and p.ParaLineSpacing.Height == 115 and p.ParaTopMargin == 0,
              "τελευταία παράγραφος: ίδια με το πρότυπο")
        d = find(doc, "Χανιά")
        check(d.ParaAdjust == 1, "η ημερομηνία έμεινε δεξιά")
        check(d.CharFontName == "Liberation Serif" and abs(d.CharHeight - 12) < 0.01,
              "η ημερομηνία πήρε τη γραμματοσειρά του κειμένου")
        s = find(doc, "Ο Υπεύθυνος")
        check(s.ParaAdjust == 3, "η υπογραφή έμεινε στο κέντρο")
        m = find(doc, "Μέθοδος")
        check(m.ParaAdjust == 3 and abs(m.CharHeight - 14) < 0.01 and near(m.ParaTopMargin, 400),
              "«Μέθοδος»: όπως η «ΕΙΣΑΓΩΓΗ» (κέντρο, 14 pt, απόσταση)")
        dd = find(doc, "Διαδικασία")
        check(dd.CharPosture.value == "NONE" and dd.ParaAdjust == 0 and near(dd.ParaTopMargin, 200),
              "«Διαδικασία»: όπως η «Υλικά και όργανα» (όχι πλάγια, αριστερά)")
        imgp = [q for q in _paragraphs(doc) if q.getString() == "" and
                any(x.TextPortionType == "Frame" for x in _portions(q))]
        check(len(imgp) == 2 and all(q.ParaAdjust == 3 for q in imgp),
              "εικόνες στη γραμμή: και οι δύο στο κέντρο")
        cap = find(doc, "Εικόνα 2")
        check(cap.ParaAdjust == 3 and cap.CharPosture.value == "ITALIC" and
              abs(cap.CharHeight - 10) < 0.01, "λεζάντα 2: κέντρο, πλάγια, 10 pt")
        li = find(doc, "δεύτερο στοιχείο")
        check(li.CharFontName == "Liberation Serif" and abs(li.CharHeight - 12) < 0.01 and
              near(li.ParaBottomMargin, 0), "λίστα: γραμματοσειρά και αποστάσεις του 1ου στοιχείου")
        check(g2.HoriOrient == 2 and near(g2.TopMargin, 300), "αγκυρωμένη εικόνα 2: κέντρο, περιθώρια")
        check(t2.HoriOrient == 2, "πίνακας 2: στο κέντρο όπως ο πρώτος")

        print("3. Επανέλεγχος και αναίρεση")
        items2, _t = F.analyze(doc)
        check(not items2, "μετά την εφαρμογή δεν απομένουν αλλαγές (%d)" % len(items2))
        doc.getUndoManager().undo()
        check(find(doc, "Οι συμμετέχοντες").ParaAdjust == 0, "ένα Ctrl+Z τα αναιρεί όλα")
        check(find(doc, "Χανιά").CharFontName == "DejaVu Sans", "…και τη γραμματοσειρά")

        print("4. Πρότυπο από τον κέρσορα και κενές παράγραφοι")
        c = doc.getText().createTextCursorByRange(find(doc, "Οι συμμετέχοντες").getStart())
        items3, tpls3 = F.analyze(doc, None, [c])
        tk = {t.key: t for t in tpls3}
        check(tk["body"].text == LONG2, "η παράγραφος του κέρσορα έγινε πρότυπο κειμένου")
        check(any(it.text == LONG1 for it in items3), "…οπότε αλλάζει η 1η παράγραφος")
        items4, _t = F.analyze(doc, {"empty": True})
        empt = [it for it in items4 if it.kind == "empty"]
        check(len(empt) == 1, "διπλή κενή παράγραφος → 1 διαγραφή")
        npar = len(list(_paragraphs(doc)))
        F.apply_items(doc, empt)
        check(len(list(_paragraphs(doc))) == npar - 1, "διαγράφηκε μία κενή παράγραφος")

        print("5. Επικεφαλίδες με στυλ")
        doc2 = desktop(ctx).loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
        T = doc2.getText()
        c = T.createTextCursor()
        for txt, style in (("Πρώτο", "Heading 1"), (LONG1, "Text body"),
                           ("Δεύτερο", "Heading 1"), (LONG2, "Text body")):
            c.ParaStyleName = style
            T.insertString(c, txt, False)
            T.insertControlCharacter(c, PARAGRAPH_BREAK, False)
        h2 = find(doc2, "Δεύτερο")
        h2.ParaAdjust = 3
        h2.CharFontName = "DejaVu Sans"
        items5, _t = F.analyze(doc2)
        check(len(items5) == 1 and items5[0].kind_label == "Επικεφαλίδα 1",
              "η 2η «Επικεφαλίδα 1» διαφέρει από την 1η")
        F.apply_items(doc2, items5)
        check(h2.ParaAdjust == find(doc2, "Πρώτο").ParaAdjust and
              h2.CharFontName == find(doc2, "Πρώτο").CharFontName, "…και διορθώθηκε")
        doc2.close(True)
        doc.close(True)
    finally:
        stop(proc, ctx)
    print("\nΑποτυχίες: %d" % len(FAILS))
    return 1 if FAILS else 0


def _portions(p):
    en = p.createEnumeration()
    while en.hasMoreElements():
        yield en.nextElement()


if __name__ == "__main__":
    raise SystemExit(main())
