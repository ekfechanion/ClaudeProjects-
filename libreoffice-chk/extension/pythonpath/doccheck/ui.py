# -*- coding: utf-8 -*-
"""Παράθυρα διαλόγου: ρυθμίσεις και αποτελέσματα ελέγχου."""

import traceback

import uno
import unohelper
from com.sun.star.awt import XActionListener, XItemListener, XTopWindowListener

from . import settings as S
from . import runner
from .common import (CATEGORY_LABELS, SEVERITY_MARK, SEVERITY_ORDER, create, message_box)
from .links import open_url

_OPEN = []   # κρατά ζωντανά τα μη αποκλειστικά παράθυρα (και τους listeners τους)

CAT_ORDER = ["grammar", "dates", "links", "pagination"]
REF_MODES = [("auto", "Αυτόματα (από το κείμενο, αλλιώς ιδιότητες)"),
             ("properties", "Από τις ιδιότητες του εγγράφου"),
             ("today", "Σημερινή ημερομηνία"),
             ("manual", "Συγκεκριμένη ημερομηνία:")]


# ------------------------------------------------------------------ βοηθητικά

class _Listener(unohelper.Base, XActionListener, XItemListener, XTopWindowListener):
    def __init__(self, on_action=None, on_item=None, on_close=None):
        self.on_action, self.on_item, self.on_close = on_action, on_item, on_close

    def actionPerformed(self, ev):
        if self.on_action:
            _guard(self.on_action, ev)

    def itemStateChanged(self, ev):
        if self.on_item:
            _guard(self.on_item, ev)

    def windowClosing(self, ev):
        if self.on_close:
            _guard(self.on_close, ev)

    def windowOpened(self, ev): pass
    def windowClosed(self, ev): pass
    def windowMinimized(self, ev): pass
    def windowNormalized(self, ev): pass
    def windowActivated(self, ev): pass
    def windowDeactivated(self, ev): pass
    def disposing(self, ev): pass


def _set_list(model, items):
    """Ορίζει StringItemList με ρητό τύπο (το pyuno δεν μετατρέπει σωστά κενές λίστες)."""
    uno.invoke(model, "setPropertyValue",
               ("StringItemList", uno.Any("[]string", tuple(items))))


def _set_sel(model, indexes):
    uno.invoke(model, "setPropertyValue",
               ("SelectedItems", uno.Any("[]short", tuple(indexes))))


def _guard(fn, ev):
    try:
        fn(ev)
    except Exception:
        traceback.print_exc()


class Dialog(object):
    def __init__(self, ctx, title, w, h):
        self.ctx = ctx
        self.model = create(ctx, "com.sun.star.awt.UnoControlDialogModel")
        self.model.Width, self.model.Height, self.model.Title = w, h, title
        self.dialog = create(ctx, "com.sun.star.awt.UnoControlDialog")
        self.dialog.setModel(self.model)
        self.listeners = []

    def add(self, kind, name, x, y, w, h, **props):
        m = self.model.createInstance("com.sun.star.awt.UnoControl%sModel" % kind)
        m.PositionX, m.PositionY, m.Width, m.Height = x, y, w, h
        for k, v in props.items():
            if k == "StringItemList":
                _set_list(m, v)
            elif k == "SelectedItems":
                _set_sel(m, v)
            else:
                setattr(m, k, v)
        self.model.insertByName(name, m)
        return self.dialog.getControl(name)

    def ctl(self, name):
        return self.dialog.getControl(name)

    def on_click(self, name, fn):
        lst = _Listener(on_action=fn)
        self.listeners.append(lst)
        self.ctl(name).addActionListener(lst)

    def create_peer(self, parent):
        toolkit = create(self.ctx, "com.sun.star.awt.Toolkit")
        self.dialog.createPeer(toolkit, parent)


def _parent_window(doc):
    try:
        return doc.getCurrentController().getFrame().getContainerWindow()
    except Exception:
        return None


# ------------------------------------------------------------------ ρυθμίσεις

