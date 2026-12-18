# -*- coding: utf-8 -*-
"""Έλεγχος σελιδοποίησης.

Βρίσκει σελίδες όπου το κείμενο «ξεχειλίζει» μόνο για 1-2 γραμμές (στο τέλος του
εγγράφου ή πριν από αλλαγή σελίδας), σελίδες με μόνο κενές παραγράφους, και
σελίδες που τελειώνουν απότομα αφήνοντας μεγάλο κενό. Προτείνει συγκεκριμένες
αλλαγές (αναδιατύπωση παραγράφων με «ορφανή» λέξη, διαγραφή κενών γραμμών,
σμίκρυνση εικόνων, περιθώρια) και προσφέρει αυτόματη «συμπίεση».

Όλες οι μετρήσεις γίνονται με τον view cursor (μονάδες 1/100 mm).
"""

from .common import Finding, Action

MM100_PER_PT = 35.28


def _is_para(el):
    return el.supportsService("com.sun.star.text.Paragraph")


def _is_table(el):
    return el.supportsService("com.sun.star.text.TextTable")


def _start(el):
    if _is_table(el):
        return el.getCellByName(el.getCellNames()[0]).getText().getStart()
    return el.getStart()


def _end(el):
    if _is_table(el):
        names = el.getCellNames()
        return el.getCellByName(names[-1]).getText().getEnd()
    return el.getEnd()


def _break_value(el):
    try:
        return el.BreakType.value
    except Exception:
        return "NONE"


def _breaks_before(el):
    if _break_value(el) in ("PAGE_BEFORE", "PAGE_BOTH"):
        return True
    try:
        return bool(el.PageDescName)
    except Exception:
        return False


def _breaks_after(el):
    return _break_value(el) in ("PAGE_AFTER", "PAGE_BOTH")


def _is_empty(el):
    if not _is_para(el):
        return False
    try:
        if el.getString().strip():
            return False
        ce = el.createContentEnumeration("com.sun.star.text.TextContent")
        if ce.hasMoreElements():
            return False     # περιέχει αγκυρωμένη εικόνα/πλαίσιο
        portions = el.createEnumeration()
        while portions.hasMoreElements():
            if portions.nextElement().TextPortionType not in ("Text", "SoftPageBreak"):
                return False  # εικόνα ως χαρακτήρας, πεδίο, σελιδοδείκτης κ.λπ.
    except Exception:
        return False
    return True


class Layout(object):
    def __init__(self, doc):
        self.doc = doc
        self.ctrl = doc.getCurrentController()
        self.vc = self.ctrl.getViewCursor()

    def page_of(self, rng):
        self.vc.gotoRange(rng, False)
        return self.vc.getPage()

    def y_of(self, rng):
        self.vc.gotoRange(rng, False)
        return self.vc.getPosition().Y

    def page_count(self):
        try:
            return self.ctrl.PageCount
        except Exception:
            self.vc.jumpToLastPage()
            return self.vc.getPage()

    def page_style(self, page):
        self.vc.jumpToPage(page)
        name = self.vc.PageStyleName
        return self.doc.getStyleFamilies().getByName("PageStyles").getByName(name)

    def page_start_y(self, page):
        self.vc.jumpToPage(page)
        self.vc.jumpToStartOfPage()
        return self.vc.getPosition().Y

    def page_end_y(self, page):
        self.vc.jumpToPage(page)
        self.vc.jumpToEndOfPage()
        return self.vc.getPosition().Y

    def count_lines(self, page, end_y, cap=20):
        """Μετρά τις γραμμές της σελίδας από την αρχή της μέχρι το end_y."""
        vc = self.vc
        vc.jumpToPage(page)
        vc.jumpToStartOfPage()
        if vc.getPage() != page:
            return 0
        lines = 1
        for _ in range(cap):
            y = vc.getPosition().Y
            if not vc.goDown(1, False):
                break
            if vc.getPage() != page:
                break
            ny = vc.getPosition().Y
            if ny <= y or ny > end_y + 5:
                break
            lines += 1
        return lines


def _line_height(el):
    """Εκτίμηση ύψους γραμμής (1/100 mm) μιας παραγράφου."""
    try:
        h = el.CharHeight * MM100_PER_PT * 1.17
        ls = el.ParaLineSpacing
        if ls.Mode == 0:
            h *= ls.Height / 100.0
        elif ls.Mode in (1, 3):
            h = max(h, ls.Height) if ls.Mode == 1 else ls.Height
        return max(200, int(h))
    except Exception:
        return 490


