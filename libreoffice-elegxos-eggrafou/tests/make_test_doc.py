# -*- coding: utf-8 -*-
"""Δημιουργεί το tests/dokimastiko.odt με σκόπιμα λάθη για όλους τους ελέγχους.

Χρήση:  python3 tests/make_test_doc.py
"""
import os
import struct
import sys
import zlib

import uno
from lo_helper import start, stop, prop, desktop, HERE

from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK
from com.sun.star.style.BreakType import PAGE_BEFORE
from com.sun.star.awt import Size


def png(path, w=200, h=120):
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            row += bytes(((x * 255) // w, (y * 255) // h, 160))
        rows.append(bytes(row))
    data = zlib.compress(b"".join(rows))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", data) + chunk(b"IEND", b""))


LOREM = ("Στο εργαστήριο φυσικών επιστημών οι μαθητές πραγματοποιούν πειράματα με απλά "
         "υλικά, καταγράφουν μετρήσεις και συζητούν τα αποτελέσματα με τον εκπαιδευτικό. "
         "Η διαδικασία αυτή ενισχύει την κατανόηση των εννοιών και καλλιεργεί την "
         "επιστημονική σκέψη.")


def main():
    out = os.path.join(HERE, "dokimastiko.odt")
    img = os.path.join(HERE, "eikona.png")
    png(img)
    proc, ctx = start()
    try:
        doc = desktop(ctx).loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
        text = doc.getText()
        cur = text.createTextCursor()

        def para(s, link=None):
            if link:
                text.insertString(cur, s[0], False)
                start_ = cur.getEnd()
                text.insertString(cur, s[1], False)
                rng = text.createTextCursorByRange(start_)
                rng.gotoRange(cur.getEnd(), True)
                rng.HyperLinkURL = link
                text.insertString(cur, s[2], False)
            else:
                text.insertString(cur, s, False)
            text.insertControlCharacter(cur, PARAGRAPH_BREAK, False)

        para("Χανιά, 18 Δεκεμβρίου 2026")
        para("")
        para("Θέμα: Πρόσκληση σε επιμορφωτική συνάντηση")
        para("Σας προσκαλούμε στην συνάντηση που θα γίνει την Παρασκευή 16 Δεκεμβρίου 2026 "
             "στις 10:00 στο εργαστήριο. Η δεύτερη συνάντηση θα γίνει την Τρίτη 22/12/2026.")
        para("Το πρόγραμμα περιλαμβάνει  επίδειξη πειραμάτων ,συζήτηση και το το εργαστήριο "
             "ανοιχτών θυρών.Η είσοδος είναι ελεύθερη. Θα έρθετε? Η ΑΘΉΝΑ και η Κρήτη "
             "συμμετέχουν με καλo διάθεση (χωρίς εγγραφή.")
        para("Δεν θέλουμε τη αναβολή της συνάντησης, γιατί η 30 Φεβρουαρίου 2027 είναι "
             "πολύ αργά. Κλείσαμε επίσης την Κυριακή 25 Δεκεμβρίου.")
        para(("Πληροφορίες στον ιστότοπο ", "LibreOffice", " και στη σελίδα "),
             link="https://www.libreoffice.org/")
        para(("Δείτε επίσης ", "αυτή τη σελίδα", " (σπασμένος σύνδεσμος)."),
             link="https://www.libreoffice.org/this-page-does-not-exist-404")
        para("Διεύθυνση χωρίς σύνδεσμο: www.example.com και https://example.org/test.")
        para(("Εσωτερικός σύνδεσμος ", "προς ανύπαρκτο σελιδοδείκτη", "."), link="#Παράρτημα")
        # γέμισμα ώστε να «ξεχειλίσει» 1 γραμμή στη σελίδα 2
        for i in range(3):
            para(LOREM)
        # εικόνα
        g = doc.createInstance("com.sun.star.text.TextGraphicObject")
        g.GraphicURL = uno.systemPathToFileUrl(img)
        g.AnchorType = uno.Enum("com.sun.star.text.TextContentAnchorType", "AS_CHARACTER")
        g.Size = Size(9000, 5400)
        g.Name = "Σχήμα1"
        text.insertTextContent(cur, g, False)
        text.insertControlCharacter(cur, PARAGRAPH_BREAK, False)
        para("")
        para("")
        para("Με τιμή,")
        ctrl = doc.getCurrentController()
        filler = 0
        while ctrl.PageCount < 2 and filler < 200:
            para(LOREM if filler % 3 else "Σημείωση %d για τη διοργάνωση της εκδήλωσης." % filler)
            filler += 1
        # τώρα η σελίδα 2 έχει τουλάχιστον μία γραμμή· κρατάμε μία γραμμή επιπλέον
        para("Ο Υπεύθυνος του ΕΚΦΕ")
        # ενότητα 2: νέα σελίδα με κείμενο και κενές παράγραφοι στο τέλος (λευκή σελίδα)
        text.insertString(cur, "Παράρτημα: Δεύτερη ενότητα", False)
        cur.BreakType = PAGE_BEFORE
        text.insertControlCharacter(cur, PARAGRAPH_BREAK, False)
        cur.BreakType = uno.Enum("com.sun.star.style.BreakType", "NONE")
        for i in range(4):
            para(LOREM)
        while ctrl.PageCount < 4:
            para("")
        print("Σελίδες:", ctrl.PageCount)
        doc.storeToURL(uno.systemPathToFileUrl(out), (prop("FilterName", "writer8"),))
        doc.close(True)
        print("Αποθηκεύτηκε:", out)
    finally:
        stop(proc, ctx)


if __name__ == "__main__":
    main()
