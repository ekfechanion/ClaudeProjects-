# -*- coding: utf-8 -*-
"""Αυτόματη μορφοποίηση: ομοιομορφία παραγράφων, επικεφαλίδων, εικόνων και πινάκων.

Πρότυπο κάθε είδους είναι το ΠΡΩΤΟ στοιχείο του είδους στο έγγραφο: η πρώτη κανονική
παράγραφος κειμένου για όλο το κείμενο, η πρώτη επικεφαλίδα κάθε επιπέδου για τις
επικεφαλίδες του επιπέδου, η πρώτη εικόνα για τις εικόνες κ.ο.κ. Ο χρήστης μπορεί να ορίσει
άλλη παράγραφο ως πρότυπο (την παράγραφο όπου βρίσκεται ο κέρσορας).

Επεξεργάζεται μόνο το κυρίως κείμενο: πίνακες (το περιεχόμενό τους), πλαίσια, κεφαλίδες
και υποσέλιδα μένουν ως έχουν.
"""

import functools
import re
import traceback

import uno

from . import settings as S
from .common import create, message_box

# ------------------------------------------------------------------ είδη και ιδιότητες

KIND_LABELS = {
    "body": "Κείμενο",
    "list": "Λίστα",
    "title": "Τίτλος",
    "subtitle": "Υπότιτλος",
    "heading": "Επικεφαλίδα",
    "caption": "Λεζάντα",
    "short": "Σύντομη γραμμή",
    "imgpara": "Εικόνα (στη γραμμή)",
    "image": "Εικόνα",
    "table": "Πίνακας",
    "empty": "Κενή παράγραφος",
}

# είδος -> επιλογή των ρυθμίσεων που το ενεργοποιεί
KIND_OPTION = {"body": "body", "list": "list", "title": "heading", "subtitle": "heading",
               "heading": "heading", "caption": "caption", "short": "short",
               "imgpara": "image", "image": "image", "table": "table", "empty": "empty"}

# ομάδες ιδιοτήτων παραγράφου: (ιδιότητα, ετικέτα αλλαγής)
PARA_GROUPS = {
    "align": [("ParaAdjust", "στοίχηση"), ("ParaLastLineAdjust", "στοίχηση")],
    "indent": [("ParaLeftMargin", "εσοχή"), ("ParaRightMargin", "εσοχή"),
               ("ParaFirstLineIndent", "εσοχή 1ης γραμμής")],
    "spacing": [("ParaTopMargin", "απόσταση πριν"), ("ParaBottomMargin", "απόσταση μετά"),
                ("ParaLineSpacing", "διάστιχο"), ("ParaContextMargin", "απόσταση")],
}
HEADING_EXTRA = [("ParaKeepTogether", "μαζί με την επόμενη")]
CHAR_BASIC = [("CharFontName", "γραμματοσειρά"), ("CharHeight", "μέγεθος")]
CHAR_STYLE = [("CharWeight", "έντονα"), ("CharPosture", "πλάγια"), ("CharColor", "χρώμα"),
              ("CharUnderline", "υπογράμμιση")]
OBJ_ALIGN = [("HoriOrient", "στοίχηση"), ("HoriOrientRelation", "στοίχηση"),
             ("TextWrap", "αναδίπλωση")]
OBJ_MARGINS = [("TopMargin", "περιθώρια"), ("BottomMargin", "περιθώρια"),
               ("LeftMargin", "περιθώρια"), ("RightMargin", "περιθώρια")]
TABLE_ALIGN = [("HoriOrient", "στοίχηση")]
TABLE_SPACING = [("TopMargin", "απόσταση πριν"), ("BottomMargin", "απόσταση μετά")]

# ποιες ομάδες ισχύουν για κάθε είδος παραγράφου
KIND_GROUPS = {
    "body": ("font", "align", "indent", "spacing"),
    "list": ("font", "align", "spacing"),          # οι εσοχές των λιστών ανήκουν στην αρίθμηση
    "title": ("font", "align", "indent", "spacing"),
    "subtitle": ("font", "align", "indent", "spacing"),
    "heading": ("font", "align", "indent", "spacing"),
    "caption": ("font", "align", "indent", "spacing"),
    "short": ("font",),                           # ημερομηνίες, υπογραφές: μόνο γραμματοσειρά
    "imgpara": ("align", "indent", "spacing"),
}

LENGTH_PROPS = {"ParaLeftMargin", "ParaRightMargin", "ParaFirstLineIndent", "ParaTopMargin",
                "ParaBottomMargin", "TopMargin", "BottomMargin", "LeftMargin", "RightMargin"}

