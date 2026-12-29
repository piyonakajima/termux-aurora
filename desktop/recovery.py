#!/usr/bin/python3
"""Aurora's X11 recovery desktop. No GTK, Xfconf or session bus on startup."""
import calendar
from datetime import datetime
from functools import lru_cache
import os
import subprocess
import tkinter as tk
from tkinter import messagebox

from model import APPS, BASE, BY_ICON, CONFIG, dock_metrics, results, wallpaper

FONT = "Noto Sans CJK JP"
DPI = int(os.getenv("AURORA_DPI", "110"))
XTERM = ("xterm", "-class", "XTerm", "-fa", "DejaVu Sans Mono", "-fs", "12",
         "-bg", "#191b2e", "-fg", "#ecefff", "-ib", "12", "-geometry", "76x21")


def render(data, w, h):
    # Load only the SVG decoder, after Tk has mapped a usable desktop.
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(w, h)
    loader.write(data)
    loader.close()
    png = loader.get_pixbuf().save_to_bufferv("png", ["compression"], ["1"])[1]
    return tk.PhotoImage(data=png, format="png")


@lru_cache(maxsize=36)
def tile(name, size, day=0):
    data = (BASE / "icons" / f"{name}.svg").read_bytes()
    if day:
        data = data.replace(b">29<", f">{day}<".encode())
    return render(data, size, size)


