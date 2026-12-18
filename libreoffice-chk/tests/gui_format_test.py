# -*- coding: utf-8 -*-
"""Δοκιμή του παραθύρου «Αυτόματη μορφοποίηση…» με γραφικό περιβάλλον.
Απαιτεί εγκατεστημένο πρόσθετο και Xvfb.

Χρήση:  xvfb-run -s "-screen 0 1600x1000x24" python3 tests/gui_format_test.py <φάκελος_εξόδου>
"""
import os
import sys
import time

from lo_helper import start, stop, desktop, HERE
from gui_test import no_tips, shot
import test_morfopoiisi

OUT = sys.argv[1] if len(sys.argv) > 1 else HERE
import gui_test
gui_test.OUT = OUT


def main():
    proc, ctx = start(port=2013, headless=False, profile=os.path.join(OUT, "guiprofile"))
    try:
        no_tips(ctx)
        doc = desktop(ctx).loadComponentFromURL("private:factory/swriter", "_blank", 0, ())
        test_morfopoiisi.build(doc)
        frame = doc.getCurrentController().getFrame()
        frame.getContainerWindow().setPosSize(0, 0, 1600, 1000, 15)
        time.sleep(2)
        shot("05_prin.png")
        disp = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.frame.DispatchHelper", ctx)
        disp.executeDispatch(frame, "service:org.ekfe.doccheck.Main?format", "", 0, ())
        time.sleep(4)
        shot("06_format_dialog.png")
        from doccheck import formatting as F
        items, _t = F.analyze(doc)
        F.apply_items(doc, items)
        time.sleep(2)
        shot("07_meta.png")
        doc.close(True)
    finally:
        stop(proc, ctx)


if __name__ == "__main__":
    main()