CAPTION_STYLES = {"Caption", "Figure", "Table", "Illustration", "Drawing", "Text"}
CAPTION_RE = re.compile(r"^\s*(Εικόνα|Εικ\.|Σχήμα|Σχ\.|Φωτογραφία|Φωτ\.|Πίνακας|Πίν\.|"
                        r"Διάγραμμα|Γράφημα|Figure|Fig\.|Table|Image)\s*\d+", re.IGNORECASE)
NUMBERED_RE = re.compile(r"^\s*(\d+(?:\.\d+)*)\.?\s+\S")
NUMBERING_NONE = 5          # style.NumberingType.NUMBER_NONE
H_NONE, H_LEFT_AND_WIDTH = 0, 7

ADJUST = {0: "αριστερή", 1: "δεξιά", 2: "πλήρης", 3: "κεντρική", 4: "πλήρης"}
HORI = {0: "ελεύθερη θέση", 1: "δεξιά", 2: "στο κέντρο", 3: "αριστερά", 4: "εσωτερικά",
        5: "εξωτερικά", 6: "πλήρες πλάτος", 7: "αριστερά"}
WRAP = {"NONE": "χωρίς αναδίπλωση", "THROUGH": "πίσω/μπροστά από το κείμενο",
        "PARALLEL": "αναδίπλωση γύρω", "DYNAMIC": "βέλτιστη αναδίπλωση",
        "LEFT": "αναδίπλωση αριστερά", "RIGHT": "αναδίπλωση δεξιά"}


def _cm(v):
    return ("%.2f" % (v / 1000.0)).replace(".", ",")


def _num(v):
    return ("%g" % v).replace(".", ",")


# ------------------------------------------------------------------ σύγκριση τιμών

def _same(name, a, b):
    if a is None or b is None:
        return a is b
    if name == "ParaLineSpacing":
        if a.Mode != b.Mode:
            return False
        return abs(a.Height - b.Height) <= (0 if a.Mode == 0 else 5)
    if name in LENGTH_PROPS:
        return abs(a - b) <= 5
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) < 0.05
        except Exception:
            return False
    try:
        return a == b
    except Exception:
        return False


def _get(obj, name):
    try:
        return obj.getPropertyValue(name)
    except Exception:
        return None


# ------------------------------------------------------------------ πληροφορίες παραγράφου

class ParaInfo(object):
    __slots__ = ("elem", "text", "words", "frames", "anchors", "portions", "size", "font",
                 "bold", "italic", "kind", "level", "style", "adjust", "outline", "listed",
                 "index", "signature")

    def __init__(self, elem, index):
        self.elem, self.index = elem, index
        self.kind, self.level = None, 0
        self.text = elem.getString()
        self.words = len(self.text.split())
        self.frames = 0          # εικόνες/πλαίσια ως χαρακτήρας
        self.portions = []       # τμήματα κειμένου (για τις ιδιότητες χαρακτήρων)
        tot = bold = ital = 0
        sizes, fonts = {}, {}
        pe = elem.createEnumeration()
        while pe.hasMoreElements():
            p = pe.nextElement()
            t = p.TextPortionType
            if t == "Frame":
                self.frames += 1
            elif t == "Text":
                s = p.getString()
                n = len(s.strip())
                if not n:
                    continue
                self.portions.append(p)
                tot += n
                if (_get(p, "CharWeight") or 100) >= 150:
                    bold += n
                post = _get(p, "CharPosture")
                if post is not None and getattr(post, "value", "NONE") in ("ITALIC", "OBLIQUE"):
                    ital += n
                h = round((_get(p, "CharHeight") or 0) * 2) / 2.0
                sizes[h] = sizes.get(h, 0) + n
                f = _get(p, "CharFontName") or ""
                fonts[f] = fonts.get(f, 0) + n
        self.anchors = 0         # αντικείμενα αγκυρωμένα στην παράγραφο
        try:
            ce = elem.createContentEnumeration("com.sun.star.text.TextContent")
            while ce.hasMoreElements():
                ce.nextElement()
                self.anchors += 1
        except Exception:
            pass
        self.size = max(sizes, key=sizes.get) if sizes else (_get(elem, "CharHeight") or 12.0)
        self.font = max(fonts, key=fonts.get) if fonts else (_get(elem, "CharFontName") or "")
        self.bold = bold / float(tot) if tot else 0.0
        self.italic = ital / float(tot) if tot else 0.0
        self.style = _get(elem, "ParaStyleName") or ""
        self.adjust = _get(elem, "ParaAdjust")
        self.outline = _get(elem, "OutlineLevel") or 0
        self.listed = _is_list(elem)
        self.signature = None

    @property
    def stripped(self):
        return self.text.replace("\ufffc", "").strip()


