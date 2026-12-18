# -*- coding: utf-8 -*-
"""Ρυθμίσεις του πρόσθετου, αποθηκευμένες σε JSON στο προφίλ χρήστη του LibreOffice."""

import copy
import json
import os

DEFAULTS = {
    "checks": {
        "grammar": True,
        "dates": True,
        "links": True,
        "pagination": True,
    },
    "grammar": {
        "spellcheck": True,          # ορθογραφία με τα λεξικά του LibreOffice
        "builtin_rules": True,       # ενσωματωμένοι κανόνες (κενά, στίξη, επαναλήψεις...)
        "final_n": True,             # κανόνας τελικού -ν (τη/την, δε/δεν ...)
        "lo_proofreaders": True,     # γραμματικοί ελεγκτές εγκατεστημένοι στο LibreOffice
        "languagetool": False,       # εξωτερικός διακομιστής LanguageTool
        "languagetool_url": "http://localhost:8081",
        "languagetool_lang": "el-GR",
        "ignore_allcaps": True,
        "max_findings": 500,
    },
    "dates": {
        "reference": "auto",         # auto | properties | today | manual
        "manual_date": "",           # ηη/μμ/εεεε
        "weekday": True,             # ημέρα εβδομάδας σύμφωνη με το ημερολόγιο
        "invalid": True,             # ανύπαρκτες ημερομηνίες (π.χ. 30 Φεβρουαρίου)
        "holidays": True,            # Σαββατοκύριακα και επίσημες αργίες
        "past": False,               # ημερομηνίες πριν από την ημερομηνία του εγγράφου
        "other_year": False,         # ημερομηνίες με έτος διαφορετικό από του εγγράφου
    },
    "links": {
        "check_status": True,        # έλεγχος αν ο σύνδεσμος απαντά (HTTP)
        "timeout": 6,
        "plain_urls": True,          # διευθύνσεις γραμμένες ως απλό κείμενο
        "internal": True,            # εσωτερικοί σύνδεσμοι (#σελιδοδείκτης) και αρχεία
    },
    "pagination": {
        "max_lines": 2,              # «κομμένη» σελίδα: έως τόσες γραμμές
        "empty_pages": True,         # σελίδες με μόνο κενές παραγράφους
    },
    "ignored": [],                   # μόνιμα αγνοημένα ευρήματα (κλειδιά)
    "similar_threshold": 75,         # εύρεση όμοιων: ελάχιστη ομοιότητα (%)
    "replace_history": [],           # εύρεση όμοιων: πρόσφατα κείμενα αντικατάστασης
    "replacements": {},              # εύρεση όμοιων: λέξη -> αντικατάσταση που χρησιμοποιήθηκε
    "formatting": {                  # αυτόματη μορφοποίηση: τι ομοιομορφοποιείται
        "body": True, "heading": True, "list": True, "caption": True, "image": True,
        "table": True, "short": True, "empty": False,
        "font": True, "align": True, "indent": True, "spacing": True,
    },
}

FILE_NAME = "doccheck-settings.json"


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            # ελεύθερα λεξικά (π.χ. "replacements") αντιγράφονται όπως είναι
            out[k] = _merge(out[k], v) if out[k] else copy.deepcopy(v)
        elif k in out:
            out[k] = v
    return out


def settings_path(ctx=None):
    if ctx is not None:
        try:
            import uno
            ps = ctx.ServiceManager.createInstanceWithContext(
                "com.sun.star.util.PathSubstitution", ctx)
            url = ps.substituteVariables("$(user)/config", True)
            folder = uno.fileUrlToSystemPath(url)
            if not os.path.isdir(folder):
                os.makedirs(folder)
            return os.path.join(folder, FILE_NAME)
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "." + FILE_NAME)


def load(ctx=None):
    path = settings_path(ctx)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return _merge(DEFAULTS, json.load(f))
    except Exception:
        return copy.deepcopy(DEFAULTS)


def save(settings, ctx=None):
    path = settings_path(ctx)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)
    return path


def defaults():
    return copy.deepcopy(DEFAULTS)
