# -*- coding: utf-8 -*-
"""Έλεγχος ημερομηνιών: ημέρα εβδομάδας σε σχέση με το ημερολόγιο,
ανύπαρκτες ημερομηνίες, αργίες, σχέση με την ημερομηνία του εγγράφου."""

import datetime
import re

from .common import Finding, Action, fold, match_case

# ------------------------------------------------------------------ λεξιλόγιο

GR_WD_NOM = ["Δευτέρα", "Τρίτη", "Τετάρτη", "Πέμπτη", "Παρασκευή", "Σάββατο", "Κυριακή"]
GR_WD_GEN = ["Δευτέρας", "Τρίτης", "Τετάρτης", "Πέμπτης", "Παρασκευής", "Σαββάτου", "Κυριακής"]
GR_WD_SHORT = ["Δευ", "Τρι", "Τετ", "Πεμ", "Παρ", "Σαβ", "Κυρ"]
EN_WD = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
EN_WD_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

WD_FORMS = {"gr_nom": GR_WD_NOM, "gr_gen": GR_WD_GEN, "gr_short": GR_WD_SHORT,
            "en": EN_WD, "en_short": EN_WD_SHORT}

GR_MON_GEN = ["Ιανουαρίου", "Φεβρουαρίου", "Μαρτίου", "Απριλίου", "Μαΐου", "Ιουνίου",
              "Ιουλίου", "Αυγούστου", "Σεπτεμβρίου", "Οκτωβρίου", "Νοεμβρίου", "Δεκεμβρίου"]
GR_MON_NOM = ["Ιανουάριος", "Φεβρουάριος", "Μάρτιος", "Απρίλιος", "Μάιος", "Ιούνιος",
              "Ιούλιος", "Αύγουστος", "Σεπτέμβριος", "Οκτώβριος", "Νοέμβριος", "Δεκέμβριος"]
GR_MON_SHORT = ["Ιαν", "Φεβ", "Μαρ", "Απρ", "Μαΐ", "Ιουν", "Ιουλ", "Αυγ", "Σεπ", "Οκτ",
                "Νοε", "Δεκ"]
EN_MON = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
EN_MON_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
                "Nov", "Dec"]

WEEKDAYS = {}
for _form, _names in WD_FORMS.items():
    for _i, _n in enumerate(_names):
        WEEKDAYS.setdefault(fold(_n), (_i, _form))
for _k, _i in (("tues", 1), ("thur", 3), ("thurs", 3), ("weds", 2), ("σαββ", 5)):
    WEEKDAYS.setdefault(_k, (_i, "en_short" if _k[0] < "z" else "gr_short"))

MONTHS = {}
for _names in (GR_MON_GEN, GR_MON_NOM, GR_MON_SHORT, EN_MON, EN_MON_SHORT):
    for _i, _n in enumerate(_names):
        MONTHS.setdefault(fold(_n), _i + 1)
for _k, _i in (("σεπτ", 9), ("οκτωμβριου", 10), ("νοεμ", 11), ("δεκεμ", 12), ("μαη", 5),
               ("φλεβαρη", 2), ("sept", 9), ("ιουνη", 6), ("ιουλη", 7), ("αυγουστου", 8)):
    MONTHS.setdefault(_k, _i)


def _alt(keys):
    return "|".join(re.escape(k) for k in sorted(keys, key=len, reverse=True))


_L = "a-zα-ω"
_WD = r"(?<![%s])(?P<wd>%s)(?![%s])\.?\s*,?\s*(?:(?:τη|την|στη|στην|τισ|στισ|the|on)\s+)?" % (
    _L, _alt(WEEKDAYS), _L)
_MON = r"(?<![%s])(?P<mon>%s)(?![%s])\.?" % (_L, _alt(MONTHS), _L)