CHECKBOXES = [
    # (όνομα ελέγχου, ενότητα, κλειδί, κείμενο)
    ("c_grammar", "checks", "grammar", "1. Σύνταξη και ορθογραφία"),
    ("c_dates", "checks", "dates", "2. Ημερομηνίες"),
    ("c_links", "checks", "links", "3. Σύνδεσμοι"),
    ("c_pagination", "checks", "pagination", "4. Σελίδες που «κόβονται» για 1-2 γραμμές"),
    ("g_spell", "grammar", "spellcheck", "Ορθογραφία (λεξικά του LibreOffice)"),
    ("g_rules", "grammar", "builtin_rules", "Κανόνες: κενά, στίξη, επαναλήψεις, τόνοι, αλφάβητα"),
    ("g_finaln", "grammar", "final_n", "Κανόνας τελικού -ν (τη/την, δε/δεν…)"),
    ("g_proof", "grammar", "lo_proofreaders", "Γραμματικοί ελεγκτές εγκατεστημένοι στο LibreOffice"),
    ("g_caps", "grammar", "ignore_allcaps", "Παράβλεψη λέξεων γραμμένων με κεφαλαία"),
    ("g_lt", "grammar", "languagetool", "Διακομιστής LanguageTool (στέλνει το κείμενο):"),
    ("p_empty", "pagination", "empty_pages", "Σελίδες με μόνο κενές παραγράφους"),
    ("d_weekday", "dates", "weekday", "Ημέρα εβδομάδας σύμφωνα με το ημερολόγιο"),
    ("d_invalid", "dates", "invalid", "Ανύπαρκτες ημερομηνίες (π.χ. 30 Φεβρουαρίου)"),
    ("d_holidays", "dates", "holidays", "Επισήμανση αργιών και Σαββατοκύριακων"),
    ("d_past", "dates", "past", "Ημερομηνίες πριν από την ημερομηνία του εγγράφου"),
    ("d_year", "dates", "other_year", "Έτος διαφορετικό από το έτος του εγγράφου"),
    ("l_status", "links", "check_status", "Έλεγχος αν οι σύνδεσμοι λειτουργούν"),
    ("l_plain", "links", "plain_urls", "Διευθύνσεις γραμμένες ως απλό κείμενο"),
    ("l_internal", "links", "internal", "Εσωτερικοί σύνδεσμοι (σελιδοδείκτες) και αρχεία"),
]