def _segments(elements):
    segs = []
    start = 0
    for i, el in enumerate(elements):
        if i > 0 and (_breaks_before(el) or _breaks_after(elements[i - 1])):
            segs.append((start, i - 1))
            start = i
    if elements:
        segs.append((start, len(elements) - 1))
    return segs


def _remove_paragraph(para):
    """Διαγράφει μια (κενή) παράγραφο ενώνοντάς τη με την προηγούμενη."""
    text = para.getText()
    c = text.createTextCursorByRange(para.getStart())
    if c.goLeft(1, True):
        c.setString("")
        return True
    c = text.createTextCursorByRange(para.getEnd())
    if c.goRight(1, True):
        c.setString("")
        return True
    return False


# ------------------------------------------------------------------ ενέργειες

def _act_remove_empties(paras):
    def _do():
        n = 0
        for p in reversed(paras):
            try:
                if _is_empty(p) and _remove_paragraph(p):
                    n += 1
            except Exception:
                pass
        return "Διαγράφηκαν %d κενές παράγραφοι." % n
    return _do


def _act_scale(obj, factor):
    def _do():
        from com.sun.star.awt import Size
        s = obj.Size
        obj.Size = Size(int(s.Width * factor), int(s.Height * factor))
        return "Η εικόνα σμικρύνθηκε στο %d%%." % round(factor * 100)
    return _do


def _act_margin(style, new_bottom):
    def _do():
        style.BottomMargin = int(new_bottom)
        return "Το κάτω περιθώριο του στυλ σελίδας «%s» έγινε %.1f cm." % (
            style.getName(), new_bottom / 1000.0)
    return _do


def _act_compress(doc, layout, paras, end_rng, last_page):
    def _do():
        um = doc.getUndoManager()
        um.enterUndoContext("Συμπίεση για να χωρέσει στη σελίδα")
        success = None
        try:
            orig = []
            for p in paras:
                try:
                    ls = p.ParaLineSpacing
                    orig.append((p, p.ParaTopMargin, p.ParaBottomMargin, ls.Mode, ls.Height))
                except Exception:
                    pass

            def spacing(f):
                for p, top, bottom, _m, _h in orig:
                    p.ParaTopMargin = int(top * f)
                    p.ParaBottomMargin = int(bottom * f)

            def linesp(f):
                for p, _t, _b, mode, height in orig:
                    if mode == 0:
                        ls = p.ParaLineSpacing
                        ls.Height = int(height * f)
                        p.ParaLineSpacing = ls

            def font(delta):
                for p, _t, _b, _m, _h in orig:
                    enum = p.createEnumeration()
                    while enum.hasMoreElements():
                        por = enum.nextElement()
                        try:
                            if por.TextPortionType == "Text":
                                por.CharHeight = max(6.0, por.CharHeight - delta)
                        except Exception:
                            pass

            steps = [
                ("μείωση διαστήματος παραγράφων κατά 25%", lambda: spacing(0.75)),
                ("μείωση διαστήματος παραγράφων κατά 50%", lambda: spacing(0.5)),
                ("διάστιχο 95%", lambda: linesp(0.95)),
                ("διάστιχο 90%", lambda: linesp(0.90)),
                ("μέγεθος γραμμάτων −0,5 pt", lambda: font(0.5)),
            ]
            applied = []
            for label, fn in steps:
                fn()
                applied.append(label)
                if layout.page_of(end_rng) < last_page:
                    success = applied
                    break
        finally:
            um.leaveUndoContext()
        if success:
            return ("Το κείμενο χωράει πλέον σε μία σελίδα λιγότερη. Εφαρμόστηκαν: %s.\n"
                    "Μπορείτε να το αναιρέσετε με Ctrl+Z." % ", ".join(success))
        um.undo()
        raise RuntimeError("Η αυτόματη συμπίεση δεν αρκεί χωρίς ορατή αλλοίωση της μορφής. "
                           "Δοκιμάστε τις μεμονωμένες προτάσεις (αναδιατύπωση, εικόνες, "
                           "περιθώρια). Δεν έγινε καμία αλλαγή.")
    return _do


# ------------------------------------------------------------------ ανάλυση

