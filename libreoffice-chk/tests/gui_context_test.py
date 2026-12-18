# -*- coding: utf-8 -*-
"""Δοκιμή του μενού δεξιού κλικ «Εύρεση όμοιων και αντικατάσταση…» με γραφικό περιβάλλον.
Απαιτεί εγκατεστημένο πρόσθετο, Xvfb και xdotool.

Χρήση:  xvfb-run -s "-screen 0 1600x1000x24" python3 tests/gui_context_test.py <φάκελος_εξόδου>
"""
import os
import subprocess
import sys
import time

from lo_helper import start, stop, desktop, HERE
from gui_test import no_tips, shot
from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK

OUT = sys.argv[1] if len(sys.argv) > 1 else HERE
import gui_test
gui_test.OUT = OUT


def key(*keys):
    subprocess.run(["xdotool", "key", "--delay", "150"] + list(keys), check=False)


def main():
    proc, ctx = start(port=2012, headless=False, profile=os.path.join(OUT, "guiprofile"))
    try:
        no_tips(ctx)
        doc = desktop(ctx).loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
        text = doc.getText()
        cur = text.createTextCursor()
        for s in ("Χανιά, 18 Δεκεμβρίου 2026",
                  "Η ΠΑΝΕΚΦΕ διοργανώνει το ετήσιο συνέδριό της. Τα μέλη της Πανέκφε "
                  "συμμετέχουν ενεργά, όπως και η Π.Α.Ν.Ε.Κ.Φ.Ε. Κρήτης.",
                  "Πληροφορίες για την πανέκφε θα βρείτε στην ιστοσελίδα της πανεκφε."):
            text.insertString(cur, s, False)
            text.insertControlCharacter(cur, PARAGRAPH_BREAK, False)
        frame = doc.getCurrentController().getFrame()
        frame.getContainerWindow().setPosSize(0, 0, 1600, 1000, 15)
        sd = doc.createSearchDescriptor()
        sd.SearchString = "πανέκφε"
        found = doc.findFirst(sd)
        doc.getCurrentController().select(found)
        frame.getContainerWindow().setFocus()
        time.sleep(3)
        key("shift+F10")                    # μενού δεξιού κλικ στη θέση της επιλογής
        time.sleep(2)
        shot("03_context_menu.png")
        key("Down", "Return")               # η πρώτη εντολή: «Εύρεση όμοιων…»
        time.sleep(4)
        shot("04_similar_dialog.png")
        print("κείμενο:", doc.getText().getString()[:80])
        doc.close(True)
    finally:
        stop(proc, ctx)


if __name__ == "__main__":
    main()
