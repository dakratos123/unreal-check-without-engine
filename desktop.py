"""Optional Tk interface. Run with python desktop.py [project]."""
from pathlib import Path
from queue import Queue, Empty
from threading import Thread
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from unreal_check import scan, render


def worker(queue, path, types):
    try:
        queue.put(scan(path, types))
    except Exception as exc:
        queue.put(exc)


def main():
    window = tk.Tk()
    window.title('Unreal Check  |  UE5 C++')
    window.geometry('940x560')
    window.minsize(630, 400)
    frame = ttk.Frame(window, padding=18)
    frame.pack(fill='both', expand=True)
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(3, weight=1)
    path = tk.StringVar(value=sys.argv[1] if len(sys.argv)>1 else '')
    types = tk.BooleanVar()
    status = tk.StringVar(value='Choose a C++ project or plugin, then select Scan.')
    queue = Queue()
    report = None

    def choose(folder=False):
        selected = filedialog.askdirectory() if folder else filedialog.askopenfilename(
            filetypes=[('Unreal project or plugin', '*.uproject *.uplugin')])
        if selected:
            path.set(selected)

    def save():
        filename = filedialog.asksaveasfilename(defaultextension='.html',
            filetypes=[('HTML','*.html'),('JSON','*.json'),('Text','*.txt')])
        if filename:
            fmt = {'.html':'html','.json':'json'}.get(Path(filename).suffix.lower(), 'text')
            try:
                Path(filename).write_text(render(report,fmt),encoding='utf-8')
            except OSError as exc:
                messagebox.showerror('Cannot save report', str(exc))

    def show(text):
        output.configure(state='normal')
        output.delete('1.0','end')
        output.insert('end',text)
        output.configure(state='disabled')

    def poll():
        nonlocal report
        try:
            result = queue.get_nowait()
        except Empty:
            window.after(100,poll)
            return
        for widget in controls:
            widget.configure(state='normal')
        if isinstance(result,Exception):
            status.set('Check incomplete')
            show(str(result))
        else:
            report = result
            status.set('{errors} errors    {warnings} warnings    {files} files'.format(**result))
            show(render(result))
            export.configure(state='normal')

    def start():
        selected = path.get().strip().strip('"')
        if not selected:
            choose()
            return
        for widget in controls+[export]:
            widget.configure(state='disabled')
        status.set('Scanning…')
        show(selected)
        Thread(target=worker, args=(queue,selected,types.get()),daemon=True).start()
        window.after(100,poll)

    ttk.Label(frame,text='Unreal Check',font=('TkDefaultFont',18,'bold')).grid(row=0,column=0,sticky='w',pady=(0,12))
    entry = ttk.Entry(frame,textvariable=path)
    entry.grid(row=1,column=0,sticky='ew')
    file = ttk.Button(frame,text='Project file',command=choose)
    folder = ttk.Button(frame,text='Folder',command=lambda:choose(True))
    check = ttk.Checkbutton(frame,text='Experimental type check with clang++ (trusted projects only)',variable=types)
    run = ttk.Button(frame,text='Scan',command=start)
    export = ttk.Button(frame,text='Save report',command=save,state='disabled')
    controls = [entry,file,folder,check,run]
    for button,row,col in ((file,1,1),(folder,1,2),(run,2,1),(export,2,2)):
        button.grid(row=row,column=col,sticky='ew',padx=(6,0),pady=6)
    check.grid(row=2,column=0,sticky='w')
    output = ScrolledText(frame,wrap='word',font='TkFixedFont',state='disabled',padx=10,pady=10)
    output.grid(row=3,column=0,columnspan=3,sticky='nsew',pady=8)
    ttk.Label(frame,textvariable=status).grid(row=4,column=0,columnspan=3,sticky='w')
    window.mainloop()


if __name__ == '__main__':
    main()
