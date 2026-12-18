# -*- coding: utf-8 -*-
"""Εύρεση όμοιων λέξεων/φράσεων/παραγράφων και αντικατάσταση.

Από το δεξί κλικ σε επιλεγμένη λέξη ή παράγραφο: βρίσκει στο έγγραφο ό,τι μοιάζει
(αγνοώντας τόνους, κεφαλαία, τελείες αρκτικόλεξων και μικρές γραμματικές ή ορθογραφικές
διαφορές) και αντικαθιστά τα ευρήματα με κείμενο που ορίζει ο χρήστης.
"""

import difflib
import re

import traceback
import uno
import unohelper
from com.sun.star.ui import XContextMenuInterceptor

from . import textmap
from . import settings as S
from .common import fold, create, message_box, strip_accents, has_greek

TOKEN_RE = re.compile(r"[^\W_]+(?:[.'’\-][^\W_]+)*\.?", re.UNICODE)
COMMAND = "service:org.ekfe.doccheck.Main?similar"
MENU_TEXT = "Εύρεση όμοιων και αντικατάσταση…"
PARAGRAPH_WORDS = 9          # από τόσες λέξεις και πάνω: σύγκριση παραγράφων


# ------------------------------------------------------------------ σύγκριση

def key(s):
    """Κλειδί σύγκρισης: πεζά, χωρίς τόνους, χωρίς τελείες/αποστρόφους/ενωτικά."""
    k = fold(s)
    k = re.sub(r"[.\u00b7'’\u00ad\-]", "", k)
    return " ".join(k.split())


def similarity(a, b):
    if a == b:
        return 1.0
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sm.ratio()


def _tokens(text):
    """Λέξεις της παραγράφου (με αρκτικόλεξα όπως «Π.Α.Ν.Ε.Κ.Φ.Ε.»)."""
    out = []
    for mo in TOKEN_RE.finditer(text):
        s, e = mo.start(), mo.end()
        word = mo.group()
        # η τελεία στο τέλος ανήκει στη λέξη μόνο αν είναι αρκτικόλεξο (έχει κι άλλες τελείες)
        if word.endswith(".") and "." not in word[:-1]:
            e -= 1
        out.append((s, e))
    return out


def is_paragraph_query(query):
    return len(TOKEN_RE.findall(query)) >= PARAGRAPH_WORDS or "\n" in query.strip()


class Match(object):
    def __init__(self, para, start, end, text, score):
        self.para = para
        self.start, self.end = start, end
        self.text = text
        self.score = score
        self.rng = para.range(start, end)
        self.page = None
        self.done = False


def find_similar(paras, query, threshold=0.75):
    """Επιστρέφει λίστα Match, ταξινομημένη κατά σειρά στο έγγραφο."""
    q = key(query)
    if not q:
        return []
    matches = []
    if is_paragraph_query(query):
        ql = len(q)
        for p in paras:
            t = p.text.strip()
            if not t:
                continue
            c = key(t)
            if not c or abs(len(c) - ql) > max(ql, len(c)) * (1 - threshold) + 2:
                continue
            sm = difflib.SequenceMatcher(None, q, c, autojunk=False)
            if sm.real_quick_ratio() < threshold or sm.quick_ratio() < threshold:
                continue
            r = 1.0 if q == c else sm.ratio()
            if r >= threshold:
                lead = len(p.text) - len(p.text.lstrip())
                matches.append(Match(p, lead, lead + len(t), t, r))
        return matches

    n = len(TOKEN_RE.findall(query)) or 1
    qlen = len(q.replace(" ", ""))
    # πολύ σύντομες λέξεις: μόνο ακριβής (χωρίς τόνους/κεφαλαία) αντιστοίχιση
    thr = 1.0 if qlen <= 3 else (max(threshold, 0.8) if qlen <= 5 else threshold)
    for p in paras:
        if not p.text.strip():
            continue
        toks = _tokens(p.text)
        found = []
        for i in range(len(toks) - n + 1):
            s, e = toks[i][0], toks[i + n - 1][1]
            # οι λέξεις της φράσης πρέπει να χωρίζονται μόνο με κενά
            if n > 1 and any(p.text[toks[j][1]:toks[j + 1][0]].strip() not in ("", "-")
                             for j in range(i, i + n - 1)):
                continue
            c = key(p.text[s:e])
            if not c or abs(len(c) - len(q)) > len(q) * (1 - thr) + 3:
                continue
            r = similarity(q, c)
            if r >= thr:
                found.append((r, s, e))
        # μη επικαλυπτόμενα, προτιμώντας τα πιο όμοια
        taken = []
        for r, s, e in sorted(found, key=lambda x: -x[0]):
            if all(e <= a or s >= b for a, b in taken):
                taken.append((s, e))
                matches.append(Match(p, s, e, p.text[s:e], r))
    matches.sort(key=lambda m: (m.para.index, m.start))
    return matches


