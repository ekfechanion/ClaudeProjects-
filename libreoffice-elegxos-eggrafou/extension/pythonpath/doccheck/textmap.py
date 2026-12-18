# -*- coding: utf-8 -*-
"""Διάσχιση των παραγράφων ενός εγγράφου Writer και αντιστοίχιση
θέσεων χαρακτήρων (στη συμβολοσειρά της παραγράφου) σε εύρη κειμένου (XTextRange).

Η αντιστοίχιση γίνεται ανά «τμήμα» (text portion), ώστε πεδία, υποσημειώσεις
και αγκυρωμένα αντικείμενα να μη χαλάνε τις θέσεις.
"""

OBJ = "\ufffc"   # χαρακτήρας-αντικαταστάτης για αντικείμενα μέσα στη γραμμή


class Para(object):
    def __init__(self, para, where, index):
        self.para = para
        self.where = where
        self.index = index
        self.xtext = para.getText()
        self.pieces = []    # (start, end, portion, is_text, url)
        self.links = []     # (start, end, url) συνεχόμενα τμήματα με υπερσύνδεσμο
        parts = []
        pos = 0
        try:
            portions = para.createEnumeration()
        except Exception:
            portions = None
        while portions is not None and portions.hasMoreElements():
            portion = portions.nextElement()
            try:
                ptype = portion.TextPortionType
            except Exception:
                ptype = "Text"
            if ptype == "Text":
                s = portion.getString()
                is_text = True
            elif ptype == "TextField":
                s = portion.getString() or OBJ
                is_text = False
            elif ptype in ("Footnote", "Frame", "Annotation", "InContentMetadata",
                           "LineBreak"):
                s = OBJ if ptype != "LineBreak" else "\n"
                is_text = False
            else:  # Bookmark, SoftPageBreak, Redline, ReferenceMark, ...
                s = ""
                is_text = False
            url = ""
            if s:
                try:
                    url = portion.HyperLinkURL or ""
                except Exception:
                    url = ""
            self.pieces.append((pos, pos + len(s), portion, is_text, url))
            parts.append(s)
            pos += len(s)
        self.text = "".join(parts)
        # συνένωση συνεχόμενων τμημάτων με ίδιο URL
        cur = None
        for (s, e, _p, _t, url) in self.pieces:
            if e == s:
                continue
            if url and cur and cur[2] == url and cur[1] == s:
                cur = (cur[0], e, url)
            else:
                if cur:
                    self.links.append(cur)
                cur = (s, e, url) if url else None
        if cur:
            self.links.append(cur)

    # -------------------------------------------------------------- εύρη
    def _position(self, off, is_end):
        """Επιστρέφει XTextRange μηδενικού μήκους στη θέση off."""
        if not self.pieces:
            return self.para.getStart()
        chosen = None
        for piece in self.pieces:
            s, e = piece[0], piece[1]
            if is_end:
                if s < off <= e:
                    chosen = piece
                    break
            else:
                if s <= off < e:
                    chosen = piece
                    break
        if chosen is None:
            return self.para.getEnd() if off >= len(self.text) else self.para.getStart()
        s, e, portion, is_text, _u = chosen
        if is_text:
            c = self.xtext.createTextCursorByRange(portion.getStart())
            c.goRight(off - s, False)
            return c.getStart()
        return portion.getStart() if off == s else portion.getEnd()

    def range(self, start, end):
        """XTextCursor που καλύπτει τους χαρακτήρες [start, end) της παραγράφου."""
        a = self._position(start, False)
        c = self.xtext.createTextCursorByRange(a)
        if end > start:
            b = self._position(end, True)
            c.gotoRange(b, True)
        return c


# ------------------------------------------------------------------ διάσχιση

def _iter_xtext(xtext, where):
    enum = xtext.createEnumeration()
    while enum.hasMoreElements():
        el = enum.nextElement()
        if el.supportsService("com.sun.star.text.Paragraph"):
            yield el, where
        elif el.supportsService("com.sun.star.text.TextTable"):
            name = el.getName()
            for cname in el.getCellNames():
                cell = el.getCellByName(cname)
                for item in _iter_xtext(cell, "Πίνακας «%s» (%s)" % (name, cname)):
                    yield item


def iter_paragraphs(doc, body=True, frames=True, notes=True, headers=True):
    """Παράγει αντικείμενα Para για όλο το ορατό κείμενο του εγγράφου."""
    idx = 0
    sources = []
    if body:
        sources.append((doc.getText(), "Κείμενο"))
    if frames:
        try:
            tf = doc.getTextFrames()
            for n in tf.getElementNames():
                sources.append((tf.getByName(n).getText(), "Πλαίσιο «%s»" % n))
        except Exception:
            pass
    if notes:
        for getter, label in (("getFootnotes", "Υποσημείωση"), ("getEndnotes", "Σημείωση τέλους")):
            try:
                coll = getattr(doc, getter)()
                for i in range(coll.getCount()):
                    sources.append((coll.getByIndex(i), "%s %d" % (label, i + 1)))
            except Exception:
                pass
    if headers:
        try:
            styles = doc.getStyleFamilies().getByName("PageStyles")
            for n in styles.getElementNames():
                st = styles.getByName(n)
                if not st.isInUse():
                    continue
                if st.HeaderIsOn:
                    sources.append((st.HeaderText, "Κεφαλίδα (%s)" % n))
                if st.FooterIsOn:
                    sources.append((st.FooterText, "Υποσέλιδο (%s)" % n))
        except Exception:
            pass
    for xtext, where in sources:
        if xtext is None:
            continue
        for para, w in _iter_xtext(xtext, where):
            yield Para(para, w, idx)
            idx += 1


def load_paragraphs(doc):
    return list(iter_paragraphs(doc))