PATTERNS = [
    # Παρασκευή 16 Δεκεμβρίου 2026 / 16η Δεκ. 2026 / Friday 16 December 2026
    ("text", re.compile(r"(?:%s)?(?<![\d.,/])(?P<d>\d{1,2})(?:ησ|η|st|nd|rd|th)?\s*"
                        r"(?:του\s+|of\s+)?%s(?:\s*,?\s*(?P<y>\d{4})(?!\d))?" % (_WD, _MON))),
    # Friday, December 16, 2026
    ("month_first", re.compile(r"(?:%s)?%s\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?(?![\d:])"
                               r"(?:\s*,?\s*(?P<y>\d{4})(?!\d))?" % (_WD, _MON))),
    # Παρασκευή 16/12/2026, 16.12.26, 16-12-2026
    ("numeric", re.compile(r"(?:%s)?(?<![\d/.\-])(?P<d>\d{1,2})(?P<sep>[/.\-])(?P<m>\d{1,2})"
                           r"(?P=sep)(?P<y>\d{4}|\d{2})(?!\d|[/.\-]\d)" % _WD)),
    # 2026-12-16
    ("iso", re.compile(r"(?:%s)?(?<![\d/.\-])(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})(?!\d)"
                       % _WD)),
]
# «Παρασκευή 16 και Σάββατο 17 Δεκεμβρίου»: ημέρα + αριθμός χωρίς μήνα
PARTIAL = re.compile(r"(?<![%s])(?P<wd>%s)(?![%s])\.?\s*,?\s*(?P<d>\d{1,2})(?:η)?(?![\d/.\-:,])"
                     % (_L, _alt(WEEKDAYS), _L))


class DateMatch(object):
    def __init__(self, kind, start, end):
        self.kind = kind
        self.start = start
        self.end = end
        self.wd = None          # δείκτης ημέρας 0=Δευτέρα
        self.wd_form = None
        self.wd_span = None
        self.d = None
        self.d_span = None
        self.m = None
        self.y = None
        self.y_explicit = False
        self.borrowed = False   # μήνας/έτος από επόμενη ημερομηνία

    def __repr__(self):
        return "<DateMatch %s %s-%s wd=%s %s/%s/%s>" % (self.kind, self.start, self.end,
                                                       self.wd, self.d, self.m, self.y)


def _from_match(kind, mo):
    dm = DateMatch(kind, mo.start(), mo.end())
    g = mo.groupdict()
    if g.get("wd"):
        dm.wd, dm.wd_form = WEEKDAYS[g["wd"]]
        dm.wd_span = mo.span("wd")
    dm.d = int(g["d"])
    dm.d_span = mo.span("d")
    if g.get("mon"):
        dm.m = MONTHS[g["mon"]]
    elif g.get("m"):
        dm.m = int(g["m"])
    if g.get("y"):
        y = int(g["y"])
        if y < 100:
            y += 2000
        dm.y = y
        dm.y_explicit = True
    if kind == "numeric" and dm.m and dm.m > 12 and dm.d <= 12:
        dm.d, dm.m = dm.m, dm.d     # πιθανή αμερικανική μορφή μμ/ηη
        dm.d_span = mo.span("m")
    return dm


def scan_text(text):
    """Βρίσκει ημερομηνίες σε ένα κείμενο. Δεν συμπληρώνει έτη που λείπουν."""
    folded = fold(text)
    found = []
    for kind, pat in PATTERNS:
        for mo in pat.finditer(folded):
            found.append(_from_match(kind, mo))
    found.sort(key=lambda x: (x.start, -(x.end - x.start)))
    chosen = []
    last_end = -1
    for dm in found:
        if dm.start >= last_end:
            chosen.append(dm)
            last_end = dm.end
    # ημέρα+αριθμός χωρίς μήνα, που ακολουθείται από πλήρη ημερομηνία
    for mo in PARTIAL.finditer(folded):
        if any(c.start <= mo.start() < c.end or mo.start() <= c.start < mo.end() for c in chosen):
            continue
        nxt = [c for c in chosen if c.start >= mo.end() and c.start - mo.end() <= 80 and c.m]
        if not nxt:
            continue
        ref = nxt[0]
        dm = _from_match("partial", mo)
        dm.m, dm.y, dm.y_explicit, dm.borrowed = ref.m, ref.y, ref.y_explicit, True
        chosen.append(dm)
    chosen.sort(key=lambda x: x.start)
    return chosen


# ------------------------------------------------------------------ ημερολόγιο

def orthodox_easter(year):
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month = (d + e + 114) // 31
    day = ((d + e + 114) % 31) + 1
    return datetime.date(year, month, day) + datetime.timedelta(days=13)


