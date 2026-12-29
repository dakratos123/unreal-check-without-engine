"""Desktop review station. Run python desktop.py [game directory]."""
from pathlib import Path
import json
import os
from queue import Queue, Empty
import shutil
import subprocess
import sys
from threading import Thread
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import desktop_tools
import desktop_suite
import desktop_games
import portable_updates
try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
except ImportError:
    TkinterDnD=None
import unreal_check as uc
import ue_review as w


def snapshot(root):
    return {f:f.stat().st_mtime_ns for f in uc.walk(root)
            if f.suffix in uc.SOURCES+('.cs','.uproject','.uplugin') and f.is_file()}


def history(root,settings,report):
    folder=w.state_dir(root)
    folder.mkdir(parents=True,exist_ok=True)
    file=folder/'history.json'
    old=json.loads(file.read_text(encoding='utf8')) if file.exists() else []
    recent=[x for x in old if x['settings']==settings]
    saved=[dict(time=time.strftime('%Y-%m-%d %H:%M:%S'),settings=settings,report=report)]+old[:9]
    file.write_text(json.dumps(saved),encoding='utf8')
    return saved,recent[0]['report'] if recent else None


def editor(name,file,line):
    exe,args={'VS Code':('code',['--goto',f'{file}:{line}']),
              'Rider':('rider',['--line',str(line),str(file)]),
              'Visual Studio':('devenv',['/Edit',str(file),'/Command',f'Edit.Goto {line}'])}[name]
    binary=shutil.which(exe)
    if not binary:
        raise ValueError(f'{exe} missing from PATH')
    if binary.lower().endswith(('.cmd','.bat')):
        if any(c in str(file) for c in '%!&|<>^"'):
            raise ValueError('Unsafe path for batch launcher')
    subprocess.Popen([binary,*args])


