import tkinter as tk
from tkinter import ttk, messagebox
import getpass, runpy, sys
from pathlib import Path


def ask(*args, **kwargs):
    w = tk.Tk()
    w.title("PayDesk Pro")
    w.resizable(False, False)
    f = ttk.Frame(w, padding=24)
    f.pack()
    ttk.Label(f, text="Enter the analyst code from Connect").pack(anchor="w")
    e = ttk.Entry(f, width=38, show="*", font=("Segoe UI", 12))
    e.pack(pady=12)
    result = []

    def paste():
        try:
            s = w.clipboard_get().strip()
        except tk.TclError:
            s = ""
        if not s:
            return messagebox.showwarning("Paste", "Copy the analyst code first.")
        e.delete(0, "end")
        e.insert(0, s)

    def start(*_):
        s = e.get().strip()
        if len(s) != 22 or " " in s:
            return messagebox.showwarning(
                "Check code", "Copy just the 22 characters after analyst."
            )
        result.append(s)
        w.destroy()

    ttk.Button(f, text="Paste code", command=paste).pack(side="left")
    ttk.Button(f, text="Start test", command=start).pack(side="right")
    w.bind("<Return>", start)
    w.after(100, e.focus_force)
    w.mainloop()
    if not result:
        raise SystemExit("Cancelled")
    print("Signing in...", flush=True)
    return result.pop()


if __name__ == "__main__":
    getpass.getpass = ask
    runpy.run_path(
        str(Path(__file__).with_name(sys.argv[1] + ".py")), run_name="__main__"
    )
