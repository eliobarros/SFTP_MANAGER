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
        self.search_status_var = tk.StringVar(value="")

        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True)

        self.build_search_tab()
        self.build_inventory_tab()
        self.build_config_tab()

        self.metrics_var = tk.StringVar()
        ttk.Label(root, textvariable=self.metrics_var).pack(fill="x")

        self.update_metrics()
        self.atualizar_stats(force_recount=True)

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

        for col in range(12):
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

        status_items = ["Régua 1", "Régua 2", "Fora Régua"]
        create_listbox(top_frame, "Status Entrega", status_items, "status_entrega", col=10)

        btn_frame = ttk.Frame(top_frame)
        btn_frame.grid(row=1, column=11, padx=15, pady=(30, 10), sticky="nsew")
        self.btn_buscar = ttk.Button(btn_frame, text="BUSCAR", command=self.buscar, style="Search.TButton")
        self.btn_buscar.pack(fill="x")

        busca_frame = ttk.Frame(top_frame)
        busca_frame.grid(row=2, column=0, columnspan=12, sticky="ew", padx=5, pady=(2, 6))
        ttk.Label(busca_frame, text="Busca Livre:", font=("", 9, "bold")).pack(side="left", padx=(0, 8))
        self.busca_livre_var = tk.StringVar()
        self.busca_livre_entry = ttk.Entry(busca_frame, textvariable=self.busca_livre_var, width=60)
        self.busca_livre_entry.pack(side="left", fill="x", expand=True)
        self.busca_livre_entry.bind("<Return>", lambda e: self.buscar())
        ttk.Button(busca_frame, text="Limpar", command=lambda: self.busca_livre_var.set(""), width=8).pack(side="left", padx=(6, 0))

        cols = ("caminho", "servico", "tipo", "base", "gran", "jan", "ano", "mes", "status", "mtime", "tamanho_kb")
        tree_frame = ttk.Frame(bottom_frame)
        tree_frame.pack(fill="both", expand=True)

        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", style="Custom.Treeview")
        for c in cols:
            label = c.capitalize()
            if c == "mtime": label = "Data Modificação"
            if c == "status": label = "Status Entrega"
            if c == "gran": label = "Granularidade"
            if c == "jan": label = "Janela"
            if c == "tamanho_kb": label = "Tamanho (KB)"
            anchor = "w" if c == "caminho" else "center"
            self.tree.heading(c, text=label, command=lambda col=c: self._sort_treeview(col), anchor="center")
            self.tree.column(c, width=80, minwidth=50, anchor=anchor, stretch=True)

        tree_vsb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview, style="Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=tree_vsb.set)

        # Zebra stripes — tonalidades sutis de cinza escuro
        self.tree.tag_configure("oddrow",  background="#1e1e1e", foreground="#d4d4d4")
        self.tree.tag_configure("evenrow", background="#272727", foreground="#d4d4d4")

        self.tree.pack(side="left", fill="both", expand=True)
        tree_vsb.pack(side="right", fill="y")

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
        LIMIT = 50000
        
        filtros = {}
        for key, lb in self.filter_vars.items():
            selecionados = [lb.get(i) for i in lb.curselection()]
            if selecionados:
                if key == "prestadora":
                    filtros[key] = [p.lower() for p in selecionados]
                elif key in ["servico", "tipo", "subtipo"]:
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
                            tamanho_mb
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
                        if len(df) >= LIMIT:
                            messagebox.showwarning("Resultados Limitados", f"A busca retornou muitos resultados. Apenas os primeiros {LIMIT:,} itens estão sendo exibidos. Por favor, use mais filtros para refinar sua busca.".replace(",", "."))
                        
                self.root.after(0, update_ui_incremental)
            except Exception as e:
                self.root.after(0, lambda e=e: messagebox.showerror("Erro", f"Erro na busca:\n{e}"))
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

    def download_selecionados(self):
        selecionados = self.tree.selection()
        caminhos = [self.tree.item(i)["values"][0] for i in selecionados]
        self._fazer_download(caminhos)

    def download_todos(self):
        todos = self.tree.get_children()
        caminhos = [self.tree.item(i)["values"][0] for i in todos]
        self._fazer_download(caminhos)

    def _update_dl_ui(self, current, total, nome):
        self.dl_progress["value"] = current
        self.dl_label["text"] = f"Baixando {current}/{total}: {nome}"

    def _fazer_download(self, caminhos):
        if not caminhos:
            messagebox.showwarning("Aviso", "Nenhum arquivo selecionado ou listado para download.")
            return
            
        pasta_destino = filedialog.askdirectory(title="Selecione a pasta para salvar os arquivos")
        if not pasta_destino:
            return # Usuário cancelou a seleção
            
        self.dl_frame.pack(fill="x", pady=5)
        self.dl_progress["maximum"] = len(caminhos)
        self.dl_progress["value"] = 0
        self.dl_label["text"] = "Iniciando download..."
            
        def update_progress(current, total, nome):
            self.root.after(0, lambda: self._update_dl_ui(current, total, nome))
            
        def run_dl():
            try:
                from download import download_files
                download_files(self.cfg, caminhos, pasta_destino, progress_cb=update_progress)
                self.root.after(0, lambda: messagebox.showinfo("Download", f"{len(caminhos)} arquivo(s) baixado(s) com sucesso em:\n{pasta_destino}"))
            except Exception as e:
                self.root.after(0, lambda e=e: messagebox.showerror("Erro", f"Falha no download:\n{e}"))
            finally:
                self.root.after(0, self.dl_frame.pack_forget)
                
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
            selected = self.tree.selection()
            if not selected:
                messagebox.showwarning("Seleção", "Nenhum arquivo selecionado.")
                return
            caminhos = [self.tree.item(i)['values'][0] for i in selected]
            df_subset = self.last_search_df[self.last_search_df['caminho'].isin(caminhos)]
        else:
            caminhos = self.last_search_df['caminho'].tolist()
            df_subset = self.last_search_df

        if not caminhos: return

        pasta_destino = filedialog.askdirectory(title="Selecione onde salvar e unir os arquivos")
        if not pasta_destino: return

        self.dl_progress["value"] = 0
        self.dl_frame.pack(fill="x", pady=5)
        
        def update_progress(atual, total, nome):
            pct = (atual / total) * 100
            self.root.after(0, lambda: self.dl_progress.configure(value=pct))
            self.root.after(0, lambda: self.dl_label.configure(text=f"Baixando {atual}/{total}: {nome}"))

        def run_dl_and_merge():
            try:
                from download import download_files
                from merger import process_merge
                
                # 1. Download
                download_files(self.cfg, caminhos, pasta_destino, progress_cb=update_progress)
                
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
                self.root.after(0, self.dl_frame.pack_forget)

        threading.Thread(target=run_dl_and_merge, daemon=True).start()
