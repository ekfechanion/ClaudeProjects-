# -*- coding: utf-8 -*-
"""Έλεγχος σύνταξης/ορθογραφίας.

Πηγές:
  1. Ορθογραφικός έλεγχος με τα λεξικά (Hunspell) του LibreOffice.
  2. Ενσωματωμένοι κανόνες για ελληνικά κείμενα (λειτουργούν χωρίς σύνδεση).
  3. Γραμματικοί ελεγκτές που είναι ήδη εγκατεστημένοι στο LibreOffice (π.χ. LanguageTool, Lightproof).
  4. (Προαιρετικά) Διακομιστής LanguageTool μέσω HTTP.
"""

import json
import re

from .common import (Finding, fold, is_greek_char, is_latin_letter, has_greek,
                     strip_accents, match_case)

# Αόρατοι χαρακτήρες που μπορεί να υπάρχουν μέσα σε λέξεις: προαιρετικό ενωτικό
# (soft hyphen, από τον συλλαβισμό), μηδενικού πλάτους κενά/ενωτές.
INVISIBLE = "\u00ad\u200b\u200c\u200d\u2060\ufeff"
HYPHENS = "-\u2010\u2011\u00ac"
WORD_RE = re.compile(r"[^\W\d_]+(?:[%s]+[^\W\d_]+|['’][^\W\d_]+)*" % INVISIBLE, re.UNICODE)
_INVIS_RE = re.compile("[%s]" % INVISIBLE)
_HYPH_RE = re.compile(r"[%s](\s*)" % HYPHENS)


def clean_word(w):
    """Αφαιρεί τους αόρατους χαρακτήρες συλλαβισμού από μια λέξη."""
    return _INVIS_RE.sub("", w)
URL_RE = re.compile(r"(?:https?://|ftp://|www\.)[^\s<>\"«»]+|[\w.+-]+@[\w-]+\.[\w.-]+", re.I)

# ------------------------------------------------------------------ κανόνες

LATIN_TO_GREEK = {"A": "Α", "B": "Β", "E": "Ε", "Z": "Ζ", "H": "Η", "I": "Ι", "K": "Κ",
                  "M": "Μ", "N": "Ν", "O": "Ο", "P": "Ρ", "T": "Τ", "X": "Χ", "Y": "Υ",
                  "o": "ο", "v": "ν", "k": "κ", "x": "χ", "i": "ι", "a": "α", "u": "υ",
                  "p": "ρ"}
GREEK_TO_LATIN = {"Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K",
                  "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T", "Χ": "X", "Υ": "Y",
                  "ο": "o", "ν": "v", "κ": "k", "χ": "x", "ι": "i", "α": "a", "ρ": "p"}

ACCENTED_CAPS = "ΆΈΉΊΌΎΏ"
UNACCENT_CAPS = {"Ά": "Α", "Έ": "Ε", "Ή": "Η", "Ί": "Ι", "Ό": "Ο", "Ύ": "Υ", "Ώ": "Ω"}

REDUPLICATION_OK = {fold(w) for w in (
    "σιγά", "λίγο", "πολύ", "κοντά", "πρώτα", "ένας", "ένα", "μία", "μια", "δύο", "γρήγορα",
    "αργά", "πάνω", "κάτω", "τώρα", "μόλις", "ίσα", "χαμηλά", "ψηλά", "άκρη", "δίπλα",
    "very", "that", "had", "no", "bye", "so")}

# Κανόνας τελικού -ν: διατηρείται μπροστά σε φωνήεν και κ, π, τ, ξ, ψ, μπ, ντ, γκ (τσ, τζ)
KEEP_N_FIRST = set("αεηιουωκπτξψ")
KEEP_N_DIGRAPHS = ("μπ", "ντ", "γκ")

