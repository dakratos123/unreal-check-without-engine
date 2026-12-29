"""Run under xvfb-run on Linux CI."""
from pathlib import Path
import shutil
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import desktop

with tempfile.TemporaryDirectory() as temp, patch.object(Path,'home',return_value=Path(temp)):
    game=Path(temp)/'game'
    shutil.copytree(root/'tests/Broken',game)
    win=tk.Tk()
    errors=[]
    win.report_callback_exception=lambda t,v,tb:errors.append(str(v))
    app=desktop.Window(win)
    def until(fn):
        end=time.monotonic()+12
        while not fn():
            win.update()
            assert not errors,errors
            assert time.monotonic()<end,app.text.get('1.0','end')
            time.sleep(.025)
        win.update()
    games=desktop.desktop_games.GameWindow(app)
    games.show(dict(fpsTimeline=[60,50,12,80]))
    win.update()
    assert games.chart.find_all()
    games.run(lambda:desktop.desktop_games.dev.blueprint('Begin Object Name="X"\nEnd Object'))
    until(lambda:not games.busy)
    assert '"nodes": 1' in games.last
    games.close()
    app.path.set(str(game))
    app.start()
    until(lambda:not app.busy)
    assert app.report['errors'] and app.selected()
    app.query.set('DOREPLIFETIME')
    win.update()
    assert app.rows and all('DOREPLIFETIME' in row['message'] for row in app.rows)
    app.query.set('')
    win.update()
    assert len(app.rows)==len(app.report['findings'])
    app.cs.set(True)
    app.translate()
    assert 'chyb' in app.status.get()
    suite=desktop.desktop_suite.panel(app,True)
    until(lambda:any(isinstance(w,tk.Text) and "Skóre" in w.get("1.0","end") for child in suite.winfo_children() for w in child.winfo_children()))
    suite.destroy()
    prefs=desktop.desktop_tools.preferences(app)
    win.update()
    prefs.destroy()
    panel=desktop.desktop_tools.panel(app)
    win.update()
    panel.destroy()
    app.copy()
    assert 'Lamp.h' in win.clipboard_get()
    app.fix(False)
    win.update()
    dialog=next(x for x in win.winfo_children() if isinstance(x,tk.Toplevel))
    dialog.winfo_children()[-1].invoke()
    until(lambda:not app.busy)
    assert app.resolved==1
    app.watch.set(True)
    shutil.copytree(root/'tests/Fine',game,dirs_exist_ok=True)
    until(lambda:app.report and app.report['files']==4)
    app.show_history()
    assert len(app.saved)>=3 and not errors
    win.destroy()
