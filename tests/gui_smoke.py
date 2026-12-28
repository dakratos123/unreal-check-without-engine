"""Exercise a real window on Linux CI."""
from pathlib import Path
import sys
import tkinter as tk
from unittest.mock import patch
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import desktop

def check(window):
    window.update()
    assert window.winfo_width() >= 600
    window.destroy()

with patch.object(tk.Tk,'mainloop',check):
    desktop.main()