FINAL_N_WORDS = {
    # λέξη (folded): (μορφή με ν, μορφή χωρίς ν, ελέγχουμε προσθήκη;, ελέγχουμε αφαίρεση;)
    "την": ("την", "τη", False, True),
    "τη": ("την", "τη", True, False),
    "στην": ("στην", "στη", False, True),
    "στη": ("στην", "στη", True, False),
    "δεν": ("δεν", "δε", False, True),
    "δε": ("δεν", "δε", True, False),
    "μην": ("μην", "μη", False, True),
    "αυτην": ("αυτήν", "αυτή", False, False),
}
ARTICLES = {"ο", "η", "το", "οι", "τα", "τον", "την", "του", "τησ", "των", "τουσ", "τισ"}


def _keeps_n(next_word):
    w = fold(next_word)
    if not w:
        return None
    if w[:2] in KEEP_N_DIGRAPHS or w[0] in KEEP_N_FIRST:
        return True
    return False


def builtin_rules(text, final_n=True):
    """Επιστρέφει λίστα (start, end, severity, message, details, replacements)."""
    out = []
    add = out.append

    # διπλά κενά
    for mo in re.finditer(r"(?<=\S)( {2,})(?=\S)", text):
        add((mo.start(1), mo.end(1), "info", "Πολλαπλά κενά",
             "Βρέθηκαν %d διαδοχικά κενά." % len(mo.group(1)), [" "]))

    # κενό πριν από σημείο στίξης
    for mo in re.finditer(r"(?<=[^\W_])( +)(?=[,.;:!·?](?:\s|$))", text):
        add((mo.start(1), mo.end(1), "warning", "Κενό πριν από σημείο στίξης",
             "Τα σημεία στίξης κολλάνε στην προηγούμενη λέξη.", [""]))

    # « ,λέξη» : κενό πριν και όχι μετά από το σημείο στίξης
    for mo in re.finditer(r"(?<=[^\W_])( +)([,;·])(?=[^\W\d_])", text):
        add((mo.start(), mo.end(), "warning", "Λάθος θέση κενού γύρω από «%s»" % mo.group(2),
             "Το σημείο στίξης κολλάει στην προηγούμενη λέξη και ακολουθείται από κενό.",
             [mo.group(2) + " "]))

    # λείπει κενό μετά από κόμμα / άνω τελεία
    for mo in re.finditer(r"(?<=[^\W\d_])([,·])(?=[^\W\d_])", text):
        add((mo.start(1), mo.end(1), "warning", "Λείπει κενό μετά από «%s»" % mo.group(1),
             "Μετά από κόμμα ή άνω τελεία ακολουθεί κενό.", [mo.group(1) + " "]))

    # λείπει κενό μετά από τελεία στο τέλος πρότασης
    for mo in re.finditer(r"(?<=[a-zα-ωά-ώ]{3})([.;!])(?=[A-ZΑ-ΩΆ-Ώ](?:[a-zα-ωά-ώ]|\s))", text):
        add((mo.start(1), mo.end(1), "warning", "Λείπει κενό μετά από «%s»" % mo.group(1),
             "Πιθανώς λείπει κενό ανάμεσα σε δύο προτάσεις.", [mo.group(1) + " "]))

    # διπλά σημεία στίξης
    for mo in re.finditer(r"([,;:·])\1+", text):
        add((mo.start(), mo.end(), "warning", "Διπλό σημείο στίξης", "", [mo.group(1)]))

    # λατινικό ερωτηματικό σε ελληνικό κείμενο
    for mo in re.finditer(r"(?<=[\u0370-\u03ff\u1f00-\u1fff])(\s*)\?", text):
        s = mo.end() - 1
        add((s, s + 1, "warning", "Λατινικό ερωτηματικό «?» σε ελληνικό κείμενο",
             "Στα ελληνικά το ερωτηματικό γράφεται «;».", [";"]))

    # επαναλαμβανόμενες λέξεις
    for mo in re.finditer(r"(?<![^\W\d_])([^\W\d_]+)(\s+)(\1)(?![^\W\d_])", text, re.I | re.U):
        if fold(mo.group(1)) in REDUPLICATION_OK:
            continue
        add((mo.start(), mo.end(), "warning", "Επανάληψη λέξης: «%s»" % mo.group(1),
             "Η ίδια λέξη γράφτηκε δύο φορές στη σειρά.", [mo.group(1)]))

    words = [(mo.start(), mo.end(), mo.group()) for mo in WORD_RE.finditer(text)]
    for i, (s, e, w) in enumerate(words):
        greek = [c for c in w if is_greek_char(c) and c.isalpha()]
        latin = [c for c in w if is_latin_letter(c)]
        # ανάμεικτοι ελληνικοί/λατινικοί χαρακτήρες
        if greek and latin:
            if len(greek) >= len(latin):
                fixed = "".join(LATIN_TO_GREEK.get(c, c) for c in w)
                target = "ελληνικούς"
            else:
                fixed = "".join(GREEK_TO_LATIN.get(c, c) for c in w)
                target = "λατινικούς"
            bad = ", ".join(sorted(set(latin if target == "ελληνικούς" else greek)))
            reps = [fixed] if fixed != w and not (has_greek(fixed) and any(
                is_latin_letter(c) for c in fixed)) else []
            add((s, e, "error", "Ανάμεικτοι ελληνικοί και λατινικοί χαρακτήρες: «%s»" % w,
                 "Η λέξη περιέχει χαρακτήρες άλλου αλφαβήτου (%s) που μοιάζουν ίδιοι αλλά "
                 "χαλάνε την ορθογραφία, την αναζήτηση και την ταξινόμηση. Προτείνεται "
                 "μετατροπή σε %s." % (bad, target), reps))
            continue
        # τονισμένα κεφαλαία σε λέξη γραμμένη όλη με κεφαλαία
        if len(w) > 1 and w.isupper() and any(c in ACCENTED_CAPS for c in w):
            fixed = "".join(UNACCENT_CAPS.get(c, c) for c in w)
            add((s, e, "warning", "Τόνος σε κεφαλαία: «%s»" % w,
                 "Οι λέξεις που γράφονται εξ ολοκλήρου με κεφαλαία δεν τονίζονται "
                 "(διατηρούνται μόνο τα διαλυτικά).", [fixed]))
        # κανόνας τελικού -ν
        if final_n and i + 1 < len(words):
            fw = fold(w)
            rule = FINAL_N_WORDS.get(fw)
            nxt_s, nxt_e, nxt = words[i + 1]
            gap = text[e:nxt_s]
            if rule and gap.strip() == "" and len(gap) <= 2 and has_greek(nxt):
                with_n, without_n, check_add, check_remove = rule
                keep = _keeps_n(nxt)
                prev = fold(words[i - 1][2]) if i > 0 else ""
                if check_add and keep and not (fw == "δε" and prev in ARTICLES):
                    rep = match_case(w, with_n)
                    add((s, e, "warning", "Τελικό -ν: «%s %s» → «%s %s»" % (w, nxt, rep, nxt),
                         "Το τελικό -ν διατηρείται μπροστά από φωνήεν και από κ, π, τ, ξ, ψ, "
                         "μπ, ντ, γκ, τσ, τζ.", [rep]))
                elif check_remove and keep is False:
                    rep = match_case(w, without_n)
                    add((s, e, "info", "Τελικό -ν: «%s %s» → «%s %s»" % (w, nxt, rep, nxt),
                         "Σύμφωνα με τη γραμματική, το τελικό -ν παραλείπεται μπροστά από "
                         "σύμφωνα εκτός των κ, π, τ, ξ, ψ, μπ, ντ, γκ, τσ, τζ.", [rep]))

    # ανισόρροπες παρενθέσεις / εισαγωγικά
    for opener, closer, name in (("(", ")", "παρένθεση"), ("«", "»", "εισαγωγικά"),
                                 ("[", "]", "αγκύλη")):
        stack = []
        for idx, ch in enumerate(text):
            if ch == opener:
                stack.append(idx)
            elif ch == closer:
                if stack:
                    stack.pop()
                else:
                    add((idx, idx + 1, "warning", "Κλείνει %s που δεν άνοιξε" % name,
                         "Βρέθηκε «%s» χωρίς αντίστοιχο «%s»." % (closer, opener), []))
        for idx in stack:
            add((idx, idx + 1, "warning", "Ανοίγει %s που δεν κλείνει" % name,
                 "Βρέθηκε «%s» χωρίς αντίστοιχο «%s» στην ίδια παράγραφο." % (opener, closer), []))
    return out