def settings_dialog(ctx, parent=None, dry_run=False):
    """Εμφανίζει το παράθυρο ρυθμίσεων. Επιστρέφει True αν αποθηκεύτηκαν αλλαγές.
    Με dry_run=True μόνο κατασκευάζεται (για δοκιμές) και επιστρέφεται το Dialog."""
    st = S.load(ctx)
    d = Dialog(ctx, "Έλεγχος εγγράφου — Ρυθμίσεις", 400, 262)
    pos = {}
    L, R, CW = 6, 204, 188

    d.add("GroupBox", "gb_checks", L, 4, CW + 2, 62, Label="Τι θα ελέγχεται")
    for i, n in enumerate(("c_grammar", "c_dates", "c_links", "c_pagination")):
        pos[n] = (L + 6, 15 + i * 12)
    d.add("GroupBox", "gb_grammar", L, 70, CW + 2, 124, Label="Σύνταξη / ορθογραφία")
    for i, n in enumerate(("g_spell", "g_rules", "g_finaln", "g_proof", "g_caps", "g_lt")):
        pos[n] = (L + 6, 81 + i * 12)
    d.add("Edit", "g_lt_url", L + 16, 153, CW - 20, 12, Text=st["grammar"]["languagetool_url"],
          HelpText="π.χ. http://localhost:8081 ή https://api.languagetool.org")
    d.add("FixedText", "lbl_lt_lang", L + 16, 170, 40, 10, Label="Γλώσσα:")
    d.add("Edit", "g_lt_lang", L + 58, 168, 60, 12, Text=st["grammar"]["languagetool_lang"])
    d.add("FixedText", "lbl_lt_note", L + 122, 170, 66, 20, MultiLine=True,
          Label="π.χ. el-GR, auto")
    d.add("GroupBox", "gb_pag", L, 198, CW + 2, 40, Label="Σελιδοποίηση")
    d.add("FixedText", "lbl_lines", L + 6, 211, 90, 10,
          Label="«Κομμένη» σελίδα: έως")
    d.add("NumericField", "p_lines", L + 100, 209, 30, 12, Value=float(st["pagination"]["max_lines"]),
          ValueMin=1.0, ValueMax=8.0, DecimalAccuracy=0, Spin=True)
    d.add("FixedText", "lbl_lines2", L + 134, 211, 50, 10, Label="γραμμές")
    pos["p_empty"] = (L + 6, 224)

    d.add("GroupBox", "gb_dates", R, 4, CW + 2, 124, Label="Ημερομηνίες")
    d.add("FixedText", "lbl_ref", R + 6, 15, CW - 10, 10, Label="Ημερομηνία του εγγράφου (αναφοράς):")
    modes = [m for m, _ in REF_MODES]
    cur_mode = st["dates"].get("reference", "auto")
    d.add("ListBox", "d_ref", R + 6, 26, CW - 10, 12, Dropdown=True,
          StringItemList=tuple(lbl for _, lbl in REF_MODES),
          SelectedItems=(modes.index(cur_mode) if cur_mode in modes else 0,))
    d.add("Edit", "d_manual", R + 16, 41, 70, 12, Text=st["dates"].get("manual_date", ""),
          HelpText="ηη/μμ/εεεε")
    d.add("FixedText", "lbl_manual", R + 90, 43, 90, 10, Label="(ηη/μμ/εεεε)")
    for i, n in enumerate(("d_weekday", "d_invalid", "d_holidays", "d_past", "d_year")):
        pos[n] = (R + 6, 58 + i * 12)

    d.add("GroupBox", "gb_links", R, 132, CW + 2, 64, Label="Σύνδεσμοι")
    pos["l_status"] = (R + 6, 143)
    d.add("FixedText", "lbl_timeout", R + 16, 157, 100, 10, Label="Χρόνος αναμονής (δευτ.):")
    d.add("NumericField", "l_timeout", R + 118, 155, 30, 12, Value=float(st["links"]["timeout"]),
          ValueMin=1.0, ValueMax=60.0, DecimalAccuracy=0, Spin=True)
    pos["l_plain"] = (R + 6, 170)
    pos["l_internal"] = (R + 6, 182)

    d.add("FixedText", "lbl_info", R, 202, CW + 2, 34, MultiLine=True,
          Label="Οι σύνδεσμοι ανοίγουν στον προεπιλεγμένο φυλλομετρητή από το "
                "παράθυρο αποτελεσμάτων. Οι ρυθμίσεις αποθηκεύονται στο προφίλ χρήστη.")

    for name, sec, key, label in CHECKBOXES:
        x, y = pos[name]
        d.add("CheckBox", name, x, y, CW - 8, 10, Label=label, State=1 if st[sec][key] else 0)

    d.add("Button", "b_defaults", L, 242, 70, 14, Label="Προεπιλογές")
    d.add("Button", "b_cancel", 270, 242, 60, 14, Label="Άκυρο", PushButtonType=2)
    d.add("Button", "b_ok", 334, 242, 60, 14, Label="Αποθήκευση", PushButtonType=1,
          DefaultButton=True)

    def load_into(values):
        for name, sec, key, _l in CHECKBOXES:
            d.ctl(name).getModel().State = 1 if values[sec][key] else 0
        d.ctl("p_lines").getModel().Value = float(values["pagination"]["max_lines"])
        d.ctl("l_timeout").getModel().Value = float(values["links"]["timeout"])
        d.ctl("g_lt_url").getModel().Text = values["grammar"]["languagetool_url"]
        d.ctl("g_lt_lang").getModel().Text = values["grammar"]["languagetool_lang"]
        m = values["dates"]["reference"]
        _set_sel(d.ctl("d_ref").getModel(), (modes.index(m) if m in modes else 0,))
        d.ctl("d_manual").getModel().Text = values["dates"]["manual_date"]
    d.on_click("b_defaults", lambda ev: load_into(S.defaults()))

    d.create_peer(parent)
    if dry_run:
        return d
    try:
        ok = d.dialog.execute() == 1
        if ok:
            for name, sec, key, _l in CHECKBOXES:
                st[sec][key] = bool(d.ctl(name).getModel().State)
            st["pagination"]["max_lines"] = int(d.ctl("p_lines").getModel().Value or 2)
            st["links"]["timeout"] = int(d.ctl("l_timeout").getModel().Value or 6)
            st["grammar"]["languagetool_url"] = d.ctl("g_lt_url").getModel().Text.strip()
            st["grammar"]["languagetool_lang"] = d.ctl("g_lt_lang").getModel().Text.strip() or "el-GR"
            sel = d.ctl("d_ref").getModel().SelectedItems
            st["dates"]["reference"] = modes[sel[0]] if sel else "auto"
            st["dates"]["manual_date"] = d.ctl("d_manual").getModel().Text.strip()
            S.save(st, ctx)
        return ok
    finally:
        d.dialog.dispose()


