# -*- coding: utf-8 -*-
"""UNO component του πρόσθετου «Έλεγχος εγγράφου».

Οι εντολές του μενού καλούν service:org.ekfe.doccheck.Main?<εντολή>
όπου <εντολή> = all | grammar | dates | links | pagination | similar | settings.
"""

import traceback

import unohelper
from com.sun.star.task import XJobExecutor, XJob

IMPLEMENTATION = "org.ekfe.doccheck.Main"
JOB_IMPLEMENTATION = "org.ekfe.doccheck.ContextMenuJob"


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


class ContextMenuJob(unohelper.Base, XJob):
    """Εκτελείται όταν ανοίγει ένα έγγραφο (Jobs.xcu) και προσθέτει στο μενού του
    δεξιού κλικ την εντολή «Εύρεση όμοιων και αντικατάσταση…»."""

    def __init__(self, ctx):
        self.ctx = ctx

    def execute(self, args):
        try:
            from doccheck import similar
            env = {}
            for a in args:
                if a.Name == "Environment":
                    env = {nv.Name: nv.Value for nv in a.Value}
            ctrl = None
            frame = env.get("Frame")
            if frame is not None:
                ctrl = frame.getController()
            elif env.get("Model") is not None:
                ctrl = env["Model"].getCurrentController()
            similar.register_context_menu(ctrl)
        except Exception:
            traceback.print_exc()
        return ()


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(DocCheck, IMPLEMENTATION, (IMPLEMENTATION,))
g_ImplementationHelper.addImplementation(ContextMenuJob, JOB_IMPLEMENTATION,
                                         ("com.sun.star.task.Job",))
