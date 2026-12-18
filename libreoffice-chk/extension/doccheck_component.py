# -*- coding: utf-8 -*-
"""UNO component του πρόσθετου «Έλεγχος εγγράφου».

Οι εντολές του μενού καλούν service:org.ekfe.doccheck.Main?<εντολή>
όπου <εντολή> = all | grammar | dates | links | pagination | settings.
"""

import traceback

import unohelper
from com.sun.star.task import XJobExecutor

IMPLEMENTATION = "org.ekfe.doccheck.Main"


class DocCheck(unohelper.Base, XJobExecutor):
    def __init__(self, ctx):
        self.ctx = ctx

    def trigger(self, arg):
        try:
            from doccheck import ui
            ui.main(self.ctx, arg)
        except Exception:
            err = traceback.format_exc()
            try:
                from doccheck.common import message_box
                message_box(self.ctx, None, "Παρουσιάστηκε σφάλμα:\n\n" + err,
                            kind="errorbox")
            except Exception:
                print(err)


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(DocCheck, IMPLEMENTATION, (IMPLEMENTATION,))
