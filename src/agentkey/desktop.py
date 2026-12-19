"""A local Tk editor. A confirmed test is the only operation that contacts a provider."""
import ctypes
from copy import copy
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import Problem
from .client import CHECK_TEXT, request
from .library import Library, group
from .settings import Target, SERVICES

PAPER = "#ffffff"
INK = "#182744"
SUB = "#51647c"
BLUE = "#2255c0"
BG = "#eef3fa"


def check(saved, project, service, name, results):
    try:
        target, token = saved.unlock(project, service, name)
        request(target, token, CHECK_TEXT, 64)
        results.put((True, target.model))
    except Problem as issue:
        results.put((False, str(issue)))
    except Exception:
        results.put((False, "Test failed."))


class Editor:
    def __init__(self, root, chinese=False):
        self.root = root
        self.words = lambda en, cn: cn if chinese else en
        tr = self.words
        self.busy = False
        self.generation = 0
        root.title("AgentKey Local")
        root.configure(bg=BG)
        root.report_callback_exception = self.failure
        root.option_add("*Font", "{Microsoft YaHei UI} 10" if chinese else "{Segoe UI} 10")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("Microsoft YaHei UI" if chinese else "Segoe UI", 10),
                        background=PAPER, foreground=INK, bordercolor="#ced9eb",
                        lightcolor="#ced9eb", darkcolor="#ced9eb")
        style.configure("TButton", padding=(10, 6), background=BG, width=-4)
        style.configure("Primary.TButton", background=BLUE, foreground=PAPER, padding=(18, 7))
        style.map("Primary.TButton", background=[("active", "#184396")])
        for name in ("TEntry", "TCombobox"):
            style.configure(name, padding=6, fieldbackground=PAPER)
            style.map(name, fieldbackground=[("readonly", PAPER)], bordercolor=[("focus", BLUE)])
        style.map("TCheckbutton", background=[("active", PAPER)])
        outer = tk.Frame(root, bg=BG, padx=20, pady=14)
        outer.pack(fill="both", expand=True)
        bar = tk.Frame(outer, bg=BG)
        bar.pack(fill="x")
        tk.Label(bar, text="AgentKey Local", bg=BG, fg=INK, font=("Segoe UI", 17, "bold")).pack(side="left")
        tk.Label(bar, text=tr("WINDOWS    /    Current user", "WINDOWS    /    当前用户加密"),
                 bg=BG, fg=SUB).pack(side="right")
        top = tk.Frame(outer, bg=PAPER, padx=12, pady=12)
        top.pack(fill="x", pady=(12, 1))
        ttk.Label(top, text=tr("Project", "项目")).pack(side="left", padx=(0, 8))
        self.folders = ttk.Combobox(top, width=40, state="readonly")
        self.folders.pack(side="left", fill="x", expand=True)
        self.folders.bind("<<ComboboxSelected>>", self.switch)
        self.register = ttk.Button(top, text=tr("+ Folder", "＋ 授权目录"), command=self.approve)
        self.register.pack(side="left", padx=6)
        self.forget = ttk.Button(top, text=tr("Forget", "移除项目"), command=self.revoke)
        self.forget.pack(side="left")
        ttk.Button(top, text=tr("Reload", "刷新"), command=self.reload).pack(side="left", padx=(6, 0))
        middle = tk.Frame(outer, bg="#dbe3ef")
        middle.pack(fill="both", expand=True)
        side = tk.Frame(middle, bg=PAPER, padx=14, pady=15)
        side.pack(side="left", fill="y")
        ttk.Label(side, text=tr("Service", "服务")).pack(anchor="w")
        self.provider = ttk.Combobox(side, state="readonly", width=21,
                                     values=[v.title for v in SERVICES.values()])
        self.provider.current(0)
        self.provider.pack(fill="x", pady=(4, 16))
        self.provider.bind("<<ComboboxSelected>>", self.switch)
        ttk.Label(side, text=tr("Aliases    •    ★ Default", "密钥别名    •    ★ 默认")).pack(anchor="w")
        self.names = tk.Listbox(side, bd=0, height=8, width=21, activestyle="none", fg=INK,
                                highlightthickness=0, selectbackground="#dfeaff", selectforeground=BLUE,
                                exportselection=False)
        self.names.pack(fill="both", expand=True, pady=8)
        self.names.bind("<<ListboxSelect>>", self.pick)
        self.add = ttk.Button(side, text=tr("+ New alias", "＋ 添加密钥"), command=self.switch)
        self.add.pack(fill="x")
        body = tk.Frame(middle, bg=PAPER, padx=18, pady=14)
        body.pack(side="right", expand=True, fill="both", padx=(1, 0))
        body.columnconfigure((0, 1), weight=1)
        self.title = ttk.Label(body, font=("Microsoft YaHei UI", 13, "bold"))
        self.title.grid(row=0, column=0, columnspan=2, sticky="w")
        self.fields = {k: tk.StringVar(root) for k in ("alias", "protocol", "base", "model", "ca", "key")}
        self.inputs = {}
        for name, caption, row, col, span in (
                ("alias", tr("Alias", "别名"), 1, 0, 1), ("protocol", tr("Protocol", "协议"), 1, 1, 1),
                ("base", tr("Base URL", "请求基址"), 3, 0, 2),
                ("model", tr("Model", "模型"), 5, 0, 2),
                ("ca", tr("CA file  ·  optional PEM", "CA 文件  ·  可选 PEM"), 7, 0, 2),
                ("key", tr("API key  ·  leave empty to keep", "API 密钥  ·  编辑时留空保留原值"), 9, 0, 2)):
            padding = (0, 8 if name == "alias" else 0)
            ttk.Label(body, text=caption).grid(row=row, column=col, columnspan=span, sticky="w", pady=(9, 3))
            line = tk.Frame(body, bg=PAPER)
            line.grid(row=row + 1, column=col, columnspan=span, sticky="ew", padx=padding)
            if name == "protocol":
                field = ttk.Combobox(line, state="readonly", width=18, textvariable=self.fields[name])
            else:
                field = ttk.Entry(line, width=24 if span == 1 else 43, textvariable=self.fields[name])
            field.pack(side="left", fill="x", expand=True)
            self.inputs[name] = field
            if name == "ca":
                field.configure(state="readonly", width=26)
                ttk.Button(line, text=tr("Browse", "选择"), command=self.browse).pack(side="left", padx=4)
                ttk.Button(line, text=tr("Clear", "清空"), command=lambda: self.fields["ca"].set("")).pack(side="left")
            elif name == "key":
                field.configure(show="●", exportselection=False)
                for action in ("<<Copy>>", "<<Cut>>"):
                    field.bind(action, lambda _: "break")
        self.primary = tk.BooleanVar(root)
        self.star = ttk.Checkbutton(body, variable=self.primary,
                                    text=tr("Default for this project and service", "设为此项目和服务的默认密钥"))
        self.star.grid(row=11, column=0, columnspan=2, sticky="w", pady=(10, 12))
        buttons = tk.Frame(body, bg=PAPER)
        buttons.grid(row=12, column=0, columnspan=2, sticky="sew")
        body.rowconfigure(12, weight=1)
        self.delete = ttk.Button(buttons, text=tr("Delete", "删除"), command=self.remove)
        self.delete.pack(side="left")
        self.test = ttk.Button(buttons, text=tr("Test request", "测试请求"), command=self.test_saved)
        self.test.pack(side="left", padx=6)
        self.save = ttk.Button(buttons, text=tr("Save", "保存"), style="Primary.TButton", command=self.commit)
        self.save.pack(side="right")
        ttk.Button(buttons, text=tr("Cancel", "取消"), command=self.switch).pack(side="right", padx=6)
        self.status = tk.Label(outer, bg=BG, anchor="w", fg=SUB, justify="left")
        self.status.pack(fill="x", pady=(10, 0))
        for name in ("protocol", "base", "ca"):
            self.fields[name].trace_add("write", self.clear_pending)
        root.bind("<Escape>", self.switch)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.reload()
        root.update_idletasks()
        root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())

    @property
    def service(self):
        return list(SERVICES)[self.provider.current()]

    @property
    def project(self):
        return self.codes[self.folders.current()] if self.codes else None

    def notice(self, text, bad=False):
        self.status.configure(text=text, fg="#a32432" if bad else SUB)

    def failure(self, kind, err, trace):
        self.fields["key"].set("")
        self.notice(str(err) if isinstance(err, Problem) else self.words(
            "Operation failed. Reload the library.", "操作失败，请刷新密钥库。"), True)

    def confirm(self, title, detail):
        return messagebox.askokcancel(title, detail, default="cancel", icon="warning", parent=self.root)

    def clear_pending(self, *_):
        if self.fields["key"].get():
            self.fields["key"].set("")
            self.notice(self.words("Destination changed. Enter the key again.", "目标已更改，请重新粘贴密钥。"), True)

    def browse(self):
        file = filedialog.askopenfilename(parent=self.root, filetypes=[("Public CA", "*.crt *.pem *.cer")])
        if file:
            self.fields["ca"].set(file)

    def reload(self, selected=None):
        self.shelf = Library()
        self.codes = list(self.shelf.projects)
        roots = [Path(self.shelf.projects[c]["root"]) for c in self.codes]
        self.folders.configure(values=[f"{path.name}   ·   {path}" for path in roots])
        if self.codes:
            self.folders.current(self.codes.index(selected) if selected in self.codes else 0)
            self.folders.xview_moveto(0)
        else:
            self.folders.set("")
        self.switch()

    def approve(self):
        folder = filedialog.askdirectory(parent=self.root, mustexist=True)
        if folder and self.confirm(self.words("Approve this project?", "授权此项目？"),
                                   str(Path(folder).resolve()) + "\n\n" + self.words(
                                       "Includes subfolders and verified Git worktrees.",
                                       "包含子目录及经核对的 Git 工作树。")):
            self.reload(self.shelf.approve(folder))

    def revoke(self):
        code = self.project
        if code and self.confirm(self.words("Forget project and all its keys?", "移除项目及全部本机密钥？"),
                                 self.shelf.projects[code]["root"]):
            self.shelf.forget(code)
            self.reload()

    def pick(self, _):
        selection = self.names.curselection()
        if selection:
            self.switch(chosen=self.aliases[selection[0]])

    def switch(self, event=None, *, chosen=None):
        self.generation += 1
        self.editing = chosen
        self.fields["key"].set("")
        tr = self.words
        code, service = self.project, self.service
        section = group(self.shelf.projects[code] if code else {"profiles": {}}, service)
        self.aliases = sorted(section["items"])
        self.names.delete(0, "end")
        for i, name in enumerate(self.aliases):
            self.names.insert("end", ("★  " if name == section["default"] else "    ") + name)
            if name == chosen:
                self.names.selection_set(i)
                self.names.see(i)
        spec = SERVICES[service]
        self.inputs["protocol"].configure(values=spec.protocols)
        self.title.configure(text=tr("Edit credential", "编辑密钥") if chosen else tr("New credential", "新增密钥"))
        target = self.shelf.select(code, service, chosen)[1] if chosen else Target(
            service, spec.protocols[0], spec.origin, spec.model)
        for key in ("model", "protocol", "base", "ca"):
            self.fields[key].set(getattr(target, key))
        self.fields["alias"].set(chosen or ("main" if not self.aliases else ""))
        fixed = not self.aliases or bool(chosen and chosen == section["default"])
        self.primary.set(fixed)
        self.star.state(["disabled" if fixed else "!disabled"])
        for control in (self.save, self.forget, self.add):
            control.state(["!disabled" if code else "disabled"])
        self.delete.state(["!disabled" if chosen else "disabled"])
        self.test.state(["!disabled" if chosen and not self.busy else "disabled"])
        self.before = self.values()
        self.notice(tr("Saving stays local. Tests require confirmation.", "只在本机保存，确认测试才发送请求。")
                    if code else tr("Choose + Folder to approve a project first.", "请先点击「授权目录」添加本机项目。"))

    def values(self):
        return (self.project, self.service, *(v.get() for v in self.fields.values()), self.primary.get())

    def commit(self):
        fields = {k: v.get() for k, v in self.fields.items()}
        target = Target.make(self.service, fields["protocol"], fields["base"], fields["model"], fields["ca"])
        if fields["key"].strip():
            if fields["key"].strip().lower() in target.endpoint.lower():
                raise Problem("Put credentials in the key field only.")
            if not self.confirm(self.words("Trust this destination?", "信任此请求目标？"),
                                f"{target.endpoint}\n{target.ca}\n\n" + self.words(
                                    "Only save now. No request will be sent.", "现在仅保存，不发送请求。")):
                return
        self.shelf.save(self.project, target, fields["alias"], fields["key"],
                        editing=self.editing, primary=self.primary.get())
        self.switch(chosen=fields["alias"].strip())
        self.notice(self.words("Saved locally.", "已保存到本机。"))

    def remove(self):
        if self.editing and self.confirm(self.words("Delete local key?", "删除本机密钥？"), self.editing):
            self.shelf.delete(self.project, self.service, self.editing)
            self.switch()

    def test_saved(self):
        if self.busy or not self.editing:
            return
        if self.values() != self.before:
            self.notice(self.words("Save or discard edits first.", "请先保存修改或重新选择密钥。"), True)
            return
        generation = self.generation
        name, target = self.shelf.select(self.project, self.service, self.editing)
        text = (f"{self.folders.get()}\n{target.service}  /  {name}\n\nPOST {target.endpoint}\n"
                f"{target.model}\n{target.ca}\n\n{CHECK_TEXT}\n" + self.words(
                    "One request, up to 64 output tokens. Charges may apply.",
                    "一次请求，最多 64 个输出 token。可能产生费用。"))
        if not self.confirm(self.words("Send test request?", "发送测试请求？"), text):
            return
        if self.generation != generation or self.values() != self.before:
            return
        channel = SimpleQueue()
        # Commits replace the catalog. Freeze the confirmed snapshot before the worker can run.
        Thread(target=check, args=(copy(self.shelf), self.project, self.service, name, channel), daemon=True).start()
        self.busy = True
        self.test.state(["disabled"])
        self.notice(self.words("Testing saved selection…", "正在测试已保存的密钥…"))

        def finish():
            try:
                success, result = channel.get_nowait()
            except Empty:
                self.root.after(60, finish)
                return
            self.busy = False
            if self.editing:
                self.test.state(["!disabled"])
            if generation == self.generation:
                self.notice(self.words("Test passed · ", "测试通过 · ") + result if success else result, not success)

        self.root.after(60, finish)

    def close(self):
        self.fields["key"].set("")
        self.root.destroy()


def launch():
    from .windows import require_windows
    require_windows()
    ctypes.windll.user32.SetProcessDPIAware()
    window = tk.Tk()
    try:
        chinese = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 1023 == 4
        Editor(window, chinese)
    except Exception:
        messagebox.showerror("AgentKey Local", "Cannot open the current user's library.", parent=window)
        window.destroy()
        return 2
    window.mainloop()
    return 0
