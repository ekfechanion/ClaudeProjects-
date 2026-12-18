# -*- coding: utf-8 -*-
"""Κοινά εργαλεία: εύρημα ελέγχου, κανονικοποίηση κειμένου, βοηθητικά UNO."""

import unicodedata

CATEGORY_LABELS = {
    "grammar": "Σύνταξη",
    "dates": "Ημερομηνίες",
    "links": "Σύνδεσμοι",
    "pagination": "Σελιδοποίηση",
}

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}
SEVERITY_MARK = {"error": "✗", "warning": "⚠", "info": "ℹ"}


class Action(object):
    """Μια ενέργεια που μπορεί να εφαρμόσει ο χρήστης σε ένα εύρημα."""

    def __init__(self, label, func, closes=True):
        self.label = label
        self.func = func          # callable χωρίς ορίσματα, επιστρέφει μήνυμα ή None
        self.closes = closes      # αν μετά την εφαρμογή το εύρημα θεωρείται λυμένο


class Finding(object):
    """Ένα εύρημα ελέγχου."""

    def __init__(self, category, severity, message, details="", rng=None,
                 snippet="", url=None, actions=None, child=False):
        self.category = category
        self.severity = severity
        self.message = message
        self.details = details
        self.rng = rng            # XTextRange / XTextCursor ή shape (για εικόνες)
        self.snippet = snippet
        self.url = url
        self.actions = actions or []
        self.child = child        # δευτερεύον εύρημα (πρόταση κάτω από κύριο)
        self.page = None
        self.done = False
        self.ignored = False
        self.kind = None          # π.χ. "spell" για ορθογραφικά λάθη
        self.word = None          # η λέξη (για προσθήκη στο λεξικό)
        self.context = ""         # κείμενο γύρω από το εύρημα (για «Αγνόηση» εμφάνισης)
        self.can_delete = False   # επιτρέπεται «Διαγραφή λέξης»
        self.ikey = None          # κλειδί για «Αγνόηση όλων» / μόνιμη αγνόηση
        self.okey = None          # κλειδί για «Αγνόηση» μίας εμφάνισης

    def make_keys(self):
        if self.ikey is None:
            if self.kind == "spell" and self.word:
                self.ikey = "spell|" + self.word
            else:
                self.ikey = "%s|%s" % (self.category, " ".join(self.message.split()))
        if self.okey is None:
            self.okey = "%s|%s" % (self.ikey, self.context or self.snippet or "")

    def add_replacement(self, label, text):
        """Προσθέτει ενέργεια αντικατάστασης του κειμένου του εύρους."""
        rng = self.rng

        def _apply():
            rng.setString(text)
            return None
        self.actions.append(Action(label, _apply))


def delete_range(rng):
    """Διαγράφει το κείμενο του εύρους μαζί με ένα γειτονικό κενό (ώστε να μη μείνουν
    διπλά κενά). Επιστρέφει το κείμενο που διαγράφηκε."""
    text = rng.getText()
    c = text.createTextCursorByRange(rng)
    after = text.createTextCursorByRange(rng.getEnd())
    if after.goRight(1, True) and after.getString() in (" ", "\u00a0"):
        c.gotoRange(after.getEnd(), True)
    else:
        before = text.createTextCursorByRange(rng.getStart())
        if before.goLeft(1, True) and before.getString() in (" ", "\u00a0"):
            c = text.createTextCursorByRange(before.getStart())
            c.gotoRange(rng.getEnd(), True)
    removed = c.getString()
    c.setString("")
    return removed


def strip_accents_char(ch):
    """Επιστρέφει τον βασικό χαρακτήρα χωρίς τόνους/διαλυτικά, ίδιου μήκους (1)."""
    d = unicodedata.normalize("NFD", ch)
    if d and not unicodedata.combining(d[0]):
        return d[0]
    return ch


def fold(s):
    """Πεζά, χωρίς τόνους, ς->σ. Διατηρεί ΑΚΡΙΒΩΣ το μήκος (για αντιστοίχιση θέσεων)."""
    out = []
    for ch in s:
        b = strip_accents_char(ch)
        low = b.lower()
        if len(low) != 1:
            low = b
        if low == "ς":
            low = "σ"
        out.append(low)
    return "".join(out)


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if not unicodedata.combining(c))


def is_greek_char(ch):
    o = ord(ch)
    return 0x0370 <= o <= 0x03FF or 0x1F00 <= o <= 0x1FFF


def is_latin_letter(ch):
    return ch.isalpha() and (ord(ch) < 0x0250 or 0x1E00 <= ord(ch) <= 0x1EFF)


def has_greek(s):
    return any(is_greek_char(c) for c in s)


def match_case(template, word):
    """Μεταφέρει την κεφαλαιοποίηση του template στη λέξη word."""
    if template.isupper() and len(template) > 1:
        return strip_accents(word).upper() if has_greek(word) else word.upper()
    if template[:1].isupper():
        return word[:1].upper() + word[1:]
    return word[:1].lower() + word[1:]


# ---------------------------------------------------------------- UNO helpers

def create(ctx, name):
    return ctx.ServiceManager.createInstanceWithContext(name, ctx)


def message_box(ctx, parent_window, text, title="Έλεγχος εγγράφου", kind="infobox",
                buttons=None):
    """Εμφανίζει μήνυμα. kind: infobox|warningbox|errorbox|querybox.
    Επιστρέφει τον κωδικό του κουμπιού (1=OK/Ναι, 0=Άκυρο, 2/3=Ναι/Όχι)."""
    import uno
    from com.sun.star.awt.MessageBoxButtons import BUTTONS_OK, BUTTONS_YES_NO
    toolkit = create(ctx, "com.sun.star.awt.Toolkit")
    mtype = uno.Enum("com.sun.star.awt.MessageBoxType", kind.upper())
    btn = BUTTONS_OK if buttons is None else buttons
    if buttons == "yesno":
        btn = BUTTONS_YES_NO
    peer = parent_window
    box = toolkit.createMessageBox(peer, mtype, btn, title, text)
    try:
        return box.execute()
    finally:
        box.dispose()