# ------------------------------------------------------------------ λεξικά LO

def dictionary_list(ctx):
    """Η λίστα λεξικών χρήστη του LibreOffice (standard.dic, λίστες αγνόησης κ.λπ.)."""
    return ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.linguistic2.DictionaryList", ctx)


class SpellHelper(object):
    """Ορθογραφικός έλεγχος με τις υπηρεσίες ορθογραφίας του LibreOffice.

    Δεν χρησιμοποιείται ο διανομέας του LinguServiceManager, γιατί έχει δύο
    εκδοχές της isValid (XSpellChecker/XSpellChecker1) και το pyuno επιλέγει
    λάθος. Καλούνται απευθείας οι ρυθμισμένες υπηρεσίες για κάθε γλώσσα και
    ελέγχονται και τα λεξικά χρήστη (λέξεις που έχει «προσθέσει» ο χρήστης)."""

    def __init__(self, ctx):
        from com.sun.star.lang import Locale
        self.Locale = Locale
        self.ctx = ctx
        self.lsm = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.linguistic2.LinguServiceManager", ctx)
        try:
            self.dictlist = dictionary_list(ctx)
        except Exception:
            self.dictlist = None
        self.checkers = {}
        self.cache = {}
        self.missing = set()

    def locale(self, lang, country):
        return self.Locale(lang, country, "")

    def _checkers(self, loc):
        key = (loc.Language, loc.Country)
        if key not in self.checkers:
            found = []
            try:
                names = self.lsm.getConfiguredServices(
                    "com.sun.star.linguistic2.SpellChecker", loc)
                for n in names:
                    try:
                        inst = self.ctx.ServiceManager.createInstanceWithContext(n, self.ctx)
                        if inst is not None and inst.hasLocale(loc):
                            found.append(inst)
                    except Exception:
                        pass
            except Exception:
                pass
            self.checkers[key] = found
            if not found:
                self.missing.add("%s-%s" % key)
        return self.checkers[key]

    def has_locale(self, loc):
        return bool(self._checkers(loc))

    def _in_user_dicts(self, word, loc):
        if self.dictlist is None:
            return False
        try:
            return self.dictlist.queryDictionaryEntry(word, loc, True, True) is not None
        except Exception:
            return False

    def check(self, word, loc):
        """None αν η λέξη είναι σωστή, αλλιώς λίστα προτάσεων."""
        key = (word, loc.Language, loc.Country)
        if key in self.cache:
            return self.cache[key]
        res = None
        checkers = self._checkers(loc)
        try:
            if checkers and not any(c.isValid(word, loc, ()) for c in checkers) \
                    and not self._in_user_dicts(word, loc):
                res = []
                for c in checkers:
                    alts = c.spell(word, loc, ())
                    if alts is not None:
                        res += [a for a in alts.getAlternatives() if a not in res]
                res = res[:6]
        except Exception:
            res = None
        self.cache[key] = res
        return res