# ------------------------------------------------------------------ αποτελέσματα

FILTERS = [("all", "Όλες οι κατηγορίες")] + [(c, CATEGORY_LABELS[c]) for c in CAT_ORDER]
SEV_FILTERS = [(3, "Όλα τα ευρήματα"), (1, "Σφάλματα και προειδοποιήσεις"), (0, "Μόνο σφάλματα")]


class ResultsDialog(object):
    def __init__(self, ctx, doc, report, which, settings):
        self.ctx, self.doc, self.report = ctx, doc, report
        self.which, self.settings = which, settings
        self.visible = []        # ευρήματα που εμφανίζονται στη λίστα
        self.current = None
        d = self.d = Dialog(ctx, "Έλεγχος εγγράφου — Αποτελέσματα", 430, 300)
        d.add("FixedText", "summary", 6, 4, 418, 22, MultiLine=True, Label="")
        d.add("FixedText", "lbl_f", 6, 30, 40, 10, Label="Εμφάνιση:")
        d.add("ListBox", "flt_cat", 46, 28, 120, 12, Dropdown=True,
              StringItemList=tuple(l for _, l in FILTERS), SelectedItems=(0,))
        d.add("ListBox", "flt_sev", 170, 28, 140, 12, Dropdown=True,
              StringItemList=tuple(l for _, l in SEV_FILTERS), SelectedItems=(0,))
        d.add("FixedText", "count", 316, 30, 108, 10, Label="", Align=2)
        d.add("ListBox", "lst", 6, 44, 418, 132, StringItemList=())
        d.add("Edit", "details", 6, 180, 418, 58, MultiLine=True, ReadOnly=True, VScroll=True,
              Text="")
        d.add("FixedText", "lbl_act", 6, 244, 44, 10, Label="Διόρθωση:")
        d.add("ListBox", "actions", 50, 242, 300, 12, Dropdown=True, StringItemList=())
        d.add("Button", "b_apply", 354, 241, 70, 14, Label="Εφαρμογή", Enabled=False)
        y = 264
        d.add("Button", "b_goto", 6, y, 64, 14, Label="Μετάβαση")
        d.add("Button", "b_open", 74, y, 74, 14, Label="Άνοιγμα συνδέσμου", Enabled=False)
        d.add("Button", "b_open_all", 152, y, 96, 14, Label="Άνοιγμα όλων των συνδέσμων")
        d.add("Button", "b_recheck", 252, y, 56, 14, Label="Επανέλεγχος")
        d.add("Button", "b_settings", 312, y, 56, 14, Label="Ρυθμίσεις…")
        d.add("Button", "b_close", 372, y, 52, 14, Label="Κλείσιμο")
        d.add("FixedText", "status", 6, 284, 418, 10, Label="")

        d.on_click("b_goto", lambda ev: self.goto())
        d.on_click("b_open", lambda ev: self.open_current())
        d.on_click("b_open_all", lambda ev: self.open_all())
        d.on_click("b_apply", lambda ev: self.apply())
        d.on_click("b_recheck", lambda ev: self.recheck())
        d.on_click("b_settings", lambda ev: self.open_settings())
        d.on_click("b_close", lambda ev: self.close())
        sel = _Listener(on_item=lambda ev: self.on_select(),
                        on_action=lambda ev: self.goto())       # διπλό κλικ
        flt = _Listener(on_item=lambda ev: self.fill())
        win = _Listener(on_close=lambda ev: self.close())
        d.listeners += [sel, flt, win]
        d.ctl("lst").addItemListener(sel)
        d.ctl("lst").addActionListener(sel)
        d.ctl("flt_cat").addItemListener(flt)
        d.ctl("flt_sev").addItemListener(flt)
        d.create_peer(_parent_window(doc))
        try:
            d.dialog.addTopWindowListener(win)
        except Exception:
            pass
        self.fill()

    # ------------------------------------------------------------ εμφάνιση
    def show(self):
        _OPEN.append(self)
        self.d.dialog.setVisible(True)

    def close(self):
        try:
            self.d.dialog.setVisible(False)
            self.d.dialog.dispose()
        except Exception:
            pass
        if self in _OPEN:
            _OPEN.remove(self)

    def set_status(self, text):
        self.d.ctl("status").getModel().Label = text or ""

    def _ordered(self):
        out = []
        for cat in CAT_ORDER:
            items = [f for f in self.report.findings if f.category == cat]
            if cat != "pagination":
                items.sort(key=runner.sort_key)
            out += items
        return out

    def _label(self, f):
        mark = "✓" if f.done else SEVERITY_MARK.get(f.severity, "•")
        page = ("σ.%d" % f.page) if f.page else "    "
        if f.child:
            return "        %s %s" % (mark, f.message.strip())
        return "%s %-5s [%s] %s" % (mark, page, CATEGORY_LABELS[f.category], f.message)

    def fill(self):
        r = self.report
        cat_sel = self.d.ctl("flt_cat").getModel().SelectedItems
        sev_sel = self.d.ctl("flt_sev").getModel().SelectedItems
        cat = FILTERS[cat_sel[0]][0] if cat_sel else "all"
        max_sev = SEV_FILTERS[sev_sel[0]][0] if sev_sel else 3
        self.visible = []
        parent_ok = True
        for f in self._ordered():
            if cat != "all" and f.category != cat:
                continue
            if f.child:
                if parent_ok:
                    self.visible.append(f)
                continue
            parent_ok = SEVERITY_ORDER.get(f.severity, 3) <= max_sev
            if parent_ok:
                self.visible.append(f)
        lst = self.d.ctl("lst")
        _set_list(lst.getModel(), [self._label(f) for f in self.visible])
        counts = {s: sum(1 for f in r.findings if f.severity == s and not f.child)
                  for s in ("error", "warning", "info")}
        summary = "Σφάλματα: %d   Προειδοποιήσεις: %d   Πληροφορίες: %d" % (
            counts["error"], counts["warning"], counts["info"])
        if r.ref_date:
            summary += "\nΗμερομηνία εγγράφου: %s (%s)" % (r.ref_date.strftime("%d/%m/%Y"),
                                                          r.ref_source)
        self.d.ctl("summary").getModel().Label = summary
        self.d.ctl("count").getModel().Label = "%d εμφανίζονται" % len(self.visible)
        notes = "\n".join(r.notes)
        self.current = None
        self.d.ctl("details").getModel().Text = notes
        _set_list(self.d.ctl("actions").getModel(), ())
        self.d.ctl("b_apply").getModel().Enabled = False
        self.d.ctl("b_open").getModel().Enabled = False
        if not self.visible:
            self.d.ctl("details").getModel().Text = (
                "Δεν βρέθηκαν προβλήματα. 👍\n\n" + notes).strip()

    def on_select(self):
        idx = self.d.ctl("lst").getSelectedItemPos()
        if idx < 0 or idx >= len(self.visible):
            return
        f = self.current = self.visible[idx]
        head = "%s — %s%s\n" % (CATEGORY_LABELS[f.category], {
            "error": "Σφάλμα", "warning": "Προειδοποίηση", "info": "Πληροφορία"}[f.severity],
            (", σελίδα %d" % f.page) if f.page else "")
        self.d.ctl("details").getModel().Text = head + f.message.strip() + "\n\n" + (f.details or "")
        labels = tuple(a.label for a in f.actions)
        am = self.d.ctl("actions").getModel()
        _set_list(am, labels)
        _set_sel(am, (0,) if labels else ())
        self.d.ctl("b_apply").getModel().Enabled = bool(labels) and not f.done
        self.d.ctl("b_open").getModel().Enabled = bool(f.url and not f.url.startswith("#"))
        self.set_status("")
        self.goto(focus_doc=False)

    # ------------------------------------------------------------ ενέργειες
    def goto(self, focus_doc=True):
        f = self.current
        if f is None:
            return
        ctrl = self.doc.getCurrentController()
        try:
            if f.rng is not None:
                ctrl.select(f.rng)
            elif f.page:
                vc = ctrl.getViewCursor()
                vc.jumpToPage(f.page)
                vc.jumpToStartOfPage()
            if focus_doc:
                ctrl.getFrame().getContainerWindow().setFocus()
        except Exception as ex:
            self.set_status("Δεν ήταν δυνατή η μετάβαση (%s). Δοκιμάστε «Επανέλεγχο»." % ex)

    def apply(self):
        f = self.current
        if f is None or not f.actions:
            return
        sel = self.d.ctl("actions").getModel().SelectedItems
        act = f.actions[sel[0] if sel else 0]
        try:
            msg = act.func()
        except Exception as ex:
            message_box(self.ctx, self.d.dialog.getPeer(), str(ex), kind="warningbox")
            return
        if act.closes:
            f.done = True
            self.d.ctl("b_apply").getModel().Enabled = False
            idx = self.d.ctl("lst").getSelectedItemPos()
            if idx >= 0:
                lst = self.d.ctl("lst")
                lst.removeItems(idx, 1)
                lst.addItem(self._label(f), idx)
                lst.selectItemPos(idx, True)
        text = msg or "Εφαρμόστηκε: %s" % act.label
        if f.category == "pagination":
            text += "  — Πατήστε «Επανέλεγχος» για νέα μέτρηση σελίδων."
        self.set_status(text)

    def open_current(self):
        f = self.current
        if f is not None and f.url:
            try:
                open_url(self.ctx, f.url)
                self.set_status("Άνοιξε στον φυλλομετρητή: %s" % f.url)
            except Exception as ex:
                self.set_status("Σφάλμα ανοίγματος: %s" % ex)

    def open_all(self):
        urls = []
        for f in self.report.findings:
            if f.category == "links" and f.url and not f.url.startswith("#") \
                    and f.url not in urls:
                urls.append(f.url)
        if not urls:
            self.set_status("Δεν υπάρχουν σύνδεσμοι για άνοιγμα.")
            return
        if len(urls) > 8:
            r = message_box(self.ctx, self.d.dialog.getPeer(),
                            "Θα ανοίξουν %d σύνδεσμοι στον φυλλομετρητή. Συνέχεια;" % len(urls),
                            kind="querybox", buttons="yesno")
            if r != 2:
                return
        opened = 0
        for u in urls:
            try:
                open_url(self.ctx, u)
                opened += 1
            except Exception:
                pass
        self.set_status("Άνοιξαν %d σύνδεσμοι στον φυλλομετρητή." % opened)

    def recheck(self):
        self.settings = S.load(self.ctx)
        which = self.which
        if which is None and not any(self.settings["checks"].values()):
            self.set_status("Όλοι οι έλεγχοι είναι απενεργοποιημένοι στις ρυθμίσεις.")
            return
        self.set_status("Γίνεται έλεγχος…")
        frame = self.doc.getCurrentController().getFrame()
        self.report = runner.run(self.ctx, self.doc, self.settings, which, frame)
        self.fill()
        self.set_status("Ο έλεγχος ολοκληρώθηκε.")

    def open_settings(self):
        if settings_dialog(self.ctx, self.d.dialog.getPeer()):
            self.recheck()