def _suggestions(doc, layout, elements, i0, i1, last_page, lines, end_rng):
    """Προτάσεις για να «μαζευτούν» `lines` γραμμές στη σελίδα last_page-1."""
    subs = []
    prev_page = last_page - 1
    seg = elements[i0:i1 + 1]
    seg_paras = [el for el in seg if _is_para(el)]
    line_h = _line_height(seg_paras[-1]) if seg_paras else 490
    need = lines * line_h

    # παράγραφοι στις 2 τελευταίες σελίδες του τμήματος
    near = []
    for el in reversed(seg):
        try:
            pe = layout.page_of(_end(el))
        except Exception:
            continue
        if pe < prev_page:
            break
        near.append(el)
    near.reverse()

    empties = [el for el in near if _is_empty(el)]
    if empties:
        f = Finding("pagination", "info",
                    "  ↳ %d κενές παράγραφοι στις τελευταίες σελίδες" % len(empties),
                    details="Κενές γραμμές που χρησιμοποιούνται για απόσταση. Η διαγραφή τους "
                            "κερδίζει περίπου %d γραμμή(-ές)." % len(empties),
                    rng=empties[0].getStart(), child=True,
                    actions=[Action("Διαγραφή των κενών παραγράφων", _act_remove_empties(empties))])
        subs.append(f)

    vc = layout.vc
    for el in near:
        if not _is_para(el) or _is_empty(el):
            continue
        try:
            vc.gotoRange(el.getStart(), False)
            y0 = vc.getPosition().Y
            vc.gotoRange(el.getEnd(), False)
            y1 = vc.getPosition().Y
            if y1 <= y0:
                continue
            vc.gotoStartOfLine(True)
            last = vc.getString()
            vc.collapseToEnd()
        except Exception:
            continue
        words = last.split()
        if words and (len(words) <= 2 or len(last.strip()) <= 12):
            sample = el.getString()
            sample = (sample[:60] + "…") if len(sample) > 60 else sample
            subs.append(Finding(
                "pagination", "info",
                "  ↳ Παράγραφος με «%s» μόνο στην τελευταία της γραμμή" % last.strip(),
                details=("Η τελευταία γραμμή της παραγράφου «%s» έχει μόνο %d λέξη(-εις). "
                         "Μια μικρή αναδιατύπωση (π.χ. αφαίρεση μιας περιττής λέξης ή "
                         "συντομότερη διατύπωση) κερδίζει μία ολόκληρη γραμμή." % (
                             sample, len(words))),
                rng=el.getText().createTextCursorByRange(el), child=True))

    # εικόνες / αντικείμενα στις τελευταίες σελίδες
    objs = []
    for getter in ("getGraphicObjects", "getEmbeddedObjects"):
        try:
            coll = getattr(doc, getter)()
            for n in coll.getElementNames():
                objs.append((n, coll.getByName(n)))
        except Exception:
            pass
    for name, obj in objs:
        try:
            pg = layout.page_of(obj.getAnchor())
            if pg not in (prev_page, last_page):
                continue
            h = obj.Size.Height
        except Exception:
            continue
        if h <= 0:
            continue
        factor = (h - need - 150) / float(h)
        if factor < 0.55:
            continue
        factor = int(factor * 100) / 100.0
        subs.append(Finding(
            "pagination", "info",
            "  ↳ Σμίκρυνση «%s» στο %d%%" % (name, round(factor * 100)),
            details=("Το αντικείμενο «%s» (σελίδα %d) έχει ύψος %.1f cm. Αν μειωθεί στο %d%% "
                     "(ύψος %.1f cm) ελευθερώνεται χώρος περίπου %d γραμμών." % (
                         name, pg, h / 1000.0, round(factor * 100), h * factor / 1000.0, lines)),
            rng=obj, child=True,
            actions=[Action("Σμίκρυνση στο %d%%" % round(factor * 100), _act_scale(obj, factor))]))

    # διάστημα παραγράφων
    spacing = 0
    for el in near:
        if _is_para(el):
            try:
                spacing += el.ParaTopMargin + el.ParaBottomMargin
            except Exception:
                pass
    if spacing >= need * 0.8:
        subs.append(Finding(
            "pagination", "info",
            "  ↳ Μείωση απόστασης ανάμεσα στις παραγράφους",
            details=("Οι παράγραφοι των δύο τελευταίων σελίδων έχουν συνολικά %.1f cm "
                     "απόσταση πάνω/κάτω. Μια μείωση κατά %.1f cm αρκεί (Μορφή › Παράγραφος › "
                     "Εσοχές και αποστάσεις)." % (spacing / 1000.0, need / 1000.0)),
            rng=None, child=True))

    # περιθώριο σελίδας
    try:
        style = layout.page_style(prev_page)
        bottom = style.BottomMargin
        if bottom - need >= 1000:
            new_bottom = bottom - need - 100
            subs.append(Finding(
                "pagination", "info",
                "  ↳ Κάτω περιθώριο %.1f → %.1f cm" % (bottom / 1000.0, new_bottom / 1000.0),
                details=("Μείωση του κάτω περιθωρίου του στυλ σελίδας «%s» κατά %.1f cm. "
                         "Προσοχή: αφορά όλες τις σελίδες με αυτό το στυλ." % (
                             style.getName(), (bottom - new_bottom) / 1000.0)),
                rng=None, child=True,
                actions=[Action("Αλλαγή κάτω περιθωρίου σε %.1f cm" % (new_bottom / 1000.0),
                                _act_margin(style, new_bottom))]))
    except Exception:
        pass
    return subs