def _is_list(elem):
    try:
        if not elem.NumberingIsNumber or elem.NumberingRules is None:
            return False
        lvl = elem.NumberingLevel
        for pv in elem.NumberingRules.getByIndex(lvl):
            if pv.Name == "NumberingType":
                return pv.Value != NUMBERING_NONE
        return True
    except Exception:
        return False


def _dominant(info, name):
    """Η τιμή ιδιότητας χαρακτήρων που καλύπτει το μεγαλύτερο μέρος της παραγράφου."""
    counts = []
    for p in info.portions:
        v = _get(p, name)
        n = len(p.getString().strip())
        for c in counts:
            if _same(name, c[0], v):
                c[1] += n
                break
        else:
            counts.append([v, n])
    if not counts:
        return _get(info.elem, name)
    return max(counts, key=lambda c: c[1])[0]


# ------------------------------------------------------------------ κατάταξη

def _ends_like_sentence(s):
    return s.rstrip().endswith((".", ",", "·", "…")) and not s.rstrip().endswith("..")


def _classify_basic(info, prev):
    s = info.stripped
    if not s:
        if info.frames:
            return "imgpara"
        if info.anchors:
            return "anchor"          # κενή παράγραφος που κρατά εικόνα: δεν αγγίζεται
        return "empty"
    st = info.style
    if st == "Title":
        return "title"
    if st == "Subtitle":
        return "subtitle"
    if info.outline > 0:
        info.level = info.outline
        return "heading"
    if st in CAPTION_STYLES:
        return "caption"
    if info.listed:
        return "list"
    if CAPTION_RE.match(s) and info.words <= 40:
        return "caption"
    if prev is not None and prev.kind == "imgpara" and info.words <= 25 and \
            not _ends_like_sentence(s) and (info.italic >= 0.9 or info.adjust == 3):
        return "caption"
    return None


def _looks_heading(info, body_size):
    s = info.stripped
    if info.words > 15 or len(s) > 150 or _ends_like_sentence(s) or info.adjust == 1:
        return False
    if not re.search(r"[^\W\d_]", s):
        return False
    return info.bold >= 0.9 or info.size >= body_size + 1.5


def _looks_short(info):
    s = info.stripped
    if info.adjust in (1, 3) and info.words <= 20:
        return True
    return info.words <= 8 and len(s) < 80 and not _ends_like_sentence(s)


def _assign_levels(infos):
    """Επίπεδα για τις επικεφαλίδες με απευθείας μορφοποίηση (χωρίς στυλ επικεφαλίδας):
    ομαδοποίηση κατά μέγεθος (±1 pt) και έντονα· η ομάδα με τα μεγαλύτερα γράμματα πρώτη."""
    styled = [i for i in infos if i.kind == "heading" and i.level > 0]
    direct = [i for i in infos if i.kind == "heading" and i.level == 0]
    if not direct:
        return
    sizes = sorted({i.size for i in styled + direct}, reverse=True)
    cluster, top = {}, None
    idx = -1
    for sz in sizes:
        if top is None or top - sz > 1.0:
            idx += 1
            top = sz
        cluster[sz] = idx
    for i in styled + direct:
        i.signature = (cluster[i.size], i.bold >= 0.5)
    by_sig = {}
    for i in sorted(styled, key=lambda x: x.index):
        by_sig.setdefault(i.signature, i.level)
    used = set(i.level for i in styled)
    nxt = max(used) + 1 if used else 1
    for sig in sorted({i.signature for i in direct}, key=lambda g: (g[0], not g[1])):
        if sig not in by_sig:
            while nxt in used:
                nxt += 1
            by_sig[sig] = nxt
            used.add(nxt)
    for i in direct:
        i.level = by_sig[i.signature]


# ------------------------------------------------------------------ ανάλυση

class Item(object):
    """Μία προτεινόμενη αλλαγή: ένα στοιχείο του εγγράφου και οι ιδιότητες που θα αλλάξουν."""

    def __init__(self, kind, obj, rng, text, level=0):
        self.kind, self.obj, self.rng, self.text, self.level = kind, obj, rng, text, level
        self.para = []      # (ιδιότητα, τιμή)
        self.chars = []     # (ιδιότητα, τιμή)
        self.objp = []      # (ιδιότητα, τιμή) για εικόνες/πίνακες
        self.labels = []
        self.delete = False
        self.page = None
        self.done = False

    @property
    def kind_label(self):
        if self.kind == "heading":
            return "Επικεφαλίδα %d" % self.level
        return KIND_LABELS.get(self.kind, self.kind)

    def add_label(self, lab):
        if lab not in self.labels:
            self.labels.append(lab)

    @property
    def changes(self):
        return bool(self.para or self.chars or self.objp or self.delete)