# ------------------------------------------------------------------ είσοδος

COMMANDS = {
    "all": None,
    "grammar": {"grammar"},
    "dates": {"dates"},
    "links": {"links"},
    "pagination": {"pagination"},
}


def main(ctx, arg):
    desktop = create(ctx, "com.sun.star.frame.Desktop")
    doc = desktop.getCurrentComponent()
    parent = _parent_window(doc) if doc is not None else None
    arg = (arg or "all").strip()
    if arg == "settings":
        settings_dialog(ctx, parent)
        return
    if doc is None or not doc.supportsService("com.sun.star.text.TextDocument"):
        message_box(ctx, parent, "Ο έλεγχος λειτουργεί σε έγγραφα κειμένου (Writer).",
                    kind="warningbox")
        return
    st = S.load(ctx)
    which = COMMANDS.get(arg)
    if which is None and not any(st["checks"].values()):
        message_box(ctx, parent, "Όλοι οι έλεγχοι είναι απενεργοποιημένοι. Ενεργοποιήστε "
                                 "τους από το μενού «Έλεγχος εγγράφου › Ρυθμίσεις…».",
                    kind="warningbox")
        return
    for dlg in list(_OPEN):
        if dlg.doc == doc:
            dlg.close()
    frame = doc.getCurrentController().getFrame()
    rep = runner.run(ctx, doc, st, which, frame)
    ResultsDialog(ctx, doc, rep, which, st).show()
