# -*- coding: utf-8 -*-
"""Αγνοήσεις ευρημάτων.

- Για τη συνεδρία: κρατιούνται στη μνήμη όσο είναι ανοιχτό το LibreOffice
  («Αγνόηση» = μόνο αυτή η εμφάνιση, «Αγνόηση όλων» = όλα τα ίδια ευρήματα).
- Μόνιμες: αποθηκεύονται στις ρυθμίσεις (λίστα "ignored") για μελλοντική χρήση.
  Οι ορθογραφικά «λάθος» λέξεις δεν μπαίνουν εδώ αλλά στο λεξικό χρήστη του LibreOffice.
"""

SESSION_OCCURRENCES = set()     # okey: συγκεκριμένη εμφάνιση
SESSION_ALL = set()             # ikey: όλα τα ίδια ευρήματα


def is_ignored(finding, settings):
    if finding.ikey is None:
        return False
    if finding.ikey in SESSION_ALL or finding.okey in SESSION_OCCURRENCES:
        return True
    return finding.ikey in set(settings.get("ignored", []))


def ignore_once(finding):
    if finding.okey:
        SESSION_OCCURRENCES.add(finding.okey)


def ignore_all(finding):
    if finding.ikey:
        SESSION_ALL.add(finding.ikey)


def ignore_permanently(finding, ctx):
    from . import settings as S
    st = S.load(ctx)
    lst = st.setdefault("ignored", [])
    if finding.ikey and finding.ikey not in lst:
        lst.append(finding.ikey)
        S.save(st, ctx)


def clear_session():
    SESSION_OCCURRENCES.clear()
    SESSION_ALL.clear()


def filter_findings(findings, settings):
    """Αφαιρεί τα αγνοημένα ευρήματα (και τα δευτερεύοντα ενός αγνοημένου κύριου)."""
    out = []
    skip_children = False
    for f in findings:
        if f.child:
            if not skip_children:
                out.append(f)
            continue
        skip_children = is_ignored(f, settings)
        if not skip_children:
            out.append(f)
    return out
