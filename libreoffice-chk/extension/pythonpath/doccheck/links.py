# -*- coding: utf-8 -*-
"""Έλεγχος συνδέσμων: συλλογή υπερσυνδέσμων, έλεγχος αν απαντούν,
άνοιγμα στον προεπιλεγμένο φυλλομετρητή."""

import os
import re
import ssl
import socket
from concurrent.futures import ThreadPoolExecutor

from .common import Finding, Action

PLAIN_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"«»]+", re.I)
TRAIL = ".,;:!?)]}»'\"·…"
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36 LibreOffice-DocCheck")


class Link(object):
    def __init__(self, url, text, rng, where, plain=False, kind="text"):
        self.url = url
        self.text = text
        self.rng = rng
        self.where = where
        self.plain = plain
        self.kind = kind
        self.status = None      # (ok: True/False/None, περιγραφή)
        self.noscheme = False   # υπερσύνδεσμος ιστού χωρίς http(s)://


FILE_EXTENSIONS = {"pdf", "odt", "ods", "odp", "odg", "doc", "docx", "xls", "xlsx", "ppt",
                   "pptx", "txt", "rtf", "htm", "html", "png", "jpg", "jpeg", "gif", "svg",
                   "zip", "csv", "mp3", "mp4", "py", "xml", "json", "ggb"}
_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)
_DOMAIN_RE = re.compile(r"^(?:www\.)?([a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+([a-z]{2,24})"
                        r"(?::\d+)?(?:[/?#]|$)", re.I)


def has_scheme(url):
    return bool(_SCHEME_RE.match(url.strip()))


def looks_like_domain(url):
    """Αληθές για διευθύνσεις ιστού χωρίς πρωτόκολλο, π.χ. «www.ekfe.gr», «site.gr/σελίδα».
    Ψευδές για ονόματα αρχείων όπως «αναφορά.pdf»."""
    u = url.strip()
    if u.lower().startswith("www."):
        return True
    mo = _DOMAIN_RE.match(u)
    if not mo:
        return False
    host = re.split(r"[/?#:]", u, 1)[0]
    return host.rsplit(".", 1)[-1].lower() not in FILE_EXTENSIONS


def normalize_url(url):
    """Συμπληρώνει «https://» σε διευθύνσεις ιστού που δεν έχουν πρωτόκολλο."""
    u = url.strip()
    if not has_scheme(u) and looks_like_domain(u):
        u = "https://" + u
    return u


def collect(doc, paras, opts):
    links = []
    for p in paras:
        for (s, e, url) in p.links:
            links.append(Link(url, p.text[s:e], p.range(s, e), p.where))
        if opts.get("plain_urls", True):
            linked = [(s, e) for (s, e, _u) in p.links]
            for mo in PLAIN_URL_RE.finditer(p.text):
                s, e = mo.start(), mo.end()
                while e > s and p.text[e - 1] in TRAIL:
                    if p.text[e - 1] == ")" and "(" in p.text[s:e - 1]:
                        break
                    e -= 1
                if any(s < b and a < e for a, b in linked):
                    continue
                links.append(Link(normalize_url(p.text[s:e]), p.text[s:e], p.range(s, e),
                                  p.where, plain=True))
    # εικόνες με υπερσύνδεσμο
    try:
        go = doc.getGraphicObjects()
        for n in go.getElementNames():
            g = go.getByName(n)
            url = getattr(g, "HyperLinkURL", "") or ""
            if url:
                links.append(Link(url, "[εικόνα %s]" % n, g, "Εικόνα «%s»" % n,
                                  kind="graphic"))
    except Exception:
        pass
    return links


# ------------------------------------------------------------------ έλεγχος