def greek_holidays(year):
    E = orthodox_easter(year)
    td = datetime.timedelta
    h = {
        datetime.date(year, 1, 1): "Πρωτοχρονιά",
        datetime.date(year, 1, 6): "Θεοφάνεια",
        datetime.date(year, 1, 30): "Τριών Ιεραρχών (σχολική αργία)",
        E - td(days=48): "Καθαρά Δευτέρα",
        datetime.date(year, 3, 25): "Εθνική επέτειος 25ης Μαρτίου",
        E - td(days=2): "Μεγάλη Παρασκευή",
        E - td(days=1): "Μεγάλο Σάββατο",
        E: "Κυριακή του Πάσχα",
        E + td(days=1): "Δευτέρα του Πάσχα",
        datetime.date(year, 5, 1): "Πρωτομαγιά",
        E + td(days=50): "Αγίου Πνεύματος",
        datetime.date(year, 8, 15): "Κοίμηση της Θεοτόκου",
        datetime.date(year, 10, 28): "Επέτειος του «Όχι»",
        datetime.date(year, 11, 17): "Επέτειος Πολυτεχνείου (σχολική αργία)",
        datetime.date(year, 12, 25): "Χριστούγεννα",
        datetime.date(year, 12, 26): "Σύναξη της Θεοτόκου",
    }
    return h


def days_in_month(y, m):
    if m == 12:
        return 31
    return (datetime.date(y, m + 1, 1) - datetime.date(y, m, 1)).days


def fmt_date(d):
    return "%s %d %s %d" % (GR_WD_NOM[d.weekday()], d.day, GR_MON_GEN[d.month - 1], d.year)


def fmt_short(d):
    return "%02d/%02d/%04d" % (d.day, d.month, d.year)


def infer_year(d, m, ref):
    """Επιλέγει το έτος (ref-1, ref, ref+1) που φέρνει την ημερομηνία πιο κοντά στο ref."""
    best = None
    for y in (ref.year - 1, ref.year, ref.year + 1):
        if d > days_in_month(y, m):
            continue
        cand = datetime.date(y, m, d)
        dist = abs((cand - ref).days)
        if best is None or dist < best[0]:
            best = (dist, y)
    return best[1] if best else ref.year


def parse_manual(s):
    mo = re.match(r"\s*(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\s*$", s or "")
    if not mo:
        return None
    try:
        return datetime.date(int(mo.group(3)), int(mo.group(2)), int(mo.group(1)))
    except ValueError:
        return None


def reference_date(paras, doc, settings, today=None):
    """Επιστρέφει (ημερομηνία αναφοράς, περιγραφή προέλευσης)."""
    today = today or datetime.date.today()
    mode = settings["dates"].get("reference", "auto")
    if mode == "manual":
        d = parse_manual(settings["dates"].get("manual_date"))
        if d:
            return d, "ορίστηκε στις ρυθμίσεις"
    if mode == "today":
        return today, "σημερινή ημερομηνία"
    if mode == "auto":
        for p in paras[:25]:
            if not p.where.startswith("Κείμενο") and not p.where.startswith("Κεφαλίδα"):
                continue
            for dm in scan_text(p.text):
                if dm.y_explicit and dm.m and 1 <= dm.m <= 12 and \
                        1 <= dm.d <= days_in_month(dm.y, dm.m):
                    return (datetime.date(dm.y, dm.m, dm.d),
                            "βρέθηκε στο κείμενο: «%s»" % p.text[dm.start:dm.end].strip())
    if mode in ("auto", "properties") and doc is not None:
        try:
            props = doc.getDocumentProperties()
            for attr, label in (("ModificationDate", "τελευταία τροποποίηση"),
                                ("CreationDate", "δημιουργία εγγράφου")):
                dt = getattr(props, attr)
                if dt and dt.Year > 1900:
                    return datetime.date(dt.Year, dt.Month, dt.Day), \
                        "ιδιότητες εγγράφου (%s)" % label
        except Exception:
            pass
    return today, "σημερινή ημερομηνία"


# ------------------------------------------------------------------ έλεγχος

def _nearest_with_weekday(date, wd):
    diff = (wd - date.weekday()) % 7
    after = date + datetime.timedelta(days=diff)
    before = after - datetime.timedelta(days=7)
    return before, after