def _para_locale(p):
    try:
        loc = p.para.CharLocale
        return loc
    except Exception:
        return None


def _word_locale(w, para_loc, el):
    if has_greek(w):
        return el
    if para_loc is None or para_loc.Language in ("el", "zxx", ""):
        return None         # λατινικοί όροι μέσα σε ελληνικό κείμενο: συνήθως ονόματα
    return para_loc


def _spell_item(s, e, word, loc, res, note=""):
    details = ("Η λέξη δεν βρέθηκε στο λεξικό (%s-%s).%s" % (loc.Language, loc.Country, note)) + \
        ("\nΠροτάσεις: " + ", ".join(res) if res else "\nΔεν υπάρχουν προτάσεις.")
    return (s, e, "error", "Ορθογραφία: «%s»" % word, details, res[:4],
            {"kind": "spell", "word": word, "delete": True})


def spell_paragraphs(paras, helper, ignore_allcaps, skip_map):
    """Ορθογραφικός έλεγχος όλων των παραγράφων. Επιστρέφει {index: [items]}.

    Λαμβάνει υπόψη τον συλλαβισμό: λέξεις με προαιρετικό ενωτικό (soft hyphen)
    ελέγχονται χωρίς αυτό, και λέξεις χωρισμένες με παύλα στο τέλος γραμμής ή
    παραγράφου («επι-» / «στήμη») ελέγχονται ενωμένες."""
    el = helper.locale("el", "GR")
    toks = []
    for p in paras:
        lst = []
        for mo in WORD_RE.finditer(p.text):
            lst.append((mo.start(), mo.end(), mo.group()))
        toks.append(lst)
    skip_tok = set()        # (θέση παραγράφου στη λίστα, start)
    out = {}
    for i, p in enumerate(paras):
        para_loc = _para_locale(p)
        items = out.setdefault(p.index, [])
        lst = toks[i]
        for j, (s, e, w) in enumerate(lst):
            if (i, s) in skip_tok:
                continue
            word = clean_word(w)
            # --- λέξη χωρισμένη με παύλα («επι-στήμη», «επι- στήμη», «επι-» ¶ «στήμη»)
            hm = _HYPH_RE.match(p.text, e)
            if hm and len(word) >= 1:
                nxt = None
                gap = hm.group(1)
                after = hm.end()
                if j + 1 < len(lst) and lst[j + 1][0] == after:
                    nxt = (i, lst[j + 1])
                elif after >= len(p.text.rstrip()) and i + 1 < len(paras) and toks[i + 1]:
                    first = toks[i + 1][0]
                    if paras[i + 1].text[:first[0]].strip() == "":
                        nxt = (i + 1, first)
                        gap = "\n"
                if nxt is not None and nxt[1][2][:1].islower():
                    ni, (ns, ne, nw) = nxt
                    joined = word + clean_word(nw)
                    loc = _word_locale(joined, para_loc, el)
                    if loc is not None and helper.has_locale(loc):
                        res = helper.check(joined, loc)
                        if res is None:
                            skip_tok.add((ni, ns))      # σωστή χωρισμένη λέξη
                            continue
                        if gap:                         # πραγματικός χωρισμός στο τέλος γραμμής
                            skip_tok.add((ni, ns))
                            end = ne if ni == i else e + 1
                            items.append(_spell_item(
                                s, end, joined, loc, res,
                                " Η λέξη είναι χωρισμένη με παύλα και ελέγχθηκε ενωμένη."))
                            continue
            if len(word) < 2 or _overlaps(s, e, skip_map.get(p.index, [])):
                continue
            if ignore_allcaps and word.isupper():
                continue
            if has_greek(word) and any(is_latin_letter(c) for c in word):
                continue        # καλύπτεται από τον κανόνα ανάμεικτων χαρακτήρων
            loc = _word_locale(word, para_loc, el)
            if loc is None or not helper.has_locale(loc):
                continue
            res = helper.check(word, loc)
            if res is None:
                continue
            items.append(_spell_item(s, e, word, loc, res))
    return out


