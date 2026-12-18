# -*- coding: utf-8 -*-
"""Τρέχει όλους τους ελέγχους στο δοκιμαστικό έγγραφο (χωρίς γραφικό περιβάλλον)
και τυπώνει τα ευρήματα. Χρήση: python3 tests/run_core.py [αρχείο.odt]"""
import datetime
import os
import sys

import uno
from lo_helper import start, stop, prop, desktop, HERE
from doccheck import runner, settings as S
from doccheck.common import SEVERITY_MARK, CATEGORY_LABELS


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = args[0] if args else os.path.join(HERE, "dokimastiko.odt")
    proc, ctx = start()
    try:
        doc = desktop(ctx).loadComponentFromURL(uno.systemPathToFileUrl(os.path.abspath(path)),
                                                "_blank", 0, ())
        st = S.defaults()
        rep = runner.run(ctx, doc, st, today=datetime.date(2026, 12, 18))
        print("Ημερομηνία αναφοράς:", rep.ref_date, "-", rep.ref_source)
        for n in rep.notes:
            print("ΣΗΜΕΙΩΣΗ:", n)
        for f in rep.findings:
            print("%s [%s] σ.%s %s | ενέργειες: %s" % (
                SEVERITY_MARK[f.severity], CATEGORY_LABELS[f.category], f.page, f.message,
                [a.label for a in f.actions]))
        if "--apply" in sys.argv:
            for f in rep.findings:
                if f.category in ("dates",) and f.actions:
                    f.actions[0].func()
            for f in rep.findings:
                if f.category == "pagination" and not f.child and f.actions:
                    try:
                        print("ΣΥΜΠΙΕΣΗ:", f.actions[-1].func())
                    except Exception as ex:
                        print("ΣΥΜΠΙΕΣΗ απέτυχε:", ex)
                    break
            print("Σελίδες μετά:", doc.getCurrentController().PageCount)
            print(doc.getText().getString()[:400])
        doc.close(True)
    finally:
        stop(proc, ctx)


if __name__ == "__main__":
    main()
