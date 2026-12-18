# -*- coding: utf-8 -*-
"""Δοκιμή με γραφικό περιβάλλον: απαιτεί εγκατεστημένο το πρόσθετο και οθόνη X
(π.χ. Xvfb). Ανοίγει το δοκιμαστικό έγγραφο, εκτελεί τον έλεγχο από το μενού
και αποθηκεύει στιγμιότυπα οθόνης.

Χρήση:  xvfb-run -s "-screen 0 1600x1000x24" python3 tests/gui_test.py <φάκελος_εξόδου>
"""
import os
import subprocess
import sys
import threading
import time

import uno
from lo_helper import start, stop, prop, desktop, HERE

OUT = sys.argv[1] if len(sys.argv) > 1 else HERE


def shot(name):
    path = os.path.join(OUT, name)
    subprocess.run(["import", "-window", "root", path], check=False)
    print("στιγμιότυπο:", path)


def dispatch(ctx, frame, url):
    helper = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.DispatchHelper", ctx)
    helper.executeDispatch(frame, url, "", 0, ())


def no_tips(ctx):
    """Απενεργοποιεί το «Did you know?» στο δοκιμαστικό προφίλ."""
    cp = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.configuration.ConfigurationProvider", ctx)
    acc = cp.createInstanceWithArguments(
        "com.sun.star.configuration.ConfigurationUpdateAccess",
        (prop("nodepath", "/org.openoffice.Office.Common/Misc"),))
    acc.ShowTipOfTheDay = False
    acc.commitChanges()


def main():
    proc, ctx = start(port=2003, headless=False,
                      profile=os.path.join(OUT, "guiprofile"))
    try:
        no_tips(ctx)
        doc = desktop(ctx).loadComponentFromURL(
            uno.systemPathToFileUrl(os.path.join(HERE, "dokimastiko.odt")), "_blank", 0, ())
        frame = doc.getCurrentController().getFrame()
        win = frame.getContainerWindow()
        win.setPosSize(0, 0, 1600, 1000, 15)
        time.sleep(3)
        shot("01_menu.png")
        mode = sys.argv[2] if len(sys.argv) > 2 else "all"
        t = threading.Thread(target=dispatch, args=(ctx, frame,
                                                    "service:org.ekfe.doccheck.Main?" + mode))
        t.daemon = True
        t.start()
        time.sleep(15)
        shot("02_%s.png" % mode)
    finally:
        try:
            doc.close(True)
        except Exception:
            pass
        stop(proc, ctx)


if __name__ == "__main__":
    main()