class Template(object):
    def __init__(self, key, kind, obj, text, level=0, info=None):
        self.key, self.kind, self.obj, self.text, self.level = key, kind, obj, text, level
        self.info = info
        self.page = None
        self.rng = obj if info is not None else None
        self.values = {}       # ιδιότητα -> τιμή

    @property
    def label(self):
        if self.kind == "heading":
            return "Επικεφαλίδα %d" % self.level
        return KIND_LABELS.get(self.kind, self.kind)


def _tkey(info):
    return "heading:%d" % info.level if info.kind == "heading" else info.kind


def _same_place(text, a, b):
    try:
        return text.compareRegionStarts(a, b) == 0
    except Exception:
        return False


def analyze(doc, opts=None, overrides=None):
    """Επιστρέφει (items, templates). overrides: λίστα παραγράφων που ορίστηκαν ως πρότυπα."""
    opts = dict(S.DEFAULTS["formatting"], **(opts or {}))
    overrides = overrides or []
    text = doc.getText()
    infos, tables = [], []
    en = text.createEnumeration()
    idx = 0
    prev = None
    while en.hasMoreElements():
        e = en.nextElement()
        idx += 1
        if e.supportsService("com.sun.star.text.TextTable"):
            tables.append(e)
            prev = None
            continue
        if not e.supportsService("com.sun.star.text.Paragraph"):
            continue
        info = ParaInfo(e, idx)
        info.kind = _classify_basic(info, prev)
        infos.append(info)
        if info.kind not in ("empty", "anchor"):
            prev = info

    # πρότυπο κειμένου: η πρώτη «κανονική» παράγραφος (ή αυτή που όρισε ο χρήστης)
    rest = [i for i in infos if i.kind is None]
    forced = [i for i in rest for o in overrides if _same_place(text, i.elem, o)]
    body_tpl = None
    if forced:
        body_tpl = forced[0]
    else:
        for i in rest:
            if not _looks_short(i) and i.bold < 0.5:
                body_tpl = i
                break
        if body_tpl is None and rest:
            body_tpl = rest[0]
    body_size = body_tpl.size if body_tpl is not None else 12.0
    for i in rest:
        if i is body_tpl:
            i.kind = "body"
        elif _looks_heading(i, body_size):
            i.kind = "heading"
        elif _looks_short(i) and not (body_tpl is not None and body_tpl.adjust in (1, 3)):
            i.kind = "short"
        else:
            i.kind = "body"
    _assign_levels(infos)

    # πρότυπα: το πρώτο κάθε είδους, εκτός αν ο χρήστης όρισε άλλο
    templates = {}
    for i in infos:
        if i.kind in ("empty", "anchor", "short"):
            continue
        k = _tkey(i)
        if k not in templates:
            templates[k] = Template(k, i.kind, i.elem, i.stripped, i.level, i)
    if body_tpl is not None:
        templates["body"] = Template("body", "body", body_tpl.elem, body_tpl.stripped, 0, body_tpl)
    for o in overrides:
        for i in infos:
            if i.kind not in ("empty", "anchor", "short") and _same_place(text, i.elem, o):
                k = _tkey(i)
                templates[k] = Template(k, i.kind, i.elem, i.stripped, i.level, i)
    for t in templates.values():
        _read_template(t, opts)

    items = []
    for i in infos:
        if not opts.get(KIND_OPTION.get(i.kind, ""), False):
            continue
        if i.kind == "short":
            t = templates.get("body")
        else:
            t = templates.get(_tkey(i))
        if t is None or t.info is i:
            continue
        it = Item(i.kind, i.elem, i.elem, i.stripped, i.level)
        _diff_para(it, i, t, opts)
        if it.changes:
            items.append(it)

    if opts.get("empty"):
        items += _empty_items(infos)
    if opts.get("image"):
        imgs, tpl = _image_items(doc, text, opts)
        if tpl is not None:
            templates["image"] = tpl
            items += imgs
    if opts.get("table") and tables:
        tpl = Template("table", "table", tables[0], tables[0].getName())
        tpl.rng = tables[0].getAnchor()
        for name, _l in TABLE_ALIGN + TABLE_SPACING:
            tpl.values[name] = _get(tables[0], name)
        templates["table"] = tpl
        for tb in tables[1:]:
            it = Item("table", tb, tb.getAnchor(), tb.getName())
            _diff_obj(it, tb, tpl, opts, TABLE_ALIGN, TABLE_SPACING)
            if it.changes:
                items.append(it)

    order = _order_key(text)
    items.sort(key=functools.cmp_to_key(lambda a, b: order(a.rng, b.rng)))
    tlist = sorted(templates.values(), key=_template_sort)
    return items, tlist


