# -*- coding: utf-8 -*-
"""Εκκίνηση LibreOffice σε headless λειτουργία για δοκιμές (σύνδεση μέσω socket)."""
import os
import subprocess
import sys
import tempfile
import time

import uno

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "extension", "pythonpath"))


def start(port=2002, headless=True, profile=None):
    import glob
    for lock in glob.glob(os.path.join(HERE, ".~lock.*#")):   # κλειδώματα από διακοπείσες δοκιμές
        os.remove(lock)
    profile = profile or os.path.join(tempfile.gettempdir(), "doccheck-test-profile")
    cmd = ["soffice", "--norestore", "--nolockcheck", "--nodefault",
           "-env:UserInstallation=" + uno.systemPathToFileUrl(profile),
           "--accept=socket,host=localhost,port=%d;urp;" % port]
    if headless:
        cmd.insert(1, "--headless")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    local = uno.getComponentContext()
    resolver = local.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local)
    for _ in range(120):
        try:
            ctx = resolver.resolve(
                "uno:socket,host=localhost,port=%d;urp;StarOffice.ComponentContext" % port)
            return proc, ctx
        except Exception:
            time.sleep(0.5)
    proc.kill()
    raise RuntimeError("Το LibreOffice δεν ξεκίνησε")


def prop(name, value):
    from com.sun.star.beans import PropertyValue
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def desktop(ctx):
    return ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)


def stop(proc, ctx=None):
    try:
        if ctx is not None:
            desktop(ctx).terminate()
    except Exception:
        pass
    try:
        proc.wait(timeout=10)
    except Exception:
        proc.kill()
