# -*- coding: utf-8 -*-
"""Κατασκευάζει (χωρίς να εμφανίσει) τα παράθυρα ρυθμίσεων και αποτελεσμάτων,
ώστε να εντοπίζονται λάθη ιδιοτήτων των controls. Χρήση: python3 tests/ui_smoke_test.py"""
import os
import uno
from lo_helper import start, stop, desktop, HERE
from doccheck import ui, runner, settings as S


def main():
    proc, ctx = start(port=2006)
    try:
        d = ui.settings_dialog(ctx, None, dry_run=True)
        print("Ρυθμίσεις: %d controls" % len(d.model.getElementNames()))
        d.dialog.dispose()
        doc = desktop(ctx).loadComponentFromURL(
            uno.systemPathToFileUrl(os.path.join(HERE, "dokimastiko.odt")), "_blank", 0, ())
        st = S.defaults()
        st["links"]["check_status"] = False
        rep = runner.run(ctx, doc, st)
        r = ui.ResultsDialog(ctx, doc, rep, None, st)
        lst = r.d.ctl("lst")
        print("Αποτελέσματα: %d γραμμές στη λίστα" % lst.getItemCount())
        for i in range(lst.getItemCount()):
            print("  ", lst.getItem(i))
        lst.selectItemPos(0, True)
        r.on_select()
        print("Λεπτομέρειες:", r.d.ctl("details").getModel().Text.splitlines()[0])
        print("Ενέργειες:", r.d.ctl("actions").getModel().StringItemList)
        r.apply()
        print("Κατάσταση:", r.d.ctl("status").getModel().Label, "|", lst.getItem(0))
        print("Μετά την εφαρμογή επιλεγμένο:", lst.getSelectedItemPos(), "(αυτόματα στο επόμενο)")
        n0 = lst.getItemCount()
        r.step(+1)
        r.step(-1)
        pos = lst.getSelectedItemPos()
        r.ignore(False)
        print("Αγνόηση: %d -> %d γραμμές, επιλεγμένο %d" % (n0, lst.getItemCount(), pos))
        assert lst.getItemCount() == n0 - 1
        spell = [i for i, f in enumerate(r.visible) if f.kind == "spell"]
        if spell:
            r._select(spell[0])
            print("Κουμπί:", r.d.ctl("b_dict").getModel().Label,
                  "| διαγραφή ενεργή:", r.d.ctl("b_delete").getModel().Enabled)
        dates = [i for i, f in enumerate(r.visible) if f.category == "dates"]
        r._select(dates[0])
        print("Κουμπί:", r.d.ctl("b_dict").getModel().Label,
              "| διαγραφή ενεργή:", r.d.ctl("b_delete").getModel().Enabled)
        n1 = lst.getItemCount()
        r.ignore(True)
        print("Αγνόηση όλων:", n1, "->", lst.getItemCount(), "|", r.d.ctl("status").getModel().Label)
        r.close()
        doc.close(True)
        print("OK")
    finally:
        stop(proc, ctx)


if __name__ == "__main__":
    main()