def analyze(dm, ref, opts):
    """Επιστρέφει λίστα (severity, message, details, fix) για μια ημερομηνία.
    fix: λίστα ('weekday', νέος_δείκτης) / ('day', νέα_ημέρα)."""
    out = []
    m, d = dm.m, dm.d
    if not m or not (1 <= m <= 12):
        if opts.get("invalid", True):
            out.append(("error", "Μη έγκυρος μήνας (%s)" % m, "", []))
        return out
    y = dm.y if dm.y else infer_year(d, m, ref)
    inferred = "" if dm.y else "\nΤο έτος δεν αναγράφεται· θεωρήθηκε %d (με βάση την ημερομηνία αναφοράς)." % y
    if d < 1 or d > days_in_month(y, m):
        if opts.get("invalid", True):
            out.append(("error", "Ανύπαρκτη ημερομηνία: %d %s %d" % (d, GR_MON_GEN[m - 1], y),
                        "Ο μήνας %s του %d έχει %d ημέρες.%s" % (
                            GR_MON_NOM[m - 1], y, days_in_month(y, m), inferred), []))
        return out
    date = datetime.date(y, m, d)
    if dm.wd is not None and opts.get("weekday", True) and date.weekday() != dm.wd:
        before, after = _nearest_with_weekday(date, dm.wd)
        fixes = [("weekday", date.weekday())]
        details = ("Σύμφωνα με το ημερολόγιο η %d %s %d είναι %s.\n"
                   "Πλησιέστερες ημερομηνίες που είναι %s: %s ή %s.%s") % (
            d, GR_MON_GEN[m - 1], y, GR_WD_NOM[date.weekday()], GR_WD_NOM[dm.wd],
            fmt_date(before), fmt_date(after), inferred)
        for cand in sorted((before, after), key=lambda c: abs((c - date).days)):
            if cand.month == m and cand.year == y:
                fixes.append(("day", cand.day))
        out.append(("error", "Λάθος ημέρα: η %d %s %d είναι %s, όχι %s" % (
            d, GR_MON_GEN[m - 1], y, GR_WD_NOM[date.weekday()], GR_WD_NOM[dm.wd]),
            details, fixes))
    if opts.get("holidays", True):
        hol = greek_holidays(y).get(date)
        if hol:
            out.append(("info", "Αργία: %s είναι %s" % (fmt_date(date), hol),
                        "Βεβαιωθείτε ότι η ημερομηνία είναι σωστή (ημέρα αργίας).", []))
        elif date.weekday() >= 5 and not out:
            out.append(("info", "Σαββατοκύριακο: %s" % fmt_date(date),
                        "Η ημερομηνία πέφτει %s." % GR_WD_NOM[date.weekday()], []))
    if opts.get("past") and date < ref:
        out.append(("warning", "Προγενέστερη της ημερομηνίας του εγγράφου (%s)" % fmt_short(ref),
                    "%s είναι %d ημέρες πριν από την ημερομηνία αναφοράς." % (
                        fmt_date(date), (ref - date).days), []))
    if opts.get("other_year") and dm.y_explicit and y != ref.year:
        out.append(("info", "Έτος %d διαφορετικό από το έτος του εγγράφου (%d)" % (y, ref.year),
                    "Ελέγξτε μήπως πρόκειται για τυπογραφικό λάθος στο έτος.", []))
    return out


def _weekday_word(dm, original, new_index):
    names = WD_FORMS.get(dm.wd_form, GR_WD_NOM)
    return match_case(original, names[new_index])


def check(paras, settings, ref, max_findings=1000):
    opts = settings["dates"]
    findings = []
    for p in paras:
        if not p.text.strip():
            continue
        for dm in scan_text(p.text):
            results = analyze(dm, ref, opts)
            if not results:
                continue
            snippet = p.text[dm.start:dm.end].strip()
            for sev, msg, details, fixes in results:
                f = Finding("dates", sev, msg, details=("«%s»\n%s" % (snippet, details)).strip(),
                            rng=p.range(dm.start, dm.end), snippet=snippet)
                f.context = p.text[max(0, dm.start - 30):dm.end + 30]
                for kind, value in fixes:
                    if kind == "weekday" and dm.wd_span:
                        orig = p.text[dm.wd_span[0]:dm.wd_span[1]]
                        word = _weekday_word(dm, orig, value)
                        rng = p.range(*dm.wd_span)
                        f.actions.append(Action("Αλλαγή ημέρας: «%s» → «%s»" % (orig, word),
                                                _replacer(rng, word)))
                    elif kind == "day" and dm.d_span:
                        orig = p.text[dm.d_span[0]:dm.d_span[1]]
                        new = ("%02d" % value) if len(orig) == 2 and orig[0] == "0" else str(value)
                        rng = p.range(*dm.d_span)
                        f.actions.append(Action("Αλλαγή ημερομηνίας: %s → %s (ώστε να είναι %s)"
                                                % (orig, new, GR_WD_NOM[dm.wd]),
                                                _replacer(rng, new)))
                findings.append(f)
                if len(findings) >= max_findings:
                    return findings
    return findings


def _replacer(rng, text):
    def _do():
        rng.setString(text)
    return _do