def adapt_case(found, replacement, upper_context=False):
    """Προσαρμόζει την κεφαλαιοποίηση της αντικατάστασης στο εύρημα:
    - σε κείμενο γραμμένο όλο με ΚΕΦΑΛΑΙΑ (π.χ. τίτλος) → ΚΕΦΑΛΑΙΑ χωρίς τόνους,
    - αν το εύρημα ξεκινά με κεφαλαίο (π.χ. αρχή πρότασης) → πρώτο γράμμα κεφαλαίο.
    Δεν μετατρέπει ποτέ κεφαλαία σε πεζά (για να μη χαλάνε κύρια ονόματα), και ένα
    αρκτικόλεξο με κεφαλαία μέσα σε κανονικό κείμενο δεν κάνει την αντικατάσταση ΚΕΦΑΛΑΙΑ."""
    letters = [c for c in found if c.isalpha()]
    if upper_context and len(letters) > 1 and all(c.isupper() for c in letters):
        return strip_accents(replacement).upper() if has_greek(replacement) else replacement.upper()
    if letters and letters[0].isupper() and replacement[:1].islower():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def upper_context(text, start, end, words=3):
    """Αληθές αν οι γειτονικές λέξεις είναι όλες κεφαλαίες (π.χ. τίτλος με κεφαλαία)."""
    before = re.findall(r"[^\W\d_]{2,}", text[:start])[-words:]
    after = re.findall(r"[^\W\d_]{2,}", text[end:])[:words]
    near = before + after
    return bool(near) and all(w.isupper() for w in near)


# ------------------------------------------------------------------ επιλογή

def selected_text(doc):
    """Επιστρέφει το επιλεγμένο κείμενο· αν δεν υπάρχει επιλογή, τη λέξη στη θέση του δρομέα."""
    try:
        sel = doc.getCurrentController().getSelection()
        rng = sel.getByIndex(0) if hasattr(sel, "getByIndex") and sel.getCount() else None
    except Exception:
        rng = None
    if rng is None:
        return ""
    try:
        s = rng.getString()
    except Exception:
        return ""
    if s.strip():
        return s.strip()
    try:
        c = rng.getText().createTextCursorByRange(rng)
        if not c.isStartOfWord():
            c.gotoStartOfWord(False)
        c.gotoEndOfWord(True)
        return c.getString().strip()
    except Exception:
        return ""


# ------------------------------------------------------------------ μενού δεξιού κλικ

class ContextMenu(unohelper.Base, XContextMenuInterceptor):
    def notifyContextMenuExecute(self, event):
        try:
            cont = event.ActionTriggerContainer
            trig = cont.createInstance("com.sun.star.ui.ActionTrigger")
            trig.setPropertyValue("Text", MENU_TEXT)
            trig.setPropertyValue("CommandURL", COMMAND)
            sep = cont.createInstance("com.sun.star.ui.ActionTriggerSeparator")
            sep.setPropertyValue("SeparatorType", 0)
            cont.insertByIndex(0, trig)
            cont.insertByIndex(1, sep)
            return uno.Enum("com.sun.star.ui.ContextMenuInterceptorAction", "EXECUTE_MODIFIED")
        except Exception:
            traceback.print_exc()
            return uno.Enum("com.sun.star.ui.ContextMenuInterceptorAction", "IGNORED")


_REGISTERED = []    # (controller, interceptor) — κρατά ζωντανούς τους interceptors


def register_context_menu(controller):
    """Προσθέτει την εντολή στο μενού δεξιού κλικ ενός εγγράφου Writer (μία φορά)."""
    if controller is None:
        return False
    try:
        model = controller.getModel()
        if model is None or not model.supportsService("com.sun.star.text.TextDocument"):
            return False
    except Exception:
        return False
    for c, _i in _REGISTERED:
        try:
            if c == controller:
                return False
        except Exception:
            pass
    icpt = ContextMenu()
    controller.registerContextMenuInterceptor(icpt)
    _REGISTERED.append((controller, icpt))
    return True


def register_all_open(ctx):
    """Καταχώριση σε όλα τα ήδη ανοιχτά έγγραφα Writer."""
    try:
        comps = create(ctx, "com.sun.star.frame.Desktop").getComponents().createEnumeration()
        while comps.hasMoreElements():
            m = comps.nextElement()
            try:
                register_context_menu(m.getCurrentController())
            except Exception:
                pass
    except Exception:
        pass


# ------------------------------------------------------------------ παράθυρο