def _template_sort(t):
    order = ["body", "title", "subtitle", "heading", "list", "caption", "imgpara", "image",
             "table"]
    return (order.index(t.kind) if t.kind in order else 99, t.level)


def _order_key(text):
    def cmp(a, b):
        try:
            return -text.compareRegionStarts(a.getStart(), b.getStart())
        except Exception:
            return 0
    return cmp


def _para_props(kind, opts):
    props = []
    for g in KIND_GROUPS.get(kind, ()):
        if g == "font" or not opts.get(g):
            continue
        props += PARA_GROUPS[g]
        if g == "spacing" and kind in ("heading", "title", "subtitle"):
            props += HEADING_EXTRA
    return props


def _char_props(kind, opts):
    if "font" not in KIND_GROUPS.get(kind, ()) or not opts.get("font"):
        return []
    if kind in ("heading", "title", "subtitle", "caption"):
        return CHAR_BASIC + CHAR_STYLE
    return list(CHAR_BASIC)


def _read_template(t, opts):
    if t.info is None:
        return
    allopts = dict(opts, font=True, align=True, indent=True, spacing=True)
    for name, _l in _para_props(t.kind, allopts):
        t.values[name] = _get(t.obj, name)
    for name, _l in _char_props(t.kind, allopts):
        t.values[name] = _dominant(t.info, name)


def _diff_para(it, info, t, opts):
    src = t
    if info.kind == "short":           # σύντομες γραμμές: μόνο γραμματοσειρά/μέγεθος σώματος
        props, chars = [], (CHAR_BASIC if opts.get("font") else [])
    else:
        props, chars = _para_props(info.kind, opts), _char_props(info.kind, opts)
    for name, lab in props:
        want = src.values.get(name)
        if want is None:
            continue
        if not _same(name, _get(info.elem, name), want):
            it.para.append((name, want))
            it.add_label(lab)
    for name, lab in chars:
        want = src.values.get(name)
        if want is None:
            continue
        for p in info.portions:
            if not _same(name, _get(p, name), want):
                it.chars.append((name, want))
                it.add_label(lab)
                break


def _diff_obj(it, obj, tpl, opts, align_props, spacing_props):
    props = []
    if opts.get("align"):
        hori = tpl.values.get("HoriOrient")
        for name, lab in align_props:
            if name in ("HoriOrient", "HoriOrientRelation") and hori in (H_NONE, H_LEFT_AND_WIDTH):
                continue      # το πρότυπο έχει ελεύθερη θέση: δεν αντιγράφεται
            props.append((name, lab))
    if opts.get("spacing"):
        props += spacing_props
    for name, lab in props:
        want = tpl.values.get(name)
        if want is None:
            continue
        if not _same(name, _get(obj, name), want):
            it.objp.append((name, want))
            it.add_label(lab)


def _empty_items(infos):
    """Διαδοχικές κενές παράγραφοι: προτείνεται να μείνει μόνο μία."""
    out = []
    for a, b in zip(infos, infos[1:]):
        if a.kind == "empty" and b.kind == "empty" and b.index == a.index + 1:
            brk = _get(b.elem, "BreakType")
            if (brk is not None and getattr(brk, "value", "NONE") != "NONE") or \
                    _get(b.elem, "PageDescName"):
                continue
            it = Item("empty", b.elem, b.elem, "")
            it.delete = True
            it.add_label("διαγραφή (διπλή κενή παράγραφος)")
            out.append(it)
    return out


def _image_items(doc, text, opts):
    """Εικόνες, πλαίσια και αντικείμενα αγκυρωμένα στο κυρίως κείμενο (όχι ως χαρακτήρας)."""
    objs = []
    for coll in (doc.getGraphicObjects(), doc.getTextFrames(), doc.getEmbeddedObjects()):
        try:
            for name in coll.getElementNames():
                o = coll.getByName(name)
                at = getattr(_get(o, "AnchorType"), "value", "")
                if at in ("AS_CHARACTER", "AT_PAGE"):
                    continue
                a = o.getAnchor()
                text.compareRegionStarts(a, text.getStart())   # σφάλμα αν δεν είναι στο κυρίως
                objs.append((o, a, name))
        except Exception:
            continue
    if not objs:
        return [], None
    order = _order_key(text)
    objs.sort(key=functools.cmp_to_key(lambda x, y: order(x[1], y[1])))
    first, anchor, name = objs[0]
    tpl = Template("image", "image", first, name)
    tpl.rng = first
    for n, _l in OBJ_ALIGN + OBJ_MARGINS:
        tpl.values[n] = _get(first, n)
    items = []
    for o, a, name in objs[1:]:
        it = Item("image", o, a, name)
        _diff_obj(it, o, tpl, opts, OBJ_ALIGN, OBJ_MARGINS)
        if it.changes:
            items.append(it)
    return items, tpl


