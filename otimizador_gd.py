
import ctypes
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

APP_NAME = "Otimizador GD Tecnologia"
SUPPORT_PHONE = "(94) 9 9111-8291"
SUPPORT_EMAIL = "contato@grupodeltatecnologia.com.br"

# Segurança: arquivos alterados recentemente são preservados.
MIN_FILE_AGE_HOURS = 24


def resource_path(relative_path: str) -> str:
    """Retorna o caminho correto tanto no Python quanto no executável PyInstaller."""
    try:
        base_path = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    except Exception:
        base_path = Path(__file__).resolve().parent
    return str(base_path / relative_path)


def format_bytes(value: int) -> str:
    size = float(max(0, value))
    units = ["B", "KB", "MB", "GB", "TB"]
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def is_old_enough(path: Path) -> bool:
    """Evita remover arquivos que podem estar em uso pelo Windows ou por aplicativos."""
    try:
        age_seconds = time.time() - path.stat().st_mtime
        return age_seconds >= MIN_FILE_AGE_HOURS * 3600
    except OSError:
        return False


def safe_remove_file(path: Path) -> tuple[int, bool]:
    """Remove um arquivo comum e retorna (bytes_liberados, sucesso)."""
    try:
        if path.is_symlink():
            # Remove apenas o link, nunca segue para outro local.
            path.unlink(missing_ok=True)
            return 0, True

        if not path.is_file() or not is_old_enough(path):
            return 0, False

        size = path.stat().st_size
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass
        path.unlink()
        return size, True
    except (OSError, PermissionError):
        return 0, False


def safe_clean_directory(directory: Path, log_callback) -> tuple[int, int, int]:
    """
    Limpa somente o conteúdo do diretório informado.
    Não remove o diretório raiz e não segue links simbólicos.
    """
    freed = 0
    removed = 0
    skipped = 0

    if not directory.exists() or not directory.is_dir():
        log_callback(f"Local não encontrado: {directory}")
        return freed, removed, skipped

    log_callback(f"Limpando: {directory}")

    try:
        entries = list(directory.iterdir())
    except (OSError, PermissionError):
        log_callback("  Sem permissão para acessar este local.")
        return freed, removed, skipped + 1

    for entry in entries:
        try:
            if entry.is_symlink():
                entry.unlink(missing_ok=True)
                removed += 1
                continue

            if entry.is_file():
                size, ok = safe_remove_file(entry)
                if ok:
                    freed += size
                    removed += 1
                else:
                    skipped += 1
                continue

            if entry.is_dir():
                # Só remove a pasta se todo o seu conteúdo elegível puder ser processado.
                sub_freed, sub_removed, sub_skipped = safe_clean_directory(entry, lambda _: None)
                freed += sub_freed
                removed += sub_removed
                skipped += sub_skipped
                try:
                    if not any(entry.iterdir()):
                        entry.rmdir()
                        removed += 1
                except (OSError, PermissionError):
                    skipped += 1
        except (OSError, PermissionError):
            skipped += 1

    return freed, removed, skipped


def clean_thumbnail_cache(log_callback) -> tuple[int, int, int]:
    """Remove apenas caches de miniaturas do Windows. Eles são recriados automaticamente."""
    explorer_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Explorer"
    freed = removed = skipped = 0

    if not explorer_dir.exists():
        log_callback("Cache de miniaturas não encontrado.")
        return freed, removed, skipped

    log_callback(f"Limpando cache de miniaturas: {explorer_dir}")
    patterns = ("thumbcache_*.db", "iconcache_*.db")

    for pattern in patterns:
        for item in explorer_dir.glob(pattern):
            size, ok = safe_remove_file(item)
            if ok:
                freed += size
                removed += 1
            else:
                skipped += 1

    return freed, removed, skipped


def empty_recycle_bin(log_callback) -> tuple[int, int, int]:
    """
    Esvazia a Lixeira do Windows usando a API oficial do sistema.
    O Windows não informa com precisão o tamanho liberado por esta chamada,
    portanto o retorno de bytes é zero.
    """
    if os.name != "nt":
        log_callback("Limpeza da Lixeira disponível apenas no Windows.")
        return 0, 0, 1

    log_callback("Esvaziando a Lixeira do Windows...")

    # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
    flags = 0x00000001 | 0x00000002 | 0x00000004

    try:
        result = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)

        if result == 0:
            log_callback("  Lixeira esvaziada com sucesso.")
            return 0, 1, 0

        # Alguns códigos indicam Lixeira vazia ou operação sem itens removíveis.
        log_callback(f"  A Lixeira não pôde ser totalmente esvaziada. Código: {result}")
        return 0, 0, 1
    except Exception as exc:
        log_callback(f"  Erro ao esvaziar a Lixeira: {exc}")
        return 0, 0, 1