def add_to_dictionary(ctx, word):
    """Προσθέτει τη λέξη στο λεξικό χρήστη του LibreOffice (standard.dic).
    Η λέξη γίνεται αποδεκτή και από τον αυτόματο ορθογραφικό έλεγχο του LibreOffice."""
    dl = dictionary_list(ctx)
    dic = None
    for name in ("standard.dic",):
        try:
            dic = dl.getDictionaryByName(name)
        except Exception:
            dic = None
        if dic is not None:
            break
    if dic is None:
        import uno
        from com.sun.star.lang import Locale
        ps = ctx.ServiceManager.createInstanceWithContext("com.sun.star.util.PathSubstitution", ctx)
        url = ps.substituteVariables("$(user)/wordbook/standard.dic", True)
        dic = dl.createDictionary("standard.dic", Locale("", "", ""),
                                  uno.Enum("com.sun.star.linguistic2.DictionaryType", "POSITIVE"),
                                  url)
        dl.addDictionary(dic)
    if not dic.isActive():
        dic.setActive(True)
    if dic.getEntry(word) is None and not dic.add(word, False, ""):
        raise RuntimeError("Δεν ήταν δυνατή η προσθήκη της λέξης «%s» στο λεξικό «%s»."
                           % (word, dic.getName()))
    try:
        dic.store()     # XStorable: αποθήκευση άμεσα στον δίσκο
    except Exception:
        pass
    return "Η λέξη «%s» προστέθηκε στο λεξικό χρήστη (%s)." % (word, dic.getName())