class SimilarDialog(object):
    def __init__(self, ctx, doc, query):
        from .ui import Dialog, _Listener, _set_list, _parent_window
        self._set_list = _set_list
        self.ctx, self.doc = ctx, doc
        self.matches = []
        self.paras = None
        st = S.load(ctx)
        self.history = st.get("replace_history", [])
        self.memory = st.get("replacements", {})
        d = self.d = Dialog(ctx, "Εύρεση όμοιων και αντικατάσταση", 390, 250)
        d.add("FixedText", "l_q", 6, 8, 70, 10, Label="Αναζήτηση:")
        d.add("Edit", "q", 78, 6, 240, 12, Text=query)
        d.add("Button", "b_search", 322, 5, 62, 14, Label="Αναζήτηση", DefaultButton=True)
        d.add("FixedText", "l_thr", 6, 25, 70, 10, Label="Ομοιότητα από:")
        d.add("NumericField", "thr", 78, 23, 34, 12, Value=float(st.get("similar_threshold", 75)),
              ValueMin=40.0, ValueMax=100.0, DecimalAccuracy=0, Spin=True)
        d.add("FixedText", "l_pct", 115, 25, 14, 10, Label="%")
        d.add("FixedText", "mode", 132, 25, 252, 10, Label="")
        d.add("ListBox", "lst", 6, 40, 378, 112, StringItemList=(), MultiSelection=True)
        d.add("FixedText", "l_rep", 6, 160, 72, 10, Label="Αντικατάσταση με:")
        d.add("ComboBox", "rep", 78, 158, 306, 12, Dropdown=True,
              StringItemList=tuple(self.history))
        d.add("CheckBox", "case", 78, 174, 306, 10, State=1,
              Label="Προσαρμογή κεφαλαίων (αρχή πρότασης, τίτλοι με ΚΕΦΑΛΑΙΑ)")
        d.add("Button", "b_all_sel", 6, 190, 66, 14, Label="Επιλογή όλων")
        d.add("Button", "b_rep_sel", 76, 190, 112, 14, Label="Αντικατάσταση επιλεγμένων")
        d.add("Button", "b_rep_all", 192, 190, 96, 14, Label="Αντικατάσταση όλων")
        d.add("Button", "b_close", 322, 190, 62, 14, Label="Κλείσιμο")
        d.add("FixedText", "status", 6, 210, 378, 34, MultiLine=True, Label=(
            "Οι λέξεις συγκρίνονται χωρίς τόνους, κεφαλαία και τελείες αρκτικόλεξων· "
            "βρίσκονται και μορφές με μικρές γραμματικές ή ορθογραφικές διαφορές. "
            "Επιλέξτε εύρημα για να το δείτε στο έγγραφο."))
        d.on_click("b_search", lambda ev: self.search())
        d.on_click("b_all_sel", lambda ev: self.select_all())
        d.on_click("b_rep_sel", lambda ev: self.replace(only_selected=True))
        d.on_click("b_rep_all", lambda ev: self.replace(only_selected=False))
        d.on_click("b_close", lambda ev: self.close())
        sel = _Listener(on_item=lambda ev: self.on_select())
        win = _Listener(on_close=lambda ev: self.close())
        d.listeners += [sel, win]
        d.ctl("lst").addItemListener(sel)
        d.create_peer(_parent_window(doc))
        try:
            d.dialog.addTopWindowListener(win)
        except Exception:
            pass
        remembered = self.memory.get(key(query))
        if remembered:
            d.ctl("rep").getModel().Text = remembered
        if query:
            self.search()

    def show(self):
        from .ui import _OPEN
        _OPEN.append(self)
        self.d.dialog.setVisible(True)

    def close(self):
        from .ui import _OPEN
        try:
            self.d.dialog.setVisible(False)
            self.d.dialog.dispose()
        except Exception:
            pass
        if self in _OPEN:
            _OPEN.remove(self)

    def status(self, text):
        self.d.ctl("status").getModel().Label = text

    def _label(self, m):
        ctx_s = m.para.text[max(0, m.start - 30):m.start].replace("\n", " ")
        ctx_e = m.para.text[m.end:m.end + 30].replace("\n", " ")
        shown = m.text if len(m.text) <= 60 else m.text[:57] + "…"
        mark = "✓" if m.done else " "
        page = ("σ.%d" % m.page) if m.page else ""
        if is_paragraph_query(self.query):
            return "%s %-5s %3d%%  ¶ %s" % (mark, page, round(m.score * 100), shown)
        return "%s %-5s %3d%%  «%s»   …%s[%s]%s…" % (mark, page, round(m.score * 100), shown,
                                                 ctx_s[-20:], shown, ctx_e[:20])

    def search(self):
        from .runner import assign_pages
        self.query = self.d.ctl("q").getModel().Text.strip()
        thr = (self.d.ctl("thr").getModel().Value or 75) / 100.0
        if not self.query:
            self.status("Γράψτε ή επιλέξτε στο έγγραφο τη λέξη/φράση/παράγραφο προς αναζήτηση.")
            return
        self.paras = textmap.load_paragraphs(self.doc)
        self.matches = find_similar(self.paras, self.query, thr)
        assign_pages(self.doc, self.matches)
        self._set_list(self.d.ctl("lst").getModel(), [self._label(m) for m in self.matches])
        kind = "παράγραφοι" if is_paragraph_query(self.query) else (
            "φράσεις" if len(TOKEN_RE.findall(self.query)) > 1 else "λέξεις")
        self.d.ctl("mode").getModel().Label = "Σύγκριση: %s" % kind
        exact = sum(1 for m in self.matches if m.score >= 0.999)
        self.status("Βρέθηκαν %d όμοια (%d ίδια, %d παραλλαγές). Γράψτε το κείμενο αντικατάστασης "
                    "και πατήστε «Αντικατάσταση όλων» ή επιλέξτε ποια θα αλλάξουν (Ctrl+κλικ)."
                    % (len(self.matches), exact, len(self.matches) - exact))
        st = S.load(self.ctx)
        st["similar_threshold"] = int(thr * 100)
        S.save(st, self.ctx)

    def on_select(self):
        lst = self.d.ctl("lst")
        idx = lst.getSelectedItemPos()
        if 0 <= idx < len(self.matches):
            try:
                self.doc.getCurrentController().select(self.matches[idx].rng)
            except Exception:
                pass

    def select_all(self):
        lst = self.d.ctl("lst")
        n = lst.getItemCount()
        if n:
            lst.selectItemsPos(tuple(range(n)), True)

    def replace(self, only_selected):
        rep = self.d.ctl("rep").getModel().Text
        if not self.matches:
            self.status("Δεν υπάρχουν ευρήματα. Πατήστε πρώτα «Αναζήτηση».")
            return
        if only_selected:
            idxs = list(self.d.ctl("lst").getSelectedItemsPos())
            if not idxs:
                self.status("Επιλέξτε πρώτα ευρήματα από τη λίστα (Ctrl+κλικ για πολλά).")
                return
        else:
            idxs = list(range(len(self.matches)))
        targets = [self.matches[i] for i in idxs if not self.matches[i].done]
        if not targets:
            self.status("Τα επιλεγμένα έχουν ήδη αντικατασταθεί.")
            return
        if not rep.strip():
            r = message_box(self.ctx, self.d.dialog.getPeer(),
                            "Το κείμενο αντικατάστασης είναι κενό: τα %d ευρήματα θα "
                            "διαγραφούν. Συνέχεια;" % len(targets), kind="querybox",
                            buttons="yesno")
            if r != 2:
                return
        adapt = bool(self.d.ctl("case").getModel().State)
        um = self.doc.getUndoManager()
        um.enterUndoContext("Αντικατάσταση όμοιων")
        n = 0
        try:
            for m in targets:
                try:
                    upc = upper_context(m.para.text, m.start, m.end)
                    m.rng.setString(adapt_case(m.text, rep, upc) if adapt else rep)
                    m.done = True
                    n += 1
                except Exception:
                    pass
        finally:
            um.leaveUndoContext()
        self._set_list(self.d.ctl("lst").getModel(), [self._label(m) for m in self.matches])
        self._remember(rep)
        self.status("Αντικαταστάθηκαν %d εμφανίσεις με «%s». Αναίρεση με Ctrl+Z (όλες μαζί)."
                    % (n, rep if len(rep) < 60 else rep[:57] + "…"))

    def _remember(self, rep):
        """Θυμάται την αντικατάσταση για την επόμενη φορά (ιστορικό και ανά λέξη)."""
        st = S.load(self.ctx)
        hist = [h for h in st.get("replace_history", []) if h != rep]
        if rep.strip():
            hist.insert(0, rep)
        st["replace_history"] = hist[:20]
        mem = st.get("replacements", {})
        if rep.strip() and not is_paragraph_query(self.query):
            mem[key(self.query)] = rep
        st["replacements"] = mem
        S.save(st, self.ctx)
        self._set_list(self.d.ctl("rep").getModel(), st["replace_history"])


def open_dialog(ctx, doc):
    from .ui import _OPEN
    for dlg in list(_OPEN):
        if isinstance(dlg, SimilarDialog) and dlg.doc == doc:
            dlg.close()
    SimilarDialog(ctx, doc, selected_text(doc)).show()