class Desktop:
    def __init__(self):
        self.root = tk.Tk(className="Aurora")
        self.children = []
        self.picker = None
        self.date = None
        self.dimensions = None
        self.night = (CONFIG / "night").exists()
        self.compact = (CONFIG / "compact").exists()
        self.back = self.panel("desktop", "#3546a7")
        self.bar = self.panel("bar", "#303970")
        self.dock = self.panel("dock", "#a8b4df")
        self.bar.bind("<Button-1>", self.bar_click)
        self.dock.bind("<Button-1>", self.dock_click)
        self.root.bind_all("<Control-Alt-t>", lambda e: self.launch(BY_ICON["terminal"]))
        self.root.bind_all("<Control-Alt-space>", lambda e: self.search())
        self.root.after(1, self.tick)
        self.root.mainloop()

    def panel(self, name, color):
        window = self.root if name == "desktop" else tk.Toplevel(self.root)
        window.title("Aurora " + name)
        window.wm_attributes("-type", "desktop" if name == "desktop" else "dock")
        window.protocol("WM_DELETE_WINDOW", self.logout)
        canvas = tk.Canvas(window, bg=color, highlightthickness=0, borderwidth=0)
        canvas.pack(fill="both", expand=True)
        return canvas

    def tick(self):
        self.children = [p for p in self.children if p.poll() is None]
        now = datetime.now()
        dims = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        if self.dimensions != dims or self.date != now.date():
            self.dimensions, self.date = dims, now.date()
            self.layout()
        prefix = f"{now.month}月{now.day}日({'月火水木金土日'[now.weekday()]}) " if self.w >= 505 else ""
        self.bar.itemconfigure("clock", text=prefix + now.strftime("%H:%M"))
        self.root.after(1500, self.tick)

    def layout(self):
        self.w, self.h = self.dimensions
        self.size, self.cell, dw, dh = dock_metrics(self.w, self.h, DPI, self.compact)
        dx, dy = (self.w - dw) // 2, self.h - dh - 12
        self.regions = [(self.back, 0, 0, self.w, self.h),
                        (self.bar, 0, 0, self.w, 34), (self.dock, dx, dy, dw, dh)]
        for canvas, x, y, width, height in self.regions:
            canvas.delete("all")
            canvas.master.geometry(f"{width}x{height}+{x}+{y}")
        self.bar.create_text(48, 17, anchor="w", text="Aurora", fill="white", font=(FONT, -15, "bold"))
        self.bar.create_text(self.w - 14, 17, anchor="e", tags="clock", fill="white", font=(FONT, -14))
        self.find_x = self.w - (198 if self.w >= 505 else 104)
        self.icons = [(self.bar, 23, 17, "home", 22, "△"),
                      (self.bar, self.find_x, 17, "find", 18, "検索"),
                      (self.bar, self.find_x + 39, 17, "control", 19, "設定")]
        for index, app in enumerate(APPS):
            x = 10 + index * self.cell + self.cell // 2
            if app.icon == "trash":
                self.dock.create_line(x - self.cell // 2 + 6, 13, x - self.cell // 2 + 6, dh - 13, fill="#52629f")
                x += 12
            self.icons.append((self.dock, x, dh // 2, app.icon, self.size, app.name[:2]))
        for canvas, x, y, name, size, text in self.icons:
            canvas.create_text(x, y, text=text, tags=name, font=(FONT, -13), fill="white")
        self.root.update_idletasks()
        print("[4/4] セーフモードの画面を作成しました。Termux:X11 を開いてください。", flush=True)
        self.root.after(80, self.paint)

    def paint(self):
        _, x, y, w, h = self.regions[-1]
        try:
            # Composite glass against the wallpaper, even without a compositor.
            coast = wallpaper(self.night).decode().replace('width="1920" height="1280"', 'width="100%" height="100%"')
            source = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}">
              {coast}
              <rect width="100%" height="34" fill="#101335" opacity=".21"/>
              <rect x="{x+1}" y="{y+1}" width="{w-2}" height="{h-2}" rx="21"
                    fill="#eaf2ff" fill-opacity=".36" stroke="white" stroke-opacity=".55"/>
            </svg>"""
            self.wall = render(source.encode(), self.w, self.h)
            for canvas, left, top, _, _ in self.regions:
                canvas.delete("wall")
                canvas.create_image(-left, -top, anchor="nw", image=self.wall, tags="wall")
                canvas.tag_lower("wall")
            for canvas, px, py, name, size, _ in self.icons:
                photo = tile(name, size, self.date.day if name == "calendar" else 0)
                canvas.delete(name)
                canvas.create_image(px, py, image=photo, tags=name)
        except Exception as exc:
            print(f"画像を読み込めませんでした。簡易表示で続けます。{exc}", flush=True)

    def bar_click(self, event):
        if abs(event.x - self.find_x) <= 19:
            return self.search()
        if event.x > self.find_x + 58:
            return self.launch(BY_ICON["calendar"])
        if hasattr(self, "menu"):
            self.menu.destroy()
        menu = self.menu = tk.Menu(self.bar, tearoff=False, font=(FONT, -15))
        menu.add_command(label="アプリを検索", command=self.search)
        menu.add_command(label="ターミナル", command=lambda: self.launch(BY_ICON["terminal"]))
        menu.add_command(label="昼の壁紙" if self.night else "夜の壁紙", command=self.toggle)
        menu.add_separator()
        menu.add_command(label="ログアウト…", command=self.logout)
        try:
            menu.tk_popup(event.x_root, 34)
        finally:
            menu.grab_release()

    def toggle(self):
        self.night = not self.night
        self.paint()

    def dock_click(self, event):
        for canvas, x, _, key, _, _ in self.icons:
            if canvas == self.dock and abs(event.x - x) <= self.cell // 2:
                return self.launch(BY_ICON[key])

    def launch(self, app):
        if app.icon == "search":
            return self.search()
        if app.icon == "calendar":
            now = datetime.now()
            return messagebox.showinfo("カレンダー", calendar.month(now.year, now.month), parent=self.bar.master)
        argv = XTERM if app.icon == "terminal" else ("dbus-run-session", "--", *app.command)
        try:
            self.children.append(subprocess.Popen(argv, stdin=subprocess.DEVNULL))
        except OSError as exc:
            messagebox.showerror("起動できませんでした", str(exc), parent=self.bar.master)

    def search(self):
        if self.picker and self.picker.winfo_exists():
            self.picker.lift()
            return
        win = self.picker = tk.Toplevel(self.root, bg="#f7f7fc")
        win.title("Aurora Search")
        width = min(480, self.w - 32)
        win.geometry(f"{width}x{min(340, self.h-140)}+{(self.w-width)//2}+{max(40, (self.h-340)//3)}")
        entry = tk.Entry(win, font=(FONT, -21), relief="flat")
        entry.pack(fill="x", padx=12, pady=12, ipady=5)
        rows = tk.Listbox(win, font=(FONT, -17), bd=0, highlightthickness=0,
                          activestyle="none", selectbackground="#1576ec", bg="#f7f7fc")
        rows.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        entries = [(a.name, " ".join((a.name, a.keywords, a.icon, *a.command)).casefold(), a)
                   for a in APPS if a.icon != "search"]

        def refresh(_=None):
            rows.delete(0, "end")
            rows.items = results(entries, entry.get())
            for name, _, _ in rows.items:
                rows.insert("end", "  " + name)
            rows.selection_set(0)

        def choose(_):
            if rows.curselection():
                app = rows.items[rows.curselection()[0]][2]
                win.destroy()
                self.launch(app)
        entry.bind("<KeyRelease>", refresh)
        rows.bind("<ButtonRelease-1>", choose)
        win.bind("<Return>", choose)
        win.bind("<Escape>", lambda _: win.destroy())
        refresh()
        entry.focus_force()

    def logout(self):
        if messagebox.askokcancel("ログアウト", "作業を保存しましたか？ Linux のアプリを終了します。", parent=self.bar.master):
            self.root.destroy()


if __name__ == "__main__":
    Desktop()