def _http_status_once(url, timeout):
    import urllib.request
    import urllib.error

    def _req(method):
        req = urllib.request.Request(url, method=method, headers={
            "User-Agent": USER_AGENT, "Accept": "text/html,*/*"})
        return urllib.request.urlopen(req, timeout=timeout)
    try:
        try:
            resp = _req("HEAD")
        except urllib.error.HTTPError as ex:
            # αρκετοί διακομιστές απαντούν λάθος σε HEAD αλλά σωστά σε GET
            if ex.code >= 400:
                resp = _req("GET")
            else:
                raise
        code = resp.getcode()
        final = resp.geturl()
        resp.close()
        note = "Λειτουργεί (%s)" % code
        if final and final.rstrip("/") != url.rstrip("/"):
            note += " — ανακατευθύνει στο %s" % final
        return True, note
    except urllib.error.HTTPError as ex:
        if ex.code in (401, 403, 429):
            return None, ("Ο διακομιστής απάντησε %d (πιθανόν απαιτεί σύνδεση ή μπλοκάρει "
                          "αυτόματους ελέγχους) — ελέγξτε τον στον φυλλομετρητή" % ex.code)
        if ex.code == 404:
            return False, "Η σελίδα δεν βρέθηκε (404)"
        if ex.code >= 500:
            return False, "Σφάλμα διακομιστή (%d)" % ex.code
        return False, "Σφάλμα HTTP %d" % ex.code
    except urllib.error.URLError as ex:
        reason = ex.reason
        if "tunnel" in str(reason).lower() or "proxy" in str(reason).lower():
            return None, "Η σύνδεση μπλοκαρίστηκε από διακομιστή μεσολάβησης (proxy): %s" % reason
        if isinstance(reason, ssl.SSLError) or "CERTIFICATE" in str(reason).upper():
            return None, "Δεν ήταν δυνατή η επαλήθευση του πιστοποιητικού ασφαλείας (%s)" % reason
        if isinstance(reason, socket.gaierror):
            return False, "Ο διακομιστής δεν βρέθηκε (λάθος διεύθυνση ή χωρίς σύνδεση στο διαδίκτυο)"
        if isinstance(reason, socket.timeout) or "timed out" in str(reason):
            return None, "Λήξη χρόνου αναμονής — ο διακομιστής δεν απάντησε εγκαίρως"
        return None, ("Αδυναμία σύνδεσης (%s) — ελέγξτε τη σύνδεση στο διαδίκτυο ή ανοίξτε "
                      "τον σύνδεσμο στον φυλλομετρητή" % reason)
    except socket.timeout:
        return None, "Λήξη χρόνου αναμονής — ο διακομιστής δεν απάντησε εγκαίρως"
    except Exception as ex:
        return None, "Δεν ελέγχθηκε (%s)" % ex


def _is_network_failure(st):
    return st[0] is not True and (st[1].startswith(NET_PREFIXES) or "πιστοποιητικού" in st[1])


def _http_status(url, timeout):
    """Έλεγχος με εναλλακτική δοκιμή: αν το http:// δεν απαντά, δοκιμάζεται το https://
    (και για διευθύνσεις χωρίς πρωτόκολλο: πρώτα https://, μετά http://)."""
    if not has_scheme(url):
        first = _http_status_once("https://" + url, timeout)
        if first[0] is True or not _is_network_failure(first):
            return first
        second = _http_status_once("http://" + url, timeout)
        return second if second[0] is True else first
    st = _http_status_once(url, timeout)
    if url.lower().startswith("http://") and _is_network_failure(st):
        alt = _http_status_once("https://" + url[7:], timeout)
        if alt[0] is True:
            return True, alt[1] + " — μέσω https (προτείνεται αλλαγή του συνδέσμου σε https://)"
    return st


def _internal_status(doc, target):
    """Έλεγχος εσωτερικού συνδέσμου (#όνομα ή #όνομα|τύπος)."""
    name, kind = target, ""
    if "|" in target:
        name, kind = target.rsplit("|", 1)
    try:
        if kind == "outline":
            enum = doc.getText().createEnumeration()
            while enum.hasMoreElements():
                el = enum.nextElement()
                try:
                    if el.OutlineLevel > 0 and el.getString().strip() and \
                            name.strip().endswith(el.getString().strip()):
                        return True, "Ο εσωτερικός σύνδεσμος οδηγεί σε υπάρχουσα επικεφαλίδα"
                except Exception:
                    pass
            return False, "Δεν βρέθηκε επικεφαλίδα «%s»" % name
        coll = {"table": "getTextTables", "frame": "getTextFrames", "graphic": "getGraphicObjects",
                "region": "getTextSections", "ole": "getEmbeddedObjects"}.get(kind,
                                                                            "getBookmarks")
        if getattr(doc, coll)().hasByName(name):
            return True, "Ο εσωτερικός σύνδεσμος οδηγεί σε υπάρχον στοιχείο"
        return False, "Ο σελιδοδείκτης/στόχος «%s» δεν υπάρχει στο έγγραφο" % name
    except Exception as ex:
        return None, "Δεν ελέγχθηκε (%s)" % ex