# ------------------------------------------------------------------ εφαρμογή

def apply_items(doc, items):
    """Εφαρμόζει τις αλλαγές σε ένα βήμα αναίρεσης. Επιστρέφει πόσα στοιχεία άλλαξαν."""
    um = doc.getUndoManager()
    um.enterUndoContext("Αυτόματη μορφοποίηση")
    n = 0
    try:
        for it in items:
            if it.done:
                continue
            try:
                _apply(doc, it)
                it.done = True
                n += 1
            except Exception:
                traceback.print_exc()
    finally:
        um.leaveUndoContext()
    return n


def _apply(doc, it):
    if it.delete:
        c = it.obj.getText().createTextCursorByRange(it.obj.getStart())
        if c.goLeft(1, True):
            c.setString("")
        return
    for name, value in it.para:
        it.obj.setPropertyValue(name, value)
    if it.chars:
        c = it.obj.getText().createTextCursorByRange(it.obj)
        for name, value in it.chars:
            c.setPropertyValue(name, value)
    for name, value in it.objp:
        it.obj.setPropertyValue(name, value)


# ------------------------------------------------------------------ περιγραφή προτύπων

def describe(t):
    v = t.values
    parts = []
    if t.kind in ("image", "table"):
        h = v.get("HoriOrient")
        if h is not None:
            parts.append(HORI.get(h, str(h)))
        w = v.get("TextWrap")
        if w is not None and t.kind == "image":
            parts.append(WRAP.get(getattr(w, "value", ""), ""))
        if t.kind == "image":
            parts.append("περιθώρια %s/%s/%s/%s cm" % tuple(
                _cm(v.get(k) or 0) for k in ("TopMargin", "BottomMargin", "LeftMargin",
                                             "RightMargin")))
        else:
            parts.append("απόσταση πριν %s / μετά %s cm" % (_cm(v.get("TopMargin") or 0),
                                                           _cm(v.get("BottomMargin") or 0)))
        return ", ".join(p for p in parts if p)
    if "CharFontName" in v:
        f = "%s %s pt" % (v.get("CharFontName"), _num(v.get("CharHeight") or 0))
        if (v.get("CharWeight") or 100) >= 150:
            f += " έντονα"
        post = getattr(v.get("CharPosture"), "value", "NONE")
        if post in ("ITALIC", "OBLIQUE"):
            f += " πλάγια"
        parts.append(f)
    if "ParaAdjust" in v:
        parts.append("στοίχηση " + ADJUST.get(v["ParaAdjust"], "?"))
    if "ParaFirstLineIndent" in v:
        ind = []
        if v.get("ParaLeftMargin"):
            ind.append("αριστ. %s" % _cm(v["ParaLeftMargin"]))
        if v.get("ParaFirstLineIndent"):
            ind.append("1ης γρ. %s" % _cm(v["ParaFirstLineIndent"]))
        if v.get("ParaRightMargin"):
            ind.append("δεξ. %s" % _cm(v["ParaRightMargin"]))
        parts.append(("εσοχή " + ", ".join(ind) + " cm") if ind else "χωρίς εσοχή")
    ls = v.get("ParaLineSpacing")
    if ls is not None:
        if ls.Mode == 0:
            parts.append("διάστιχο %d%%" % ls.Height)
        else:
            parts.append("διάστιχο %s cm" % _cm(ls.Height))
    if "ParaTopMargin" in v:
        parts.append("πριν %s / μετά %s cm" % (_cm(v.get("ParaTopMargin") or 0),
                                              _cm(v.get("ParaBottomMargin") or 0)))
    return ", ".join(parts)


# ------------------------------------------------------------------ παράθυρο

