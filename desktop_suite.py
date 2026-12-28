"""Advanced actions. Long operations run without blocking Tk."""
from pathlib import Path
import json
from queue import Queue,Empty
from threading import Thread
from tkinter import filedialog, messagebox, simpledialog
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

import check_suite as suite
import log_summary
import recovery
import ue_api
import ue_review as review


def panel(app,run=False):
    cfg=app.settings()
    if not cfg[0]:
        app.choose(False)
        cfg=app.settings()
    if not cfg[0]:
        return
    project=Path(cfg[0]).resolve(strict=True)
    if project.is_file() and project.suffix.lower() not in ('.uproject','.uplugin'):
        raise ValueError('Select a directory or Unreal project')
    root=review.root_of(project)
    tr=app.tr
    cz=app.cs.get()
    win=tk.Toplevel(app.win)
    win.geometry('950x650')
    win.title('Unreal Check   /   '+root.name)
    win.configure(bg='#101923')
    toolbar=ttk.Frame(win,padding=6)
    toolbar.pack(fill='x')
    view=ScrolledText(win,bg='#111d2a',fg='#e2f0fa',font='TkFixedFont',wrap='word',padx=14,pady=14)
    view.pack(fill='both',expand=True)
    queue=Queue()
    buttons=[]
    database=tk.StringVar(value=getattr(app,'api_index',''))

    def show(value):
        view.configure(state='normal')
        view.delete('1.0','end')
        view.insert('end',value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,indent=2))
        view.configure(state='disabled')

    def complete():
        try:
            result,callback=queue.get_nowait()
        except Empty:
            win.after(150,complete)
            return
        for button in buttons:
            button.state(['!disabled'])
        if isinstance(result,Exception):
            show(str(result))
        else:
            app.safe(lambda:callback(result))

    def submit(fn,callback=show):
        for b in buttons:
            b.state(['disabled'])
        show(tr('Working…','Pracuji…'))
        def worker():
            try:
                queue.put((fn(),callback))
            except Exception as exc:
                queue.put((exc,None))
        Thread(target=worker,daemon=True).start()
        win.after(150,complete)

    def full():
        db=database.get()
        return lambda:suite.full(project,cfg[1],cfg[2]!='C++',cfg[2]=='Clang + AST',db,**cfg[4])

    def check():
        def display(result):
            show(suite.summary(result,cz)+'\n\n'+suite.uc.render(result))
        submit(full(),display)

    def instructions():
        dest=filedialog.asksaveasfilename(parent=win,title=tr('Name a NEW folder','Název NOVÉ složky'),initialfile='AI-handoff')
        if dest:
            collect=full()
            baseline=app.report if getattr(app,'root',None)==root and app.report and not app.cfg[3] else None
            submit(lambda:suite.export_ai(root,dest,collect(),baseline))

    def resolve():
        log=filedialog.askopenfilename(parent=win,filetypes=[('Log','*.log *.txt'),('All','*')])
        if log:
            submit(lambda:suite.resolve(log_summary.read(Path(log))))

    def choose_db():
        db=filedialog.askopenfilename(parent=win,filetypes=[('SQLite','*.sqlite *.db')])
        if db:
            database.set(db)
            app.api_index=db
            show(db)

    def create_db():
        engine=filedialog.askdirectory(parent=win,title=tr('Select UE installation','Instalace UE'))
        if engine:
            path=filedialog.asksaveasfilename(parent=win,defaultextension='.sqlite')
            if path:
                def done(result):
                    app.api_index=path
                    database.set(path)
                    show(result)
                submit(lambda:ue_api.create(engine,path),done)

    def lookup():
        if not database.get():
            choose_db()
        db=database.get()
        if db:
            name=simpledialog.askstring('UE API','Class / Class::Method',parent=win)
            if name:
                submit(lambda:ue_api.lookup(db,name))

    def recover():
        key=simpledialog.askstring('Snapshot',tr('Snapshot ID or green','ID zálohy nebo green'),parent=win)
        if not key:
            return
        name=simpledialog.askstring('Snapshot',tr('Relative file, blank for all','Relativní cesta, prázdné pro vše'),parent=win)
        if name is None:
            return
        def confirm(rows):
            show([x[0] for x in rows])
            if rows and messagebox.askyesno('Snapshot',tr('Restore listed files?','Obnovit vypsané soubory?')+f' ({len(rows)})',parent=win):
                submit(lambda:recovery.restore(root,rows))
        submit(lambda:recovery.plan(root,key,name or None),confirm)

    def clean():
        def choose(items):
            show(items)
            if items:
                text='\n'.join(f'{name}   {size} B' for name,size in items.items())
                rel=simpledialog.askstring('Project Doctor',text+'\n'+tr('Close editor and enter one directory to quarantine, or cancel.',
                    'Zavři editor a zadej jednu složku pro přesun do karantény, nebo zruš.'),parent=win)
                if rel in items and messagebox.askyesno('Project Doctor',tr('Move ','Přesunout ')+rel+'?',parent=win):
                    submit(lambda:str(recovery.quarantine(root,[rel])))
        submit(lambda:recovery.cleanup_preview(root),choose)

    def checkpoint():
        if messagebox.askyesno('Git',tr('Save a local Git checkpoint?','Uložit lokální Git checkpoint?'),parent=win):
            submit(lambda:recovery.git_checkpoint(root))

    for i,(label,fn) in enumerate([
        (tr('Full check','Plná kontrola'),check),('Project Doctor',lambda:submit(lambda:suite.doctor(root))),
        (tr('Analyze log','Rozbor logu'),resolve),('AI handoff',instructions),
        (tr('Index UE','Indexovat UE'),create_db),(tr('Select API','Vybrat API'),choose_db),
        (tr('API lookup','Hledat API'),lookup),(tr('Snapshot','Záloha'),lambda:submit(lambda:recovery.snapshot(root))),
        (tr('Timeline','Historie záloh'),lambda:submit(lambda:recovery.timeline(root))),
        (tr('Restore','Obnovit'),recover),('Git checkpoint',checkpoint),(tr('Clean up','Úklid'),clean)]):
        button=ttk.Button(toolbar,text=label,command=lambda call=fn:app.safe(call))
        button.grid(row=i//4,column=i%4,sticky='ew',padx=2,pady=2)
        buttons.append(button)
        toolbar.columnconfigure(i%4,weight=1)
    if run:
        check()
    else:
        show(str(root))
    return win
