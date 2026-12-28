"""Non-blocking desktop tools with explicit activation of builds and source edits."""
import json
from pathlib import Path
from queue import Queue,Empty
from threading import Thread
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText
import project_tools as pt
import ue_review as review


def panel(app):
    app.ready()
    root=app.root
    project=Path(app.cfg[0]).resolve()
    report=app.report
    tr=app.tr
    win=tk.Toplevel(app.win)
    win.title('Unreal Check   /   '+root.name)
    win.geometry('860x590')
    win.configure(bg='#101923')
    row=ttk.Frame(win)
    row.pack(fill='x')
    output=ScrolledText(win,bg='#111d2a',fg='#e2f0fa',font='TkFixedFont',wrap='word',padx=14,pady=14)
    output.pack(side='bottom',fill='both',expand=True)
    q=Queue()
    buttons=[]

    def show(value):
        output.configure(state='normal')
        output.delete('1.0','end')
        output.insert('end',value if isinstance(value,str) else json.dumps(value,indent=2,ensure_ascii=False))
        output.configure(state='disabled')

    def poll():
        try:
            result,callback=q.get_nowait()
        except Empty:
            win.after(100,poll)
            return
        for button in buttons:
            button.state(['!disabled'])
        if isinstance(result,Exception):
            show(str(result))
        else:
            app.safe(lambda:callback(result))

    def submit(fn,callback=show):
        for button in buttons:
            button.state(['disabled'])
        show(tr('Working…','Pracuji…'))
        def work():
            try:
                q.put((fn(),callback))
            except Exception as exc:
                q.put((exc,None))
        Thread(target=work,daemon=True).start()
        win.after(100,poll)

    def export(kind):
        dest=filedialog.asksaveasfilename(parent=win,defaultextension='.'+kind,filetypes=[(kind,'*.'+kind)])
        if not dest:
            return
        def generate():
            if kind=='html':
                data=pt.pi.graph(pt.pi.index(root))
            elif kind=='md':
                data=pt.pi.markdown(pt.pi.index(root),pt.uc.scan(root))
            else:
                data=json.dumps(pt.asset_checks.audit(root),indent=2,ensure_ascii=False)
            with Path(dest).open('x',encoding='utf8') as stream:
                stream.write(data)
            return str(dest)+'\n\n'+(data[:8000] if kind!='html' else tr('Open this file in a browser.','Otevři soubor v prohlížeči.'))
        submit(generate)

    def source_file():
        f=filedialog.askopenfilename(parent=win,initialdir=root,filetypes=[('C++','*.h *.hpp *.cpp *.inl')])
        return Path(f).resolve().relative_to(root).as_posix() if f else None

    def pack():
        node=source_file()
        if not node:
            return
        budget=simpledialog.askinteger('AI',tr('Estimated tokens per file','Odhad tokenů na soubor'),initialvalue=4000,minvalue=256,maxvalue=1000000,parent=win)
        if not budget:
            return
        dest=filedialog.asksaveasfilename(parent=win,title=tr('New folder name','Název nové složky'),initialfile='AI-context')
        if dest:
            submit(lambda:pt.export_packs(root,node,budget,dest))

    def propose():
        node=source_file()
        if not node:
            return
        file=filedialog.askopenfilename(parent=win,title=tr('Proposed replacement','Navržený nový obsah'))
        if not file:
            return
        def preview(result):
            plans,added=result
            show(review.preview(plans)+'\n\n'+tr('New findings','Nové nálezy')+'\n'+json.dumps(added,indent=2))
            if any(x['level']=='error' for x in added):
                return
            def accept():
                if messagebox.askyesno('Unreal Check',tr('Back up and replace ','Zálohovat a nahradit ')+node+'?',parent=win):
                    review.apply(root,plans)
                    win.destroy()
                    app.start()
            action=ttk.Button(win,text=tr('Apply shown diff','Použít zobrazené změny'),command=lambda:app.safe(accept))
            action.pack(before=output)
            for btn in buttons:
                btn.state(['disabled'])
        submit(lambda:pt.pi.candidate(root,node,file),preview)

    def build():
        choices=pt.engine_tools.installations()
        path=filedialog.askdirectory(parent=win,title=tr('Select a trusted UE installation','Vyber důvěryhodnou instalaci UE'),
                                     initialdir=str(choices[0]) if choices else str(Path.home()))
        if path:
            cmd=pt.engine_tools.command(project,path)
            if messagebox.askyesno('UBT',tr('Run trusted project and engine scripts?','Spustit skripty projektu a enginu?')+'\n\n'+str(cmd),parent=win):
                submit(lambda:pt.engine_tools.build(project,path))

    def logs():
        path=review.state_dir(root)/'builds/history.jsonl'
        show(path.read_text(encoding='utf8') if path.exists() else tr('No builds yet','Zatím žádné sestavení'))

    def network():
        line=simpledialog.askstring('Network',tr('Bytes per call, calls/s, clients','Bajty na volání, volání/s, klienti'),initialvalue='64, 30, 3',parent=win)
        if line:
            size,hz,clients=line.split(',')
            show(pt.network(int(size),float(hz),int(clients),60))

    for i,(label,fn) in enumerate([
        (tr('Map','Mapa'),lambda:export('html')),(tr('Docs','Dokumentace'),lambda:export('md')),
        ('Assety' if app.cs.get() else 'Assets',lambda:export('json')),(tr('Network','Síť'),network),
        (tr('AI packs','Balíčky AI'),pack),(tr('Review file','Prověřit změnu'),propose),
        (tr('UE build','Sestavit UE'),build),(tr('Build logs','Historie UE'),logs)]):
        button=ttk.Button(row,text=label,command=lambda call=fn:app.safe(call))
        button.grid(row=i//4,column=i%4,padx=3,pady=3,sticky='ew')
        row.columnconfigure(i%4,weight=1)
        buttons.append(button)
    show(str(root)+'\n\n'+tr('Export to new files. Review file checks a proposed replacement in a temporary project. Only run builds on trusted projects.',
                              'Exportuj do nových souborů. Prověřit změnu zkontroluje nový obsah v dočasné kopii projektu. Sestavuj jen důvěryhodné projekty.'))
    return win
