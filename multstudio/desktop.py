"""A two-language desktop front end. Only the Tk thread touches widgets."""
import json
import locale
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .project import album, project, MODES, EFFECTS, SOUND
from .render import render


class Editor:
    def __init__(self, root):
        self.root = root
        root.title("MultStudio   /   1.0")
        root.minsize(720, 495)
        self.ru = (locale.getlocale()[0] or "").lower().startswith(("ru", "russian"))
        self.labels, self.folder, self.rows = [], None, []
        self.music = None
        self.busy = False
        root.protocol("WM_DELETE_WINDOW", self.close)
        pane = ttk.Frame(root, padding=22)
        pane.pack(fill="both", expand=True)
        top = ttk.Frame(pane)
        top.pack(fill="x")
        ttk.Label(top, text="MultStudio", font=("Segoe UI", 21, "bold"),
                  foreground="#12695e").pack(side="left")
        ttk.Button(top, text="EN  /  RU", command=self.language).pack(side="right")
        self.msg = tk.StringVar()
        bar = ttk.Frame(pane)
        bar.pack(fill="x", pady=12)
        self.button(bar, "1   Media folder|1   Папка с кадрами", self.load)
        self.button(bar, "Soundtrack|Фоновый звук", self.track)
        self.track_name = ttk.Label(bar, text="—")
        self.track_name.pack(side="left", padx=6)
        ttk.Button(bar, text="×", width=3, command=self.clear).pack(side="left")
        self.table = ttk.Treeview(pane, columns=("file", "caption"), show="headings",
                                  height=8, selectmode="browse")
        self.table.column("file", width=310)
        self.table.column("caption", width=300)
        self.table.pack(fill="both", expand=True)
        self.table.bind("<Double-1>", lambda event: self.caption())
        tools = ttk.Frame(pane)
        tools.pack(fill="x", pady=7)
        for label, fn in [("↑", lambda: self.move(-1)), ("↓", lambda: self.move(1)),
                          ("Caption|Подпись", self.caption),
                          ("Exclude|Исключить", self.exclude)]:
            self.button(tools, label, fn)
        self.clean = tk.BooleanVar(value=True)
        self.label(ttk.Checkbutton(tools, variable=self.clean),
                   "Also export clean|Также без текста").pack(side="right")
        opts = ttk.Frame(pane)
        opts.pack(fill="x", pady=6)
        self.options = {}
        for key, label, values in [
            ("mode", "Layout|Формат", MODES),
            ("size", "Short side|Размер", [1080, 720, 540, 360]),
            ("fit", "Fit|Кадр", ("contain", "cover")),
            ("transition", "Transition|Переход", EFFECTS),
            ("device", "Encoder|Кодер", ("cpu", "auto"))]:
            block = ttk.Frame(opts)
            block.pack(side="left", fill="x", expand=True, padx=2)
            self.label(ttk.Label(block), label).pack(anchor="w")
            menu = ttk.Combobox(block, values=values, state="readonly", width=12)
            menu.current(0)
            menu.pack(fill="x")
            self.options[key] = menu
        actions = ttk.Frame(pane)
        actions.pack(fill="x", pady=12)
        self.button(actions, "Save JSON|Сохранить JSON", self.save)
        self.button(actions, "2   Export MP4|2   Собрать MP4", self.export)
        self.progress = ttk.Progressbar(actions, mode="indeterminate")
        self.progress.pack(side="right", fill="x", expand=True, padx=8)
        ttk.Label(pane, textvariable=self.msg, wraplength=680).pack(anchor="w")
        self.language(False)

    def tr(self, pair):
        return pair.split("|")[-1 if self.ru else 0]

    def label(self, obj, texts):
        self.labels.append((obj, texts))
        return obj

    def button(self, row, texts, command):
        self.label(ttk.Button(row, command=command), texts).pack(side="left", padx=3)

    def language(self, toggle=True):
        if toggle:
            self.ru = not self.ru
        for item, texts in self.labels:
            item.config(text=self.tr(texts))
        self.table.heading("file", text=self.tr("Scene|Сцена"))
        self.table.heading("caption", text=self.tr("Caption|Подпись"))
        if not self.folder:
            self.msg.set(self.tr("Choose a folder with 1–24 videos or photos.|Выберите папку с 1–24 видео или фото."))

    def error(self, exc):
        messagebox.showerror("MultStudio", str(exc), parent=self.root)

    def refresh(self, pos=0):
        self.table.delete(*self.table.get_children())
        for i, row in enumerate(self.rows):
            self.table.insert("", "end", iid=str(i), values=(row["file"], row.get("caption", "")))
        if self.rows:
            sel = str(min(pos, len(self.rows)-1))
            self.table.selection_set(sel)
            self.table.see(sel)

    def load(self):
        folder = filedialog.askdirectory()
        if folder:
            try:
                rows = album(folder)["scenes"]
                if not rows:
                    raise ValueError(self.tr("No media|Нет фото или видео"))
                self.rows, self.folder = rows, Path(folder).resolve()
                self.clear()
                self.refresh()
                self.msg.set(f"{len(rows)}   /   {folder}")
            except OSError as exc:
                self.error(exc)
            except ValueError as exc:
                self.error(exc)

    def clear(self):
        self.music = None
        self.track_name.config(text="—")

    def track(self):
        if not self.folder:
            return
        path = filedialog.askopenfilename(initialdir=self.folder,
                                          filetypes=[("Audio", " ".join("*"+s for s in sorted(SOUND)))])
        if path:
            try:
                self.music = Path(path).resolve().relative_to(self.folder).as_posix()
                self.track_name.config(text=Path(path).name[:28])
            except ValueError:
                self.error(self.tr("Keep audio in the media folder|Поместите звук в папку с кадрами"))

    def move(self, delta):
        if self.table.selection():
            i = int(self.table.selection()[0])
            j = i + delta
            if 0 <= j < len(self.rows):
                self.rows[i], self.rows[j] = self.rows[j], self.rows[i]
                self.refresh(j)

    def caption(self):
        if self.table.selection():
            i = int(self.table.selection()[0])
            row = self.rows[i]
            value = simpledialog.askstring("MultStudio", row["file"], initialvalue=row.get("caption", ""))
            if value is not None:
                row["caption"] = value
                self.refresh(i)

    def exclude(self):
        if self.table.selection():
            i = int(self.table.selection()[0])
            self.rows.pop(i)
            self.refresh(i)

    def document(self):
        doc = {key: opt.get() for key, opt in self.options.items() if key != "device"}
        doc["size"] = int(doc["size"])
        return dict(doc, version=1, scenes=[row.copy() for row in self.rows], music=self.music)

    def save(self):
        if self.folder and self.rows:
            path = filedialog.asksaveasfilename(initialdir=self.folder, initialfile="project.json",
                                                defaultextension=".json", filetypes=[("JSON", "*.json")])
            if path:
                try:
                    if Path(path).resolve().parent != self.folder:
                        raise ValueError(self.tr("Save beside media|Сохраните рядом с исходниками"))
                    with open(path, "x", encoding="utf-8") as file:
                        json.dump(self.document(), file, ensure_ascii=False, indent=2)
                    self.msg.set(path)
                except (ValueError, OSError) as exc:
                    self.error(exc)

    def export(self):
        if self.busy or not self.rows:
            return
        dest = filedialog.askdirectory(title=self.tr("Choose an empty output folder|Выберите пустую папку результата"))
        if not dest:
            return
        folder, doc = self.folder, self.document()
        device, clean = self.options["device"].get(), self.clean.get()
        self.busy = True
        self.progress.start()
        self.msg.set(self.tr("Reading media…|Читаю исходники…"))

        def worker():
            try:
                outputs = render(project(folder, doc), dest, device, clean,
                                 lambda s: self.root.after(0, self.msg.set, s))
                self.root.after(0, self.done, outputs, None)
            except Exception as exc:
                self.root.after(0, self.done, [], str(exc))

        threading.Thread(target=worker).start()

    def done(self, outputs, error):
        self.busy = False
        self.progress.stop()
        if error is not None:
            self.msg.set(self.tr("Export failed|Ошибка сборки"))
            self.error(error)
        else:
            self.msg.set(self.tr("Saved|Сохранено") + f"  ·  {len(outputs)}  ·  {outputs[0].parent}")

    def close(self):
        if not self.busy:
            self.root.destroy()
        else:
            self.msg.set(self.tr("Export still in progress|Идёт экспорт"))


def launch():
    root = tk.Tk()
    Editor(root)
    root.mainloop()
