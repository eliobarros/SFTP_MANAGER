import os
import sys

# When running this file directly (python gui/app.py), Python sets
# sys.path[0] to the `gui/` directory. Ensure the project root is on
# the import path so sibling modules (metrics, config, etc.) can be
# imported as top-level modules.
root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import unicodedata
from metrics import Metrics
from config import load_config, save_config
from inventory import run_inventory
from search import search_files
from download import download_files
from dashboard import summarize_search_results
from download_queue import PersistentDownloadQueue
from table_classifier import TABLE_TYPES
import threading
import os

class App:

    def __init__(self, root):
        self.root = root
        self.root.title("SFTP ESAQ Manager")

        self.style = ttk.Style(self.root)
        try:
            self.style.theme_use('clam')
        except tk.TclError:
            self.style.theme_use(self.style.theme_use())

        # ── VS Code Dark+ color palette ──────────────────────────────────────
        # Background layers
        BG_MAIN   = "#1e1e1e"   # editor background
        BG_PANEL  = "#252526"   # sidebar / panel background
        BG_WIDGET = "#2d2d2d"   # input / widget background
        # Foreground
        FG_MAIN   = "#d4d4d4"   # default text
        FG_DIM    = "#858585"   # comments / disabled
        # Accent colors (VS Code syntax tokens)
        ACCENT_GREEN   = "#4EC9B0"  # type / class names
        ACCENT_MAGENTA = "#C586C0"  # keywords / control flow
        ACCENT_CYAN    = "#9CDCFE"  # variables / parameters
        ACCENT_HOVER   = "#3a9a84"  # darker green for hover
        ACCENT_PRESSED = "#2d7a68"  # even darker for press
        SELECTION_BG   = "#094771"  # editor selection
        # ─────────────────────────────────────────────────────────────────────

        self.root.configure(bg=BG_MAIN)
        self.style.configure("TFrame", background=BG_MAIN)
        self.style.configure("TLabel", background=BG_MAIN, foreground=FG_MAIN)
        self.style.configure(
            "TButton",
            background=ACCENT_GREEN, foreground="#ffffff",
            borderwidth=0, focusthickness=3, focuscolor=ACCENT_CYAN
        )
        self.style.map(
            "TButton",
            background=[("active", ACCENT_HOVER), ("pressed", ACCENT_PRESSED), ("disabled", BG_WIDGET)],
            foreground=[("disabled", FG_DIM)]
        )
        self.style.configure("TEntry", fieldbackground=BG_WIDGET, foreground=FG_MAIN, background=BG_WIDGET)
        self.style.configure("TNotebook", background=BG_MAIN, borderwidth=0, tabmargins=[0, 0, 0, 0])
        self.style.configure(
            "TNotebook.Tab",
            background=BG_PANEL,
            foreground=FG_MAIN,
            padding=(12, 6),
            borderwidth=0,
            relief="flat",
            focuscolor=BG_PANEL
        )
        self.style.map(
            "TNotebook.Tab",
            background=[("selected", ACCENT_MAGENTA), ("active", "#a06898"), ("!selected", BG_PANEL)],
            foreground=[("selected", "#ffffff"), ("!selected", FG_MAIN)],
            relief=[("selected", "flat"), ("!selected", "flat")]
        )
        self.style.configure("Custom.Treeview", background=BG_MAIN, fieldbackground=BG_MAIN, foreground=FG_MAIN, rowheight=24, bordercolor=BG_PANEL, borderwidth=0)
        self.style.configure("Custom.Treeview.Heading", background=BG_PANEL, foreground=ACCENT_CYAN, relief="flat")
        self.style.configure("Treeview", background=BG_MAIN, fieldbackground=BG_MAIN, foreground=FG_MAIN, rowheight=24)
        self.style.configure("Treeview.Heading", background=BG_PANEL, foreground=ACCENT_CYAN)
        self.style.map("Treeview", background=[("selected", "#FFD700")], foreground=[("selected", "#1e1e1e")])
        self.style.map("Custom.Treeview", background=[("selected", "#FFD700")], foreground=[("selected", "#1e1e1e")])
        self.style.configure("Vertical.TScrollbar", background=BG_PANEL, troughcolor=BG_MAIN, arrowcolor=FG_DIM)
        self.style.configure("Horizontal.TScrollbar", background=BG_PANEL, troughcolor=BG_MAIN, arrowcolor=FG_DIM)
        self.style.configure("TSeparator", background=BG_PANEL)
        self.style.configure(
            "Search.TButton",
            background=ACCENT_GREEN, foreground="#ffffff",
            borderwidth=0, focusthickness=3, focuscolor=ACCENT_CYAN,
            font=("Segoe UI", 10, "bold")
        )
        self.style.map(
            "Search.TButton",
            background=[("active", ACCENT_HOVER), ("pressed", ACCENT_PRESSED), ("disabled", BG_WIDGET)],
            foreground=[("disabled", FG_DIM)]
        )

        # Store colors for use in widget-level config below
        self._BG_MAIN = BG_MAIN; self._BG_WIDGET = BG_WIDGET
        self._FG_MAIN = FG_MAIN; self._SELECTION = SELECTION_BG
        self._ACCENT_CYAN = ACCENT_CYAN

        self.cfg = load_config()
        self.metrics = Metrics()
        self.cancel_flag = {"cancel": False}
        self.download_pause_event = threading.Event()
        self.download_runner = None
        self.download_running = False
        self.download_queue = PersistentDownloadQueue()
        self.download_queue_rows = {}
        self.download_queue_data = {}
        self.download_item_controls = {}
        self.search_status_var = tk.StringVar(value="")

        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True)

        self.build_search_tab()
        self.build_inventory_tab()
        self.build_config_tab()
        self.build_download_queue_tab()

        self.metrics_var = tk.StringVar()
        ttk.Label(root, textvariable=self.metrics_var).pack(fill="x")

        self.update_metrics()
        self.atualizar_stats(force_recount=True)
        self.root.protocol("WM_DELETE_WINDOW", self._close_app)
        self.root.after(1000, self._resume_persistent_downloads)

    @staticmethod
    def _format_download_bytes(value):
        value = float(value or 0)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if value < 1024 or unit == "TB":
                return f"{value:.1f} {unit}"
            value /= 1024

    def _queue_key(self, remote_path, destination):
        return f"{destination}\0{remote_path}"

    def _download_bar(self, transferred, total):
        percent = (transferred / total * 100) if total else 0
        filled = int(percent / 10)
        return f"{'█' * filled}{'░' * (10 - filled)} {percent:.0f}%"

    def _refresh_download_queue_ui(self):
        records = self.download_queue.pending()
        if not hasattr(self, "queue_rows_frame"):
            return
        for child in self.queue_rows_frame.winfo_children():
            child.destroy()
        self.download_queue_rows.clear()
        self.download_queue_data.clear()
        for record in records:
            remote = record.get("remote_path", "")
            destination = record.get("destination", "")
            key = self._queue_key(remote, destination)
            self.download_queue_data[key] = {
                "remote": remote, "destination": destination,
                "status": "Aguardando", "transferred": 0, "total": 0,
                "speed": 0, "connections": 0,
            }
            self._insert_queue_row(key)
        self._update_download_overall()

    def _ensure_download_queue_rows(self, paths, destination):
        for remote in paths:
            key = self._queue_key(remote, destination)
            if key not in self.download_queue_data:
                self.download_queue_data[key] = {
                    "remote": remote, "destination": destination,
                    "status": "Aguardando", "transferred": 0, "total": 0,
                    "speed": 0, "connections": 0,
                }
                self._insert_queue_row(key)
        self._update_download_overall()

    def _insert_queue_row(self, key):
        item = self.download_queue_data[key]
        from download import DownloadItemControl
        control = self.download_item_controls.setdefault(key, DownloadItemControl())
        row = ttk.Frame(self.queue_rows_frame)
        row.pack(fill="x", pady=1)
        labels = {}
        for name, width in (("arquivo", 72), ("status", 13), ("tamanho", 12), ("progresso", 19), ("velocidade", 12), ("conexoes", 10)):
            if name == "progresso":
                label = ttk.Progressbar(row, orient="horizontal", mode="determinate", length=140, maximum=100)
            else:
                label = ttk.Label(row, width=width, anchor="w" if name == "arquivo" else "center")
            label.pack(side="left", padx=2)
            labels[name] = label
        pause = ttk.Button(row, text="\u23f8", width=3, command=lambda k=key: self.pause_download_item(k))
        pause.pack(side="left", padx=2)
        resume = ttk.Button(row, text="\u25b6", width=3, command=lambda k=key: self.resume_download_item(k), state="disabled")
        resume.pack(side="left", padx=2)
        cancel = ttk.Button(row, text="\u2716", width=3, command=lambda k=key: self.cancel_download_item(k))
        cancel.pack(side="left", padx=2)
        self.download_queue_rows[key] = {"labels": labels, "pause": pause, "resume": resume, "cancel": cancel}
        self._render_queue_row(key)

    def _download_item_progress(self, remote, local_path, status, transferred, total, speed, connections):
        key_candidates = [
            key for key, item in self.download_queue_data.items()
            if item["remote"] == remote and os.path.normcase(os.path.dirname(os.path.abspath(local_path))) ==
            os.path.normcase(os.path.abspath(item["destination"]))
        ]
        if not key_candidates:
            return
        key = key_candidates[0]
        item = self.download_queue_data[key]
        item.update(status=status, transferred=transferred, total=total, speed=speed, connections=connections)
        if status == "Cancelado":
            self.download_queue.mark_completed([remote], item["destination"])
        self._render_queue_row(key)
        self._update_download_overall()

    def _render_queue_row(self, key):
        item = self.download_queue_data[key]
        widgets = self.download_queue_rows.get(key)
        if not widgets:
            return
        labels = widgets["labels"]
        labels["arquivo"]["text"] = os.path.basename(item["remote"])
        labels["status"]["text"] = item["status"]
        labels["tamanho"]["text"] = self._format_download_bytes(item["total"])
        labels["progresso"]["value"] = (item["transferred"] / item["total"] * 100) if item["total"] else 0
        labels["velocidade"]["text"] = self._format_download_bytes(item["speed"]) + "/s"
        labels["conexoes"]["text"] = str(item["connections"])
        active = item["status"] == "Baixando"
        paused = item["status"] == "Pausado"
        done = item["status"] in ("Conferido", "Cancelado", "Falhou")
        widgets["pause"]["state"] = "normal" if active else "disabled"
        widgets["resume"]["state"] = "normal" if paused else "disabled"
        widgets["cancel"]["state"] = "disabled" if done else "normal"

    def _update_download_overall(self):
        items = list(self.download_queue_data.values())
        total = sum(item["total"] for item in items)
        transferred = sum(min(item["transferred"], item["total"]) for item in items)
        percent = transferred / total * 100 if total else 0
        if hasattr(self, "download_overall_progress"):
            self.download_overall_progress["value"] = percent
            self.download_overall_label["text"] = f"Progresso geral: {percent:.0f}% ({len(items)} arquivo(s))"
            self.download_queue_status.set(
                f"{len(items)} arquivo(s) | {sum(item['status'] == 'Conferido' for item in items)} conferido(s)"
                if items else "Nenhum download na fila"
            )

    def _update_queue_connection_stats(self, speed, connections):
        # O rodapé usa o mesmo valor instantâneo exibido nas linhas.
        line_speed = sum(item["speed"] for item in self.download_queue_data.values())
        self._update_dl_stats(line_speed, connections)
        if hasattr(self, "download_overall_label"):
            current = self.download_overall_label["text"].split(" | ")[0]
            self.download_overall_label["text"] = (
                f"{current} | Velocidade: {self._format_download_bytes(line_speed)}/s"
                f" | Conexões ativas: {connections}"
            )

    def _start_item_controls(self):
        if self.download_runner and not self.download_running:
            self.download_pause_event.clear()
            self.download_running = True
            threading.Thread(target=self.download_runner, daemon=True).start()

    def pause_download_item(self, key):
        control = self.download_item_controls.get(key)
        if control:
            control.pause_event.set()
            self._download_item_progress(
                self.download_queue_data[key]["remote"],
                os.path.join(self.download_queue_data[key]["destination"], os.path.basename(self.download_queue_data[key]["remote"])),
                "Pausado", self.download_queue_data[key]["transferred"], self.download_queue_data[key]["total"], 0, 0
            )

    def resume_download_item(self, key):
        control = self.download_item_controls.get(key)
        if control:
            control.pause_event.clear()
            self._start_item_controls()

    def cancel_download_item(self, key):
        control = self.download_item_controls.get(key)
        if control:
            control.cancel_event.set()
            if not self.download_running:
                item = self.download_queue_data[key]
                self.download_queue.mark_completed([item["remote"]], item["destination"])
                self._refresh_download_queue_ui()

    def cancel_all_downloads(self):
        for control in self.download_item_controls.values():
            control.cancel_event.set()
        self.download_pause_event.set()
        if not self.download_running:
            self._refresh_download_queue_ui()

    def build_download_queue_tab(self):
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab, text="Fila de Downloads")

        header = ttk.Frame(tab, padding=8)
        header.pack(fill="x")
        self.download_queue_status = tk.StringVar(value="Nenhum download na fila")
        ttk.Label(header, textvariable=self.download_queue_status, font=("", 10, "bold")).pack(side="left")
        ttk.Button(header, text="Atualizar", command=self._refresh_download_queue_ui).pack(side="right")

        frame = ttk.Frame(tab, padding=(8, 0, 8, 8))
        frame.pack(fill="both", expand=True)
        headings = ("Arquivo", "Status", "Tamanho", "Progresso", "Velocidade", "Conexões do arquivo", "Ações")
        header_row = ttk.Frame(frame)
        header_row.pack(fill="x")
        for title, width in zip(headings, (72, 13, 12, 19, 12, 10, 28)):
            ttk.Label(header_row, text=title, width=width, anchor="center").pack(side="left", padx=2)
        canvas = tk.Canvas(frame, bg=self._BG_MAIN, highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=canvas.yview, style="Vertical.TScrollbar")
        self.queue_rows_frame = ttk.Frame(canvas)
        self.queue_rows_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.queue_rows_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        global_controls = ttk.Frame(tab, padding=(8, 0, 8, 4))
        global_controls.pack(fill="x")
        self.dl_connections_var = tk.IntVar(value=4)
        ttk.Label(global_controls, text="Limite de conexões:").pack(side="left", padx=(0, 4))
        ttk.Spinbox(
            global_controls, from_=1, to=16, width=3,
            textvariable=self.dl_connections_var
        ).pack(side="left", padx=(0, 12))
        self.dl_segments_var = tk.IntVar(value=4)
        ttk.Label(global_controls, text="Seções por arquivo:").pack(side="left", padx=(0, 4))
        ttk.Spinbox(
            global_controls, from_=1, to=16, width=3,
            textvariable=self.dl_segments_var
        ).pack(side="left", padx=(0, 12))
        self.queue_pause_button = ttk.Button(global_controls, text="\u23f8 Todos", command=self.pause_download)
        self.queue_pause_button.pack(side="left", padx=(0, 5))
        self.queue_resume_button = ttk.Button(global_controls, text="\u25b6 Todos", command=self.resume_download, state="disabled")
        self.queue_resume_button.pack(side="left", padx=(0, 5))
        self.queue_cancel_button = ttk.Button(global_controls, text="\u2716 Todos", command=self.cancel_all_downloads)
        self.queue_cancel_button.pack(side="left", padx=(0, 12))
        self.queue_stats_label = ttk.Label(global_controls, text="Velocidade: 0 B/s | Conexões ativas: 0")
        self.queue_stats_label.pack(side="left")
        self.dl_stats_label = self.queue_stats_label

        footer = ttk.Frame(tab, padding=8)
        footer.pack(fill="x")
        self.download_overall_label = ttk.Label(footer, text="Progresso geral: 0%")
        self.download_overall_label.pack(anchor="w")
        self.download_overall_progress = ttk.Progressbar(footer, orient="horizontal", mode="determinate", maximum=100)
        self.download_overall_progress.pack(fill="x", pady=(3, 0))
        self._refresh_download_queue_ui()

    # =========================
    # CONEXÃO
    # =========================
    def build_config_tab(self):
        BG_CARD = "#2a2a2a"   # ligeiramente mais claro que o fundo principal

        tab = tk.Frame(self.tabs, bg=BG_CARD)
        self.tabs.add(tab, text="Conexão")

        # Frame externo ocupa todo o espaço e centraliza o card
        outer = tk.Frame(tab, bg=BG_CARD)
        outer.pack(fill="both", expand=True)

        # Card centralizado horizontalmente e verticalmente
        card = tk.Frame(outer, bg=BG_CARD, padx=32, pady=28,
                        highlightthickness=1,
                        highlightbackground="#3a3a3a")
        card.place(relx=0.5, rely=0.45, anchor="center")

        # Título do card
        tk.Label(
            card, text="⚙  Configuração de Conexão SFTP",
            bg=BG_CARD, fg=self._ACCENT_CYAN,
            font=("Segoe UI", 12, "bold")
        ).grid(row=0, column=0, columnspan=2, pady=(0, 18), sticky="w")

        self.cfg_vars = {}
        fields = [("Host", "host"), ("Porta", "port"), ("Usuário", "user"),
                  ("Senha", "password"), ("Caminho Base", "path")]

        for i, (label_text, key) in enumerate(fields):
            tk.Label(card, text=label_text, bg=BG_CARD, fg=self._FG_MAIN,
                     font=("Segoe UI", 9)).grid(row=i+1, column=0, sticky="w", pady=5, padx=(0, 14))
            var = tk.StringVar(value=self.cfg.get(key, ""))
            self.cfg_vars[key] = var

            show = "*" if key == "password" else ""
            tk.Entry(
                card, textvariable=var, show=show, width=42,
                bg=self._BG_WIDGET, fg=self._FG_MAIN,
                insertbackground=self._ACCENT_CYAN,
                relief="flat", bd=4, font=("Segoe UI", 9)
            ).grid(row=i+1, column=1, sticky="ew", pady=5)

        # Campo Chave Privada
        row_key = len(fields) + 1
        tk.Label(card, text="Chave Privada (Opcional)", bg=BG_CARD, fg=self._FG_MAIN,
                 font=("Segoe UI", 9)).grid(row=row_key, column=0, sticky="w", pady=5, padx=(0, 14))

        self.key_var = tk.StringVar(value=self.cfg.get("key_file", ""))
        self.cfg_vars["key_file"] = self.key_var

        key_frame = tk.Frame(card, bg=BG_CARD)
        key_frame.grid(row=row_key, column=1, sticky="ew", pady=5)

        tk.Entry(
            key_frame, textvariable=self.key_var, width=32,
            bg=self._BG_WIDGET, fg=self._FG_MAIN,
            insertbackground=self._ACCENT_CYAN,
            relief="flat", bd=4, font=("Segoe UI", 9)
        ).pack(side="left")
        ttk.Button(key_frame, text="Procurar...", command=self.procurar_chave, width=10).pack(side="left", padx=(6, 0))

        # Separador e botões de ação
        tk.Frame(card, bg="#3a3a3a", height=1).grid(
            row=row_key+1, column=0, columnspan=2, sticky="ew", pady=(18, 12))

        btn_frame = tk.Frame(card, bg=BG_CARD)
        btn_frame.grid(row=row_key+2, column=0, columnspan=2)
        ttk.Button(btn_frame, text="Testar Conexão", command=self.testar_conexao).pack(side="left", padx=8)
        ttk.Button(btn_frame, text="Salvar Conexão", command=self.salvar_conexao).pack(side="left", padx=8)

    def procurar_chave(self):
        caminho = filedialog.askopenfilename(title="Selecione o arquivo da Chave Privada", filetypes=[("Todos os arquivos", "*.*"), ("Arquivos PEM/PPK", "*.pem *.ppk")])
        if caminho:
            self.key_var.set(caminho)

    def testar_conexao(self):
        cfg_teste = {key: var.get() for key, var in self.cfg_vars.items()}
        
        def run_test():
            from sftp_client import SFTPClient
            client = SFTPClient(cfg_teste)
            try:
                client.connect()
                client.close()
                self.root.after(0, lambda: messagebox.showinfo("Sucesso", "Conexão SFTP estabelecida com sucesso!"))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror("Erro de Conexão", f"Falha ao conectar:\n{e}"))

        threading.Thread(target=run_test, daemon=True).start()

    def salvar_conexao(self):
        for key, var in self.cfg_vars.items():
            self.cfg[key] = var.get()
        save_config(self.cfg)
        messagebox.showinfo("Sucesso", "Configurações de conexão salvas!")

    # =========================
    # INVENTÁRIO
    # =========================
    def build_inventory_tab(self):
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab, text="Inventário")

        self.stats_label = ttk.Label(tab, text="Última Atualização: Carregando...", font=("", 10, "bold"), foreground="#4EC9B0")
        self.stats_label.pack(fill="x", padx=10, pady=(10, 0))

        frame = ttk.Frame(tab)
        frame.pack(fill="x", pady=5)

        ttk.Button(frame, text="Executar", command=self.start_inventory).pack(side="left", padx=5)
        ttk.Button(frame, text="Cancelar", command=self.cancel_inventory).pack(side="left", padx=5)
        
        ttk.Label(frame, text="Atualizar a partir de:").pack(side="left", padx=(10, 2))
        self.start_date_var = tk.StringVar(value=self.cfg.get("last_update", ""))
        self.start_date_entry = ttk.Entry(frame, textvariable=self.start_date_var, width=20)
        self.start_date_entry.pack(side="left", padx=5)
        
        ttk.Button(frame, text="Limpar Base", command=self.limpar_base).pack(side="right", padx=5)
        ttk.Button(frame, text="Exportar p/ CSV", command=self.exportar_excel).pack(side="right", padx=5)

        self.log_text = tk.Text(
            tab, height=20,
            bg=self._BG_WIDGET, fg=self._FG_MAIN,
            insertbackground=self._ACCENT_CYAN,
            selectbackground=self._SELECTION, selectforeground="#ffffff",
            relief="flat", borderwidth=0, font=("Consolas", 9)
        )
        self.log_text.pack(fill="both", expand=True, padx=5, pady=5)

    def log(self, msg):
        def _append():
            self.log_text.insert("end", msg + "\n")
            # Limita o log para evitar consumo excessivo de memória
            num_lines = int(self.log_text.index('end-1c').split('.')[0])
            if num_lines > 1000:
                self.log_text.delete("1.0", "2.0")
            self.log_text.see("end")
        
        self.root.after(0, _append)

    def check_inventory_done(self, thread):
        if thread.is_alive():
            self.root.after(1000, self.check_inventory_done, thread)
        else:
            self.atualizar_stats(force_recount=True)

    def start_inventory(self):
        self.cancel_flag["cancel"] = False
        self.metrics = Metrics()
        
        date_str = self.start_date_var.get().strip()
        start_ts = 0.0
        if date_str:
            try:
                from datetime import datetime
                start_ts = datetime.strptime(date_str, "%d/%m/%Y %H:%M:%S").timestamp()
                self.log(f"Iniciando inventário incremental a partir de: {date_str}")
            except Exception:
                messagebox.showerror("Erro de Data", "Formato de data inválido. Use DD/MM/AAAA HH:MM:SS\nOu deixe vazio para inventário completo.")
                return

        t = threading.Thread(
            target=run_inventory,
            args=(self.cfg, self.cfg["path"], self.log, self.cancel_flag, self.metrics, start_ts)
        )
        t.start()
        self.check_inventory_done(t)

    def cancel_inventory(self):
        self.cancel_flag["cancel"] = True
        self.log("Cancelamento solicitado")

    def exportar_excel(self):
        caminho = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("Arquivos CSV", "*.csv"), ("Todos os arquivos", "*.*")],
            title="Salvar Inventário"
        )
        if not caminho:
            return

        def run_export():
            try:
                from search import export_all
                self.log("Exportando base completa para CSV (todos os campos, sem limite)...")
                state = {"primeiro": True}

                def on_chunk(df, offset, total):
                    pct = int((offset + len(df)) / total * 100) if total else 100
                    self.log(
                        f"  Escrevendo {offset + 1:,} – {offset + len(df):,} de {total:,} registros ({pct}%)...".replace(",", ".")
                    )
                    df.to_csv(
                        caminho,
                        index=False,
                        sep=";",
                        encoding="utf-8-sig",
                        mode="w" if state["primeiro"] else "a",
                        header=state["primeiro"]
                    )
                    state["primeiro"] = False

                export_all(chunk_callback=on_chunk)
                self.log(f"Exportação concluída: {caminho}")
                self.root.after(0, lambda: messagebox.showinfo("Sucesso", "Inventário exportado com sucesso!"))
            except Exception as e:
                self.log(f"Erro ao exportar: {e}")
                self.root.after(0, lambda e=e: messagebox.showerror("Erro", f"Falha ao exportar:\n{e}"))

        threading.Thread(target=run_export, daemon=True).start()

    # =========================
    # BUSCA E DOWNLOAD
    # =========================
    def build_search_tab(self):
        tab = ttk.Frame(self.tabs)
        self.tabs.add(tab, text="Busca")

        # Top Frame para Filtros
        top_frame = ttk.Frame(tab, padding=5)
        top_frame.pack(fill="x", side="top")

        # Bottom Frame para Tabela
        bottom_frame = ttk.Frame(tab, padding=5)
        bottom_frame.pack(fill="both", expand=True, side="bottom")

        ttk.Label(top_frame, text="Filtros Multiplas Escolhas", font=("", 10, "bold")).grid(row=0, column=0, columnspan=12, sticky="w", pady=(0,5))

        self.filter_vars = {}

        def create_listbox(parent, label_text, items, key, col, height=5, sort=True):
            frame = ttk.Frame(parent)
            frame.grid(row=1, column=col, padx=5, pady=5, sticky="nsew")
            ttk.Label(frame, text=label_text.upper(), font=("", 11, "bold"), anchor="w", justify="left").pack(fill="x", pady=(0, 4), anchor="w")

            lb_frame = ttk.Frame(frame)
            lb_frame.pack(fill="both", expand=True)

            lb = tk.Listbox(
                lb_frame,
                selectmode=tk.MULTIPLE,
                height=height,
                width=15,
                exportselection=False,
                bg=self._BG_WIDGET,
                fg=self._FG_MAIN,
                selectbackground=self._SELECTION,
                selectforeground="#ffffff",
                highlightthickness=1,
                highlightbackground=self._ACCENT_CYAN,
                activestyle="none",
                relief="flat"
            )
            lb.pack(fill="both", expand=True)

            if sort:
                def _key(x):
                    s = str(x).upper()
                    s = unicodedata.normalize('NFKD', s)
                    return ''.join(ch for ch in s if not unicodedata.combining(ch))
                items = sorted(items, key=_key)

            for item in items:
                lb.insert(tk.END, str(item).upper())

            self.filter_vars[key] = lb

        for col in range(13):
            top_frame.grid_columnconfigure(col, weight=1)

        prestadoras = [
            "abrtelecom", "algar", "anatel", "blinktelecom", "brsuper", "claro",
            "esaq", "gbonline", "ligga", "mobtelecom", "nextel", "nio",
            "oi", "proxxima", "sky", "tcm_telecom", "tim", "unifique",
            "valenet", "vivo", "vtal", "wgo"
        ]
        create_listbox(top_frame, "Prestadora", [p.capitalize() for p in prestadoras], "prestadora", col=0)

        create_listbox(top_frame, "Serviço", ["STFC", "SMP", "SCM", "SEAC", "MÚLTIPLO"], "servico", col=1)

        anos = [str(a) for a in range(2026, 2019, -1)]
        create_listbox(top_frame, "Ano", anos, "ano", col=2, sort=False)

        meses = [f"{m:02d}" for m in range(1, 13)]
        create_listbox(top_frame, "Mês", meses, "mes", col=3)

        inds = [f"IND{i}" for i in range(1, 10)] + ["INF2", "INF8"]
        create_listbox(top_frame, "Indicador", inds, "indicador", col=4)

        create_listbox(top_frame, "Tipo", ["COLETADO", "PROCESSADO", "AGREGADO"], "tipo", col=5)
        create_listbox(top_frame, "Subtipo", ["RAWDATA", "ASSINANTE", "INVENTARIO", "COBERTURA", "COLETORES", "NÃO_PROCESSADO", "WEBSPEEDTEST"], "subtipo", col=6)

        create_listbox(top_frame, "Base", ["agregada", "indicador", "indice", "processada", "SELO"], "base", col=7)
        create_listbox(top_frame, "Granularidade", ["municipal", "estadual", "nacional", "zona", "celula"], "granularidade", col=8, sort=False)
        create_listbox(top_frame, "Janela", ["Sim", "Não"], "janela", col=9)
        create_listbox(top_frame, "Tipo de Tabela", TABLE_TYPES, "tipo_tabela", col=10)

        status_items = ["Régua 1", "Régua 2", "Fora Régua"]
        create_listbox(top_frame, "Status Entrega", status_items, "status_entrega", col=11)

        btn_frame = ttk.Frame(top_frame)
        btn_frame.grid(row=1, column=12, padx=15, pady=(30, 10), sticky="nsew")
        self.btn_buscar = ttk.Button(btn_frame, text="BUSCAR", command=self.buscar, style="Search.TButton")
        self.btn_buscar.pack(fill="x")

        busca_frame = ttk.Frame(top_frame)
        busca_frame.grid(row=2, column=0, columnspan=13, sticky="ew", padx=5, pady=(2, 6))
        ttk.Label(busca_frame, text="Busca Livre:", font=("", 9, "bold")).pack(side="left", padx=(0, 8))
        self.busca_livre_var = tk.StringVar()
        self.busca_livre_entry = ttk.Entry(busca_frame, textvariable=self.busca_livre_var, width=60)
        self.busca_livre_entry.pack(side="left", fill="x", expand=True)
        self.busca_livre_entry.bind("<Return>", lambda e: self.buscar())
        ttk.Button(busca_frame, text="Limpar", command=lambda: self.busca_livre_var.set(""), width=8).pack(side="left", padx=(6, 0))

        cols = (
            "marcado", "caminho", "servico", "tipo", "base", "gran", "jan",
            "ano", "mes", "status", "mtime", "tamanho_kb", "tipo_tabela",
            "nome_tabela",
        )
        results_area = ttk.Frame(bottom_frame)
        results_area.pack(fill="both", expand=True)
        tree_frame = ttk.Frame(results_area)
        tree_frame.pack(side="left", fill="both", expand=True)

        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", style="Custom.Treeview")
        for c in cols:
            label = "☐" if c == "marcado" else c.capitalize()
            if c == "mtime": label = "Data Modificação"
            if c == "status": label = "Status Entrega"
            if c == "gran": label = "Granularidade"
            if c == "jan": label = "Janela"
            if c == "tamanho_kb": label = "Tamanho (KB)"
            if c == "tipo_tabela": label = "Tipo de Tabela"
            if c == "nome_tabela": label = "Nome da Tabela"
            anchor = "w" if c == "caminho" else "center"
            heading_command = self._toggle_all_filtered if c == "marcado" else lambda col=c: self._sort_treeview(col)
            self.tree.heading(c, text=label, command=heading_command, anchor="center")
            self.tree.column(c, width=38 if c == "marcado" else 80, minwidth=38 if c == "marcado" else 50, anchor=anchor, stretch=c != "marcado")

        self.tree.bind("<Button-1>", self._toggle_row_checkbox)

        tree_vsb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview, style="Vertical.TScrollbar")
        tree_hsb = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=tree_vsb.set, xscrollcommand=tree_hsb.set)

        # Zebra stripes — tonalidades sutis de cinza escuro
        self.tree.tag_configure("oddrow",  background="#1e1e1e", foreground="#d4d4d4")
        self.tree.tag_configure("evenrow", background="#272727", foreground="#d4d4d4")
        self.tree.tag_configure("checkedrow", background="#FFD700", foreground="#1e1e1e")

        tree_hsb.pack(side="bottom", fill="x")
        self.tree.pack(side="left", fill="both", expand=True)
        tree_vsb.pack(side="right", fill="y")
        self._build_dashboard_sidebar(results_area)

        self.search_status_label = ttk.Label(bottom_frame, textvariable=self.search_status_var, foreground="#9CDCFE", anchor="w")
        self.search_status_label.pack(fill="x", padx=5, pady=(0, 2))

        botoes_frame = ttk.Frame(bottom_frame)
        botoes_frame.pack(fill="x", pady=5)
        
        ttk.Button(botoes_frame, text="Download Selecionados", command=self.download_selecionados).pack(side="left", padx=5)
        ttk.Button(botoes_frame, text="Download Todos", command=self.download_todos).pack(side="left", padx=5)
        ttk.Separator(botoes_frame, orient="vertical").pack(side="left", padx=10, fill="y")
        ttk.Button(botoes_frame, text="Download Selecionados e Unir", command=lambda: self.start_download_and_merge(True)).pack(side="left", padx=5)
        ttk.Button(botoes_frame, text="Download Todos e Unir", command=lambda: self.start_download_and_merge(False)).pack(side="left", padx=5)

        self.dl_frame = ttk.Frame(bottom_frame)
        self.dl_label = ttk.Label(self.dl_frame, text="")
        self.dl_label.pack(side="top", anchor="w")
        self.dl_progress = ttk.Progressbar(self.dl_frame, orient="horizontal", mode="determinate")
        self.dl_progress.pack(fill="x", pady=2)
        controls = ttk.Frame(self.dl_frame)
        controls.pack(fill="x")
        self.dl_stats_label = ttk.Label(controls, text="Velocidade: 0 B/s | Conexões ativas: 0")
        self.dl_stats_label.pack(side="left")

    def _build_dashboard_sidebar(self, parent):
        panel = tk.Frame(
            parent,
            bg=self._BG_WIDGET,
            width=260,
            padx=10,
            pady=10,
            highlightthickness=1,
            highlightbackground="#3a3a3a",
        )
        panel.pack(side="right", fill="y", padx=(8, 0))
        panel.pack_propagate(False)

        tk.Label(
            panel,
            text="PAINEL BI",
            bg=self._BG_WIDGET,
            fg=self._ACCENT_CYAN,
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w")
        tk.Label(
            panel,
            text="Resumo da busca atual",
            bg=self._BG_WIDGET,
            fg=self._FG_MAIN,
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(1, 8))

        self.dashboard_total_var = tk.StringVar(value="—")
        self.dashboard_size_var = tk.StringVar(value="—")
        self.dashboard_date_var = tk.StringVar(value="—")

        self._build_dashboard_metric(panel, "RESULTADOS ANALISADOS", self.dashboard_total_var)
        self._build_dashboard_metric(panel, "VOLUME ANALISADO", self.dashboard_size_var)
        self._build_dashboard_metric(
            panel, "MODIFICAÇÃO MAIS RECENTE", self.dashboard_date_var
        )

        self.dashboard_status_var = tk.StringVar(
            value="Faça uma busca para atualizar os indicadores."
        )
        tk.Label(
            panel,
            textvariable=self.dashboard_status_var,
            bg=self._BG_WIDGET,
            fg="#858585",
            font=("Segoe UI", 8),
            anchor="w",
            justify="left",
            wraplength=230,
        ).pack(fill="x", pady=(5, 6))

        chart_frame = tk.Frame(panel, bg=self._BG_WIDGET)
        chart_frame.pack(fill="both", expand=True)
        self.dashboard_chart = tk.Canvas(
            chart_frame,
            bg=self._BG_WIDGET,
            highlightthickness=0,
            height=330,
            yscrollincrement=20,
        )
        chart_scrollbar = ttk.Scrollbar(
            chart_frame,
            orient="vertical",
            command=self.dashboard_chart.yview,
            style="Vertical.TScrollbar",
        )
        self.dashboard_chart.configure(yscrollcommand=chart_scrollbar.set)
        self.dashboard_chart.pack(side="left", fill="both", expand=True)
        chart_scrollbar.pack(side="right", fill="y")
        self.dashboard_chart.bind("<Configure>", self._draw_dashboard_charts)
        self.dashboard_chart.bind(
            "<MouseWheel>",
            lambda event: self.dashboard_chart.yview_scroll(
                int(-event.delta / 120), "units"
            ),
        )
        self.dashboard_data = None

    def _build_dashboard_metric(self, parent, title, value_var):
        card = tk.Frame(parent, bg="#363636", padx=8, pady=5)
        card.pack(fill="x", pady=3)
        tk.Label(
            card,
            text=title,
            bg="#363636",
            fg="#9CDCFE",
            font=("Segoe UI", 7, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card,
            textvariable=value_var,
            bg="#363636",
            fg=self._FG_MAIN,
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(2, 0))

    def _render_dashboard(self, data):
        self.dashboard_data = data
        self.dashboard_total_var.set(
            f"{data['total_files']:,}".replace(",", ".")
        )
        self.dashboard_size_var.set(self._format_dashboard_size(data["total_bytes"]))

        last_modified = data["last_modified"]
        if last_modified:
            try:
                from datetime import datetime

                last_modified = datetime.fromisoformat(
                    str(last_modified).replace(" ", "T")
                ).strftime("%d/%m/%Y %H:%M")
            except ValueError:
                last_modified = str(last_modified)
        else:
            last_modified = "Sem registros"
        self.dashboard_date_var.set(last_modified)

        if data["limit_reached"]:
            self.dashboard_status_var.set(
                "Limite de 50.000 atingido; painel baseado nos resultados exibidos."
            )
        else:
            self.dashboard_status_var.set("Resumo dos resultados da busca atual.")
        self._draw_dashboard_charts()

    @staticmethod
    def _format_dashboard_size(size_bytes):
        size = float(size_bytes or 0)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if size < 1024 or unit == "TB":
                return f"{size:,.1f} {unit}".replace(",", "X").replace(".", ",").replace("X", ".")
            size /= 1024

    def _draw_dashboard_charts(self, _event=None):
        if not hasattr(self, "dashboard_chart"):
            return

        canvas = self.dashboard_chart
        canvas.delete("all")
        data = getattr(self, "dashboard_data", None)
        if not data:
            return

        width = max(canvas.winfo_width(), 220)
        y = 12

        for title, rows, color in (
            ("ARQUIVOS POR ANO", data["by_year"], "#4EC9B0"),
            ("ARQUIVOS POR SERVIÇO", data["by_service"], "#C586C0"),
        ):
            canvas.create_text(
                2,
                y,
                text=title,
                anchor="nw",
                fill="#9CDCFE",
                font=("Segoe UI", 8, "bold"),
            )
            y += 22
            max_count = max((count for _, count in rows), default=0)
            label_width = min(95, max(65, width // 3))
            chart_width = max(width - label_width - 42, 20)

            for label, count in rows:
                label_text = str(label)
                if len(label_text) > 11:
                    label_text = label_text[:10] + "…"
                canvas.create_text(
                    2,
                    y + 7,
                    text=label_text,
                    anchor="w",
                    fill=self._FG_MAIN,
                    font=("Segoe UI", 8),
                )
                bar_width = chart_width * count / max_count if max_count else 0
                canvas.create_rectangle(
                    label_width,
                    y + 2,
                    label_width + bar_width,
                    y + 13,
                    fill=color,
                    outline="",
                )
                canvas.create_text(
                    width - 2,
                    y + 7,
                    text=f"{count:,}".replace(",", "."),
                    anchor="e",
                    fill=self._FG_MAIN,
                    font=("Segoe UI", 7),
                )
                y += 20
            y += 12

        canvas.configure(scrollregion=(0, 0, width, y))

    def limpar_base(self):
        if not messagebox.askyesno("Atenção", "Tem certeza que deseja APAGAR toda a base local de arquivos?\n\nIsso não deletará os arquivos originais no servidor da ESAQ, apenas o seu cache local."):
            return

    def limpar_base(self):
        if not messagebox.askyesno("Atenção", "Tem certeza que deseja APAGAR toda a base local de arquivos?\n\nIsso não deletará os arquivos originais no servidor da ESAQ, apenas o seu cache local."):
            return

        # Desativa o botão e mostra progresso imediatamente (thread principal)
        self.tree.delete(*self.tree.get_children())
        self.stats_label.config(text="🗑 Limpando base de dados... aguarde.")

        def _run_cleanup():
            try:
                from db import get_conn, init_db

                # Abre conexão dedicada fora do WAL para poder fazer VACUUM
                import sqlite3
                from db import DB_FILE
                conn = sqlite3.connect(DB_FILE)
                conn.execute("PRAGMA journal_mode = DELETE;")  # Necessário antes do VACUUM

                # DELETE direto nas duas tabelas é mais rápido que DROP/RECREATE
                # pois os triggers e índices são preservados
                conn.execute("DELETE FROM arquivos")
                try:
                    conn.execute("INSERT INTO arquivos_fts(arquivos_fts) VALUES('rebuild')")
                except Exception:
                    pass  # FTS pode já estar vazia
                conn.commit()

                # VACUUM na thread — libera espaço em disco sem travar a UI
                conn.execute("VACUUM")
                conn.close()

                self.root.after(0, _on_done)
            except Exception as e:
                self.root.after(0, lambda e=e: _on_error(e))

        def _on_done():
            self.atualizar_stats(force_recount=True)
            messagebox.showinfo("Sucesso", "Base de dados local limpa e espaço em disco liberado com sucesso!")

        def _on_error(e):
            self.stats_label.config(text="Erro ao limpar base.")
            messagebox.showerror("Erro", f"Falha ao limpar base: {e}")

        threading.Thread(target=_run_cleanup, daemon=True).start()

    def atualizar_stats(self, force_recount=False):
        if not force_recount:
            count = int(self.cfg.get("last_count", 0) or 0)
            dt = self.cfg.get("last_update", "")
            
            if count == 0 or not dt:
                # Sem dados confiáveis no cache — faz recount real
                self.atualizar_stats(force_recount=True)
                return
            
            texto = f"Última Atualização: {dt}  |  Total de Registros: {count:,}".replace(",", ".")
            self.stats_label.config(text=texto)
            self.root.after(0, lambda: self.start_date_var.set(dt))
            return

        self.stats_label.config(text="Carregando status do banco de dados...")
        
        def run_update():
            try:
                import os
                from datetime import datetime
                from config import save_config
                
                db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cache_sftp.db")
                db_path = os.path.normpath(db_path)
                if not os.path.exists(db_path):
                    self.root.after(0, lambda: self.stats_label.config(text="Status: Banco de dados inexistente."))
                    return
                    
                from db import get_conn
                conn = get_conn()
                c = conn.cursor()
                c.execute("SELECT COUNT(*) FROM arquivos")
                count = c.fetchone()[0]
                conn.close()
                
                mtime = os.path.getmtime(db_path)
                dt = datetime.fromtimestamp(mtime).strftime("%d/%m/%Y %H:%M:%S")
                
                self.cfg["last_count"] = count
                self.cfg["last_update"] = dt
                save_config({"last_count": count, "last_update": dt})
                self.root.after(0, lambda: self.start_date_var.set(dt))
                
                if count == 0:
                    self.root.after(0, lambda: self.stats_label.config(text="Status: Banco de dados vazio."))
                else:
                    texto = f"Última Atualização: {dt}  |  Total de Registros: {count:,}".replace(",", ".")
                    self.root.after(0, lambda: self.stats_label.config(text=texto))
            except Exception:
                self.root.after(0, lambda: self.stats_label.config(text="Status: Erro ao ler banco de dados."))

        import threading
        threading.Thread(target=run_update, daemon=True).start()

    def buscar(self):
        self.btn_buscar.config(state="disabled")
        self.tree.delete(*self.tree.get_children())
        self.search_status_var.set("Buscando...")
        self.dashboard_status_var.set("Aguardando resultado da busca...")
        LIMIT = 50000
        
        filtros = {}
        for key, lb in self.filter_vars.items():
            selecionados = [lb.get(i) for i in lb.curselection()]
            if selecionados:
                if key == "prestadora":
                    filtros[key] = [p.lower() for p in selecionados]
                elif key in ["servico", "tipo", "subtipo", "tipo_tabela"]:
                    filtros[key] = [s.upper().replace('Ú', 'U') for s in selecionados]
                elif key in ["base", "granularidade"]:
                    filtros[key] = [s.lower() for s in selecionados]
                else:
                    filtros[key] = selecionados

        # Busca livre — campo de texto livre
        busca_livre = self.busca_livre_var.get().strip()
        if busca_livre:
            filtros["busca_livre"] = busca_livre

        def run_search():
            try:
                import time
                start_time = time.time()
                df = search_files(filtros, limit=LIMIT)
                self.last_search_df = df
                
                def update_ui_incremental(start_idx=0):
                    if start_idx == 0:
                        self.tree.delete(*self.tree.get_children())
                        self._update_checkbox_header()
                    
                    # Insere em lotes de 1000 para não travar a interface
                    CHUNK_SIZE = 1000
                    end_idx = min(start_idx + CHUNK_SIZE, len(df))
                    
                    rows = df.iloc[start_idx:end_idx].to_dict('records')
                    for row_idx, r in enumerate(rows):
                        # Converte None/NaN para string vazia para evitar exibição de "None"/"nan"
                        def sv(key):
                            v = r.get(key)
                            if v is None:
                                return ""
                            try:
                                import math
                                if math.isnan(float(v)):
                                    return ""
                            except (TypeError, ValueError):
                                pass
                            return str(v)

                        # Calcula tamanho em MB (2 casas decimais)
                        try:
                            tamanho_mb = f"{int(r.get('tamanho') or 0) / 1_048_576:.2f}"
                        except (TypeError, ValueError):
                            tamanho_mb = ""

                        row_tag = "evenrow" if (start_idx + row_idx) % 2 == 0 else "oddrow"
                        self.tree.insert("", "end", values=(
                            "☐",
                            sv("caminho"),
                            sv("servico"),
                            sv("tipo"),
                            sv("base"),
                            sv("granularidade"),
                            sv("janela"),
                            sv("ano"),
                            sv("mes"),
                            sv("status_entrega"),
                            sv("data_modificacao"),
                            tamanho_mb,
                            sv("tipo_tabela"),
                            sv("nome_tabela")
                        ), tags=(row_tag,))
                    
                    if end_idx < len(df):
                        # Próximo lote
                        self.root.after(1, lambda: update_ui_incremental(end_idx))
                    else:
                        # Finalizado
                        self._autofit_columns()
                        self.btn_buscar.config(state="normal")
                        elapsed = time.time() - start_time
                        total_str = f"{len(df):,}".replace(",", ".")
                        aviso = "  ⚠ limite atingido" if len(df) >= LIMIT else ""

                        # Soma dos tamanhos
                        total_bytes = df["tamanho"].fillna(0).astype(float).sum()
                        if total_bytes >= 1_073_741_824:  # >= 1 GB
                            tamanho_str = f"{total_bytes / 1_073_741_824:.2f} GB"
                        else:
                            tamanho_str = f"{total_bytes / 1_048_576:.2f} MB"

                        self.search_status_var.set(
                            f"✔ {total_str} registro(s) encontrado(s)  |  {tamanho_str}  |  {elapsed:.2f}s{aviso}"
                        )
                        self._render_dashboard(summarize_search_results(df))
                        if len(df) >= LIMIT:
                            messagebox.showwarning("Resultados Limitados", f"A busca retornou muitos resultados. Apenas os primeiros {LIMIT:,} itens estão sendo exibidos. Por favor, use mais filtros para refinar sua busca.".replace(",", "."))
                        
                self.root.after(0, update_ui_incremental)
            except Exception as e:
                self.root.after(0, lambda e=e: messagebox.showerror("Erro", f"Erro na busca:\n{e}"))
                self.root.after(
                    0,
                    lambda: self.dashboard_status_var.set(
                        "A busca falhou; os indicadores anteriores foram mantidos."
                    ),
                )
                self.root.after(0, lambda: self.btn_buscar.config(state="normal"))

        threading.Thread(target=run_search, daemon=True).start()

    def _autofit_columns(self):
        """Ajusta a largura de cada coluna ao maior conteúdo visível."""
        from tkinter import font as tkfont

        # Fonte padrão do Treeview
        f = tkfont.nametofont("TkDefaultFont")

        PAD       = 16   # espaço extra por célula
        MAX_PATH  = 600  # teto para coluna 'caminho'
        MAX_OTHER = 300  # teto para demais colunas
        MIN_W     = 50   # largura mínima

        cols = self.tree["columns"]

        # Inicializa com a largura do cabeçalho
        col_widths = {}
        for c in cols:
            heading = self.tree.heading(c)["text"]
            col_widths[c] = f.measure(heading) + PAD

        # Amostra até 300 linhas para não travar em resultados grandes
        children = self.tree.get_children()
        sample = children[:300]
        for iid in sample:
            vals = self.tree.item(iid, "values")
            for c, val in zip(cols, vals):
                w = f.measure(str(val)) + PAD
                if w > col_widths[c]:
                    col_widths[c] = w

        # Aplica com caps e mínimos
        for c, w in col_widths.items():
            cap = MAX_PATH if c == "caminho" else MAX_OTHER
            self.tree.column(c, width=max(MIN_W, min(w, cap)))

    def _sort_treeview(self, col):
        """Ordena a tabela pela coluna clicada; alterna asc/desc a cada clique."""
        cols = list(self.tree["columns"])
        col_idx = cols.index(col)

        # Toggle da direção
        if not hasattr(self, "_sort_state"):
            self._sort_state = {}
        reverse = self._sort_state.get(col, False)
        self._sort_state[col] = not reverse

        # Colunas numéricas
        NUMERIC_COLS = {"ano", "mes", "tamanho_kb"}

        def sort_key(iid):
            val = self.tree.set(iid, col)
            if col in NUMERIC_COLS:
                try:
                    return float(val)
                except (ValueError, TypeError):
                    return -1
            return str(val).lower()

        items = [(sort_key(iid), iid) for iid in self.tree.get_children()]
        items.sort(reverse=reverse)

        for idx, (_, iid) in enumerate(items):
            self.tree.move(iid, "", idx)
            if self.tree.item(iid, "values")[0] == "☑":
                self.tree.item(iid, tags=("checkedrow",))
            else:
                tag = "evenrow" if idx % 2 == 0 else "oddrow"
                self.tree.item(iid, tags=(tag,))

        # Atualiza indicadores visuais nos cabeçalhos
        for c in cols:
            heading_text = self.tree.heading(c)["text"]
            # Remove seta anterior
            clean = heading_text.rstrip(" ▲▼")
            self.tree.heading(c, text=clean)

        current_text = self.tree.heading(col)["text"].rstrip(" ▲▼")
        arrow = " ▼" if reverse else " ▲"
        self.tree.heading(col, text=current_text + arrow)

    def _toggle_row_checkbox(self, event):
        """Alterna a caixa da linha quando o usuário clica na coluna inicial."""
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        if self.tree.identify_column(event.x) != "#1":
            return
        item = self.tree.identify_row(event.y)
        if not item:
            return
        values = list(self.tree.item(item, "values"))
        values[0] = "☑" if values[0] != "☑" else "☐"
        self.tree.item(item, values=values)
        self._update_row_checkbox_color(item)
        self._update_checkbox_header()
        return "break"

    def _toggle_all_filtered(self):
        """Marca todos os resultados visíveis ou desmarca todos se já marcados."""
        itens = self.tree.get_children("")
        if not itens:
            return
        marcar = not all(self.tree.item(item, "values")[0] == "☑" for item in itens)
        for item in itens:
            values = list(self.tree.item(item, "values"))
            values[0] = "☑" if marcar else "☐"
            self.tree.item(item, values=values)
            self._update_row_checkbox_color(item)
        self._update_checkbox_header()

    def _update_row_checkbox_color(self, item):
        values = self.tree.item(item, "values")
        if values and values[0] == "☑":
            self.tree.item(item, tags=("checkedrow",))
            return
        position = self.tree.index(item)
        self.tree.item(item, tags=("evenrow" if position % 2 == 0 else "oddrow",))

    def _update_checkbox_header(self):
        itens = self.tree.get_children("")
        marcados = sum(self.tree.item(item, "values")[0] == "☑" for item in itens)
        simbolo = "☑" if itens and marcados == len(itens) else "☐"
        self.tree.heading("marcado", text=simbolo)

    def _checked_paths(self):
        return [
            self.tree.item(item, "values")[1]
            for item in self.tree.get_children("")
            if self.tree.item(item, "values")[0] == "☑"
        ]

    def download_selecionados(self):
        self._fazer_download(self._checked_paths())

    def download_todos(self):
        todos = self.tree.get_children()
        caminhos = [self.tree.item(i)["values"][1] for i in todos]
        self._fazer_download(caminhos)

    def _update_dl_ui(self, current, total, nome, transferred=0, file_size=0):
        fraction = transferred / file_size if file_size else 0
        self.dl_progress["value"] = current - 1 + fraction
        if file_size:
            percent = fraction * 100
            self.dl_label["text"] = (
                f"Baixando {current}/{total}: {nome} ({percent:.0f}%)"
            )
        else:
            self.dl_label["text"] = f"Baixando {current}/{total}: {nome}"

    def _update_dl_stats(self, speed, connections):
        units = ("B/s", "KB/s", "MB/s", "GB/s")
        value = float(speed)
        unit = units[0]
        for candidate in units:
            unit = candidate
            if value < 1024 or candidate == units[-1]:
                break
            value /= 1024
        self.dl_stats_label["text"] = f"Velocidade: {value:.1f} {unit} | Conexões ativas: {connections}"

    def pause_download(self):
        if self.download_running:
            self.download_pause_event.set()
            self.dl_label["text"] = "Pausando... os arquivos .part serão preservados"
            self.queue_pause_button["state"] = "disabled"
            self.queue_resume_button["state"] = "normal"

    def resume_download(self):
        if not self.download_runner:
            return
        # Se ainda houver workers ativos, apenas libera os que estavam
        # aguardando. Se a execução já terminou, inicia novamente a fila.
        self.download_pause_event.clear()
        self.queue_resume_button["state"] = "disabled"
        self.queue_pause_button["state"] = "normal"
        self.dl_label["text"] = "Retomando downloads interrompidos..."
        if not self.download_running:
            threading.Thread(target=self.download_runner, daemon=True).start()

    def _download_connection_limit(self):
        try:
            return max(1, min(16, int(self.dl_connections_var.get())))
        except (TypeError, tk.TclError, ValueError):
            self.dl_connections_var.set(4)
            return 4

    def _download_segments_per_file(self):
        try:
            return max(1, min(16, int(self.dl_segments_var.get())))
        except (TypeError, tk.TclError, ValueError):
            self.dl_segments_var.set(4)
            return 4

    def _resume_persistent_downloads(self):
        """Retoma automaticamente o primeiro lote pendente ao iniciar o app."""
        if self.download_running:
            return
        pending = self.download_queue.pending()
        if not pending:
            return
        destination = pending[0].get("destination")
        batch = [item for item in pending if item.get("destination") == destination]
        paths = [item.get("remote_path") for item in batch if item.get("remote_path")]
        if paths and destination:
            segments = max(1, min(16, int(batch[0].get("segments_per_file", 4))))
            limit = max(segments, min(16, int(batch[0].get("max_connections", 4))))
            self.dl_connections_var.set(limit)
            self.dl_segments_var.set(segments)
            self._fazer_download(paths, destination, persist=False, automatic=True)

    def _close_app(self):
        if self.download_running:
            self.download_pause_event.set()
            self.dl_label["text"] = "Salvando fila de downloads antes de fechar..."
            self.root.after(100, self._close_app)
            return
        self.root.destroy()

    def _fazer_download(self, caminhos, pasta_destino=None, persist=True, automatic=False):
        if not caminhos:
            messagebox.showwarning("Aviso", "Nenhum arquivo selecionado ou listado para download.")
            return
            
        if pasta_destino is None:
            pasta_destino = filedialog.askdirectory(title="Selecione a pasta para salvar os arquivos")
        if not pasta_destino:
            return # Usuário cancelou a seleção
            
        if persist:
            self.download_queue.enqueue(
                caminhos, pasta_destino, self._download_connection_limit(),
                self._download_segments_per_file()
            )
        self._ensure_download_queue_rows(caminhos, pasta_destino)

        self.dl_frame.pack(fill="x", pady=5)
        self.dl_progress["maximum"] = len(caminhos)
        self.dl_progress["value"] = 0
        self.dl_label["text"] = "Retomando fila persistente..." if automatic else "Iniciando download..."
        self.download_pause_event.clear()
        self.download_running = False
            
        def update_progress(current, total, nome):
            self.root.after(
                0, lambda: self._update_dl_ui(current, total, nome)
            )

        def update_transfer_progress(current, total, nome, transferred, file_size):
            self.root.after(
                0,
                lambda: self._update_dl_ui(
                    current, total, nome, transferred, file_size
                ),
            )

        def update_stats(speed, connections):
            self.root.after(0, lambda: self._update_queue_connection_stats(speed, connections))
            
        def run_dl():
            self.download_running = True
            try:
                from download import download_files
                batch_controls = {
                    remote: self.download_item_controls[self._queue_key(remote, pasta_destino)]
                    for remote in caminhos
                    if self._queue_key(remote, pasta_destino) in self.download_item_controls
                }
                downloaded = download_files(
                    self.cfg,
                    caminhos,
                    pasta_destino,
                    progress_cb=update_progress,
                    transfer_progress_cb=update_transfer_progress,
                    pause_event=self.download_pause_event,
                    max_connections=self._download_connection_limit(),
                    stats_cb=update_stats,
                    item_progress_cb=lambda *args: self.root.after(0, lambda args=args: self._download_item_progress(*args)),
                    item_controls=batch_controls,
                    segments_per_file=self._download_segments_per_file(),
                )
                downloaded_set = {os.path.normcase(os.path.abspath(path)) for path in downloaded}
                completed = [
                    remote for remote in caminhos
                    if os.path.normcase(os.path.abspath(os.path.join(pasta_destino, os.path.basename(remote)))) in downloaded_set
                ]
                self.download_queue.mark_completed(completed, pasta_destino)
                if self.download_pause_event.is_set():
                    self.root.after(0, lambda: self.dl_label.configure(text="Download pausado. Clique em Retomar para continuar."))
                    self.root.after(0, lambda: self.queue_resume_button.configure(state="normal"))
                else:
                    self.root.after(0, lambda: messagebox.showinfo("Download", f"{len(caminhos)} arquivo(s) baixado(s) com sucesso em:\n{pasta_destino}"))
            except Exception as e:
                # Um lote pode ter concluído parte dos arquivos antes de uma falha.
                completed = [
                    remote for remote in caminhos
                    if os.path.exists(os.path.join(pasta_destino, os.path.basename(remote)))
                    and not os.path.exists(os.path.join(pasta_destino, os.path.basename(remote)) + ".part")
                ]
                self.download_queue.mark_completed(completed, pasta_destino)
                self.root.after(0, lambda e=e: messagebox.showerror("Erro", f"Falha no download:\n{e}"))
            finally:
                self.download_running = False
                self.root.after(0, self.dl_frame.pack_forget)
                if self.download_pause_event.is_set():
                    self.root.after(0, lambda: self.dl_frame.pack(fill="x", pady=5))
                    self.root.after(0, lambda: self.queue_pause_button.configure(state="disabled"))

        self.download_runner = run_dl
        threading.Thread(target=run_dl, daemon=True).start()

    # =========================
    # METRICS
    # =========================
    def update_metrics(self):
        self.metrics_var.set(f"{self.metrics.rate():.1f} itens/s | total {self.metrics.total}")
        self.root.after(500, self.update_metrics)
    def start_download_and_merge(self, selecionados_apenas=False):
        if not hasattr(self, 'last_search_df') or self.last_search_df is None:
            messagebox.showwarning("Busca", "Faça uma busca primeiro.")
            return

        if selecionados_apenas:
            caminhos = self._checked_paths()
            if not caminhos:
                messagebox.showwarning("Seleção", "Nenhum arquivo selecionado.")
                return
            df_subset = self.last_search_df[self.last_search_df['caminho'].isin(caminhos)]
        else:
            caminhos = self.last_search_df['caminho'].tolist()
            df_subset = self.last_search_df

        if not caminhos: return

        pasta_destino = filedialog.askdirectory(title="Selecione onde salvar e unir os arquivos")
        if not pasta_destino: return

        self.dl_progress["value"] = 0
        self.dl_progress["maximum"] = len(caminhos)
        self.dl_frame.pack(fill="x", pady=5)
        self.download_pause_event.clear()
        
        def update_progress(current, total, nome):
            self.root.after(
                0, lambda: self._update_dl_ui(current, total, nome)
            )

        def update_transfer_progress(current, total, nome, transferred, file_size):
            self.root.after(
                0,
                lambda: self._update_dl_ui(
                    current, total, nome, transferred, file_size
                ),
            )

        def update_stats(speed, connections):
            self.root.after(0, lambda: self._update_dl_stats(speed, connections))

        def run_dl_and_merge():
            self.download_running = True
            try:
                from download import download_files
                from merger import process_merge
                
                # 1. Download
                download_files(
                    self.cfg,
                    caminhos,
                    pasta_destino,
                    progress_cb=update_progress,
                    transfer_progress_cb=update_transfer_progress,
                    pause_event=self.download_pause_event,
                    max_connections=self._download_connection_limit(),
                    stats_cb=update_stats,
                    segments_per_file=self._download_segments_per_file(),
                )

                if self.download_pause_event.is_set():
                    self.root.after(0, lambda: self.dl_label.configure(text="Download pausado. Clique em Retomar para continuar."))
                    return
                
                # Prepara dados para a união baseando-se no que foi baixado e nos metadados do DB
                download_items = []
                for row in df_subset.to_dict('records'):
                    nome_arq = os.path.basename(row['caminho'])
                    local_path = os.path.join(pasta_destino, nome_arq)
                    if os.path.exists(local_path):
                        download_items.append({
                            'local_path': local_path,
                            'caminho_sftp': row['caminho'],
                            'indicadores': row['indicadores'],
                            'tipo': row['tipo'],
                            'subtipo': row['subtipo']
                        })
                
                # 2. Merge
                self.root.after(0, lambda: self.dl_label.configure(text="Extraindo e unindo arquivos..."))
                process_merge(download_items, pasta_destino, self.log)
                
                self.root.after(0, lambda: messagebox.showinfo("Sucesso", f"Processo concluído!\nArquivos baixados e unidos em:\n{pasta_destino}"))
            except Exception as e:
                self.root.after(0, lambda e=e: messagebox.showerror("Erro", f"Falha no processo:\n{e}"))
            finally:
                self.download_running = False
                self.root.after(0, self.dl_frame.pack_forget)
                if self.download_pause_event.is_set():
                    self.root.after(0, lambda: self.dl_frame.pack(fill="x", pady=5))
                    self.root.after(0, lambda: self.queue_pause_button.configure(state="disabled"))

        self.download_runner = run_dl_and_merge
        threading.Thread(target=run_dl_and_merge, daemon=True).start()