def check(doc, settings, progress=None):
    opts = settings["pagination"]
    max_lines = int(opts.get("max_lines", 2) or 2)
    findings, notes = [], []
    layout = Layout(doc)
    ctrl = layout.ctrl
    try:
        saved = ctrl.getSelection()
    except Exception:
        saved = None
    try:
        elements = []
        enum = doc.getText().createEnumeration()
        while enum.hasMoreElements():
            el = enum.nextElement()
            if _is_para(el) or _is_table(el):
                elements.append(el)
        segs = _segments(elements)
        total_pages = layout.page_count()
        for k, (i0, i1) in enumerate(segs):
            if progress:
                progress(k, len(segs))
            try:
                first_page = layout.page_of(_start(elements[i0]))
                end_page = layout.page_of(_end(elements[i1]))
            except Exception:
                continue
            # 1. σελίδες με μόνο κενές παραγράφους στο τέλος του τμήματος
            j = i1
            while j > i0 and _is_empty(elements[j]):
                j -= 1
            if j < i1 and opts.get("empty_pages", True):
                content_page = layout.page_of(_end(elements[j]))
                if content_page < end_page:
                    tail = elements[j + 1:i1 + 1]
                    findings.append(Finding(
                        "pagination", "warning",
                        "Σελίδα %d: περιέχει μόνο κενές παραγράφους" % end_page,
                        details=("Η σελίδα %d δημιουργείται μόνο από %d κενές παραγράφους "
                                 "(κενές γραμμές) στο τέλος του κειμένου. Αν τυπωθεί, θα βγει "
                                 "λευκή σελίδα." % (end_page, len(tail))),
                        rng=tail[0].getStart(),
                        actions=[Action("Διαγραφή των κενών παραγράφων", _act_remove_empties(tail))]))
                    findings[-1].page = end_page
                    end_page = content_page
            if end_page <= first_page:
                continue
            end_rng = _end(elements[j])
            end_y = layout.y_of(end_rng)
            lines = layout.count_lines(end_page, end_y, cap=max_lines + 1)
            if lines < 1 or lines > max_lines:
                continue
            # έλεγχος ότι δεν υπάρχει μεγάλο αντικείμενο στη σελίδα (π.χ. εικόνα)
            start_y = layout.page_start_y(end_page)
            line_h = _line_height(elements[j]) if _is_para(elements[j]) else 490
            if end_y - start_y > (lines + 1) * line_h * 1.6:
                continue
            is_last = (i1 == len(elements) - 1)
            where = "στο τέλος του εγγράφου" if is_last else "πριν από αλλαγή σελίδας"
            main = Finding(
                "pagination", "warning",
                "Σελίδα %d: μόνο %d γραμμή(-ές) %s" % (end_page, lines, where),
                details=("Το κείμενο της σελίδας %d «ξεχειλίζει» στη σελίδα %d κατά μόνο %d "
                         "γραμμή(-ές). Με μικρές αλλαγές μπορεί να χωρέσει στην προηγούμενη "
                         "σελίδα. Δείτε τις προτάσεις παρακάτω ή δοκιμάστε την «Αυτόματη "
                         "συμπίεση» (αναιρείται με Ctrl+Z)." % (end_page - 1, end_page, lines)),
                rng=end_rng)
            seg_paras = [el for el in elements[i0:j + 1] if _is_para(el)]
            main.actions.append(Action("Αυτόματη συμπίεση (διάστημα/διάστιχο/γραμματοσειρά)",
                                       _act_compress(doc, layout, seg_paras, end_rng, end_page)))
            main.page = end_page
            findings.append(main)
            for s in _suggestions(doc, layout, elements, i0, j, end_page, lines, end_rng):
                if s.rng is None:
                    s.page = end_page - 1
                findings.append(s)
        notes.append("Σελίδες εγγράφου: %d." % total_pages)
    finally:
        if saved is not None:
            try:
                ctrl.select(saved)
            except Exception:
                pass
    return findings, notes
