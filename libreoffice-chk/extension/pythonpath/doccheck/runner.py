# -*- coding: utf-8 -*-
"""Εκτέλεση των ελέγχων και συγκέντρωση αποτελεσμάτων."""

import datetime
import traceback

from . import textmap, dates, grammar, links, pagination, ignores
from .common import SEVERITY_ORDER


class Report(object):
    def __init__(self):
        self.findings = []
        self.notes = []
        self.ref_date = None
        self.ref_source = ""
        self.ran = []


class Progress(object):
    def __init__(self, frame):
        self.ind = None
        try:
            self.ind = frame.createStatusIndicator()
            self.ind.start("Έλεγχος εγγράφου…", 100)
        except Exception:
            self.ind = None
        self.base, self.span = 0, 100

    def stage(self, text, base, span):
        self.base, self.span = base, span
        if self.ind:
            try:
                self.ind.setText(text)
                self.ind.setValue(base)
            except Exception:
                pass

    def __call__(self, k, n):
        if self.ind and n:
            try:
                self.ind.setValue(int(self.base + self.span * k / float(n)))
            except Exception:
                pass

    def end(self):
        if self.ind:
            try:
                self.ind.end()
            except Exception:
                pass


def _anchor(rng):
    """Επιστρέφει XTextRange για εντοπισμό σελίδας (για εικόνες: η άγκυρα)."""
    if rng is None:
        return None
    try:
        rng.getStart()
        return rng
    except Exception:
        pass
    try:
        return rng.getAnchor()
    except Exception:
        return None


def assign_pages(doc, findings):
    try:
        ctrl = doc.getCurrentController()
        vc = ctrl.getViewCursor()
        saved = ctrl.getSelection()
    except Exception:
        return
    try:
        for f in findings:
            if f.page is not None:
                continue
            a = _anchor(f.rng)
            if a is None:
                continue
            try:
                vc.gotoRange(a.getStart(), False)
                f.page = vc.getPage()
            except Exception:
                f.page = None
    finally:
        try:
            ctrl.select(saved)
        except Exception:
            pass


def run(ctx, doc, settings, which=None, frame=None, today=None):
    """which: σύνολο κατηγοριών προς έλεγχο (None = σύμφωνα με τις ρυθμίσεις)."""
    rep = Report()
    if which is None:
        which = {k for k, v in settings["checks"].items() if v}
    prog = Progress(frame) if frame is not None else (lambda k, n: None)
    stage = getattr(prog, "stage", lambda *a: None)
    try:
        paras = None
        if which & {"grammar", "dates", "links"}:
            stage("Ανάγνωση κειμένου…", 0, 10)
            paras = textmap.load_paragraphs(doc)
        if "dates" in which:
            stage("Έλεγχος ημερομηνιών…", 10, 10)
            rep.ref_date, rep.ref_source = dates.reference_date(paras, doc, settings, today)
            rep.findings += _safe(rep, "Ημερομηνίες", lambda: dates.check(paras, settings,
                                                                         rep.ref_date))
            rep.ran.append("dates")
        if "grammar" in which:
            stage("Έλεγχος σύνταξης και ορθογραφίας…", 20, 40)
            res = _safe(rep, "Σύνταξη", lambda: grammar.check(ctx, paras, settings, prog))
            if res:
                rep.findings += res[0]
                rep.notes += res[1]
            rep.ran.append("grammar")
        if "links" in which:
            stage("Έλεγχος συνδέσμων…", 60, 25)
            res = _safe(rep, "Σύνδεσμοι", lambda: links.check(ctx, doc, paras, settings, prog))
            if res:
                rep.findings += res[0]
                rep.notes += res[1]
            rep.ran.append("links")
        if "pagination" in which:
            stage("Έλεγχος σελιδοποίησης…", 85, 10)
            res = _safe(rep, "Σελιδοποίηση", lambda: pagination.check(doc, settings, prog))
            if res:
                rep.findings += res[0]
                rep.notes += res[1]
            rep.ran.append("pagination")
        for f in rep.findings:
            f.make_keys()
        hidden = len(rep.findings)
        rep.findings = ignores.filter_findings(rep.findings, settings)
        hidden -= len(rep.findings)
        if hidden:
            rep.notes.append("Αγνοήθηκαν %d ευρήματα (από «Αγνόηση» ή μόνιμες αγνοήσεις)." % hidden)
        stage("Εντοπισμός σελίδων…", 95, 5)
        assign_pages(doc, rep.findings)
    finally:
        if hasattr(prog, "end"):
            prog.end()
    return rep


def _safe(rep, label, fn):
    try:
        return fn()
    except Exception:
        rep.notes.append("Σφάλμα στον έλεγχο «%s»:\n%s" % (label, traceback.format_exc()))
        return None


def sort_key(f):
    return (f.page if f.page is not None else 10 ** 6, SEVERITY_ORDER.get(f.severity, 3))
