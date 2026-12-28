"""Desktop access to game diagnostics, including projects with no C++ module."""
import json
from pathlib import Path
from queue import Queue,Empty
import subprocess
from threading import Thread
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from tkinter.scrolledtext import ScrolledText

import development as dev
import game_lab as lab
import ue_review as review


class GameWindow:
    def __init__(self,app):
        self.app=app
        tr=self.tr=app.tr
        w=self.win=tk.Toplevel(app.win)
        w.title('Unreal Check  /  '+tr('Game tools','Vývoj hry'))
        w.geometry('1060x700')
        w.minsize(790,500)
        w.configure(bg='#101923')
        if not hasattr(app,'game_windows'):
            app.game_windows=[]
        app.game_windows.append(self)
        self.jobs=Queue()
        self.buttons=[]
        self.rows={}
        self.last=''
        self.busy=False
        header=ttk.Frame(w,padding=10)
        header.pack(fill='x')
        self.path=tk.StringVar(value=app.settings()[0])
        self.button(header,tr('Project','Projekt'),self.choose).pack(side='left')
        ttk.Entry(header,textvariable=self.path).pack(side='left',fill='x',expand=True,padx=6)
        self.button(header,tr('Scan folders','Najít projekty'),self.discover).pack(side='left')
        self.button(header,tr('Favorite','Oblíbené'),self.favorite).pack(side='left')
        self.button(header,tr('Launch UE','Spustit UE'),self.launch).pack(side='left')
        body=ttk.Panedwindow(w,orient='horizontal')
        body.pack(fill='both',expand=True,padx=10,pady=4)
        left=ttk.Frame(body)
        right=ttk.Frame(body)
        body.add(left,weight=1)
        body.add(right,weight=4)
        self.tree=ttk.Treeview(left,show='tree',height=6,selectmode='browse')
        self.tree.column('#0',width=210)
        self.tree.pack(fill='both',expand=True,pady=5)
        self.tree.bind('<<TreeviewSelect>>',self.select)
        actions=[
            (tr('Project overview','Přehled projektu'),self.overview),
            ('GitHub',self.github),
            ('AI Code Guardian',self.guardian),
            (tr('Blueprint clipboard','Blueprint ze schránky'),self.blueprint),
            (tr('Frame profiler','Výkon ze záznamu'),self.profile),
            (tr('Asset report','Kontrola assetů'),self.assets),
            ('Packaging Doctor',self.packaging),
            (tr('Generate tests','Vytvořit testy'),self.generate),
            (tr('Run UE tests','Spustit testy UE'),self.automation),
            ('Multiplayer Test Lab',self.multiplayer),
            (tr('Compare logs','Porovnat logy'),self.logs)]
        for label,fn in actions:
            self.button(left,label,fn).pack(fill='x',pady=1)
        self.status=tk.StringVar(value=tr('Select a tool','Vyber nástroj'))
        ttk.Label(right,textvariable=self.status,foreground='#85e6cd').pack(anchor='w')
        self.chart=tk.Canvas(right,bg='#132434',height=155,highlightthickness=0)
        self.output=ScrolledText(right,wrap='word',font='TkFixedFont',width=50,bg='#0c131d',fg='#e2f0fa',padx=14,pady=14)
        self.output.pack(fill='both',expand=True)
        self.button(right,tr('Save report','Uložit výstup'),self.save).pack(anchor='e',pady=5)
        self.show(tr('Select a trusted project, or use Blueprint clipboard and Frame profiler with independent exports. Scan folders only searches the folder you choose.',
                     'Vyber důvěryhodný projekt. Blueprint ze schránky a Výkon ze záznamu fungují i samostatně. Najít projekty prohledá pouze vybranou složku.'))
        w.protocol('WM_DELETE_WINDOW',self.close)

    def close(self):
        if not self.busy:
            self.app.game_windows.remove(self)
            self.win.destroy()
        else:
            self.status.set(self.tr('Wait for the current operation to finish','Počkej na dokončení operace'))

    def button(self,parent,text,fn):
        button=ttk.Button(parent,text=text,command=lambda:self.app.safe(fn))
        self.buttons.append(button)
        return button

    def show(self,value):
        text=value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,indent=2)
        self.last=text
        self.output.configure(state='normal')
        self.output.delete('1.0','end')
        self.output.insert('end',text[:120000])
        self.output.configure(state='disabled')
        self.chart.pack_forget()
        if isinstance(value,dict) and value.get('fpsTimeline'):
            self.chart.pack(before=self.output,fill='x')
            self.chart.update_idletasks()
            self.chart.delete('all')
            samples=value['fpsTimeline']
            peak=max(max(samples),1)
            width=max(self.chart.winfo_width()-68,100)
            for i,v in enumerate(samples):
                x=52+(i+.5)*width/len(samples)
                self.chart.create_line(x,126,x,126-100*v/peak,fill='#85e6cd',width=max(1,width/len(samples)-2))
            self.chart.create_text(4,17,anchor='w',fill='white',text=f'{peak:.0f}')
            self.chart.create_text(4,124,anchor='w',fill='white',text='FPS')
            self.chart.create_text(52,142,anchor='w',fill='white',text=self.tr('Start','Začátek'))
            self.chart.create_text(width+52,142,anchor='e',fill='white',text=self.tr('End','Konec'))

    def run(self,fn,callback=None):
        if self.busy:
            return
        self.busy=True
        for b in self.buttons:
            b.state(['disabled'])
        self.status.set(self.tr('Working…','Pracuji…'))
        def worker():
            try:
                self.jobs.put(fn())
            except Exception as exc:
                self.jobs.put(exc)
        def poll():
            try:
                result=self.jobs.get_nowait()
            except Empty:
                self.win.after(150,poll)
                return
            self.busy=False
            for b in self.buttons:
                b.state(['!disabled'])
            self.status.set(self.tr('Finished','Hotovo') if not isinstance(result,Exception) else self.tr('Incomplete','Nedokončeno'))
            self.app.safe(lambda:self.show(str(result)) if isinstance(result,Exception) else (callback or self.show)(result))
        Thread(target=worker,daemon=True).start()
        self.win.after(150,poll)

    def choose(self):
        name=filedialog.askopenfilename(parent=self.win,filetypes=[('UE','*.uproject')])
        if name:
            self.path.set(name)
            self.app.path.set(name)
            self.overview()

    def game(self):
        if not self.path.get().strip():
            raise ValueError(self.tr('Choose a project first','Nejdřív vyber projekt'))
        return lab.descriptor(self.path.get())

    def overview(self):
        game=self.game()
        self.run(lambda:lab.overview(game))

    def discover(self):
        folder=filedialog.askdirectory(parent=self.win)
        if folder:
            def display(items):
                self.rows.clear()
                self.tree.delete(*self.tree.get_children())
                for item in items:
                    label=('★ ' if item.get('favorite') else '')+Path(item['project']).stem+'   '+str(item.get('version','?'))
                    self.rows[self.tree.insert('','end',text=label)]=item
                self.show(items)
            self.run(lambda:lab.discover(folder),display)

    def select(self,event):
        item=self.rows.get(next(iter(self.tree.selection()),None))
        if item and not self.busy:
            self.path.set(item['project'])
            self.app.path.set(item['project'])
            self.show(item)

    def favorite(self):
        game=self.game()
        favorite=str(game) in lab.favorites(game)
        for key,item in self.rows.items():
            if item['project']==str(game):
                item['favorite']=favorite
                self.tree.item(key,text=('★ ' if favorite else '')+game.stem+'   '+str(item.get('version','?')))
        self.overview()

    def engine(self):
        return filedialog.askdirectory(parent=self.win,title=self.tr('Choose a trusted UE installation','Vyber důvěryhodnou instalaci UE'))

    def confirm(self,cmd):
        return messagebox.askyesno('Unreal Check',self.tr('Launch trusted engine and project?','Spustit důvěryhodný engine a projekt?')+'\n'+str(cmd),parent=self.win)

    def launch(self):
        game=self.game()
        engine=self.engine()
        if engine:
            cmd=[lab.editor(engine),str(game)]
            if self.confirm(cmd):
                subprocess.Popen(cmd,cwd=game.parent)

    def github(self):
        repo=simpledialog.askstring('GitHub',self.tr('Public owner/repository to query on GitHub',
            'Veřejný repozitář pro dotaz na GitHub ve tvaru autor/projekt'),parent=self.win)
        if repo:
            self.run(lambda:lab.github_status(repo.strip()))

    def guardian(self):
        current=self.game().parent
        old=filedialog.askdirectory(parent=self.win,title=self.tr('Baseline game directory','Složka původní verze hry'))
        if old:
            self.run(lambda:dev.guardian(current,old))

    def blueprint(self):
        text=self.win.clipboard_get()
        self.run(lambda:dev.blueprint(text))

    def profile(self):
        csv=filedialog.askopenfilename(parent=self.win,filetypes=[('CSV','*.csv')])
        if csv:
            base=filedialog.askopenfilename(parent=self.win,title=self.tr('Optional baseline, cancel to skip','Původní měření, zrušením přeskočíš'),filetypes=[('CSV','*.csv')])
            self.run(lambda:dev.profile(csv,base or None))

    def assets(self):
        src=filedialog.askopenfilename(parent=self.win,filetypes=[('Unreal Check','*.json')])
        if src:
            self.run(lambda:dev.assets(src))

    def packaging(self):
        game=self.game()
        folder=filedialog.askdirectory(parent=self.win,title=self.tr('Packaged folder, cancel to skip','Složka hotové hry, zrušením přeskočíš'))
        log=filedialog.askopenfilename(parent=self.win,title=self.tr('Packaging log, cancel to skip','Log sestavení, zrušením přeskočíš'),filetypes=[('Logs','*.log *.txt')])
        self.run(lambda:dev.packaging(game,folder,log))

    def generate(self):
        game=self.game()
        dest=filedialog.asksaveasfilename(parent=self.win,title=self.tr('New folder for test drafts','Nová složka pro návrhy testů'),initialfile='TestDrafts')
        if dest:
            self.run(lambda:lab.generate(game,dest))

    def automation(self):
        game=self.game()
        engine=self.engine()
        if engine:
            cmd=lab.automation_commands(game,engine)
            self.show(cmd)
            if self.confirm(cmd):
                self.run(lambda:lab.automation(cmd,game))

    def multiplayer(self):
        game=self.game()
        engine=self.engine()
        if not engine:
            return
        ask=lambda name,value:simpledialog.askstring('Multiplayer',name,initialvalue=value,parent=self.win)
        level=ask('Map','/Game/Maps/Level')
        if not level:
            return
        params=ask(self.tr('Clients, lag ms, loss %, duration s, startup s, port','Klienti, zpoždění ms, ztráty %, délka s, start s, port'),'2, 0, 0, 60, 12, 7777')
        if not params:
            return
        clients,lag,loss,duration,startup,port=map(int,params.split(','))
        cmds=lab.commands(game,engine,level,clients,lag,loss,port)
        reconnect=messagebox.askyesno('Multiplayer',self.tr('Restart client 1 halfway through?','Restartovat klienta 1 v polovině?'),parent=self.win)
        self.show(cmds)
        if self.confirm(str(cmds['server'])+'\n'+str(cmds['client1'])+f' × {clients}'):
            self.run(lambda:lab.run_session(game,cmds,duration,reconnect,startup))

    def logs(self):
        paths=filedialog.askopenfilenames(parent=self.win,filetypes=[('Logs','*.log *.txt')])
        if paths:
            self.run(lambda:lab.compare_logs({str(i)+' '+Path(p).name:p for i,p in enumerate(paths)}))

    def save(self):
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension='.txt')
        if path:
            Path(path).write_text(self.last,encoding='utf8')