KIND_CHECKS = [("k_body", "body", "Κείμενο"), ("k_heading", "heading", "Τίτλοι, επικεφαλίδες"),
               ("k_list", "list", "Λίστες"), ("k_caption", "caption", "Λεζάντες"),
               ("k_image", "image", "Εικόνες"), ("k_table", "table", "Πίνακες"),
               ("k_short", "short", "Σύντομες γραμμές (ημερομηνίες, υπογραφές): μόνο γραμματοσειρά"),
               ("k_empty", "empty", "Διπλές κενές παράγραφοι → μία")]
PROP_CHECKS = [("p_font", "font", "Γραμματοσειρά, μέγεθος"), ("p_align", "align", "Στοίχηση"),
               ("p_indent", "indent", "Εσοχές"),
               ("p_spacing", "spacing", "Αποστάσεις, διάστιχο, περιθώρια")]


def _snip(s, n=48):
    s = (s or "").replace("\n", " ").strip()
    return s if len(s) <= n else s[:n - 1] + "…"


class FormatDialog(object):
    def __init__(self, ctx, doc):
        from .ui import Dialog, _Listener, _set_list, _parent_window
        self._set_list = _set_list
        self.ctx, self.doc = ctx, doc
        self.items, self.templates, self.overrides = [], [], []
        st = S.load(ctx)
        self.opts = dict(S.DEFAULTS["formatting"], **st.get("formatting", {}))
        d = self.d = Dialog(ctx, "Αυτόματη μορφοποίηση", 420, 300)
        d.add("FixedText", "l_tpl", 6, 6, 300, 10,
              Label="Πρότυπα (το πρώτο στοιχείο κάθε είδους στο έγγραφο):")
        d.add("Edit", "tpl", 6, 18, 408, 52, MultiLine=True, ReadOnly=True, VScroll=True,
              Text="")
        d.add("Button", "b_cursor", 6, 73, 200, 13,
              Label="Πρότυπο: η παράγραφος του κέρσορα")
        d.add("Button", "b_reset", 210, 73, 110, 13, Label="Αρχικά πρότυπα")
        d.add("FixedText", "l_kinds", 6, 92, 200, 10, Label="Τι θα ομοιομορφοποιηθεί:")
        y = 103
        for i, (name, key, label) in enumerate(KIND_CHECKS[:6]):
            d.add("CheckBox", name, 6 + (i % 3) * 100, y + (i // 3) * 11, 98, 10, Label=label,
                  State=1 if self.opts.get(key) else 0)
        d.add("CheckBox", "k_short", 6, y + 22, 300, 10, Label=KIND_CHECKS[6][2],
              State=1 if self.opts.get("short") else 0)
        d.add("CheckBox", "k_empty", 6, y + 33, 300, 10, Label=KIND_CHECKS[7][2],
              State=1 if self.opts.get("empty") else 0)
        d.add("FixedText", "l_props", 310, 92, 104, 10, Label="Ιδιότητες:")
        for i, (name, key, label) in enumerate(PROP_CHECKS):
            d.add("CheckBox", name, 310, y + i * 11, 106, 10, Label=label,
                  State=1 if self.opts.get(key) else 0)
        d.add("FixedText", "l_list", 6, 150, 300, 10,
              Label="Προτεινόμενες αλλαγές (κλικ για μετάβαση, Ctrl+κλικ για πολλά):")
        d.add("ListBox", "lst", 6, 161, 408, 90, StringItemList=(), MultiSelection=True)
        d.add("Button", "b_all_sel", 6, 256, 62, 14, Label="Επιλογή όλων")
        d.add("Button", "b_app_sel", 72, 256, 100, 14, Label="Εφαρμογή επιλεγμένων")
        d.add("Button", "b_app_all", 176, 256, 86, 14, Label="Εφαρμογή όλων")
        d.add("Button", "b_refresh", 266, 256, 70, 14, Label="Ανανέωση")
        d.add("Button", "b_close", 352, 256, 62, 14, Label="Κλείσιμο")
        d.add("FixedText", "status", 6, 275, 408, 22, MultiLine=True, Label="")
        d.on_click("b_cursor", lambda ev: self.use_cursor())
        d.on_click("b_reset", lambda ev: self.reset())
        d.on_click("b_all_sel", lambda ev: self.select_all())
        d.on_click("b_app_sel", lambda ev: self.apply(only_selected=True))
        d.on_click("b_app_all", lambda ev: self.apply(only_selected=False))
        d.on_click("b_refresh", lambda ev: self.refresh())
        d.on_click("b_close", lambda ev: self.close())
        sel = _Listener(on_item=lambda ev: self.on_select())
        chk = _Listener(on_item=lambda ev: self.on_options())
        win = _Listener(on_close=lambda ev: self.close())
        d.listeners += [sel, chk, win]
        d.ctl("lst").addItemListener(sel)
        for name, _k, _l in KIND_CHECKS + PROP_CHECKS:
            d.ctl(name).addItemListener(chk)
        d.create_peer(_parent_window(doc))
        try:
            d.dialog.addTopWindowListener(win)
        except Exception:
            pass
        self.refresh()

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

    def on_options(self):
        for name, key, _l in KIND_CHECKS + PROP_CHECKS:
            self.opts[key] = bool(self.d.ctl(name).getModel().State)
        st = S.load(self.ctx)
        st["formatting"] = dict(self.opts)
        S.save(st, self.ctx)
        self.refresh()

    def _label(self, it):
        page = ("σ.%d" % it.page) if it.page else ""
        mark = "✓" if it.done else " "
        txt = "«%s»" % _snip(it.text, 40) if it.text else ""
        return "%s %-5s %-16s %s  → %s" % (mark, page, it.kind_label, txt, ", ".join(it.labels))

    def refresh(self):
        from .runner import assign_pages
        try:
            self.items, self.templates = analyze(self.doc, self.opts, self.overrides)
        except Exception:
            traceback.print_exc()
            self.status("Σφάλμα κατά την ανάλυση του εγγράφου.")
            return
        assign_pages(self.doc, self.items + [t for t in self.templates if t.rng is not None])
        lines = []
        for t in self.templates:
            page = (" σ.%d" % t.page) if t.page else ""
            lines.append("• %s%s: «%s» — %s" % (t.label, page, _snip(t.text, 36), describe(t)))
        self.d.ctl("tpl").getModel().Text = "\n".join(lines) if lines else \
            "Δεν βρέθηκαν παράγραφοι κειμένου."
        self._set_list(self.d.ctl("lst").getModel(), [self._label(i) for i in self.items])
        if self.items:
            self.status("Βρέθηκαν %d στοιχεία που διαφέρουν από το πρότυπό τους. Πατήστε "
                        "«Εφαρμογή όλων» ή επιλέξτε ποια θα αλλάξουν. Αναίρεση με Ctrl+Z."
                        % len(self.items))
        else:
            self.status("Όλα ακολουθούν ήδη τα πρότυπα — δεν χρειάζεται καμία αλλαγή.")

    def on_select(self):
        idx = self.d.ctl("lst").getSelectedItemPos()
        if 0 <= idx < len(self.items):
            it = self.items[idx]
            ctrl = self.doc.getCurrentController()
            for target in (it.obj, it.rng):
                try:
                    if ctrl.select(target):
                        break
                except Exception:
                    continue

    def select_all(self):
        lst = self.d.ctl("lst")
        n = lst.getItemCount()
        if n:
            lst.selectItemsPos(tuple(range(n)), True)

    def apply(self, only_selected):
        if not self.items:
            self.status("Δεν υπάρχουν αλλαγές για εφαρμογή.")
            return
        if only_selected:
            idxs = list(self.d.ctl("lst").getSelectedItemsPos())
            if not idxs:
                self.status("Επιλέξτε πρώτα στοιχεία από τη λίστα (Ctrl+κλικ για πολλά).")
                return
        else:
            idxs = list(range(len(self.items)))
        n = apply_items(self.doc, [self.items[i] for i in idxs])
        self.refresh()
        self.status("Μορφοποιήθηκαν %d στοιχεία (αναίρεση όλων μαζί με Ctrl+Z). %s"
                    % (n, ("Απομένουν %d." % len(self.items)) if self.items else
                       "Το έγγραφο ακολουθεί πλέον τα πρότυπα."))

    def use_cursor(self):
        try:
            vc = self.doc.getCurrentController().getViewCursor()
            text = self.doc.getText()
            c = text.createTextCursorByRange(vc.getStart())
            c.gotoStartOfParagraph(False)
        except Exception:
            self.status("Βάλτε τον κέρσορα σε μια παράγραφο του κυρίως κειμένου "
                        "(όχι σε πίνακα, πλαίσιο ή κεφαλίδα).")
            return
        self.overrides = [o for o in self.overrides if not _same_place(text, o, c)] + [c]
        self.refresh()
        self.status("Η παράγραφος του κέρσορα ορίστηκε ως πρότυπο για το είδος της. "
                    + self.d.ctl("status").getModel().Label)

    def reset(self):
        self.overrides = []
        self.refresh()


def open_dialog(ctx, doc):
    from .ui import _OPEN
    for dlg in list(_OPEN):
        if isinstance(dlg, FormatDialog) and dlg.doc == doc:
            dlg.close()
    FormatDialog(ctx, doc).show()