class CleanerApp(tk.Tk):
    BG = "#F7F9FC"
    CARD = "#FFFFFF"
    PRIMARY = "#1E55A5"
    PRIMARY_DARK = "#133D7A"
    ACCENT = "#3A80E6"
    TEXT = "#172033"
    MUTED = "#657089"
    SUCCESS = "#18794E"
    BORDER = "#E2E7F0"

    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("760x680")
        self.minsize(720, 640)
        self.configure(bg=self.BG)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        try:
            self.iconbitmap(resource_path("icone_gd.ico"))
        except Exception:
            pass

        self.cleaning = False
        self.total_freed = 0
        self.total_removed = 0
        self.total_skipped = 0

        self._configure_styles()
        self._build_ui()
        self._center_window()

    def _configure_styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "GD.Horizontal.TProgressbar",
            troughcolor="#E9EEF7",
            background=self.ACCENT,
            bordercolor="#E9EEF7",
            lightcolor=self.ACCENT,
            darkcolor=self.ACCENT,
            thickness=12,
        )

    def _center_window(self):
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() - width) // 2
        y = (self.winfo_screenheight() - height) // 2
        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")

    def _build_ui(self):
        main = tk.Frame(self, bg=self.BG)
        main.pack(fill="both", expand=True, padx=34, pady=24)

        # Cabeçalho
        header = tk.Frame(main, bg=self.BG)
        header.pack(fill="x")

        try:
            self.logo_image = tk.PhotoImage(file=resource_path("logo_gd.png"))
            max_width, max_height = 250, 145
            scale = max(
                1,
                (self.logo_image.width() + max_width - 1) // max_width,
                (self.logo_image.height() + max_height - 1) // max_height,
            )
            if scale > 1:
                self.logo_image = self.logo_image.subsample(scale, scale)
            tk.Label(header, image=self.logo_image, bg=self.BG).pack()
        except Exception:
            tk.Label(
                header,
                text="GD Tecnologia & Marketing",
                font=("Segoe UI Semibold", 24),
                fg=self.PRIMARY,
                bg=self.BG,
            ).pack()

        tk.Label(
            header,
            text="Limpeza segura do Windows",
            font=("Segoe UI Semibold", 22),
            fg=self.TEXT,
            bg=self.BG,
        ).pack(pady=(8, 2))

        tk.Label(
            header,
            text="Remove apenas arquivos temporários e caches recriáveis, sem apagar documentos pessoais.",
            font=("Segoe UI", 10),
            fg=self.MUTED,
            bg=self.BG,
        ).pack()

        # Cartão principal
        card = tk.Frame(
            main,
            bg=self.CARD,
            highlightbackground=self.BORDER,
            highlightthickness=1,
            bd=0,
        )
        card.pack(fill="both", expand=True, pady=(20, 16))

        card_inner = tk.Frame(card, bg=self.CARD)
        card_inner.pack(fill="both", expand=True, padx=24, pady=22)

        self.status_label = tk.Label(
            card_inner,
            text="Pronto para iniciar",
            font=("Segoe UI Semibold", 14),
            fg=self.TEXT,
            bg=self.CARD,
            anchor="w",
        )
        self.status_label.pack(fill="x")

        self.detail_label = tk.Label(
            card_inner,
            text="Serão limpos: temporários do usuário, temporários do Windows, cache de miniaturas e Lixeira.",
            font=("Segoe UI", 9),
            fg=self.MUTED,
            bg=self.CARD,
            justify="left",
            anchor="w",
            wraplength=650,
        )
        self.detail_label.pack(fill="x", pady=(4, 14))

        self.progress = ttk.Progressbar(
            card_inner,
            style="GD.Horizontal.TProgressbar",
            mode="determinate",
            maximum=100,
            value=0,
        )
        self.progress.pack(fill="x", pady=(0, 15))

        log_frame = tk.Frame(
            card_inner,
            bg="#F9FBFE",
            highlightbackground=self.BORDER,
            highlightthickness=1,
        )
        log_frame.pack(fill="both", expand=True)

        self.log_text = tk.Text(
            log_frame,
            height=11,
            bg="#F9FBFE",
            fg=self.TEXT,
            font=("Consolas", 9),
            relief="flat",
            borderwidth=0,
            wrap="word",
            padx=12,
            pady=10,
            state="disabled",
        )
        scrollbar = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.start_button = tk.Button(
            card_inner,
            text="INICIAR LIMPEZA",
            command=self.start_cleaning,
            font=("Segoe UI Semibold", 12),
            fg="white",
            bg=self.PRIMARY,
            activeforeground="white",
            activebackground=self.PRIMARY_DARK,
            relief="flat",
            bd=0,
            cursor="hand2",
            padx=24,
            pady=12,
        )
        self.start_button.pack(fill="x", pady=(18, 0))

        # Rodapé de suporte
        footer = tk.Frame(main, bg=self.BG)
        footer.pack(fill="x")

        tk.Label(
            footer,
            text=f"Suporte: {SUPPORT_PHONE}  •  {SUPPORT_EMAIL}",
            font=("Segoe UI", 9),
            fg=self.MUTED,
            bg=self.BG,
        ).pack()

        tk.Label(
            footer,
            text=f"Proteção ativa: arquivos modificados nas últimas {MIN_FILE_AGE_HOURS} horas não são removidos.",
            font=("Segoe UI", 8),
            fg=self.MUTED,
            bg=self.BG,
        ).pack(pady=(3, 0))

    def append_log(self, message: str):
        def update():
            self.log_text.configure(state="normal")
            self.log_text.insert("end", message + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
        self.after(0, update)

    def set_progress(self, value: int, status: str):
        def update():
            self.progress["value"] = value
            self.status_label.configure(text=status)
        self.after(0, update)

    def start_cleaning(self):
        if self.cleaning:
            return

        self.cleaning = True
        self.total_freed = 0
        self.total_removed = 0
        self.total_skipped = 0

        self.start_button.configure(state="disabled", text="LIMPANDO...")
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self.progress["value"] = 0

        threading.Thread(target=self._clean_worker, daemon=True).start()

    def _clean_worker(self):
        try:
            self.append_log("Iniciando limpeza segura...")
            self.append_log(f"Arquivos recentes (menos de {MIN_FILE_AGE_HOURS}h) serão preservados.")
            self.append_log("")

            targets = [
                ("Temporários do usuário", Path(tempfile.gettempdir())),
                ("Temporários do Windows", Path(os.environ.get("WINDIR", r"C:\Windows")) / "Temp"),
            ]

            total_steps = len(targets) + 2
            current_step = 0

            for name, target in targets:
                current_step += 1
                progress = int((current_step - 1) / total_steps * 100)
                self.set_progress(progress, f"Limpando {name}...")
                self.append_log(f"[{current_step}/{total_steps}] {name}")

                freed, removed, skipped = safe_clean_directory(target, self.append_log)
                self.total_freed += freed
                self.total_removed += removed
                self.total_skipped += skipped

                self.append_log(
                    f"  Concluído: {format_bytes(freed)} liberados, "
                    f"{removed} itens removidos, {skipped} preservados/ignorados."
                )
                self.append_log("")

            current_step += 1
            self.set_progress(60, "Limpando cache de miniaturas...")
            self.append_log(f"[{current_step}/{total_steps}] Cache de miniaturas do Windows")

            freed, removed, skipped = clean_thumbnail_cache(self.append_log)
            self.total_freed += freed
            self.total_removed += removed
            self.total_skipped += skipped

            self.append_log(
                f"  Concluído: {format_bytes(freed)} liberados, "
                f"{removed} itens removidos, {skipped} preservados/ignorados."
            )
            self.append_log("")

            current_step += 1
            self.set_progress(85, "Esvaziando a Lixeira...")
            self.append_log(f"[{current_step}/{total_steps}] Lixeira do Windows")

            freed, removed, skipped = empty_recycle_bin(self.append_log)
            self.total_freed += freed
            self.total_removed += removed
            self.total_skipped += skipped

            self.append_log(
                f"  Concluído: {removed} operação concluída, "
                f"{skipped} ocorrência(s) ignorada(s)."
            )
            self.append_log("")
            self.append_log("=" * 58)
            self.append_log(f"Espaço liberado: {format_bytes(self.total_freed)}")
            self.append_log(f"Itens removidos: {self.total_removed}")
            self.append_log(f"Itens preservados ou bloqueados: {self.total_skipped}")

            self.set_progress(100, "Limpeza concluída com segurança")
            self.after(0, self._finish_cleaning)

        except Exception as exc:
            self.append_log(f"Erro inesperado: {exc}")
            self.after(0, lambda: self._finish_cleaning(error=str(exc)))

    def _finish_cleaning(self, error: str | None = None):
        self.cleaning = False
        self.start_button.configure(state="normal", text="INICIAR NOVA LIMPEZA")

        if error:
            self.status_label.configure(text="A limpeza foi interrompida")
            messagebox.showerror(
                APP_NAME,
                "Ocorreu um erro durante a limpeza.\n\n"
                "Nenhum documento pessoal foi selecionado para exclusão.\n\n"
                f"Detalhes: {error}",
            )
        else:
            messagebox.showinfo(
                APP_NAME,
                "Limpeza concluída!\n\n"
                f"Espaço liberado: {format_bytes(self.total_freed)}\n"
                f"Itens removidos: {self.total_removed}\n"
                f"Itens preservados ou bloqueados: {self.total_skipped}",
            )

    def on_close(self):
        if self.cleaning:
            close = messagebox.askyesno(
                APP_NAME,
                "A limpeza ainda está em andamento. Deseja fechar o programa mesmo assim?",
            )
            if not close:
                return
        self.destroy()


if __name__ == "__main__":
    app = CleanerApp()
    app.mainloop()