class Window:
    def __init__(self,win):
        self.win=win
        win.protocol('WM_DELETE_WINDOW',self.close)
        win.title('Unreal Check   /   UE5 C++')
        win.geometry('1120x735')
        win.minsize(890,570)
        self.queue=Queue()
        self.report=None
        self.busy=False
        self.entries=[]
        self.labels=[]
        self.cs=tk.BooleanVar()
        self.watch=tk.BooleanVar()
        self.git=tk.BooleanVar()
        self.path=tk.StringVar(value=sys.argv[1] if len(sys.argv)>1 else '')
        self.version=tk.StringVar(value='auto')
        self.mode=tk.StringVar(value='C++')
        self.ide=tk.StringVar(value='VS Code')
        self.filter=tk.StringVar(value='All')
        self.status=tk.StringVar(value='UE5   /   C++')
        self.options=dict(workers=0,max_mb=0,cache=True,packs=[],ignore=[])
        self.track=None
        self.data={}
        self.fresh=[]
        self.saved=[]
        self.last=0
        self.watching=False
        style=ttk.Style(win)
        style.theme_use('clam')
        bg='#101923'
        ink='#e1ecf5'
        field='#1a2a3a'
        green='#85e6cd'
        win.configure(bg=bg)
        style.configure('.',background=bg,foreground=ink,fieldbackground=field,bordercolor='#344558',padding=4)
        style.configure('TButton',background=field,padding=(9,7))
        style.configure('Run.TButton',background=green,foreground=bg)
        style.configure('Treeview',background=field,rowheight=26)
        style.map('Treeview',background=[('selected','#345674')])
        style.map('TButton',background=[('active','#416281')],foreground=[('active','white')])
        style.map('TCombobox',fieldbackground=[('readonly',field)],foreground=[('readonly',ink)])
        style.map('TCheckbutton',background=[('active',field)])
        top=ttk.Frame(win,padding=14)
        top.pack(fill='both',expand=True)

        def bar():
            frame=ttk.Frame(top)
            frame.pack(fill='x')
            return frame

        def add(widget,en,cz):
            self.labels.append((widget,en,cz))
            widget.pack(side='left',padx=2)
            return widget

        def btn(en,cz,fn,primary=False):
            return add(ttk.Button(row,command=lambda:self.safe(fn),style='Run.TButton' if primary else 'TButton'),en,cz)

        def combo(var,values,width,editable=False):
            box=ttk.Combobox(row,textvariable=var,values=values,width=width,state='normal' if editable else 'readonly')
            box.pack(side='left',padx=4)
            return box

        row=bar()
        ttk.Label(row,text='UNREAL  /  CHECK',font=('TkDefaultFont',16,'bold'),foreground=green).pack(side='left')
        btn('Settings','Nastavení',lambda:desktop_tools.preferences(self))
        btn('Game tools','Vývoj hry',lambda:desktop_games.GameWindow(self))
        ttk.Checkbutton(row,text='Čeština',variable=self.cs,command=self.translate).pack(side='right')
        ttk.Label(row,textvariable=self.status,foreground=green).pack(side='right',padx=10)
        row=bar()
        recent=Path.home()/'.unreal-check'/'recent.json'
        try:
            paths=json.loads(recent.read_text(encoding='utf8'))
        except (OSError,ValueError):
            paths=[]
        self.recent=recent
        self.entry=entry=ttk.Combobox(row,textvariable=self.path,values=paths)
        entry.pack(side='left',fill='x',expand=True)
        entry.bind('<Return>',lambda e:self.safe(self.start))
        if hasattr(entry,'drop_target_register') and hasattr(win,'TkdndVersion'):
            entry.drop_target_register(DND_FILES)
            def drop(event):
                paths=win.tk.splitlist(event.data)
                if len(paths)==1:
                    self.path.set(paths[0])
            entry.dnd_bind('<<Drop>>',drop)
        btn('Project','Projekt',lambda:self.choose(False))
        btn('Folder','Složka',lambda:self.choose(True))
        self.run=btn('Scan','Spustit',self.start,True)
        btn('Full check','Plná kontrola',lambda:desktop_suite.panel(self,True))
        row=bar()
        ttk.Label(row,text='UE').pack(side='left')
        combo(self.version,['auto']+['5.'+str(i) for i in range(10)],6,True)
        combo(self.mode,['C++','Clang','Clang + AST'],12)
        add(ttk.Checkbutton(row,variable=self.git),'Git changes','Změny Git')
        add(ttk.Checkbutton(row,variable=self.watch),'Scan on save','Po uložení')
        add(ttk.Label(row),'Show','Zobrazit')
        self.scope=combo(self.filter,['All','Errors','Warnings','New'],10)
        self.scope.bind('<<ComboboxSelected>>',lambda e:self.populate())
        btn('History','Historie',self.show_history)
        btn('Export','Export',self.save)
        row=bar()
        add(ttk.Label(row),'Find in results','Hledat ve výsledcích')
        self.query=tk.StringVar()
        search=ttk.Entry(row,textvariable=self.query)
        search.pack(side='left',fill='x',expand=True,padx=6)
        self.count=tk.StringVar()
        ttk.Label(row,textvariable=self.count,foreground=green).pack(side='right')
        btn('Clear','Vymazat',lambda:self.query.set(''))
        win.bind('<Control-f>',lambda e:search.focus_set())
        search.bind('<Escape>',lambda e:self.query.set(''))
        self.query.trace_add('write',lambda *_:self.populate())
        panes=ttk.Panedwindow(top,orient='horizontal')
        panes.pack(fill='both',expand=True,pady=8)
        left=ttk.Frame(panes)
        panes.add(left,weight=4)
        self.tree=ttk.Treeview(left,show='tree',selectmode='browse')
        self.tree.column('#0',width=360,minwidth=200)
        scroll=ttk.Scrollbar(left,command=self.tree.yview)
        scroll.pack(side='right',fill='y')
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(fill='both',expand=True)
        self.tree.tag_configure('error',foreground='#ff958d')
        self.tree.tag_configure('warning',foreground='#ffd18b')
        self.tree.bind('<<TreeviewSelect>>',lambda e:self.safe(self.detail))
        self.tree.bind('<Double-1>',lambda e:self.safe(self.launch) if self.selected() else None)
        self.text=ScrolledText(panes,bg='#0c131d',fg=ink,font='TkFixedFont',width=52,
                               wrap='word',relief='flat',padx=12,pady=12,state='disabled')
        self.text.tag_configure('line',background='#294967',foreground='white')
        panes.add(self.text,weight=6)
        row=bar()
        combo(self.ide,['VS Code','Rider','Visual Studio'],13)
        btn('Open','Otevřít',self.launch)
        btn('Copy for AI','Kopírovat pro AI',self.copy)
        btn('Fix','Opravit',lambda:self.fix(False))
        btn('Fix All Safe Issues','Opravit bezpečné',lambda:self.fix(True))
        btn('Undo','Vrátit',self.undo)
        btn('Tools','Nástroje',lambda:desktop_tools.panel(self))
        add(ttk.Label(bar(),foreground='#9fb4ca'),'Use Clang only on trusted projects. Copy for AI stays on your clipboard.',
            'Clang používej jen u důvěryhodných projektů. Text pro AI zůstane ve schránce.')
        self.update_flag=Path.home()/'.unreal-check'/'updates-enabled'
        self.updates=tk.BooleanVar(value=self.update_flag.is_file())
        self.update_result=Queue()
        update_box=ttk.Checkbutton(top,variable=self.updates,command=lambda:self.safe(self.toggle_updates))
        self.labels.append((update_box,'Download source updates from GitHub on startup','Stahovat aktualizace zdrojů z GitHubu při spuštění'))
        update_box.pack(anchor='w')
        self.translate()
        if self.updates.get() and '--self-test' not in sys.argv:
            self.toggle_updates()
        win.after(150,self.poll)

    def close(self):
        for window in getattr(self,'game_windows',[]):
            if window.busy:
                window.win.lift()
                window.close()
                return
        self.win.destroy()

    def toggle_updates(self):
        if not self.updates.get():
            self.update_flag.unlink(missing_ok=True)
            return
        self.update_flag.parent.mkdir(parents=True,exist_ok=True)
        self.update_flag.touch()
        def work():
            try:
                self.update_result.put(portable_updates.stage(self.update_flag.parent/'updates'))
            except Exception as exc:
                self.update_result.put(exc)
        def done():
            try:
                result=self.update_result.get_nowait()
            except Empty:
                self.win.after(250,done)
                return
            if self.updates.get():
                self.show(self.tr('Source update (extract separately)','Aktualizace zdrojů (rozbal samostatně)')+'\n'+str(result))
        Thread(target=work,daemon=True).start()
        self.win.after(250,done)

    def tr(self,en,cz):
        return cz if self.cs.get() else en

    def translate(self):
        for widget,en,cz in self.labels:
            widget.configure(text=self.tr(en,cz))
        i=max(0,self.scope.current())
        self.scope.configure(values=self.tr(['All','Errors','Warnings','New'],['Vše','Chyby','Varování','Nové']))
        self.scope.current(i)
        if self.report:
            self.summary()
            self.detail()
        else:
            self.show(self.tr('Select a folder or .uproject, then Scan.','Vyber složku nebo .uproject a klikni na Spustit.'))

    def safe(self,fn):
        try:
            fn()
        except Exception as exc:
            messagebox.showerror('Unreal Check',str(exc),parent=self.win)

    def choose(self,folder):
        selected=filedialog.askdirectory() if folder else filedialog.askopenfilename(filetypes=[('UE','*.uproject *.uplugin')])
        if selected:
            self.path.set(selected)

    def settings(self):
        return [self.path.get().strip().strip('"'),self.version.get(),self.mode.get(),self.git.get(),self.options.copy()]

    def start(self):
        if self.busy:
            return
        cfg=self.settings()
        if not cfg[0]:
            return self.choose(False)
        self.busy=True
        self.run.state(['disabled'])
        self.status.set(self.tr('Checking…','Kontroluji…'))
        self.track=None
        self.report=None
        self.populate()
        self.show(cfg[0])
        def work():
            try:
                root=w.root_of(cfg[0])
                stamps=snapshot(root)
                result=uc.scan(cfg[0],cfg[2]!='C++',cfg[1],cfg[2]=='Clang + AST',**cfg[4])
                if cfg[3]:
                    paths=w.changed(root,'HEAD')
                    result=w.subset(result,[r for r in result['findings'] if w.location(r)[0] in paths])
                saved,previous=history(root,cfg[1:],result)
                self.queue.put(('result',(cfg,root,stamps,result,saved,previous)))
            except Exception as exc:
                self.queue.put(('error',exc))
        Thread(target=work,daemon=True).start()

    def poll(self):
        try:
            kind,value=self.queue.get_nowait()
            if kind=='watch':
                self.watching=False
                if value is self.track and self.watch.get() and self.settings()==self.cfg:
                    self.start()
            else:
                self.busy=False
                self.run.state(['!disabled'])
                if kind=='error':
                    self.status.set(self.tr('Incomplete','Nedokončeno'))
                    self.show(str(value))
                else:
                    self.cfg,self.root,self.track,self.report,self.saved,previous=value
                    self.fresh,self.resolved=w.compare(self.report,previous) if previous else ([],0)
                    paths=[self.cfg[0]]+[p for p in self.entry['values'] if p!=self.cfg[0]][:7]
                    self.entry.configure(values=paths)
                    self.recent.write_text(json.dumps(paths),encoding='utf8')
                    self.summary()
                    self.populate()
        except Empty:
            pass
        finally:
            self.win.after(150,self.poll)
        if (self.watch.get() and not self.watching and self.track is not None and
                self.settings()==self.cfg and time.monotonic()-self.last>2):
            self.last=time.monotonic()
            self.watching=True
            def watch(root,old):
                try:
                    different=snapshot(root)!=old
                except OSError:
                    different=True
                self.queue.put(('watch',old if different else None))
            Thread(target=watch,args=(self.root,self.track),daemon=True).start()

    def summary(self):
        r=self.report
        template=self.tr('UE {version}   /   {files} files   /   {errors} errors   /   {warnings} warnings',
                         'UE {version}   /   {files} souborů   /   {errors} chyb   /   {warnings} varování')
        self.status.set(template.format(**r)+f'    +{len(self.fresh)}  −{self.resolved}')

    def show(self,text,line=None):
        self.text.configure(state='normal')
        self.text.delete('1.0','end')
        self.text.insert('end',text)
        if line:
            self.text.tag_add('line',f'{line}.0',f'{line}.end')
        self.text.configure(state='disabled')

    def populate(self):
        self.tree.delete(*self.tree.get_children())
        self.data={}
        self.count.set('')
        if not self.report:
            return
        folders={}
        self.rows=[]
        scope=self.scope.current()
        term=self.query.get().strip().casefold()
        for row in self.fresh if scope==3 else self.report['findings']:
            if scope in (1,2) and row['level']!=('error' if scope==1 else 'warning'):
                continue
            if term and term not in (row['location']+' '+row['message']).casefold():
                continue
            self.rows.append(row)
            path,n=w.location(row)
            parent=''
            for part in path.split('/'):
                if (parent,part) not in folders:
                    folders[parent,part]=self.tree.insert(parent,'end',text=part,open=True)
                parent=folders[parent,part]
            item=self.tree.insert(parent,'end',text=f"{n}   {row['message']}",tags=(row['level'],))
            self.data[item]=row
        self.count.set(f"{len(self.rows)} / {len(self.report['findings'])}")
        if self.data:
            self.tree.selection_set(next(iter(self.data)))
        else:
            self.show(self.tr('No findings in this view.','V tomto výběru nejsou žádné nálezy.'))

    def selected(self):
        return self.data.get(next(iter(self.tree.selection()),None))

    def detail(self):
        row=self.selected()
        if not row:
            return
        name,n=w.location(row)
        lines=w.source(self.root,name).read_text(encoding='utf-8-sig',errors='replace').splitlines()
        start=max(0,n-7)
        text=row['location']+'\n\n'+row['message']+'\n\n'
        number=text.count('\n')+n-start
        text+='\n'.join(f'{i+1:5}   {lines[i][:500]}' for i in range(start,min(n+6,len(lines))))
        if w.propose(self.root,row):
            text+=self.tr('\n\nFix available. Check the diff before applying.','\n\nOprava je dostupná. Před potvrzením zkontroluj rozdíly.')
        self.show(text,number)

    def ready(self):
        if not self.report or self.settings()!=self.cfg:
            raise ValueError(self.tr('Run Scan first.','Nejdřív spusť kontrolu.'))

    def launch(self):
        self.ready()
        if self.selected():
            name,line=w.location(self.selected())
            editor(self.ide.get(),w.source(self.root,name),line)

    def copy(self):
        self.ready()
        self.win.clipboard_clear()
        self.win.clipboard_append(w.prompt(self.root,self.report,self.rows))
        self.status.set(self.tr('Visible findings copied','Zobrazené nálezy zkopírovány'))

    def fix(self,all_visible):
        self.ready()
        plans=[p for r in (self.rows if all_visible else [self.selected()]) if r and (p:=w.propose(self.root,r))]
        if not plans:
            raise ValueError(self.tr('No eligible edits.','Žádná bezpečná oprava.'))
        dialog=tk.Toplevel(self.win)
        dialog.title(self.tr('Review changes','Kontrola změn'))
        diff=ScrolledText(dialog,width=88,height=24)
        diff.pack(fill='both',expand=True)
        diff.insert('end',w.preview(plans))
        diff.configure(state='disabled')
        def confirm():
            self.ready()
            w.apply(self.root,plans)
            dialog.destroy()
            self.start()
        ttk.Button(dialog,text=self.tr('Back up and apply','Zálohovat a opravit'),command=lambda:self.safe(confirm)).pack()
        dialog.grab_set()

    def undo(self):
        self.ready()
        if messagebox.askyesno('Unreal Check',self.tr('Restore the last batch?','Vrátit poslední sadu oprav?')):
            w.undo(self.root)
            self.start()

    def show_history(self):
        self.ready()
        lines=[]
        for entry in self.saved:
            r=entry['report']
            new,gone=w.compare(self.report,r)
            lines.append(f"{entry['time']}  UE {r['version']}  {entry['settings'][1]}  +{len(new)} −{gone}")
        self.show(self.tr('Current vs saved scans','Aktuální oproti uloženým kontrolám')+'\n\n'+'\n'.join(lines))

    def save(self):
        self.ready()
        file=filedialog.asksaveasfilename(defaultextension='.html',filetypes=[(s.upper(),'*.'+s) for s in ('html','json','txt','sarif')])
        if file:
            Path(file).write_text(uc.render(self.report,Path(file).suffix[1:].lower()),encoding='utf8')


def main():
    if TkinterDnD:
        win=TkinterDnD.Tk()
    else:
        win=tk.Tk()
    if sys.argv[1:2]==['--self-test']:
        win.withdraw()
        app=Window(win)
        games=desktop_games.GameWindow(app)
        games.show({'fpsTimeline':[60,30,60]})
        win.update_idletasks()
        if not games.chart.find_all():
            raise SystemExit(1)
        games.close()
        r=uc.scan(sys.argv[2])
        win.destroy()
        if r['findings'] or not (uc.HERE/'ue_mock.h').is_file():
            raise SystemExit(1)
        return
    Window(win)
    win.mainloop()


if __name__=='__main__':
    main()