def _file_status(doc, url):
    try:
        import uno
        target = url
        if not re.match(r"^[a-z][a-z0-9+.-]*:", url, re.I):
            base = doc.getURL()
            if not base:
                return None, "Σχετική διαδρομή σε μη αποθηκευμένο έγγραφο"
            target = base.rsplit("/", 1)[0] + "/" + url
        path = uno.fileUrlToSystemPath(target.split("#")[0])
        if os.path.exists(path):
            return True, "Το αρχείο υπάρχει"
        return False, "Το αρχείο δεν βρέθηκε: %s" % path
    except Exception as ex:
        return None, "Δεν ελέγχθηκε (%s)" % ex


def check_status(doc, links, opts, progress=None):
    timeout = float(opts.get("timeout", 6) or 6)
    web = {}
    for ln in links:
        u = ln.url
        low = u.lower()
        if ln.plain and not has_scheme(ln.text):
            # απλό κείμενο «www.site.gr»: δοκιμή με https:// και μετά με http://
            if opts.get("check_status", True):
                web.setdefault(ln.text.strip(), []).append(ln)
            else:
                ln.status = (None, "Δεν ελέγχθηκε (ο έλεγχος απόκρισης είναι απενεργοποιημένος)")
        elif low.startswith("#"):
            ln.status = _internal_status(doc, u[1:]) if opts.get("internal", True) else \
                (None, "Εσωτερικός σύνδεσμος")
        elif low.startswith("mailto:"):
            ok = re.match(r"^mailto:[^@\s]+@[^@\s]+\.[^@\s]+", u, re.I)
            ln.status = (True if ok else False,
                         "Διεύθυνση ηλεκτρονικού ταχυδρομείου" if ok else "Μη έγκυρη διεύθυνση email")
        elif not has_scheme(u) and looks_like_domain(u):
            ln.noscheme = True
            if opts.get("check_status", True):
                web.setdefault(u, []).append(ln)
            else:
                ln.status = (None, "Δεν ελέγχθηκε (ο έλεγχος απόκρισης είναι απενεργοποιημένος)")
        elif low.startswith("http://") or low.startswith("https://"):
            if opts.get("check_status", True):
                web.setdefault(u, []).append(ln)
            else:
                ln.status = (None, "Δεν ελέγχθηκε (ο έλεγχος απόκρισης είναι απενεργοποιημένος)")
        elif low.startswith("file:") or not re.match(r"^[a-z][a-z0-9+.-]*:", low):
            ln.status = _file_status(doc, u) if opts.get("internal", True) else \
                (None, "Σύνδεσμος σε αρχείο")
        else:
            ln.status = (None, "Σύνδεσμος τύπου «%s»" % low.split(":", 1)[0])
    if web:
        _check_web(web, timeout, progress)


NET_PREFIXES = ("Ο διακομιστής δεν βρέθηκε", "Αδυναμία σύνδεσης", "Λήξη χρόνου", "Η σύνδεση μπλοκαρίστηκε")


def _check_web(web, timeout, progress):
    urls = list(web)
    done = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = {u: ex.submit(_http_status, u, timeout) for u in urls}
        for u in urls:
            try:
                st = futures[u].result(timeout=timeout * 3 + 5)
            except Exception as e:
                st = (None, "Δεν ελέγχθηκε (%s)" % e)
            for ln in web[u]:
                ln.status = st
            done += 1
            if progress:
                progress(done, len(urls))
    # Αν ΚΑΝΕΝΑΣ διακομιστής δεν απάντησε, μάλλον δεν υπάρχει σύνδεση στο διαδίκτυο:
    # δεν χαρακτηρίζουμε τους συνδέσμους «σπασμένους».
    statuses = [web[u][0].status for u in urls]
    if statuses and all(st and st[1].startswith(NET_PREFIXES) for st in statuses):
        for u in urls:
            for ln in web[u]:
                ln.status = (None, "Δεν ελέγχθηκε: φαίνεται ότι δεν υπάρχει σύνδεση στο "
                                   "διαδίκτυο (%s)" % ln.status[1])