def _overlaps(s, e, spans):
    for a, b in spans:
        if s < b and a < e:
            return True
    return False


# ------------------------------------------------------------------ proofreaders του LO

class ProofHelper(object):
    def __init__(self, ctx):
        self.ctx = ctx
        self.lsm = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.linguistic2.LinguServiceManager", ctx)
        self.cache = {}

    def proofreaders(self, loc):
        key = (loc.Language, loc.Country)
        if key not in self.cache:
            insts = []
            try:
                names = self.lsm.getConfiguredServices(
                    "com.sun.star.linguistic2.Proofreader", loc)
                for n in names:
                    try:
                        inst = self.ctx.ServiceManager.createInstanceWithContext(n, self.ctx)
                        if inst and inst.hasLocale(loc):
                            insts.append(inst)
                    except Exception:
                        pass
            except Exception:
                pass
            self.cache[key] = insts
        return self.cache[key]

    def check(self, text, loc, doc_id="doccheck"):
        out = []
        for pr in self.proofreaders(loc):
            start = 0
            guard = 0
            while start < len(text) and guard < 200:
                guard += 1
                try:
                    res = pr.doProofreading(doc_id, text, loc, start, len(text), ())
                except Exception:
                    break
                for err in res.aErrors:
                    sug = list(err.aSuggestions)[:4]
                    msg = err.aShortComment or err.aFullComment or "Γραμματικό ζήτημα"
                    out.append((err.nErrorStart, err.nErrorStart + err.nErrorLength, "warning",
                                msg, err.aFullComment or "", sug))
                nxt = res.nBehindEndOfSentencePosition
                if nxt <= start:
                    break
                start = nxt
        return out


# ------------------------------------------------------------------ LanguageTool HTTP