def make_findings(links, opener):
    out = []
    for ln in links:
        ok, note = ln.status or (None, "")
        if ok is False:
            sev, head = "error", "Σπασμένος σύνδεσμος"
        elif ok is None and ln.url.lower().startswith("http"):
            sev, head = "warning", "Σύνδεσμος προς έλεγχο"
        else:
            sev, head = "info", "Σύνδεσμος"
        if ln.plain:
            head = "Διεύθυνση χωρίς ενεργό σύνδεσμο" if ok is not False else head + " (απλό κείμενο)"
            if sev == "info":
                sev = "warning"
        label = ln.text if ln.text and ln.text.strip() != ln.url else ""
        msg = "%s: %s" % (head, ln.url) + ("  «%s»" % label.strip()[:40] if label else "")
        details = "Διεύθυνση: %s\nΚείμενο: %s\nΘέση: %s\nΚατάσταση: %s" % (
            ln.url, ln.text, ln.where, note or "—")
        if ln.plain:
            details += ("\n\nΗ διεύθυνση είναι γραμμένη ως απλό κείμενο και δεν είναι "
                        "«πατήσιμη». Μπορείτε να τη μετατρέψετε σε υπερσύνδεσμο.")
        fixed_url = normalize_url(ln.url)
        if ln.noscheme:
            if ok is not False:
                sev = "info"
                msg = "Σύνδεσμος χωρίς https://: %s" % ln.url + (
                    "  «%s»" % label.strip()[:40] if label else "")
            details += ("\n\nΟ υπερσύνδεσμος δεν ξεκινά με «https://» ή «http://». Ελέγχθηκε ως "
                        "διεύθυνση ιστού. Για να ανοίγει σωστά από το έγγραφο (Ctrl+κλικ) σε κάθε "
                        "πρόγραμμα, προτείνεται η μορφή: %s" % fixed_url)
        f = Finding("links", sev, msg, details=details, rng=ln.rng, snippet=ln.text, url=fixed_url)
        f.ikey = "links|" + ln.url
        f.context = "%s|%s" % (ln.text, ln.where)
        if opener is not None and not ln.url.startswith("#"):
            f.actions.append(Action("Άνοιγμα στον φυλλομετρητή", _opener(opener, fixed_url),
                                    closes=False))
        if ln.plain:
            f.actions.append(Action("Μετατροπή σε υπερσύνδεσμο", _linker(ln.rng, fixed_url)))
        elif ln.noscheme:
            f.actions.append(Action("Συμπλήρωση σε «%s»" % fixed_url, _linker(ln.rng, fixed_url)))
        out.append(f)
    return out


def _opener(opener, url):
    def _do():
        opener(url)
        return "Άνοιξε: %s" % url
    return _do


def _linker(rng, url):
    def _do():
        rng.HyperLinkURL = url
    return _do


def open_url(ctx, url):
    """Ανοίγει τη διεύθυνση στον προεπιλεγμένο φυλλομετρητή του συστήματος."""
    from com.sun.star.system.SystemShellExecuteFlags import URIS_ONLY
    she = ctx.ServiceManager.createInstanceWithContext(
        "com.sun.star.system.SystemShellExecute", ctx)
    she.execute(normalize_url(url), "", URIS_ONLY)


def check(ctx, doc, paras, settings, progress=None):
    opts = settings["links"]
    links = collect(doc, paras, opts)
    check_status(doc, links, opts, progress)
    opener = (lambda u: open_url(ctx, u)) if ctx is not None else None
    findings = make_findings(links, opener)
    notes = []
    if not links:
        notes.append("Δεν βρέθηκαν σύνδεσμοι στο έγγραφο.")
    else:
        broken = sum(1 for ln in links if ln.status and ln.status[0] is False)
        notes.append("Σύνδεσμοι: %d (σπασμένοι: %d)." % (len(links), broken))
    return findings, notes