def languagetool_check(paras, url, lang, timeout=20, chunk_limit=15000):
    """Στέλνει κείμενο σε διακομιστή LanguageTool. Επιστρέφει {index παραγράφου: [ευρήματα]}."""
    import urllib.parse
    import urllib.request
    results = {}
    errors = []
    endpoint = url.rstrip("/")
    if not endpoint.endswith("/v2/check"):
        endpoint += "/v2/check"
    chunks = []
    cur, cur_len = [], 0
    for p in paras:
        if not p.text.strip():
            continue
        if cur and cur_len + len(p.text) + 2 > chunk_limit:
            chunks.append(cur)
            cur, cur_len = [], 0
        cur.append(p)
        cur_len += len(p.text) + 2
    if cur:
        chunks.append(cur)
    for chunk in chunks:
        offsets = []
        pos = 0
        texts = []
        for p in chunk:
            offsets.append((pos, p))
            texts.append(p.text)
            pos += len(p.text) + 2
        data = urllib.parse.urlencode({"text": "\n\n".join(texts), "language": lang or "auto"})
        req = urllib.request.Request(endpoint, data=data.encode("utf-8"),
                                     headers={"Content-Type": "application/x-www-form-urlencoded",
                                              "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as ex:
            errors.append(str(ex))
            break
        for m in payload.get("matches", []):
            off, length = m.get("offset", 0), m.get("length", 0)
            target = None
            for start, p in offsets:
                if start <= off < start + len(p.text) + 1:
                    target = (start, p)
            if not target:
                continue
            start, p = target
            reps = [r.get("value", "") for r in m.get("replacements", [])][:4]
            rule = m.get("rule", {}) or {}
            cat = (rule.get("category") or {}).get("id", "")
            sev = "error" if cat in ("TYPOS", "GRAMMAR") else "warning"
            results.setdefault(p.index, []).append(
                (off - start, off - start + length, sev, m.get("message", "LanguageTool"),
                 "LanguageTool: %s" % (rule.get("description") or rule.get("id", "")), reps))
    return results, errors


# ------------------------------------------------------------------ κύρια συνάρτηση

def check(ctx, paras, settings, progress=None):
    g = settings["grammar"]
    findings = []
    notes = []
    helper = None
    if g.get("spellcheck") and ctx is not None:
        try:
            helper = SpellHelper(ctx)
        except Exception as ex:
            notes.append("Ο ορθογραφικός έλεγχος δεν είναι διαθέσιμος: %s" % ex)
    proof = None
    if g.get("lo_proofreaders") and ctx is not None:
        try:
            proof = ProofHelper(ctx)
        except Exception:
            proof = None
    lt = {}
    if g.get("languagetool"):
        lt, errs = languagetool_check(paras, g.get("languagetool_url", ""),
                                      g.get("languagetool_lang", "el-GR"))
        for e in errs:
            notes.append("LanguageTool: αδυναμία σύνδεσης (%s)" % e)
    limit = int(g.get("max_findings", 500) or 500)
    n = len(paras)
    skip_map = {}
    for p in paras:
        skip_map[p.index] = [(mo.start(), mo.end()) for mo in URL_RE.finditer(p.text)] + \
            [(a, b) for (a, b, _u) in p.links]
    spelled = {}
    if helper is not None:
        spelled = spell_paragraphs(paras, helper, g.get("ignore_allcaps", True), skip_map)
    for k, p in enumerate(paras):
        if progress and k % 20 == 0:
            progress(k, n)
        text = p.text
        if not text.strip():
            continue
        skip = skip_map[p.index]
        items = []
        if g.get("builtin_rules", True):
            items += [it for it in builtin_rules(text, g.get("final_n", True))
                      if not _overlaps(it[0], it[1], skip)]
        items += spelled.get(p.index, [])
        if proof is not None:
            loc = _para_locale(p)
            if loc is not None and loc.Language not in ("", "zxx"):
                items += proof.check(text, loc)
            if has_greek(text) and (loc is None or loc.Language != "el"):
                from com.sun.star.lang import Locale
                items += proof.check(text, Locale("el", "GR", ""))
        items += lt.get(p.index, [])
        seen = set()
        for item in sorted(items, key=lambda x: (x[0], x[1])):
            s, e, sev, msg, details, reps = item[:6]
            meta = item[6] if len(item) > 6 else {}
            key = (s, e)
            if key in seen:
                continue
            seen.add(key)
            snippet = text[max(0, s - 25):min(len(text), e + 25)].replace("\n", " ")
            f = Finding("grammar", sev, msg,
                        details=("%s\n\nΑπόσπασμα: «…%s…»" % (details, snippet)).strip(),
                        rng=p.range(s, e), snippet=text[s:e])
            f.context = snippet
            f.kind = meta.get("kind")
            f.word = meta.get("word")
            f.can_delete = bool(meta.get("delete")) or bool(WORD_RE.fullmatch(text[s:e]))
            for r in reps:
                shown = r if r.strip() else ("(διαγραφή)" if r == "" else "(κενό)")
                f.add_replacement("Αντικατάσταση με «%s»" % shown, r)
            findings.append(f)
            if len(findings) >= limit:
                notes.append("Εμφανίζονται τα πρώτα %d ευρήματα σύνταξης." % limit)
                return findings, notes
    if helper is not None and helper.missing:
        miss = sorted(helper.missing)
        if "el-GR" in miss:
            notes.append("Δεν είναι εγκατεστημένο ελληνικό λεξικό ορθογραφίας στο LibreOffice. "
                         "Εγκαταστήστε το (Εργαλεία › Γλώσσα › Περισσότερα λεξικά) για "
                         "πλήρη ορθογραφικό έλεγχο.")
        others = [m for m in miss if m != "el-GR"]
        if others:
            notes.append("Χωρίς λεξικό για: %s" % ", ".join(others))
    return findings, notes
