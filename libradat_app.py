import sqlite3
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from datetime import datetime, timedelta
import os
import csv
import json
import platform
import re
import tempfile
import ctypes
from PIL import Image, ImageTk, ImageDraw, ImageFont
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
import hashlib
import secrets
import base64
import logging
import time
import shutil
import io
import subprocess
import sys
import urllib.parse
import urllib.request
import ssl
try:
    import certifi
except ImportError:
    certifi = None
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from libradat_i18n import (
    apply_modern_ttk_theme, get_language, install_tk_hooks,
    set_language, translate as tr, translate_widget_tree,
)

install_tk_hooks()

                                                                      
                                                                        
                                                                     
                                                                         
                  
                                                                          
                                                                       
                                                                    
                                                                      
                                                                     
import libradat_gdrive
from libradat_gdrive import (
    GDriveBackupManager, GDriveExplorerWindow,
    GDriveFolderPickerWindow, GDRIVE_LIBS_OK, GDRIVE_FOLDER_NAME,
)
from libradat_theme import (
    UI_BORDO, UI_BORDO_DARK, UI_BG, UI_ACCENT, UI_GOLD, UI_TEXT,
    UI_GREEN, UI_GREEN_DARK, UI_BLUE, UI_BLUE_DARK, UI_GRAY, UI_GRAY_DARK,
    UI_RED, UI_RED_DARK, MIME_FOLDER, MIME_XLSX, MIME_XLS, MIME_GSHEET,
)

def _write_file_restricted(path: str, content: str, encoding: str = "utf-8"):
    """Escribe un archivo sensible (credenciales, tokens, usuarios) de forma
    atómica (tmp + replace) e intenta restringir su lectura al usuario
    dueño del proceso.

    - POSIX (Linux/Mac): aplica chmod 600 (rw-------), lo cual SÍ aísla el
      archivo de otras cuentas del sistema a nivel de kernel.
    - Windows: os.chmod solo controla el bit de solo-lectura de FAT/NTFS
      heredado, NO es una ACL real y NO aísla el archivo de otros usuarios.
      Por eso aquí además se invoca 'icacls' para reemplazar la ACL del
      archivo y dejar acceso únicamente al usuario actual (y a
      Administradores, requerido por Windows para gestión del sistema),
      quitando la herencia de permisos de la carpeta contenedora.

    Todo el bloque de permisos es "best effort": si el sistema de archivos
    no soporta la operación (ej. una carpeta compartida en red con ACLs
    gestionadas por el dominio), el guardado del archivo NO debe fallar
    por eso; solo se registra en el log de errores para que un admin lo
    revise si el endurecimiento no se pudo aplicar.
    """
    tmp = path + ".tmp"
    with open(tmp, 'w', encoding=encoding) as f:
        f.write(content)

    try:
        os.chmod(tmp, 0o600)
    except Exception:
        pass

    if platform.system() == "Windows":
        try:
            _current_user = os.environ.get("USERNAME") or ""
            _domain = os.environ.get("USERDOMAIN") or ""
            _principal = f"{_domain}\\{_current_user}" if _domain else _current_user
            if _principal.strip("\\"):
                subprocess.run(
                    ["icacls", tmp, "/inheritance:r"],
                    capture_output=True, timeout=10, check=False
                )
                subprocess.run(
                    ["icacls", tmp, "/grant:r", f"{_principal}:F", "/grant:r", "*S-1-5-32-544:F"],
                    capture_output=True, timeout=10, check=False
                )
        except Exception as e:
            try:
                logging.getLogger("libradat.audit").warning(
                    f"No se pudo aplicar ACL restrictiva de Windows a {tmp}: {e}"
                )
            except Exception:
                pass

    os.replace(tmp, path)


def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)

                                               
APP_VERSION = "lib-1.0.1.pre"

                        
LOGO_FILE = "logo.png"
LOGO2_FILE = "logo2.png"
ICON_FILE = "icono.ico"
USERS_FILE = "users.json"
BACKUPS_DIR    = "backups"
AUTO_BACKUPS_DIR = "auto_backups"

                                                 
STAGE1_ATTEMPTS    = 3
STAGE1_LOCKOUT     = 600
STAGE2_ATTEMPTS    = 6
SESSION_TIMEOUT    = 1800
PBKDF2_ITERATIONS  = 260_000
AUDIT_LOG_PATH     = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit.log")

                             
audit_logger = logging.getLogger("libradat.audit")
audit_logger.setLevel(logging.INFO)
if not audit_logger.handlers:
    _fh = logging.FileHandler(AUDIT_LOG_PATH, encoding="utf-8")
    _fh.setFormatter(logging.Formatter("%(asctime)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
    audit_logger.addHandler(_fh)

def audit(action: str, user: str = "-", detail: str = ""):
    audit_logger.info(f"{action:30s} | usuario={user:20s} | {detail}")                                                                   
                                                                
if getattr(sys, 'frozen', False):
    SCRIPT_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

def _dir_is_writable(path: str) -> bool:
    """Prueba real de escritura (no solo permisos aparentes): crea y borra
    un archivo temporal. Esto es necesario porque en Windows (sobre todo
    Windows 11, con UAC/Smart App Control/antivirus más estrictos) una
    carpeta puede *verse* accesible y aun así rechazar la escritura real,
    típicamente cuando el .exe vive dentro de 'Program Files' o similar."""
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, f".write_test_{os.getpid()}.tmp")
        with open(probe, 'w') as _f:
            _f.write("ok")
        os.remove(probe)
        return True
    except Exception:
        return False
                                                                          
if _dir_is_writable(SCRIPT_DIR):
    DATA_DIR = SCRIPT_DIR
else:
    if platform.system() == "Windows":
        _local_appdata = os.environ.get('LOCALAPPDATA') or os.path.expanduser(r'~\AppData\Local')
        DATA_DIR = os.path.join(_local_appdata, "Libradat")
    else:
        DATA_DIR = os.path.join(os.path.expanduser("~"), ".libradat")
    os.makedirs(DATA_DIR, exist_ok=True)
    print(f"Aviso: '{SCRIPT_DIR}' no es escribible; usando '{DATA_DIR}' para datos de la app.")

                                                                               
                                                                              
                                                                              
                                                                          
                                                                             
                                                                            
                                                                            
LOGO_PATH = os.path.join(DATA_DIR, LOGO_FILE)
LOGO2_PATH = os.path.join(DATA_DIR, LOGO2_FILE)
ICON_PATH = resource_path(ICON_FILE)
USERS_PATH = os.path.join(DATA_DIR, USERS_FILE)
BACKUPS_PATH    = os.path.join(DATA_DIR, BACKUPS_DIR)
AUTO_BACKUPS_PATH = os.path.join(DATA_DIR, AUTO_BACKUPS_DIR)
CONFIG_FILE = "libradat_config.json"
CONFIG_PATH = os.path.join(DATA_DIR, CONFIG_FILE)
LIBRARY_DB_PATH = os.path.join(DATA_DIR, "library.db")

                                                                   
                                                                         
                                                                     
                                                                         
                                                                          
                                                                           
                                                         
                                                                         
                                                                          
                                          
                                                                
                                                                     
                                                                       
                                                     
                                                                             
                                                                       
                                                                           
                                                                             
                                                          
ERROR_LOG_PATH = os.path.join(DATA_DIR, "error.log")

CONFIG_DEFAULTS = {
    "language":           "es",
    "library_name":       "",
    "institution_short":  "",
    "institution_full":   "",
    "logo_path":          "",
    "logo2_path":         "",
                                                                            
                                                                        
                                                                          
                                                                            
                                                                        
                           
    "inventory_limit_mode":  "variable",                        
    "inventory_limit_value": 0,
                                                                      
                                                                    
                                                                       
    "backup_destination":    "local",                                  
    "gdrive_folder_id":      "",                                                           
    "gdrive_account_email":  "",                                                           
    "gdrive_reminder_dismissed": False,
    "skip_upload_reports_prompt": False,
    "upload_reports_last_choice": True,
}

def load_config() -> dict:
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as _f:
                data = json.load(_f)
                                                    
            for k, v in CONFIG_DEFAULTS.items():
                data.setdefault(k, v)
            return data
        except Exception:
            pass
    return dict(CONFIG_DEFAULTS)

def save_config(cfg: dict):
    with open(CONFIG_PATH, 'w', encoding='utf-8') as _f:
        json.dump(cfg, _f, ensure_ascii=False, indent=2)

def config_is_done() -> bool:
    """Devuelve True si el wizard ya fue completado al menos una vez."""
    return os.path.exists(CONFIG_PATH)


                                                                          
                                                                        
                                                                     
libradat_gdrive.init(
    data_dir=DATA_DIR,
    audit_func=audit,
    write_file_restricted_func=_write_file_restricted,
    load_config_func=load_config,
    save_config_func=save_config,
)


                                 
for path in [BACKUPS_PATH, AUTO_BACKUPS_PATH]:
    if not os.path.exists(path):
        os.makedirs(path)


def checkpoint_wal_for_backup(db_path: str):
    """Con journal_mode=WAL, los cambios recientes pueden vivir todavía en el
    archivo <db_path>-wal en vez del archivo .db principal. Antes de copiar
    el .db con shutil.copy2 (que NO copia el -wal), hay que forzar un
    checkpoint para que todo quede consolidado en el archivo principal.
    Abre una conexión corta y propia para no interferir con la conexión
    activa de la UI; esto es seguro en WAL porque admite varios lectores
    y un escritor de forma simultánea."""
    try:
        if not os.path.exists(db_path):
            return
        conn = sqlite3.connect(db_path, timeout=10)
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            conn.close()
    except Exception as e:
        print(f"Aviso: no se pudo hacer checkpoint de WAL antes del respaldo: {e}")


                                                                             
BOOK_FIELDS = [
    ('ejemplares',     'Ejemplares',        False),
    ('adquisicion',    'No. Adquisición',   False),
    ('author_letter',  'Letra de autor',    False),
    ('author_number',  'Número de autor',   False),
    ('dewey_code',     'Código Dewey',      False),
    ('titulo',         'Título',            True),
    ('autor',          'Autor',             True),
    ('isbn',           'ISBN',              False),
    ('anio',           'Año',               False),
    ('editorial',      'Editorial',         False),
    ('tamano',         'Tamaño',            False),
    ('paginas',        'Páginas',           False),
]

class ExcelImportPreviewWindow:

    def __init__(self, parent, excel_path, excel_name, app_ref):
        self.parent = parent
        self.excel_path = excel_path
        self.app_ref = app_ref                                                        

        try:
            self.wb = openpyxl.load_workbook(excel_path, data_only=True, read_only=True)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir el Excel: {e}", parent=parent)
            return

        self.win = tk.Toplevel(parent)
        self.win.title(f"📥 Importar libros — {excel_name}")
        self.win.geometry("820x600")
        self.win.minsize(700, 480)
        self.win.transient(parent)
        self.win.grab_set()
        self.win.configure(bg=UI_BG)
        self.win.update_idletasks()
        self.win.geometry(f"+{(self.win.winfo_screenwidth()-820)//2}+{(self.win.winfo_screenheight()-600)//2}")

        self.mapping_vars = {}                                                        
        self._build_ui()
        self._load_sheet(self.wb.sheetnames[0])

    def _build_ui(self):
        header = tk.Frame(self.win, bg=UI_BORDO, height=56)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="📥 Importar libros desde Excel", font=('Arial', 13, 'bold'),
                 bg=UI_BORDO, fg=UI_BG).pack(padx=16, pady=10, anchor='w')

        sheet_bar = tk.Frame(self.win, bg=UI_BG)
        sheet_bar.pack(fill='x', padx=16, pady=(12, 4))
        tk.Label(sheet_bar, text="Hoja:", font=('Arial', 9, 'bold'), bg=UI_BG, fg=UI_TEXT).pack(side='left')
        self.sheet_var = tk.StringVar(value=self.wb.sheetnames[0])
        sheet_combo = ttk.Combobox(sheet_bar, textvariable=self.sheet_var, values=self.wb.sheetnames,
                                    state='readonly', width=30)
        sheet_combo.pack(side='left', padx=8)
        sheet_combo.bind('<<ComboboxSelected>>', lambda e: self._load_sheet(self.sheet_var.get()))

        self.rows_status = tk.StringVar(value="")
        tk.Label(sheet_bar, textvariable=self.rows_status, font=('Arial', 8), bg=UI_BG, fg=UI_GRAY).pack(side='right')

        notebook = ttk.Notebook(self.win)
        notebook.pack(fill='both', expand=True, padx=16, pady=8)

        self.map_tab = tk.Frame(notebook, bg=UI_BG)
        self.preview_tab = tk.Frame(notebook, bg=UI_BG)
        notebook.add(self.map_tab, text="  Mapeo de columnas  ")
        notebook.add(self.preview_tab, text="  Vista previa  ")

        tk.Label(self.map_tab, text="Indica qué columna del Excel corresponde a cada campo. "
                                     "Título y Autor son obligatorios.",
                 font=('Arial', 8), bg=UI_BG, fg=UI_GRAY, wraplength=740, justify='left').pack(
            anchor='w', pady=(10, 10), padx=6)

        grid = tk.Frame(self.map_tab, bg=UI_BG)
        grid.pack(fill='both', expand=True, padx=6)
        self.combo_widgets = {}
        for row_i, (field_key, label, required) in enumerate(BOOK_FIELDS):
            r, c = divmod(row_i, 2)
            cell = tk.Frame(grid, bg=UI_BG)
            cell.grid(row=r, column=c, sticky='w', padx=10, pady=6)
            text = label + (" *" if required else "")
            tk.Label(cell, text=text, font=('Arial', 9, 'bold' if required else 'normal'),
                     bg=UI_BG, fg=UI_BORDO if required else UI_TEXT, width=16, anchor='w').pack(side='left')
            var = tk.StringVar(value="(no importar)")
            combo = ttk.Combobox(cell, textvariable=var, state='readonly', width=26)
            combo.pack(side='left', padx=4)
            self.mapping_vars[field_key] = var
            self.combo_widgets[field_key] = combo

        preview_frame = tk.Frame(self.preview_tab, bg=UI_BG)
        preview_frame.pack(fill='both', expand=True, pady=10)
        self.preview_tree = ttk.Treeview(preview_frame, show='headings', height=14)
        pv_scroll_y = ttk.Scrollbar(preview_frame, orient='vertical', command=self.preview_tree.yview)
        pv_scroll_x = ttk.Scrollbar(preview_frame, orient='horizontal', command=self.preview_tree.xview)
        self.preview_tree.configure(yscrollcommand=pv_scroll_y.set, xscrollcommand=pv_scroll_x.set)
        self.preview_tree.grid(row=0, column=0, sticky='nsew')
        pv_scroll_y.grid(row=0, column=1, sticky='ns')
        pv_scroll_x.grid(row=1, column=0, sticky='ew')
        preview_frame.grid_rowconfigure(0, weight=1)
        preview_frame.grid_columnconfigure(0, weight=1)

        footer = tk.Frame(self.win, bg=UI_BG)
        footer.pack(fill='x', padx=16, pady=(4, 14))

        self.progress = ttk.Progressbar(footer, mode='determinate')
        self.progress.pack(fill='x', pady=(0, 8))

        self.result_var = tk.StringVar(value="")
        tk.Label(footer, textvariable=self.result_var, font=('Arial', 9), bg=UI_BG, fg=UI_TEXT).pack(anchor='w')

        btns = tk.Frame(footer, bg=UI_BG)
        btns.pack(fill='x', pady=(8, 0))
        self.import_btn = tk.Button(
            btns, text="✅ Importar libros", font=('Arial', 10, 'bold'),
            bg=UI_GREEN, fg='white', bd=0, padx=16, pady=8,
            activebackground=UI_GREEN_DARK, cursor='hand2',
            command=self._do_import
        )
        self.import_btn.pack(side='left')
        tk.Button(btns, text="Cancelar", font=('Arial', 10), bg=UI_GRAY, fg='white',
                  bd=0, padx=16, pady=8, activebackground=UI_GRAY_DARK, cursor='hand2',
                  command=self.win.destroy).pack(side='right')

    def _load_sheet(self, sheet_name):
        ws = self.wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            messagebox.showwarning("Hoja vacía", "Esta hoja no tiene datos.", parent=self.win)
            return

        self.headers = [str(h).strip() if h is not None else f"Columna {i+1}" for i, h in enumerate(rows[0])]
        self.data_rows = [r for r in rows[1:] if any(cell not in (None, '') for cell in r)]
        self.rows_status.set(f"{len(self.data_rows)} fila(s) de datos detectadas")

        options = ["(no importar)"] + self.headers
        for field_key, combo in self.combo_widgets.items():
            combo.configure(values=options)

        self._autodetect_mapping()
        self._render_preview()

    def _autodetect_mapping(self):
        synonyms = {
            'ejemplares': ['ejemplares', 'cantidad', 'existencias'],
            'adquisicion': ['adquisicion', 'adquisición', 'no. adquisicion', 'no adquisicion', 'folio'],
            'author_letter': ['letra autor', 'letra de autor', 'letra'],
            'author_number': ['numero autor', 'número de autor', 'num autor'],
            'dewey_code': ['dewey', 'codigo dewey', 'código dewey', 'clasificacion'],
            'titulo': ['titulo', 'título', 'nombre del libro'],
            'autor': ['autor', 'autores'],
            'isbn': ['isbn'],
            'anio': ['anio', 'año', 'ano', 'year'],
            'editorial': ['editorial'],
            'tamano': ['tamano', 'tamaño'],
            'paginas': ['paginas', 'páginas', 'pags'],
        }
        headers_lower = {h.lower(): h for h in self.headers}
        for field_key, keys in synonyms.items():
            for k in keys:
                if k in headers_lower:
                    self.mapping_vars[field_key].set(headers_lower[k])
                    break

    def _render_preview(self):
        self.preview_tree.delete(*self.preview_tree.get_children())
        self.preview_tree['columns'] = self.headers
        for h in self.headers:
            self.preview_tree.heading(h, text=h)
            self.preview_tree.column(h, width=120, anchor='w')
        for row in self.data_rows[:50]:
            values = [('' if v is None else v) for v in row]
            self.preview_tree.insert('', 'end', values=values)

    def _do_import(self):
        col_index = {h: i for i, h in enumerate(self.headers)}
        mapping = {}
        for field_key, var in self.mapping_vars.items():
            chosen = var.get()
            if chosen and chosen != "(no importar)":
                mapping[field_key] = col_index[chosen]

        if 'titulo' not in mapping or 'autor' not in mapping:
            messagebox.showwarning(
                "Faltan campos obligatorios",
                "Debes mapear al menos las columnas de Título y Autor.",
                parent=self.win
            )
            return

        if not messagebox.askyesno(
            "Confirmar importación",
            f"Se importarán {len(self.data_rows)} libro(s) a la biblioteca.\n\n"
            "Esta acción no se puede deshacer automáticamente (tendrías que "
            "borrar los libros uno por uno). ¿Continuar?",
            parent=self.win
        ):
            return

        db = getattr(self.app_ref, 'db', None)
        if db is None:
            messagebox.showerror("Error", "No se encontró la base de datos de la aplicación.", parent=self.win)
            return

        self.progress.configure(maximum=len(self.data_rows), value=0)
        self.import_btn.configure(state='disabled')

        ok_count = 0
        fail_count = 0
        errors = []

        for i, row in enumerate(self.data_rows, start=1):
            def cell(field, cast=str, default=None):
                if field not in mapping:
                    return default
                val = row[mapping[field]]
                if val is None or val == '':
                    return default
                try:
                    return cast(val)
                except Exception:
                    return default

            titulo = cell('titulo', default='')
            autor = cell('autor', default='')
            if not str(titulo).strip() or not str(autor).strip():
                fail_count += 1
                errors.append(f"Fila {i+1}: falta título o autor")
                self.progress['value'] = i
                self.win.update_idletasks()
                continue

            try:
                success = db.add_book(
                    ejemplares=cell('ejemplares', parse_ejemplares_importado, 1),
                    adquisicion=cell('adquisicion', lambda v: limpiar_adquisicion_importada(str(v)), ''),
                    author_letter=cell('author_letter', str, ''),
                    author_number=cell('author_number', str, ''),
                    dewey_code=cell('dewey_code', str, ''),
                    titulo=str(titulo).strip(),
                    autor=str(autor).strip(),
                    isbn=cell('isbn', str, ''),
                    anio=cell('anio', str, ''),
                    editorial=cell('editorial', str, None),
                    tamano=cell('tamano', str, None),
                    paginas=cell('paginas', int, None),
                )
                if success:
                    ok_count += 1
                else:
                    fail_count += 1
                    errors.append(f"Fila {i+1}: la base de datos rechazó el registro")
            except Exception as e:
                fail_count += 1
                errors.append(f"Fila {i+1}: {e}")

            self.progress['value'] = i
            if i % 5 == 0 or i == len(self.data_rows):
                self.result_var.set(f"Importando... {i}/{len(self.data_rows)}")
                self.win.update_idletasks()

        self.import_btn.configure(state='normal')
        summary = f"✅ {ok_count} libro(s) importado(s).  ⛔ {fail_count} con error."
        self.result_var.set(summary)

        if hasattr(self.app_ref, 'refresh_books_table'):
            try:
                self.app_ref.refresh_books_table()
            except Exception:
                pass

        detail = ""
        if errors:
            detail = "\n\nPrimeros errores:\n" + "\n".join(errors[:10])
        messagebox.showinfo("Importación terminada", summary + detail, parent=self.win)

                                                                          
                                                                        
libradat_gdrive._ExcelImportPreviewWindow_cls = ExcelImportPreviewWindow


class ImportIssuesTableWindow:
    def __init__(self, parent, filas_observadas, duplicados_info, filas_sin_titulo=None):
        self.result = None
        self.incluir_sin_titulo = False
        self.filas_observadas = filas_observadas or []
        self.duplicados_info = duplicados_info or {}
        self.filas_sin_titulo = filas_sin_titulo or []

        self.win = tk.Toplevel(parent)
        self.win.title("Revisión de importación")
        self.win.geometry("900x600")
        self.win.configure(bg=UI_BG)
        self.win.transient(parent)
        self.win.grab_set()
        self.win.update_idletasks()
        self.win.geometry(f"+{(self.win.winfo_screenwidth()-900)//2}+{(self.win.winfo_screenheight()-600)//2}")
        self.win.protocol("WM_DELETE_WINDOW", self._cancel)

        header = tk.Frame(self.win, bg=UI_BORDO)
        header.pack(fill='x')
        total_obs = len(self.filas_observadas)
        total_dup = len(self.duplicados_info)
        total_sin_titulo = len(self.filas_sin_titulo)
        tk.Label(
            header,
            text=(f"⚠️  {total_obs} fila(s) con observaciones de formato · "
                  f"{total_dup} número(s) de adquisición en conflicto · "
                  f"{total_sin_titulo} fila(s) sin título"),
            font=('Arial', 10, 'bold'), bg=UI_BORDO, fg='white', anchor='w'
        ).pack(fill='x', padx=14, pady=10)

        notebook = ttk.Notebook(self.win)
        notebook.pack(fill='both', expand=True, padx=14, pady=10)

        tab_issues = tk.Frame(notebook, bg=UI_BG)
        tab_dups = tk.Frame(notebook, bg=UI_BG)
        tab_sin_titulo = tk.Frame(notebook, bg=UI_BG)
        notebook.add(tab_issues, text=f"  Observaciones de formato ({total_obs})  ")
        notebook.add(tab_dups, text=f"  Adquisiciones duplicadas ({total_dup})  ")
        notebook.add(tab_sin_titulo, text=f"  Sin título ({total_sin_titulo})  ")

        self._build_issues_tab(tab_issues)
        self._build_dups_tab(tab_dups)
        self._build_sin_titulo_tab(tab_sin_titulo)

        tk.Label(
            self.win,
            text="Puedes importar todos los libros tal cual (incluidos los que tienen observaciones), "
                 "importar solo los que cumplen el formato, o cancelar la importación. Las filas sin "
                 "título se incluirán solo si lo indicas en la pestaña correspondiente.",
            font=('Arial', 8), bg=UI_BG, fg=UI_GRAY, wraplength=860, justify='left'
        ).pack(fill='x', padx=16, pady=(0, 6))

        btns = tk.Frame(self.win, bg=UI_BG)
        btns.pack(fill='x', padx=16, pady=(0, 16))
        tk.Button(
            btns, text="✅ Importar todo tal cual", font=('Arial', 10, 'bold'),
            bg=UI_GREEN, fg='white', bd=0, padx=14, pady=8,
            activebackground=UI_GREEN_DARK, cursor='hand2', command=self._import_all
        ).pack(side='left', padx=(0, 8))
        tk.Button(
            btns, text="Importar solo válidos", font=('Arial', 10),
            bg=UI_ACCENT, fg='white', bd=0, padx=14, pady=8,
            cursor='hand2', command=self._import_valid_only
        ).pack(side='left', padx=(0, 8))
        tk.Button(
            btns, text="📤 Exportar a Excel", font=('Arial', 10),
            bg=UI_GRAY_DARK, fg='white', bd=0, padx=14, pady=8,
            cursor='hand2', command=self._export_to_excel
        ).pack(side='left', padx=(0, 8))
        tk.Button(
            btns, text="Cancelar", font=('Arial', 10), bg=UI_GRAY, fg='white',
            bd=0, padx=14, pady=8, activebackground=UI_GRAY_DARK, cursor='hand2',
            command=self._cancel
        ).pack(side='right')

    def _build_issues_tab(self, parent):
        frame = tk.Frame(parent, bg=UI_BG)
        frame.pack(fill='both', expand=True, pady=6)
        cols = ('fila', 'titulo', 'problemas')
        tree = ttk.Treeview(frame, columns=cols, show='headings', height=14)
        tree.heading('fila', text='Fila')
        tree.heading('titulo', text='Título')
        tree.heading('problemas', text='Problemas detectados')
        tree.column('fila', width=60, anchor='center')
        tree.column('titulo', width=260, anchor='w')
        tree.column('problemas', width=480, anchor='w')
        vs = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=vs.set)
        tree.pack(side='left', fill='both', expand=True)
        vs.pack(side='right', fill='y')
        for r in self.filas_observadas:
            tree.insert('', 'end', values=(r['idx'], r.get('titulo') or '', '; '.join(r.get('issues', []))))
        if not self.filas_observadas:
            tk.Label(frame, text="Sin observaciones de formato.", font=('Arial', 9),
                      bg=UI_BG, fg=UI_GRAY).pack(pady=20)

    def _build_sin_titulo_tab(self, parent):
        frame = tk.Frame(parent, bg=UI_BG)
        frame.pack(fill='both', expand=True, pady=6)

        if not self.filas_sin_titulo:
            tk.Label(frame, text="Sin filas sin título detectadas.", font=('Arial', 9),
                      bg=UI_BG, fg=UI_GRAY).pack(pady=20)
            return

        tabla_frame = tk.Frame(frame, bg=UI_BG)
        tabla_frame.pack(fill='both', expand=True)
        cols = ('fila',)
        tree = ttk.Treeview(tabla_frame, columns=cols, show='headings', height=12)
        tree.heading('fila', text='Fila del Excel sin título')
        tree.column('fila', width=200, anchor='center')
        vs = ttk.Scrollbar(tabla_frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=vs.set)
        tree.pack(side='left', fill='both', expand=True)
        vs.pack(side='right', fill='y')
        for r in self.filas_sin_titulo:
            tree.insert('', 'end', values=(r['idx'],))

        self.var_incluir_sin_titulo = tk.BooleanVar(value=False)
        tk.Checkbutton(
            frame, text="Conservar estas filas al importar (se guardarán con título vacío)",
            variable=self.var_incluir_sin_titulo, font=('Arial', 9),
            bg=UI_BG, activebackground=UI_BG,
            command=self._on_toggle_sin_titulo
        ).pack(anchor='w', padx=4, pady=(8, 0))

    def _on_toggle_sin_titulo(self):
        self.incluir_sin_titulo = bool(self.var_incluir_sin_titulo.get())

    def _build_dups_tab(self, parent):
        frame = tk.Frame(parent, bg=UI_BG)
        frame.pack(fill='both', expand=True, pady=6)
        cols = ('numero', 'en_excel', 'en_bd')
        tree = ttk.Treeview(frame, columns=cols, show='headings', height=14)
        tree.heading('numero', text='No. de adquisición')
        tree.heading('en_excel', text='Repetido en filas del Excel')
        tree.heading('en_bd', text='Ya existe en la base de datos')
        tree.column('numero', width=160, anchor='w')
        tree.column('en_excel', width=280, anchor='w')
        tree.column('en_bd', width=360, anchor='w')
        vs = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=vs.set)
        tree.pack(side='left', fill='both', expand=True)
        vs.pack(side='right', fill='y')
        for numero, info in self.duplicados_info.items():
            en_excel = ', '.join(str(i) for i in info.get('en_excel', [])) or '—'
            en_bd = ', '.join(b[7] for b in info.get('en_bd', [])) or '—'
            tree.insert('', 'end', values=(numero, en_excel, en_bd))
        if not self.duplicados_info:
            tk.Label(frame, text="Sin duplicados detectados.", font=('Arial', 9),
                      bg=UI_BG, fg=UI_GRAY).pack(pady=20)

    def _export_to_excel(self):
        filepath = filedialog.asksaveasfilename(
            parent=self.win,
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx")],
            title="Exportar revisión de importación",
            initialfile="revision_importacion.xlsx"
        )
        if not filepath:
            return
        try:
            wb = openpyxl.Workbook()
            header_fill = PatternFill(start_color="1746A2", end_color="1746A2", fill_type="solid")
            header_font = Font(color="FFFFFF", bold=True)
            wrap = Alignment(wrap_text=True, vertical='top')

            ws1 = wb.active
            ws1.title = "Observ. de formato"
            ws1.append(["Fila", "Título", "Problemas detectados"])
            for cell in ws1[1]:
                cell.fill = header_fill
                cell.font = header_font
            for r in self.filas_observadas:
                ws1.append([r['idx'], r.get('titulo') or '', '; '.join(r.get('issues', []))])
            ws1.column_dimensions['A'].width = 10
            ws1.column_dimensions['B'].width = 45
            ws1.column_dimensions['C'].width = 70
            for row in ws1.iter_rows(min_row=2):
                for cell in row:
                    cell.alignment = wrap

            ws2 = wb.create_sheet("Adquisiciones duplicadas")
            ws2.append(["No. de adquisición", "Repetido en filas del Excel", "Ya existe en la base de datos"])
            for cell in ws2[1]:
                cell.fill = header_fill
                cell.font = header_font
            for numero, info in self.duplicados_info.items():
                en_excel = ', '.join(str(i) for i in info.get('en_excel', [])) or '—'
                en_bd = ', '.join(b[7] for b in info.get('en_bd', [])) or '—'
                ws2.append([numero, en_excel, en_bd])
            ws2.column_dimensions['A'].width = 20
            ws2.column_dimensions['B'].width = 35
            ws2.column_dimensions['C'].width = 45

            ws3 = wb.create_sheet("Sin título")
            ws3.append(["Fila del Excel sin título"])
            for cell in ws3[1]:
                cell.fill = header_fill
                cell.font = header_font
            for r in self.filas_sin_titulo:
                ws3.append([r['idx']])
            ws3.column_dimensions['A'].width = 25

            wb.save(filepath)
            messagebox.showinfo("Éxito", f"Revisión exportada a:\n{filepath}", parent=self.win)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo exportar: {e}", parent=self.win)

    def _import_all(self):
        self.result = 'all'
        self.win.destroy()

    def _import_valid_only(self):
        self.result = 'valid_only'
        self.win.destroy()

    def _cancel(self):
        self.result = None
        self.win.destroy()

    def show(self):
        self.win.wait_window()
        return self.result, self.incluir_sin_titulo


                                                                      
class AutoBackupManager:
    def __init__(self, db_path, auto_backups_dir=AUTO_BACKUPS_PATH, gdrive_manager=None):
        self.db_path = db_path
        self.auto_backups_dir = auto_backups_dir
        self.scheduler = BackgroundScheduler()
        self._running = False
                                                                          
                                                                           
                                                                    
                                                                           
        self.gdrive_manager = gdrive_manager
        
                                       
        if not os.path.exists(auto_backups_dir):
            os.makedirs(auto_backups_dir)
    
    def start_daily_backup(self, hour=2, minute=0):
        """Programa respaldo diario a las 2:00 AM"""
        if self._running:
            return
        
        trigger = CronTrigger(hour=hour, minute=minute)
        self.scheduler.add_job(
            self._create_backup,
            trigger,
            id='daily_backup',
            replace_existing=True
        )
        self.scheduler.start()
        self._running = True
        
                                             
        self._create_backup()
        audit("BACKUP_AUTOMATICO_INICIADO", "system", 
              f"Sistema de respaldo automático iniciado. Respaldo diario programado a las {hour:02d}:{minute:02d}")
    
    def start_interval_backup(self, hours=6):
        """Programa respaldo cada X horas"""
        if self._running:
            return
        
        trigger = IntervalTrigger(hours=hours)
        self.scheduler.add_job(
            self._create_backup,
            trigger,
            id='interval_backup',
            replace_existing=True
        )
        self.scheduler.start()
        self._running = True
        self._create_backup()
        audit("BACKUP_AUTOMATICO_INICIADO", "system", 
              f"Sistema de respaldo automático iniciado. Respaldo cada {hours} horas")
    
    def _create_backup(self):
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            backup_name = f"library_auto_{timestamp}.db"
            backup_path = os.path.join(self.auto_backups_dir, backup_name)

            if not os.path.exists(self.db_path):
                return False

            checkpoint_wal_for_backup(self.db_path)

            cfg = load_config()
            destination = cfg.get('backup_destination', 'local')

            local_ok = True
            if destination in ('local', 'ambos'):
                shutil.copy2(self.db_path, backup_path)
                self._cleanup_old_backups()
                audit("BACKUP_AUTO_CREADO", "system",
                      f"Respaldo automático local creado: {backup_name}. Ruta: {backup_path}")

            cloud_ok = None
            if destination in ('nube', 'ambos'):
                                                                            
                                                                          
                                                                          
                                                           
                if destination == 'nube' and not os.path.exists(backup_path):
                    shutil.copy2(self.db_path, backup_path)

                if self.gdrive_manager and self.gdrive_manager.is_connected():
                    cloud_ok, detail = self.gdrive_manager.upload_backup(backup_path)
                    if cloud_ok:
                        self.gdrive_manager.delete_old_backups()
                    else:
                        audit("BACKUP_AUTO_NUBE_FALLIDO", "system",
                              f"Respaldo '{backup_name}' no pudo subirse a Google Drive tras reintentos: {detail}. "
                              f"El archivo se conserva localmente en {backup_path} para reintentar en la próxima corrida.")
                                                                           
                                                                             
                                                                             
                                                                       
                                                                          
                                                                        
                                                                      
                        cloud_ok = False
                else:
                    audit("BACKUP_AUTO_NUBE_FALLIDO", "system",
                          f"Destino de respaldo incluye Google Drive pero no hay conexión activa. "
                          f"Respaldo '{backup_name}' conservado localmente en {backup_path}.")
                    cloud_ok = False

                                                                       
                                                                      
                                                            
                if destination == 'nube' and cloud_ok:
                    try:
                        os.remove(backup_path)
                    except Exception:
                        pass

            return local_ok if destination == 'local' else bool(cloud_ok or destination == 'ambos')
        except Exception as e:
            audit("BACKUP_AUTO_ERROR", "system", f"Error al crear respaldo automático: {str(e)}")
            return False
    
    def retry_pending_cloud_uploads(self) -> int:
        """Revisa los respaldos locales que existen en disco pero podrían
        no haberse subido aún a Drive (por ejemplo, tras un corte de
        internet). Sube los que falten y devuelve cuántos se subieron.
        Se puede llamar manualmente ('Reintentar subida') o automáticamente
        justo después de reconectar Google Drive."""
        cfg = load_config()
        if cfg.get('backup_destination') not in ('nube', 'ambos'):
            return 0
        if not (self.gdrive_manager and self.gdrive_manager.is_connected()):
            return 0

        cloud_names = {f['name'] for f in self.gdrive_manager.list_backups()}
        local_backups = [f for f in os.listdir(self.auto_backups_dir)
                          if f.startswith("library_auto_") and f.endswith(".db")]

        uploaded = 0
        for name in local_backups:
            if name in cloud_names:
                continue
            path = os.path.join(self.auto_backups_dir, name)
            ok, _ = self.gdrive_manager.upload_backup(path)
            if ok:
                uploaded += 1
                if cfg.get('backup_destination') == 'nube':
                    try:
                        os.remove(path)
                    except Exception:
                        pass
        if uploaded:
            self.gdrive_manager.delete_old_backups()
            audit("BACKUP_NUBE_REINTENTO", "system", f"{uploaded} respaldo(s) pendiente(s) subido(s) a Google Drive en el reintento.")
        return uploaded

    def _cleanup_old_backups(self, keep=30):
        """Mantiene solo los últimos 'keep' respaldos"""
        try:
            backups = [f for f in os.listdir(self.auto_backups_dir) 
                      if f.startswith("library_auto_") and f.endswith(".db")]
            backups.sort()
                                                                                
            backups.sort(key=lambda x: x.replace("library_auto_", "").replace(".db", ""))
            
            while len(backups) > keep:
                old_file = backups.pop(0)
                try:
                    os.remove(os.path.join(self.auto_backups_dir, old_file))
                    audit("BACKUP_AUTO_LIMPIEZA", "system", f"Respaldo antiguo eliminado: {old_file}")
                except Exception as e:
                    audit("BACKUP_AUTO_LIMPIEZA_ERROR", "system", f"Error al eliminar {old_file}: {str(e)}")
        except Exception as e:
            audit("BACKUP_AUTO_LIMPIEZA_ERROR", "system", f"Error en limpieza de respaldos: {str(e)}")
    
    def stop(self):
        if self._running:
            self.scheduler.shutdown()
            self._running = False
            audit("BACKUP_AUTOMATICO_DETENIDO", "system", "Sistema de respaldo automático detenido")
    
    def get_backup_list(self):
        """Obtiene lista de respaldos disponibles"""
        try:
            backups = [f for f in os.listdir(self.auto_backups_dir) 
                      if f.startswith("library_auto_") and f.endswith(".db")]
            backups.sort(reverse=True)
            return [{"name": b, "path": os.path.join(self.auto_backups_dir, b), 
                     "date": b.replace("library_auto_", "").replace(".db", "").replace("_", " ")} 
                    for b in backups]
        except Exception:
            return []
    
    def restore_backup(self, backup_name):
        """Restaura un respaldo específico"""
        try:
            backup_path = os.path.join(self.auto_backups_dir, backup_name)
            if not os.path.exists(backup_path):
                return False, "El respaldo no existe"
            
                                                                        
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            safety_backup = os.path.join(BACKUPS_PATH, f"pre_restore_{timestamp}.db")
            if os.path.exists(self.db_path):
                checkpoint_wal_for_backup(self.db_path)
                shutil.copy2(self.db_path, safety_backup)
            
                                   
            shutil.copy2(backup_path, self.db_path)
            audit("BACKUP_RESTAURADO", "system", 
                  f"Respaldo restaurado: {backup_name}. Respaldo de seguridad creado: {safety_backup}")
            return True, f"Respaldo restaurado correctamente. Respaldo de seguridad: {safety_backup}"
        except Exception as e:
            audit("BACKUP_RESTAURACION_ERROR", "system", f"Error al restaurar respaldo: {str(e)}")
            return False, f"Error al restaurar: {str(e)}"


                                                                       
REPORT_CATEGORIES = [
    {'key': 'libros',            'label': '📚 Libros (inventario)',        'auto': True},
    {'key': 'prestamos_activos', 'label': '📖 Préstamos activos',           'auto': True},
    {'key': 'prestamos',         'label': '🗂️ Préstamos (histórico)',       'auto': True},
    {'key': 'deudores',          'label': '⚠️ Deudores',                    'auto': True},
    {'key': 'reporte_mensual',   'label': '📊 Reporte mensual de libros',   'auto': True},
    {'key': 'prestamos_semestral', 'label': '🗓️ Préstamos cada 6 meses (semestre en curso)', 'auto': True},
    {'key': 'prestamos_por_mes',   'label': '📚 Préstamos de libros por mes (año en curso)', 'auto': True},
    {'key': 'deudores_por_mes',    'label': '⚠️ Deudores por mes (mes en curso)',            'auto': True},
    {'key': 'libros_por_mes',      'label': '📊 Reporte mensual por libro (mes anterior)',   'auto': True},
    {'key': 'donacion_subsidio', 'label': '📄 Donación / Subsidio (PDFs)',  'auto': False},
    {'key': 'alumnos_manual',    'label': '🎓 Alumnos (exportación manual)', 'auto': False},
    {'key': 'personal_manual',   'label': '👤 Personal (exportación manual)', 'auto': False},
    {'key': 'inventario_manual', 'label': '📦 Inventario (exportación manual)', 'auto': False},
]

CONFIG_KEY = 'reports_backup'

REPORTS_CONFIG_DEFAULTS = {
    'enabled': False,
    'destination': 'local',
    'schedule_mode': 'daily',
    'hour': 3,
    'minute': 0,
    'interval_hours': 24,
    'keep_last': 12,
    'categories': {},
    'enabled_categories': {},
    'reporte_mensual_modo': 'auto',
    'reporte_mensual_mes': datetime.now().month,
    'reporte_mensual_anio': datetime.now().year,
}

def _merge_reports_config(cfg: dict) -> dict:
    section = cfg.get(CONFIG_KEY, {})
    merged = dict(REPORTS_CONFIG_DEFAULTS)
    merged.update({k: v for k, v in section.items() if k not in ('categories', 'enabled_categories')})
    merged['categories'] = dict(section.get('categories', {}))
    merged['enabled_categories'] = dict(section.get('enabled_categories', {}))
    for cat in REPORT_CATEGORIES:
        merged['categories'].setdefault(cat['key'], {
            'local_dir': '', 'gdrive_folder_id': '', 'gdrive_folder_name': ''
        })
        merged['enabled_categories'].setdefault(cat['key'], True)
    cfg[CONFIG_KEY] = merged
    return cfg

class ReportsBackupManager:

    def __init__(self, db, gdrive_manager, load_config_fn, save_config_fn,
                 donations_pdf_dir, fallback_root_dir):
        self.db = db
        self.gdrive_manager = gdrive_manager                                  
        self.load_config = load_config_fn
        self.save_config = save_config_fn
        self.donations_pdf_dir = donations_pdf_dir
        self.fallback_root_dir = fallback_root_dir

        self.scheduler = BackgroundScheduler()
        self._running = False

    def get_config(self) -> dict:
        cfg = self.load_config()
        return _merge_reports_config(cfg)[CONFIG_KEY]

    def set_config(self, **kwargs):
        cfg = self.load_config()
        cfg = _merge_reports_config(cfg)
        cfg[CONFIG_KEY].update(kwargs)
        self.save_config(cfg)

    def set_category_folder(self, category_key, local_dir=None,
                             gdrive_folder_id=None, gdrive_folder_name=None):
        cfg = self.load_config()
        cfg = _merge_reports_config(cfg)
        entry = cfg[CONFIG_KEY]['categories'].setdefault(category_key, {})
        if local_dir is not None:
            entry['local_dir'] = local_dir
        if gdrive_folder_id is not None:
            entry['gdrive_folder_id'] = gdrive_folder_id
        if gdrive_folder_name is not None:
            entry['gdrive_folder_name'] = gdrive_folder_name
        self.save_config(cfg)

    def set_enabled_categories(self, enabled_map: dict):
        """enabled_map: {category_key: bool}. Solo actualiza las claves
        recibidas, conserva el resto tal como estaban."""
        cfg = self.load_config()
        cfg = _merge_reports_config(cfg)
        cfg[CONFIG_KEY]['enabled_categories'].update(enabled_map)
        self.save_config(cfg)

    def _local_dir_for(self, category_key) -> str:
        cfg = self.get_config()
        configured = cfg['categories'].get(category_key, {}).get('local_dir', '')
        if configured:
            os.makedirs(configured, exist_ok=True)
            return configured
        fallback = os.path.join(self.fallback_root_dir, category_key)
        os.makedirs(fallback, exist_ok=True)
        return fallback

    def apply_schedule(self):
        cfg = self.get_config()
        if self._running:
            try:
                self.scheduler.remove_job('reports_backup_job')
            except Exception:
                pass

        if not cfg.get('enabled'):
            return

        if cfg.get('schedule_mode') == 'interval':
            trigger = IntervalTrigger(hours=int(cfg.get('interval_hours', 24)))
        else:
            trigger = CronTrigger(hour=int(cfg.get('hour', 3)), minute=int(cfg.get('minute', 0)))

        self.scheduler.add_job(
            self.run_backup_cycle, trigger,
            id='reports_backup_job', replace_existing=True
        )
        if not self._running:
            self.scheduler.start()
            self._running = True

    def stop(self):
        if self._running:
            self.scheduler.shutdown()
            self._running = False

    def _style_and_save(self, ws, wb, filepath):
        for col in ws.columns:
            max_len = max((len(str(c.value or '')) for c in col), default=0)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 3, 50)
        wb.save(filepath)
        wb.close()

    def _gen_libros(self, filepath):
        """Genera el respaldo de inventario de libros para la nube. La letra
        y el número de autor (notación Cutter) se unen en una sola columna
        en vez de ir por separado."""
        with self.db._lock:
            self.db.c.execute(
                "SELECT id, ejemplares, adquisicion, author_letter, author_number, "
                "dewey_code, titulo, autor, isbn, anio FROM books"
            )
            rows = self.db.c.fetchall()

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Libros"
        headers = ['ID', 'Ejemplares', 'No. Adquisición', 'Letra y Número de Autor',
                   'Código Dewey', 'Título', 'Autor', 'ISBN', 'Año',
                   'Adquisición Prestada (informativo)']
        ws.append(headers)
        header_fill = PatternFill("solid", fgColor="1746A2")
        header_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')

        for row in rows:
            book_id, ejemplares, adquisicion, letra, numero, dewey, titulo, autor, isbn, anio = row
            cutter = self.db.__class__.combine_author_cutter(letra, numero) or ''
            # Igual que la exportación local: 'disponibles / total' y la
            # lista de adquisiciones prestadas cuando hay préstamos activos.
            try:
                _t, prestados_count, _d = self.db.get_available_copies(book_id)
                prestadas = self.db.get_loaned_adquisiciones_for_book(book_id) if prestados_count else []
            except Exception:
                prestados_count, prestadas = 0, []
            disponibles = int(ejemplares or 0)
            ejemplares_txt = f"{disponibles} / {disponibles + prestados_count}" if prestados_count else ejemplares
            ws.append([book_id, ejemplares_txt, adquisicion, cutter, dewey, titulo, autor, isbn, anio,
                       ", ".join(prestadas)])

        self._style_and_save(ws, wb, filepath)

    def _month_subdir(self, base_dir):
        """Crea (si hace falta) y devuelve la subcarpeta del mes actual
        (formato AAAA-MM) dentro de base_dir, para que el respaldo en la
        nube quede organizado mes por mes."""
        month_name = datetime.now().strftime("%Y-%m")
        path = os.path.join(base_dir, month_name)
        os.makedirs(path, exist_ok=True)
        return path, month_name

    def _month_gdrive_subfolder(self, category_key, month_name):
        """Obtiene (o crea) la subcarpeta de Drive correspondiente al mes
        actual dentro de la carpeta de la categoría, y regresa su ID."""
        if not (self.gdrive_manager and self.gdrive_manager.is_connected()):
            return None

        cfg = self.get_config()
        entry = cfg['categories'].get(category_key, {})
        month_folders = entry.get('gdrive_month_folders', {})
        existing_id = month_folders.get(month_name)

        service = self.gdrive_manager.service
        if existing_id:
            try:
                meta = service.files().get(fileId=existing_id, fields="id, trashed").execute()
                if not meta.get('trashed'):
                    return existing_id
            except Exception:
                pass

        parent_id = self._get_or_create_category_folder(category_key)
        if not parent_id:
            return None

        metadata = {'name': month_name, 'mimeType': 'application/vnd.google-apps.folder', 'parents': [parent_id]}
        folder = service.files().create(body=metadata, fields='id').execute()
        folder_id = folder.get('id')

        cfg = self.load_config()
        cfg = _merge_reports_config(cfg)
        entry = cfg[CONFIG_KEY]['categories'].setdefault(category_key, {})
        month_folders = entry.setdefault('gdrive_month_folders', {})
        month_folders[month_name] = folder_id
        self.save_config(cfg)
        return folder_id

    def _get_or_create_category_folder(self, category_key):
        if not (self.gdrive_manager and self.gdrive_manager.is_connected()):
            return None
        cfg = self.get_config()
        entry = cfg['categories'].get(category_key, {})
        folder_id = entry.get('gdrive_folder_id', '')
        service = self.gdrive_manager.service

        if folder_id:
            try:
                meta = service.files().get(fileId=folder_id, fields="id, trashed").execute()
                if meta.get('trashed'):
                    folder_id = ''
            except Exception:
                folder_id = ''

        if not folder_id:
            folder_name = entry.get('gdrive_folder_name') or f"Libradat_{category_key}"
            base_parent = self.gdrive_manager.folder_id or 'root'
            metadata = {'name': folder_name, 'mimeType': 'application/vnd.google-apps.folder', 'parents': [base_parent]}
            folder = service.files().create(body=metadata, fields='id').execute()
            folder_id = folder.get('id')
            self.set_category_folder(category_key, gdrive_folder_id=folder_id, gdrive_folder_name=folder_name)

        return folder_id

    def _gen_prestamos_activos(self, filepath):
        """Respaldo de préstamos ACTUALMENTE activos (status='loaned').
        Usa exactamente la misma fuente (self.db.get_active_loans) que la
        pantalla de 'Préstamos activos' de la app, para que este reporte
        nunca pueda desincronizarse de lo que el usuario ve en pantalla."""
        loans = self.db.get_active_loans()
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Prestamos Activos"
        headers = ['ID', 'Libro (ID)', 'Tipo Usuario', 'ID Usuario', 'Nombre',
                   'Detalle', 'Sexo', 'Fecha Préstamo', 'Fecha Límite',
                   'Fecha Devolución', 'Estado', 'Tipo Préstamo', 'Código de Barras',
                   'Registrado Por', 'Adquisición Prestada', 'Título']
        ws.append(headers)
        header_fill = PatternFill("solid", fgColor="1746A2")
        header_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')
        for loan in loans:
            fila = list(loan)
            if len(fila) == 15:     # BD antigua sin columna book_adquisicion
                fila.insert(14, '')
            ws.append(fila)
        self._style_and_save(ws, wb, filepath)

    def _gen_prestamos(self, filepath):
        """Genera el respaldo HISTÓRICO de préstamos (todos los estados,
        todas las fechas) con encabezados en español y el mismo estilo
        (color de marca) que las demás categorías. Para el estado 'activo
        ahora mismo' usar la categoría 'prestamos_activos', que consulta
        get_active_loans() -- la misma función que usa la pantalla de la
        app -- para evitar inconsistencias entre lo que se ve en pantalla
        y lo que se respalda. Las filas salen de db.loan_history_rows(), la
        misma fuente que la exportación manual de préstamos."""
        rows = self.db.loan_history_rows()

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Prestamos"
        headers = ['ID', 'Libro', 'Tipo Usuario', 'ID Usuario', 'Nombre',
                   'Detalle', 'Sexo', 'Fecha Préstamo', 'Fecha Límite',
                   'Fecha Devolución', 'Estado', 'Tipo Préstamo', 'Código de Barras',
                   'Registrado Por', 'Adquisición Prestada']
        ws.append(headers)
        header_fill = PatternFill("solid", fgColor="1746A2")
        header_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')

        for row in rows:
            ws.append(list(row))

        self._style_and_save(ws, wb, filepath)

    def _gen_deudores(self, filepath):
        overdue = self.db.get_overdue_loans()
        today = datetime.now().date()
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Deudores"
        headers = ['ID', 'Libro', 'Usuario', 'Detalle', 'Sexo',
                   'Fecha Préstamo', 'Fecha Límite', 'Días Vencidos', 'Tipo']
        ws.append(headers)
        hdr_fill = PatternFill("solid", fgColor="8B0000")
        hdr_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = hdr_fill
            cell.font = hdr_font
            cell.alignment = Alignment(horizontal='center')
        row_fill = PatternFill("solid", fgColor="FFE0E0")
        for loan in overdue:
            due = self.db.__class__._parse_date_lenient(loan[8])
            if due is None:
                continue
            days = (today - due).days
            ws.append([loan[0], loan[-1], loan[4], loan[5], loan[6], loan[7], loan[8], days, loan[11]])
            for cell in ws[ws.max_row]:
                cell.fill = row_fill
        self._style_and_save(ws, wb, filepath)

    def _gen_reporte_mensual(self, filepath, month=None, year=None):
        """Genera el reporte mensual. Si month/year no se especifican, usa
        el mes anterior al actual (comportamiento de siempre). Si se
        especifican, genera el reporte de ese mes/año fijo — usado cuando
        el respaldo automático está configurado con un mes específico en
        vez de 'automático (mes anterior)'."""
        if month is None or year is None:
            today = datetime.now().date()
            first_of_this_month = today.replace(day=1)
            last_month_end = first_of_this_month - timedelta(days=1)
            month, year = last_month_end.month, last_month_end.year

        loans = self.db.monthly_report(month, year)
        details_map = self.db.get_loan_details_batch(loans)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"Reporte {month:02d}-{year}"
        headers = ['ID', 'Libro', 'Tipo Usuario', 'Lector', 'Especialidad / Carrera',
                   'Semestre y Grupo', 'Puesto', 'Sexo', 'Fecha Salida', 'Fecha Límite', 'Tipo Préstamo']
        ws.append(headers)
        header_fill = PatternFill("solid", fgColor="1746A2")
        header_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center')

        fill_alumno = PatternFill("solid", fgColor="EAF4FF")
        fill_personal = PatternFill("solid", fgColor="FFF4EA")

        for loan in loans:
            ud = details_map[(loan[2], str(loan[3]))]
            ws.append([
                loan[0], loan[-1], ud['tipo_usuario'], ud['nombre'], ud['especialidad'],
                ud['semestre_grupo'], ud['puesto'], ud['sexo'], loan[7], loan[8], loan[11]
            ])
            fill = fill_alumno if ud['tipo_usuario'] == 'Alumno' else fill_personal
            for cell in ws[ws.max_row]:
                cell.fill = fill

        self._style_and_save(ws, wb, filepath)
        return month, year

    # ------------------------------------------------------------------
    # Reportes periódicos (NUEVO) para el respaldo automático.
    # Periodo que cubre cada uno cuando corre solo:
    #   - prestamos_semestral : semestre EN CURSO (Ene-Jun o Jul-Dic)
    #   - prestamos_por_mes   : año EN CURSO, mes a mes
    #   - deudores_por_mes    : mes EN CURSO (vencidos sin devolver)
    #   - libros_por_mes      : MES ANTERIOR (igual que el reporte mensual)
    # ------------------------------------------------------------------
    @staticmethod
    def _period_header(ws, color="1746A2"):
        fill = PatternFill("solid", fgColor=color)
        font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = fill
            cell.font = font
            cell.alignment = Alignment(horizontal='center')

    def _gen_prestamos_semestral(self, filepath):
        today = datetime.now().date()
        half = 1 if today.month <= 6 else 2
        year = today.year
        with self.db._lock:
            t = self.db.semester_table(year, half)
        wb = openpyxl.Workbook()
        ws_res = wb.active
        ws_res.title = "Resumen"
        ws = wb.create_sheet("Préstamos")
        ws.append(['ID', 'Libro', 'Tipo Usuario', 'Lector', 'Especialidad / Carrera',
                   'Semestre y Grupo', 'Puesto', 'Sexo', 'Fecha Salida', 'Fecha Límite',
                   'Estado', 'Tipo Préstamo'])
        self._period_header(ws)
        for row in t['rows']:
            ws.append(list(row))
        for fila in ([['Periodo', f"{t['periodo']} {year} (semestre en curso)"],
                      ['Generado', datetime.now().strftime('%Y-%m-%d %H:%M')],
                      ['Total de préstamos', len(t['rows'])], ['Alumnos', t['alumnos']],
                      ['Personal', t['personal']], []] +
                     [[self.db.MESES_ES[m - 1], t['por_mes'].get(m, 0)] for m in t['meses']]):
            ws_res.append(fila)
        for cell in ws_res['A']:
            cell.font = Font(bold=True)
        for sheet in (ws_res, ws):
            for col in sheet.columns:
                max_len = max((len(str(c.value or '')) for c in col), default=0)
                sheet.column_dimensions[col[0].column_letter].width = min(max_len + 3, 50)
        wb.save(filepath)
        wb.close()

    def _gen_prestamos_por_mes(self, filepath):
        year = datetime.now().year
        with self.db._lock:
            t = self.db.monthly_table(year)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"Préstamos por mes {year}"
        ws.append(['Mes', 'Préstamos', 'Devueltos', 'Activos', 'Vencidos',
                   'Alumnos', 'Personal', 'Libro más prestado'])
        self._period_header(ws)
        for row in t['rows']:
            ws.append(list(row))
        for cell in ws[ws.max_row]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="EAF0FF")
        self._style_and_save(ws, wb, filepath)

    def _gen_deudores_por_mes(self, filepath):
        today = datetime.now().date()
        with self.db._lock:
            t = self.db.debtors_table(today.month, today.year)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"Deudores {today.month:02d}-{today.year}"
        ws.append(['ID', 'Libro', 'Usuario', 'Detalle', 'Sexo', 'Fecha Préstamo',
                   'Fecha Límite', 'Días Vencidos', 'Tipo'])
        self._period_header(ws, "8B0000")
        row_fill = PatternFill("solid", fgColor="FFE0E0")
        for row in t['rows']:
            ws.append(list(row))
            for cell in ws[ws.max_row]:
                cell.fill = row_fill
        self._style_and_save(ws, wb, filepath)

    def _gen_libros_por_mes(self, filepath):
        today = datetime.now().date()
        last_month_end = today.replace(day=1) - timedelta(days=1)
        month, year = last_month_end.month, last_month_end.year
        with self.db._lock:
            rows = self.db.book_stats_for_month(month, year)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"Libros {month:02d}-{year}"
        ws.append(['Libro', 'Autor', 'Dewey', 'Veces prestado', 'Devueltos',
                   'Pendientes', 'Alumnos', 'Personal'])
        self._period_header(ws)
        for r in rows:
            ws.append(list(r))
        self._style_and_save(ws, wb, filepath)

    def _mirror_donation_pdfs(self, dest_local_dir):
        if not os.path.isdir(self.donations_pdf_dir):
            return []
        copied = []
        for name in os.listdir(self.donations_pdf_dir):
            if not name.lower().endswith('.pdf'):
                continue
            src = os.path.join(self.donations_pdf_dir, name)
            dst = os.path.join(dest_local_dir, name)
            if not os.path.exists(dst):
                shutil.copy2(src, dst)
                copied.append(name)
        return copied

    def _cleanup_old(self, folder, keep, prefix=None):
        try:
            files = [f for f in os.listdir(folder)
                     if os.path.isfile(os.path.join(folder, f))
                     and (prefix is None or re.match(re.escape(prefix) + r'_\d{4}-\d{2}-\d{2}_', f))]
            files.sort(key=lambda f: os.path.getmtime(os.path.join(folder, f)))
            while len(files) > keep:
                old = files.pop(0)
                try:
                    os.remove(os.path.join(folder, old))
                except Exception:
                    pass
        except Exception:
            pass

    def _upload_to_gdrive_folder(self, local_path, category_key, upload_progress_cb=None, target_folder_id=None):
        if not (self.gdrive_manager and self.gdrive_manager.is_connected()):
            return False, "Google Drive no está conectado"

        from googleapiclient.http import MediaFileUpload
        service = self.gdrive_manager.service

        folder_id = target_folder_id or self._get_or_create_category_folder(category_key)
        if not folder_id:
            return False, "No se pudo obtener/crear la carpeta de Google Drive"

        try:
            filename = os.path.basename(local_path)
            if filename.lower().endswith('.xlsx'):
                _mime = MIME_XLSX
            elif filename.lower().endswith('.pdf'):
                _mime = 'application/pdf'
            else:
                _mime = 'application/octet-stream'
            media = MediaFileUpload(local_path, mimetype=_mime, resumable=True)
            file_metadata = {'name': filename, 'parents': [folder_id]}
            request = service.files().create(body=file_metadata, media_body=media, fields='id')

            if upload_progress_cb:
                upload_progress_cb(filename, 0)

            response = None
            while response is None:
                status, response = request.next_chunk()
                if upload_progress_cb:
                    pct = int(status.progress() * 100) if status else 0
                    upload_progress_cb(filename, pct)

            if upload_progress_cb:
                upload_progress_cb(filename, 100)

            return True, None
        except Exception as e:
            return False, str(e)

    def run_backup_cycle(self, categories=None, progress_cb=None, upload_progress_cb=None):
        cfg = self.get_config()
        destination = cfg.get('destination', 'local')
        keep = int(cfg.get('keep_last', 12))
        if categories is not None:
            targets = categories
        else:
            enabled_map = cfg.get('enabled_categories', {})
            targets = [c['key'] for c in REPORT_CATEGORIES if enabled_map.get(c['key'], True)]
        results = {}
        ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

        def _upload(filepath, key):
            return self._upload_to_gdrive_folder(filepath, key, upload_progress_cb=upload_progress_cb)

        for cat in REPORT_CATEGORIES:
            key = cat['key']
            if key not in targets:
                continue
            try:
                local_dir = self._local_dir_for(key)
                month_gdrive_folder_id = None

                if key == 'libros':
                    local_dir, month_name = self._month_subdir(local_dir)
                    if destination in ('nube', 'ambos'):
                        month_gdrive_folder_id = self._month_gdrive_subfolder(key, month_name)

                if key == 'donacion_subsidio':
                    copied = self._mirror_donation_pdfs(local_dir)
                    if destination in ('nube', 'ambos') and copied:
                        for name in copied:
                            ok, err = _upload(os.path.join(local_dir, name), key)
                            if not ok:
                                results[key] = (False, f"Copiados {len(copied)} PDF(s) local; error al subir: {err}")
                                break
                            try:
                                self.db.mark_donation_receipt_uploaded(name)
                            except Exception:
                                pass
                        else:
                            results[key] = (True, f"{len(copied)} PDF(s) nuevo(s) respaldado(s)")
                    else:
                        results[key] = (True, f"{len(copied)} PDF(s) nuevo(s) copiado(s) localmente" if copied else "Sin PDFs nuevos que respaldar")
                    self._cleanup_old(local_dir, keep)
                    if progress_cb:
                        progress_cb(key, *results[key])
                    continue

                filename = f"{key}_{ts}.xlsx"
                filepath = os.path.join(local_dir, filename)

                if key == 'libros':
                    self._gen_libros(filepath)
                elif key == 'prestamos_activos':
                    self._gen_prestamos_activos(filepath)
                elif key == 'prestamos':
                    self._gen_prestamos(filepath)
                elif key == 'deudores':
                    self._gen_deudores(filepath)
                elif key == 'prestamos_semestral':
                    self._gen_prestamos_semestral(filepath)
                elif key == 'prestamos_por_mes':
                    self._gen_prestamos_por_mes(filepath)
                elif key == 'deudores_por_mes':
                    self._gen_deudores_por_mes(filepath)
                elif key == 'libros_por_mes':
                    self._gen_libros_por_mes(filepath)
                elif key == 'reporte_mensual':
                    fixed_month = fixed_year = None
                    if cfg.get('reporte_mensual_modo') == 'fijo':
                        fixed_month = int(cfg.get('reporte_mensual_mes') or datetime.now().month)
                        fixed_year = int(cfg.get('reporte_mensual_anio') or datetime.now().year)
                    month, year = self._gen_reporte_mensual(filepath, month=fixed_month, year=fixed_year)
                    new_name = f"reporte_mensual_{year}_{month:02d}_{ts}.xlsx"
                    new_path = os.path.join(local_dir, new_name)
                    os.replace(filepath, new_path)
                    filepath = new_path

                self._cleanup_old(local_dir, keep, prefix=key)

                cloud_msg = ""
                if destination in ('nube', 'ambos'):
                    if key == 'libros':
                        ok, err = self._upload_to_gdrive_folder(
                            filepath, key, upload_progress_cb=upload_progress_cb,
                            target_folder_id=month_gdrive_folder_id)
                    else:
                        ok, err = _upload(filepath, key)
                    cloud_msg = " (subido a Drive)" if ok else f" (ERROR al subir a Drive: {err})"

                if destination == 'nube':
                    if 'ERROR' not in cloud_msg:
                        try:
                            os.remove(filepath)
                        except Exception:
                            pass

                results[key] = (True, f"Generado: {os.path.basename(filepath)}{cloud_msg}")
            except Exception as e:
                results[key] = (False, str(e))

            if progress_cb:
                progress_cb(key, *results[key])

        return results

class ReportsBackupProgressWindow:

    def __init__(self, parent, category_keys):
        self.win = tk.Toplevel(parent)
        self.win.title("☁️ Subiendo respaldos a Google Drive")
        self.win.configure(bg='white')
        self.win.resizable(False, False)
        self.win.transient(parent)
        self.win.grab_set()

        w, h = 460, 120 + len(category_keys) * 26
        self.win.geometry(f"{w}x{h}")

        header = tk.Frame(self.win, bg=UI_GOLD, height=44)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="☁️ Subiendo respaldos a Google Drive", font=('Arial', 12, 'bold'),
                 bg=UI_GOLD, fg='white').pack(side='left', padx=12, pady=8)

        body = tk.Frame(self.win, bg='white')
        body.pack(fill='both', expand=True, padx=14, pady=10)

        self.current_file_var = tk.StringVar(value="Preparando...")
        tk.Label(body, textvariable=self.current_file_var, font=('Arial', 9), bg='white',
                 fg=UI_TEXT, anchor='w').pack(fill='x')

        self.progress = ttk.Progressbar(body, orient='horizontal', mode='determinate',
                                         length=420, maximum=100)
        self.progress.pack(fill='x', pady=(4, 10))

        self.pct_var = tk.StringVar(value="0%")
        tk.Label(body, textvariable=self.pct_var, font=('Arial', 8), bg='white', fg=UI_GRAY).pack(anchor='e')

        list_frame = tk.Frame(body, bg='white')
        list_frame.pack(fill='both', expand=True, pady=(8, 0))

        self.status_labels = {}
        for key in category_keys:
            row = tk.Frame(list_frame, bg='white')
            row.pack(fill='x', pady=2)
            var = tk.StringVar(value=f"⏳ {key}: pendiente")
            lbl = tk.Label(row, textvariable=var, font=('Arial', 9), bg='white', fg=UI_GRAY, anchor='w')
            lbl.pack(fill='x')
            self.status_labels[key] = var

        self.close_btn = tk.Button(self.win, text="Cerrar", font=('Arial', 9), bg=UI_GOLD, fg='white', bd=0,
                                    state='disabled', command=self.win.destroy)
        self.close_btn.pack(pady=(0, 10))

        self.win.update_idletasks()

    def update_file_progress(self, filename, pct):
        def _do():
            self.current_file_var.set(f"Subiendo: {filename}")
            self.progress['value'] = pct
            self.pct_var.set(f"{pct}%")
            self.win.update_idletasks()
        try:
            self.win.after(0, _do)
        except Exception:
            pass

    def mark_category_done(self, cat_key, ok, detail):
        def _do():
            var = self.status_labels.get(cat_key)
            if var is None:
                return
            icon = "✅" if ok else "⛔"
            var.set(f"{icon} {cat_key}: {detail}")
            self.win.update_idletasks()
        try:
            self.win.after(0, _do)
        except Exception:
            pass

    def finish(self):
        self.current_file_var.set("✅ Proceso completado")
        self.progress['value'] = 100
        self.pct_var.set("100%")
        self.close_btn.configure(state='normal')
        self.win.update_idletasks()


class ReportsBackupConfigWindow:

    def __init__(self, parent, reports_manager, gdrive_manager):
        self.parent = parent
        self.rm = reports_manager
        self.gdrive_manager = gdrive_manager
        self.cfg = self.rm.get_config()

        self.win = tk.Toplevel(parent)
        self.win.title("🗂️ Respaldo automático de reportes")
        self.win.transient(parent)
        self.win.grab_set()
        self.win.configure(bg='#F3F6FC')
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        width, height = min(1100, max(640, sw - 48)), min(860, max(520, sh - 72))
        self.wrap_width = max(360, width - 150)
        self.win.geometry(f"{width}x{height}+{(sw-width)//2}+{(sh-height)//2}")
        self.win.minsize(min(640, width), min(520, height))

        self._build_ui()

    def _build_ui(self):
        header = tk.Frame(self.win, bg=UI_BORDO, height=56)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="🗂️ Respaldo automático de reportes", font=('Segoe UI', 13, 'bold'),
                 bg=UI_BORDO, fg=UI_BG).pack(padx=16, pady=10, anchor='w')

        canvas_holder = tk.Frame(self.win, bg=UI_BG)
        canvas_holder.pack(fill='both', expand=True)
        canvas = tk.Canvas(canvas_holder, bg=UI_BG, highlightthickness=0)
        scroll = ttk.Scrollbar(canvas_holder, orient='vertical', command=canvas.yview)
        body = tk.Frame(canvas, bg=UI_BG)
        body.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        body_window = canvas.create_window((0, 0), window=body, anchor='nw')
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(body_window, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side='left', fill='both', expand=True, padx=(14, 0))
        scroll.pack(side='right', fill='y')

        def _on_mousewheel(event):
            delta = getattr(event, 'delta', 0)
            if delta:
                steps = -1 if delta > 0 else 1
            else:
                steps = -1 if getattr(event, 'num', None) == 4 else 1
            canvas.yview_scroll(steps, 'units')
            return 'break'

        def _bind_wheel_tree(widget):
            for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                widget.bind(sequence, _on_mousewheel, add='+')
            for child in widget.winfo_children():
                _bind_wheel_tree(child)

        self._touch_drag = {'armed': False, 'dragging': False, 'x': 0, 'y': 0}
        _DRAG_THRESHOLD = 6

        def _drag_start(event):
            self._touch_drag['armed'] = True
            self._touch_drag['dragging'] = False
            self._touch_drag['x'] = event.x_root
            self._touch_drag['y'] = event.y_root
            canvas.scan_mark(event.x, event.y)

        def _drag_move(event):
            if not self._touch_drag['armed']:
                return
            if not self._touch_drag['dragging']:
                moved = abs(event.y_root - self._touch_drag['y']) + abs(event.x_root - self._touch_drag['x'])
                if moved < _DRAG_THRESHOLD:
                    return
                self._touch_drag['dragging'] = True
            canvas.scan_dragto(event.x, event.y, gain=1)

        def _drag_end(event):
            self._touch_drag['armed'] = False
            self._touch_drag['dragging'] = False

        canvas.bind('<ButtonPress-1>', _drag_start)
        canvas.bind('<B1-Motion>', _drag_move)
        canvas.bind('<ButtonRelease-1>', _drag_end)

        top = tk.LabelFrame(body, text="General", font=('Segoe UI', 10, 'bold'),
                             bg=UI_BG, fg=UI_BORDO, padx=12, pady=10)
        top.pack(fill='x', pady=(12, 10), padx=4)

        self.enabled_var = tk.BooleanVar(value=self.cfg.get('enabled', False))
        tk.Checkbutton(top, text="Activar respaldo automático de reportes",
                        variable=self.enabled_var, font=('Segoe UI', 10, 'bold'),
                        bg=UI_BG, fg=UI_TEXT, selectcolor=UI_BG).pack(anchor='w')

        dest_frame = tk.Frame(top, bg=UI_BG)
        dest_frame.pack(anchor='w', pady=(8, 0))
        tk.Label(dest_frame, text="Guardar en:", font=('Segoe UI', 9, 'bold'),
                  bg=UI_BG, fg=UI_TEXT).pack(side='left', padx=(0, 8))
        self.dest_var = tk.StringVar(value=self.cfg.get('destination', 'local'))
        for val, label in [('local', 'Solo local'), ('nube', 'Solo nube'), ('ambos', 'Local + Nube')]:
            tk.Radiobutton(dest_frame, text=label, variable=self.dest_var, value=val,
                            font=('Segoe UI', 9), bg=UI_BG, fg=UI_TEXT, selectcolor=UI_BG).pack(side='left', padx=4)

        sched = tk.LabelFrame(body, text="Horario", font=('Segoe UI', 10, 'bold'),
                               bg=UI_BG, fg=UI_BORDO, padx=12, pady=10)
        sched.pack(fill='x', pady=(0, 10), padx=4)

        self.mode_var = tk.StringVar(value=self.cfg.get('schedule_mode', 'daily'))

        daily_row = tk.Frame(sched, bg=UI_BG)
        daily_row.pack(anchor='w', fill='x', pady=2)
        tk.Radiobutton(daily_row, text="Diario a las", variable=self.mode_var, value='daily',
                        font=('Segoe UI', 9), bg=UI_BG, fg=UI_TEXT, selectcolor=UI_BG).pack(side='left')
        self.hour_spin = ttk.Spinbox(daily_row, from_=0, to=23, width=4, format="%02.0f", state='readonly')
        self.hour_spin.set(f"{int(self.cfg.get('hour', 3)):02d}")
        self.hour_spin.pack(side='left', padx=(6, 2))
        tk.Label(daily_row, text=":", bg=UI_BG).pack(side='left')
        self.minute_spin = ttk.Spinbox(daily_row, from_=0, to=59, width=4, format="%02.0f", state='readonly')
        self.minute_spin.set(f"{int(self.cfg.get('minute', 0)):02d}")
        self.minute_spin.pack(side='left', padx=(2, 0))

        interval_row = tk.Frame(sched, bg=UI_BG)
        interval_row.pack(anchor='w', fill='x', pady=2)
        tk.Radiobutton(interval_row, text="Cada", variable=self.mode_var, value='interval',
                        font=('Segoe UI', 9), bg=UI_BG, fg=UI_TEXT, selectcolor=UI_BG).pack(side='left')
        self.interval_spin = ttk.Spinbox(interval_row, from_=1, to=168, width=5, state='readonly')
        self.interval_spin.set(str(int(self.cfg.get('interval_hours', 24))))
        self.interval_spin.pack(side='left', padx=(6, 4))
        tk.Label(interval_row, text="horas", bg=UI_BG, fg=UI_TEXT, font=('Segoe UI', 9)).pack(side='left')

        keep_row = tk.Frame(sched, bg=UI_BG)
        keep_row.pack(anchor='w', fill='x', pady=(8, 0))
        tk.Label(keep_row, text="Conservar los últimos", font=('Segoe UI', 9),
                  bg=UI_BG, fg=UI_TEXT).pack(side='left')
        self.keep_spin = ttk.Spinbox(keep_row, from_=1, to=200, width=5, state='readonly')
        self.keep_spin.set(str(int(self.cfg.get('keep_last', 12))))
        self.keep_spin.pack(side='left', padx=6)
        tk.Label(keep_row, text="archivo(s) por categoría", font=('Segoe UI', 9),
                  bg=UI_BG, fg=UI_TEXT).pack(side='left')

        monthly_frame = tk.LabelFrame(body, text="Reporte mensual de libros — período", font=('Segoe UI', 10, 'bold'),
                                       bg=UI_BG, fg=UI_BORDO, padx=12, pady=10)
        monthly_frame.pack(fill='x', pady=(0, 10), padx=4)

        self.monthly_mode_var = tk.StringVar(value=self.cfg.get('reporte_mensual_modo', 'auto'))

        auto_row = tk.Frame(monthly_frame, bg=UI_BG)
        auto_row.pack(anchor='w', fill='x', pady=2)
        tk.Radiobutton(auto_row, text="Automático (siempre el mes anterior al actual)",
                        variable=self.monthly_mode_var, value='auto',
                        font=('Segoe UI', 9), bg=UI_BG, fg=UI_TEXT, selectcolor=UI_BG,
                        command=self._toggle_monthly_mode).pack(side='left')

        fijo_row = tk.Frame(monthly_frame, bg=UI_BG)
        fijo_row.pack(anchor='w', fill='x', pady=2)
        tk.Radiobutton(fijo_row, text="Mes/año fijo:", variable=self.monthly_mode_var, value='fijo',
                        font=('Segoe UI', 9), bg=UI_BG, fg=UI_TEXT, selectcolor=UI_BG,
                        command=self._toggle_monthly_mode).pack(side='left')
        self.monthly_month_spin = ttk.Spinbox(fijo_row, from_=1, to=12, width=4, format="%02.0f")
        self.monthly_month_spin.set(f"{int(self.cfg.get('reporte_mensual_mes', datetime.now().month)):02d}")
        self.monthly_month_spin.pack(side='left', padx=(6, 2))
        tk.Label(fijo_row, text="/", bg=UI_BG, fg=UI_TEXT).pack(side='left')
        self.monthly_year_spin = ttk.Spinbox(fijo_row, from_=2000, to=2100, width=6)
        self.monthly_year_spin.set(str(int(self.cfg.get('reporte_mensual_anio', datetime.now().year))))
        self.monthly_year_spin.pack(side='left', padx=(2, 0))

        tk.Label(monthly_frame, text="Aplica al respaldo automático y a \"Ejecutar ahora\". La pestaña "
                                      "\"Reporte Mensual de Libros\" siempre deja elegir mes/año aparte.",
                  font=('Segoe UI', 8), bg=UI_BG, fg=UI_GRAY, wraplength=self.wrap_width, justify='left').pack(anchor='w', pady=(6, 0))

        cats_frame = tk.LabelFrame(body, text="Carpetas por categoría", font=('Segoe UI', 10, 'bold'),
                                    bg=UI_BG, fg=UI_BORDO, padx=12, pady=10)
        cats_frame.pack(fill='x', pady=(0, 10), padx=4)

        tk.Label(cats_frame, text="Elige o crea, para cada tipo de reporte, la carpeta local y/o "
                                   "de Drive donde se guardará por separado.",
                  font=('Segoe UI', 8), bg=UI_BG, fg=UI_GRAY, wraplength=self.wrap_width, justify='left').pack(
            anchor='w', pady=(0, 8))

        self.category_widgets = {}
        for cat in REPORT_CATEGORIES:
            self._build_category_row(cats_frame, cat)

        run_frame = tk.LabelFrame(body, text="Ejecutar ahora", font=('Segoe UI', 10, 'bold'),
                                   bg=UI_BG, fg=UI_BORDO, padx=12, pady=10)
        run_frame.pack(fill='x', pady=(0, 16), padx=4)

        tk.Button(run_frame, text="▶️ Generar y respaldar todo ahora", font=('Segoe UI', 9, 'bold'),
                  bg=UI_BORDO, fg='white', bd=0, padx=14, pady=6, cursor='hand2',
                  activebackground='#2563C2', command=self._run_now).pack(anchor='w')

        self.run_result = tk.Text(run_frame, height=6, font=('Consolas', 9), relief='solid', bd=1, wrap='word')
        self.run_result.pack(fill='x', pady=(8, 0))
        self.run_result.configure(state='disabled')

        _bind_wheel_tree(body)
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            canvas.bind(sequence, _on_mousewheel, add='+')
        canvas.configure(scrollregion=canvas.bbox('all'))

        footer = tk.Frame(self.win, bg=UI_BG)
        footer.pack(fill='x', padx=14, pady=12, side='bottom')
        tk.Button(footer, text="💾 Guardar configuración", font=('Segoe UI', 10, 'bold'),
                  bg=UI_GREEN, fg='white', bd=0, padx=16, pady=8,
                  activebackground=UI_GREEN_DARK, cursor='hand2',
                  command=self._save).pack(side='left', fill='x', expand=True, padx=(0, 4))
        tk.Button(footer, text="Cerrar", font=('Segoe UI', 10), bg=UI_GRAY, fg='white',
                  bd=0, padx=16, pady=8, activebackground=UI_GRAY_DARK, cursor='hand2',
                  command=self.win.destroy).pack(side='left', fill='x', expand=True, padx=(4, 0))

    def _build_category_row(self, parent, cat):
        key = cat['key']
        entry_cfg = self.cfg['categories'].get(key, {})
        cat_enabled = self.cfg.get('enabled_categories', {}).get(key, True)

        row = tk.Frame(parent, bg='#EEF3FF', bd=1, relief='solid')
        row.pack(fill='x', pady=4)

        title = cat['label'] + ("" if cat['auto'] else "  (espejo de PDFs ya generados)")
        title_row = tk.Frame(row, bg='#EEF3FF')
        title_row.pack(fill='x', padx=4, pady=(4, 0))
        cat_enabled_var = tk.BooleanVar(value=cat_enabled)
        tk.Checkbutton(title_row, text=title, variable=cat_enabled_var, font=('Segoe UI', 9, 'bold'),
                        bg='#EEF3FF', fg=UI_TEXT, selectcolor='#EEF3FF', anchor='w',
                        command=lambda k=key, v=cat_enabled_var: self._toggle_category(k, v)
                        ).pack(fill='x', padx=4, pady=(2, 2))

        local_row = tk.Frame(row, bg='#EEF3FF')
        local_row.pack(fill='x', padx=8, pady=2)
        tk.Label(local_row, text="Local:", font=('Segoe UI', 8), bg='#EEF3FF', fg=UI_GRAY, width=6, anchor='w').pack(side='left')
        local_var = tk.StringVar(value=entry_cfg.get('local_dir', '') or "(carpeta por defecto)")
        tk.Label(local_row, textvariable=local_var, font=('Segoe UI', 8), bg='white', fg=UI_TEXT,
                  relief='solid', bd=1, anchor='w', padx=4).pack(side='left', fill='x', expand=True, padx=(0, 6))
        tk.Button(local_row, text="📁 Elegir...", font=('Segoe UI', 8), bg=UI_BLUE, fg='white', bd=0,
                  padx=8, pady=2, cursor='hand2', activebackground=UI_BLUE_DARK,
                  command=lambda k=key, v=local_var: self._choose_local_dir(k, v)).pack(side='left')

        gdrive_row = tk.Frame(row, bg='#EEF3FF')
        gdrive_row.pack(fill='x', padx=8, pady=(2, 8))
        tk.Label(gdrive_row, text="Nube:", font=('Segoe UI', 8), bg='#EEF3FF', fg=UI_GRAY, width=6, anchor='w').pack(side='left')
        gdrive_var = tk.StringVar(value=entry_cfg.get('gdrive_folder_name', '') or "(se creará automáticamente)")
        tk.Label(gdrive_row, textvariable=gdrive_var, font=('Segoe UI', 8), bg='white', fg=UI_TEXT,
                  relief='solid', bd=1, anchor='w', padx=4).pack(side='left', fill='x', expand=True, padx=(0, 6))
        tk.Button(gdrive_row, text="☁️ Elegir en Drive...", font=('Segoe UI', 8), bg=UI_BORDO, fg='white', bd=0,
                  padx=8, pady=2, cursor='hand2', activebackground='#2563C2',
                  command=lambda k=key, v=gdrive_var: self._choose_gdrive_folder(k, v)).pack(side='left')

        self.category_widgets[key] = {'local_var': local_var, 'gdrive_var': gdrive_var, 'enabled_var': cat_enabled_var}

    def _toggle_category(self, cat_key, var):
        self.rm.set_enabled_categories({cat_key: var.get()})
        self.cfg = self.rm.get_config()

    def _choose_local_dir(self, cat_key, var):
        path = filedialog.askdirectory(title=f"Carpeta local para: {cat_key}", parent=self.win)
        if not path:
            return
        var.set(path)
        self.rm.set_category_folder(cat_key, local_dir=path)

    def _choose_gdrive_folder(self, cat_key, var):
        if not (self.gdrive_manager and self.gdrive_manager.is_connected()):
            if not self.gdrive_manager.load_saved_session():
                messagebox.showwarning(
                    "Sin conexión",
                    "Conecta primero tu cuenta de Google Drive desde\n☰ Menú > Configurar Respaldo en la Nube.",
                    parent=self.win
                )
                return
        def _on_pick(folder_id, folder_name):
            var.set(folder_name)
            self.rm.set_category_folder(cat_key, gdrive_folder_id=folder_id, gdrive_folder_name=folder_name)

        GDriveFolderPickerWindow(self.win, self.gdrive_manager, on_select=_on_pick)

    def _run_now(self):
        self._persist_general_config()

        self.run_result.configure(state='normal')
        self.run_result.delete('1.0', tk.END)
        if self.dest_var.get() == 'local':
            self.run_result.insert(tk.END, "⚠️ Destino = 'Solo local': no se subirá nada a Drive. "
                                            "Cambia a 'Solo nube' o 'Local + Nube' arriba si quieres respaldo en la nube.\n")
        self.run_result.insert(tk.END, "Ejecutando...\n")
        self.run_result.configure(state='disabled')
        self.win.update_idletasks()

        def _progress(cat_key, ok, detail):
            self.run_result.configure(state='normal')
            icon = "✅" if ok else "⛔"
            self.run_result.insert(tk.END, f"{icon} {cat_key}: {detail}\n")
            self.run_result.see(tk.END)
            self.run_result.configure(state='disabled')
            self.win.update_idletasks()

        targets = [key for key, widgets in self.category_widgets.items()
                   if widgets['enabled_var'].get()]
        if not targets:
            self.run_result.configure(state='normal')
            self.run_result.insert(tk.END, "⚠️ No hay ninguna categoría seleccionada para respaldar.\n")
            self.run_result.configure(state='disabled')
            return
        show_upload_progress = self.dest_var.get() in ('nube', 'ambos')

        if show_upload_progress:
            progress_win = ReportsBackupProgressWindow(self.win, targets)

            def _on_progress(cat_key, ok, detail):
                progress_win.mark_category_done(cat_key, ok, detail)
                _progress(cat_key, ok, detail)

            def _on_upload_progress(filename, pct):
                progress_win.update_file_progress(filename, pct)

            def _worker():
                try:
                    self.rm.run_backup_cycle(categories=targets, progress_cb=_on_progress, upload_progress_cb=_on_upload_progress)
                finally:
                    self.win.after(0, progress_win.finish)

            threading.Thread(target=_worker, daemon=True).start()
        else:
            self.rm.run_backup_cycle(categories=targets, progress_cb=_progress)

    def _to_int(self, raw, minimum, maximum, default):
        try:
            val = int(round(float(str(raw).strip())))
        except (ValueError, TypeError):
            return default
        return max(minimum, min(maximum, val))

    def _toggle_monthly_mode(self):
        pass  # los Spinbox de mes/año siempre quedan visibles y editables;
              # solo importa el valor de self.monthly_mode_var al guardar.

    def _persist_general_config(self):
        hour = self._to_int(self.hour_spin.get(), 0, 23, int(self.cfg.get('hour', 3)))
        minute = self._to_int(self.minute_spin.get(), 0, 59, int(self.cfg.get('minute', 0)))
        interval_hours = self._to_int(self.interval_spin.get(), 1, 168, int(self.cfg.get('interval_hours', 24)))
        keep_last = self._to_int(self.keep_spin.get(), 1, 200, int(self.cfg.get('keep_last', 12)))
        monthly_month = self._to_int(self.monthly_month_spin.get(), 1, 12, int(self.cfg.get('reporte_mensual_mes', datetime.now().month)))
        monthly_year = self._to_int(self.monthly_year_spin.get(), 2000, 2100, int(self.cfg.get('reporte_mensual_anio', datetime.now().year)))

        self.rm.set_config(
            enabled=self.enabled_var.get(),
            destination=self.dest_var.get(),
            schedule_mode=self.mode_var.get(),
            hour=hour, minute=minute,
            interval_hours=interval_hours,
            keep_last=keep_last,
            reporte_mensual_modo=self.monthly_mode_var.get(),
            reporte_mensual_mes=monthly_month,
            reporte_mensual_anio=monthly_year,
        )
        self.cfg = self.rm.get_config()

    def _save(self):
        self._persist_general_config()
        self.rm.apply_schedule()
        messagebox.showinfo("Guardado", "Configuración de respaldo de reportes guardada.", parent=self.win)



class UserManager:
    def __init__(self, users_file=USERS_PATH):
        self.users_file = users_file
        self.users = self.load_users()
        self._failed: dict = {}

    def load_users(self):
        if os.path.exists(self.users_file):
            try:
                with open(self.users_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if data:
                        has_superadmin = any(info.get('role') == 'superadmin' for info in data.values())
                        if not has_superadmin:
                            for username, info in data.items():
                                if info.get('role') == 'admin':
                                    info['role'] = 'superadmin'
                                    self.save_users()
                                    break
                    return data
            except Exception:
                return {}
        return {}

    def save_users(self):
        _write_file_restricted(
            self.users_file,
            json.dumps(self.users, indent=2, ensure_ascii=False)
        )

    def hash_password(self, password: str) -> str:
        salt = secrets.token_hex(32)
        dk = hashlib.pbkdf2_hmac(
            'sha256', password.encode('utf-8'),
            salt.encode('utf-8'), PBKDF2_ITERATIONS
        )
        return f"{salt}:{base64.b64encode(dk).decode()}"

    def verify_password(self, password: str, stored_hash: str) -> bool:
        try:
            salt, hash_val = stored_hash.split(':', 1)
            dk = hashlib.pbkdf2_hmac(
                'sha256', password.encode('utf-8'),
                salt.encode('utf-8'), PBKDF2_ITERATIONS
            )
            return secrets.compare_digest(
                base64.b64encode(dk).decode(), hash_val
            )
        except Exception:
            return False

    @staticmethod
    def validate_password_policy(password: str):
        if len(password) < 8:
            return False, "La contraseña debe tener al menos 8 caracteres"
        if not any(c.isdigit() for c in password):
            return False, "La contraseña debe contener al menos un número"
        if not any(c.isalpha() for c in password):
            return False, "La contraseña debe contener al menos una letra"
        return True, ""

    def _is_locked(self, username: str) -> bool:
        info = self._failed.get(username)
        if not info:
            return False
        user_data = self.users.get(username, {})
        if user_data.get('permanently_locked'):
            return True
        if info.get('count', 0) >= STAGE1_ATTEMPTS and not info.get('permanent'):
            remaining = info['locked_until'] - time.time()
            if remaining > 0:
                return True
        return False

    def _register_failed(self, username: str):
        is_superadmin = self.users.get(username, {}).get('role') == 'superadmin'

        info = self._failed.setdefault(username, {'count': 0, 'locked_until': 0, 'permanent': False})
        info['count'] += 1
        count = info['count']

        if count == STAGE1_ATTEMPTS:
            info['locked_until'] = time.time() + STAGE1_LOCKOUT
            audit("LOGIN_BLOQUEADO_TEMP", username,
                  f"Acceso bloqueado temporalmente por {STAGE1_LOCKOUT} segundos ({STAGE1_LOCKOUT//60} min). Razón: {STAGE1_ATTEMPTS} intentos de contraseña fallidos consecutivos. La cuenta se desbloqueará automáticamente.")
        elif count >= STAGE2_ATTEMPTS:
            if is_superadmin:
                # El superadmin nunca queda en bloqueo PERMANENTE (nadie
                # podría desbloquearlo), pero cada tanda de fallos por
                # encima de STAGE2_ATTEMPTS extiende el bloqueo temporal,
                # frenando la fuerza bruta sin dejar la cuenta inservible.
                info['locked_until'] = time.time() + STAGE1_LOCKOUT
                audit("LOGIN_SUPERADMIN_BLOQUEO_EXTENDIDO", username,
                      f"La cuenta superadmin acumuló {count} intentos de contraseña fallidos. Se extendió el bloqueo temporal por {STAGE1_LOCKOUT//60} min adicionales. No se aplica bloqueo permanente a cuentas superadmin.")
            else:
                info['permanent'] = True
                info['locked_until'] = float('inf')
                if username in self.users:
                    self.users[username]['permanently_locked'] = True
                    self.save_users()
                audit("LOGIN_BLOQUEADO_PERMANENTE", username,
                      f"Cuenta BLOQUEADA PERMANENTEMENTE tras acumular {STAGE2_ATTEMPTS} intentos de contraseña incorrectos. Se requiere intervención de un Administrador para desbloquear la cuenta. El usuario NO podrá ingresar hasta que un admin la rehabilite.")

    def _reset_failed(self, username: str):
        self._failed.pop(username, None)

    def lockout_remaining(self, username: str) -> int:
        info = self._failed.get(username)
        if info and not info.get('permanent') and info.get('count', 0) >= STAGE1_ATTEMPTS:
            remaining = info['locked_until'] - time.time()
            return max(0, int(remaining))
        return 0

    def can_manage_user(self, manager_role: str, target_role: str) -> bool:
        if manager_role == 'superadmin':
            return True
        if manager_role == 'admin':
            return target_role == 'user'
        return False

    def unlock_user(self, username: str, admin_user: str, admin_role: str) -> tuple:
        if username not in self.users:
            return False, "Usuario no encontrado"
        
        target_role = self.users[username].get('role', 'user')
        
        if not self.can_manage_user(admin_role, target_role):
            return False, f"No tienes permisos para desbloquear usuarios con rol '{target_role}'"
        
        if not self.users[username].get('permanently_locked'):
            return False, "El usuario no está bloqueado permanentemente"
        
        self.users[username]['permanently_locked'] = False
        self.users[username]['must_change_password'] = True
        self.save_users()
        self._failed.pop(username, None)
        audit("USUARIO_DESBLOQUEADO", admin_user, f"El administrador '{admin_user}' desbloqueó la cuenta de '{username}'. El usuario deberá establecer una nueva contraseña en su próximo inicio de sesión antes de poder acceder al sistema.")
        return True, "Usuario desbloqueado. Debe cambiar su contraseña antes de ingresar."

    def create_user(self, username: str, password: str, role: str = 'user', creator_role: str = None):
        username = username.strip()
        if not username:
            return False, "El nombre de usuario no puede estar vacío"
        if username in self.users:
            return False, "El usuario ya existe"
        if not password:
            return False, "La contraseña no puede estar vacía"
        
        if role == 'superadmin':
            if creator_role != 'superadmin' and creator_role != 'system':
                return False, "Solo un SuperAdmin puede crear otro SuperAdmin"
            if creator_role != 'system':
                if any(info.get('role') == 'superadmin' for info in self.users.values()):
                    if not messagebox.askyesno("Advertencia", "Ya existe un SuperAdmin. ¿Estás seguro de crear otro?"):
                        return False, "Operación cancelada"
        elif role == 'admin' and creator_role != 'superadmin' and creator_role != 'system':
            return False, "Solo un SuperAdmin puede crear Administradores"
        
        ok, msg = self.validate_password_policy(password)
        if not ok:
            return False, msg
        
        self.users[username] = {
            'password': self.hash_password(password),
            'role': role,
            'created_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        self.save_users()
        audit("USUARIO_CREADO", username, f"Nueva cuenta de usuario creada con rol '{role}' por el perfil '{creator_role}'. Fecha de creación: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}.")
        return True, "Usuario creado"

    def authenticate(self, username: str, password: str):
        if self.users.get(username, {}).get('permanently_locked'):
            audit("LOGIN_INTENTO_EN_BLOQUEADA", username, "Se intentó iniciar sesión en una cuenta que ya se encuentra BLOQUEADA PERMANENTEMENTE. El intento fue rechazado automáticamente. Se requiere intervención del administrador para rehabilitar el acceso.")
            return False, "PERM_LOCKED"
        if self._is_locked(username):
            info = self._failed.get(username, {})
            if info.get('permanent'):
                return False, "PERM_LOCKED"
            secs = self.lockout_remaining(username)
            if secs > 0:
                mins = secs // 60
                return False, f"TEMP_LOCKED:{mins}:{secs % 60}"
            info['locked_until'] = 0

        if username not in self.users:
            hashlib.pbkdf2_hmac('sha256', b'dummy', b'salt', 1)
            self._register_failed(username)
            audit("LOGIN_FALLIDO", username, "Intento de inicio de sesión con un nombre de usuario que NO existe en el sistema. No se concedió acceso.")
            return False, None

        if self.verify_password(password, self.users[username]['password']):
            self._reset_failed(username)
            audit("LOGIN_EXITOSO", username, f"Acceso concedido correctamente. Rol asignado: {self.users[username]['role']}. Sesión iniciada.")
            role = self.users[username]['role']
            if self.users[username].get('must_change_password'):
                return True, f"MUST_CHANGE:{role}"
            return True, role

        self._register_failed(username)
        count = self._failed.get(username, {}).get('count', 0)
        audit("LOGIN_FALLIDO", username, f"Contraseña incorrecta. Intento número {count} de {STAGE2_ATTEMPTS} permitidos. Bloqueo temporal en {STAGE1_ATTEMPTS} intentos, permanente en {STAGE2_ATTEMPTS}.")
        return False, None

    def delete_user(self, username: str, current_user: str, current_role: str):
        if username == current_user:
            return False, "No puedes eliminar tu propio usuario"
        if username not in self.users:
            return False, "Usuario no encontrado"
        
        target_role = self.users[username]['role']
        
        if not self.can_manage_user(current_role, target_role):
            return False, f"No tienes permisos para eliminar usuarios con rol '{target_role}'"
        
        if target_role == 'superadmin':
            superadmin_count = sum(1 for u in self.users.values() if u.get('role') == 'superadmin')
            if superadmin_count <= 1:
                return False, "No puedes eliminar al último SuperAdministrador"
        
        if target_role == 'admin':
            admin_count = sum(1 for u in self.users.values() if u.get('role') == 'admin')
            if admin_count <= 1:
                if not messagebox.askyesno("Advertencia", 
                    "Este es el último Administrador. ¿Estás seguro de eliminarlo?"):
                    return False, "Operación cancelada"
        
        del self.users[username]
        self.save_users()
        audit("USUARIO_ELIMINADO", current_user, f"El usuario '{current_user}' eliminó permanentemente la cuenta '{username}' (rol original: {target_role}). Esta acción no se puede deshacer.")
        return True, "Usuario eliminado"

    def get_users(self, requester_role: str = None):
        if requester_role == 'superadmin':
            return {u: info['role'] for u, info in self.users.items()}
        elif requester_role == 'admin':
            return {u: info['role'] for u, info in self.users.items() if info['role'] == 'user'}
        else:
            return {}
    
    def get_all_users_for_superadmin(self):
        return {u: info['role'] for u, info in self.users.items()}

    def change_password(self, username: str, old_password: str, new_password: str):
        if username not in self.users:
            return False, "Usuario no encontrado"
        if not self.verify_password(old_password, self.users[username]['password']):
            return False, "Contraseña actual incorrecta"
        if not new_password:
            return False, "La nueva contraseña no puede estar vacía"
        ok, msg = self.validate_password_policy(new_password)
        if not ok:
            return False, msg
        self.users[username]['password'] = self.hash_password(new_password)
        self.save_users()
        audit("CONTRASEÑA_CAMBIADA", username, "El usuario cambió su propia contraseña a través del proceso de cambio personal. La contraseña anterior ya no es válida.")
        return True, "Contraseña cambiada"

    def change_password_admin(self, username: str, new_password: str, admin_role: str):
        if username not in self.users:
            return False, "Usuario no encontrado"
        
        target_role = self.users[username].get('role', 'user')
        
        if not self.can_manage_user(admin_role, target_role):
            return False, f"No tienes permisos para cambiar contraseña de usuarios con rol '{target_role}'"
        
        if not new_password:
            return False, "La contraseña no puede estar vacía"
        ok, msg = self.validate_password_policy(new_password)
        if not ok:
            return False, msg
        
        self.users[username]['password'] = self.hash_password(new_password)
        self.users[username].pop('permanently_locked', None)
        self.users[username].pop('must_change_password', None)
        self._failed.pop(username, None)
        self.save_users()
        audit("CONTRASEÑA_RESTABLECIDA_ADMIN", username, f"Un administrador con rol '{admin_role}' restableció la contraseña de este usuario. El bloqueo fue removido y el marcador de cambio obligatorio fue eliminado. Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}.")
        return True, "Contraseña cambiada"

    def update_user_role(self, username: str, new_role: str, admin_role: str, admin_user: str) -> tuple:
        if admin_role != 'superadmin':
            return False, "Solo el SuperAdmin puede cambiar roles de usuarios"
        
        if username not in self.users:
            return False, "Usuario no encontrado"
        
        old_role = self.users[username]['role']
        
        if old_role == 'superadmin' and new_role != 'superadmin':
            superadmin_count = sum(1 for u in self.users.values() if u.get('role') == 'superadmin')
            if superadmin_count <= 1:
                return False, "No puedes cambiar el rol del último SuperAdministrador"
        
        self.users[username]['role'] = new_role
        self.save_users()
        audit("ROL_MODIFICADO", admin_user, f"El SuperAdministrador '{admin_user}' cambió el rol del usuario '{username}' de '{old_role}' a '{new_role}'. El cambio aplica en el próximo inicio de sesión del usuario afectado.")
        return True, f"Rol de '{username}' cambiado a '{new_role}'"

    def has_admin(self):
        return any(info['role'] in ['admin', 'superadmin'] for info in self.users.values())
    
    def get_superadmin_count(self):
        return sum(1 for info in self.users.values() if info.get('role') == 'superadmin')


                                                                
class ModernAdminPanel:
    def __init__(self, parent, user_manager, current_user, current_role):
        self.parent = parent
        self.user_manager = user_manager
        self.current_user = current_user
        self.current_role = current_role

        self.COLOR_PRIMARY = '#1746A2'
        self.COLOR_PRIMARY_LIGHT = '#2563C2'
        self.COLOR_BG = '#F3F6FC'
        self.COLOR_CARD = '#ffffff'
        self.COLOR_TEXT = '#15264B'
        self.COLOR_ACCENT = '#2E5AAC'
        self.COLOR_SUCCESS = '#1746A2'
        self.COLOR_DANGER = '#C74444'
        self.COLOR_GRAY = '#66758D'
        self.COLOR_SUPERADMIN = '#1746A2'

        self.dialog = tk.Toplevel(parent)
        title = "Administración de Usuarios - Libradat"
        if current_role == 'superadmin':
            title = "SUPERADMIN - Administración Total del Sistema"
        self.dialog.title(title)
        self.dialog.geometry("1300x800")
        self.dialog.minsize(1150, 700)
        self.dialog.resizable(True, True)
        self.dialog.configure(bg=self.COLOR_BG)

        def _maximize():
            try:
                                                                          
                                                                        
                                                                        
                                                                         
                                                                          
                                                                        
                                                                    
                                                           
                self.dialog.state('zoomed')
            except tk.TclError:
                sw = self.dialog.winfo_screenwidth()
                sh = self.dialog.winfo_screenheight()
                self.dialog.geometry(f"{sw}x{sh}+0+0")
            self.dialog.transient(parent)
            self.dialog.grab_set()

        self.dialog.update_idletasks()
        self.dialog.after(10, _maximize)

        header_canvas = tk.Canvas(self.dialog, width=900, height=90,
                                  bg='#102B63', highlightthickness=0)
        header_canvas.pack(fill='x')
        
        icon = "👑" if current_role == 'superadmin' else "👥"
        header_canvas.create_text(40, 45, text=icon, font=('Segoe UI', 30), fill='#F3F6FC', anchor='w')
        
        if current_role == 'superadmin':
            header_canvas.create_text(95, 35, text="Panel de SuperAdministrador", font=('Arial', 19, 'bold'), fill='#F3F6FC', anchor='w')
            header_canvas.create_text(97, 62, text="Control total del sistema - Gestión de todos los usuarios y roles", font=('Arial', 9), fill='#DBE7FF', anchor='w')
        else:
            header_canvas.create_text(95, 35, text="Administración de Usuarios", font=('Arial', 19, 'bold'), fill='#F3F6FC', anchor='w')
            header_canvas.create_text(97, 62, text="Gestiona usuarios del sistema (solo usuarios normales)", font=('Arial', 9), fill='#DBE7FF', anchor='w')

        main_frame = tk.Frame(self.dialog, bg=self.COLOR_BG)
        main_frame.pack(fill='both', expand=True, padx=20, pady=20)

        left_col = tk.Frame(main_frame, bg=self.COLOR_BG)
        left_col.pack(side='left', fill='y', padx=(0, 15))

        create_card = tk.Frame(left_col, bg=self.COLOR_CARD, relief='solid', bd=1, width=350)
        create_card.pack(fill='both', expand=True)
        create_card.pack_propagate(False)

        card_head = tk.Frame(create_card, bg=self.COLOR_PRIMARY, height=50)
        card_head.pack(fill='x')
        card_head.pack_propagate(False)
        tk.Label(card_head, text="➕ Crear Nuevo Usuario", font=('Arial', 12, 'bold'),
                 bg=self.COLOR_PRIMARY, fg='#F3F6FC').pack(side='left', padx=15, expand=True, anchor='w')

        form_inner = tk.Frame(create_card, bg=self.COLOR_CARD)
        form_inner.pack(fill='both', expand=True, padx=20, pady=15)

        self._field_label(form_inner, "Usuario")
        self.new_username = self._modern_entry(form_inner)

        self._field_label(form_inner, "Contraseña")
        pass_frame = tk.Frame(form_inner, bg=self.COLOR_CARD)
        pass_frame.pack(fill='x', pady=(0, 12))
        self.new_password = tk.Entry(pass_frame, font=('Arial', 11), show="•",
                                     relief='solid', bd=1, bg='#ffffff')
        self.new_password.pack(side='left', fill='x', expand=True, ipady=6)
        self.show_pass_var = False
        self.toggle_btn = tk.Button(pass_frame, text="👁", font=('Arial', 10), bd=0,
                                    bg='#DBE7FF', fg=self.COLOR_PRIMARY, cursor='hand2',
                                    activebackground='#C7D8FF',
                                    command=self.toggle_password)
        self.toggle_btn.pack(side='left', fill='y', padx=(4, 0))

        self._field_label(form_inner, "Confirmar contraseña")
        _conf_frame = tk.Frame(form_inner, bg=self.COLOR_CARD)
        _conf_frame.pack(fill='x', pady=(0, 12))
        self.new_confirm = tk.Entry(_conf_frame, font=('Arial', 11), show="•",
                                    relief='solid', bd=1, bg='#ffffff')
        self.new_confirm.pack(side='left', fill='x', expand=True, ipady=6)
        _cv = [False]
        def _toggle_conf():
            _cv[0] = not _cv[0]
            self.new_confirm.config(show='' if _cv[0] else '•')
            _ceye.config(text='🙈' if _cv[0] else '👁')
        _ceye = tk.Button(_conf_frame, text='👁', font=('Arial', 11), bd=0,
                          bg='#DBE7FF', fg=self.COLOR_PRIMARY, activebackground='#C7D8FF',
                          cursor='hand2', command=_toggle_conf, relief='flat', padx=6)
        _ceye.pack(side='left', fill='y', padx=(3, 0))

        self.strength_label = tk.Label(form_inner, text="", font=('Arial', 8),
                                       bg=self.COLOR_CARD, fg=self.COLOR_GRAY, anchor='w')
        self.strength_label.pack(fill='x', pady=(0, 2))
        self.new_password.bind('<KeyRelease>', self.check_strength)

        tk.Label(form_inner, text="Mín. 8 caracteres, 1 letra y 1 número",
                 font=('Arial', 7, 'italic'), bg=self.COLOR_CARD, fg=self.COLOR_GRAY,
                 anchor='w').pack(fill='x', pady=(0, 8))

        gen_btn = tk.Button(form_inner, text="🎲 Generar contraseña segura", font=('Arial', 9),
                            bg='#3498db', fg='white', bd=0, padx=10, pady=5,
                            activebackground='#2980b9', cursor='hand2',
                            command=self.generate_password)
        gen_btn.pack(fill='x', pady=(0, 12))

        self._field_label(form_inner, "Rol del usuario")
        role_frame = tk.Frame(form_inner, bg=self.COLOR_CARD)
        role_frame.pack(fill='x', pady=(0, 15))
        self.selected_role = tk.StringVar(value='user')
        
        if self.current_role == 'superadmin':
            self.role_user_btn = tk.Button(role_frame, text="👤 Usuario", font=('Arial', 9, 'bold'),
                                           bd=1, relief='solid', cursor='hand2',
                                           command=lambda: self.set_role('user'))
            self.role_user_btn.pack(side='left', fill='x', expand=True, padx=(0, 3), ipady=5)
            
            self.role_admin_btn = tk.Button(role_frame, text="⚙️ Admin", font=('Arial', 9, 'bold'),
                                            bd=1, relief='solid', cursor='hand2',
                                            command=lambda: self.set_role('admin'))
            self.role_admin_btn.pack(side='left', fill='x', expand=True, padx=(3, 0), ipady=5)
            
            self.role_super_btn = tk.Button(role_frame, text="👑 SuperAdmin", font=('Arial', 9, 'bold'),
                                            bd=1, relief='solid', cursor='hand2',
                                            command=lambda: self.set_role('superadmin'))
            self.role_super_btn.pack(side='left', fill='x', expand=True, padx=(3, 0), ipady=5)
        else:
            self.role_user_btn = tk.Button(role_frame, text="👤 Usuario", font=('Arial', 9, 'bold'),
                                           bd=1, relief='solid', cursor='hand2',
                                           command=lambda: self.set_role('user'))
            self.role_user_btn.pack(side='left', fill='x', expand=True, ipady=5)
            self.selected_role.set('user')
        
        self.set_role('user')

        create_btn = tk.Button(form_inner, text="CREAR USUARIO", font=('Arial', 11, 'bold'),
                               bg=self.COLOR_PRIMARY, fg='#F3F6FC', bd=0, padx=15, pady=10,
                               activebackground=self.COLOR_PRIMARY_LIGHT, activeforeground='#ffffff',
                               cursor='hand2', command=self.create_user)
        create_btn.pack(fill='x', pady=(5, 0))
        self._hover(create_btn, self.COLOR_PRIMARY, self.COLOR_PRIMARY_LIGHT)

        right_col = tk.Frame(main_frame, bg=self.COLOR_BG)
        right_col.pack(side='left', fill='both', expand=True)

        list_card = tk.Frame(right_col, bg=self.COLOR_CARD, relief='solid', bd=1)
        list_card.pack(fill='both', expand=True)

        list_head = tk.Frame(list_card, bg=self.COLOR_PRIMARY, height=50)
        list_head.pack(fill='x')
        list_head.pack_propagate(False)
        tk.Label(list_head, text="📋 Usuarios del Sistema", font=('Arial', 12, 'bold'),
                 bg=self.COLOR_PRIMARY, fg='#F3F6FC').pack(side='left', padx=15)
        self.count_label = tk.Label(list_head, text="", font=('Arial', 9),
                                    bg=self.COLOR_PRIMARY, fg='#DBE7FF')
        self.count_label.pack(side='right', padx=15)

        search_frame = tk.Frame(list_card, bg=self.COLOR_CARD)
        search_frame.pack(fill='x', padx=12, pady=(10, 5))
        tk.Label(search_frame, text="🔍", bg=self.COLOR_CARD, font=('Arial', 11)).pack(side='left')
        self.search_var = tk.StringVar()
        self.search_var.trace_add('write', lambda *a: self.refresh_users())
        search_entry = tk.Entry(search_frame, textvariable=self.search_var, font=('Arial', 10),
                                relief='solid', bd=1)
        search_entry.pack(side='left', fill='x', expand=True, padx=5, ipady=4)

        tree_frame = tk.Frame(list_card, bg=self.COLOR_CARD)
        tree_frame.pack(fill='both', expand=True, padx=12, pady=(5, 12))

        style = ttk.Style()
        style.configure("Admin.Treeview", rowheight=32, font=('Arial', 10),
                        background='#ffffff', fieldbackground='#ffffff')
        style.configure("Admin.Treeview.Heading", font=('Arial', 10, 'bold'),
                        background=self.COLOR_ACCENT, foreground='white')

                                                                         
                                                                         
                                                                         
                                                                         
                                                                       
                                                                    
                                                                         
                     
        actions_bar = tk.Frame(tree_frame, bg=self.COLOR_CARD, width=140)
        actions_bar.pack(side='right', fill='y', padx=(10, 0))
        actions_bar.pack_propagate(False)

        cols = ('Usuario', 'Rol', 'Estado', 'Fecha Creación')
        self.user_tree = ttk.Treeview(tree_frame, columns=cols, show='headings',
                                      height=14, style="Admin.Treeview")
        widths = [160, 120, 130, 160]
        for col, w in zip(cols, widths):
            self.user_tree.heading(col, text=col)
            self.user_tree.column(col, width=w, anchor='center')
        self.user_tree.column('Usuario', anchor='w')

        self.user_tree.tag_configure('superadmin', background='#EAF0FF', foreground='#1746A2')
        self.user_tree.tag_configure('admin', background='#EAF0FF', foreground='#1746A2')
        self.user_tree.tag_configure('user', background='#ffffff')
        self.user_tree.tag_configure('locked', background='#fde8e8', foreground='#c0392b')

        self.user_tree.pack(side='left', fill='both', expand=True)
        self.user_tree._libradat_refresh_on_language_change = self.refresh_users
        scroll = tk.Scrollbar(tree_frame, orient='vertical', command=self.user_tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.pack(side='right', fill='y')
        self.user_tree.configure(yscrollcommand=scroll.set)

                                                                          
                                                                           
                                                                            
                                                                         
                                                                            
                                                                         
                                                                         
                                                  
        if self.current_role == 'superadmin':
            actions = [
                ("✏️ Editar",         self.edit_user,       '#1746A2', '#2563C2'),
                ("🔑 Contraseña",      self.change_password, self.COLOR_SUCCESS, '#2563C2'),
                ("🔓 Desbloquear",     self.unlock_user,     '#2E5AAC', '#2563C2'),
                ("👑 Rol rápido",      self.change_role,     '#1746A2', '#2563C2'),
            ]
            danger_actions = [
                ("🗑️ Eliminar",        self.delete_user,     self.COLOR_DANGER, '#9D3030'),
            ]
        else:
            actions = [
                ("✏️ Editar",         self.edit_user,       '#1746A2', '#2563C2'),
                ("🔑 Contraseña",      self.change_password, self.COLOR_SUCCESS, '#2563C2'),
                ("🔓 Desbloquear",     self.unlock_user,     '#2E5AAC', '#2563C2'),
            ]
            danger_actions = [
                ("🗑️ Eliminar",        self.delete_user,     self.COLOR_DANGER, '#9D3030'),
            ]

                                                                          
                                                                        
                                                                          
        for text, cmd, color, hover in actions:
            btn = tk.Button(actions_bar, text=text, font=('Arial', 9, 'bold'),
                            bg=color, fg='white', bd=0, padx=6, pady=9,
                            activebackground=hover, activeforeground='white',
                            cursor='hand2', command=cmd, wraplength=120,
                            justify='center', anchor='center')
            btn.pack(fill='x', pady=(0, 6))
            self._hover(btn, color, hover)

                                                                   
                                                                        
                                                                
        tk.Frame(actions_bar, bg='#DCE5F4', height=1).pack(fill='x', pady=(2, 8))

        for text, cmd, color, hover in danger_actions:
            btn = tk.Button(actions_bar, text=text, font=('Arial', 9, 'bold'),
                            bg=color, fg='white', bd=0, padx=6, pady=9,
                            activebackground=hover, activeforeground='white',
                            cursor='hand2', command=cmd, wraplength=120,
                            justify='center', anchor='center')
            btn.pack(fill='x', pady=(0, 6))
            self._hover(btn, color, hover)

                                                                          
                                                                   
                                         
        tk.Frame(actions_bar, bg=self.COLOR_CARD).pack(fill='both', expand=True)
        close_btn = tk.Button(actions_bar, text="❌ Cerrar", font=('Arial', 9, 'bold'),
                              bg=self.COLOR_GRAY, fg='white', bd=0, padx=6, pady=9,
                              activebackground='#95a5a6', activeforeground='white',
                              cursor='hand2', command=self.dialog.destroy, wraplength=120,
                              justify='center', anchor='center')
        close_btn.pack(fill='x', pady=(6, 0), side='bottom')
        self._hover(close_btn, self.COLOR_GRAY, '#95a5a6')

        self.refresh_users()

    def _field_label(self, parent, text):
        tk.Label(parent, text=text, font=('Arial', 9, 'bold'),
                 bg=self.COLOR_CARD, fg=self.COLOR_PRIMARY, anchor='w').pack(fill='x', pady=(0, 3))

    def _modern_entry(self, parent):
        entry = tk.Entry(parent, font=('Arial', 11), relief='solid', bd=1, bg='#ffffff')
        entry.pack(fill='x', pady=(0, 12), ipady=6)
        return entry

    def _hover(self, widget, normal, hover):
        foreground = widget.cget('fg')

        def apply_hover(active):
            try:
                if widget.cget('state') == 'disabled':
                    return
                background = hover if active else normal
                widget.configure(bg=background, fg=foreground,
                                 activebackground=hover, activeforeground=foreground)
            except tk.TclError:
                pass

        widget.bind("<Enter>", lambda e: apply_hover(True))
        widget.bind("<Leave>", lambda e: apply_hover(False))

    def set_role(self, role):
        self.selected_role.set(role)
        if self.current_role == 'superadmin':
            if role == 'user':
                self.role_user_btn.configure(bg=self.COLOR_PRIMARY, fg='#F3F6FC')
                if hasattr(self, 'role_admin_btn'):
                    self.role_admin_btn.configure(bg='#DBE7FF', fg=self.COLOR_TEXT)
                if hasattr(self, 'role_super_btn'):
                    self.role_super_btn.configure(bg='#DBE7FF', fg=self.COLOR_TEXT)
            elif role == 'admin':
                self.role_admin_btn.configure(bg=self.COLOR_PRIMARY, fg='#F3F6FC')
                self.role_user_btn.configure(bg='#DBE7FF', fg=self.COLOR_TEXT)
                if hasattr(self, 'role_super_btn'):
                    self.role_super_btn.configure(bg='#DBE7FF', fg=self.COLOR_TEXT)
            elif role == 'superadmin':
                self.role_super_btn.configure(bg=self.COLOR_SUPERADMIN, fg='#F3F6FC')
                self.role_user_btn.configure(bg='#DBE7FF', fg=self.COLOR_TEXT)
                self.role_admin_btn.configure(bg='#DBE7FF', fg=self.COLOR_TEXT)
        else:
            self.role_user_btn.configure(bg=self.COLOR_PRIMARY, fg='#F3F6FC')

    def toggle_password(self):
        self.show_pass_var = not self.show_pass_var
        show_char = "" if self.show_pass_var else "•"
        self.new_password.configure(show=show_char)
        self.new_confirm.configure(show=show_char)
        self.toggle_btn.configure(text="🙈" if self.show_pass_var else "👁")

    def generate_password(self):
        import string as _s
        letters_up = _s.ascii_uppercase
        letters_lo = _s.ascii_lowercase
        digits = _s.digits
        symbols = "!@#$%&*-_=+?"
        pool = (
            [secrets.choice(letters_up) for _ in range(2)] +
            [secrets.choice(letters_lo) for _ in range(2)] +
            [secrets.choice(digits) for _ in range(2)] +
            [secrets.choice(symbols) for _ in range(2)]
        )
        all_chars = letters_up + letters_lo + digits + symbols
        pool += [secrets.choice(all_chars) for _ in range(6)]
        pool_list = list(pool)
        for i in range(len(pool_list) - 1, 0, -1):
            j = secrets.randbelow(i + 1)
            pool_list[i], pool_list[j] = pool_list[j], pool_list[i]
        new_pass = ''.join(pool_list)
        self.new_password.delete(0, tk.END)
        self.new_password.insert(0, new_pass)
        self.new_confirm.delete(0, tk.END)
        self.new_confirm.insert(0, new_pass)
        if not self.show_pass_var:
            self.toggle_password()
        self.check_strength()

    def check_strength(self, event=None):
        pwd = self.new_password.get()
        if not pwd:
            self.strength_label.configure(text="")
            return
        score = 0
        if len(pwd) >= 8: score += 1
        if len(pwd) >= 12: score += 1
        if any(c.isdigit() for c in pwd): score += 1
        if any(c.isupper() for c in pwd) and any(c.islower() for c in pwd): score += 1
        if any(not c.isalnum() for c in pwd): score += 1
        if score <= 2:
            self.strength_label.configure(text="🔴 Seguridad: Débil", fg='#e74c3c')
        elif score <= 4:
            self.strength_label.configure(text="🟡 Seguridad: Media", fg='#f39c12')
        else:
            self.strength_label.configure(text="🟢 Seguridad: Fuerte", fg='#27ae60')

    def create_user(self):
        username = self.new_username.get().strip()
        password = self.new_password.get()
        confirm = self.new_confirm.get()
        role = self.selected_role.get()

        if not username:
            messagebox.showerror("Error", "Ingrese un nombre de usuario", parent=self.dialog)
            return
        if not password:
            messagebox.showerror("Error", "Ingrese una contraseña", parent=self.dialog)
            return
        if password != confirm:
            messagebox.showerror("Error", "Las contraseñas no coinciden", parent=self.dialog)
            return

        success, msg = self.user_manager.create_user(username, password, role, self.current_role)
        if success:
            messagebox.showinfo("Éxito",
                f"Usuario '{username}' creado correctamente.\n\nRol: {role}\nContraseña: {password}",
                parent=self.dialog)
            self.new_username.delete(0, tk.END)
            self.new_password.delete(0, tk.END)
            self.new_confirm.delete(0, tk.END)
            self.set_role('user')
            self.strength_label.configure(text="")
            self.refresh_users()
        else:
            messagebox.showerror("Error", msg, parent=self.dialog)

    def refresh_users(self):
        children = self.user_tree.get_children()
        if children:
            self.user_tree.delete(*children)
        keyword = self.search_var.get().lower() if hasattr(self, 'search_var') else ""
        
        users_dict = self.user_manager.get_users(self.current_role) if self.current_role != 'superadmin' else self.user_manager.get_all_users_for_superadmin()
        
        total = 0
        for username, info_role in users_dict.items():
            info = self.user_manager.users[username]
            if keyword and keyword not in username.lower():
                continue
            
            is_locked = info.get('permanently_locked', False)
            must_change = info.get('must_change_password', False)
            actual_role = info.get('role', info_role)

            if actual_role == 'superadmin':
                role_display = "👑 SuperAdmin"
            elif actual_role == 'admin':
                role_display = "⚙️ Admin"
            else:
                role_display = "👤 Usuario"

            if is_locked:
                tag = 'locked'
                status = "⛔ Bloqueado"
            elif must_change:
                tag = 'locked'
                status = "🔑 Cambiar contraseña"
            else:
                tag = actual_role if actual_role in ('superadmin', 'admin') else 'user'
                status = "✅ Activo"

            self.user_tree.insert('', 'end',
                                  values=(username, tr(role_display), tr(status), info['created_at']),
                                  tags=(tag,))
            total += 1
        if hasattr(self, 'count_label'):
            self.count_label.configure(text=f"Total: {total}")

    def change_password(self):
        sel = self.user_tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un usuario", parent=self.dialog)
            return

        item = self.user_tree.item(sel[0])
        username = item['values'][0]
        target_role = self.user_manager.users[username].get('role', 'user')

        if not self.user_manager.can_manage_user(self.current_role, target_role):
            messagebox.showerror("Error", f"No tienes permisos para cambiar contraseña de usuarios con rol '{target_role}'", parent=self.dialog)
            return

        dialog = tk.Toplevel(self.dialog)
        dialog.title(f"Cambiar Contraseña - {username}")
        dialog.geometry("420x360")
        dialog.transient(self.dialog)
        dialog.grab_set()
        dialog.configure(bg=self.COLOR_BG)

        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() // 2) - (420 // 2)
        y = (dialog.winfo_screenheight() // 2) - (340 // 2)
        dialog.geometry(f"+{x}+{y}")

        header = tk.Frame(dialog, bg=self.COLOR_PRIMARY, height=60)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text=f"🔐 {username}",
                 font=('Arial', 13, 'bold'), bg=self.COLOR_PRIMARY, fg='#F3F6FC').pack(expand=True)

        frame = tk.Frame(dialog, bg=self.COLOR_BG)
        frame.pack(fill='both', expand=True, padx=30, pady=20)

        tk.Label(frame, text="Nueva contraseña", bg=self.COLOR_BG, fg=self.COLOR_PRIMARY,
                 font=('Arial', 9, 'bold'), anchor='w').pack(fill='x')
        _np_row = tk.Frame(frame, bg=self.COLOR_BG)
        _np_row.pack(fill='x', pady=(2, 12))
        new_pass = tk.Entry(_np_row, show="•", relief='solid', bd=1, font=('Arial', 11))
        new_pass.pack(side='left', fill='x', expand=True, ipady=5)
        _npv = [False]
        def _tog_np():
            _npv[0] = not _npv[0]
            new_pass.config(show='' if _npv[0] else '•')
            _np_eye.config(text='🙈' if _npv[0] else '👁')
        _np_eye = tk.Button(_np_row, text='👁', font=('Arial', 11), bd=0,
                            bg='#DBE7FF', fg=self.COLOR_PRIMARY,
                            activebackground='#C7D8FF', cursor='hand2',
                            command=_tog_np, relief='flat', padx=6)
        _np_eye.pack(side='left', fill='y', padx=(3, 0))

        tk.Label(frame, text="Confirmar contraseña", bg=self.COLOR_BG, fg=self.COLOR_PRIMARY,
                 font=('Arial', 9, 'bold'), anchor='w').pack(fill='x')
        _cp_row = tk.Frame(frame, bg=self.COLOR_BG)
        _cp_row.pack(fill='x', pady=(2, 12))
        confirm_pass = tk.Entry(_cp_row, show="•", relief='solid', bd=1, font=('Arial', 11))
        confirm_pass.pack(side='left', fill='x', expand=True, ipady=5)
        _cpv = [False]
        def _tog_cp():
            _cpv[0] = not _cpv[0]
            confirm_pass.config(show='' if _cpv[0] else '•')
            _cp_eye.config(text='🙈' if _cpv[0] else '👁')
        _cp_eye = tk.Button(_cp_row, text='👁', font=('Arial', 11), bd=0,
                            bg='#DBE7FF', fg=self.COLOR_PRIMARY,
                            activebackground='#C7D8FF', cursor='hand2',
                            command=_tog_cp, relief='flat', padx=6)
        _cp_eye.pack(side='left', fill='y', padx=(3, 0))

        def generate_random_password():
            import string as _s
            letters_up = _s.ascii_uppercase
            letters_lo = _s.ascii_lowercase
            digits_ = _s.digits
            symbols = "!@#$%&*-_=+?"
            pool = (
                [secrets.choice(letters_up) for _ in range(2)] +
                [secrets.choice(letters_lo) for _ in range(2)] +
                [secrets.choice(digits_) for _ in range(2)] +
                [secrets.choice(symbols) for _ in range(2)]
            )
            all_chars = letters_up + letters_lo + digits_ + symbols
            pool += [secrets.choice(all_chars) for _ in range(6)]
            for i in range(len(pool) - 1, 0, -1):
                j = secrets.randbelow(i + 1)
                pool[i], pool[j] = pool[j], pool[i]
            rp = ''.join(pool)
            new_pass.delete(0, tk.END)
            new_pass.insert(0, rp)
            confirm_pass.delete(0, tk.END)
            confirm_pass.insert(0, rp)
            new_pass.configure(show="")
            confirm_pass.configure(show="")
            _npv[0] = True; _cpv[0] = True
            _np_eye.config(text='🙈'); _cp_eye.config(text='🙈')

        gen_btn = tk.Button(frame, text="🎲 Generar Aleatoria", font=('Arial', 9),
                            bg='#3498db', fg='white', bd=0, padx=10, pady=4,
                            activebackground='#2980b9', cursor='hand2',
                            command=generate_random_password)
        gen_btn.pack(fill='x', pady=(0, 12))

        def do_change():
            password = new_pass.get()
            confirm = confirm_pass.get()
            if not password:
                messagebox.showerror("Error", "Ingrese una contraseña", parent=dialog)
                return
            if password != confirm:
                messagebox.showerror("Error", "Las contraseñas no coinciden", parent=dialog)
                return
            success, msg = self.user_manager.change_password_admin(username, password, self.current_role)
            if success:
                messagebox.showinfo("Éxito",
                    f"Contraseña cambiada para '{username}'\n\nNueva contraseña: {password}",
                    parent=dialog)
                dialog.destroy()
            else:
                messagebox.showerror("Error", msg, parent=dialog)

        btn_frame = tk.Frame(frame, bg=self.COLOR_BG)
        btn_frame.pack(fill='x', pady=(5, 0))
        change_btn = tk.Button(btn_frame, text="Cambiar", font=('Arial', 10, 'bold'),
                               bg=self.COLOR_SUCCESS, fg='white', bd=0, padx=15, pady=7,
                               activebackground='#2ecc71', cursor='hand2', command=do_change)
        change_btn.pack(side='left', fill='x', expand=True, padx=(0, 4))
        cancel_btn = tk.Button(btn_frame, text="Cancelar", font=('Arial', 10),
                               bg=self.COLOR_GRAY, fg='white', bd=0, padx=15, pady=7,
                               activebackground='#95a5a6', cursor='hand2', command=dialog.destroy)
        cancel_btn.pack(side='left', fill='x', expand=True, padx=(4, 0))

    def delete_user(self):
        sel = self.user_tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un usuario", parent=self.dialog)
            return
        item = self.user_tree.item(sel[0])
        username = item['values'][0]
        if messagebox.askyesno("Confirmar", f"¿Eliminar al usuario '{username}'?", parent=self.dialog):
            success, msg = self.user_manager.delete_user(username, self.current_user, self.current_role)
            if success:
                messagebox.showinfo("Éxito", msg, parent=self.dialog)
                self.refresh_users()
            else:
                messagebox.showerror("Error", msg, parent=self.dialog)

    def unlock_user(self):
        sel = self.user_tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un usuario", parent=self.dialog)
            return
        item = self.user_tree.item(sel[0])
        username = item['values'][0]
        target_role = self.user_manager.users.get(username, {}).get('role', 'user')

        if not self.user_manager.users.get(username, {}).get('permanently_locked'):
            messagebox.showinfo("Info",
                f"El usuario '{username}' no está bloqueado permanentemente.",
                parent=self.dialog)
            return

        if not messagebox.askyesno(
            "Desbloquear cuenta",
            f"¿Desbloquear la cuenta de '{username}'?\n\n"
            "El usuario deberá establecer una nueva contraseña al ingresar.",
            parent=self.dialog
        ):
            return

        success, msg = self.user_manager.unlock_user(username, self.current_user, self.current_role)
        if success:
            messagebox.showinfo("Cuenta desbloqueada",
                f"✅ '{username}' ha sido desbloqueado.\n\n"
                "Se le pedirá establecer una nueva contraseña al iniciar sesión.",
                parent=self.dialog)
            self.refresh_users()
        else:
            messagebox.showerror("Error", msg, parent=self.dialog)

    def change_role(self):
        if self.current_role != 'superadmin':
            messagebox.showerror("Error", "Solo el SuperAdmin puede cambiar roles", parent=self.dialog)
            return
        
        sel = self.user_tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un usuario", parent=self.dialog)
            return
        
        item = self.user_tree.item(sel[0])
        username = item['values'][0]
        current_role_user = self.user_manager.users[username].get('role', 'user')
        
        dlg = tk.Toplevel(self.dialog)
        dlg.title(f"Cambiar Rol - {username}")
        dlg.geometry("400x300")
        dlg.transient(self.dialog)
        dlg.grab_set()
        dlg.configure(bg=self.COLOR_BG)
        dlg.resizable(False, False)
        
        dlg.update_idletasks()
        x = (dlg.winfo_screenwidth() - 400) // 2
        y = (dlg.winfo_screenheight() - 300) // 2
        dlg.geometry(f"+{x}+{y}")
        
        hdr = tk.Frame(dlg, bg=self.COLOR_PRIMARY, height=50)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text=f"👑 Cambiar Rol de {username}",
                 font=('Arial', 12, 'bold'), bg=self.COLOR_PRIMARY, fg='#F3F6FC').pack(expand=True)
        
        body = tk.Frame(dlg, bg=self.COLOR_BG)
        body.pack(fill='both', expand=True, padx=30, pady=20)
        
        tk.Label(body, text=f"Rol actual: {current_role_user.upper()}", 
                 font=('Arial', 10, 'bold'), bg=self.COLOR_BG, fg=self.COLOR_PRIMARY).pack(pady=(0, 15))
        
        tk.Label(body, text="Nuevo rol:", bg=self.COLOR_BG, fg=self.COLOR_TEXT,
                 anchor='w').pack(fill='x')
        
        new_role_var = tk.StringVar(value=current_role_user)
        roles = ['user', 'admin', 'superadmin']
        
        for role in roles:
            rb = tk.Radiobutton(body, text=role.upper(), variable=new_role_var, value=role,
                                bg=self.COLOR_BG, fg=self.COLOR_TEXT,
                                selectcolor=self.COLOR_CARD, font=('Arial', 10))
            rb.pack(anchor='w', pady=3)
        
        def do_change():
            new_role = new_role_var.get()
            if new_role == current_role_user:
                messagebox.showinfo("Info", "No se seleccionó ningún cambio", parent=dlg)
                dlg.destroy()
                return

                                                                            
                                                                         
                                                                           
                                                                            
                                                             
            if username == self.current_user and current_role_user == 'superadmin' and new_role != 'superadmin':
                if not messagebox.askyesno(
                    "Confirmar",
                    "Estás a punto de quitarte tu propio rol de SuperAdmin.\n\n"
                    "Perderás acceso a este panel de inmediato. ¿Continuar?",
                    parent=dlg
                ):
                    return

            success, msg = self.user_manager.update_user_role(username, new_role, self.current_role, self.current_user)
            if success:
                messagebox.showinfo("Éxito", msg, parent=dlg)
                self.refresh_users()
                dlg.destroy()
            else:
                messagebox.showerror("Error", msg, parent=dlg)
        
        btn_frame = tk.Frame(body, bg=self.COLOR_BG)
        btn_frame.pack(fill='x', pady=(20, 0))
        
        tk.Button(btn_frame, text="Cambiar Rol", font=('Arial', 10, 'bold'),
                  bg=self.COLOR_SUCCESS, fg='white', bd=0, padx=15, pady=7,
                  cursor='hand2', command=do_change).pack(side='left', fill='x', expand=True, padx=(0, 5))
        tk.Button(btn_frame, text="Cancelar", font=('Arial', 10),
                  bg=self.COLOR_GRAY, fg='white', bd=0, padx=15, pady=7,
                  cursor='hand2', command=dlg.destroy).pack(side='left', fill='x', expand=True)

    def edit_user(self):
        sel = self.user_tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un usuario para editar", parent=self.dialog)
            return

        item = self.user_tree.item(sel[0])
        username = item['values'][0]
        info = self.user_manager.users.get(username, {})
        cur_role = info.get('role', 'user')
        
        if not self.user_manager.can_manage_user(self.current_role, cur_role):
            messagebox.showerror("Error", f"No tienes permisos para editar usuarios con rol '{cur_role}'", parent=self.dialog)
            return

        dlg = tk.Toplevel(self.dialog)
        dlg.title(f"Editar usuario — {username}")
        dlg.geometry("440x520")
        dlg.resizable(False, False)
        dlg.transient(self.dialog)
        dlg.grab_set()
        dlg.configure(bg=self.COLOR_BG)
        dlg.update_idletasks()
        dlg.geometry(f"+{(dlg.winfo_screenwidth()-440)//2}+{(dlg.winfo_screenheight()-520)//2}")

        hdr = tk.Frame(dlg, bg=self.COLOR_PRIMARY, height=60)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text=f"✏️ Editar — {username}",
                 font=('Arial', 13, 'bold'),
                 bg=self.COLOR_PRIMARY, fg='#F3F6FC').pack(expand=True)

        body = tk.Frame(dlg, bg=self.COLOR_BG)
        body.pack(fill='both', expand=True, padx=30, pady=18)

        tk.Label(body, text="Nuevo nombre de usuario",
                 font=('Arial', 9, 'bold'), bg=self.COLOR_BG,
                 fg=self.COLOR_PRIMARY, anchor='w').pack(fill='x')
        name_entry = tk.Entry(body, font=('Arial', 11), relief='solid', bd=1)
        name_entry.pack(fill='x', pady=(3, 12), ipady=6)
        name_entry.insert(0, username)

        tk.Label(body, text="Nueva contraseña (vacío = no cambiar)",
                 font=('Arial', 9, 'bold'), bg=self.COLOR_BG,
                 fg=self.COLOR_PRIMARY, anchor='w').pack(fill='x')
        pwd_row = tk.Frame(body, bg=self.COLOR_BG)
        pwd_row.pack(fill='x', pady=(3, 4))
        pwd_entry = tk.Entry(pwd_row, show='*', font=('Arial', 11),
                             relief='solid', bd=1)
        pwd_entry.pack(side='left', fill='x', expand=True, ipady=6)
        _pv = [False]
        def _tog_p():
            _pv[0] = not _pv[0]
            pwd_entry.config(show='' if _pv[0] else '*')
            _peye.config(text='🙈' if _pv[0] else '👁')
        _peye = tk.Button(pwd_row, text='👁', font=('Arial', 11), bd=0,
                          bg='#DBE7FF', fg=self.COLOR_PRIMARY,
                          activebackground='#C7D8FF', cursor='hand2',
                          command=_tog_p, relief='flat', padx=6)
        _peye.pack(side='left', fill='y', padx=(3, 0))

        tk.Label(body, text="Confirmar nueva contraseña",
                 font=('Arial', 9, 'bold'), bg=self.COLOR_BG,
                 fg=self.COLOR_PRIMARY, anchor='w').pack(fill='x', pady=(6, 0))
        cnf_row = tk.Frame(body, bg=self.COLOR_BG)
        cnf_row.pack(fill='x', pady=(3, 4))
        cnf_entry = tk.Entry(cnf_row, show='*', font=('Arial', 11),
                             relief='solid', bd=1)
        cnf_entry.pack(side='left', fill='x', expand=True, ipady=6)
        _cv2 = [False]
        def _tog_c():
            _cv2[0] = not _cv2[0]
            cnf_entry.config(show='' if _cv2[0] else '*')
            _ceye2.config(text='🙈' if _cv2[0] else '👁')
        _ceye2 = tk.Button(cnf_row, text='👁', font=('Arial', 11), bd=0,
                           bg='#DBE7FF', fg=self.COLOR_PRIMARY,
                           activebackground='#C7D8FF', cursor='hand2',
                           command=_tog_c, relief='flat', padx=6)
        _ceye2.pack(side='left', fill='y', padx=(3, 0))

        def _gen_edit():
            import string as _s
            lu = _s.ascii_uppercase; ll = _s.ascii_lowercase
            d = _s.digits; sy = "!@#$%&*-_=+?"
            pool = ([secrets.choice(lu) for _ in range(2)] +
                    [secrets.choice(ll) for _ in range(2)] +
                    [secrets.choice(d) for _ in range(2)] +
                    [secrets.choice(sy) for _ in range(2)])
            all_c = lu + ll + d + sy
            pool += [secrets.choice(all_c) for _ in range(6)]
            for i in range(len(pool)-1, 0, -1):
                j = secrets.randbelow(i+1); pool[i], pool[j] = pool[j], pool[i]
            rp = ''.join(pool)
            pwd_entry.delete(0, tk.END); pwd_entry.insert(0, rp)
            cnf_entry.delete(0, tk.END); cnf_entry.insert(0, rp)
            pwd_entry.config(show=''); cnf_entry.config(show='')
            _pv[0] = True; _cv2[0] = True
            _peye.config(text='🙈'); _ceye2.config(text='🙈')

        tk.Button(body, text="🎲 Generar contraseña segura",
                  font=('Arial', 9), bg='#3498db', fg='white', bd=0,
                  padx=10, pady=4, activebackground='#2980b9',
                  cursor='hand2', command=_gen_edit
                  ).pack(fill='x', pady=(2, 14))

        edit_role = None
        if self.current_role == 'superadmin':
            tk.Label(body, text="Rol del usuario",
                     font=('Arial', 9, 'bold'), bg=self.COLOR_BG,
                     fg=self.COLOR_PRIMARY, anchor='w').pack(fill='x')
            role_f = tk.Frame(body, bg=self.COLOR_BG)
            role_f.pack(fill='x', pady=(3, 18))
            edit_role = tk.StringVar(value=cur_role)

            def _set_edit_role(r, bu=None, ba=None, bs=None):
                edit_role.set(r)
                if r == 'user':
                    if bu: bu.config(bg=self.COLOR_PRIMARY, fg='#F3F6FC')
                    if ba: ba.config(bg='#DBE7FF', fg=self.COLOR_TEXT)
                    if bs: bs.config(bg='#DBE7FF', fg=self.COLOR_TEXT)
                elif r == 'admin':
                    if ba: ba.config(bg=self.COLOR_PRIMARY, fg='#F3F6FC')
                    if bu: bu.config(bg='#DBE7FF', fg=self.COLOR_TEXT)
                    if bs: bs.config(bg='#DBE7FF', fg=self.COLOR_TEXT)
                elif r == 'superadmin':
                    if bs: bs.config(bg=self.COLOR_SUPERADMIN, fg='#F3F6FC')
                    if bu: bu.config(bg='#DBE7FF', fg=self.COLOR_TEXT)
                    if ba: ba.config(bg='#DBE7FF', fg=self.COLOR_TEXT)

            btn_u = tk.Button(role_f, text="👤 Usuario", font=('Arial', 9, 'bold'),
                              bd=1, relief='solid', cursor='hand2', padx=8, pady=6)
            btn_u.pack(side='left', fill='x', expand=True, padx=(0, 2))
            btn_a = tk.Button(role_f, text="⚙️ Admin", font=('Arial', 9, 'bold'),
                              bd=1, relief='solid', cursor='hand2', padx=8, pady=6)
            btn_a.pack(side='left', fill='x', expand=True, padx=(2, 2))
            btn_s = tk.Button(role_f, text="👑 SuperAdmin", font=('Arial', 9, 'bold'),
                              bd=1, relief='solid', cursor='hand2', padx=8, pady=6)
            btn_s.pack(side='left', fill='x', expand=True, padx=(2, 0))
            
            btn_u.config(command=lambda: _set_edit_role('user', btn_u, btn_a, btn_s))
            btn_a.config(command=lambda: _set_edit_role('admin', btn_u, btn_a, btn_s))
            btn_s.config(command=lambda: _set_edit_role('superadmin', btn_u, btn_a, btn_s))
            _set_edit_role(cur_role, btn_u, btn_a, btn_s)
        else:
            tk.Label(body, text=f"Rol actual: {cur_role.upper()} (no editable)",
                     font=('Arial', 9, 'italic'), bg=self.COLOR_BG,
                     fg=self.COLOR_GRAY, anchor='w').pack(fill='x', pady=(0, 18))

        def _save(event=None):
            new_name = name_entry.get().strip()
            new_pwd = pwd_entry.get()
            new_cnf = cnf_entry.get()
            errors = []

            if not new_name:
                errors.append("El nombre de usuario no puede estar vacío")
            if new_pwd and new_pwd != new_cnf:
                errors.append("Las contraseñas no coinciden")
            if new_pwd:
                ok, msg = self.user_manager.validate_password_policy(new_pwd)
                if not ok:
                    errors.append(msg)

            if errors:
                messagebox.showerror("Error", "\n".join(errors), parent=dlg)
                return

            users = self.user_manager.users
            changed = False

            if new_name != username:
                if new_name in users:
                    messagebox.showerror("Error",
                        f"El usuario '{new_name}' ya existe", parent=dlg)
                    return
                users[new_name] = users.pop(username)
                audit("USUARIO_RENOMBRADO", self.current_user,
                      f"El administrador '{self.current_user}' cambió el nombre de usuario de '{username}' a '{new_name}'. Todos los registros asociados siguen vinculados al usuario renombrado.")
                changed = True

            target = new_name if new_name != username else username
            if new_pwd:
                users[target]['password'] = self.user_manager.hash_password(new_pwd)
                audit("CONTRASEÑA_CAMBIADA_POR_ADMIN", self.current_user,
                      f"El administrador '{self.current_user}' cambió la contraseña del usuario '{target}' mediante el panel de edición. La contraseña anterior fue invalidada inmediatamente.")
                changed = True

            if self.current_role == 'superadmin' and edit_role is not None:
                new_role = edit_role.get()
                if users[target]['role'] != new_role:
                    if users[target]['role'] == 'superadmin' and new_role != 'superadmin':
                        if self.user_manager.get_superadmin_count() <= 1:
                            messagebox.showerror("Error",
                                "No puedes cambiar el rol del último SuperAdministrador",
                                parent=dlg)
                            return
                        if username == self.current_user:
                            if not messagebox.askyesno(
                                "Confirmar",
                                "Estás a punto de quitarte tu propio rol de SuperAdmin.\n\n"
                                "Perderás acceso a este panel de inmediato. ¿Continuar?",
                                parent=dlg
                            ):
                                return
                    users[target]['role'] = new_role
                    audit("ROL_MODIFICADO_POR_ADMIN", self.current_user,
                          f"El administrador '{self.current_user}' modificó el rol del usuario '{target}' a '{new_role}' mediante el panel de edición directa.")
                    changed = True

            if changed:
                self.user_manager.save_users()
                messagebox.showinfo("Éxito",
                    "Usuario actualizado correctamente", parent=dlg)
                self.refresh_users()
                dlg.destroy()
            else:
                messagebox.showinfo("Sin cambios",
                    "No se realizaron cambios", parent=dlg)
                dlg.destroy()

        btn_row2 = tk.Frame(body, bg=self.COLOR_BG)
        btn_row2.pack(fill='x')
        tk.Button(btn_row2, text="💾 Guardar cambios",
                  font=('Arial', 10, 'bold'),
                  bg=self.COLOR_SUCCESS, fg='white', bd=0,
                  padx=14, pady=8, activebackground='#2ecc71',
                  cursor='hand2', command=_save
                  ).pack(side='left', fill='x', expand=True, padx=(0, 4))
        tk.Button(btn_row2, text="Cancelar",
                  font=('Arial', 10),
                  bg=self.COLOR_GRAY, fg='white', bd=0,
                  padx=14, pady=8, activebackground='#95a5a6',
                  cursor='hand2', command=dlg.destroy
                  ).pack(side='left', fill='x', expand=True, padx=(4, 0))
        dlg.bind('<Return>', _save)


                                                    
def load_logo(custom_path=None):
    """Carga el banner principal. Prioriza la ruta guardada en la
    configuración (custom_path = cfg['logo_path']); si no existe o no se
    especificó, usa LOGO_PATH (logo.png junto al programa, persistente)."""
    path_to_use = custom_path if (custom_path and os.path.exists(custom_path)) else LOGO_PATH
    if os.path.exists(path_to_use):
        try:
            img = Image.open(path_to_use)
            img = img.resize((120, 115), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception as e:
            print(f"Error al cargar logo: {e}")
    width, height = 200, 60
    image = Image.new('RGB', (width, height), color='#1746A2')
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("arial.ttf", 36)
    except:
        font = ImageFont.load_default()
    text = "Libradat"
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    x = (width - text_width) // 2
    y = (height - text_height) // 2
    draw.text((x, y), text, fill='#EAF0FF', font=font)
    return ImageTk.PhotoImage(image)

def load_logo2(custom_path=None):
    """Carga el logo secundario. Prioriza cfg['logo2_path']; si no existe,
    usa LOGO2_PATH (logo2.png junto al programa, persistente)."""
    path_to_use = custom_path if (custom_path and os.path.exists(custom_path)) else LOGO2_PATH
    if os.path.exists(path_to_use):
        try:
            img = Image.open(path_to_use)
            img = img.resize((60, 60), Image.Resampling.LANCZOS)
            return ImageTk.PhotoImage(img)
        except Exception as e:
            print(f"Error al cargar logo2: {e}")
    return None

                                                    
def _round_rect_points(x1, y1, x2, y2, radius):
    r = radius
    return [x1+r, y1, x2-r, y1, x2, y1, x2, y1+r, x2, y2-r, x2, y2,
            x2-r, y2, x1+r, y2, x1, y2, x1, y2-r, x1, y1+r, x1, y1]

def _lerp_color(c1, c2, t):
    r1, g1, b1 = c1
    r2, g2, b2 = c2
    return (int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t))

def show_splash_screen(root):
    """Muestra una ventana de presentación (splash) animada: encabezado con
    degradado, logo, nombre y versión de la app, y una barra de progreso
    indeterminada con animación tipo 'Material Design', más un texto de
    carga con puntos animados. Devuelve un dict con la ventana ('window')
    y una función ('stop') para detener las animaciones antes de cerrarla."""
    W, H = 480, 320
    HEADER_H = 118
    RADIUS = 14

    splash = tk.Toplevel(root)
    splash.overrideredirect(True)
    splash.configure(bg='#ffffff')
    try:
        splash.attributes('-alpha', 0.0)
    except Exception:
        pass

    screen_w = splash.winfo_screenwidth()
    screen_h = splash.winfo_screenheight()
    x = (screen_w - W) // 2
    y = (screen_h - H) // 2
    splash.geometry(f"{W}x{H}+{x}+{y}")

                                                                          
    transparency_ok = False
    try:
        splash.wm_attributes('-transparentcolor', '#abcdef')
        bg_key = '#abcdef'
        transparency_ok = True
    except Exception:
        bg_key = '#F3F6FC'
    splash.configure(bg=bg_key)

    canvas = tk.Canvas(splash, width=W, height=H, highlightthickness=0, bd=0, bg=bg_key)
    canvas.pack(fill='both', expand=True)

                                                                
    header_grad = Image.new('RGB', (W, HEADER_H), '#15264B')
    hdraw = ImageDraw.Draw(header_grad)
    top_c, bot_c = (16, 43, 99), (23, 70, 162)                
    for row in range(HEADER_H):
        t = row / max(HEADER_H - 1, 1)
        hdraw.line([(0, row), (W, row)], fill=_lerp_color(top_c, bot_c, t))

    body = Image.new('RGB', (W, H - HEADER_H), '#F3F6FC')
    full = Image.new('RGB', (W, H), '#F3F6FC')
    full.paste(header_grad, (0, 0))
    full.paste(body, (0, HEADER_H))

    if transparency_ok:
                                                                        
        mask = Image.new('L', (W, H), 0)
        mdraw = ImageDraw.Draw(mask)
        mdraw.rounded_rectangle([0, 0, W-1, H-1], radius=RADIUS, fill=255)
        base = Image.new('RGBA', (W, H), (0xab, 0xcd, 0xef, 255))
        base.paste(full, (0, 0), mask)
        rounded_bg_img = ImageTk.PhotoImage(base)
        canvas.create_image(0, 0, image=rounded_bg_img, anchor='nw')
        canvas._rounded_bg_ref = rounded_bg_img

        subtle_border = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        bdraw = ImageDraw.Draw(subtle_border)
        bdraw.rounded_rectangle([0, 0, W-1, H-1], radius=RADIUS, outline=(23, 70, 162, 255), width=1)
        border_img = ImageTk.PhotoImage(subtle_border)
        canvas.create_image(0, 0, image=border_img, anchor='nw')
        canvas._border_ref = border_img
    else:
                                                                     
        flat_img = ImageTk.PhotoImage(full)
        canvas.create_image(0, 0, image=flat_img, anchor='nw')
        canvas._rounded_bg_ref = flat_img
        canvas.create_rectangle(0, 0, W-1, H-1, outline='#1746A2', width=1)

                
    logo_img = None
    try:
        path_to_use = LOGO_PATH if os.path.exists(LOGO_PATH) else resource_path(LOGO_FILE)
        if os.path.exists(path_to_use):
            img = Image.open(path_to_use).convert('RGBA')
            img.thumbnail((66, 66), Image.Resampling.LANCZOS)
                                                                             
            logo_img = ImageTk.PhotoImage(img)
    except Exception as e:
        print(f"No se pudo cargar el logo del splash: {e}")

    logo_x = 26
    if logo_img:
        canvas.create_image(logo_x, HEADER_H // 2, image=logo_img, anchor='w')
        canvas._logo_ref = logo_img
        text_x = logo_x + 78
    else:
                                                             
        canvas.create_oval(logo_x, HEADER_H//2-30, logo_x+60, HEADER_H//2+30,
                            fill='#2563C2', outline='')
        canvas.create_text(logo_x+30, HEADER_H//2, text="L", fill='#F3F6FC',
                            font=('Arial', 26, 'bold'))
        text_x = logo_x + 78

    canvas.create_text(text_x, HEADER_H//2 - 20, text="LIBRADAT", anchor='w',
                        fill='#ffffff', font=('Arial', 20, 'bold'))
    canvas.create_text(text_x, HEADER_H//2 + 4, text="Sistema Administrativo de Gestión Bibliotecaria (SAGB)",
                        anchor='w', fill='#DBE7FF', font=('Arial', 9))
    canvas.create_text(text_x, HEADER_H//2 + 24, text=f"Versión {APP_VERSION}",
                        anchor='w', fill='#C7D8FF', font=('Arial', 9, 'bold'))

                                       
    bar_x1, bar_x2 = 30, W - 30
    bar_y = HEADER_H + 68
    bar_h = 8
    track = canvas.create_polygon(
        _round_rect_points(bar_x1, bar_y, bar_x2, bar_y + bar_h, bar_h // 2),
        fill='#DCE7FF', outline='', smooth=True)

    chunk_w = (bar_x2 - bar_x1) * 0.32
    chunk = canvas.create_polygon(
        _round_rect_points(bar_x1, bar_y, bar_x1 + chunk_w, bar_y + bar_h, bar_h // 2),
        fill='#2563C2', outline='', smooth=True)
    chunk_hi = canvas.create_polygon(
        _round_rect_points(bar_x1, bar_y, bar_x1 + chunk_w, bar_y + bar_h * 0.45, bar_h // 2),
        fill='#80A9F1', outline='', smooth=True)

    status_txt = canvas.create_text(W // 2, bar_y + 26, text="Cargando sistema y metadatos",
                                     fill='#1746A2', font=('Arial', 9))

                                                              
    state = {'after_ids': [], 'stopped': False, 'phase': 0.0, 'dots': 0}

    def _ease_in_out(t):
        return t * t * (3 - 2 * t)

    def _animate_bar():
        if state['stopped']:
            return
        state['phase'] = (state['phase'] + 0.016) % 2.0
        p = state['phase'] if state['phase'] <= 1.0 else 2.0 - state['phase']
        p = _ease_in_out(p)
        travel = (bar_x2 - bar_x1) - chunk_w
        new_x1 = bar_x1 + travel * p
        new_x2 = new_x1 + chunk_w
        canvas.coords(chunk, _round_rect_points(new_x1, bar_y, new_x2, bar_y + bar_h, bar_h // 2))
        canvas.coords(chunk_hi, _round_rect_points(new_x1, bar_y, new_x2, bar_y + bar_h * 0.45, bar_h // 2))
        aid = canvas.after(16, _animate_bar)
        state['after_ids'].append(aid)

    def _animate_dots():
        if state['stopped']:
            return
        state['dots'] = (state['dots'] + 1) % 4
        canvas.itemconfig(status_txt, text="Cargando sistema y metadatos" + "." * state['dots'])
        aid = canvas.after(420, _animate_dots)
        state['after_ids'].append(aid)

    def _fade_in(step=0):
        if state['stopped']:
            return
        alpha = min(1.0, step / 12)
        try:
            splash.attributes('-alpha', alpha)
        except Exception:
            pass
        if alpha < 1.0:
            aid = splash.after(15, lambda: _fade_in(step + 1))
            state['after_ids'].append(aid)

    def stop():
        state['stopped'] = True
        for aid in state['after_ids']:
            try:
                splash.after_cancel(aid)
            except Exception:
                pass

    def fade_out_and_destroy(callback=None):
        def _step(a=1.0):
            try:
                splash.attributes('-alpha', max(0.0, a))
            except Exception:
                pass
            if a > 0:
                splash.after(12, lambda: _step(a - 0.1))
            else:
                try:
                    splash.destroy()
                except Exception:
                    pass
                if callback:
                    callback()
        _step()

    _fade_in()
    _animate_bar()
    _animate_dots()
    splash.update()

    return {'window': splash, 'stop': stop, 'fade_out': fade_out_and_destroy}


def load_icon():
    try:
        img = Image.new('RGB', (64, 64), color='#1746A2')
        draw = ImageDraw.Draw(img)
        draw.line([(32, 18), (32, 48)], fill='white', width=3)
        draw.line([(29, 20), (23, 17), (14, 17), (12, 19), (12, 45),
                   (17, 43), (26, 44), (31, 47)], fill='white', width=3, joint='curve')
        draw.line([(35, 20), (41, 17), (50, 17), (52, 19), (52, 45),
                   (47, 43), (38, 44), (33, 47)], fill='white', width=3, joint='curve')
        temp_icon = tempfile.NamedTemporaryFile(delete=False, suffix='.ico')
        temp_icon.close()
        img.save(temp_icon.name, format='ICO', sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
        return temp_icon.name
    except:
        return None


                                                                                
_ICON_IMAGE_CACHE = {}

def get_icon_image(size=24):
    """Genera una marca azul de libro para no heredar iconos antiguos.
    Cachea por tamaño para no repetir el dibujo.
    IMPORTANTE: guardar una referencia al resultado (ej. self.icon_img)
    mientras el widget viva, o Tkinter lo recolecta y desaparece.
    """
    if size in _ICON_IMAGE_CACHE:
        return _ICON_IMAGE_CACHE[size]
    try:
        scale = 4
        canvas_size = max(16, size) * scale
        pil_img = Image.new('RGBA', (canvas_size, canvas_size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(pil_img)
        pad = 2 * scale
        draw.rounded_rectangle((pad, pad, canvas_size - pad, canvas_size - pad),
                               radius=canvas_size // 5, fill='#1746A2')
        white = '#FFFFFF'
        draw.line([(canvas_size * .50, canvas_size * .30),
                   (canvas_size * .50, canvas_size * .73)], fill=white, width=max(2, scale))
        draw.line([(canvas_size * .46, canvas_size * .34),
                   (canvas_size * .38, canvas_size * .29),
                   (canvas_size * .24, canvas_size * .27),
                   (canvas_size * .20, canvas_size * .30),
                   (canvas_size * .20, canvas_size * .67),
                   (canvas_size * .27, canvas_size * .64),
                   (canvas_size * .40, canvas_size * .66),
                   (canvas_size * .48, canvas_size * .71)], fill=white, width=max(2, scale), joint='curve')
        draw.line([(canvas_size * .54, canvas_size * .34),
                   (canvas_size * .62, canvas_size * .29),
                   (canvas_size * .76, canvas_size * .27),
                   (canvas_size * .80, canvas_size * .30),
                   (canvas_size * .80, canvas_size * .67),
                   (canvas_size * .73, canvas_size * .64),
                   (canvas_size * .60, canvas_size * .66),
                   (canvas_size * .52, canvas_size * .71)], fill=white, width=max(2, scale), joint='curve')
        pil_img = pil_img.resize((size, size), Image.Resampling.LANCZOS)
        img = ImageTk.PhotoImage(pil_img)
    except Exception:
        img = None
    _ICON_IMAGE_CACHE[size] = img
    return img


                                                                                         
class Animations:
    """Utilidades de animación reutilizables basadas en root.after(), sin
    dependencias externas. Pensadas para ser ligeras y no bloquear la UI.
    """

    @staticmethod
    def fade_in_window(win, duration_ms=220, steps=12, start_alpha=0.0, end_alpha=1.0):
        """Fade-in de una ventana Toplevel/Tk completa vía atributo 'alpha'
        (soportado en Windows/Linux con Tk moderno). Si el widget no soporta
        el atributo, no hace nada visible pero tampoco falla.
        """
        try:
            win.attributes('-alpha', start_alpha)
        except Exception:
            return
        delay = max(1, duration_ms // max(1, steps))
        step_amount = (end_alpha - start_alpha) / max(1, steps)

        def _tick(current_step=0):
            try:
                new_alpha = start_alpha + step_amount * current_step
                win.attributes('-alpha', min(end_alpha, new_alpha))
                if current_step < steps:
                    win.after(delay, lambda: _tick(current_step + 1))
            except Exception:
                pass
        _tick()

    @staticmethod
    def slide_fade_tab(container, direction='right', duration_ms=160, steps=8):
        """Transición suave al cambiar de pestaña: aplica un breve fade
        sobre el contenedor de la pestaña recién mostrada, simulando una
        entrada suave en vez de un cambio abrupto. `container` debe ser el
        frame que se acaba de mostrar dentro del notebook.
        """
        try:
            bg = container.cget('bg')
        except Exception:
            return
        previous = getattr(container, '_libradat_reveal', None)
        if previous:
            old_overlay, old_job = previous
            try:
                if old_job:
                    container.after_cancel(old_job)
                if old_overlay.winfo_exists():
                    old_overlay.destroy()
            except (tk.TclError, AttributeError):
                pass
        overlay = tk.Frame(container, bg=bg)
        overlay.place(x=0, y=0, relwidth=1, relheight=1)
        overlay.lift()
        steps = max(1, min(12, steps))
        delay = max(12, duration_ms // steps)

        def _tick(step=0):
            try:
                if step >= steps:
                    overlay.destroy()
                    container._libradat_reveal = (None, None)
                    return
                                                                            
                progress = (step + 1) / steps
                shrink = 1.0 - (1.0 - progress) ** 2
                new_h = 1.0 - shrink
                overlay.place(relwidth=1, relheight=max(0.0, new_h))
                job = overlay.after(delay, lambda: _tick(step + 1))
                container._libradat_reveal = (overlay, job)
            except Exception:
                try:
                    overlay.destroy()
                except Exception:
                    pass
        _tick()


                                                     
class _LockedConnection(sqlite3.Connection):
    """Subclase de sqlite3.Connection que serializa commit() con el mismo
    RLock que usa _LockedCursor, para que escrituras y lecturas concurrentes
    (UI, respaldo automático, importaciones) nunca se pisen. sqlite3.Connection
    no permite reasignar sus métodos por instancia (son de solo lectura en C),
    por eso se subclasea en vez de hacer monkeypatch."""
    def set_lock(self, lock):
        self._db_lock = lock

    def commit(self, *a, **kw):
        lock = getattr(self, '_db_lock', None)
        if lock is not None:
            with lock:
                return super().commit(*a, **kw)
        return super().commit(*a, **kw)


class _LockedCursor:
    """Envoltorio delgado sobre sqlite3.Cursor que adquiere un
    threading.Lock compartido en cada operación de lectura/escritura.

    La app usa un único objeto Database (y por lo tanto un único cursor)
    desde varios hilos a la vez: la UI principal, el hilo de respaldo
    automático (APScheduler) y, ocasionalmente, hilos de importación.
    sqlite3 con check_same_thread=False permite esto, pero NO serializa
    el acceso al cursor por sí solo -- dos hilos ejecutando en el mismo
    cursor al mismo tiempo pueden pisarse resultados (fetchall() de una
    consulta mezclado con otra) o disparar 'database is locked'. Este
    wrapper hace que cada llamada sea atómica sin tener que tocar las
    138+ líneas que ya usan self.c.execute(...) en el resto del archivo.
    """
    def __init__(self, cursor, lock):
        self._cursor = cursor
        self._lock = lock

    def execute(self, *args, **kwargs):
        with self._lock:
            self._cursor.execute(*args, **kwargs)
        return self

    def executemany(self, *args, **kwargs):
        with self._lock:
            self._cursor.executemany(*args, **kwargs)
        return self

    def executescript(self, *args, **kwargs):
        with self._lock:
            self._cursor.executescript(*args, **kwargs)
        return self

    def fetchone(self):
        with self._lock:
            return self._cursor.fetchone()

    def fetchall(self):
        with self._lock:
            return self._cursor.fetchall()

    def fetchmany(self, *args, **kwargs):
        with self._lock:
            return self._cursor.fetchmany(*args, **kwargs)

    def __getattr__(self, name):
                                                       
        return getattr(self._cursor, name)


class Database:
    def __init__(self, db_name=LIBRARY_DB_PATH):
        self.db_name = db_name
        self.conn = sqlite3.connect(db_name, check_same_thread=False, factory=_LockedConnection)
                                                    
                                                                         
                                                                        
                                                                           
                                                                                
        self.conn.execute("PRAGMA journal_mode = WAL")
                                                                          
                                                                            
                                                                 
        self.conn.execute("PRAGMA synchronous = NORMAL")
                                                                              
                                                                            
        self.conn.execute("PRAGMA cache_size = -16000")
                                                                           
                                                                             
        self.conn.execute("PRAGMA temp_store = MEMORY")
        self.conn.execute("PRAGMA foreign_keys = OFF")
        self._lock = threading.RLock()
        self.conn.set_lock(self._lock)
        self.c = _LockedCursor(self.conn.cursor(), self._lock)
        self.create_all_tables()
        
    def create_all_tables(self):
        self.c.execute('''CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            total_books TEXT,
            ejemplares INTEGER DEFAULT 1,
            adquisicion TEXT,
            author_letter TEXT,
            author_number TEXT,
            dewey_code TEXT,
            titulo TEXT NOT NULL,
            autor TEXT,
            isbn TEXT,
            anio INTEGER
        )''')
        
        self.c.execute('''CREATE TABLE IF NOT EXISTS students (
            control_number TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            career TEXT,
            grupo TEXT,
            sex TEXT,
            grado TEXT,
            grupo_letra TEXT
        )''')
        
        self.c.execute('''CREATE TABLE IF NOT EXISTS staff (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            position TEXT,
            sex TEXT,
            rfc TEXT
        )''')
        
        self.c.execute('''CREATE TABLE IF NOT EXISTS loans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            user_type TEXT NOT NULL,
            user_id TEXT NOT NULL,
            user_name TEXT,
            user_detail TEXT,
            user_sex TEXT,
            loan_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            return_date TEXT,
            status TEXT DEFAULT 'loaned',
            loan_type TEXT,
            barcode TEXT UNIQUE,
            registered_by TEXT,
            book_adquisicion TEXT,
            FOREIGN KEY(book_id) REFERENCES books(id)
        )''')

        self.c.execute('''CREATE TABLE IF NOT EXISTS loan_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            loan_id INTEGER NOT NULL UNIQUE,
            token TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            revoked INTEGER DEFAULT 0,
            FOREIGN KEY(loan_id) REFERENCES loans(id)
        )''')

        self.c.execute('''CREATE TABLE IF NOT EXISTS donation_receipts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            filepath TEXT,
            tipo TEXT,
            donantes TEXT,
            grado_grupo TEXT,
            carrera TEXT,
            generacion TEXT,
            num_libros INTEGER DEFAULT 0,
            fecha TEXT NOT NULL,
            registrado_por TEXT,
            subido_nube INTEGER DEFAULT 0
        )''')

        self.c.execute('''CREATE TABLE IF NOT EXISTS careers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL UNIQUE
        )''')
        self.c.execute("SELECT COUNT(*) FROM careers")
        if self.c.fetchone()[0] == 0:
            carreras_default = [
                "ENFERMERÍA GENERAL", "LOGÍSTICA", "PROGRAMACIÓN",
                "LABORATORISTA QUÍMICO", "ADMINISTRACIÓN DE RECURSOS HUMANOS",
                "CIENCIA DE DATOS E INFORMACIÓN", "CIBERSEGURIDAD",
                "INTELIGENCIA ARTIFICIAL", "INTELIGENCIA DE NEGOCIOS",
                "PROGRAMACIÓN ORIENTADA A OBJETOS",
            ]
            self.c.executemany("INSERT OR IGNORE INTO careers (nombre) VALUES (?)",
                                [(c,) for c in carreras_default])

        self.conn.commit()
        self.migrate_schema()
        self.repair_foreign_keys_if_needed()
        self.create_indexes()
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.renumber_books()
        print("Todas las tablas verificadas y creadas correctamente")

    def create_indexes(self):
        """Crea índices para las columnas más consultadas. Es seguro ejecutar
        esto en cada arranque: CREATE INDEX IF NOT EXISTS no hace nada si el
        índice ya existe, así que no hay penalización para bases de datos
        que ya lo tengan creado de un arranque anterior."""
        index_statements = [
                                                                                
            "CREATE INDEX IF NOT EXISTS idx_loans_book_id ON loans(book_id)",
            "CREATE INDEX IF NOT EXISTS idx_loans_status ON loans(status)",
            "CREATE INDEX IF NOT EXISTS idx_loans_user ON loans(user_type, user_id)",
            "CREATE INDEX IF NOT EXISTS idx_loans_barcode ON loans(barcode)",
            "CREATE INDEX IF NOT EXISTS idx_loans_due_date ON loans(due_date)",
            "CREATE INDEX IF NOT EXISTS idx_loans_loan_date ON loans(loan_date)",
                                                                                             
            "CREATE INDEX IF NOT EXISTS idx_loans_status_user ON loans(status, user_type, user_id)",
                                                                      
            "CREATE INDEX IF NOT EXISTS idx_students_grupo ON students(grupo)",
            "CREATE INDEX IF NOT EXISTS idx_students_grado_letra ON students(grado, grupo_letra)",
                                                                      
            "CREATE INDEX IF NOT EXISTS idx_staff_name ON staff(name)",
                                                               
            "CREATE INDEX IF NOT EXISTS idx_books_adquisicion ON books(adquisicion)",
            "CREATE INDEX IF NOT EXISTS idx_books_isbn ON books(isbn)",
        ]
        try:
            for stmt in index_statements:
                self.c.execute(stmt)
            self.conn.commit()
        except Exception as e:
            print(f"Error al crear índices: {e}")

    def migrate_schema(self):
        try:
            self.c.execute("PRAGMA table_info(loans)")
            existing = {row[1] for row in self.c.fetchall()}
            added = False

            missing_columns = {
                'user_name': "ALTER TABLE loans ADD COLUMN user_name TEXT",
                'user_detail': "ALTER TABLE loans ADD COLUMN user_detail TEXT",
                'user_sex': "ALTER TABLE loans ADD COLUMN user_sex TEXT",
                'registered_by': "ALTER TABLE loans ADD COLUMN registered_by TEXT",
                'book_adquisicion': "ALTER TABLE loans ADD COLUMN book_adquisicion TEXT"
            }
            for col, ddl in missing_columns.items():
                if col not in existing:
                    self.c.execute(ddl)
                    added = True

            if added:
                self.conn.commit()

                                                                         
            self.c.execute("PRAGMA table_info(books)")
            books_cols = {row[1] for row in self.c.fetchall()}
            books_added = False
            new_books_cols = {
                'editorial': "ALTER TABLE books ADD COLUMN editorial TEXT",
                'tamano':    "ALTER TABLE books ADD COLUMN tamano TEXT",
                'paginas':   "ALTER TABLE books ADD COLUMN paginas TEXT",
            }
            for col, ddl in new_books_cols.items():
                if col not in books_cols:
                    self.c.execute(ddl)
                    books_added = True
            if books_added:
                self.conn.commit()

            self.c.execute("PRAGMA table_info(staff)")
            staff_cols = {row[1] for row in self.c.fetchall()}
            staff_added = False
            new_staff_cols = {
                'rfc': "ALTER TABLE staff ADD COLUMN rfc TEXT",
            }
            for col, ddl in new_staff_cols.items():
                if col not in staff_cols:
                    self.c.execute(ddl)
                    staff_added = True
            if staff_added:
                self.conn.commit()

            self._backfill_legacy_loan_user_fields()
            self._migrate_students_grado_grupo()
        except Exception as e:
            print(f"Error en migrate_schema: {e}")

    def _migrate_students_grado_grupo(self):
        """Asegura que existan las columnas grado/grupo_letra en students y
        las rellena a partir del valor legado de 'grupo' (ej. '5°A' -> grado='5', grupo_letra='A')
        para alumnos que aún no las tengan asignadas."""
        try:
            self.c.execute("PRAGMA table_info(students)")
            existing = {row[1] for row in self.c.fetchall()}
            added = False
            if 'grado' not in existing:
                self.c.execute("ALTER TABLE students ADD COLUMN grado TEXT")
                added = True
            if 'grupo_letra' not in existing:
                self.c.execute("ALTER TABLE students ADD COLUMN grupo_letra TEXT")
                added = True
            if added:
                self.conn.commit()

            self.c.execute(
                "SELECT control_number, grupo, grado, grupo_letra FROM students "
                "WHERE (grado IS NULL OR grado='') AND (grupo_letra IS NULL OR grupo_letra='') "
                "AND grupo IS NOT NULL AND grupo != ''"
            )
            rows = self.c.fetchall()
            updated = False
            for control, grupo_legado, grado_actual, letra_actual in rows:
                grado_val, letra_val = self._split_grado_grupo(grupo_legado)
                if grado_val or letra_val:
                    self.c.execute(
                        "UPDATE students SET grado=?, grupo_letra=? WHERE control_number=?",
                        (grado_val, letra_val, control)
                    )
                    updated = True
            if updated:
                self.conn.commit()
        except Exception as e:
            print(f"Error en _migrate_students_grado_grupo: {e}")

    @staticmethod
    def _split_grado_grupo(texto):
        """Separa un valor combinado tipo '5°A', '5A', '5-A', '5 A' en (grado, letra).
        Si no se puede separar con confianza, devuelve (texto_completo, '')."""
        if not texto:
            return None, None
        texto = str(texto).strip()
        if not texto:
            return None, None
        m = re.match(r'^\s*(\d+)\s*[°ºo\-\.\s]*\s*([A-Za-zÁÉÍÓÚáéíóú]*)\s*$', texto)
        if m:
            grado = m.group(1)
            letra = m.group(2).strip().upper() or None
            return grado, letra
        return texto, None

    @staticmethod
    def combine_grado_grupo(grado, grupo_letra):
        """Construye el valor combinado legado a partir de grado y grupo_letra,
        para mantener compatibilidad con reportes/exportaciones existentes."""
        grado = (grado or '').strip()
        grupo_letra = (grupo_letra or '').strip()
        if grado and grupo_letra:
            return f"{grado}°{grupo_letra}"
        return grado or grupo_letra or None

    @staticmethod
    def combine_author_cutter(author_letter, author_number):
        """Une la letra y el número de autor (notación Cutter) en un solo
        valor de texto, p. ej. 'M' + '35' -> 'M35', para mostrarse en una
        sola columna en reportes y exportaciones."""
        letra = (author_letter or '').strip()
        numero = (author_number or '').strip()
        if letra and numero:
            return f"{letra}{numero}"
        return letra or numero or None

    @staticmethod
    def split_author_cutter(combinado):
        """Separa un valor combinado de notación Cutter (p. ej. 'M35') en
        su letra y número de autor por separado, para guardarlos en las
        columnas author_letter/author_number de la base de datos. Acepta
        tanto 'M35' como 'M 35' (con espacio)."""
        s = (combinado or '').strip().upper()
        if not s:
            return '', ''
        parts = s.split()
        if len(parts) >= 2:
            return parts[0].strip(), ' '.join(parts[1:]).strip()
        match = re.search(r'\d', s)
        if match:
            idx2 = match.start()
            return s[:idx2].strip(), s[idx2:].strip()
        return s, ''

    def _foreign_key_parent_map(self, table_name):
        try:
            self.c.execute(f"PRAGMA foreign_key_list({table_name})")
            return {row[3]: row[2] for row in self.c.fetchall()}
        except Exception:
            return {}

    def _rebuild_loans_table(self):
        self.c.execute("ALTER TABLE loans RENAME TO loans__pre_fk_fix")
        self.c.execute('''CREATE TABLE loans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            user_type TEXT NOT NULL,
            user_id TEXT NOT NULL,
            user_name TEXT,
            user_detail TEXT,
            user_sex TEXT,
            loan_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            return_date TEXT,
            status TEXT DEFAULT 'loaned',
            loan_type TEXT,
            barcode TEXT UNIQUE,
            registered_by TEXT,
            book_adquisicion TEXT,
            FOREIGN KEY(book_id) REFERENCES books(id)
        )''')
        self.c.execute('''INSERT INTO loans (
                id, book_id, user_type, user_id, user_name, user_detail, user_sex,
                loan_date, due_date, return_date, status, loan_type, barcode
            )
            SELECT
                id, book_id, user_type, user_id, user_name, user_detail, user_sex,
                loan_date, due_date, return_date, status, loan_type, barcode
            FROM loans__pre_fk_fix''')
        self.c.execute("DROP TABLE loans__pre_fk_fix")

    def _rebuild_loan_tokens_table(self):
        self.c.execute("ALTER TABLE loan_tokens RENAME TO loan_tokens__pre_fk_fix")
        self.c.execute('''CREATE TABLE loan_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            loan_id INTEGER NOT NULL UNIQUE,
            token TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            revoked INTEGER DEFAULT 0,
            FOREIGN KEY(loan_id) REFERENCES loans(id)
        )''')
        self.c.execute('''INSERT INTO loan_tokens (
                id, loan_id, token, created_at, revoked
            )
            SELECT
                id, loan_id, token, created_at, COALESCE(revoked, 0)
            FROM loan_tokens__pre_fk_fix''')
        self.c.execute("DROP TABLE loan_tokens__pre_fk_fix")

    def repair_foreign_keys_if_needed(self):
        try:
            repaired = False
            loans_fk = self._foreign_key_parent_map('loans')
            if loans_fk.get('book_id') != 'books':
                self._rebuild_loans_table()
                repaired = True

            tokens_fk = self._foreign_key_parent_map('loan_tokens')
            if repaired or tokens_fk.get('loan_id') != 'loans':
                self._rebuild_loan_tokens_table()
                repaired = True

            if repaired:
                self.conn.commit()
        except Exception as e:
            print(f"Error en repair_foreign_keys_if_needed: {e}")
            raise

    def _backfill_legacy_loan_user_fields(self):
        try:
            self.c.execute(
                "SELECT id, user_type, user_id, COALESCE(user_name,''), COALESCE(user_detail,''), COALESCE(user_sex,'') FROM loans"
            )
            rows = self.c.fetchall()
            updated = False

            for loan_id, user_type, user_id, user_name, user_detail, user_sex in rows:
                if user_name and user_detail and user_sex:
                    continue

                fill_name = user_name or "N/A"
                fill_detail = user_detail or ""
                fill_sex = user_sex or "M"

                if user_type == 'student':
                    student = self.get_student_by_control(user_id)
                    if student:
                        fill_name = student[1] or fill_name
                        detail_parts = []
                        if student[2]:
                            detail_parts.append(f"Carrera: {student[2]}")
                        if student[3]:
                            detail_parts.append(f"Semestre y Grupo: {student[3]}")
                        fill_detail = " | ".join(detail_parts) if detail_parts else (fill_detail or str(user_id))
                        fill_sex = student[4] or fill_sex
                    else:
                        fill_detail = fill_detail or str(user_id)
                elif user_type == 'staff':
                    try:
                        staff = self.get_staff_by_id(int(user_id))
                    except (TypeError, ValueError):
                        staff = None
                    if staff:
                        fill_name = staff[1] or fill_name
                        fill_detail = fill_detail or (f"Puesto: {staff[2]}" if staff[2] else str(user_id))
                        fill_sex = staff[3] or fill_sex
                    else:
                        fill_detail = fill_detail or str(user_id)
                else:
                    fill_detail = fill_detail or str(user_id)

                self.c.execute(
                    "UPDATE loans SET user_name=?, user_detail=?, user_sex=? WHERE id=?",
                    (fill_name, fill_detail, fill_sex, loan_id)
                )
                updated = True

            if updated:
                self.conn.commit()
        except Exception as e:
            print(f"Error en _backfill_legacy_loan_user_fields: {e}")

    def _dewey_sort_key_sql(self):
                                                                                 
                                                                                 
        return "CAST(CASE WHEN dewey_code GLOB '[0-9]*' THEN dewey_code ELSE NULL END AS REAL), dewey_code, anio"

    def renumber_books(self):
        """Recalcula total_books como la posición secuencial (1,2,3...) de cada
        libro al ordenar toda la colección por Código Dewey y luego por Año.
        Se debe llamar después de cualquier alta, edición, eliminación o
        importación de libros para mantener la numeración correcta."""
        try:
            self.c.execute(f"SELECT id FROM books ORDER BY {self._dewey_sort_key_sql()}, id")
            ids = [row[0] for row in self.c.fetchall()]
            self.c.executemany(
                "UPDATE books SET total_books=? WHERE id=?",
                [(str(i + 1), book_id) for i, book_id in enumerate(ids)]
            )
            self.conn.commit()
        except Exception as e:
            print(f"Error en renumber_books: {e}")

    def add_book(self, ejemplares, adquisicion, author_letter, author_number,
                 dewey_code, titulo, autor, isbn, anio,
                 editorial=None, tamano=None, paginas=None):
        try:
            self.c.execute('''INSERT INTO books 
                (ejemplares, adquisicion, author_letter, author_number,
                 dewey_code, titulo, autor, isbn, anio,
                 editorial, tamano, paginas)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
                (ejemplares, adquisicion, author_letter, author_number,
                 dewey_code, titulo, autor, isbn, anio,
                 editorial, tamano, paginas))
            self.conn.commit()
            self.renumber_books()
            return True
        except Exception as e:
            print(f"Error en add_book: {e}")
            return False

    def update_book(self, book_id, ejemplares, adquisicion, author_letter, author_number,
                    dewey_code, titulo, autor, isbn, anio,
                    editorial=None, tamano=None, paginas=None):
        try:
            self.c.execute('''UPDATE books SET 
                ejemplares=?, adquisicion=?, author_letter=?, author_number=?,
                dewey_code=?, titulo=?, autor=?, isbn=?, anio=?,
                editorial=?, tamano=?, paginas=?
                WHERE id=?''',
                (ejemplares, adquisicion, author_letter, author_number,
                 dewey_code, titulo, autor, isbn, anio,
                 editorial, tamano, paginas, book_id))
            self.conn.commit()
            self.renumber_books()
        except Exception as e:
            print(f"Error en update_book: {e}")
            raise

    def delete_book(self, book_id):
        try:
            self.c.execute("SELECT id FROM loans WHERE book_id=? AND status='loaned'", (book_id,))
            if self.c.fetchone():
                return False
            self.c.execute("DELETE FROM books WHERE id=?", (book_id,))
            self.conn.commit()
            self.renumber_books()
            return True
        except Exception as e:
            print(f"Error en delete_book: {e}")
            return False

    def search_books(self, field, keyword):
        field_map = {
            "Todos": "titulo LIKE ? OR autor LIKE ? OR isbn LIKE ? OR adquisicion LIKE ?",
            "Título": "titulo LIKE ?",
            "Autor": "autor LIKE ?",
            "ISBN": "isbn LIKE ?",
            "Adquisición": "adquisicion LIKE ?",
            "Año": "anio LIKE ?"
        }
        order = self._dewey_sort_key_sql()
        if field == "Todos":
            self.c.execute(f"SELECT * FROM books WHERE {field_map[field]} ORDER BY {order}",
                           (f'%{keyword}%', f'%{keyword}%', f'%{keyword}%', f'%{keyword}%'))
        else:
            self.c.execute(f"SELECT * FROM books WHERE {field_map[field]} ORDER BY {order}", (f'%{keyword}%',))
        return self.c.fetchall()

    def get_all_books(self):
                                                                                
                                                                            
                                                                          
                                                                          
                                                                       
        with self._lock:
            self.c._cursor.execute(f"SELECT * FROM books ORDER BY {self._dewey_sort_key_sql()}")
            return self.c._cursor.fetchall()

    def get_book_by_id(self, book_id):
        self.c.execute("SELECT * FROM books WHERE id=?", (book_id,))
        return self.c.fetchone()

    def get_last_adquisicion(self):
        """Devuelve el número de adquisición más alto registrado (como entero),
        o None si no hay ninguno numérico registrado. Ignora valores no numéricos
        y considera todos los números individuales (separados por coma)."""
        try:
            self.c.execute("SELECT adquisicion FROM books WHERE adquisicion IS NOT NULL AND adquisicion != ''")
            filas = self.c.fetchall()
            mejor = None
            for (adq,) in filas:
                for numero in parse_adquisiciones(adq):
                    if numero.isdigit():
                        val = int(numero)
                        if mejor is None or val > mejor:
                            mejor = val
            return mejor
        except Exception as e:
            print(f"Error en get_last_adquisicion: {e}")
            return None

    def get_adquisicion_duplicate_counts(self, adquisicion, exclude_id=None):
        """Para cada número de adquisición individual dentro de 'adquisicion',
        devuelve cuántas veces aparece ya en la base (además de las veces que
        se repite dentro del propio string, ej. '1234, 1234'). Se usa para
        avisar la CANTIDAD de duplicados detectados, no solo si existen.
        Devuelve dict {numero: {'total': N, 'libros': [...]}} solo para los
        números que tienen 1 o más coincidencias."""
        numeros = parse_adquisiciones(adquisicion)
        if not numeros:
            return {}
        self.c.execute("SELECT * FROM books WHERE adquisicion IS NOT NULL AND adquisicion != ''")
        todos = self.c.fetchall()
        resultado = {}
        for n in numeros:
            libros_encontrados = []
            for b in todos:
                if exclude_id is not None and b[0] == exclude_id:
                    continue
                if n in parse_adquisiciones(b[3]):
                    libros_encontrados.append(b)
            if libros_encontrados:
                resultado[n] = {'total': len(libros_encontrados), 'libros': libros_encontrados}
        return resultado

    def get_total_ejemplares(self):
        """Suma total de ejemplares en todo el acervo (usado para comparar
        contra el límite de inventario fijo/variable)."""
        self.c.execute("SELECT COALESCE(SUM(ejemplares), 0) FROM books")
        row = self.c.fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    def get_total_ejemplares_en_prestamo(self):
        """Cuenta cuántos ejemplares están actualmente prestados (préstamos
        con status='loaned'), para mostrarlo aparte sin afectar el total
        de 'ejemplares' que sigue funcionando igual que siempre."""
        self.c.execute("SELECT COUNT(*) FROM loans WHERE status='loaned'")
        row = self.c.fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    def get_oldest_book_candidate(self, exclude_id=None, limit=5):
        """Devuelve hasta 'limit' libros candidatos a sustitución: los de
        año de impresión más antiguo (anio). Los libros sin año capturado se
        excluyen porque no se puede determinar su antigüedad real."""
        if exclude_id is not None:
            self.c.execute(
                "SELECT * FROM books WHERE anio IS NOT NULL AND id != ? ORDER BY anio ASC, id ASC LIMIT ?",
                (exclude_id, limit))
        else:
            self.c.execute(
                "SELECT * FROM books WHERE anio IS NOT NULL ORDER BY anio ASC, id ASC LIMIT ?",
                (limit,))
        return self.c.fetchall()

    def check_inventory_limit(self, ejemplares_nuevos, exclude_id=None, config=None):
        """Compara el total de ejemplares que resultaría tras agregar/editar
        un libro contra el límite de inventario configurado (modo 'fijo').
        No bloquea nada: solo devuelve si se superaría el límite y una lista
        de libros candidatos a sustitución (los más antiguos por año), para
        que la UI muestre la advertencia/sugerencia.
        - exclude_id: si se está EDITANDO un libro existente, se debe restar
          su cantidad actual de ejemplares antes de sumar la nueva, para no
          contarlo dos veces.
        Devuelve (excede: bool, total_actual: int, total_tras_operacion: int,
                   limite: int, candidatos: list)."""
        cfg = config if config is not None else load_config()
        if cfg.get("inventory_limit_mode") != "fijo":
            return False, 0, 0, 0, []
        try:
            limite = int(cfg.get("inventory_limit_value") or 0)
        except (ValueError, TypeError):
            limite = 0
        if limite <= 0:
            return False, 0, 0, 0, []

        total_actual = self.get_total_ejemplares()
        ejemplares_previos = 0
        if exclude_id is not None:
            self.c.execute("SELECT ejemplares FROM books WHERE id=?", (exclude_id,))
            row = self.c.fetchone()
            ejemplares_previos = int(row[0]) if row and row[0] is not None else 0

        try:
            ejemplares_nuevos_int = int(ejemplares_nuevos)
        except (ValueError, TypeError):
            ejemplares_nuevos_int = 1

        total_tras = total_actual - ejemplares_previos + ejemplares_nuevos_int
        excede = total_tras > limite
        candidatos = self.get_oldest_book_candidate(exclude_id=exclude_id, limit=5) if excede else []
        return excede, total_actual, total_tras, limite, candidatos

    def add_student(self, control, name, career, grupo, sex, grado=None, grupo_letra=None):
        try:
            if (grado or grupo_letra) and not grupo:
                grupo = self.combine_grado_grupo(grado, grupo_letra)
            elif grupo and not (grado or grupo_letra):
                grado, grupo_letra = self._split_grado_grupo(grupo)
            self.c.execute('''INSERT OR REPLACE INTO students 
                (control_number, name, career, grupo, sex, grado, grupo_letra)
                VALUES (?,?,?,?,?,?,?)''', 
                (control, name, career, grupo, sex, grado, grupo_letra))
            self.conn.commit()
            return True
        except Exception as e:
            print(f"Error en add_student: {e}")
            return False

    def update_student(self, control, name, career, grupo, sex, grado=None, grupo_letra=None):
        try:
            if (grado or grupo_letra) and not grupo:
                grupo = self.combine_grado_grupo(grado, grupo_letra)
            elif grupo and not (grado or grupo_letra):
                grado, grupo_letra = self._split_grado_grupo(grupo)
            self.c.execute('''UPDATE students SET 
                name=?, career=?, grupo=?, sex=?, grado=?, grupo_letra=?
                WHERE control_number=?''',
                (name, career, grupo, sex, grado, grupo_letra, control))
            self.conn.commit()
            return True
        except Exception as e:
            print(f"Error en update_student: {e}")
            return False

    def delete_student(self, control):
        try:
            self.c.execute("SELECT id FROM loans WHERE user_type='student' AND user_id=? AND status='loaned'", (control,))
            if self.c.fetchone():
                return False
            self.c.execute("DELETE FROM students WHERE control_number=?", (control,))
            self.conn.commit()
            return True
        except Exception as e:
            print(f"Error en delete_student: {e}")
            return False

    def get_all_students(self):
        self.c.execute("SELECT control_number, name, career, grupo, sex, grado, grupo_letra FROM students ORDER BY name")
        return self.c.fetchall()

    def get_distinct_grados_grupos(self):
        """Devuelve la lista de combinaciones (grado, grupo_letra) detectadas entre
        los alumnos registrados, junto con la cantidad de alumnos de cada una."""
        self.c.execute('''
            SELECT COALESCE(grado, ''), COALESCE(grupo_letra, ''), COUNT(*)
            FROM students
            WHERE (grado IS NOT NULL AND grado != '') OR (grupo_letra IS NOT NULL AND grupo_letra != '')
            GROUP BY COALESCE(grado, ''), COALESCE(grupo_letra, '')
            ORDER BY 
                CAST(CASE WHEN grado GLOB '[0-9]*' THEN grado ELSE NULL END AS INTEGER),
                grado, grupo_letra
        ''')
        return self.c.fetchall()

    def get_students_by_grado_grupo(self, grado, grupo_letra):
        grado = grado or ''
        grupo_letra = grupo_letra or ''
        self.c.execute('''
            SELECT control_number, name, career, grupo, sex, grado, grupo_letra
            FROM students
            WHERE COALESCE(grado, '') = ? AND COALESCE(grupo_letra, '') = ?
            ORDER BY name
        ''', (grado, grupo_letra))
        return self.c.fetchall()

    def count_active_loans_for_students(self, controls):
        """Dado un listado de N° de control, devuelve los que tienen préstamos activos."""
        if not controls:
            return []
        placeholders = ','.join('?' for _ in controls)
        self.c.execute(
            f"SELECT DISTINCT user_id FROM loans WHERE user_type='student' AND status='loaned' AND user_id IN ({placeholders})",
            tuple(controls)
        )
        return [row[0] for row in self.c.fetchall()]

    def delete_grado_grupo(self, grado, grupo_letra):
        """Elimina TODOS los alumnos de un grado y grupo específico.
        Si alguno tiene préstamos activos, no elimina nada y devuelve
        (False, lista_de_alumnos_con_prestamos_activos)."""
        try:
            students = self.get_students_by_grado_grupo(grado, grupo_letra)
            if not students:
                return True, []
            controls = [s[0] for s in students]
            con_prestamos = self.count_active_loans_for_students(controls)
            if con_prestamos:
                nombres = {s[0]: s[1] for s in students}
                return False, [f"{nombres.get(c, c)} ({c})" for c in con_prestamos]

            grado = grado or ''
            grupo_letra = grupo_letra or ''
            self.c.execute('''
                DELETE FROM students
                WHERE COALESCE(grado, '') = ? AND COALESCE(grupo_letra, '') = ?
            ''', (grado, grupo_letra))
            self.conn.commit()
            return True, []
        except Exception as e:
            print(f"Error en delete_grado_grupo: {e}")
            return False, [f"Error: {e}"]

    def rename_grado_grupo(self, grado_actual, letra_actual, grado_nuevo, letra_nuevo):
        """Cambia el grado/grupo de TODOS los alumnos que coincidan con la
        combinación actual, a la nueva combinación indicada."""
        try:
            grado_actual = grado_actual or ''
            letra_actual = letra_actual or ''
            nuevo_grupo_combinado = self.combine_grado_grupo(grado_nuevo, letra_nuevo)
            self.c.execute('''
                UPDATE students
                SET grado=?, grupo_letra=?, grupo=?
                WHERE COALESCE(grado, '') = ? AND COALESCE(grupo_letra, '') = ?
            ''', (grado_nuevo or None, letra_nuevo or None, nuevo_grupo_combinado, grado_actual, letra_actual))
            self.conn.commit()
            return self.c.rowcount
        except Exception as e:
            print(f"Error en rename_grado_grupo: {e}")
            return 0

    def get_student_by_control(self, control):
        self.c.execute("SELECT * FROM students WHERE control_number=?", (control,))
        return self.c.fetchone()

    def add_staff(self, name, position, sex, rfc=None):
        try:
            self.c.execute('''INSERT INTO staff (name, position, sex, rfc) VALUES (?,?,?,?)''', (name, position, sex, rfc))
            self.conn.commit()
            return self.c.lastrowid
        except Exception as e:
            print(f"Error en add_staff: {e}")
            return None

    def update_staff(self, staff_id, name, position, sex, rfc=None):
        try:
            self.c.execute('''UPDATE staff SET name=?, position=?, sex=?, rfc=? WHERE id=?''', (name, position, sex, rfc, staff_id))
            self.conn.commit()
        except Exception as e:
            print(f"Error en update_staff: {e}")
            raise

    def delete_staff(self, staff_id):
        try:
            self.c.execute("SELECT id FROM loans WHERE user_type='staff' AND user_id=? AND status='loaned'", (str(staff_id),))
            if self.c.fetchone():
                return False
            self.c.execute("DELETE FROM staff WHERE id=?", (staff_id,))
            self.conn.commit()
            return True
        except Exception as e:
            print(f"Error en delete_staff: {e}")
            return False

    def get_staff_by_rfc(self, rfc):
        self.c.execute("SELECT * FROM staff WHERE rfc=?", (rfc,))
        return self.c.fetchone()

    def delete_staff_by_rfc(self, rfc):
                                                                             
                                                                         
        try:
            row = self.get_staff_by_rfc(rfc)
            if not row:
                return None                                
            return self.delete_staff(row[0])
        except Exception as e:
            print(f"Error en delete_staff_by_rfc: {e}")
            return False

    def get_all_staff(self):
        self.c.execute("SELECT * FROM staff ORDER BY name")
        return self.c.fetchall()

    def get_staff_by_id(self, staff_id):
        self.c.execute("SELECT * FROM staff WHERE id=?", (staff_id,))
        return self.c.fetchone()

    def get_available_copies(self, book_id):
        self.c.execute("SELECT ejemplares FROM books WHERE id=?", (book_id,))
        row = self.c.fetchone()
        if not row:
            return 0, 0, 0
        total = row[0] or 0
        self.c.execute(
            "SELECT COUNT(*) FROM loans WHERE book_id=? AND status='loaned'", (book_id,)
        )
        activos = self.c.fetchone()[0]
        disponibles = max(0, total - activos)
        return total, activos, disponibles

    def get_loan_history_for_user(self, user_id, user_type):
        utype = 'student' if user_type == 'Alumno' else 'staff'
        self.c.execute(
            '''SELECT loans.id, books.titulo, loans.loan_date, loans.due_date,
                      loans.return_date, loans.status, loans.loan_type, loans.barcode
               FROM loans JOIN books ON loans.book_id = books.id
               WHERE loans.user_type=? AND loans.user_id=?
               ORDER BY loans.loan_date DESC''',
            (utype, str(user_id))
        )
        return self.c.fetchall()

    def get_loan_days(self, loan_type):
        days = {
            'domicilio': 3,
            'fotocopiado': 1,
            'sala': 1,
            'salón': 1,
            'especial': 7
        }
        return days.get(loan_type, 1)

    def create_loan(self, book_id, user_type, user_id, user_name, user_detail, user_sex, loan_type, registered_by=None, book_adquisicion=None):
        try:
            with self._lock:
                self.c.execute("SELECT ejemplares FROM books WHERE id=?", (book_id,))
                result = self.c.fetchone()
                if not result:
                    return False, "Libro no encontrado"

                ejemplares = result[0]
                if ejemplares <= 0:
                    return False, "Libro no disponible (sin ejemplares)"

                days = self.get_loan_days(loan_type)
                loan_barcode = f"L{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
                loan_date = datetime.now().strftime("%Y-%m-%d")
                due_date = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")

                self.c.execute('''INSERT INTO loans 
                    (book_id, user_type, user_id, user_name, user_detail, user_sex,
                     loan_date, due_date, loan_type, barcode, status, registered_by, book_adquisicion)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (book_id, user_type, user_id, user_name, user_detail, user_sex,
                     loan_date, due_date, loan_type, loan_barcode, 'loaned', registered_by, book_adquisicion))

                self.c.execute("UPDATE books SET ejemplares = ejemplares - 1 WHERE id=?", (book_id,))
                self.conn.commit()
            return True, loan_barcode
        except Exception as e:
            print(f"Error en create_loan: {e}")
            return False, str(e)

    def get_acquisition_map(self):
        """Devuelve un dict {numero_adquisicion: (book_id, titulo)} con todos
        los números de adquisición actualmente en uso por algún libro."""
        mapa = {}
        self.c.execute("SELECT id, titulo, adquisicion FROM books WHERE adquisicion IS NOT NULL AND adquisicion != ''")
        for bid, titulo, adq in self.c.fetchall():
            for numero in parse_adquisiciones(adq):
                mapa[numero] = (bid, titulo)
        return mapa

    def get_all_careers(self):
        self.c.execute("SELECT id, nombre FROM careers ORDER BY nombre")
        return self.c.fetchall()

    def add_career(self, nombre):
        nombre = (nombre or '').strip()
        if not nombre:
            return False, "El nombre no puede estar vacío"
        try:
            self.c.execute("INSERT INTO careers (nombre) VALUES (?)", (nombre,))
            self.conn.commit()
            return True, None
        except sqlite3.IntegrityError:
            return False, "Esa carrera ya existe"
        except Exception as e:
            return False, str(e)

    def update_career(self, career_id, nombre):
        nombre = (nombre or '').strip()
        if not nombre:
            return False, "El nombre no puede estar vacío"
        try:
            self.c.execute("UPDATE careers SET nombre=? WHERE id=?", (nombre, career_id))
            self.conn.commit()
            return True, None
        except sqlite3.IntegrityError:
            return False, "Esa carrera ya existe"
        except Exception as e:
            return False, str(e)

    def delete_career(self, career_id):
        try:
            self.c.execute("DELETE FROM careers WHERE id=?", (career_id,))
            self.conn.commit()
            return True, None
        except Exception as e:
            return False, str(e)

    def return_loan(self, loan_id):
        try:
            with self._lock:
                self.c.execute("SELECT book_id FROM loans WHERE id=?", (loan_id,))
                book_id = self.c.fetchone()[0]
                self.c.execute("UPDATE loans SET return_date=?, status='returned' WHERE id=?", 
                               (datetime.now().strftime("%Y-%m-%d"), loan_id))
                self.c.execute("UPDATE books SET ejemplares = ejemplares + 1 WHERE id=?", (book_id,))
                self.conn.commit()
        except Exception as e:
            print(f"Error en return_loan: {e}")
            raise

    def get_active_loans(self):
        self.c.execute('''SELECT loans.*, books.titulo 
            FROM loans JOIN books ON loans.book_id = books.id
            WHERE loans.status='loaned' ORDER BY loans.due_date''')
        return self.c.fetchall()

    def get_active_loans_full(self):
        """Devuelve, para cada préstamo activo, TODOS los campos del libro
        y TODOS los campos del préstamo juntos (usado para exportar el
        Excel completo de préstamos activos). El orden de columnas de
        'books' y 'loans' es explícito para no depender de SELECT *."""
        self.c.execute('''
            SELECT
                books.id, books.total_books, books.ejemplares, books.adquisicion,
                books.author_letter, books.author_number, books.dewey_code,
                books.titulo, books.autor, books.isbn, books.anio,
                books.editorial, books.tamano, books.paginas,
                loans.id, loans.book_id, loans.user_type, loans.user_id,
                loans.user_name, loans.user_detail, loans.user_sex,
                loans.loan_date, loans.due_date, loans.return_date,
                loans.status, loans.loan_type, loans.barcode,
                loans.registered_by, loans.book_adquisicion
            FROM loans JOIN books ON loans.book_id = books.id
            WHERE loans.status='loaned'
            ORDER BY loans.due_date
        ''')
        return self.c.fetchall()

    def get_loaned_adquisiciones_for_book(self, book_id):
        """Devuelve la lista de números de adquisición individuales de un
        libro que están actualmente prestados (préstamos con status
        'loaned' y book_adquisicion registrado)."""
        self.c.execute(
            "SELECT book_adquisicion FROM loans WHERE book_id=? AND status='loaned' "
            "AND book_adquisicion IS NOT NULL AND book_adquisicion != ''",
            (book_id,)
        )
        prestados = []
        for (adq,) in self.c.fetchall():
            for numero in parse_adquisiciones(adq):
                if numero not in prestados:
                    prestados.append(numero)
        return prestados

    def get_loaned_adquisicion_details(self, book_id):
        """Devuelve [(numero, usuario, vencimiento, tipo_prestamo)] de las
        adquisiciones de un libro que están prestadas en este momento."""
        self.c.execute(
            "SELECT book_adquisicion, user_name, due_date, loan_type FROM loans "
            "WHERE book_id=? AND status='loaned' "
            "AND book_adquisicion IS NOT NULL AND book_adquisicion != '' "
            "ORDER BY due_date", (book_id,))
        detalle = []
        for adq, usuario, vence, tipo in self.c.fetchall():
            for numero in parse_adquisiciones(adq):
                detalle.append((numero, usuario or '', vence or '', tipo or ''))
        return detalle

    def replace_book_adquisicion(self, book_id, viejo, nuevo):
        """Reemplaza UN número de adquisición de un libro por otro. Valida
        que el nuevo no exista en ningún libro. Si el número viejo está en
        un préstamo activo, también lo actualiza ahí. Todo o nada."""
        viejo = (viejo or '').strip().upper()
        nuevo = (nuevo or '').strip().upper()
        if not nuevo or ',' in nuevo:
            raise ValueError("El nuevo número de adquisición no es válido (vacío o con comas).")
        if nuevo == viejo:
            raise ValueError("El nuevo número es igual al actual.")
        fila = self.get_book_by_id(book_id)
        if not fila:
            raise ValueError("El libro ya no existe.")
        numeros = parse_adquisiciones(fila[3])
        if viejo not in numeros:
            raise ValueError(f"El libro ya no tiene la adquisición {viejo}.")
        mapa = self.get_acquisition_map()
        if nuevo in mapa:
            raise ValueError(f"El número {nuevo} ya está asignado al libro \"{mapa[nuevo][1]}\".")
        nuevos = [nuevo if n == viejo else n for n in numeros]
        try:
            self.c.execute("UPDATE books SET adquisicion=? WHERE id=?",
                           (format_adquisiciones(nuevos), book_id))
            self.c.execute("SELECT id, book_adquisicion FROM loans WHERE book_id=? AND status='loaned' "
                           "AND book_adquisicion IS NOT NULL AND book_adquisicion != ''", (book_id,))
            for loan_id, adq in self.c.fetchall():
                lista = parse_adquisiciones(adq)
                if viejo in lista:
                    lista = [nuevo if n == viejo else n for n in lista]
                    self.c.execute("UPDATE loans SET book_adquisicion=? WHERE id=?",
                                   (format_adquisiciones(lista), loan_id))
            self.conn.commit()
        except Exception:
            try:
                self.conn.rollback()
            except Exception:
                pass
            raise

    def get_loan_by_barcode(self, barcode):
        self.c.execute('''SELECT loans.*, books.titulo 
            FROM loans JOIN books ON loans.book_id = books.id
            WHERE loans.barcode=?''', (barcode,))
        return self.c.fetchone()

    def get_loan_by_id(self, loan_id):
        self.c.execute('''SELECT loans.*, books.titulo
            FROM loans JOIN books ON loans.book_id = books.id
            WHERE loans.id=?''', (loan_id,))
        return self.c.fetchone()

    def get_active_loans_for_user(self, user_type, user_id):
        self.c.execute('''SELECT loans.*, books.titulo 
            FROM loans JOIN books ON loans.book_id = books.id
            WHERE loans.status='loaned' AND loans.user_type=? AND loans.user_id=?
            ORDER BY loans.due_date''', (user_type, str(user_id)))
        return self.c.fetchall()

    def get_overdue_loans(self):
                                                                        
                                                                      
                                                                     
                                                                    
                                                                     
                                                                    
                                                           
                                                                      
        self.c.execute('''SELECT loans.*, COALESCE(books.titulo, '(libro no encontrado)')
            FROM loans LEFT JOIN books ON loans.book_id = books.id
            WHERE loans.status='loaned' ORDER BY loans.due_date''')
        all_loaned = self.c.fetchall()
        today = datetime.now().date()
        overdue = []
        for loan in all_loaned:
            due = self._parse_date_lenient(loan[8])
            if due is None:
                continue
            if due < today:
                overdue.append(loan)
        return overdue

    @staticmethod
    def _parse_date_lenient(value):
        """Convierte a date() de forma tolerante: acepta fechas sin cero a
        la izquierda ('2026-6-27'), con hora pegada ('2026-06-27 10:00:00'
        o '2026-06-27T10:00:00'), o con espacios de mas. Devuelve None si
        de verdad no se puede interpretar, en vez de tronar."""
        if not value:
            return None
        text = str(value).strip()
        if not text:
            return None
                                                                      
        text = text.split('T')[0].split(' ')[0].strip()
        m = re.match(r'^(\d{4})-(\d{1,2})-(\d{1,2})$', text)
        if m:
            try:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                return datetime(y, mo, d).date()
            except ValueError:
                return None
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        return None

    def monthly_report(self, month, year):
        start = f"{year}-{month:02d}-01"
        if month == 12:
            end = f"{year+1}-01-01"
        else:
            end = f"{year}-{month+1:02d}-01"
        self.c.execute('''SELECT loans.*, books.titulo 
            FROM loans JOIN books ON loans.book_id = books.id
            WHERE loan_date >= ? AND loan_date < ?''', (start, end))
        return self.c.fetchall()

    # ------------------------------------------------------------------
    # Reportes periódicos (NUEVO): semestral, mensual, deudores por mes y
    # estadística mensual por libro. Solo LEEN la base; no modifican nada.
    # ------------------------------------------------------------------
    @staticmethod
    def _loan_is_student(loan):
        return str(loan[2] or '').strip().lower() in ('student', 'alumno', 'alumna')

    # Columnas de loans en orden CANÓNICO (0-14) + título (último). Se piden
    # por nombre, no con loans.*, para que los reportes nuevos funcionen igual
    # aunque una base muy antigua tenga las columnas en otro orden físico.
    _LOAN_COLS_SQL = ("loans.id, loans.book_id, loans.user_type, loans.user_id, loans.user_name, "
                      "loans.user_detail, loans.user_sex, loans.loan_date, loans.due_date, "
                      "loans.return_date, loans.status, loans.loan_type, loans.barcode, "
                      "loans.registered_by, loans.book_adquisicion, "
                      "COALESCE(books.titulo, '(libro no encontrado)')")

    def loans_in_range(self, start_date, end_date):
        """Préstamos (columnas canónicas + título) cuya fecha de préstamo cae
        entre start_date y end_date (ambos date, inclusivos). Usa el parser de
        fechas tolerante para no perder filas con formato irregular."""
        self.c.execute(f'''SELECT {self._LOAN_COLS_SQL}
            FROM loans LEFT JOIN books ON loans.book_id = books.id
            ORDER BY loans.loan_date, loans.id''')
        out = []
        for loan in self.c.fetchall():
            d = self._parse_date_lenient(loan[7])
            if d is not None and start_date <= d <= end_date:
                out.append(loan)
        return out

    MESES_ES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio',
                'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

    def loan_history_rows(self):
        """Histórico completo de préstamos (todos los estados), una fila por
        préstamo con el título del libro. ÚNICA fuente para la exportación
        manual (export_loans_to_excel) y el respaldo automático (_gen_prestamos)."""
        with self._lock:
            self.c.execute(
                "SELECT l.id, b.titulo, l.user_type, l.user_id, l.user_name, "
                "l.user_detail, l.user_sex, l.loan_date, l.due_date, "
                "l.return_date, l.status, l.loan_type, l.barcode, l.registered_by, "
                "l.book_adquisicion "
                "FROM loans l LEFT JOIN books b ON b.id = l.book_id "
                "ORDER BY l.id"
            )
            return self.c.fetchall()

    def semester_table(self, year, half, filtro='Todos'):
        """Filas ya listas del reporte 'préstamos cada 6 meses'. Lo usan la
        pestaña (con filtro Alumno/Personal) y el respaldo automático."""
        today = datetime.now().date()
        loans = self.semester_report(year, half)
        details = self.get_loan_details_batch(loans)
        rows, tags, por_mes = [], [], {}
        alumnos = personal = 0
        for loan in loans:
            ud = details[(loan[2], str(loan[3]))]
            if filtro == 'Alumno' and ud['tipo_usuario'] != 'Alumno':
                continue
            if filtro == 'Personal' and ud['tipo_usuario'] != 'Personal':
                continue
            if loan[10] == 'returned':
                estado = 'Devuelto'
            else:
                due = self._parse_date_lenient(loan[8])
                estado = 'Vencido' if (due is not None and due < today) else 'Activo'
            rows.append((loan[0], loan[-1], ud['tipo_usuario'], ud['nombre'], ud['especialidad'],
                         ud['semestre_grupo'], ud['puesto'], ud['sexo'], loan[7], loan[8],
                         estado, loan[11]))
            tags.append('vencido' if estado == 'Vencido'
                        else ('alumno' if ud['tipo_usuario'] == 'Alumno' else 'personal'))
            m = self._parse_date_lenient(loan[7]).month
            por_mes[m] = por_mes.get(m, 0) + 1
            if ud['tipo_usuario'] == 'Alumno':
                alumnos += 1
            else:
                personal += 1
        meses = list(range(1, 7) if half == 1 else range(7, 13))
        return {'rows': rows, 'tags': tags, 'por_mes': por_mes, 'alumnos': alumnos,
                'personal': personal, 'meses': meses,
                'periodo': "Enero–Junio" if half == 1 else "Julio–Diciembre"}

    def monthly_table(self, year):
        """Filas del reporte 'préstamos de libros por mes' (12 meses + TOTAL)."""
        meses = self.monthly_summary_for_year(year)
        rows, tags = [], []
        tot = {k: 0 for k in ('total', 'devueltos', 'activos', 'vencidos', 'alumnos', 'personal')}
        for m in range(1, 13):
            r = meses[m]
            top = max(r['libros'].items(), key=lambda kv: (kv[1], str(kv[0])), default=None)
            rows.append((self.MESES_ES[m - 1], r['total'], r['devueltos'], r['activos'],
                         r['vencidos'], r['alumnos'], r['personal'],
                         f"{top[0]} ({top[1]})" if top else "—"))
            tags.append('vencido' if r['vencidos'] else '')
            for k in tot:
                tot[k] += r[k]
        rows.append((f"TOTAL {year}", tot['total'], tot['devueltos'], tot['activos'],
                     tot['vencidos'], tot['alumnos'], tot['personal'], ''))
        tags.append('total')
        return {'rows': rows, 'tags': tags, 'tot': tot}

    def debtors_table(self, month, year):
        """Filas del reporte 'deudores por mes' + cuántas personas distintas."""
        today = datetime.now().date()
        loans = self.debtors_by_month(month, year)
        rows = []
        for loan in loans:
            due = self._parse_date_lenient(loan[8])
            rows.append((loan[0], loan[-1], loan[4], loan[5], loan[6], loan[7], loan[8],
                         (today - due).days, loan[11]))
        personas = len({(l[2], str(l[3]), l[4]) for l in loans})
        return {'rows': rows, 'personas': personas}

    @staticmethod
    def semester_bounds(year, half):
        """half=1 -> 1 ene a 30 jun; half=2 -> 1 jul a 31 dic."""
        if half == 1:
            return datetime(year, 1, 1).date(), datetime(year, 6, 30).date()
        return datetime(year, 7, 1).date(), datetime(year, 12, 31).date()

    @staticmethod
    def month_bounds(year, month):
        first = datetime(year, month, 1).date()
        nxt = datetime(year + 1, 1, 1).date() if month == 12 else datetime(year, month + 1, 1).date()
        return first, nxt - timedelta(days=1)

    def semester_report(self, year, half):
        start, end = self.semester_bounds(year, half)
        return self.loans_in_range(start, end)

    def monthly_summary_for_year(self, year):
        """Una fila por mes (1-12) con totales de préstamos de ese mes."""
        today = datetime.now().date()
        loans = self.loans_in_range(datetime(year, 1, 1).date(), datetime(year, 12, 31).date())
        meses = {m: {'total': 0, 'devueltos': 0, 'activos': 0, 'vencidos': 0,
                     'alumnos': 0, 'personal': 0, 'libros': {}} for m in range(1, 13)}
        for loan in loans:
            m = self._parse_date_lenient(loan[7]).month
            r = meses[m]
            r['total'] += 1
            if loan[10] == 'returned':
                r['devueltos'] += 1
            else:
                due = self._parse_date_lenient(loan[8])
                if due is not None and due < today:
                    r['vencidos'] += 1
                else:
                    r['activos'] += 1
            if self._loan_is_student(loan):
                r['alumnos'] += 1
            else:
                r['personal'] += 1
            r['libros'][loan[-1]] = r['libros'].get(loan[-1], 0) + 1
        return meses

    def debtors_by_month(self, month, year):
        """Préstamos que SIGUEN sin devolverse y cuya fecha límite cae en el
        mes indicado (y ya venció). Misma forma que get_overdue_loans."""
        first, last = self.month_bounds(year, month)
        today = datetime.now().date()
        self.c.execute(f'''SELECT {self._LOAN_COLS_SQL}
            FROM loans LEFT JOIN books ON loans.book_id = books.id
            WHERE loans.status='loaned' ORDER BY loans.due_date''')
        out = []
        for loan in self.c.fetchall():
            due = self._parse_date_lenient(loan[8])
            if due is not None and due < today and first <= due <= last:
                out.append(loan)
        return out

    def book_stats_for_month(self, month, year):
        """Estadística por libro de los préstamos hechos en el mes:
        (título, autor, dewey, veces, devueltos, pendientes, alumnos, personal)."""
        first, last = self.month_bounds(year, month)
        loans = self.loans_in_range(first, last)
        self.c.execute("SELECT id, autor, dewey_code FROM books")
        meta = {r[0]: (r[1] or '', r[2] or '') for r in self.c.fetchall()}
        agg = {}
        for loan in loans:
            a = agg.setdefault(loan[1], {'titulo': loan[-1], 'veces': 0, 'dev': 0,
                                         'pend': 0, 'al': 0, 'pe': 0})
            a['veces'] += 1
            if loan[10] == 'returned':
                a['dev'] += 1
            else:
                a['pend'] += 1
            if self._loan_is_student(loan):
                a['al'] += 1
            else:
                a['pe'] += 1
        rows = []
        for bid, a in agg.items():
            autor, dewey = meta.get(bid, ('', ''))
            rows.append((a['titulo'], autor, dewey, a['veces'], a['dev'], a['pend'], a['al'], a['pe']))
        rows.sort(key=lambda r: (-r[3], str(r[0])))
        return rows

    @staticmethod
    def _parse_frozen_user_detail(detail):
        """Parsea el texto congelado guardado en loans.user_detail, por
        ejemplo 'Carrera: PROGRAMACIÓN | Semestre y Grupo: 5°A' o
        'Puesto: Bibliotecario'. Se usa cuando el alumno/personal ya no
        existe en su tabla y solo queda el dato congelado del préstamo;
        antes este dato se descartaba y 'Semestre y Grupo' siempre
        mostraba 'N/A' aunque la información sí estuviera guardada."""
        especialidad = semestre_grupo = puesto = 'N/A'
        if detail:
            for part in detail.split('|'):
                part = part.strip()
                low = part.lower()
                if low.startswith('carrera:'):
                    especialidad = part.split(':', 1)[1].strip() or 'N/A'
                elif low.startswith('semestre y grupo:'):
                    semestre_grupo = part.split(':', 1)[1].strip() or 'N/A'
                elif low.startswith('puesto:'):
                    puesto = part.split(':', 1)[1].strip() or 'N/A'
        return especialidad, semestre_grupo, puesto

    def get_loan_details_batch(self, loans):
        """Versión sin N+1 de get_loan_with_user_details: en vez de hacer un
        SELECT a 'students' o 'staff' por cada préstamo del reporte, junta
        todos los IDs primero y hace como máximo 2 consultas (una con
        WHERE control_number IN (...) y otra con WHERE id IN (...)).
        Devuelve un dict {(user_type, str(user_id)): info_dict} para hacer
        lookup instantáneo en el loop de la UI, sin perder el comportamiento
        actual de mostrar el dato VIGENTE del alumno/personal (no el dato
        congelado al momento del préstamo)."""
        student_controls = {str(l[3]) for l in loans if l[2] == 'student'}
        staff_ids = set()
        for l in loans:
            if l[2] == 'staff':
                try:
                    staff_ids.add(int(l[3]))
                except (ValueError, TypeError):
                    pass

        students_map = {}
        if student_controls:
            placeholders = ','.join('?' for _ in student_controls)
            self.c.execute(
                f"SELECT * FROM students WHERE control_number IN ({placeholders})",
                tuple(student_controls)
            )
            for s in self.c.fetchall():
                students_map[str(s[0])] = s

        staff_map = {}
        if staff_ids:
            placeholders = ','.join('?' for _ in staff_ids)
            self.c.execute(
                f"SELECT * FROM staff WHERE id IN ({placeholders})",
                tuple(staff_ids)
            )
            for st in self.c.fetchall():
                staff_map[st[0]] = st

        result = {}
        for loan in loans:
            key = (loan[2], str(loan[3]))
            if loan[2] == 'student':
                student = students_map.get(str(loan[3]))
                if student:
                    result[key] = {
                        'nombre':         student[1],
                        'especialidad':   student[2] or 'N/A',
                        'semestre_grupo': student[3] or 'N/A',
                        'puesto':         'Alumno',
                        'sexo':           student[4] or 'N/A',
                        'tipo_usuario':   'Alumno'
                    }
                    continue
            elif loan[2] == 'staff':
                try:
                    staff = staff_map.get(int(loan[3]))
                except (ValueError, TypeError):
                    staff = None
                if staff:
                    result[key] = {
                        'nombre':         staff[1],
                        'especialidad':   'N/A',
                        'semestre_grupo': 'N/A',
                        'puesto':         staff[2] or 'N/A',
                        'sexo':           staff[3] or 'N/A',
                        'tipo_usuario':   'Personal'
                    }
                    continue
                                                                            
                                                                     
                                                                       
            especialidad, semestre_grupo, puesto = self._parse_frozen_user_detail(loan[5])
            tipo_usuario = 'Alumno' if loan[2] == 'student' else ('Personal' if loan[2] == 'staff' else (loan[2] or 'N/A'))
            if tipo_usuario == 'Personal':
                                                                                            
                puesto = puesto if puesto != 'N/A' else 'N/A'
            result[key] = {
                'nombre':         loan[4] or 'N/A',
                'especialidad':   especialidad,
                'semestre_grupo': semestre_grupo,
                'puesto':         puesto,
                'sexo':           loan[6] or 'N/A',
                'tipo_usuario':   tipo_usuario
            }
        return result

    def get_loan_with_user_details(self, loan):
        if loan[2] == 'student':
            student = self.get_student_by_control(loan[3])
            if student:
                return {
                    'nombre':         student[1],
                    'especialidad':   student[2] or 'N/A',
                    'semestre_grupo': student[3] or 'N/A',
                    'puesto':         'Alumno',
                    'sexo':           student[4] or 'N/A',
                    'tipo_usuario':   'Alumno'
                }
        elif loan[2] == 'staff':
            staff = self.get_staff_by_id(int(loan[3]))
            if staff:
                return {
                    'nombre':         staff[1],
                    'especialidad':   'N/A',
                    'semestre_grupo': 'N/A',
                    'puesto':         staff[2] or 'N/A',
                    'sexo':           staff[3] or 'N/A',
                    'tipo_usuario':   'Personal'
                }
        especialidad, semestre_grupo, puesto = self._parse_frozen_user_detail(loan[5])
        tipo_usuario = 'Alumno' if loan[2] == 'student' else ('Personal' if loan[2] == 'staff' else (loan[2] or 'N/A'))
        return {
            'nombre':         loan[4] or 'N/A',
            'especialidad':   especialidad,
            'semestre_grupo': semestre_grupo,
            'puesto':         puesto,
            'sexo':           loan[6] or 'N/A',
            'tipo_usuario':   tipo_usuario
        }

    _EXPORTABLE_TABLES = {'books', 'students', 'staff', 'loans', 'loan_tokens'}

    def add_donation_receipt(self, filename, filepath, tipo, donantes_texto, grado_grupo,
                              carrera, generacion, num_libros, registrado_por):
        """Guarda en la base de datos el registro de un recibo de donación/
        subsidio generado, para poder consultar su historial más adelante
        (nombre de quien donó, grado y grupo, carrera y generación)."""
        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            self.c.execute(
                "INSERT INTO donation_receipts "
                "(filename, filepath, tipo, donantes, grado_grupo, carrera, generacion, "
                " num_libros, fecha, registrado_por, subido_nube) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (filename, filepath, tipo, donantes_texto, grado_grupo, carrera,
                 generacion, num_libros, fecha, registrado_por)
            )
            self.conn.commit()
            return self.c.lastrowid

    def get_donation_receipts(self):
        """Regresa todo el historial de recibos de donación/subsidio,
        del más reciente al más antiguo."""
        with self._lock:
            self.c.execute(
                "SELECT id, filename, filepath, tipo, donantes, grado_grupo, carrera, "
                "generacion, num_libros, fecha, registrado_por, subido_nube "
                "FROM donation_receipts ORDER BY id DESC"
            )
            return self.c.fetchall()

    def mark_donation_receipt_uploaded(self, filename):
        with self._lock:
            self.c.execute(
                "UPDATE donation_receipts SET subido_nube = 1 WHERE filename = ?",
                (filename,)
            )
            self.conn.commit()

    def export_to_excel(self, table, filepath):
        if table not in self._EXPORTABLE_TABLES:
            raise ValueError(f"Tabla no permitida para exportar: {table}")
        with self._lock:
            self.c.execute(f"SELECT * FROM {table}")
            rows = self.c.fetchall()
            col_names = [desc[0] for desc in self.c.description]

        wb = openpyxl.Workbook()
        try:
            ws = wb.active
            ws.title = table.capitalize()

            ws.append(col_names)
            for row in rows:
                ws.append(row)

            for col in ws.columns:
                max_len = 0
                col_letter = col[0].column_letter
                for cell in col:
                    try:
                        max_len = max(max_len, len(str(cell.value)))
                    except:
                        pass
                ws.column_dimensions[col_letter].width = min(max_len + 2, 50)

            wb.save(filepath)
        finally:
            wb.close()

    def _style_export_sheet(self, ws, headers):
        """Aplica el mismo estilo visual azul rey/blanco, encabezados y bordes
        mayúsculas) que ya se usa en export_to_excel_inventory, para que
        todas las exportaciones manuales luzcan iguales."""
        COLOR_ROYAL = "1746A2"
        COLOR_ROYAL_SOFT = "EAF0FF"
        COLOR_GRIS_BORDE = "D9C6C9"

        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color=COLOR_ROYAL, end_color=COLOR_ROYAL, fill_type="solid")
        header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        row_fill_alt = PatternFill(start_color=COLOR_ROYAL_SOFT, end_color=COLOR_ROYAL_SOFT, fill_type="solid")
        thin_side = Side(style="thin", color=COLOR_GRIS_BORDE)
        cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
        cell_align = Alignment(horizontal="left", vertical="center", wrap_text=False)

        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            cell.border = cell_border
        ws.row_dimensions[1].height = 26
        return row_fill_alt, cell_border, cell_align

    def _finalize_export_sheet(self, ws, row_fill_alt, cell_border, cell_align, start_row=2):
        """Aplica bordes, alineación y franjas de color alternadas a las
        filas de datos, y ajusta el ancho de columnas."""
        for r in range(start_row, ws.max_row + 1):
            fill = row_fill_alt if (r - start_row) % 2 == 1 else None
            for cell in ws[r]:
                cell.border = cell_border
                cell.alignment = cell_align
                if fill:
                    cell.fill = fill
        for col in ws.columns:
            max_len = 0
            col_letter = col[0].column_letter
            for cell in col:
                try:
                    max_len = max(max_len, len(str(cell.value)) if cell.value is not None else 0)
                except Exception:
                    pass
            ws.column_dimensions[col_letter].width = min(max_len + 3, 50)

    def export_students_to_excel(self, filepath):
        """Exporta alumnos con Grado y Grupo (letra) en columnas separadas,
        para que el archivo se pueda reimportar sin ambigüedad (evita el
        problema de reconstruir grado/letra a partir de un texto combinado
        tipo '5°A' que a veces no se pudo separar bien)."""
        students = self.get_all_students()

        wb = openpyxl.Workbook()
        try:
            ws = wb.active
            ws.title = "Alumnos"

            headers = ["N° CONTROL", "NOMBRE", "CARRERA", "GRADO", "GRUPO", "SEXO"]
            row_fill_alt, cell_border, cell_align = self._style_export_sheet(ws, headers)

            for student in students:
                control, name, career, grupo_legado, sex, grado, grupo_letra = student
                ws.append([control, name, career, grado or '', grupo_letra or '', sex])

            self._finalize_export_sheet(ws, row_fill_alt, cell_border, cell_align)
            wb.save(filepath)
        finally:
            wb.close()

    def export_staff_to_excel(self, filepath):
        staff = self.get_all_staff()

        wb = openpyxl.Workbook()
        try:
            ws = wb.active
            ws.title = "Personal"

            headers = ["ID", "NOMBRE", "PUESTO", "SEXO", "RFC"]
            row_fill_alt, cell_border, cell_align = self._style_export_sheet(ws, headers)

            for s in staff:
                ws.append(list(s))

            self._finalize_export_sheet(ws, row_fill_alt, cell_border, cell_align)
            wb.save(filepath)
        finally:
            wb.close()

    def export_loans_to_excel(self, filepath):
        """Exporta el histórico completo de préstamos (todos los estados)
        con encabezados en español y el mismo estilo visual que las demás
        exportaciones manuales."""
        rows = self.loan_history_rows()

        wb = openpyxl.Workbook()
        try:
            ws = wb.active
            ws.title = "Prestamos"

            headers = ["ID", "LIBRO", "TIPO USUARIO", "ID USUARIO", "NOMBRE",
                       "DETALLE", "SEXO", "FECHA PRÉSTAMO", "FECHA LÍMITE",
                       "FECHA DEVOLUCIÓN", "ESTADO", "TIPO PRÉSTAMO",
                       "CÓDIGO DE BARRAS", "REGISTRADO POR", "ADQUISICIÓN PRESTADA"]
            row_fill_alt, cell_border, cell_align = self._style_export_sheet(ws, headers)

            for row in rows:
                ws.append(list(row))

            self._finalize_export_sheet(ws, row_fill_alt, cell_border, cell_align)
            wb.save(filepath)
        finally:
            wb.close()



    def import_staff_from_excel(self, filepath):
        wb = openpyxl.load_workbook(filepath)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return 0, []

        count = 0
        errors = []

                                                                          
                                                                       
        self.c.execute("SELECT name FROM staff")
        existing_names = {r[0] for r in self.c.fetchall()}
        self.c.execute("SELECT rfc FROM staff WHERE rfc IS NOT NULL")
        existing_rfcs = {r[0] for r in self.c.fetchall()}

        pending_no_rfc = 0

        for idx, row in enumerate(rows[1:], start=2):
            if not any(row):
                continue

            name = row[0] if len(row) > 0 and row[0] else None
            position = row[1] if len(row) > 1 and row[1] else None
            sex_raw = str(row[2]).strip().upper() if len(row) > 2 and row[2] else 'M'
            sex = 'F' if sex_raw in ('F', 'FEMENINO', 'FEMENINA', 'MUJER', 'FEM') else 'M'
            rfc_raw = str(row[3]).strip().upper() if len(row) > 3 and row[3] is not None else ''

            if not name:
                errors.append(f"Fila {idx}: Nombre vacío")
                continue

            if name in existing_names:
                errors.append(f"Fila {idx}: '{name}' ya existe (se omitió)")
                continue

                                                                              
                                                                          
            if not rfc_raw or rfc_raw == '0':
                pending_no_rfc += 1
                rfc = f"SIN-RFC-{pending_no_rfc:03d}"
                while rfc in existing_rfcs:
                    pending_no_rfc += 1
                    rfc = f"SIN-RFC-{pending_no_rfc:03d}"
            else:
                rfc = rfc_raw
                if rfc in existing_rfcs:
                    errors.append(f"Fila {idx}: '{name}' - RFC {rfc} duplicado (se omitió)")
                    continue

            try:
                self.c.execute(
                    "INSERT INTO staff (name, position, sex, rfc) VALUES (?,?,?,?)",
                    (name, position, sex, rfc)
                )
                existing_names.add(name)
                existing_rfcs.add(rfc)
                count += 1
            except Exception as e:
                errors.append(f"Fila {idx}: Error - {str(e)}")

        self.conn.commit()
        return count, errors

    def import_from_csv(self, table, filepath):
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                sample = f.read(1024)
                f.seek(0)
                sniffer = csv.Sniffer()
                try:
                    delimiter = sniffer.sniff(sample).delimiter
                except:
                    delimiter = ','
                
                reader = csv.reader(f, delimiter=delimiter)
                headers = next(reader)
                headers = [h.strip().replace('\ufeff', '') for h in headers]
                
                if table == 'students':
                    expected_headers = ['control_number', 'name', 'career', 'grupo', 'sex']
                    spanish_headers = ['N° Control', 'Nombre', 'Carrera', 'Semestre y Grupo', 'Sexo']
                    
                    col_map = {}
                    for i, h in enumerate(headers):
                        h_lower = h.lower().strip()
                        for j, exp in enumerate(expected_headers):
                            if exp in h_lower or (j < len(spanish_headers) and spanish_headers[j].lower() in h_lower):
                                col_map[expected_headers[j]] = i
                                break
                    
                    if not col_map:
                        for i, exp in enumerate(expected_headers):
                            if i < len(headers):
                                col_map[exp] = i
                    
                    count = 0
                    errors = []
                    for row_num, row in enumerate(reader, start=2):
                        if not any(row):
                            continue
                        
                        control = row[col_map['control_number']].strip() if 'control_number' in col_map and col_map['control_number'] < len(row) else None
                        name = row[col_map['name']].strip() if 'name' in col_map and col_map['name'] < len(row) else None
                        career = row[col_map['career']].strip() if 'career' in col_map and col_map['career'] < len(row) else None
                        grupo = row[col_map['grupo']].strip() if 'grupo' in col_map and col_map['grupo'] < len(row) else None
                        _sex_raw = (row[col_map['sex']].strip().upper() if 'sex' in col_map and col_map['sex'] < len(row) else '')
                        if _sex_raw in ('F', 'FEMENINO', 'FEMENINA', 'MUJER', 'FEM'):
                            sex = 'F'
                        else:
                            sex = 'M'
                        
                        if not control:
                            errors.append(f"Fila {row_num}: N° Control vacío")
                            continue
                        if not name:
                            errors.append(f"Fila {row_num}: Nombre vacío")
                            continue
                        
                        try:
                            self.c.execute('''INSERT OR REPLACE INTO students 
                                (control_number, name, career, grupo, sex)
                                VALUES (?,?,?,?,?)''', 
                                (control, name, career, grupo, sex))
                            count += 1
                        except Exception as e:
                            errors.append(f"Fila {row_num}: Error - {str(e)}")
                    
                    self.conn.commit()
                    return count, errors
                
                elif table == 'staff':
                    col_map = {}
                    for i, h in enumerate(headers):
                        h_lower = h.lower().strip()
                        if 'nombre' in h_lower or 'name' in h_lower:
                            col_map['name'] = i
                        elif 'puesto' in h_lower or 'position' in h_lower:
                            col_map['position'] = i
                        elif 'sex' in h_lower or 'sexo' in h_lower:
                            col_map['sex'] = i
                        elif 'rfc' in h_lower:
                            col_map['rfc'] = i
                        elif 'id' in h_lower:
                            col_map['id'] = i
                    
                    if 'name' not in col_map:
                        col_map['name'] = 0 if len(headers) > 0 else None
                        col_map['position'] = 1 if len(headers) > 1 else None
                        col_map['sex'] = 2 if len(headers) > 2 else None
                        col_map['rfc'] = 3 if len(headers) > 3 else None
                    
                    count = 0
                    errors = []

                                                                            
                                                                             
                                                                           
                    self.c.execute("SELECT id, name FROM staff")
                    existing_by_name = {name: sid for sid, name in self.c.fetchall()}

                    for row_num, row in enumerate(reader, start=2):
                        if not any(row):
                            continue
                        
                        name = row[col_map['name']].strip() if col_map.get('name') is not None and col_map['name'] < len(row) else None
                        position = row[col_map['position']].strip() if col_map.get('position') is not None and col_map['position'] < len(row) else None
                        _sex_raw = (row[col_map['sex']].strip().upper() if col_map.get('sex') is not None and col_map['sex'] < len(row) else '')
                        if _sex_raw in ('F', 'FEMENINO', 'FEMENINA', 'MUJER', 'FEM'):
                            sex = 'F'
                        else:
                            sex = 'M'
                        rfc = (row[col_map['rfc']].strip() if col_map.get('rfc') is not None and col_map['rfc'] < len(row) and row[col_map['rfc']] else None)
                        
                        if not name:
                            errors.append(f"Fila {row_num}: Nombre vacío")
                            continue
                        
                        try:
                            existing_id = existing_by_name.get(name)
                            if existing_id is not None:
                                self.c.execute('''UPDATE staff SET position=?, sex=?, rfc=? WHERE id=?''', 
                                             (position, sex, rfc, existing_id))
                            else:
                                self.c.execute('''INSERT INTO staff (name, position, sex, rfc) VALUES (?,?,?,?)''', 
                                             (name, position, sex, rfc))
                                existing_by_name[name] = self.c.lastrowid
                            count += 1
                        except Exception as e:
                            errors.append(f"Fila {row_num}: Error - {str(e)}")
                    
                    self.conn.commit()
                    return count, errors
                
                else:
                    placeholders = ','.join(['?' for _ in headers])
                    sql = f"INSERT OR IGNORE INTO {table} ({','.join(headers)}) VALUES ({placeholders})"
                    count = 0
                    for row in reader:
                        if not any(row):
                            continue
                        try:
                            self.c.execute(sql, row)
                            count += 1
                        except Exception as e:
                            print(f"Error al importar fila: {e}")
                    self.conn.commit()
                    return count, []
                    
        except Exception as e:
            print(f"Error en import_from_csv: {e}")
            return 0, [f"Error general: {str(e)}"]

    def import_students_from_excel(self, filepath):
        try:
            wb = openpyxl.load_workbook(filepath)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            
            if not rows:
                return 0, []
            
            count = 0
            errors = []
            
            headers = [str(h).lower().strip() if h else '' for h in rows[0]]
            
            col_idx = {
                'control': -1, 'name': -1, 'career': -1, 
                'grupo': -1, 'sex': -1, 'grado': -1, 'grupo_letra': -1
            }
            
            for i, h in enumerate(headers):
                if 'control' in h or 'numero' in h or 'matricula' in h:
                    col_idx['control'] = i
                elif 'nombre' in h or 'name' in h or 'alumno' in h:
                    col_idx['name'] = i
                elif 'carrera' in h or 'career' in h:
                    col_idx['career'] = i
                elif h in ('grupo_letra', 'grupoletra', 'letra', 'letra_grupo', 'letra grupo'):
                    col_idx['grupo_letra'] = i
                elif h in ('grado',):
                    col_idx['grado'] = i
                elif 'grupo' in h or 'group' in h or 'semestre' in h or 'grado' in h:
                    col_idx['grupo'] = i
                elif 'sex' in h or 'sexo' in h or 'genero' in h or 'género' in h:
                    col_idx['sex'] = i

            # Si el archivo ya trae una columna 'grado' explícita Y una
            # columna llamada exactamente 'grupo' (no un texto combinado
            # tipo 'semestre y grupo'), Y no hay ya una columna 'grupo_letra'
            # detectada por separado, esa columna 'grupo' es la LETRA del
            # grupo (como la exporta ahora export_students_to_excel), no un
            # texto legado 'grado°letra' que haya que volver a separar.
            if col_idx['grado'] != -1 and col_idx['grupo'] != -1 and col_idx['grupo_letra'] == -1:
                grupo_header = headers[col_idx['grupo']]
                if grupo_header.strip() == 'grupo':
                    col_idx['grupo_letra'] = col_idx['grupo']
                    col_idx['grupo'] = -1
            
            if col_idx['control'] == -1:
                col_idx['control'] = 0
                col_idx['name'] = 1
                col_idx['career'] = 2
                col_idx['grupo'] = 3
                col_idx['sex'] = 4
            
            _all_sex_vals = set()
            if col_idx['sex'] >= 0:
                for _r in rows[1:]:
                    if col_idx['sex'] < len(_r) and _r[col_idx['sex']]:
                        _all_sex_vals.add(str(_r[col_idx['sex']]).strip().upper())
            _uses_h_m_convention = 'H' in _all_sex_vals

            for row_num, row in enumerate(rows[1:], start=2):
                if not any(row):
                    continue
                
                control = str(row[col_idx['control']]).strip() if col_idx['control'] < len(row) and row[col_idx['control']] else None
                name = str(row[col_idx['name']]).strip() if col_idx['name'] < len(row) and row[col_idx['name']] else None
                career = str(row[col_idx['career']]).strip() if col_idx['career'] < len(row) and row[col_idx['career']] else None
                grupo = str(row[col_idx['grupo']]).strip() if col_idx['grupo'] >= 0 and col_idx['grupo'] < len(row) and row[col_idx['grupo']] else None
                grado_col = str(row[col_idx['grado']]).strip() if col_idx['grado'] >= 0 and col_idx['grado'] < len(row) and row[col_idx['grado']] else None
                grupo_letra_col = str(row[col_idx['grupo_letra']]).strip().upper() if col_idx['grupo_letra'] >= 0 and col_idx['grupo_letra'] < len(row) and row[col_idx['grupo_letra']] else None
                _sex_raw = str(row[col_idx['sex']]).strip().upper() if col_idx['sex'] < len(row) and row[col_idx['sex']] else ''
                if _uses_h_m_convention:
                    sex = 'M' if _sex_raw in ('H', 'HOMBRE', 'MASCULINO', 'MAS') else 'F'
                elif _sex_raw in ('F', 'FEMENINO', 'FEMENINA', 'MUJER', 'FEM'):
                    sex = 'F'
                else:
                    sex = 'M'
                
                if not control:
                    errors.append(f"Fila {row_num}: N° Control vacío")
                    continue
                if not name:
                    errors.append(f"Fila {row_num}: Nombre vacío")
                    continue
                
                try:
                    if grado_col or grupo_letra_col:
                        # El Excel trae grado y letra en columnas separadas:
                        # se pasan tal cual, sin intentar adivinarlas de un
                        # solo texto combinado (evita cruces como grado='A').
                        self.add_student(control, name, career, None, sex,
                                          grado=grado_col, grupo_letra=grupo_letra_col)
                    else:
                        self.add_student(control, name, career, grupo, sex)
                    count += 1
                except Exception as e:
                    errors.append(f"Fila {row_num}: Error - {str(e)}")
            
            self.conn.commit()
            return count, errors
            
        except Exception as e:
            return 0, [f"Error al abrir archivo: {str(e)}"]

    def parse_excel_inventory(self, filepath):
        """Lee y valida el archivo Excel de inventario SIN insertar nada en la
        base de datos todavía. Devuelve una lista de registros (dict), uno por
        fila con datos, cada uno con sus datos parseados y, si aplica, la
        lista de observaciones de formato bibliográfico encontradas (código
        Dewey, notación Cutter-Sanborn, año de impresión). Esto permite
        preguntarle al usuario qué hacer con las filas observadas antes de
        decidir si se insertan o no."""
        wb = openpyxl.load_workbook(filepath)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []

        records = []

        for idx, row in enumerate(rows[1:], start=2):
            if not any(row):
                continue

                                                                                    
            ejemplares = row[1] if len(row) > 1 else 1
            adquisicion = limpiar_adquisicion_importada(row[2]) if len(row) > 2 else None
            letra_y_numero = row[3] if len(row) > 3 else None
            dewey = row[4] if len(row) > 4 else None
            titulo = row[5] if len(row) > 5 else None
            autor = row[6] if len(row) > 6 else None
            isbn = row[7] if len(row) > 7 else None
            anio = row[8] if len(row) > 8 else None

                                                                
                                                                           
            def _upper(v):
                if v is None:
                    return v
                                                                                       
                                                                                        
                                                                                     
                if isinstance(v, float) and v.is_integer():
                    v = int(v)
                s = str(v).strip()
                return s.upper() if s != '' else v

            adquisicion = _upper(adquisicion)
            letra_y_numero = _upper(letra_y_numero)
            dewey = _upper(dewey)
            titulo = _upper(titulo)
            autor = _upper(autor)
            isbn = _upper(isbn)

            if not titulo:
                records.append({
                    'idx': idx, 'titulo': None, 'sin_titulo': True,
                    'issues': ["sin título, se omitió"], 'valid': False,
                })
                continue

            try:
                ejemplares = parse_ejemplares_importado(ejemplares, 1)
            except (ValueError, TypeError):
                ejemplares = 1

            author_letter = ''
            author_number = ''
            if letra_y_numero is not None:
                s = str(letra_y_numero).strip()
                if s:
                    parts = s.split()
                    if len(parts) >= 2:
                        author_letter = parts[0].strip()
                        author_number = ' '.join(parts[1:]).strip()
                    else:
                        match = re.search(r'\d', s)
                        if match:
                            idx2 = match.start()
                            author_letter = s[:idx2].strip()
                            author_number = s[idx2:].strip()
                        else:
                            author_letter = s
                            author_number = ''

                                                                          
                                                                       
                                                                          
                                                                              
                                                                        
                                                                          
            issues = []
            dewey_ok, dewey_msg = validate_dewey(dewey)
            if not dewey_ok:
                issues.append(dewey_msg)
            letra_ok, letra_msg = validate_letra_autor(author_letter)
            if not letra_ok:
                issues.append(letra_msg)
            numero_ok, numero_msg = validate_numero_autor(author_number)
            if not numero_ok:
                issues.append(numero_msg)
            anio_ok, anio_msg = validate_anio_impresion(anio)
            if not anio_ok:
                issues.append(anio_msg)

                                                                            
                                                                        
            adq_ok, adq_msg, _lista_adq_fila = validate_adquisicion_vs_ejemplares(adquisicion, ejemplares)
            if not adq_ok:
                issues.append(adq_msg)

            if anio_ok:
                try:
                    anio_final = int(float(anio)) if anio is not None and str(anio).strip() != '' else None
                except (ValueError, TypeError):
                    anio_final = None
            else:
                                                                            
                                                            
                anio_final = anio

            records.append({
                'idx': idx,
                'titulo': titulo,
                'sin_titulo': False,
                'ejemplares': ejemplares,
                'adquisicion': adquisicion,
                'author_letter': author_letter,
                'author_number': author_number,
                'dewey': dewey,
                'autor': autor,
                'isbn': isbn,
                'anio': anio_final,
                'issues': issues,
                'valid': len(issues) == 0,
            })

        return records

    def detect_duplicate_adquisiciones_in_records(self, records):
        """Detecta números de adquisición duplicados ANTES de cargar el
        Excel a la base de datos, considerando dos fuentes:
        1) Duplicados DENTRO del propio archivo (dos filas distintas
           comparten el mismo número de adquisición individual).
        2) Duplicados contra libros YA EXISTENTES en la base de datos.
        Devuelve un dict {numero: {'en_excel': [idx,...], 'en_bd': [libro,...]}}
        solo para los números que tienen 1 o más coincidencias (ya sea
        repetidos en el propio Excel o ya presentes en la BD), para que la
        UI muestre la CANTIDAD detectada y permita decidir/corregir antes de
        insertar."""
                                                                                       
        mapa_excel = {}
        for rec in records:
            if rec.get('sin_titulo'):
                continue
            for numero in parse_adquisiciones(rec.get('adquisicion')):
                mapa_excel.setdefault(numero, []).append(rec['idx'])

                                                                     
        self.c.execute("SELECT * FROM books WHERE adquisicion IS NOT NULL AND adquisicion != ''")
        libros_bd = self.c.fetchall()
        mapa_bd = {}
        for b in libros_bd:
            for numero in parse_adquisiciones(b[3]):
                mapa_bd.setdefault(numero, []).append(b)

        resultado = {}
        for numero, filas in mapa_excel.items():
            en_excel_dup = filas if len(filas) > 1 else []
            en_bd = mapa_bd.get(numero, [])
            if en_excel_dup or en_bd:
                resultado[numero] = {'en_excel': filas, 'en_bd': en_bd}
        return resultado

    def commit_parsed_inventory(self, records, include_invalid=False, include_sin_titulo=False):
        """Inserta en la base de datos los registros producidos por
        parse_excel_inventory. Para las filas sin título:
        - include_sin_titulo=True  -> se insertan igual, con título vacío.
        - include_sin_titulo=False -> se omiten (comportamiento anterior).
        Para las filas con observaciones de formato bibliográfico:
        - include_invalid=True  -> se incrustan tal cual, sin modificar.
        - include_invalid=False -> se omiten (comportamiento anterior)."""
        count = 0
        inserted_with_warnings = 0
        inserted_sin_titulo = 0
        omitted_invalid = 0
        omitted_sin_titulo = 0
        errores_insercion = []

        with self._lock:
            for rec in records:
                es_sin_titulo = rec.get('sin_titulo')
                if es_sin_titulo:
                    if not include_sin_titulo:
                        omitted_sin_titulo += 1
                        continue
                    rec = dict(rec)
                    rec.setdefault('ejemplares', 1)
                    rec.setdefault('adquisicion', None)
                    rec.setdefault('author_letter', None)
                    rec.setdefault('author_number', None)
                    rec.setdefault('dewey', None)
                    rec['titulo'] = rec.get('titulo') or ''
                    rec.setdefault('autor', None)
                    rec.setdefault('isbn', None)
                    rec.setdefault('anio', None)
                elif not rec['valid'] and not include_invalid:
                    omitted_invalid += 1
                    continue
                try:
                    self.c.execute('''INSERT INTO books 
                        (ejemplares, adquisicion, author_letter, author_number,
                         dewey_code, titulo, autor, isbn, anio)
                        VALUES (?,?,?,?,?,?,?,?,?)''',
                        (rec['ejemplares'], rec['adquisicion'], rec['author_letter'], rec['author_number'],
                         rec['dewey'], rec['titulo'], rec['autor'], rec['isbn'], rec['anio']))
                    count += 1
                    if es_sin_titulo:
                        inserted_sin_titulo += 1
                    elif not rec['valid']:
                        inserted_with_warnings += 1
                except Exception as e:
                    errores_insercion.append(f"Fila {rec['idx']} ({rec.get('titulo') or '(sin título)'}): error al insertar - {e}")

            self.conn.commit()
            self.renumber_books()
        return {
            'count': count,
            'inserted_with_warnings': inserted_with_warnings,
            'inserted_sin_titulo': inserted_sin_titulo,
            'omitted_invalid': omitted_invalid,
            'omitted_sin_titulo': omitted_sin_titulo,
            'errores_insercion': errores_insercion,
        }

    # ------------------------------------------------------------------
    # Importación de PRÉSTAMOS ACTIVOS desde Excel
    # ------------------------------------------------------------------
    @staticmethod
    def _norm_txt(v):
        import unicodedata as _u
        t = _u.normalize('NFKD', str(v or '')).encode('ascii', 'ignore').decode('ascii').lower()
        return re.sub(r'[^a-z0-9]+', ' ', t).strip()

    _LOAN_HEADERS = {
        'titulo': 'titulo', 'titulo del libro': 'titulo', 'libro': 'libro',
        'libro id': 'book_id', 'id libro': 'book_id',
        'adquisicion prestada': 'adq', 'adquisicion prestada ejemplar especifico': 'adq',
        'adquisicion prestada ejemplar': 'adq', 'adquisicion': 'adq',
        'tipo usuario': 'user_type', 'tipo de usuario': 'user_type',
        'id usuario': 'user_id',
        'nombre': 'user_name', 'nombre usuario': 'user_name', 'usuario': 'user_name',
        'detalle': 'user_detail', 'detalle usuario carrera puesto': 'user_detail',
        'detalle usuario': 'user_detail',
        'sexo': 'user_sex', 'sexo usuario': 'user_sex',
        'fecha prestamo': 'loan_date', 'fecha de prestamo': 'loan_date',
        'fecha limite': 'due_date',
        'tipo prestamo': 'loan_type', 'tipo de prestamo': 'loan_type', 'tipo': 'loan_type',
        'codigo de barras': 'barcode', 'folio codigo de barras': 'barcode',
        'estado': 'status', 'estado prestamo': 'status',
        'registrado por': 'registered_by',
    }

    @staticmethod
    def _normalize_loan_user_type(raw, detail=None):
        """Devuelve 'student' o 'staff' (los valores que usa el resto de la
        app en loans.user_type) a partir de lo que traiga el Excel: 'student',
        'staff', 'Alumno', 'Personal', 'Personal del Plantel'... Si el Excel
        no trae el tipo, se deduce del detalle ('Puesto: ...' = personal)."""
        t = Database._norm_txt(raw)
        if t in ('student', 'alumno', 'alumna', 'estudiante'):
            return 'student'
        if t.startswith('staff') or t.startswith('personal') or t in ('docente', 'administrativo'):
            return 'staff'
        if Database._norm_txt(detail).startswith('puesto'):
            return 'staff'
        return 'student'

    @staticmethod
    def _clean_imported_id(v):
        """Excel convierte los números de control/ID a número y al leerlos
        quedan como '20230012345.0'; aquí se limpian a '20230012345'."""
        if v is None:
            return ''
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        s_ = str(v).strip()
        if re.fullmatch(r'\d+\.0+', s_):
            s_ = s_.split('.')[0]
        return s_

    def parse_loans_excel(self, filepath):
        """Lee un Excel de préstamos (cualquiera de los formatos que exporta
        la app: pantalla de préstamos activos, hoja completa, reporte de la
        nube o historial) SIN modificar la base. Devuelve (records, skipped):
        records = préstamos listos para insertar; skipped = [(fila, motivo)]."""
        wb = openpyxl.load_workbook(filepath, data_only=True)
        best = None
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue
            headers = [self._norm_txt(h) for h in rows[0]]
            cmap = {}
            for i, h in enumerate(headers):
                f = self._LOAN_HEADERS.get(h)
                if f and f not in cmap:
                    cmap[f] = i
            ncols = max((len(r) for r in rows), default=0)
            # Reporte antiguo de la nube: 16 datos con 15 encabezados; el
            # encabezado "Título" quedaba sobre la adquisición.
            hlen = max((i + 1 for i, h in enumerate(headers) if h), default=0)
            if ncols > hlen and cmap.get('titulo') == hlen - 1 and 'adq' not in cmap:
                cmap['adq'] = cmap['titulo']
                cmap['titulo'] = hlen
            if 'libro' in cmap and 'titulo' not in cmap:
                cmap['titulo'] = cmap['libro']
            score = len(cmap) + (3 if 'barcode' in cmap else 0)
            if 'user_name' in cmap and ('titulo' in cmap or 'book_id' in cmap):
                if best is None or score > best[0]:
                    best = (score, rows, cmap, ws.title)
        if best is None:
            raise ValueError("No encontré columnas de préstamos (se necesitan al menos: libro/título y nombre de usuario).")
        _s, rows, cmap, _t = best

        with self._lock:
            self.c.execute("SELECT id, titulo, adquisicion, ejemplares FROM books")
            libros = self.c.fetchall()
            self.c.execute("SELECT barcode FROM loans WHERE barcode IS NOT NULL")
            barcodes = {r[0] for r in self.c.fetchall()}
            self.c.execute("SELECT book_id, user_name, loan_date, book_adquisicion FROM loans WHERE status='loaned'")
            _act = self.c.fetchall()
            self.c.execute("SELECT control_number, name, career, grupo FROM students")
            _alumnos_bd = {str(r[0]): r for r in self.c.fetchall()}
            self.c.execute("SELECT id, name, position FROM staff")
            _personal_bd = self.c.fetchall()
        _personal_por_id = {str(r[0]): r for r in _personal_bd}
        _personal_por_nombre = {}
        for r in _personal_bd:
            _personal_por_nombre.setdefault(self._norm_txt(r[1]), []).append(r)
        activos = {(r[0], self._norm_txt(r[1]), str(r[2])[:10]) for r in _act}
        ocupadas = {}      # book_id -> adquisiciones ya prestadas
        for r in _act:
            for n_ in parse_adquisiciones(r[3]):
                ocupadas.setdefault(r[0], set()).add(n_)
        por_titulo = {}
        por_id = {}
        for bid, tit, adq, ej in libros:
            por_titulo.setdefault(self._norm_txt(tit), []).append((bid, adq))
            por_id[bid] = self._norm_txt(tit)

        def g(row, f):
            i = cmap.get(f)
            if i is None or i >= len(row):
                return None
            v = row[i]
            return None if v is None or str(v).strip() == '' else v

        def fecha(v):
            if v is None:
                return None
            if hasattr(v, 'strftime'):
                return v.strftime('%Y-%m-%d')
            d = self._parse_date_lenient(v)
            return d.strftime('%Y-%m-%d') if d else None

        records, skipped = [], []
        vistos = set()
        for n, row in enumerate(rows[1:], start=2):
            if not any(c not in (None, '') for c in row):
                continue
            estado = self._norm_txt(g(row, 'status') or 'loaned')
            if estado in ('returned', 'devuelto', 'devuelta'):
                skipped.append((n, "préstamo ya devuelto")); continue
            nombre = g(row, 'user_name')
            if not nombre:
                skipped.append((n, "sin nombre de usuario")); continue
            tit = self._norm_txt(g(row, 'titulo'))
            adq = g(row, 'adq')
            adq_list = parse_adquisiciones(adq) if adq else []
            cands = por_titulo.get(tit, [])
            if not cands:
                try:
                    hint = int(float(g(row, 'book_id')))
                    if hint in por_id and (not tit or por_id[hint] == tit):
                        cands = [(hint, [x for x in libros if x[0] == hint][0][2])]
                except (TypeError, ValueError):
                    pass
            if not cands:
                skipped.append((n, f"libro no encontrado en la base: \"{g(row, 'titulo') or '?'}\"")); continue
            elegido = cands[0]
            if adq_list:
                for c in cands:
                    if adq_list[0] in parse_adquisiciones(c[1]):
                        elegido = c; break
            advertencias = []
            ficha = parse_adquisiciones(elegido[1])
            adq_final = adq_list[0] if adq_list else None
            if adq_final and adq_final not in ficha:
                advertencias.append(f"la adquisición {adq_final} no está en la ficha del libro")
                adq_final = None
            elif adq_final and adq_final in ocupadas.get(elegido[0], set()):
                advertencias.append(f"la adquisición {adq_final} ya figura como prestada en otro préstamo")
                adq_final = None
            if adq_final is None and ficha:
                libres = [n_ for n_ in ficha if n_ not in ocupadas.get(elegido[0], set())]
                if libres:
                    adq_final = libres[0]
                    advertencias.append(f"se asignó la adquisición {adq_final} para que aparezca como PRESTADA")
            if adq_final:
                ocupadas.setdefault(elegido[0], set()).add(adq_final)
            loan_date = fecha(g(row, 'loan_date'))
            due_date = fecha(g(row, 'due_date'))
            loan_type = str(g(row, 'loan_type') or 'domicilio').strip().lower()
            if not loan_date and not due_date:
                skipped.append((n, "sin fecha de préstamo ni fecha límite")); continue
            if not loan_date:
                loan_date = due_date
            if not due_date:
                due_date = (datetime.strptime(loan_date, '%Y-%m-%d') +
                            timedelta(days=self.get_loan_days(loan_type))).strftime('%Y-%m-%d')
            barcode = str(g(row, 'barcode') or '').strip()
            if barcode and barcode in barcodes:
                skipped.append((n, f"ya existe el préstamo {barcode}")); continue
            clave = (elegido[0], self._norm_txt(nombre), loan_date)
            if clave in activos or clave in vistos:
                skipped.append((n, "préstamo repetido (mismo libro, usuario y fecha)")); continue
            vistos.add(clave)
            # --- Usuario: tipo normalizado y ID re-vinculado a ESTA base ---
            user_detail = str(g(row, 'user_detail') or '')
            u_type = self._normalize_loan_user_type(g(row, 'user_type'), user_detail)
            u_id = self._clean_imported_id(g(row, 'user_id'))
            nombre_norm = self._norm_txt(nombre)
            if u_type == 'staff':
                # El ID del personal es autonumérico: en otra base puede ser
                # de OTRA persona. Se busca por nombre; si no se puede
                # asegurar, se deja vacío y el préstamo conserva el nombre.
                por_nombre = _personal_por_nombre.get(nombre_norm, [])
                if len(por_nombre) == 1:
                    if str(por_nombre[0][0]) != u_id:
                        advertencias.append(f"ID de personal ajustado de '{u_id or '—'}' a '{por_nombre[0][0]}' según el nombre")
                    u_id = str(por_nombre[0][0])
                    if not user_detail and por_nombre[0][2]:
                        user_detail = f"Puesto: {por_nombre[0][2]}"
                elif len(por_nombre) > 1:
                    if u_id not in [str(r[0]) for r in por_nombre]:
                        advertencias.append("hay varias personas con ese nombre en Personal; se guardó sin ID")
                        u_id = ''
                elif u_id and u_id in _personal_por_id:
                    advertencias.append(f"el ID {u_id} pertenece a otra persona en esta base ({_personal_por_id[u_id][1]}); se guardó sin ID")
                    u_id = ''
            else:
                al = _alumnos_bd.get(u_id)
                if al:
                    if self._norm_txt(al[1]) != nombre_norm:
                        advertencias.append(f"el N° de control {u_id} figura en esta base como '{al[1]}'")
                    if not user_detail:
                        partes_ = []
                        if al[2]:
                            partes_.append(f"Carrera: {al[2]}")
                        if al[3]:
                            partes_.append(f"Semestre y Grupo: {al[3]}")
                        user_detail = " | ".join(partes_)
            records.append({
                'fila': n, 'book_id': elegido[0],
                'titulo': str(g(row, 'titulo') or ''), 'adquisicion': adq_final,
                'user_type': u_type,
                'user_id': u_id, 'user_name': str(nombre).strip(),
                'user_detail': user_detail, 'user_sex': str(g(row, 'user_sex') or ''),
                'loan_date': loan_date, 'due_date': due_date, 'loan_type': loan_type,
                'barcode': barcode, 'registered_by': str(g(row, 'registered_by') or ''),
                'advertencias': advertencias,
            })
        return records, skipped

    def commit_loans_import(self, records, registered_by=None):
        """Inserta los préstamos de parse_loans_excel como ACTIVOS y resta un
        ejemplar disponible por cada uno (igual que un préstamo normal)."""
        insertados, sin_stock = 0, 0
        stamp = datetime.now().strftime('%Y%m%d%H%M%S')
        try:
            with self._lock:
                for i, r in enumerate(records, start=1):
                    barcode = r['barcode'] or f"LIMP{stamp}{i:04d}"
                    self.c.execute(
                        '''INSERT INTO loans
                           (book_id, user_type, user_id, user_name, user_detail, user_sex,
                            loan_date, due_date, loan_type, barcode, status, registered_by, book_adquisicion)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                        (r['book_id'], r['user_type'], r['user_id'], r['user_name'], r['user_detail'],
                         r['user_sex'], r['loan_date'], r['due_date'], r['loan_type'], barcode,
                         'loaned', r['registered_by'] or registered_by, r['adquisicion']))
                    self.c.execute("SELECT ejemplares FROM books WHERE id=?", (r['book_id'],))
                    ej = (self.c.fetchone() or [0])[0] or 0
                    if ej <= 0:
                        sin_stock += 1
                    else:
                        self.c.execute("UPDATE books SET ejemplares = ejemplares - 1 WHERE id=?", (r['book_id'],))
                    insertados += 1
                self.conn.commit()
        except Exception:
            try:
                self.conn.rollback()
            except Exception:
                pass
            raise
        return {'insertados': insertados, 'sin_stock': sin_stock}

    def export_to_excel_inventory(self, filepath):
        books = self.get_all_books()

        wb = openpyxl.Workbook()
        try:
            ws = wb.active
            ws.title = "Inventario"

                                                                       
            COLOR_ROYAL      = "1746A2"
            COLOR_ROYAL_SOFT = "EAF0FF"
            COLOR_GRIS_BORDE = "D9C6C9"

            header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
            header_fill = PatternFill(start_color=COLOR_ROYAL, end_color=COLOR_ROYAL, fill_type="solid")
            header_align = Alignment(horizontal="justify", vertical="center", wrap_text=True)

            row_fill_alt = PatternFill(start_color=COLOR_ROYAL_SOFT, end_color=COLOR_ROYAL_SOFT, fill_type="solid")
            thin_side = Side(style="thin", color=COLOR_GRIS_BORDE)
            cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
            cell_align = Alignment(horizontal="justify", vertical="center", wrap_text=False)

            headers = [
                "N° LIBRO",
                "EJEMPLARES (DISP./TOTAL)",
                "ADQUISICIÓN",
                "LETRA Y NUMERO",
                "CODIGO DEWEY",
                "TITULO DEL LIBRO",
                "AUTOR",
                "ISBN",
                "AÑO",
                "EDITORIAL",
                "TAMAÑO",
                "PAGINAS",
                "ESTADO",
                "ADQUISICIÓN PRESTADA (INFORMATIVO)"
            ]
            ws.append(headers)
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_align
                cell.border = cell_border
            ws.row_dimensions[1].height = 26

                                                                        
            for book in books:
                letra_y_numero = ""
                if book[4] or book[5]:
                    letra_y_numero = f"{book[4] or ''} {book[5] or ''}".strip()
                else:
                    letra_y_numero = ""

                                                                             
                                                                        
                                                                          
                dewey_val = book[6]
                dewey_str = "" if dewey_val is None else str(dewey_val)

                isbn_val = book[9]
                isbn_str = "" if isbn_val is None else str(isbn_val)

                editorial = book[11] if len(book) > 11 else ""
                tamano    = book[12] if len(book) > 12 else ""
                paginas   = book[13] if len(book) > 13 else ""

                def _safe_text(val):
                    """Evita que Excel interprete texto (p.ej. títulos que
                    empiezan con =, +, -, @) como una fórmula, lo que
                    mostraría datos incorrectos o errores al abrir el archivo."""
                    s = "" if val is None else str(val)
                    if s and s[0] in ("=", "+", "-", "@"):
                        return "'" + s
                    return s

                titulo_safe = _safe_text(book[7])
                autor_safe = _safe_text(book[8])
                editorial_safe = _safe_text(editorial)

                try:
                    _total_copias, prestados_count, _disp = self.get_available_copies(book[0])
                except Exception:
                    prestados_count = 0
                disponibles_val = int(book[2] or 0)
                total_copias = disponibles_val + prestados_count
                ejemplares_txt = f"{disponibles_val} / {total_copias}" if prestados_count else str(disponibles_val)
                estado_txt = "NO DISPONIBLE" if disponibles_val <= 0 else "Disponible"

                adquisicion_marcada = book[3]
                if prestados_count and adquisicion_marcada:
                    try:
                        prestados_nums = set(self.get_loaned_adquisiciones_for_book(book[0]))
                    except Exception:
                        prestados_nums = set()
                    if prestados_nums:
                        partes = [p.strip() for p in str(adquisicion_marcada).split(',') if p.strip()]
                        adquisicion_marcada = ', '.join(
                            f"[{p} PRESTADO]" if p in prestados_nums else p for p in partes
                        )

                                                                                            
                                                                                          
                                                                                            
                row = [
                    book[1], ejemplares_txt, book[3], letra_y_numero,
                    dewey_str, titulo_safe, autor_safe, isbn_str, book[10],
                    editorial_safe, tamano or "", paginas or "", estado_txt,
                    adquisicion_marcada if prestados_count else ""
                ]
                ws.append(row)

                r = ws.max_row
                is_alt = (r % 2 == 0)
                for col_idx in range(1, len(headers) + 1):
                    cell = ws.cell(row=r, column=col_idx)
                    cell.border = cell_border
                    cell.alignment = cell_align
                    if is_alt:
                        cell.fill = row_fill_alt
                if disponibles_val <= 0:
                    for col_idx in range(1, len(headers) + 1):
                        ws.cell(row=r, column=col_idx).fill = PatternFill(
                            "solid", fgColor="FFE0E0")
                for col_letter in ("E", "F", "I"):    
                    ws[f"{col_letter}{r}"].number_format = '@'

                                                                
                                                                       
            col_widths = [10, 16, 13, 14, 12, 38, 22, 15, 8, 18, 10, 9, 14, 26]
            for col_idx, width in enumerate(col_widths, start=1):
                ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = width

                                                       
            ws.freeze_panes = "A2"
                                                                          
            ws.auto_filter.ref = f"A1:{ws.cell(row=1, column=len(headers)).column_letter}{ws.max_row}"

                                                                       
                                                                            
                                                                          
            try:
                prestamos_rows = self.get_active_loans_full()
            except Exception:
                prestamos_rows = []

            if prestamos_rows:
                ws2 = wb.create_sheet("En Préstamo")
                headers2 = [
                    "ID LIBRO", "N° LIBRO", "EJEMPLARES DISPONIBLES",
                    "ADQUISICIÓN (TODAS)", "LETRA AUTOR", "NÚMERO AUTOR",
                    "CÓDIGO DEWEY", "TÍTULO", "AUTOR", "ISBN", "AÑO",
                    "EDITORIAL", "TAMAÑO", "PÁGINAS",
                    "ID PRÉSTAMO", "ID LIBRO (PRÉSTAMO)", "TIPO DE USUARIO",
                    "ID USUARIO", "NOMBRE USUARIO", "DETALLE USUARIO",
                    "SEXO USUARIO", "FECHA DE PRÉSTAMO", "FECHA LÍMITE",
                    "FECHA DE DEVOLUCIÓN", "ESTADO PRÉSTAMO", "TIPO DE PRÉSTAMO",
                    "FOLIO/CÓDIGO DE BARRAS", "REGISTRADO POR",
                    "ADQUISICIÓN PRESTADA (EJEMPLAR)"
                ]
                ws2.append(headers2)
                for col_idx in range(1, len(headers2) + 1):
                    cell = ws2.cell(row=1, column=col_idx)
                    cell.font = header_font
                    cell.fill = header_fill
                    cell.alignment = header_align
                    cell.border = cell_border
                ws2.row_dimensions[1].height = 26

                for row in prestamos_rows:
                    ws2.append([("" if v is None else v) for v in row])
                    r2 = ws2.max_row
                    is_alt2 = (r2 % 2 == 0)
                    for col_idx in range(1, len(headers2) + 1):
                        cell = ws2.cell(row=r2, column=col_idx)
                        cell.border = cell_border
                        cell.alignment = cell_align
                        if is_alt2:
                            cell.fill = row_fill_alt

                for col in ws2.columns:
                    max_len = max((len(str(c.value or '')) for c in col), default=0)
                    ws2.column_dimensions[col[0].column_letter].width = min(max_len + 3, 50)
                ws2.freeze_panes = "A2"
                ws2.auto_filter.ref = f"A1:{ws2.cell(row=1, column=len(headers2)).column_letter}{ws2.max_row}"

            wb.save(filepath)
        finally:
            wb.close()

    def reset_database(self, tables=None):
        """Borra los datos de las tablas indicadas (o todas por defecto).
        `tables` puede incluir: 'loans', 'books', 'students', 'staff'."""
        if tables is None:
            tables = ['loans', 'books', 'students', 'staff']
        try:
            self.c.execute("PRAGMA foreign_keys = OFF")
            for table in tables:
                if table not in ('loans', 'books', 'students', 'staff'):
                    continue
                self.c.execute(f"DELETE FROM {table}")
                self.c.execute(f"DELETE FROM sqlite_sequence WHERE name='{table}'")
            self.conn.commit()
            self.c.execute("PRAGMA foreign_keys = ON")
            return True
        except Exception as e:
            print(f"Error al reiniciar BD: {e}")
            return False

    def backup(self, backups_path=BACKUPS_PATH):
        try:
            today_str = datetime.now().strftime("%Y-%m-%d")
            dest = os.path.join(backups_path, f"library_{today_str}.db")
            if not os.path.exists(dest):
                self.conn.commit()
                                                                         
                                                                           
                                                      
                self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                shutil.copy2(self.db_name, dest)
                backups = sorted([
                    f for f in os.listdir(backups_path)
                    if f.startswith("library_") and f.endswith(".db")
                ])
                for old in backups[:-30]:
                    try:
                        os.remove(os.path.join(backups_path, old))
                    except Exception:
                        pass
                audit("RESPALDO_BD_CREADO", "system", f"Respaldo automático de la base de datos generado exitosamente al iniciar sesión. Archivo guardado en: {dest}. Los respaldos se conservan por 30 días y los más antiguos se eliminan automáticamente.")
                return True
            return False
        except Exception as e:
            print(f"Error al hacer backup: {e}")
            return False

    def close(self):
        self.conn.close()


                                                      
                                        
                                                                             
                                                                                 
                                                                                 
                                                                                  
                                                                        
                                                                     
                                                                          
                                
                                                                              
                                                                               
                                 
DEWEY_RE = re.compile(r'^\d{3}(\.\d+)?$')

def validate_dewey(dewey_str: str) -> tuple:
    if not dewey_str:
        return True, ""
    s = dewey_str.strip()
    if not DEWEY_RE.match(s):
        return False, ("Código Dewey inválido: debe tener 3 dígitos (000-999), "
                        "opcionalmente seguidos de un punto y más dígitos (ej. 512 o 512.9)")
    return True, "Código Dewey válido"


                                                                            
                                                                           
                                                                            
                                                                             
                                                                           
           
LETRA_AUTOR_RE = re.compile(r'^[A-ZÑ]{1,4}$')
NUMERO_AUTOR_RE = re.compile(r'^\d{1,4}$')

def validate_letra_autor(letra_str: str) -> tuple:
    if not letra_str:
        return True, ""
    s = letra_str.strip().upper()
    if not LETRA_AUTOR_RE.match(s):
        return False, ("Letra Autor inválida: debe contener solo letras (de 1 a 4), "
                        "correspondientes al inicio del apellido del autor (notación Cutter)")
    return True, "Letra Autor válida"

def validate_numero_autor(numero_str: str) -> tuple:
    if not numero_str:
        return True, ""
    s = numero_str.strip()
    if not NUMERO_AUTOR_RE.match(s):
        return False, ("Número Autor inválido: debe contener solo dígitos (de 1 a 4), "
                        "tomados de la tabla Cutter-Sanborn")
    return True, "Número Autor válido"


                                                                  
                                                                           
                                                              
IMPRENTA_ANIO_MINIMO = 1450

def validate_anio_impresion(anio_val) -> tuple:
    if anio_val is None or str(anio_val).strip() == '':
        return True, ""
    try:
        anio_int = int(float(anio_val))
    except (ValueError, TypeError):
        return False, "Año de impresión inválido: debe ser un número"
    anio_actual = datetime.now().year
    if anio_int < IMPRENTA_ANIO_MINIMO or anio_int > anio_actual:
        return False, (f"Año de impresión inválido: debe estar entre {IMPRENTA_ANIO_MINIMO} "
                        f"(inicio de la imprenta de tipos móviles) y {anio_actual} (año actual)")
    return True, "Año de impresión válido"


                                                                            
                                                                     
                                                                           
                                                                          
                                                                            
                                                                
def parse_adquisiciones(adquisicion_str) -> list:
    """Convierte 'A, B,,C' -> ['A','B','C'] (normalizado en mayúsculas, sin
    espacios ni entradas vacías, sin duplicados internos). Devuelve lista
    vacía si no hay nada."""
    if not adquisicion_str:
        return []
    partes = str(adquisicion_str).split(',')
    vistos = []
    for p in partes:
        v = p.strip().upper()
        if v and v not in vistos:
            vistos.append(v)
    return vistos


def format_adquisiciones(lista: list) -> str:
    """Reconstruye el string canónico 'A, B, C' a partir de una lista."""
    return ", ".join(lista)


def parse_ejemplares_importado(valor, default=1) -> int:
    """Lee la cantidad de ejemplares de una celda de Excel. Acepta números
    normales ('3', 3, 3.0) y el formato que genera la exportación cuando hay
    prestados: 'disponibles / total' (ej. '2 / 3'), en cuyo caso devuelve el
    TOTAL (3), porque al importar no se crean préstamos y todos los
    ejemplares quedan disponibles."""
    if valor is None or valor == '':
        return default
    try:
        return int(float(valor))
    except (ValueError, TypeError):
        pass
    import re as _re
    partes = _re.findall(r'\d+', str(valor))
    if len(partes) >= 2 and '/' in str(valor):
        return max(int(partes[0]), int(partes[1]))
    if len(partes) == 1:
        return int(partes[0])
    return default


def limpiar_adquisicion_importada(valor):
    """Quita marcas como '[102 PRESTADO]' que pone la exportación, dejando
    solo los números de adquisición ('101, 102, 103')."""
    if valor is None:
        return valor
    import re as _re
    txt = str(valor)
    if 'PRESTADO' not in txt.upper() and '[' not in txt:
        return valor
    txt = _re.sub(r'\s*PRESTAD[OA]S?\b', '', txt, flags=_re.IGNORECASE)
    txt = txt.replace('[', '').replace(']', '')
    return txt.strip()


def validate_adquisicion_vs_ejemplares(adquisicion_str, ejemplares) -> tuple:
    """Verifica que la cantidad de números de adquisición coincida con el
    número de ejemplares declarado (ej. 2 ejemplares -> 2 adquisiciones:
    1234, 1235). Si el campo de adquisición está vacío, no se exige nada
    (es opcional). Devuelve (ok: bool, mensaje: str, lista_adquisiciones)."""
    lista = parse_adquisiciones(adquisicion_str)
    if not lista:
        return True, "", lista
    try:
        ejemplares_int = int(ejemplares)
    except (ValueError, TypeError):
        ejemplares_int = 1
    if len(lista) != ejemplares_int:
        return False, (
            f"El número de ejemplares ({ejemplares_int}) no coincide con la cantidad de "
            f"números de adquisición capturados ({len(lista)}: {format_adquisiciones(lista)}).\n"
            f"Si son {ejemplares_int} ejemplar(es), captura {ejemplares_int} número(s) de "
            "adquisición separados por coma (ej. \"1234, 1235\")."
        ), lista
    return True, "", lista


def format_inventory_limit_warning(total_actual, total_tras, limite, candidatos) -> str:
    """Arma el texto de advertencia (NO bloqueante) cuando una alta/edición/
    importación haría que el acervo supere el límite fijo configurado.
    'candidatos' es una lista de filas de la tabla books (más antiguos por
    año), usada para sugerir cuál podría sustituirse."""
    lineas = [
        f"El inventario está configurado con un límite FIJO de {limite} ejemplares.",
        f"Total actual: {total_actual} · Total tras esta operación: {total_tras} "
        f"({total_tras - limite} por encima del límite).",
        "",
    ]
    if candidatos:
        lineas.append("Libro(s) más antiguos (candidatos a sustitución, por año de impresión):")
        for b in candidatos:
            titulo = b[7] if len(b) > 7 else "?"
            anio = b[10] if len(b) > 10 else "?"
            adquisicion = b[3] if len(b) > 3 else ""
            lineas.append(f"  • {titulo} ({anio}) — Adquisición: {adquisicion or 's/n'}")
        lineas.append("")
        lineas.append("Puedes dar de baja alguno de estos libros para mantener el límite, "
                       "o continuar de todas formas.")
    else:
        lineas.append("No se encontraron libros con año de impresión capturado para sugerir "
                       "una sustitución automática.")
    return "\n".join(lineas)


                                                                        
class DonationHistoryWindow:
    """Ventana de historial de recibos de donación/subsidio en PDF. Permite
    consultarlo en cualquier momento dentro de la app, buscar por donante,
    grado y grupo, carrera o generación, y abrir el PDF correspondiente
    (localmente, o descargándolo de Google Drive si ya no está local)."""

    def __init__(self, parent, db, gdrive_manager=None, donations_pdf_dir=None):
        self.db = db
        self.gdrive_manager = gdrive_manager
        self.donations_pdf_dir = donations_pdf_dir or os.path.join(BACKUPS_PATH, "donaciones_pdf")

        self.win = tk.Toplevel(parent)
        self.win.title("📄 Historial de Donaciones / Subsidios")
        self.win.geometry("1400x520")
        self.win.resizable(True, True)

        hdr = tk.Frame(self.win, bg='#1746A2', height=42)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="📄 Historial de recibos de Donación / Subsidio",
                 font=('Arial', 11, 'bold'), bg='#1746A2', fg='white').pack(expand=True)

        search_frame = tk.Frame(self.win, bg='#f5f5f5', pady=6)
        search_frame.pack(fill='x', padx=10)
        tk.Label(search_frame, text="🔍 Buscar (donante, grado/grupo, carrera, generación):",
                 font=('Arial', 9, 'bold'), bg='#f5f5f5').pack(side='left', padx=(0, 6))
        self.search_var = tk.StringVar()
        search_entry = tk.Entry(search_frame, textvariable=self.search_var,
                                 font=('Arial', 10), relief='solid', bd=1, width=40)
        search_entry.pack(side='left', ipady=3)
        search_entry.focus_set()
        self.search_var.trace_add('write', lambda *_: self._refresh())

        cols = ('Fecha', 'Archivo', 'Tipo', 'Donante(s)', 'Grado y Grupo',
                'Carrera', 'Generación', 'Libros', 'Nube')
        self.tree = ttk.Treeview(self.win, columns=cols, show='headings', height=18)
        widths = (135, 190, 130, 180, 100, 130, 90, 60, 50)
        for col, w in zip(cols, widths):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=w, anchor='center' if col in ('Libros', 'Nube', 'Fecha') else 'w')

        vsb = tk.Scrollbar(self.win, orient='vertical', command=self.tree.yview, width=14, bd=0,
                            highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y', padx=(0, 4))
        self.tree.pack(fill='both', expand=True, padx=10, pady=4)
        self.tree.bind('<Double-1>', lambda e: self._abrir_seleccionado())

        btn_f = tk.Frame(self.win, bg='#f0f0f0', pady=6)
        btn_f.pack(fill='x')
        tk.Button(btn_f, text="📂 Abrir PDF seleccionado", bg='#1746A2', fg='white',
                  font=('Arial', 10, 'bold'), bd=0, padx=14, pady=5,
                  activebackground='#2563C2', cursor='hand2',
                  command=self._abrir_seleccionado).pack(side='left', padx=12)
        tk.Button(btn_f, text="🔄 Actualizar", bg='#7f8c8d', fg='white',
                  font=('Arial', 10, 'bold'), bd=0, padx=14, pady=5,
                  activebackground='#95a5a6', cursor='hand2',
                  command=self._refresh).pack(side='left')
        tk.Button(btn_f, text="✖ Cerrar", bg='#7f8c8d', fg='white',
                  font=('Arial', 10, 'bold'), bd=0, padx=14, pady=5,
                  activebackground='#95a5a6', cursor='hand2',
                  command=self.win.destroy).pack(side='right', padx=12)

        self._all_rows = []
        self._refresh()

    def _refresh(self):
        try:
            self._all_rows = self.db.get_donation_receipts()
        except Exception:
            self._all_rows = []

        kw = self.search_var.get().lower().strip()
        for row in self.tree.get_children():
            self.tree.delete(row)

        for r in self._all_rows:
            (rid, filename, filepath, tipo, donantes, grado_grupo, carrera,
             generacion, num_libros, fecha, registrado_por, subido_nube) = r
            if kw and not any(kw in str(v).lower() for v in
                               [filename, donantes, grado_grupo, carrera, generacion, tipo]):
                continue
            nube = "☁️ Sí" if subido_nube else "— No"
            self.tree.insert('', 'end', iid=str(rid),
                              values=(fecha, filename, tipo or '', donantes or '',
                                      grado_grupo or '', carrera or '', generacion or '',
                                      num_libros, nube))

    def _find_row(self, rid):
        for r in self._all_rows:
            if str(r[0]) == str(rid):
                return r
        return None

    def _abrir_seleccionado(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Sin selección", "Selecciona un recibo de la tabla.", parent=self.win)
            return
        row = self._find_row(sel[0])
        if not row:
            return
        filename, filepath = row[1], row[2]

        candidates = [p for p in [filepath,
                                   os.path.join(self.donations_pdf_dir, filename)] if p]
        local_path = next((p for p in candidates if os.path.exists(p)), None)

        if not local_path and self.gdrive_manager and self.gdrive_manager.is_connected():
            try:
                local_path = self._download_from_gdrive(filename)
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo descargar el PDF desde Google Drive:\n{e}",
                                      parent=self.win)
                return

        if not local_path:
            messagebox.showerror(
                "No encontrado",
                "El archivo no se encuentra localmente y no fue posible localizarlo en "
                "Google Drive. Verifica la conexión a la nube.", parent=self.win)
            return

        try:
            if platform.system() == 'Windows':
                os.startfile(local_path)
            elif platform.system() == 'Darwin':
                subprocess.call(['open', local_path])
            else:
                subprocess.call(['xdg-open', local_path])
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir el archivo:\n{e}", parent=self.win)

    def _download_from_gdrive(self, filename):
        """Busca el PDF por nombre dentro de la carpeta de Drive asignada a
        la categoría 'donacion_subsidio' y lo descarga a una carpeta
        temporal para poder abrirlo."""
        service = self.gdrive_manager.service
        cfg = {}
        try:
            cfg = self.gdrive_manager.load_config() if hasattr(self.gdrive_manager, 'load_config') else {}
        except Exception:
            cfg = {}
        query = f"name = '{filename}' and trashed = false"
        results = service.files().list(q=query, fields="files(id, name)").execute()
        files = results.get('files', [])
        if not files:
            return None
        file_id = files[0]['id']
        import io
        from googleapiclient.http import MediaIoBaseDownload
        os.makedirs(os.path.join(BACKUPS_PATH, "donaciones_pdf"), exist_ok=True)
        dest_path = os.path.join(BACKUPS_PATH, "donaciones_pdf", filename)
        request = service.files().get_media(fileId=file_id)
        fh = io.FileIO(dest_path, 'wb')
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        fh.close()
        return dest_path


                                                                        
class ModernLibraryApp:
    def __init__(self, root):
        self.root = root
        self._exit_confirmed = False
        self.root.protocol("WM_DELETE_WINDOW", self.confirm_exit)
        self.user_manager = UserManager()
        self.current_user = None
        self.user_role = None
        self.edit_mode = False
        
                                                                          
                                                                      
                                                                  
                                                                          
        self.gdrive_manager = GDriveBackupManager()
                                                                          
                                                                            
                                                                             
        threading.Thread(target=self.gdrive_manager.load_saved_session, daemon=True).start()
        self.auto_backup_manager = AutoBackupManager(LIBRARY_DB_PATH, gdrive_manager=self.gdrive_manager)
        
                                                                            
                                                                             
                                                                           
                                                                             
                                                           

                                                    
        self.root.state('zoomed')
        self.root.configure(bg='#F3F6FC')
        
                                            
        self.app_cfg = load_config()
        self.language = set_language(self.app_cfg.get('language', 'es'))
        apply_modern_ttk_theme(self.root)
                                                              
        self.root.title(f"Libradat v{APP_VERSION} - {self.app_cfg['institution_full']}")

        if not config_is_done():
                                                               
            self.show_install_wizard()
        elif not self.user_manager.has_admin():
            self.show_first_user_setup()
        else:
                                         
            self._start_auto_backup()
            self.show_modern_login()
    
    def toggle_language(self):
        """Switch Spanish/English, save the choice, and refresh visible text."""
        self.language = 'en' if get_language() == 'es' else 'es'
        self.app_cfg['language'] = self.language
        try:
            save_config(self.app_cfg)
        except OSError as exc:
            messagebox.showerror("No se pudo guardar", str(exc), parent=self.root)
        set_language(self.language)
        translate_widget_tree(self.root)
        if hasattr(self, '_language_button'):
            target_name = 'English' if self.language == 'es' else 'Español'
            self._language_button._libradat_source_text = target_name
            self._language_button._libradat_applying_text = True
            try:
                self._language_button.configure(text=target_name)
            finally:
                self._language_button._libradat_applying_text = False
        if hasattr(self, '_nav_buttons'):
            self._sync_main_navigation()
        refresh_choices = getattr(self, '_refresh_setup_language_choices', None)
        if refresh_choices:
            try:
                refresh_choices()
            except tk.TclError:
                pass

    def _start_auto_backup(self):
        """Inicia el sistema de respaldo automático"""
        try:
                                                     
            self.auto_backup_manager.start_daily_backup(hour=2, minute=0)
            
                                                              
            self.auto_backup_manager.start_interval_backup(hours=6)
        except Exception as e:
            audit("BACKUP_AUTO_INICIO_ERROR", "system", f"Error al iniciar respaldo automático: {str(e)}")
    
    @staticmethod
    def _greeting(username: str) -> str:
        import random as _r
        hour = datetime.now().hour
        if 5 <= hour < 12:
            time_msg = f"¡Buenos días, {username}! ☀️"
        elif 12 <= hour < 19:
            time_msg = f"¡Buenas tardes, {username}! 🌤️"
        else:
            time_msg = f"¡Buenas noches, {username}! 🌙"
        opciones = [
            f"Hola, {username} 👋",
            f"¡Bienvenido, {username}! 🎉",
            time_msg,
            f"¿Qué tal te va, {username}? 😊",
        ]
        return _r.choice(opciones)

    def show_modern_login(self):
        """Acceso centrado: cuenta y contraseña en una sola pantalla."""
        for widget in self.root.winfo_children():
            widget.destroy()
        self.root.unbind('<Return>')
        bg, navy, blue, white = '#F3F6FC', '#102B63', '#1746A2', '#FFFFFF'
        muted, border = '#62708A', '#DCE5F4'
        self.root.configure(bg=bg)
        self.root.title(f"LIBRADAT {APP_VERSION} · Acceso")
        try:
            self.root.minsize(900, 590)
        except tk.TclError:
            pass

        shell = tk.Frame(self.root, bg=bg)
        shell.pack(fill='both', expand=True)
        brand = tk.Frame(shell, bg=navy, width=400)
        brand.pack(side='left', fill='y')
        brand.pack_propagate(False)
        brand_body = tk.Frame(brand, bg=navy)
        brand_body.pack(expand=True, fill='x', padx=44)
        # Use a native LIBRADAT mark here instead of reusing a legacy/custom
        # logo image, which could reintroduce colors outside the LIBRADAT palette.
        brand_mark = tk.Canvas(brand_body, width=76, height=76, bg=navy,
                               highlightthickness=0, bd=0)
        brand_mark.pack(anchor='w', pady=(0, 18))
        brand_mark.create_polygon(_round_rect_points(2, 2, 74, 74, 15),
                                  fill='#1746A2', outline='#5F91ED',
                                  width=1, smooth=True)
        brand_mark.create_text(38, 38, text='L', font=('Segoe UI', 34, 'bold'),
                               fill='white')
        tk.Label(brand_body, text="LIBRADAT", font=('Segoe UI', 30, 'bold'),
                 bg=navy, fg=white).pack(anchor='w')
        tk.Label(brand_body, text=self.app_cfg.get('library_name') or "Sistema bibliotecario",
                 font=('Segoe UI', 12), bg=navy, fg='#C7D8FF',
                 wraplength=300).pack(anchor='w', pady=(8, 0))
        tk.Frame(brand_body, bg='#3D70D1', height=3, width=58).pack(anchor='w', pady=24)
        tk.Label(brand_body, text="Organiza tu acervo.\nConecta a tu comunidad.",
                 font=('Segoe UI', 15), bg=navy, fg='#EAF0FF', justify='left').pack(anchor='w')
        clock_time = tk.Label(brand_body, text="", font=('Segoe UI', 28, 'bold'),
                              bg=navy, fg=white)
        clock_time.pack(anchor='w', pady=(30, 0))
        clock_date = tk.Label(brand_body, text="", font=('Segoe UI', 10),
                              bg=navy, fg='#C7D8FF')
        clock_date.pack(anchor='w', pady=(2, 0))

        def update_login_clock():
            try:
                now = datetime.now()
                meses = (('january', 'february', 'march', 'april', 'may', 'june',
                          'july', 'august', 'september', 'october', 'november', 'december')
                         if get_language() == 'en' else
                         ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
                          'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'))
                clock_time.configure(text=now.strftime('%H:%M:%S'))
                clock_date.configure(text=f"{now.day} de {meses[now.month - 1]} de {now.year}")
                if clock_time.winfo_exists():
                    self.root.after(1000, update_login_clock)
            except tk.TclError:
                pass

        update_login_clock()
        short_name = self.app_cfg.get('institution_short', '').strip()
        if short_name:
            tk.Label(brand, text=short_name, font=('Segoe UI', 9), bg=navy,
                     fg='#AFC7F7').pack(side='bottom', anchor='w', padx=44, pady=26)

        content = tk.Frame(shell, bg=bg)
        content.pack(side='left', fill='both', expand=True)
        card = tk.Frame(content, bg=white, highlightbackground=border,
                        highlightthickness=1, width=490, height=440)
        card.pack_propagate(False)
        card.place(relx=.5, rely=.5, anchor='center', x=18)
        body = tk.Frame(card, bg=white)
        body.pack(fill='both', expand=True, padx=42, pady=34)
        tk.Label(body, text="Qué gusto verte", font=('Segoe UI', 24, 'bold'),
                 bg=white, fg=navy).pack(anchor='w')
        tk.Label(body, text="Inicia sesión para continuar con tu biblioteca.",
                 font=('Segoe UI', 10), bg=white, fg=muted).pack(anchor='w', pady=(5, 25))

        users = sorted(self.user_manager.users, key=str.casefold)
        user_var = tk.StringVar(value=users[0] if users else '')
        tk.Label(body, text="CUENTA", font=('Segoe UI', 9, 'bold'),
                 bg=white, fg='#34445F').pack(anchor='w', pady=(0, 7))
        account = ttk.Combobox(body, textvariable=user_var, values=users,
                               state='readonly' if users else 'disabled', font=('Segoe UI', 11),
                               height=max(1, min(8, len(users))))
        account.pack(fill='x', ipady=7)
        tk.Label(body, text="CONTRASEÑA", font=('Segoe UI', 9, 'bold'),
                 bg=white, fg='#34445F').pack(anchor='w', pady=(20, 7))
        pass_row = tk.Frame(body, bg=white)
        pass_row.pack(fill='x')
        password = tk.Entry(pass_row, show='•', font=('Segoe UI', 11), relief='flat',
                            bg='#F6F8FC', fg=navy, insertbackground=blue,
                            highlightthickness=1, highlightbackground=border, highlightcolor=blue)
        password.pack(side='left', fill='x', expand=True, ipady=10)
        visible = tk.BooleanVar(value=False)
        def toggle_password():
            visible.set(not visible.get())
            password.configure(show='' if visible.get() else '•')
            eye.configure(text="Ocultar" if visible.get() else "Mostrar")
        eye = tk.Button(pass_row, text="Mostrar", command=toggle_password,
                        font=('Segoe UI', 8, 'bold'), bg=white, fg=blue,
                        activebackground=white, relief='flat', cursor='hand2', padx=8)
        eye.pack(side='right', padx=(6, 0))
        status = tk.Label(body, text="", font=('Segoe UI', 9), bg=white, fg='#C74444',
                          anchor='w', height=2, justify='left', wraplength=390)
        status.pack(fill='x', pady=(8, 0))

        def do_login(event=None):
            username, secret = user_var.get().strip(), password.get()
            if not username:
                status.configure(text="Selecciona una cuenta para continuar.")
                account.focus_set()
                return 'break'
            if not secret:
                status.configure(text="Escribe tu contraseña.")
                password.focus_set()
                return 'break'
            ok, result = self.user_manager.authenticate(username, secret)
            if ok:
                status.configure(text="Acceso correcto. Abriendo tu espacio…", fg='#168A58')
                self.root.after(100, lambda: self._finalize_login(username, result))
            else:
                if result and str(result).startswith('LOCKED:'):
                    pieces = str(result).split(':')
                    message = f"Demasiados intentos. Prueba en {pieces[1]} min {pieces[2]} s."
                else:
                    left = self.user_manager.lockout_remaining(username)
                    message = f"Cuenta bloqueada. Prueba en {left//60} min {left%60} s." if left > 0 else "La contraseña no coincide. Inténtalo otra vez."
                status.configure(text=message, fg='#C74444')
                password.delete(0, tk.END)
                password.focus_set()
            return 'break'

        enter = tk.Button(body, text="Entrar", command=do_login, font=('Segoe UI', 11, 'bold'),
                          bg=blue, fg=white, activebackground='#2563C2', activeforeground=white,
                          relief='flat', cursor='hand2', pady=12)
        enter.pack(fill='x', pady=(12, 0))
        enter.bind('<Enter>', lambda e: enter.configure(bg='#2563C2'))
        enter.bind('<Leave>', lambda e: enter.configure(bg=blue))
        foot = tk.Frame(body, bg=white)
        foot.pack(fill='x', side='bottom', pady=(18, 0))
        tk.Label(foot, text=f"LIBRADAT · {APP_VERSION}", font=('Segoe UI', 8),
                 bg=white, fg=muted).pack(side='left')
        language_button = tk.Button(
            foot, text='English' if get_language() == 'es' else 'Español',
            command=self.toggle_language, font=('Segoe UI', 9, 'bold'),
            bg='#EAF0FF', fg=blue, activebackground='#DCE7FF', relief='flat',
            cursor='hand2', padx=10, pady=5)
        language_button.pack(side='right', padx=(0, 8))
        self._language_button = language_button
        exit_btn = tk.Button(foot, text="Salir", command=self.confirm_exit,
                             font=('Segoe UI', 9), bg=white, fg=muted,
                             activebackground='#EAF0FF', relief='flat', cursor='hand2')
        exit_btn.pack(side='right')
        exit_btn.bind('<Enter>', lambda e: exit_btn.configure(fg=blue))
        exit_btn.bind('<Leave>', lambda e: exit_btn.configure(fg=muted))
        self.root.bind('<Return>', do_login)
        if users:
            password.focus_set()
        else:
            status.configure(text="No hay cuentas creadas. Reinicia la configuración inicial.")

        def slide_in(offset=18):
            try:
                if card.winfo_exists():
                    card.place_configure(x=offset)
                    if offset:
                        self.root.after(12, lambda: slide_in(max(0, offset-3)))
            except tk.TclError:
                pass
        self.root.after_idle(slide_in)

    def _reopen_wizard(self):
        """Vuelve a abrir el wizard de configuración desde el menú."""
        if not messagebox.askyesno(
                "Reconfigurar sistema",
                "¿Deseas abrir el asistente de configuración?\n"
                "Podrás cambiar nombres, imágenes e icono.\n\n"
                "La sesión actual se cerrará temporalmente.",
                parent=self.root):
            return
        self.show_install_wizard()

    def show_install_wizard(self):
        """Asistente de arranque para identidad, inventario y respaldos."""
        for widget in self.root.winfo_children():
            widget.destroy()
        self.root.unbind('<Return>')

        cfg = load_config()
        cfg.setdefault("library_name", "")
        cfg.setdefault("institution_short", "")
        cfg.setdefault("institution_full", "")
        cfg.setdefault("logo_path", "")
        cfg.setdefault("logo2_path", "")
        cfg.setdefault("inventory_limit_mode", "variable")
        cfg.setdefault("inventory_limit_value", 0)
        cfg.setdefault("backup_destination", "local")

        BLUE, NAVY, PAGE, CARD, MUTED = '#1746A2', '#102B63', '#F3F6FC', '#FFFFFF', '#62708A'
        self.root.title(f"LIBRADAT {APP_VERSION} · Configuración inicial")
        self.root.configure(bg=PAGE)

        shell = tk.Frame(self.root, bg=PAGE)
        shell.pack(fill='both', expand=True)
        shell.grid_columnconfigure(0, weight=1)
        shell.grid_rowconfigure(1, weight=1)
        header = tk.Frame(shell, bg=NAVY, height=112)
        header.grid(row=0, column=0, sticky='ew')
        header.pack_propagate(False)
        head_inner = tk.Frame(header, bg=NAVY)
        head_inner.pack(fill='both', expand=True, padx=44, pady=18)
        brand = tk.Frame(head_inner, bg=NAVY)
        brand.pack(side='left', fill='y')
        tk.Label(brand, text="LIBRADAT", font=('Segoe UI', 25, 'bold'),
                 bg=NAVY, fg='white').pack(anchor='w')
        tk.Label(brand, text=f"Biblioteca digital · {APP_VERSION}",
                 font=('Segoe UI', 10), bg=NAVY, fg='#C7D8FF').pack(anchor='w', pady=(2, 0))
        step_label = tk.Label(head_inner, text="01  IDENTIDAD   ·   02  INVENTARIO   ·   03  RESPALDOS",
                              font=('Segoe UI', 10, 'bold'), bg=NAVY, fg='#DCE7FF')
        step_label.pack(side='right', anchor='center')

        body = tk.Frame(shell, bg=PAGE)
        body.grid(row=1, column=0, sticky='nsew', padx=44, pady=(18, 8))
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        form = tk.Frame(body, bg=CARD, highlightbackground='#DCE5F4', highlightthickness=1)
        form.grid(row=0, column=0, sticky='nsew', padx=(0, 16))
        side = tk.Frame(body, bg='#EAF0FF', highlightbackground='#DCE5F4', highlightthickness=1)
        side.grid(row=0, column=1, sticky='nsew')

        tk.Label(form, text="Tu biblioteca, lista para empezar", font=('Segoe UI', 20, 'bold'),
                 bg=CARD, fg=NAVY).pack(anchor='w', padx=30, pady=(26, 4))
        tk.Label(form, text="Personaliza los datos y define cómo quieres organizar el acervo.",
                 font=('Segoe UI', 10), bg=CARD, fg=MUTED).pack(anchor='w', padx=30, pady=(0, 16))

        scroll_area = tk.Frame(form, bg=CARD)
        scroll_area.pack(fill='both', expand=True, padx=(30, 14), pady=(0, 14))
        field_canvas = tk.Canvas(scroll_area, bg=CARD, highlightthickness=0, bd=0)
        field_scroll = ttk.Scrollbar(scroll_area, orient='vertical', command=field_canvas.yview)
        fields = tk.Frame(field_canvas, bg=CARD)
        field_window = field_canvas.create_window((0, 0), window=fields, anchor='nw')
        fields.bind('<Configure>', lambda e: field_canvas.configure(scrollregion=field_canvas.bbox('all')))
        field_canvas.bind('<Configure>', lambda e: field_canvas.itemconfigure(field_window, width=e.width))
        field_canvas.configure(yscrollcommand=field_scroll.set)
        field_canvas.pack(side='left', fill='both', expand=True)
        field_scroll.pack(side='right', fill='y')

        def _scroll_setup_fields(event):
            delta = getattr(event, 'delta', 0)
            steps = (-1 if delta > 0 else 1) if delta else (-1 if getattr(event, 'num', None) == 4 else 1)
            field_canvas.yview_scroll(steps, 'units')
            return 'break'

        def _bind_setup_scroll(widget):
            for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                widget.bind(sequence, _scroll_setup_fields, add='+')
            for child in widget.winfo_children():
                _bind_setup_scroll(child)
        v_lib = tk.StringVar(value=cfg.get('library_name', ''))
        v_short = tk.StringVar(value=cfg.get('institution_short', ''))
        v_full = tk.StringVar(value=cfg.get('institution_full', ''))
        v_logo = tk.StringVar(value=cfg.get('logo_path', ''))
        v_logo2 = tk.StringVar(value=cfg.get('logo2_path', ''))
        v_limit_mode = tk.StringVar(value=cfg.get('inventory_limit_mode', 'variable'))
        v_limit_value = tk.StringVar(value=str(cfg.get('inventory_limit_value', 0) or ''))
        v_backup = tk.StringVar(value=cfg.get('backup_destination', 'local'))

        def section(title, hint=None):
            tk.Label(fields, text=title, font=('Segoe UI', 11, 'bold'),
                     bg=CARD, fg=BLUE).pack(anchor='w', pady=(12, 5))
            if hint:
                tk.Label(fields, text=hint, font=('Segoe UI', 9), bg=CARD,
                         fg=MUTED).pack(anchor='w', pady=(0, 5))

        def field(label, var, placeholder=''):
            row = tk.Frame(fields, bg=CARD)
            row.pack(fill='x', pady=4)
            tk.Label(row, text=label, font=('Segoe UI', 9, 'bold'), width=22,
                     anchor='w', bg=CARD, fg='#263653').pack(side='left')
            entry = tk.Entry(row, textvariable=var, font=('Segoe UI', 10),
                             relief='flat', bd=0, bg='#F6F8FC', fg=NAVY,
                             insertbackground=BLUE, highlightthickness=1,
                             highlightbackground='#DCE5F4', highlightcolor=BLUE)
            entry.pack(side='left', fill='x', expand=True, ipady=8, padx=(8, 0))
            if placeholder:
                tk.Label(fields, text=placeholder, font=('Segoe UI', 8), bg=CARD,
                         fg='#8A96AA').pack(anchor='w', padx=(188, 0))
            return entry

        section("Identidad", "Los campos de ejemplo son opcionales y no se guardan como datos reales.")
        field("Nombre de biblioteca", v_lib, "Ej. Biblioteca Central")
        field("Institución (corto)", v_short, "Ej. Campus Norte")
        field("Institución (completo)", v_full, "Nombre oficial de la institución")

        section("Control del acervo", "Puedes cambiar esta política después desde Opciones.")
        limit_row = tk.Frame(fields, bg=CARD)
        limit_row.pack(fill='x', pady=4)
        tk.Label(limit_row, text="Límite de ejemplares", font=('Segoe UI', 9, 'bold'),
                 width=22, anchor='w', bg=CARD, fg='#263653').pack(side='left')
        limit_mode_labels = {'variable': 'Variable', 'fijo': 'Fijo'}
        limit_mode_display = tk.StringVar(value=tr(limit_mode_labels.get(v_limit_mode.get(), 'Variable')))
        mode = ttk.Combobox(limit_row, textvariable=limit_mode_display, state='readonly',
                            values=tuple(tr(label) for label in limit_mode_labels.values()),
                            width=13, font=('Segoe UI', 9))
        mode.pack(side='left', padx=(8, 8), ipady=4)
        def sync_limit_mode(_event=None):
            shown = str(limit_mode_display._tk.globalgetvar(limit_mode_display._name))
            for key, label in limit_mode_labels.items():
                if shown == tr(label):
                    v_limit_mode.set(key)
                    break
        mode.bind('<<ComboboxSelected>>', sync_limit_mode, add='+')
        limit_entry = tk.Entry(limit_row, textvariable=v_limit_value, width=12,
                               font=('Segoe UI', 10), relief='flat', bg='#F6F8FC',
                               highlightthickness=1, highlightbackground='#DCE5F4')
        limit_entry.pack(side='left', ipady=7)
        tk.Label(limit_row, text="  0 = sin tope", font=('Segoe UI', 9),
                 bg=CARD, fg=MUTED).pack(side='left')

        section("Respaldo automático")
        backup_row = tk.Frame(fields, bg=CARD)
        backup_row.pack(fill='x', pady=4)
        tk.Label(backup_row, text="Guardar respaldos en", font=('Segoe UI', 9, 'bold'),
                 width=22, anchor='w', bg=CARD, fg='#263653').pack(side='left')
        backup_labels = {'local': 'Local', 'nube': 'Nube', 'ambos': 'Ambos'}
        backup_display = tk.StringVar(value=tr(backup_labels.get(v_backup.get(), 'Local')))
        backup = ttk.Combobox(backup_row, textvariable=backup_display, state='readonly',
                              values=tuple(tr(label) for label in backup_labels.values()),
                              width=16, font=('Segoe UI', 9))
        backup.pack(side='left', padx=(8, 8), ipady=4)
        def sync_backup_choice(_event=None):
            shown = str(backup_display._tk.globalgetvar(backup_display._name))
            for key, label in backup_labels.items():
                if shown == tr(label):
                    v_backup.set(key)
                    break
        backup.bind('<<ComboboxSelected>>', sync_backup_choice, add='+')

        def refresh_setup_language_choices():
            mode.configure(values=tuple(tr(label) for label in limit_mode_labels.values()))
            backup.configure(values=tuple(tr(label) for label in backup_labels.values()))
            limit_mode_display.set(tr(limit_mode_labels.get(v_limit_mode.get(), 'Variable')))
            backup_display.set(tr(backup_labels.get(v_backup.get(), 'Local')))
        self._refresh_setup_language_choices = refresh_setup_language_choices
        tk.Label(fields, text="Local · En la nube · En ambos destinos (requiere conectar Drive para nube).",
                 font=('Segoe UI', 9), bg=CARD, fg=MUTED).pack(anchor='w', padx=(178, 0), pady=(0, 2))

        def pick_logo(label, var):
            row = tk.Frame(fields, bg=CARD)
            row.pack(fill='x', pady=3)
            tk.Label(row, text=label, font=('Segoe UI', 9, 'bold'), width=22,
                     anchor='w', bg=CARD, fg='#263653').pack(side='left')
            name = tk.Label(row, text=os.path.basename(var.get()) if var.get() else "Sin imagen",
                            font=('Segoe UI', 9), bg=CARD, fg=MUTED, anchor='w')
            name.pack(side='left', fill='x', expand=True, padx=(8, 4))
            def browse():
                path = filedialog.askopenfilename(title=f"Seleccionar {label.lower()}",
                    filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.bmp *.gif *.ico"), ("Todos", "*.*")])
                if path:
                    var.set(path); name.configure(text=os.path.basename(path), fg=NAVY)
            tk.Button(row, text="Elegir…", command=browse, font=('Segoe UI', 9, 'bold'),
                      bg='#EAF0FF', fg=BLUE, activebackground='#DCE7FF', relief='flat',
                      cursor='hand2', padx=12, pady=5).pack(side='right')

        section("Imagen de marca", "Opcional: agrega los logotipos que aparecerán en la app.")
        pick_logo("Banner principal", v_logo)
        pick_logo("Logo secundario", v_logo2)

        _bind_setup_scroll(fields)
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            field_canvas.bind(sequence, _scroll_setup_fields, add='+')
        field_canvas.configure(scrollregion=field_canvas.bbox('all'))

        tk.Label(side, text="CONFIGURACIÓN", font=('Segoe UI', 10, 'bold'),
                 bg='#EAF0FF', fg=BLUE).pack(anchor='w', padx=24, pady=(26, 10))
        tk.Label(side, text="Un inicio limpio", font=('Segoe UI', 18, 'bold'),
                 bg='#EAF0FF', fg=NAVY).pack(anchor='w', padx=24)
        tk.Label(side, text="LIBRADAT creará los archivos de datos en este equipo al guardar. Después podrás importar tu catálogo desde Excel.",
                 font=('Segoe UI', 10), wraplength=280, justify='left',
                 bg='#EAF0FF', fg='#435572').pack(anchor='w', padx=24, pady=(8, 18))
        for title, detail in (("1  Identidad", "Nombre de la biblioteca y logotipos"),
                              ("2  Inventario", "Límite ajustable según el acervo"),
                              ("3  Respaldo", "Destino local, nube o ambos"),
                              ("4  Seguridad", "Crearás tu propio superadministrador") ):
            item = tk.Frame(side, bg='white')
            item.pack(fill='x', padx=20, pady=5)
            tk.Label(item, text=title, font=('Segoe UI', 10, 'bold'), bg='white',
                     fg=NAVY).pack(anchor='w', padx=12, pady=(9, 0))
            tk.Label(item, text=detail, font=('Segoe UI', 9), bg='white',
                     fg=MUTED).pack(anchor='w', padx=12, pady=(2, 9))

        footer = tk.Frame(shell, bg=PAGE)
        footer.grid(row=2, column=0, sticky='ew', padx=44, pady=(0, 12))
        tk.Label(footer, text="La configuración se puede modificar más adelante desde Opciones.",
                 font=('Segoe UI', 9), bg=PAGE, fg=MUTED).pack(side='left')
        self._language_button = tk.Button(
            footer, text='English' if get_language() == 'es' else 'Español',
            command=self.toggle_language, font=('Segoe UI', 9, 'bold'),
            bg='#EAF0FF', fg=BLUE, activebackground='#DCE7FF', relief='flat',
            cursor='hand2', padx=10, pady=5)
        self._language_button.pack(side='left', padx=(14, 0))

        def persist():
            name = v_lib.get().strip()
            short = v_short.get().strip()
            full = v_full.get().strip()
            if not name:
                messagebox.showerror("Falta información", "Escribe el nombre de la biblioteca para continuar.", parent=self.root)
                return
            try:
                limit_value = int(v_limit_value.get().strip() or 0)
                if limit_value < 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Límite no válido", "El límite debe ser un número entero igual o mayor que cero.", parent=self.root)
                return
            new_cfg = dict(cfg)
            new_cfg['language'] = get_language()
            new_cfg.update({
                "library_name": name, "institution_short": short,
                "institution_full": full, "logo_path": v_logo.get().strip(),
                "logo2_path": v_logo2.get().strip(),
                "inventory_limit_mode": v_limit_mode.get(),
                "inventory_limit_value": limit_value,
                "backup_destination": v_backup.get(),
            })
            for key, filename in (("logo_path", LOGO_FILE), ("logo2_path", LOGO2_FILE)):
                source = new_cfg[key]
                if source and os.path.exists(source):
                    target = os.path.join(DATA_DIR, filename)
                    try:
                        if os.path.abspath(source) != os.path.abspath(target):
                            shutil.copy2(source, target)
                        new_cfg[key] = target
                    except OSError as exc:
                        messagebox.showerror("No se pudo copiar la imagen", str(exc), parent=self.root)
                        return
            save_config(new_cfg)
            self.app_cfg = new_cfg
            self.root.title(f"LIBRADAT {APP_VERSION} · {new_cfg['library_name']}")
            if self.user_manager.has_admin():
                self._start_auto_backup()
                self.show_modern_login()
            else:
                self.show_first_user_setup()

        tk.Button(footer, text="Guardar configuración y continuar  →", command=persist,
                  font=('Segoe UI', 10, 'bold'), bg=BLUE, fg='white', activebackground='#2563C2',
                  activeforeground='white', relief='flat', cursor='hand2', padx=20, pady=11).pack(side='right')

    def show_first_user_setup(self):
        """Pantalla mejorada de configuración inicial con diseño moderno y atractivo"""
        for widget in self.root.winfo_children():
            widget.destroy()
        
                             
        main_frame = tk.Frame(self.root, bg='#F3F6FC')
        main_frame.pack(fill='both', expand=True)
        self._language_button = tk.Button(
            main_frame, text='English' if get_language() == 'es' else 'Español',
            command=self.toggle_language, font=('Segoe UI', 9, 'bold'),
            bg='white', fg='#1746A2', activebackground='#EAF0FF', relief='flat',
            cursor='hand2', padx=12, pady=7)
        self._language_button.place(relx=.98, rely=.025, anchor='ne')
        
                                                            
        header_canvas = tk.Canvas(main_frame, bg='#102B63', height=180, highlightthickness=0)
        header_canvas.pack(fill='x')
        
                          
        header_canvas.create_text(650, 70, text="LIBRADAT",
                                 font=('Arial', 36, 'bold'), fill='#F3F6FC', anchor='center')
        header_canvas.create_text(650, 115, text=self.app_cfg.get("institution_full", ""),
                                 font=('Arial', 13), fill='#DBE7FF')
        header_canvas.create_text(650, 145, text="⚙️ Configuración Inicial del Sistema",
                                 font=('Arial', 11, 'bold'), fill='#F3F6FC')
        
                                                  
        setup_card = tk.Frame(main_frame, bg='#ffffff', relief='solid', bd=0)
        setup_card.pack(pady=30, padx=50, fill='both', expand=False)
        
                                     
        setup_card.config(highlightbackground='#DBE7FF', highlightthickness=1)
        
                                
        info_frame = tk.Frame(setup_card, bg='#F3F6FC', height=50)
        info_frame.pack(fill='x')
        info_frame.pack_propagate(False)
        
        tk.Label(info_frame, text="🔐 Creación del SuperAdministrador", 
                font=('Arial', 14, 'bold'), bg='#F3F6FC', fg='#1746A2').pack(side='left', padx=20, pady=10)
        
        tk.Label(info_frame, text="⚠️ Este será el primer usuario con control total del sistema", 
                font=('Arial', 9), bg='#F3F6FC', fg='#e67e22').pack(side='right', padx=20)
        
                             
        content = tk.Frame(setup_card, bg='#ffffff')
        content.pack(fill='both', expand=True, padx=40, pady=30)
        content.columnconfigure(1, weight=0)
        content.columnconfigure(2, weight=0)
        
                        
        row = 0
        
                        
        tk.Label(content, text="👤 Datos del Administrador", 
                font=('Arial', 12, 'bold'), bg='#ffffff', fg='#15264B').grid(row=row, column=0, columnspan=4, pady=(0, 20), sticky='w')
        row += 1
        
                 
        tk.Label(content, text="Nombre de usuario:", font=('Arial', 11), 
                bg='#ffffff', fg='#15264B', anchor='w').grid(row=row, column=0, sticky='e', padx=(0, 10), pady=8)
        self.setup_username = tk.Entry(content, font=('Arial', 11), relief='solid', bd=1, bg='#fafafa', width=30)
        self.setup_username.grid(row=row, column=1, columnspan=2, sticky='w', pady=8, ipady=8)
        row += 1
        
                                                       
        tk.Label(content, text="Contraseña:", font=('Arial', 11), 
                bg='#ffffff', fg='#15264B', anchor='w').grid(row=row, column=0, sticky='e', padx=(0, 10), pady=8)
        self.setup_password = tk.Entry(content, font=('Arial', 11), show="*", relief='solid', bd=1, bg='#fafafa', width=27)
        self.setup_password.grid(row=row, column=1, sticky='w', pady=8, ipady=8)
        _spv = [False]
        def _toggle_sp():
            _spv[0] = not _spv[0]
            self.setup_password.config(show='' if _spv[0] else '*')
            _speye.config(text='🙈' if _spv[0] else '👁')
        _speye = tk.Button(content, text='👁', font=('Arial', 11), bd=0,
                           bg='#DBE7FF', fg='#1746A2', activebackground='#C7D8FF',
                           cursor='hand2', command=_toggle_sp, relief='flat', padx=8)
        _speye.grid(row=row, column=2, sticky='w', padx=(3, 0), pady=8, ipady=2)
        row += 1
        
                                                                 
        tk.Label(content, text="Confirmar contraseña:", font=('Arial', 11), 
                bg='#ffffff', fg='#15264B', anchor='w').grid(row=row, column=0, sticky='e', padx=(0, 10), pady=8)
        self.setup_confirm = tk.Entry(content, font=('Arial', 11), show="*", relief='solid', bd=1, bg='#fafafa', width=27)
        self.setup_confirm.grid(row=row, column=1, sticky='w', pady=8, ipady=8)
        _scv = [False]
        def _toggle_sc():
            _scv[0] = not _scv[0]
            self.setup_confirm.config(show='' if _scv[0] else '*')
            _sceye.config(text='🙈' if _scv[0] else '👁')
        _sceye = tk.Button(content, text='👁', font=('Arial', 11), bd=0,
                           bg='#DBE7FF', fg='#1746A2', activebackground='#C7D8FF',
                           cursor='hand2', command=_toggle_sc, relief='flat', padx=8)
        _sceye.grid(row=row, column=2, sticky='w', padx=(3, 0), pady=8, ipady=2)
        row += 1
        
                              
        self.setup_strength_label = tk.Label(content, text="", font=('Arial', 8), 
                                            bg='#ffffff', fg='#7f8c8d', anchor='w')
        self.setup_strength_label.grid(row=row, column=0, columnspan=4, sticky='w', padx=(0, 0), pady=(0, 5))
        self.setup_password.bind('<KeyRelease>', self._check_setup_strength)
        row += 1
        
                                  
        tk.Label(content, text="🔑 Requisitos: mínimo 8 caracteres, 1 letra y 1 número", 
                font=('Arial', 8, 'italic'), bg='#ffffff', fg='#7f8c8d', anchor='w').grid(
                row=row, column=0, columnspan=4, sticky='w', pady=(0, 15))
        row += 1
        
                 
        btn_frame = tk.Frame(content, bg='#ffffff')
        btn_frame.grid(row=row, column=0, columnspan=4, pady=(10, 0), sticky='ew')
        
        create_btn = tk.Button(btn_frame, text="✅ CREAR SUPERADMINISTRADOR", 
                              font=('Arial', 12, 'bold'), bg='#1746A2', fg='#F3F6FC', 
                              bd=0, padx=30, pady=12, activebackground='#2563C2', 
                              activeforeground='#ffffff', cursor='hand2',
                              command=self.create_first_admin, relief='raised')
        create_btn.pack(side='left', fill='x', expand=True, padx=(0, 10))
        
        cancel_btn = tk.Button(btn_frame, text="Cancelar", font=('Arial', 11),
                              bg='#DBE7FF', fg='#15264B', bd=0, padx=20, pady=12,
                              activebackground='#C7D8FF', cursor='hand2',
                              command=self.confirm_exit)
        cancel_btn.pack(side='left')
        
                                        
        def on_enter_btn(e):
            e.widget.configure(bg='#2563C2')
        def on_leave_btn(e):
            e.widget.configure(bg='#1746A2')
        create_btn.bind("<Enter>", on_enter_btn)
        create_btn.bind("<Leave>", on_leave_btn)
        
        self.setup_username.focus()
        self.root.bind('<Return>', lambda e: self.create_first_admin())
    
    def _check_setup_strength(self, event=None):
        pwd = self.setup_password.get()
        if not pwd:
            self.setup_strength_label.config(text="", fg='#7f8c8d')
            return
        score = 0
        if len(pwd) >= 8: score += 1
        if len(pwd) >= 12: score += 1
        if any(c.isdigit() for c in pwd): score += 1
        if any(c.isupper() for c in pwd) and any(c.islower() for c in pwd): score += 1
        if any(not c.isalnum() for c in pwd): score += 1
        if score <= 2:
            self.setup_strength_label.config(text="🔴 Seguridad: Débil", fg='#e74c3c')
        elif score <= 4:
            self.setup_strength_label.config(text="🟡 Seguridad: Media", fg='#f39c12')
        else:
            self.setup_strength_label.config(text="🟢 Seguridad: Fuerte", fg='#27ae60')
    
    def create_first_admin(self):
        username = self.setup_username.get().strip()
        password = self.setup_password.get()
        confirm = self.setup_confirm.get()
        
        if not username:
            messagebox.showerror("Error", "Ingrese un nombre de usuario")
            self.setup_username.focus()
            return
        if not password:
            messagebox.showerror("Error", "Ingrese una contraseña")
            self.setup_password.focus()
            return
        if password != confirm:
            messagebox.showerror("Error", "Las contraseñas no coinciden")
            self.setup_confirm.focus()
            return
        
                                            
        ok, msg = self.user_manager.validate_password_policy(password)
        if not ok:
            messagebox.showerror("Error", msg)
            self.setup_password.focus()
            return
        
        success, msg = self.user_manager.create_user(username, password, 'superadmin', 'system')
        if success:
            messagebox.showinfo("Éxito", 
                f"✅ SuperAdministrador '{username}' creado correctamente.\n\n"
                "Ahora puedes iniciar sesión con tus credenciales.")
                                                                            
            self._start_auto_backup()
            self.show_modern_login()
        else:
            messagebox.showerror("Error", msg)
            self.setup_username.focus()

    def _maybe_offer_gdrive_backup_setup(self):
        """Muestra el recordatorio de Google Drive solo si no está conectado
        y el usuario no pidió dejar de recordarlo."""
        try:
            if self.gdrive_manager.is_connected():
                return
            if not self.gdrive_manager.load_saved_session():
                pass
            if self.gdrive_manager.is_connected():
                return
        except Exception:
            pass
        if self.app_cfg.get('gdrive_reminder_dismissed'):
            return
        self._show_gdrive_reminder_dialog()

    def _get_gdrive_logo_image(self):
        """Descarga (o usa una copia en caché local) del logo oficial de
        Google Drive y lo devuelve como imagen PIL lista para mostrar."""
        cache_path = os.path.join(DATA_DIR, "gdrive_logo_cache.png")

        if os.path.exists(cache_path):
            try:
                img = Image.open(cache_path).convert("RGBA")
                img.thumbnail((90, 90), Image.LANCZOS)
                return img
            except Exception:
                pass

        url = "https://upload.wikimedia.org/wikipedia/commons/f/fb/Google_Drive_-_New_Logo.png"

        ctx = None
        if certifi is not None:
            try:
                ctx = ssl.create_default_context(cafile=certifi.where())
            except Exception:
                ctx = None
        if ctx is None:
            try:
                ctx = ssl.create_default_context()
            except Exception:
                ctx = None

        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            if ctx is not None:
                resp = urllib.request.urlopen(req, timeout=8, context=ctx)
            else:
                resp = urllib.request.urlopen(req, timeout=8)
            with resp:
                logo_data = resp.read()
        except Exception:
            # último recurso: reintenta sin verificación estricta de certificado
            # (solo para no dejar caer el logo por problemas de CA en el .exe)
            try:
                unverified_ctx = ssl._create_unverified_context()
                with urllib.request.urlopen(req, timeout=8, context=unverified_ctx) as resp:
                    logo_data = resp.read()
            except Exception:
                raise

        try:
            with open(cache_path, 'wb') as f:
                f.write(logo_data)
        except Exception:
            pass

        img = Image.open(io.BytesIO(logo_data)).convert("RGBA")
        img.thumbnail((90, 90), Image.LANCZOS)
        return img

    def _show_gdrive_reminder_dialog(self):
        """Diálogo recomendando conectar Google Drive para respaldo en la nube."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Respaldo en la Nube")
        dialog.geometry("460x460")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#ffffff')
        dialog.update_idletasks()
        dialog.geometry(f"+{(dialog.winfo_screenwidth()-460)//2}+{(dialog.winfo_screenheight()-460)//2}")

        header = tk.Frame(dialog, bg='#1746A2', height=70)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="☁️ Respaldo Seguro en la Nube", font=('Arial', 14, 'bold'),
                 bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        body = tk.Frame(dialog, bg='#ffffff')
        body.pack(fill='both', expand=True, padx=30, pady=20)

        logo_label = tk.Label(body, bg='#ffffff')
        logo_label.pack(pady=(0, 15))
        try:
            self._gdrive_logo_img = ImageTk.PhotoImage(self._get_gdrive_logo_image())
            logo_label.configure(image=self._gdrive_logo_img)
        except Exception:
            logo_label.configure(text="☁️", font=('Arial', 40))

        tk.Label(body, text="Se recomienda conectar una cuenta de Google Drive",
                 font=('Arial', 11, 'bold'), bg='#ffffff', fg='#15264B',
                 wraplength=380, justify='center').pack(pady=(0, 8))
        tk.Label(body,
                 text="Esto permite confirmar el respaldo automático de la base de "
                      "datos en la nube de manera segura, evitando la pérdida de "
                      "información ante fallas del equipo.",
                 font=('Arial', 9), bg='#ffffff', fg='#7f8c8d',
                 wraplength=380, justify='center').pack(pady=(0, 15))

        dont_remind_var = tk.BooleanVar(value=False)
        tk.Checkbutton(body, text="No volver a recordarme esto",
                        variable=dont_remind_var, font=('Arial', 9),
                        bg='#ffffff', fg='#15264B', activebackground='#ffffff',
                        selectcolor='#ffffff').pack(pady=(0, 10))

        btn_frame = tk.Frame(body, bg='#ffffff')
        btn_frame.pack(fill='x', pady=(5, 0))

        def _apply_dont_remind():
            if dont_remind_var.get():
                self.app_cfg['gdrive_reminder_dismissed'] = True
                try:
                    save_config(self.app_cfg)
                except Exception:
                    pass

        def _connect_now():
            _apply_dont_remind()
            dialog.destroy()
            if not self.require_admin():
                return
            if not GDRIVE_LIBS_OK:
                messagebox.showwarning(
                    "No disponible",
                    "Faltan las librerías de Google Drive en esta instalación.\n"
                    "Instala: pip install google-auth-oauthlib google-api-python-client",
                    parent=self.root
                )
                return
            if not self.gdrive_manager.client_secret_available():
                messagebox.showwarning(
                    "No disponible",
                    tr("El archivo local de credenciales OAuth de Google no está configurado.") + "\n"
                    + tr("Coloca un cliente OAuth de escritorio en los datos locales de LIBRADAT."),
                    parent=self.root
                )
                return
            success, msg = self.gdrive_manager.connect_interactive()
            if success:
                messagebox.showinfo("Google Drive", msg, parent=self.root)
                try:
                    self.auto_backup_manager.retry_pending_cloud_uploads()
                except Exception:
                    pass
            else:
                messagebox.showerror("Error de conexión", msg, parent=self.root)

        def _later():
            _apply_dont_remind()
            dialog.destroy()

        connect_btn = tk.Button(btn_frame, text="🔗 Conectar Google Drive ahora",
                                 font=('Arial', 11, 'bold'), bg='#1746A2', fg='#F3F6FC',
                                 bd=0, padx=20, pady=10, activebackground='#2563C2',
                                 activeforeground='#ffffff', cursor='hand2',
                                 command=_connect_now)
        connect_btn.pack(fill='x', pady=(0, 8))

        later_btn = tk.Button(btn_frame, text="Ahora no, configurar más tarde",
                               font=('Arial', 10), bg='#DBE7FF', fg='#15264B',
                               bd=0, padx=20, pady=8, activebackground='#C7D8FF',
                               cursor='hand2', command=_later)
        later_btn.pack(fill='x')

        dialog.wait_window()
    
    def _finalize_login(self, username: str, role: str):
        self.current_user = username
        self.user_role    = role
        self.edit_mode    = (role in ['admin', 'superadmin'])
        self._last_activity = time.time()
        self._start_session_watchdog()
        self.init_main_app()
        if role in ('admin', 'superadmin'):
            self.root.after(600, self._maybe_offer_gdrive_backup_setup)

    def _start_session_watchdog(self):
        if not hasattr(self, '_last_activity'):
            self._last_activity = time.time()
                                                                          
                                                                    
        try:
            prev_id = getattr(self, '_session_watchdog_id', None)
            if prev_id is not None:
                self.root.after_cancel(prev_id)
        except Exception:
            pass
        self._session_watchdog_id = self.root.after(60_000, self._check_session_timeout)

    def _check_session_timeout(self):
        if self.current_user is None:
            return
        idle = time.time() - getattr(self, '_last_activity', time.time())
        if idle >= SESSION_TIMEOUT:
            audit("SESION_EXPIRADA", self.current_user, f"La sesión cerró automáticamente por inactividad. Tiempo de inactividad detectado: {int(idle)} segundos ({int(idle)//60} min {int(idle)%60} seg). Límite configurado: {SESSION_TIMEOUT} segundos. El usuario deberá iniciar sesión nuevamente.")
            messagebox.showwarning(
                "Sesión expirada",
                "La sesión cerró por inactividad.\nInicie sesión de nuevo."
            )
            self._force_logout()
        else:
            self._session_watchdog_id = self.root.after(60_000, self._check_session_timeout)

    def _reset_activity(self):
        self._last_activity = time.time()

    def _force_logout(self):
        try:
            self._final_backup_on_exit()
        except Exception:
            pass

        try:
            self.auto_backup_manager.stop()
        except Exception:
            pass
        try:
            self.reports_backup_manager.stop()
        except Exception:
            pass
        
        self.current_user = None
        self.user_role = None
        if hasattr(self, 'db'):
            try:
                self.db.close()
            except Exception:
                pass
        self.show_modern_login()

    def init_main_app(self):
        for widget in self.root.winfo_children():
            widget.destroy()

        # Limpiar referencias a widgets de sesiones anteriores (evita
        # errores "invalid command name" cuando el nuevo usuario no tiene
        # permisos para crear las pestañas de Alumnos/Personal)
        for stale_attr in ('student_control', 'student_name', 'student_career',
                            'student_grado', 'student_grupo_letra', 'student_sex',
                            'student_add_btn', 'student_update_btn', 'student_delete_btn',
                            'student_clear_btn', 'student_load_btn', 'student_semester_btn',
                            'student_groups_btn', 'student_tree',
                            'staff_name', 'staff_control', 'staff_area', 'staff_puesto'):
            if hasattr(self, stale_attr):
                delattr(self, stale_attr)

        self.db = Database()
        self.db.backup()

        self.reports_backup_manager = ReportsBackupManager(
            db=self.db,
            gdrive_manager=self.gdrive_manager,
            load_config_fn=load_config,
            save_config_fn=save_config,
            donations_pdf_dir=os.path.join(BACKUPS_PATH, "donaciones_pdf"),
            fallback_root_dir=os.path.join(DATA_DIR, "reportes_auto"),
        )
        self.reports_backup_manager.apply_schedule()

        self.logo_image = load_logo(self.app_cfg.get("logo_path"))
        self.logo2_image = load_logo2(self.app_cfg.get("logo2_path"))
        
                                                                            
                                                                          
                                                                            
                                                                           
        icon_path = load_icon()
        if icon_path:
            try:
                self.root.iconbitmap(default=icon_path)
            except Exception as e:
                print(f"Error al establecer icono: {e}")
        
        style = ttk.Style(self.root)
        try:
            style.theme_use('clam')
        except tk.TclError:
            pass
        apply_modern_ttk_theme(self.root)
        style.configure('Libradat.TNotebook', background='#F3F6FC', borderwidth=0)
        style.configure('Libradat.TNotebook.Tab', padding=(0, 0), borderwidth=0)
        try:
            style.layout('Libradat.TNotebook.Tab', [])
        except tk.TclError:
            pass
        style.configure('Treeview', rowheight=30, font=('Segoe UI', 9))
        style.configure('Treeview.Heading', font=('Segoe UI', 9, 'bold'))

        header = tk.Frame(self.root, bg='#102B63', height=74)
        header.pack(fill='x')
        header.pack_propagate(False)
        self._hamburger_btn = tk.Button(header, text='☰', font=('Segoe UI', 19, 'bold'),
                                        bg='#102B63', fg='white', bd=0, padx=18,
                                        activebackground='#1746A2', activeforeground='white',
                                        cursor='hand2', command=self.toggle_drawer)
        self._hamburger_btn.pack(side='left')
        if self.logo_image:
            logo_label = tk.Label(header, image=self.logo_image, bg='#102B63')
            logo_label.image = self.logo_image
            logo_label.pack(side='left', padx=(0, 12), pady=7)
        brand = tk.Frame(header, bg='#102B63')
        brand.pack(side='left', fill='y', pady=12)
        tk.Label(brand, text='LIBRADAT', font=('Segoe UI', 18, 'bold'),
                 bg='#102B63', fg='white').pack(anchor='w')
        tk.Label(brand, text=self.app_cfg.get('library_name') or 'Gestión bibliotecaria',
                 font=('Segoe UI', 8), bg='#102B63', fg='#C7D8FF').pack(anchor='w')

        profile = tk.Frame(header, bg='#1746A2', padx=13, pady=7)
        profile.pack(side='right', padx=16, pady=12)
        role_text = 'Superadministrador' if self.user_role == 'superadmin' else ('Administrador' if self.user_role == 'admin' else 'Usuario')
        tk.Label(profile, text=self.current_user, font=('Segoe UI', 9, 'bold'),
                 bg='#1746A2', fg='white').pack(anchor='e')
        tk.Label(profile, text=role_text, font=('Segoe UI', 8),
                 bg='#1746A2', fg='#DBE7FF').pack(anchor='e')

        action_bar = tk.Frame(header, bg='#102B63')
        action_bar.pack(side='right', padx=(0, 10))
        def header_action(label, command, accent=False):
            color = '#1746A2' if accent else '#102B63'
            btn = tk.Button(action_bar, text=label, command=command,
                            font=('Segoe UI', 9, 'bold'), bg=color, fg='white',
                            activebackground='#2563C2', activeforeground='white',
                            relief='flat', bd=0, padx=11, pady=8, cursor='hand2')
            btn.pack(side='left', padx=3)
            btn.bind('<Enter>', lambda e, w=btn: w.configure(bg='#2563C2'))
            btn.bind('<Leave>', lambda e, w=btn, c=color: w.configure(bg=c))
        if self.user_role in ('admin', 'superadmin'):
            header_action('Administrar', self.open_admin_panel)
            header_action('Edición', self.toggle_edit_mode)
            header_action('Respaldos', self.show_backup_manager, accent=True)
        self._language_button = None
        header_action('English' if get_language() == 'es' else 'Español', self.toggle_language)
        self._language_button = action_bar.winfo_children()[-1]
        header_action('Cerrar sesión', self.logout)

        workspace = tk.Frame(self.root, bg='#F3F6FC')
        workspace.pack(fill='both', expand=True)
        nav_panel = tk.Frame(workspace, bg='white', width=82,
                             highlightthickness=1, highlightbackground='#E2E9F4')
        nav_panel.pack(side='left', fill='y')
        nav_panel.pack_propagate(False)
        nav_top = tk.Frame(nav_panel, bg='white')
        nav_top.pack(fill='x', pady=(10, 8), padx=5)
        exit_nav = tk.Button(nav_top, text='⏻', command=self.confirm_exit,
                             font=('Segoe UI Symbol', 16, 'bold'), bg='white', fg='#1746A2',
                             activebackground='#EAF0FF', activeforeground='#1746A2',
                             relief='flat', bd=0, cursor='hand2',
                             padx=5, pady=4, highlightthickness=1,
                             highlightbackground='#D9E4F8', highlightcolor='#1746A2')
        exit_nav.pack(anchor='center', pady=3)
        exit_nav.bind('<Enter>', lambda e: self._show_nav_tooltip(exit_nav, 'Salir de LIBRADAT'))
        exit_nav.bind('<Leave>', lambda e: self._hide_nav_tooltip())

        nav_view = tk.Frame(nav_panel, bg='white')
        nav_view.pack(fill='both', expand=True)
        self._nav_canvas = tk.Canvas(nav_view, bg='white', highlightthickness=0, bd=0)
        self._nav_scrollbar = ttk.Scrollbar(nav_view, orient='vertical',
                                           command=self._nav_canvas.yview)
        self._nav_list = tk.Frame(self._nav_canvas, bg='white')
        self._nav_canvas_window = self._nav_canvas.create_window(
            (0, 0), window=self._nav_list, anchor='nw')
        self._nav_list.bind('<Configure>', lambda e: self._refresh_main_nav_scroll())
        self._nav_canvas.bind('<Configure>', lambda e: self._resize_main_nav_canvas(e))
        self._nav_canvas.configure(yscrollcommand=self._nav_scrollbar.set)
        self._nav_canvas.pack(side='left', fill='both', expand=True)

        page_area = tk.Frame(workspace, bg='#F3F6FC')
        page_area.pack(side='left', fill='both', expand=True, padx=22, pady=(16, 10))
        page_heading = tk.Frame(page_area, bg='#F3F6FC')
        page_heading.pack(fill='x', pady=(0, 12))
        self._page_group_var = tk.StringVar(value='FONDO  /  COLECCIÓN')
        self._page_title_var = tk.StringVar(value='Catálogo')
        tk.Label(page_heading, textvariable=self._page_group_var,
                 font=('Segoe UI', 8, 'bold'), bg='#F3F6FC', fg='#5274B6').pack(anchor='w')
        tk.Label(page_heading, textvariable=self._page_title_var,
                 font=('Segoe UI', 19, 'bold'), bg='#F3F6FC', fg='#102B63').pack(anchor='w', pady=(2, 0))

        self.notebook = ttk.Notebook(page_area, style='Libradat.TNotebook')
        self.notebook.pack(fill='both', expand=True)

        self.create_books_tab()
        self.create_search_tab()
        
        if self.user_role in ['admin', 'superadmin']:
            self.create_students_tab()
            self.create_staff_tab()
        
        self.create_loans_tab()
        self.create_returns_tab()
        self.create_debtors_tab()
        
        if self.user_role in ['admin', 'superadmin']:
            self.create_reports_tab()
            self.create_periodic_reports_tab()
            self.create_donations_tab()
        
        self._build_main_navigation(self._nav_list)
        self._wire_main_nav_scroll(self._nav_list)
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self._nav_canvas.bind(sequence, self._scroll_main_nav, add='+')
        self._refresh_main_nav_scroll()
        self.notebook.bind('<<NotebookTabChanged>>', self._animate_main_tab, add='+')
        self.notebook.bind('<<NotebookTabChanged>>', self._sync_main_navigation, add='+')
        self._sync_main_navigation()

        # Menú deslizante ☰ (reemplaza la antigua barra "Opciones")
        self._build_drawer()
        
        self.root.protocol("WM_DELETE_WINDOW", self.confirm_exit)

        for event in ('<Motion>', '<KeyPress>', '<ButtonPress>'):
            self.root.bind(event, lambda e: self._reset_activity(), add='+')
        
        self.selected_book_id = None
        self.selected_user_id = None
        self.selected_user_name = ""
        self.selected_user_detail = ""
        self.selected_user_sex = ""
        
        self.apply_edit_mode()
        self.root.after(500, self._show_startup_alert)

    def _animate_main_tab(self, event=None):
        """Reveal the selected workspace page with a short, cancelable motion."""
        try:
            selected = self.notebook.select()
            if selected:
                Animations.slide_fade_tab(self.notebook.nametowidget(selected))
        except (tk.TclError, KeyError):
            pass
    
    def _build_main_navigation(self, parent):
        groups = [
            [("📚", "Catálogo", "Registro de Libros"),
             ("🔎", "Explorar", "Búsqueda")],
            [("🎓", "Lectores", "Registro de Alumnos"),
             ("🧑‍🏫", "Equipo", "Registro de Personal"),
             ("⏳", "Por devolver", "Reporte Deudores")],
            [("📥", "Nuevo préstamo", "Crear Préstamo"),
             ("📤", "Registrar devolución", "Gestionar Devolución")],
            [("📦", "Pulso del acervo", "Reporte Mensual de Libros"),
             ("📊", "Tendencias", "Reportes Periódicos"),
             ("🎁", "Aportaciones", "Reporte Donación")],
        ]
        self._nav_buttons = {}
        has_previous_group = False
        for entries in groups:
            found = []
            tabs = self.notebook.tabs()
            tab_sources = getattr(self.notebook, '_libradat_tab_sources', {})
            for icon, label, fragment in entries:
                match = next((tab for tab in tabs
                              if fragment.casefold() in tab_sources.get(
                                  str(tab), self.notebook.tab(tab, 'text')).casefold()), None)
                if match:
                    found.append((icon, label, match))
            if not found:
                continue
            if has_previous_group:
                tk.Frame(parent, bg='#E2E9F4', height=1, width=24).pack(pady=6)
            has_previous_group = True
            for icon, label, tab_id in found:
                btn = tk.Button(parent, text=icon, anchor='center', width=4,
                                font=('Segoe UI Emoji', 17), bg='white', fg='#273B5D',
                                activebackground='#EAF0FF', activeforeground='#1746A2',
                                relief='flat', bd=0, padx=2, pady=5, cursor='hand2',
                                command=lambda target=tab_id: self.notebook.select(target))
                btn.pack(anchor='center', pady=1)
                btn.bind('<Enter>', lambda e, w=btn: self._nav_hover(w, True))
                btn.bind('<Enter>', lambda e, w=btn, name=label: self._show_nav_tooltip(w, name), add='+')
                btn.bind('<Leave>', lambda e, w=btn: (self._nav_hover(w, False), self._hide_nav_tooltip()), add='+')
                self._nav_buttons[tab_id] = (btn, label)

    def _show_nav_tooltip(self, button, label):
        self._hide_nav_tooltip()
        try:
            tip = tk.Toplevel(self.root)
            tip.overrideredirect(True)
            tip.configure(bg='#102B63')
            tk.Label(tip, text=tr(label), font=('Segoe UI', 9, 'bold'),
                     bg='#102B63', fg='white', padx=12, pady=7).pack()
            tip.update_idletasks()
            x = button.winfo_rootx() + button.winfo_width() + 8
            y = button.winfo_rooty() + (button.winfo_height() - tip.winfo_height()) // 2
            tip.geometry(f"+{x}+{y}")
            tip.lift()
            self._nav_tooltip = tip
        except tk.TclError:
            self._nav_tooltip = None

    def _hide_nav_tooltip(self):
        tip = getattr(self, '_nav_tooltip', None)
        self._nav_tooltip = None
        try:
            if tip and tip.winfo_exists():
                tip.destroy()
        except tk.TclError:
            pass

    def _resize_main_nav_canvas(self, event):
        try:
            self._nav_canvas.itemconfigure(self._nav_canvas_window, width=event.width)
            self.root.after_idle(self._refresh_main_nav_scroll)
        except tk.TclError:
            pass

    def _refresh_main_nav_scroll(self, event=None):
        try:
            self._nav_canvas.configure(scrollregion=self._nav_canvas.bbox('all'))
            bbox = self._nav_canvas.bbox('all')
            needs_scroll = bool(bbox and bbox[3] > self._nav_canvas.winfo_height())
            if needs_scroll and not self._nav_scrollbar.winfo_manager():
                self._nav_scrollbar.pack(side='right', fill='y')
            elif not needs_scroll and self._nav_scrollbar.winfo_manager():
                self._nav_scrollbar.pack_forget()
        except tk.TclError:
            pass

    def _scroll_main_nav(self, event):
        delta = getattr(event, 'delta', 0)
        steps = (-1 if delta > 0 else 1) if delta else (-1 if getattr(event, 'num', None) == 4 else 1)
        self._nav_canvas.yview_scroll(steps, 'units')
        return 'break'

    def _wire_main_nav_scroll(self, widget):
        for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            widget.bind(sequence, self._scroll_main_nav, add='+')
        for child in widget.winfo_children():
            self._wire_main_nav_scroll(child)

    @staticmethod
    def _nav_hover(button, active):
        try:
            if button.cget('fg') != '#1746A2':
                button.configure(bg='#F3F6FC' if active else 'white')
        except tk.TclError:
            pass

    def _sync_main_navigation(self, event=None):
        try:
            selected = self.notebook.select()
            original_title = getattr(self.notebook, '_libradat_tab_sources', {}).get(
                str(selected), self.notebook.tab(selected, 'text')).strip()
            display_titles = {tab_id: label for tab_id, (_, label) in self._nav_buttons.items()}
            title = display_titles.get(selected, original_title)
            group_names = {
                'Catálogo': 'ACERVO  /  COLECCIÓN',
                'Explorar': 'ACERVO  /  DESCUBRIMIENTO',
                'Lectores': 'COMUNIDAD  /  LECTORES',
                'Equipo': 'COMUNIDAD  /  EQUIPO',
                'Por devolver': 'CIRCULACIÓN  /  SEGUIMIENTO',
                'Nuevo préstamo': 'CIRCULACIÓN  /  PRÉSTAMOS',
                'Registrar devolución': 'CIRCULACIÓN  /  DEVOLUCIONES',
                'Pulso del acervo': 'ANÁLISIS  /  ACTIVIDAD',
                'Tendencias': 'ANÁLISIS  /  TENDENCIAS',
                'Aportaciones': 'ACERVO  /  APORTACIONES',
            }
            group = 'ESPACIO  /  LIBRADAT'
            for tab_id, (button, label) in self._nav_buttons.items():
                is_active = tab_id == selected
                button.configure(bg='#EAF0FF' if is_active else 'white',
                                 fg='#1746A2' if is_active else '#273B5D',
                                 font=('Segoe UI Emoji', 17, 'bold' if is_active else 'normal'),
                                 relief='flat')
                if is_active:
                    group = group_names.get(label, 'ESPACIO  /  LIBRADAT')
            self._page_group_var.set(tr(group))
            self._page_title_var.set(tr(title))
        except (tk.TclError, AttributeError):
            pass

    # ------------------------------------------------------------------
    # Menú deslizante ☰ (sustituye a la antigua barra "Opciones").
    # Mismos comandos y mismos permisos que tenía el menú anterior.
    # ------------------------------------------------------------------
    DRAWER_WIDTH = 340

    def _drawer_entries(self):
        """[(sección, [(icono, texto, comando, estilo)])]. Estilo: None,
        'danger' (texto rojo) o 'img' (usa el icono de la app como imagen)."""
        is_admin = self.user_role in ['admin', 'superadmin']
        secs = []
        if is_admin:
            secs.append(("TRÁNSITO DE DATOS", [
                ("📥", "Integrar acervo y préstamos", self.import_excel_inventory, None),
                ("📤", "Descargar acervo en Excel", self.export_excel_inventory, None),
                ("📥", "Integrar movimientos desde Excel", self.import_loans_from_excel, None),
                ("📤", "Descargar padrón de lectores", lambda: self.export_table_to_excel('students'), None),
                ("📤", "Descargar directorio del equipo", lambda: self.export_table_to_excel('staff'), None),
                ("📤", "Descargar historial de préstamos", lambda: self.export_table_to_excel('loans'), None),
                ("📥", "Integrar lectores desde Excel", self.import_students_from_excel_wrapper, None),
                ("📥", "Integrar equipo desde Excel", self.import_staff_from_excel, None),
            ]))
            secs.append(("PULSO DE LA BIBLIOTECA", [
                ("🗓️", "Actividad semestral", lambda: self.show_periodic_report('semestral'), None),
                ("📚", "Actividad mensual del acervo", lambda: self.show_periodic_report('mensual'), None),
                ("⚠️", "Seguimiento mensual de préstamos", lambda: self.show_periodic_report('deudores'), None),
                ("📊", "Resumen mensual de títulos", lambda: self.show_periodic_report('libros'), None),
            ]))
            secs.append(("RESGUARDO Y CONEXIONES", [
                ("💾", "Centro de resguardo", self.show_backup_manager, None),
                ("☁️", "Conexión con almacenamiento nube", self.show_cloud_backup_config, None),
                ("📂", "Explorar archivos en Drive", self.open_gdrive_explorer, None),
                ("🕑", "Programar resguardo de informes", self.open_reports_backup_config, None),
            ]))
            secs.append(("REGLAS DEL ACERVO", [
                ("__img__", "Capacidad de colección", self.show_inventory_limit_manager, 'img'),
                ("🎓", "Áreas académicas", self.show_careers_manager, None),
            ]))
            secs.append(("APORTACIONES", [
                ("🎁", "Registrar una aportación", self.open_donations_tab, None),
                ("📄", "Comprobantes de aportación", self.open_donation_history, None),
            ]))
            secs.append(("CONTROL Y SEGURIDAD", [
                ("🔎", "Bitácora de actividad", self.show_audit_log, None),
                ("🗑️", "Borrar datos…", self.reset_database, 'danger'),
            ]))
        sistema = []
        if self.user_role == "superadmin":
            sistema.append(("🛠️", "Asistente de LIBRADAT", self._reopen_wizard, None))
        sistema.append(("ℹ️", "Identidad de LIBRADAT", self.show_about, None))
        sistema.append(("🚪", "Cerrar LIBRADAT", self.confirm_exit, None))
        secs.append(("ESPACIO LIBRADAT", sistema))
        return secs

    def _build_drawer(self):
        W = self.DRAWER_WIDTH
        self._drawer_open = False
        self._drawer_x = -W
        self._drawer_anim_id = None
        self._menu_icon_img = get_icon_image(16) if self.user_role in ['admin', 'superadmin'] else None

        d = tk.Frame(self.root, bg=UI_BG, highlightthickness=1, highlightbackground=UI_BORDO_DARK)
        self._drawer = d

        head = tk.Frame(d, bg=UI_BORDO, height=64)
        head.pack(fill='x')
        head.pack_propagate(False)
        tk.Label(head, text="☰  Centro de herramientas", font=('Arial', 15, 'bold'),
                 bg=UI_BORDO, fg=UI_BG).pack(side='left', padx=16)
        tk.Button(head, text="✕", font=('Arial', 13, 'bold'), bg=UI_BORDO, fg=UI_BG,
                  bd=0, activebackground=UI_ACCENT, activeforeground='white',
                  cursor='hand2', command=self.close_drawer).pack(side='right', padx=12)

        role_icon = "👑" if self.user_role == 'superadmin' else "⚙️" if self.user_role == 'admin' else "👤"
        role_text = "SuperAdmin" if self.user_role == 'superadmin' else "Administrador" if self.user_role == 'admin' else "Usuario"
        tk.Label(d, text=f"{role_icon} {self.current_user}  ·  {role_text}", font=('Arial', 9),
                 bg=UI_BORDO_DARK, fg='#DBE7FF', anchor='w', padx=16, pady=5).pack(fill='x')
        tk.Label(d, text=f"Libradat v{APP_VERSION}", font=('Arial', 8),
                 bg=UI_BG, fg=UI_GRAY, anchor='w', padx=16, pady=6).pack(side='bottom', fill='x')

        body = tk.Frame(d, bg=UI_BG)
        body.pack(fill='both', expand=True)
        canvas = tk.Canvas(body, bg=UI_BG, highlightthickness=0, bd=0)
        sb = tk.Scrollbar(body, orient='vertical', command=canvas.yview, width=10, bd=0,
                          highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF',
                          activebackground=UI_BORDO)
        inner = tk.Frame(canvas, bg=UI_BG)
        win = canvas.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(win, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')

        def _wheel(e):
            if getattr(e, 'num', None) == 4:
                step = -1
            elif getattr(e, 'num', None) == 5:
                step = 1
            else:
                step = -1 if e.delta > 0 else 1
            canvas.yview_scroll(step, 'units')
            return 'break'

        def _wire(w):
            w.bind('<MouseWheel>', _wheel)
            w.bind('<Button-4>', _wheel)
            w.bind('<Button-5>', _wheel)

        for w in (d, canvas, inner):
            _wire(w)

        for title, items in self._drawer_entries():
            sec = tk.Label(inner, text=title, font=('Arial', 8, 'bold'), fg=UI_GOLD, bg=UI_BG,
                           anchor='w', padx=18)
            sec.pack(fill='x', pady=(14, 2))
            _wire(sec)
            line = tk.Frame(inner, bg='#DBE7FF', height=1)
            line.pack(fill='x', padx=14)
            for icon, label, cmd, style in items:
                fg = UI_RED if style == 'danger' else UI_TEXT
                if style == 'img' and self._menu_icon_img:
                    row = tk.Label(inner, image=self._menu_icon_img, text="   " + label,
                                   compound='left')
                else:
                    shown = "" if icon == '__img__' else f"{icon}   "
                    row = tk.Label(inner, text=f"{shown}{label}")
                row.config(font=('Arial', 10), fg=fg, bg=UI_BG, anchor='w',
                           padx=18, pady=7, cursor='hand2')
                row.pack(fill='x')
                row.bind('<Enter>', lambda e, r=row: r.config(bg='#EAF0FF'))
                row.bind('<Leave>', lambda e, r=row: r.config(bg=UI_BG))
                row.bind('<Button-1>', lambda e, c=cmd: self._drawer_run(c))
                _wire(row)
        tk.Frame(inner, bg=UI_BG, height=12).pack(fill='x')

        # Cerrar con Escape o al hacer clic fuera (se enlaza una sola vez).
        if not getattr(self, '_drawer_bound', False):
            self._drawer_bound = True
            self.root.bind('<Escape>', lambda e: self.close_drawer(), add='+')
            self.root.bind('<Button-1>', self._on_root_click_for_drawer, add='+')

    def _on_root_click_for_drawer(self, event):
        if not getattr(self, '_drawer_open', False):
            return
        try:
            path = str(event.widget)
            d = str(self._drawer)
            btn = str(getattr(self, '_hamburger_btn', ''))
        except Exception:
            return
        if path == d or path.startswith(d + '.') or path == btn:
            return
        self.close_drawer()

    def _drawer_run(self, cmd):
        """Hide the drawer before opening a view; avoid overlapping modal work."""
        if getattr(self, '_drawer_action_pending', False):
            return
        self._drawer_action_pending = True
        try:
            if self._drawer_anim_id:
                self.root.after_cancel(self._drawer_anim_id)
        except Exception:
            pass
        self._drawer_anim_id = None
        self._drawer_open = False
        self._drawer_x = -self.DRAWER_WIDTH
        drawer = getattr(self, '_drawer', None)
        if drawer is not None:
            drawer.place_forget()

        def run_action():
            try:
                cmd()
            finally:
                self._drawer_action_pending = False
        self.root.after_idle(run_action)

    def toggle_drawer(self):
        if getattr(self, '_drawer_open', False):
            self.close_drawer()
        else:
            self.open_drawer()

    def open_drawer(self):
        d = getattr(self, '_drawer', None)
        if d is None or getattr(self, '_drawer_open', False) or getattr(self, '_drawer_action_pending', False):
            return
        try:
            if self._drawer_anim_id:
                self.root.after_cancel(self._drawer_anim_id)
        except Exception:
            pass
        self._drawer_anim_id = None
        self._drawer_open = True
        self._drawer_x = 0
        d.place(x=0, y=0, width=self.DRAWER_WIDTH, relheight=1.0)
        d.lift()

    def close_drawer(self):
        d = getattr(self, '_drawer', None)
        if d is None or not getattr(self, '_drawer_open', False):
            return
        try:
            if self._drawer_anim_id:
                self.root.after_cancel(self._drawer_anim_id)
        except Exception:
            pass
        self._drawer_anim_id = None
        self._drawer_open = False
        self._drawer_x = -self.DRAWER_WIDTH
        d.place_forget()

    def show_inventory_limit_manager(self):
        """Diálogo para configurar el límite de inventario: modo 'fijo'
        (el acervo no debe superar cierta cantidad de ejemplares, ej. 8577)
        o 'variable' (sin límite). Al superar el límite fijo, el sistema
        SOLO advierte y sugiere sustitución; nunca bloquea altas/ediciones/
        importaciones."""
        if not self.require_admin():
            return

        cfg = load_config()

        dialog = tk.Toplevel(self.root)
        dialog.title("Límite de Inventario")
        dialog.geometry("560x420")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')
        dialog.resizable(False, False)

        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() - 560) // 2
        y = (dialog.winfo_screenheight() - 420) // 2
        dialog.geometry(f"+{x}+{y}")

        header = tk.Frame(dialog, bg='#1746A2', height=60)
        header.pack(fill='x')
        header.pack_propagate(False)
        header_row = tk.Frame(header, bg='#1746A2')
        header_row.pack(expand=True)
        self._inv_limit_icon_img = get_icon_image(22)
        if self._inv_limit_icon_img:
            tk.Label(header_row, image=self._inv_limit_icon_img, bg='#1746A2').pack(side='left', padx=(0, 8))
        tk.Label(header_row, text="Límite de Inventario",
                 font=('Arial', 14, 'bold'), bg='#1746A2', fg='#F3F6FC').pack(side='left')
        Animations.fade_in_window(dialog)

        content = tk.Frame(dialog, bg='#F3F6FC')
        content.pack(fill='both', expand=True, padx=20, pady=15)

        total_actual = self.db.get_total_ejemplares()
        tk.Label(content, text=f"📦 Total de ejemplares actualmente en el acervo: {total_actual}",
                 font=('Arial', 10, 'bold'), bg='#F3F6FC', fg='#15264B').pack(anchor='w', pady=(0, 12))

        tk.Label(content,
                 text="Modo 'Fijo': el acervo tiene una cantidad máxima de ejemplares definida.\n"
                      "Al superarla en una alta, edición o importación, el sistema SOLO advierte "
                      "y sugiere qué libro antiguo (por año de impresión) podría sustituirse; "
                      "nunca bloquea la operación.\n\n"
                      "Modo 'Variable': no se aplica ningún límite.",
                 justify='left', wraplength=500, font=('Arial', 9),
                 bg='#F3F6FC', fg='#15264B').pack(anchor='w', pady=(0, 15))

        modo_var = tk.StringVar(value=cfg.get("inventory_limit_mode", "variable"))

        modo_frame = tk.Frame(content, bg='#F3F6FC')
        modo_frame.pack(fill='x', pady=(0, 10))
        tk.Radiobutton(modo_frame, text="Fijo", variable=modo_var, value="fijo",
                        bg='#F3F6FC', font=('Arial', 10, 'bold'),
                        command=lambda: _toggle_valor()).pack(side='left', padx=(0, 20))
        tk.Radiobutton(modo_frame, text="Variable (sin límite)", variable=modo_var, value="variable",
                        bg='#F3F6FC', font=('Arial', 10, 'bold'),
                        command=lambda: _toggle_valor()).pack(side='left')

        valor_frame = tk.Frame(content, bg='#F3F6FC')
        valor_frame.pack(fill='x', pady=(0, 10))
        tk.Label(valor_frame, text="Cantidad fija de ejemplares:",
                 font=('Arial', 10), bg='#F3F6FC').pack(side='left', padx=(0, 8))
        valor_entry = ttk.Entry(valor_frame, width=12)
        valor_entry.pack(side='left')
        valor_actual = cfg.get("inventory_limit_value", 0)
        valor_entry.insert(0, str(valor_actual) if valor_actual else "")

        def _toggle_valor():
            if modo_var.get() == "fijo":
                valor_entry.config(state='normal')
            else:
                valor_entry.config(state='disabled')
        _toggle_valor()

        def _guardar():
            modo = modo_var.get()
            if modo == "fijo":
                val_raw = valor_entry.get().strip()
                try:
                    val = int(val_raw)
                    if val <= 0:
                        raise ValueError
                except (ValueError, TypeError):
                    messagebox.showerror("Error", "Ingresa una cantidad fija válida (entero mayor a 0)", parent=dialog)
                    return
            else:
                val = 0

            nueva_cfg = load_config()
            nueva_cfg["inventory_limit_mode"] = modo
            nueva_cfg["inventory_limit_value"] = val
            save_config(nueva_cfg)

            audit("LIMITE_INVENTARIO_MODIFICADO", self.current_user,
                  f"El límite de inventario se configuró en modo '{modo}'" +
                  (f" con {val} ejemplares." if modo == "fijo" else " (sin límite)."))

            messagebox.showinfo("Guardado", "Configuración de límite de inventario actualizada.", parent=dialog)
            dialog.destroy()

        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(fill='x', padx=20, pady=15)
        tk.Button(btn_frame, text="Guardar", bg='#1746A2', fg='white', bd=0, padx=16, pady=6,
                  activebackground='#2563C2', cursor='hand2', command=_guardar).pack(side='left', padx=5)
        tk.Button(btn_frame, text="Cancelar", bg='#9e9e9e', fg='white', bd=0, padx=16, pady=6,
                  cursor='hand2', command=dialog.destroy).pack(side='left', padx=5)

    def show_backup_manager(self):
        """Muestra el gestor de respaldos automáticos"""
        if not self.require_admin():
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Gestor de Respaldos Automáticos")
        dialog.geometry("1100x650")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')
        
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() - 900) // 2
        y = (dialog.winfo_screenheight() - 550) // 2
        dialog.geometry(f"+{x}+{y}")
        
                
        header = tk.Frame(dialog, bg='#1746A2', height=60)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="💾 Gestor de Respaldos Automáticos", 
                font=('Arial', 14, 'bold'), bg='#1746A2', fg='#F3F6FC').pack(expand=True)
        
                                             
        status_frame = tk.Frame(dialog, bg='#F3F6FC')
        status_frame.pack(fill='x', padx=20, pady=15)
        
        _cfg = load_config()
        _dest = _cfg.get('backup_destination', 'local')
        _dest_label = {'local': '💻 Solo Local', 'nube': '☁️ Solo Nube (Google Drive)', 'ambos': '💻+☁️ Local y Nube'}.get(_dest, _dest)
        _cloud_status = ""
        if _dest in ('nube', 'ambos'):
            if self.gdrive_manager.is_connected():
                _cloud_status = f"\n☁️ Google Drive conectado: {self.gdrive_manager.account_email}"
            else:
                _cloud_status = "\n⚠️ Google Drive NO conectado — los respaldos programados solo se guardan localmente hasta reconectar"

        status_text = "✅ Respaldo automático activo\n" \
                      f"🎯 Destino configurado: {_dest_label}{_cloud_status}\n" \
                      f"📁 Directorio local: {AUTO_BACKUPS_PATH}\n" \
                      f"🕐 Programado: Diario a las 2:00 AM y cada 6 horas"
        tk.Label(status_frame, text=status_text, justify='left', 
                font=('Arial', 10), bg='#F3F6FC', fg='#15264B').pack(anchor='w')
        
                            
        list_frame = tk.Frame(dialog, bg='#F3F6FC')
        list_frame.pack(fill='both', expand=True, padx=20, pady=5)
        
        tk.Label(list_frame, text="📋 Respaldos disponibles:", 
                font=('Arial', 11, 'bold'), bg='#F3F6FC', fg='#15264B').pack(anchor='w', pady=(0, 5))
        
        cols = ('Archivo', 'Fecha', 'Tamaño')
        tree = ttk.Treeview(list_frame, columns=cols, show='headings', height=12)
        col_widths = [280, 200, 100]
        for col, w in zip(cols, col_widths):
            tree.heading(col, text=col)
            tree.column(col, width=w)
        tree.pack(fill='both', expand=True)
        
        scroll = tk.Scrollbar(list_frame, orient='vertical', command=tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.pack(side='right', fill='y')
        tree.configure(yscrollcommand=scroll.set)
        
                                   
        backups = self.auto_backup_manager.get_backup_list()
        for backup in backups:
            size = os.path.getsize(backup['path'])
            size_str = f"{size / 1024:.1f} KB" if size < 1024*1024 else f"{size / (1024*1024):.1f} MB"
            tree.insert('', 'end', values=(backup['name'], backup['date'], size_str))
        
                 
        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(fill='x', padx=20, pady=15)
        
        def refresh_backups():
            for row in tree.get_children():
                tree.delete(row)
            for backup in self.auto_backup_manager.get_backup_list():
                size = os.path.getsize(backup['path'])
                size_str = f"{size / 1024:.1f} KB" if size < 1024*1024 else f"{size / (1024*1024):.1f} MB"
                tree.insert('', 'end', values=(backup['name'], backup['date'], size_str))
        
        def restore_selected():
            sel = tree.selection()
            if not sel:
                messagebox.showerror("Error", "Seleccione un respaldo para restaurar", parent=dialog)
                return
            item = tree.item(sel[0])
            backup_name = item['values'][0]
            
            if not messagebox.askyesno("Confirmar restauración", 
                f"⚠️ ¿Restaurar el respaldo '{backup_name}'?\n\n"
                "Esto reemplazará la base de datos actual.\n"
                "Se creará un respaldo de seguridad antes de continuar.",
                parent=dialog):
                return
            
            success, msg = self.auto_backup_manager.restore_backup(backup_name)
            if success:
                messagebox.showinfo("Éxito", msg, parent=dialog)
                                
                self.refresh_books()
                if hasattr(self, 'refresh_students'):
                    self.refresh_students()
                if hasattr(self, 'refresh_staff'):
                    self.refresh_staff()
                self.refresh_active_loans()
                if hasattr(self, 'refresh_debtors'):
                    self.refresh_debtors()
                refresh_backups()
            else:
                messagebox.showerror("Error", msg, parent=dialog)
        
        tk.Button(btn_frame, text="🔄 Actualizar", font=('Arial', 10),
                 bg='#3498db', fg='white', bd=0, padx=15, pady=5,
                 activebackground='#2980b9', cursor='hand2',
                 command=refresh_backups).pack(side='left', padx=5)
        
        tk.Button(btn_frame, text="📥 Restaurar Seleccionado", font=('Arial', 10, 'bold'),
                 bg='#e67e22', fg='white', bd=0, padx=15, pady=5,
                 activebackground='#d35400', cursor='hand2',
                 command=restore_selected).pack(side='left', padx=5)
        
        tk.Button(btn_frame, text="📁 Abrir Carpeta", font=('Arial', 10),
                 bg='#27ae60', fg='white', bd=0, padx=15, pady=5,
                 activebackground='#229954', cursor='hand2',
                 command=lambda: os.startfile(AUTO_BACKUPS_PATH) if platform.system() == 'Windows' else None).pack(side='left', padx=5)
        
        tk.Button(btn_frame, text="🔴 Respaldar Ahora", font=('Arial', 10, 'bold'),
                 bg='#c0392b', fg='white', bd=0, padx=15, pady=5,
                 activebackground='#922b21', cursor='hand2',
                 command=lambda: self._manual_backup(refresh_backups, dialog)).pack(side='left', padx=5)

        tk.Button(btn_frame, text="☁️ Config. Nube", font=('Arial', 10, 'bold'),
                 bg='#2980b9', fg='white', bd=0, padx=15, pady=5,
                 activebackground='#1f618d', cursor='hand2',
                 command=lambda: (dialog.destroy(), self.show_cloud_backup_config())).pack(side='left', padx=5)
        
        tk.Button(btn_frame, text="Cerrar", font=('Arial', 10),
                 bg='#7f8c8d', fg='white', bd=0, padx=15, pady=5,
                 activebackground='#95a5a6', cursor='hand2',
                 command=dialog.destroy).pack(side='right', padx=5)
    
    def _manual_backup(self, refresh_callback, parent):
        """Realiza un respaldo manual inmediato"""
        if self.auto_backup_manager._create_backup():
            messagebox.showinfo("Éxito", "Respaldo manual creado exitosamente.", parent=parent)
            refresh_callback()
        else:
            messagebox.showerror("Error", "No se pudo crear el respaldo.", parent=parent)

    def open_gdrive_explorer(self):
        if not self.require_admin():
            return
        if not self.gdrive_manager.is_connected():
            if not self.gdrive_manager.load_saved_session():
                messagebox.showwarning(
                    "Sin conexión",
                    "Conecta primero tu cuenta de Google Drive desde\n"
                    "☰ Menú > Configurar Respaldo en la Nube.",
                    parent=self.root
                )
                return
        GDriveExplorerWindow(self.root, self.gdrive_manager, app_ref=self)

    def open_reports_backup_config(self):
        if not self.require_admin():
            return
        if not hasattr(self, 'reports_backup_manager'):
            messagebox.showwarning(
                "No disponible",
                "El respaldo automático de reportes aún no está inicializado.",
                parent=self.root
            )
            return
        ReportsBackupConfigWindow(self.root, self.reports_backup_manager, self.gdrive_manager)

    def refresh_books_table(self):
        try:
            if hasattr(self, 'load_books'):
                self.load_books()
            elif hasattr(self, 'refresh_books'):
                self.refresh_books()
        except Exception:
            pass

    def show_cloud_backup_config(self):
        """Diálogo para conectar/desconectar Google Drive y elegir dónde
        se guardan los respaldos automáticos: solo local, solo nube, o
        ambos a la vez."""
        if not self.require_admin():
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Configurar Respaldo en la Nube")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')
        sw, sh = dialog.winfo_screenwidth(), dialog.winfo_screenheight()
        width, height = min(940, max(640, sw - 48)), min(820, max(520, sh - 72))
        dialog.geometry(f"{width}x{height}+{(sw-width)//2}+{(sh-height)//2}")
        dialog.minsize(min(640, width), min(520, height))
        dialog.resizable(True, True)

        header = tk.Frame(dialog, bg='#102B63', height=66)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="Almacenamiento y respaldo automático",
                 font=('Segoe UI', 15, 'bold'), bg='#102B63', fg='white').pack(side='left', padx=24, pady=14)

        viewport = tk.Frame(dialog, bg='#F3F6FC')
        viewport.pack(fill='both', expand=True, padx=(18, 6), pady=(12, 8))
        canvas = tk.Canvas(viewport, bg='#F3F6FC', highlightthickness=0)
        scroll = ttk.Scrollbar(viewport, orient='vertical', command=canvas.yview)
        body = tk.Frame(canvas, bg='#F3F6FC')
        body_window = canvas.create_window((0, 0), window=body, anchor='nw')
        body.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(body_window, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')

        def _backup_wheel(event):
            delta = getattr(event, 'delta', 0)
            steps = (-1 if delta > 0 else 1) if delta else (-1 if getattr(event, 'num', None) == 4 else 1)
            canvas.yview_scroll(steps, 'units')
            return 'break'

        def _bind_backup_wheel(widget):
            for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                widget.bind(sequence, _backup_wheel, add='+')
            for child in widget.winfo_children():
                _bind_backup_wheel(child)

                                    
        conn_card = tk.Frame(body, bg='#ffffff', relief='solid', bd=1)
        conn_card.pack(fill='x', pady=(0, 15))
        conn_inner = tk.Frame(conn_card, bg='#ffffff')
        conn_inner.pack(fill='x', padx=15, pady=12)

        status_label = tk.Label(conn_inner, text="", font=('Segoe UI', 10, 'bold'),
                                 bg='#ffffff', justify='left', anchor='w')
        status_label.pack(fill='x')

        def _refresh_status():
            if not GDRIVE_LIBS_OK:
                status_label.config(
                    text="⚠️ Faltan librerías de Google Drive en esta instalación.\n"
                         "Instala: pip install google-auth-oauthlib google-api-python-client",
                    fg='#e67e22')
                connect_btn.config(state='disabled')
                disconnect_btn.config(state='disabled')
            elif not self.gdrive_manager.client_secret_available():
                status_label.config(
                    text="⚠️ " + tr("El archivo local de credenciales OAuth de Google no está configurado.") + "\n"
                         + tr("Coloca un cliente OAuth de escritorio en los datos locales de LIBRADAT."),
                    fg='#e67e22')
                connect_btn.config(state='disabled')
                disconnect_btn.config(state='disabled')
            elif self.gdrive_manager.is_connected():
                status_label.config(
                    text=f"✅ Conectado como: {self.gdrive_manager.account_email}\n"
                         f"📁 Carpeta en Drive: {GDRIVE_FOLDER_NAME}",
                    fg='#27ae60')
                connect_btn.config(state='disabled')
                disconnect_btn.config(state='normal')
            else:
                status_label.config(text="⛔ No conectado a Google Drive", fg='#c0392b')
                connect_btn.config(state='normal')
                disconnect_btn.config(state='disabled')

        def _do_connect():
            connect_btn.config(state='disabled', text="Conectando...")
            dialog.update_idletasks()
            success, msg = self.gdrive_manager.connect_interactive()
            if success:
                messagebox.showinfo("Google Drive", msg, parent=dialog)
                                                                        
                                                                     
                                                        
                try:
                    self.auto_backup_manager.retry_pending_cloud_uploads()
                except Exception:
                    pass
            else:
                messagebox.showerror("Error de conexión", msg, parent=dialog)
            connect_btn.config(text="🔗 Conectar cuenta de Google")
            _refresh_status()

        def _do_disconnect():
            if not messagebox.askyesno(
                "Desconectar",
                "¿Desvincular la cuenta de Google Drive de este equipo?\n\n"
                "Esto también revocará el acceso del lado de Google (no solo "
                "se borra localmente). Los respaldos ya subidos NO se "
                "borrarán de Drive, pero los próximos respaldos programados "
                "no podrán subirse hasta conectar de nuevo.",
                parent=dialog
            ):
                return
            revoked_ok, msg = self.gdrive_manager.disconnect()
            if revoked_ok:
                messagebox.showinfo("Desconectado", msg, parent=dialog)
            else:
                                                                          
                                                                    
                                                                    
                                                                      
                messagebox.showwarning("Desconectado con aviso", msg, parent=dialog)
            _refresh_status()

        btn_row = tk.Frame(conn_inner, bg='#ffffff')
        btn_row.pack(fill='x', pady=(10, 0))
        connect_btn = tk.Button(btn_row, text="🔗 Conectar cuenta de Google", font=('Segoe UI', 9, 'bold'),
                                bg='#3498db', fg='white', bd=0, padx=12, pady=6,
                                activebackground='#2980b9', cursor='hand2', command=_do_connect)
        connect_btn.pack(side='left', padx=(0, 6))
        disconnect_btn = tk.Button(btn_row, text="🔌 Desconectar", font=('Segoe UI', 9),
                                   bg='#7f8c8d', fg='white', bd=0, padx=12, pady=6,
                                   activebackground='#95a5a6', cursor='hand2', command=_do_disconnect)
        disconnect_btn.pack(side='left', padx=(0, 6))

                                     
        tk.Label(body, text="Recordatorio de 'Subir reportes' al salir",
                 font=('Segoe UI', 10, 'bold'), bg='#F3F6FC', fg='#15264B',
                 anchor='w').pack(fill='x', pady=(15, 4))

        reminder_status = tk.Label(body, font=('Segoe UI', 8, 'italic'), bg='#F3F6FC',
                                    fg='#7f8c8d', anchor='w', justify='left', wraplength=max(380, width - 120))
        reminder_status.pack(fill='x')

        def _refresh_reminder_status():
            if self.app_cfg.get('skip_upload_reports_prompt'):
                reminder_status.config(
                    text="Este recordatorio está DESACTIVADO (elegiste 'No volver a "
                         "preguntar'). Actualmente, al salir se usará automáticamente "
                         "tu última respuesta sin preguntar.")
                reactivar_btn.config(state='normal')
            else:
                reminder_status.config(
                    text="Este recordatorio está activo: se te preguntará si quieres "
                         "subir los reportes cada vez que salgas (solo si hay una "
                         "cuenta de Google Drive conectada).")
                reactivar_btn.config(state='disabled')

        def _reactivar_recordatorio():
            self.app_cfg['skip_upload_reports_prompt'] = False
            try:
                save_config(self.app_cfg)
            except Exception:
                pass
            _refresh_reminder_status()
            messagebox.showinfo("Recordatorio reactivado",
                                 "Se te volverá a preguntar antes de salir.", parent=dialog)

        reactivar_btn = tk.Button(body, text="🔔 Reactivar recordatorio", font=('Segoe UI', 9),
                                  bg='#e67e22', fg='white', bd=0, padx=10, pady=5,
                                  activebackground='#d35400', cursor='hand2',
                                  command=_reactivar_recordatorio)
        reactivar_btn.pack(anchor='w', pady=(6, 0))
        _refresh_reminder_status()

                                     
        tk.Label(body, text="¿Dónde guardar los respaldos automáticos?",
                 font=('Segoe UI', 10, 'bold'), bg='#F3F6FC', fg='#15264B',
                 anchor='w').pack(fill='x', pady=(5, 8))

        cfg = load_config()
        dest_var = tk.StringVar(value=cfg.get('backup_destination', 'local'))

        options = [
            ('local', "💻 Solo Local", "Se guardan únicamente en este equipo, como hasta ahora."),
            ('nube',  "☁️ Solo Nube", "Se suben solo a Google Drive (requiere conexión activa)."),
            ('ambos', "💻 + ☁️ Ambos", "Se guarda copia local Y se sube a Drive en cada respaldo. Si falla internet, se reintenta en la siguiente corrida sin perder el respaldo local."),
        ]
        for value, label, desc in options:
            opt_frame = tk.Frame(body, bg='#F3F6FC')
            opt_frame.pack(fill='x', pady=3)
            rb = tk.Radiobutton(opt_frame, text=label, variable=dest_var, value=value,
                                bg='#F3F6FC', fg='#15264B', selectcolor='#ffffff',
                                font=('Segoe UI', 10, 'bold'), anchor='w')
            rb.pack(anchor='w')
            tk.Label(opt_frame, text=desc, font=('Segoe UI', 8), bg='#F3F6FC',
                     fg='#7f8c8d', anchor='w', wraplength=max(380, width - 120), justify='left').pack(anchor='w', padx=(24, 0))

        note = tk.Label(body,
                        text="Nota: si eliges 'Solo Nube' o 'Ambos' sin tener Google Drive\n"
                             "conectado, los respaldos programados se conservan localmente\n"
                             "hasta que vuelvas a conectar la cuenta.",
                        font=('Segoe UI', 8, 'italic'), bg='#F3F6FC', fg='#7f8c8d',
                        justify='left', anchor='w')
        note.pack(fill='x', pady=(10, 0))

        def _save_destination():
            new_dest = dest_var.get()
            if new_dest in ('nube', 'ambos') and not self.gdrive_manager.is_connected():
                if not messagebox.askyesno(
                    "Sin conexión a Drive",
                    "No hay una cuenta de Google Drive conectada todavía.\n\n"
                    "Puedes guardar esta preferencia igual; los respaldos se "
                    "quedarán en espera local hasta que conectes la cuenta. "
                    "¿Guardar de todas formas?",
                    parent=dialog
                ):
                    return
            cfg2 = load_config()
            cfg2['backup_destination'] = new_dest
            save_config(cfg2)
            audit("BACKUP_DESTINO_CAMBIADO", self.current_user or "system",
                  f"Destino de respaldo automático cambiado a '{new_dest}'")
            messagebox.showinfo("Guardado", "Preferencia de respaldo actualizada.", parent=dialog)
            dialog.destroy()

        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(fill='x', side='bottom', padx=18, pady=(0, 14))
        tk.Button(btn_frame, text="💾 Guardar preferencia", font=('Segoe UI', 10, 'bold'),
                 bg='#27ae60', fg='white', bd=0, padx=15, pady=7,
                 activebackground='#229954', cursor='hand2',
                 command=_save_destination).pack(side='left', fill='x', expand=True, padx=(0, 5))
        tk.Button(btn_frame, text="Cerrar", font=('Segoe UI', 10),
                 bg='#7f8c8d', fg='white', bd=0, padx=15, pady=7,
                 activebackground='#95a5a6', cursor='hand2',
                 command=dialog.destroy).pack(side='left', fill='x', expand=True, padx=(5, 0))

        _bind_backup_wheel(body)
        canvas.bind('<MouseWheel>', _backup_wheel, add='+')
        canvas.bind('<Button-4>', _backup_wheel, add='+')
        canvas.bind('<Button-5>', _backup_wheel, add='+')
        canvas.configure(scrollregion=canvas.bbox('all'))
        _refresh_status()

    def _show_startup_alert(self):
        try:
            overdue = self.db.get_overdue_loans()
            today_str = datetime.now().strftime("%Y-%m-%d")
            active_loans = self.db.get_active_loans()
            today_due = []
            for l in active_loans:
                try:
                    if l[8] == today_str:
                        today_due.append(l)
                except (IndexError, TypeError):
                    continue
            if overdue or today_due:
                lines = []
                if overdue:
                    lines.append(f"⚠️  {len(overdue)} préstamo(s) VENCIDO(S) pendiente(s) de devolución.")
                if today_due:
                    lines.append(f"📅  {len(today_due)} préstamo(s) vence(n) HOY.")
                lines.append("\nRevise la pestaña ⚠️ Gestionar Devolución.")
                messagebox.showwarning(
                    "Alertas del sistema",
                    "\n".join(lines)
                )
        except Exception as e:
            print(f"Error en _show_startup_alert: {e}")

    def export_table_to_excel(self, table):
        if not self.require_admin():
            return
        
        file_names = {
            'students': 'alumnos',
            'staff': 'personal',
            'loans': 'prestamos'
        }
        drive_categories = {
            'students': 'alumnos_manual',
            'staff': 'personal_manual',
            'loans': 'prestamos',
        }
        
        nombre_archivo = file_names.get(table, table)
        if not self.confirm_export_allowed(nombre_archivo):
            return

        subir_a_drive = False
        if getattr(self, 'gdrive_manager', None) and self.gdrive_manager.is_connected():
            subir_a_drive = messagebox.askyesno(
                "Google Drive",
                f"¿También quieres subir este archivo a la carpeta de Google Drive "
                f"configurada para '{nombre_archivo}'?"
            )

        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx")],
            initialfile=f"{nombre_archivo}_{datetime.now().strftime('%Y-%m-%d')}.xlsx",
            title=f"Exportar {table} a Excel"
        )
        if filepath:
            try:
                exportadores_en_espanol = {
                    'students': self.db.export_students_to_excel,
                    'staff': self.db.export_staff_to_excel,
                    'loans': self.db.export_loans_to_excel,
                }
                exportar = exportadores_en_espanol.get(table)
                if exportar:
                    exportar(filepath)
                else:
                    self.db.export_to_excel(table, filepath)

                drive_msg = ""
                if subir_a_drive:
                    rm = getattr(self, 'reports_backup_manager', None)
                    if rm is None:
                        drive_msg = "\n\n⚠️ No se pudo subir a Drive: el respaldo de reportes no está inicializado."
                    else:
                        try:
                            ok, err = rm._upload_to_gdrive_folder(filepath, drive_categories.get(table, table))
                            drive_msg = "\n\n☁️ Subido a Google Drive." if ok else f"\n\n⚠️ No se pudo subir a Drive: {err}"
                        except Exception as e:
                            drive_msg = f"\n\n⚠️ No se pudo subir a Drive: {e}"

                messagebox.showinfo("Éxito", f"Datos exportados a:\n{filepath}{drive_msg}")
                audit("EXPORTACION_MANUAL", self.current_user,
                      f"El usuario '{self.current_user}' exportó '{nombre_archivo}' a Excel. Ruta: {filepath}."
                      f"{' Subido a Drive.' if subir_a_drive and 'Subido' in drive_msg else ''}")
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo exportar: {e}")
    
    def import_students_from_excel_wrapper(self):
        if not self.require_admin():
            return
        filepath = filedialog.askopenfilename(
            filetypes=[("Excel files", "*.xlsx"), ("Excel files", "*.xls")],
            title="Importar Alumnos desde Excel"
        )
        if filepath:
            try:
                count, errors = self.db.import_students_from_excel(filepath)
                
                if count > 0:
                    messagebox.showinfo("Éxito", f"Se importaron {count} alumnos.\n{len(errors)} errores.")
                else:
                    messagebox.showwarning("Advertencia", "No se importaron alumnos")
                
                if errors:
                    error_msg = "Errores encontrados:\n" + "\n".join(errors[:10])
                    if len(errors) > 10:
                        error_msg += f"\n... y {len(errors)-10} más"
                    messagebox.showwarning("Detalles de importación", error_msg)
                
                self.refresh_students()
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo importar: {e}")
    
    def import_staff_from_excel(self):
        if not self.require_admin():
            return
        
        filepath = filedialog.askopenfilename(
            filetypes=[("Excel files", "*.xlsx"), ("Excel files", "*.xls")],
            title="Importar Personal desde Excel"
        )
        if filepath:
            try:
                count, errors = self.db.import_staff_from_excel(filepath)
                
                if count > 0:
                    messagebox.showinfo("Éxito", f"Se importaron {count} registros.\n{len(errors)} errores.")
                else:
                    messagebox.showwarning("Advertencia", "No se importaron registros")
                
                if errors:
                    error_msg = "Errores:\n" + "\n".join(errors[:10])
                    if len(errors) > 10:
                        error_msg += f"\n... y {len(errors)-10} más"
                    messagebox.showwarning("Detalles", error_msg)
                
                self.refresh_staff()
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo importar: {e}")
    
    def toggle_edit_mode(self):
        if self.user_role not in ['admin', 'superadmin']:
            return

        if self.edit_mode:
            if messagebox.askyesno("Confirmar", "¿Desactivar modo edición?"):
                self.edit_mode = False
                self.apply_edit_mode()
                messagebox.showinfo("Modo Lectura", "Modo de solo lectura activado")
        else:
            self._show_edit_password_dialog()
    
    def _show_edit_password_dialog(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Verificar identidad")
        dlg.geometry("380x200")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.configure(bg='#F3F6FC')
        dlg.update_idletasks()
        x = (dlg.winfo_screenwidth() - 380) // 2
        y = (dlg.winfo_screenheight() - 200) // 2
        dlg.geometry(f"+{x}+{y}")

        hdr = tk.Frame(dlg, bg='#1746A2', height=50)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="🔐 Activar Modo Edición",
                 font=('Arial', 12, 'bold'), bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        body = tk.Frame(dlg, bg='#F3F6FC')
        body.pack(fill='both', expand=True, padx=25, pady=15)

        tk.Label(body, text=f"Contraseña de {self.current_user}:",
                 font=('Arial', 10), bg='#F3F6FC', fg='#15264B', anchor='w').pack(fill='x')
        _ep_frame = tk.Frame(body, bg='#F3F6FC')
        _ep_frame.pack(fill='x', pady=(5, 12))
        pwd_entry = tk.Entry(_ep_frame, show='*', font=('Arial', 11), relief='solid', bd=1)
        pwd_entry.pack(side='left', fill='x', expand=True, ipady=5)
        _epv = [False]
        def _toggle_ep():
            _epv[0] = not _epv[0]
            pwd_entry.config(show='' if _epv[0] else '*')
            _epeye.config(text='🙈' if _epv[0] else '👁')
        _epeye = tk.Button(_ep_frame, text='👁', font=('Arial', 11), bd=0,
                           bg='#DBE7FF', fg='#1746A2', activebackground='#C7D8FF',
                           cursor='hand2', command=_toggle_ep, relief='flat', padx=6)
        _epeye.pack(side='left', fill='y', padx=(3, 0))
        pwd_entry.focus()

        def do_verify(event=None):
            pwd = pwd_entry.get()
            if not pwd:
                return
            stored = self.user_manager.users.get(self.current_user, {}).get('password', '')
            if stored and self.user_manager.verify_password(pwd, stored):
                audit("MODO_EDICION_ACTIVADO", self.current_user, f"El usuario '{self.current_user}' verificó su contraseña y activó el Modo Edición. A partir de este momento puede realizar cambios en libros, alumnos y personal.")
                dlg.destroy()
                self.edit_mode = True
                self.apply_edit_mode()
                messagebox.showinfo("Modo Edición", "✏️ Modo de edición activado")
            else:
                pwd_entry.delete(0, tk.END)
                messagebox.showerror("Error", "Contraseña incorrecta", parent=dlg)
                pwd_entry.focus()

        btn_f = tk.Frame(body, bg='#F3F6FC')
        btn_f.pack(fill='x')
        ok_btn = tk.Button(btn_f, text="Verificar", font=('Arial', 10, 'bold'),
                           bg='#1746A2', fg='white', bd=0, padx=15, pady=6,
                           activebackground='#2563C2', cursor='hand2', command=do_verify)
        ok_btn.pack(side='left', expand=True, fill='x', padx=(0, 5))
        tk.Button(btn_f, text="Cancelar", font=('Arial', 10),
                  bg='#7f8c8d', fg='white', bd=0, padx=15, pady=6,
                  activebackground='#95a5a6', cursor='hand2',
                  command=dlg.destroy).pack(side='left', expand=True, fill='x')

        dlg.bind('<Return>', do_verify)

    def apply_edit_mode(self):
        editable = self.edit_mode and self.user_role in ['admin', 'superadmin']
        self.set_books_editable(editable)
        if hasattr(self, 'student_control') and self.student_control.winfo_exists():
            self.set_students_editable(editable)
        if hasattr(self, 'staff_name') and self.staff_name.winfo_exists():
            self.set_staff_editable(editable)
    
    def logout(self):
        if messagebox.askyesno("Cerrar Sesión", "¿Está seguro de que desea cerrar sesión?"):
            audit("SESION_CERRADA", self.current_user, f"El usuario cerró sesión manualmente desde el botón 'Cerrar sesión'. La sesión fue terminada de forma segura.")
                                         
            try:
                self.auto_backup_manager.stop()
            except Exception:
                pass
            try:
                self.reports_backup_manager.stop()
            except Exception:
                pass
            self.current_user = None
            self.user_role = None
            self.db.close()
            self.show_modern_login()
    
    def open_admin_panel(self):
        if self.user_role in ['admin', 'superadmin']:
            ModernAdminPanel(self.root, self.user_manager, self.current_user, self.user_role)
        else:
            messagebox.showerror("Error", "No tienes permisos de administrador")
    
    def show_about(self):
        import platform, datetime as _dt

        win = tk.Toplevel(self.root)
        win.title("Acerca de Libradat")
        win.geometry("560x620")
        win.minsize(480, 380)
        win.resizable(True, True)
        win.transient(self.root)
        win.grab_set()
        win.configure(bg='#F3F6FC')
        win.update_idletasks()
        x = (win.winfo_screenwidth() - 560) // 2
        y = (win.winfo_screenheight() - 620) // 2
        win.geometry(f"+{x}+{y}")

                                                                  
        hdr = tk.Frame(win, bg='#1746A2', height=128)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)

        icon_badge = tk.Frame(hdr, bg='#102B63', width=58, height=58)
        icon_badge.pack(pady=(14, 6))
        icon_badge.pack_propagate(False)
        self._about_icon_img = get_icon_image(32)
        if self._about_icon_img:
            tk.Label(icon_badge, image=self._about_icon_img, bg='#102B63').pack(expand=True)
        else:
            tk.Label(icon_badge, text="📚", font=('Arial', 24), bg='#102B63', fg='#F3F6FC').pack(expand=True)
        # This information window is opened from the animated drawer. Keeping
        # it immediate avoids overlapping animations and makes the menu feel
        # responsive on lower-powered machines.

        tk.Label(hdr, text="LIBRADAT", font=('Arial', 17, 'bold'),
                 bg='#1746A2', fg='#F3F6FC').pack()
        ver_pill = tk.Frame(hdr, bg='#DBE7FF')
        ver_pill.pack(pady=(4, 0))
        tk.Label(ver_pill, text=f"v{APP_VERSION}", font=('Arial', 9, 'bold'),
                 bg='#DBE7FF', fg='#1746A2', padx=10, pady=1).pack()

        tk.Frame(win, bg='#5F91ED', height=3).pack(fill='x')

                                                                                  
        footer = tk.Frame(win, bg='#DCE7FF')
        footer.pack(side='bottom', fill='x')
        tk.Label(footer, text="🛠️  Desarrollado por Graphexy Technologies México", font=('Arial', 9, 'bold'),
                 bg='#DCE7FF', fg='#1746A2', justify='center', wraplength=420).pack(pady=(8, 0), padx=20, fill='x')
        def close_about():
            try:
                win.grab_release()
            except tk.TclError:
                pass
            win.destroy()

        tk.Button(footer, text="Cerrar", font=('Arial', 10, 'bold'),
                  bg='#1746A2', fg='white', bd=0, padx=30, pady=8,
                  activebackground='#2563C2', cursor='hand2',
                  command=close_about).pack(pady=12)
        win.protocol('WM_DELETE_WINDOW', close_about)

                                                                             
                                                                          
                                                                         
                                                                           
                                                                          
        outer = tk.Frame(win, bg='#F3F6FC')
        outer.pack(fill='both', expand=True)

        about_canvas = tk.Canvas(outer, bg='#F3F6FC', highlightthickness=0)
        about_vsb = tk.Scrollbar(outer, orient='vertical', command=about_canvas.yview,
                                  width=14, bd=0, highlightthickness=0,
                                  bg='#9DB9F5', troughcolor='#EAF0FF',
                                  activebackground='#1746A2')
        about_canvas.configure(yscrollcommand=about_vsb.set)
        about_vsb.pack(side='right', fill='y')
        about_canvas.pack(side='left', fill='both', expand=True)

        body = tk.Frame(about_canvas, bg='#F3F6FC')
        body_win = about_canvas.create_window((0, 0), window=body, anchor='nw')

        def _about_on_body_configure(event=None):
            about_canvas.configure(scrollregion=about_canvas.bbox("all"))
        body.bind("<Configure>", _about_on_body_configure)

        def _about_on_canvas_configure(event):
            about_canvas.itemconfig(body_win, width=event.width)
        about_canvas.bind("<Configure>", _about_on_canvas_configure)

        def _about_on_mousewheel(event):
            try:
                if not about_canvas.winfo_exists():
                    return
                if event.num == 4:
                    about_canvas.yview_scroll(-1, "units")
                elif event.num == 5:
                    about_canvas.yview_scroll(1, "units")
                else:
                    about_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            except tk.TclError:
                pass

        def _about_bind_mousewheel(event=None):
            about_canvas.bind_all("<MouseWheel>", _about_on_mousewheel)
            about_canvas.bind_all("<Button-4>", _about_on_mousewheel)
            about_canvas.bind_all("<Button-5>", _about_on_mousewheel)

        def _about_unbind_mousewheel(event=None):
            about_canvas.unbind_all("<MouseWheel>")
            about_canvas.unbind_all("<Button-4>")
            about_canvas.unbind_all("<Button-5>")

        about_canvas.bind("<Enter>", _about_bind_mousewheel)
        about_canvas.bind("<Leave>", _about_unbind_mousewheel)
        about_canvas.bind("<Destroy>", _about_unbind_mousewheel)

        body_inner = tk.Frame(body, bg='#F3F6FC')
        body_inner.pack(fill='both', expand=True, padx=18, pady=18)
        body = body_inner

        COLOR_LABEL = '#1746A2'
        COLOR_VALUE = '#15264B'
        COLOR_LINE  = '#DBE7FF'
        CARD_BG     = '#ffffff'

        def _card(icon, title):
            """Crea una tarjeta (card) con borde suave y encabezado con icono,
            usada para agrupar cada sección (Sistema, Aplicación, etc.)."""
            card = tk.Frame(body, bg=CARD_BG, highlightbackground=COLOR_LINE,
                             highlightthickness=1, bd=0)
            card.pack(fill='x', pady=(0, 14))

            title_row = tk.Frame(card, bg='#EAF0FF')
            title_row.pack(fill='x')
            tk.Label(title_row, text=icon, font=('Arial', 12), bg='#EAF0FF',
                     fg=COLOR_LABEL).pack(side='left', padx=(12, 6), pady=7)
            tk.Label(title_row, text=title, font=('Arial', 10, 'bold'),
                     bg='#EAF0FF', fg=COLOR_LABEL).pack(side='left', pady=7)

            inner = tk.Frame(card, bg=CARD_BG)
            inner.pack(fill='both', expand=True, padx=14, pady=(10, 12))
            return inner

        def _row(parent, icon, label, value, bold_val=False, accent=False):
            row_f = tk.Frame(parent, bg=CARD_BG)
            row_f.pack(fill='x', pady=4)
            tk.Label(row_f, text=icon, font=('Arial', 12), bg=CARD_BG,
                     fg=COLOR_LABEL, width=3, anchor='nw').pack(side='left')
            tk.Label(row_f, text=label + ":", font=('Arial', 9, 'bold'),
                     bg=CARD_BG, fg=COLOR_LABEL, anchor='nw', width=16,
                     justify='left').pack(side='left')
            font_val = ('Arial', 10, 'bold') if bold_val else ('Arial', 10)
            val_fg = '#1746A2' if accent else COLOR_VALUE
                                                                              
                                                                              
                                                        
            tk.Label(row_f, text=value, font=font_val, wraplength=260,
                     justify='left', bg=CARD_BG, fg=val_fg,
                     anchor='nw').pack(side='left', fill='x', expand=True)

                                                                  
        card_sistema = _card("🖥️", "Sistema")

        so_name  = platform.system()
        so_ver   = platform.version()
        so_arch  = platform.architecture()[0]
        so_proc  = platform.processor() or platform.machine()

                                
        if so_name == "Windows":
            try:
                import winreg
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                     r"SOFTWARE\Microsoft\Windows NT\CurrentVersion")
                prod    = winreg.QueryValueEx(key, "ProductName")[0]
                build   = winreg.QueryValueEx(key, "CurrentBuildNumber")[0]
                build_n = int(build)
                                                                                                      
                if build_n >= 22000 and "Windows 10" in prod:
                    prod = prod.replace("Windows 10", "Windows 11")
                try:
                    disp_ver = winreg.QueryValueEx(key, "DisplayVersion")[0]                        
                    so_display = f"{prod} {disp_ver} (Build {build})"
                except Exception:
                    so_display = f"{prod} (Build {build})"
            except Exception:
                so_display = f"Windows {platform.release()} {platform.version()}"
        elif so_name == "Darwin":
            try:
                mac_ver = platform.mac_ver()[0]
                so_display = f"macOS {mac_ver}"
            except Exception:
                so_display = "macOS"
        elif so_name == "Linux":
            try:
                import distro                
                so_display = f"{distro.name(pretty=True)}"
            except Exception:
                try:
                    with open("/etc/os-release") as _f:
                        for line in _f:
                            if line.startswith("PRETTY_NAME="):
                                so_display = line.split("=",1)[1].strip().strip('"')
                                break
                        else:
                            so_display = f"Linux {platform.release()}"
                except Exception:
                    so_display = f"Linux {platform.release()}"
        else:
            so_display = f"{so_name} {platform.release()}"

        py_ver = platform.python_version()

        _row(card_sistema, "💻", "Sistema operativo", so_display)
        _row(card_sistema, "🏗️", "Arquitectura", f"{so_arch}  ·  {so_proc[:40]}")
        _row(card_sistema, "🐍", "Python", py_ver)

                                                                  
        card_app = _card("📦", "Aplicación")

        today = _dt.date.today()
        if get_language() == 'en':
            english_months = ('January', 'February', 'March', 'April', 'May', 'June',
                              'July', 'August', 'September', 'October', 'November', 'December')
            fecha_hoy = f"{english_months[today.month - 1]} {today.day}, {today.year}"
        else:
            fecha_hoy = today.strftime("%d de %B de %Y")
        _row(card_app, "📦", "Versión", f"v{APP_VERSION}", bold_val=True, accent=True)
        _row(card_app, "📅", "Fecha del sistema", fecha_hoy)

                                                                  
        card_inst = _card("🏫", "Institución")

        _row(card_inst, "🏫", "Plantel", self.app_cfg.get("institution_short", ""))
        _row(card_inst, "📍", "Nombre completo", self.app_cfg.get("institution_full", ""))

                                                                  
        card_dev = _card("👨‍💻", "Desarrolladores")

        _row(card_dev, "👨‍💻", "Desarrollo", "Graphexy Project LibOnix")
        _row(card_dev, "🔗", "Contacto", "https://graphexy.vercel.app")
        _row(card_dev, "🛠️", "Desarrollado por", "Graphexy Technologies México", bold_val=True, accent=True)

    def show_audit_log(self):
        if not self.require_admin():
            return

        win = tk.Toplevel(self.root)
        win.title("Registro de Cambios/Intentos")
        win.geometry("1400x520")
        win.transient(self.root)
        win.configure(bg='#F3F6FC')
        win.update_idletasks()
        x = (win.winfo_screenwidth() - 1400) // 2
        y = (win.winfo_screenheight() - 520) // 2
        win.geometry(f"+{x}+{y}")

        hdr = tk.Frame(win, bg='#1746A2', height=55)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="📋 Registro de Cambios/Intentos", font=('Arial', 13, 'bold'),
                 bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        frame = tk.Frame(win, bg='#F3F6FC')
        frame.pack(fill='both', expand=True, padx=10, pady=10)

        txt = tk.Text(frame, font=('Consolas', 9), wrap='none',
                      bg='#1e1e1e', fg='#d4d4d4', insertbackground='white')
        sb_v = tk.Scrollbar(frame, orient='vertical',   command=txt.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        sb_h = tk.Scrollbar(frame, orient='horizontal', command=txt.xview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        txt.configure(yscrollcommand=sb_v.set, xscrollcommand=sb_h.set)
        sb_v.pack(side='right', fill='y')
        sb_h.pack(side='bottom', fill='x')
        txt.pack(fill='both', expand=True)

        try:
            if os.path.exists(AUDIT_LOG_PATH):
                with open(AUDIT_LOG_PATH, 'r', encoding='utf-8') as f:
                    content = f.read()
                txt.insert('1.0', content)
                txt.see('end')
            else:
                txt.insert('1.0', "(El archivo de auditoría aún no existe)")
        except Exception as e:
            txt.insert('1.0', f"Error al leer el log: {e}")

        txt.configure(state='disabled')

        btn_f = tk.Frame(win, bg='#F3F6FC')
        btn_f.pack(pady=8)
        tk.Button(btn_f, text="Cerrar", bg='#7f8c8d', fg='white', bd=0,
                  padx=20, pady=5, cursor='hand2', command=win.destroy).pack()

    def require_admin(self):
        if self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "Se requieren permisos de administrador")
            return False
        return True

    def confirm_export_allowed(self, nombre_exportacion):
        return messagebox.askyesno(
            "Confirmar exportación",
            f"¿Confirmas que la exportación de \"{nombre_exportacion}\" está permitida "
            "y deseas continuar?"
        )

    def _ask_upload_reports_dialog(self):
        """Diálogo 'Subir reportes' con checkbox de 'No volver a preguntar'.
        Devuelve True/False según lo que elija el usuario."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Subir reportes")
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')

        header = tk.Frame(dialog, bg='#c0392b', height=40)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="Subir reportes", font=('Arial', 11, 'bold'),
                 bg='#c0392b', fg='white').pack(side='left', padx=12)

        body = tk.Frame(dialog, bg='#F3F6FC')
        body.pack(fill='both', expand=True, padx=20, pady=15)

        msg_frame = tk.Frame(body, bg='#F3F6FC')
        msg_frame.pack(fill='x')
        tk.Label(msg_frame, text="❓", font=('Arial', 22), bg='#F3F6FC',
                 fg='#2980b9').pack(side='left', padx=(0, 12))
        tk.Label(msg_frame, justify='left', bg='#F3F6FC', fg='#2c2c2c', font=('Arial', 10),
                 text="¿Deseas subir los reportes a la nube antes de salir?\n\n"
                      "(Esto puede tardar unos segundos según tu conexión)",
                 wraplength=300).pack(side='left')

        dont_ask_var = tk.BooleanVar(value=False)
        tk.Checkbutton(body, text="No volver a preguntarme esto",
                        variable=dont_ask_var, font=('Arial', 9),
                        bg='#F3F6FC', fg='#15264B', activebackground='#F3F6FC',
                        selectcolor='#F3F6FC').pack(anchor='w', pady=(12, 0))

        resultado = {'valor': True}

        def _responder(valor):
            resultado['valor'] = valor
            if dont_ask_var.get():
                self.app_cfg['skip_upload_reports_prompt'] = True
                self.app_cfg['upload_reports_last_choice'] = valor
                try:
                    save_config(self.app_cfg)
                except Exception:
                    pass
            dialog.destroy()

        btn_frame = tk.Frame(body, bg='#F3F6FC')
        btn_frame.pack(pady=(18, 0))
        tk.Button(btn_frame, text="Sí", bg='#2980b9', fg='white', bd=0,
                  width=10, pady=5, cursor='hand2',
                  command=lambda: _responder(True)).pack(side='left', padx=5)
        tk.Button(btn_frame, text="No", bg='#e0e0e0', fg='#2c2c2c', bd=0,
                  width=10, pady=5, cursor='hand2',
                  command=lambda: _responder(False)).pack(side='left', padx=5)

        dialog.protocol("WM_DELETE_WINDOW", lambda: _responder(False))
        dialog.update_idletasks()
        w, h = dialog.winfo_width(), dialog.winfo_height()
        dialog.geometry(f"+{(dialog.winfo_screenwidth()-w)//2}+{(dialog.winfo_screenheight()-h)//2}")
        dialog.wait_window()
        return resultado['valor']

    def confirm_exit(self):
        if getattr(self, '_exit_confirmed', False):
            return
        if not messagebox.askyesno("Salir de LIBRADAT", "¿Quieres cerrar LIBRADAT ahora?"):
            return
        self._exit_confirmed = True
        if not self.current_user:
            for manager_name in ('auto_backup_manager', 'reports_backup_manager'):
                try:
                    getattr(self, manager_name).stop()
                except Exception:
                    pass
            self.root.destroy()
            return
        try:
            cloud_connected = bool(self.gdrive_manager.is_connected())
        except Exception:
            cloud_connected = False
        if not cloud_connected:
            upload = False
        elif self.app_cfg.get('skip_upload_reports_prompt'):
            upload = bool(self.app_cfg.get('upload_reports_last_choice', True))
        else:
            upload = self._ask_upload_reports_dialog()
        self._final_backup_on_exit(subir_reportes=upload)
        for manager_name in ('auto_backup_manager', 'reports_backup_manager'):
            try:
                getattr(self, manager_name).stop()
            except Exception:
                pass
        audit("APLICACION_CERRADA", self.current_user,
              f"El usuario '{self.current_user}' cerró la aplicación Libradat desde la ventana.")
        if hasattr(self, 'db'):
            self.db.close()
        self.root.destroy()

    def _final_backup_on_exit(self, subir_reportes=False):
        """Genera un respaldo síncrono de la base de datos justo antes de
        cerrar (con la BD todavía abierta y los schedulers todavía vivos).
        La subida de reportes a la nube solo ocurre si el usuario la
        confirmó explícitamente (subir_reportes=True), ya que puede tardar
        y trababa la app al salir cuando se hacía siempre de forma
        automática."""
        progress = None
        lbl = None
        try:
            progress = tk.Toplevel(self.root)
            progress.title("Guardando...")
            progress.geometry("340x100")
            progress.resizable(False, False)
            progress.transient(self.root)
            progress.grab_set()
            progress.protocol("WM_DELETE_WINDOW", lambda: None)
            lbl = ttk.Label(progress, text="Guardando datos antes de salir...", padding=15)
            lbl.pack()
            bar = ttk.Progressbar(progress, mode='indeterminate', length=280)
            bar.pack(pady=5)
            bar.start(10)
            progress.update()
        except Exception:
            progress = None

        try:
            if hasattr(self, 'db'):
                try:
                    self.db.backup()
                except Exception as e:
                    print(f"Error en backup síncrono de BD al salir: {e}")

            if hasattr(self, 'reports_backup_manager') and subir_reportes:
                try:
                    if progress and lbl:
                        lbl.config(text="Subiendo reportes a la nube...")
                        progress.update()
                    self.reports_backup_manager.run_backup_cycle()
                except Exception as e:
                    print(f"Error al generar/subir respaldo final al salir: {e}")
        finally:
            if progress:
                try:
                    progress.grab_release()
                    progress.destroy()
                except Exception:
                    pass
    
                                                          
    def create_books_tab(self):
        tab = ttk.Frame(self.notebook)
        self._tab_books_icon_img = get_icon_image(16)
        if self._tab_books_icon_img:
            self.notebook.add(tab, text=" Registro de Libros", image=self._tab_books_icon_img, compound='left')
        else:
            self.notebook.add(tab, text="📚 Registro de Libros")

        form = ttk.LabelFrame(tab, text="Agregar/Editar Libro", padding=15)
        self._books_form_frame = form

        ttk.Label(form, text="Título:", width=15, anchor='e').grid(row=0, column=0, sticky='e', padx=5, pady=3)
        self.book_titulo = ttk.Entry(form, width=40)
        self.book_titulo.grid(row=0, column=1, columnspan=3, padx=5, sticky='w')

        ttk.Label(form, text="Autor:", width=10, anchor='e').grid(row=0, column=4, sticky='e', padx=5, pady=3)
        self.book_autor = ttk.Entry(form, width=25)
        self.book_autor.grid(row=0, column=5, padx=5, sticky='w')

        ttk.Separator(form, orient='horizontal').grid(row=1, column=0, columnspan=6, sticky='ew', pady=5)

        ttk.Label(form, text="N° Libro (auto):", width=15, anchor='e').grid(row=2, column=0, sticky='e', padx=5, pady=3)
        self.book_total = ttk.Entry(form, width=15, state='readonly')
        self.book_total.grid(row=2, column=1, padx=5, sticky='w')

        ttk.Label(form, text="Ejemplares (total):", width=19, anchor='e').grid(row=2, column=2, sticky='e', padx=5, pady=3)
        self.book_ejemplares = ttk.Entry(form, width=8)
        self.book_ejemplares.grid(row=2, column=3, padx=5, sticky='w')
        self.book_ejemplares.insert(0, '1')

        ttk.Label(form, text="Adquisición:", width=12, anchor='e').grid(row=2, column=4, sticky='e', padx=5, pady=3)
        self.book_adquisicion = ttk.Entry(form, width=22)
        self.book_adquisicion.grid(row=2, column=5, padx=5, sticky='w')
        ttk.Label(form, text="(1 por ejemplar, separados por coma: 1234, 1235)",
                  font=('Arial', 7), foreground='#7a7a7a').grid(row=2, column=6, columnspan=2, sticky='w', padx=(2, 0))

        self.last_adquisicion_label = ttk.Label(form, text="Última adquisición registrada: —",
                                                  font=('Arial', 9, 'bold'), foreground='#1746A2')
        self.last_adquisicion_label.grid(row=2, column=8, sticky='w', padx=(15, 0))

        ttk.Separator(form, orient='horizontal').grid(row=3, column=0, columnspan=6, sticky='ew', pady=5)

        ttk.Label(form, text="Letra y Número Autor:", width=21, anchor='e').grid(row=4, column=0, sticky='e', padx=5, pady=3)
        self.book_cutter = ttk.Entry(form, width=14)
        self.book_cutter.grid(row=4, column=1, padx=5, sticky='w')
        ttk.Label(form, text="(ej. M35)", font=('Arial', 7), foreground='#7a7a7a').grid(row=4, column=1, sticky='e', padx=(0, 2))

        ttk.Label(form, text="Código Dewey:", width=12, anchor='e').grid(row=4, column=4, sticky='e', padx=5, pady=3)
        self.book_dewey = ttk.Entry(form, width=15)
        self.book_dewey.grid(row=4, column=5, padx=5, sticky='w')

        ttk.Separator(form, orient='horizontal').grid(row=5, column=0, columnspan=6, sticky='ew', pady=5)

        ttk.Label(form, text="ISBN:", width=15, anchor='e').grid(row=6, column=0, sticky='e', padx=5, pady=3)
        self.book_isbn = ttk.Entry(form, width=25)
        self.book_isbn.grid(row=6, column=1, columnspan=2, padx=5, sticky='w')

        ttk.Label(form, text="Año Impresión:", width=15, anchor='e').grid(row=6, column=3, sticky='e', padx=5, pady=3)
        self.book_anio = ttk.Entry(form, width=10)
        self.book_anio.grid(row=6, column=4, padx=5, sticky='w')

        ttk.Separator(form, orient='horizontal').grid(row=7, column=0, columnspan=6, sticky='ew', pady=5)

        ttk.Label(form, text="Editorial:", width=15, anchor='e').grid(row=8, column=0, sticky='e', padx=5, pady=3)
        self.book_editorial = ttk.Entry(form, width=30)
        self.book_editorial.grid(row=8, column=1, columnspan=2, padx=5, sticky='w')

        ttk.Label(form, text="Tamaño:", width=15, anchor='e').grid(row=8, column=3, sticky='e', padx=5, pady=3)
        self.book_tamano = ttk.Entry(form, width=18)
        self.book_tamano.grid(row=8, column=4, padx=5, sticky='w')

        ttk.Label(form, text="Páginas:", width=10, anchor='e').grid(row=8, column=5, sticky='e', padx=5, pady=3)
        self.book_paginas = ttk.Entry(form, width=10)
        self.book_paginas.grid(row=8, column=6, padx=5, sticky='w')

        btn_frame = ttk.Frame(form)
        btn_frame.grid(row=9, column=0, columnspan=6, pady=10)
        self.book_add_btn = ttk.Button(btn_frame, text="Agregar", command=self.add_book)
        self.book_add_btn.pack(side='left', padx=5)
        self.book_update_btn = ttk.Button(btn_frame, text="Actualizar", command=self.update_book)
        self.book_update_btn.pack(side='left', padx=5)
        self.book_delete_btn = ttk.Button(btn_frame, text="Eliminar", command=self.delete_book)
        self.book_delete_btn.pack(side='left', padx=5)
        self.book_clear_btn = ttk.Button(btn_frame, text="Limpiar", command=self.clear_book_form)
        self.book_clear_btn.pack(side='left', padx=5)
        self.book_load_btn = ttk.Button(btn_frame, text="Cargar seleccionado", command=self.load_book_from_tree)
        self.book_load_btn.pack(side='left', padx=5)

                                                                            
                                                                           
        search_frame = ttk.LabelFrame(tab, text="🔍 Buscar / Filtrar Libros", padding=10)
        search_frame.pack(fill='x', padx=10, pady=(0, 5))

        ttk.Label(search_frame, text="Buscar por:").pack(side='left', padx=5)
        self.book_search_field = ttk.Combobox(search_frame, values=[
            'Todos', 'Título', 'Autor', 'ISBN', 'Adquisición', 'Año'
        ], state='readonly', width=15)
        self.book_search_field.pack(side='left', padx=5)
        self.book_search_field.current(0)

        search_entry_wrap = ttk.Frame(search_frame)
        search_entry_wrap.pack(side='left', padx=5)
        self.book_search_entry = ttk.Entry(search_entry_wrap, width=40)
        self.book_search_entry.pack()
        self.book_search_entry.bind('<KeyRelease>', self._on_book_search_keyrelease)
        self.book_search_entry.bind('<FocusOut>', lambda e: self.root.after(200, self._hide_book_suggestions))
        self.book_search_entry.bind('<Escape>', lambda e: self._hide_book_suggestions())
        self.book_search_entry.bind('<Return>', lambda e: (self._hide_book_suggestions(), self.filter_books_tab()))

        self._book_suggest_list = tk.Listbox(search_entry_wrap, height=6, font=('Arial', 9),
                                              bg='#fffdf6', fg='#15264B',
                                              selectbackground='#1746A2', selectforeground='white',
                                              relief='solid', bd=1, exportselection=False)
        self._book_suggest_list.bind('<<ListboxSelect>>', self._on_book_suggestion_pick)

        ttk.Button(search_frame, text="Buscar", command=lambda: (self._hide_book_suggestions(), self.filter_books_tab())).pack(side='left', padx=5)

        ttk.Button(search_frame, text="🔢 Adquisiciones Disponibles",
                   command=self.show_acquisition_lookup).pack(side='left', padx=5)

        status_row = ttk.Frame(tab)
        status_row.pack(anchor='w', fill='x', padx=15, pady=(0, 5))

        self.book_search_status_label = ttk.Label(status_row, text="", font=('Arial', 9, 'italic'))
        self.book_search_status_label.pack(side='left')

        self.book_en_prestamo_label = tk.Label(status_row, text="", font=('Arial', 9, 'italic', 'bold'),
                                                foreground='#c0392b', bg=UI_BG)
        self.book_en_prestamo_label.pack(side='left', padx=(12, 0))

                                                                            
                                                                            
        if self.user_role in ['admin', 'superadmin']:
            form.pack(fill='x', padx=10, pady=5)

                                                                   
                                                                          
                                                                          
                                                                           
                                                                            
        cols = ('Código Dewey', 'N° Libro', 'Disponibles', 'Adquisición', 'Estado', 'Letra y Número', 'Título', 'Autor', 'ISBN', 'Año', 'Editorial', 'Tamaño', 'Páginas')
        cols_visibles = ('Código Dewey', 'N° Libro', 'Disponibles', 'Adquisición', 'Estado', 'Letra y Número', 'Título', 'Autor', 'ISBN', 'Año')

        tree_container = ttk.Frame(tab)
        tree_container.pack(fill='both', expand=True, padx=10, pady=5)

        self.book_tree = ttk.Treeview(tree_container, columns=cols, show='headings', height=12, displaycolumns=cols_visibles)
        col_widths = [120, 80, 80, 100, 120, 110, 220, 150, 120, 80, 140, 100, 70]
        for col, w in zip(cols, col_widths):
            self.book_tree.heading(col, text=col)
            self.book_tree.column(col, width=w)

        scroll = tk.Scrollbar(tree_container, orient='vertical', command=self.book_tree.yview, width=20, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        hscroll = tk.Scrollbar(tree_container, orient='horizontal', command=self.book_tree.xview, width=20, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        self.book_tree.configure(yscrollcommand=scroll.set, xscrollcommand=hscroll.set)

        self.book_tree.grid(row=0, column=0, sticky='nsew')
        scroll.grid(row=0, column=1, sticky='ns')
        hscroll.grid(row=1, column=0, sticky='ew')
        tree_container.grid_rowconfigure(0, weight=1)
        tree_container.grid_columnconfigure(0, weight=1)

        self.book_tree.bind('<Double-1>', self.on_book_double_click)
        self.book_tree.tag_configure('sin_stock', background='#ffe0e0', foreground='#8b0000')
        self._set_book_total_display('(automático)')
        self.refresh_books()

    def _refresh_last_adquisicion_label(self):
        if not hasattr(self, 'last_adquisicion_label'):
            return
        try:
            ultimo = self.db.get_last_adquisicion()
            texto = f"Última adquisición registrada: {ultimo}" if ultimo is not None else "Última adquisición registrada: —"
            self.last_adquisicion_label.config(text=texto)
        except Exception as e:
            print(f"Error al refrescar última adquisición: {e}")

    def set_books_editable(self, editable):
        state = 'normal' if editable else 'disabled'
                                                                           
        self.book_ejemplares.config(state=state)
        self.book_adquisicion.config(state=state)
        self.book_cutter.config(state=state)
        self.book_dewey.config(state=state)
        self.book_titulo.config(state=state)
        self.book_autor.config(state=state)
        self.book_isbn.config(state=state)
        self.book_anio.config(state=state)
        self.book_editorial.config(state=state)
        self.book_tamano.config(state=state)
        self.book_paginas.config(state=state)
        
        btn_state = 'normal' if editable else 'disabled'
        self.book_add_btn.config(state=btn_state)
        self.book_update_btn.config(state=btn_state)
        self.book_delete_btn.config(state=btn_state)
        self.book_clear_btn.config(state=btn_state)
        self.book_load_btn.config(state=btn_state)
    
    def _set_book_total_display(self, text):
        self.book_total.config(state='normal')
        self.book_total.delete(0, tk.END)
        self.book_total.insert(0, text)
        self.book_total.config(state='readonly')

    def add_book(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return
        if not messagebox.askyesno("Confirmar", "¿Agregar este libro?"):
            return
        ejemplares = self.book_ejemplares.get().strip()
        try:
            ejemplares = int(ejemplares) if ejemplares else 1
        except:
            messagebox.showerror("Error", "Ejemplares debe ser número")
            return
        adquisicion = self.book_adquisicion.get().strip() or None

                                                                        
                                                                    
        adq_ok, adq_msg, _lista_adq = validate_adquisicion_vs_ejemplares(adquisicion, ejemplares)
        if not adq_ok:
            messagebox.showerror("Ejemplares vs. Adquisición", adq_msg)
            return

        if adquisicion:
            duplicados_info = self.db.get_adquisicion_duplicate_counts(adquisicion)
            if duplicados_info:
                detalle = []
                for num, info in duplicados_info.items():
                    titulos = ", ".join(b[7] for b in info['libros'])
                    detalle.append(f"• \"{num}\" ya aparece en {info['total']} libro(s): {titulos}")
                if not messagebox.askyesno(
                    "Adquisición(es) repetida(s)",
                    f"Se detectaron números de adquisición duplicados:\n\n" + "\n".join(detalle) +
                    "\n\n¿Desea guardar el libro de todas formas?"
                ):
                    return
        letra, numero = self.db.split_author_cutter(self.book_cutter.get())
        letra = letra or None
        numero = numero or None
        dewey = self.book_dewey.get().strip() or None
        titulo = self.book_titulo.get().strip()
        if not titulo:
            messagebox.showerror("Error", "Título obligatorio")
            return
        autor = self.book_autor.get().strip() or None
        isbn_raw = self.book_isbn.get().strip()
        isbn = isbn_raw or None
        anio_raw = self.book_anio.get().strip()

        dewey_ok, dewey_msg = validate_dewey(dewey)
        if not dewey_ok:
            messagebox.showerror("Código Dewey inválido", dewey_msg)
            return
        letra_ok, letra_msg = validate_letra_autor(letra)
        if not letra_ok:
            messagebox.showerror("Letra Autor inválida", letra_msg)
            return
        numero_ok, numero_msg = validate_numero_autor(numero)
        if not numero_ok:
            messagebox.showerror("Número Autor inválido", numero_msg)
            return
        anio_ok, anio_msg = validate_anio_impresion(anio_raw)
        if not anio_ok:
            messagebox.showerror("Año de impresión inválido", anio_msg)
            return
        anio = int(anio_raw) if anio_raw else None
        editorial = self.book_editorial.get().strip() or None
        tamano    = self.book_tamano.get().strip() or None
        paginas   = self.book_paginas.get().strip() or None

                                                                        
                                                                     
        excede, total_actual, total_tras, limite, candidatos = self.db.check_inventory_limit(ejemplares)
        if excede:
            aviso = format_inventory_limit_warning(total_actual, total_tras, limite, candidatos)
            if not messagebox.askyesno("Límite de inventario alcanzado", aviso + "\n\n¿Deseas continuar y agregarlo de todas formas?"):
                return

        try:
            if self.db.add_book(ejemplares, adquisicion, letra, numero, dewey, titulo, autor, isbn, anio,
                                editorial, tamano, paginas):
                messagebox.showinfo("Éxito", "Libro agregado. El número de libro se asignó automáticamente según Código Dewey y Año.")
                self.clear_book_form()
                self.refresh_books()
            else:
                messagebox.showerror("Error", "No se pudo agregar")
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def update_book(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return
        sel = self.book_tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un libro")
            return
        if not messagebox.askyesno("Confirmar", "¿Actualizar este libro?"):
            return
        try:
            book_id = int(sel[0])
        except (ValueError, TypeError):
            messagebox.showerror("Error", "No se pudo identificar el libro")
            return

        ejemplares = self.book_ejemplares.get().strip()
        try:
            ejemplares = int(ejemplares) if ejemplares else 1
        except:
            messagebox.showerror("Error", "Ejemplares debe ser número")
            return
        adquisicion = self.book_adquisicion.get().strip() or None

        adq_ok, adq_msg, _lista_adq = validate_adquisicion_vs_ejemplares(adquisicion, ejemplares)
        if not adq_ok:
            messagebox.showerror("Ejemplares vs. Adquisición", adq_msg)
            return

        if adquisicion:
            duplicados_info = self.db.get_adquisicion_duplicate_counts(adquisicion, exclude_id=book_id)
            if duplicados_info:
                detalle = []
                for num, info in duplicados_info.items():
                    titulos = ", ".join(b[7] for b in info['libros'])
                    detalle.append(f"• \"{num}\" ya aparece en {info['total']} libro(s): {titulos}")
                if not messagebox.askyesno(
                    "Adquisición(es) repetida(s)",
                    f"Se detectaron números de adquisición duplicados:\n\n" + "\n".join(detalle) +
                    "\n\n¿Desea guardar el libro de todas formas?"
                ):
                    return
        letra, numero = self.db.split_author_cutter(self.book_cutter.get())
        letra = letra or None
        numero = numero or None
        dewey = self.book_dewey.get().strip() or None
        titulo = self.book_titulo.get().strip()
        if not titulo:
            messagebox.showerror("Error", "Título obligatorio")
            return
        autor = self.book_autor.get().strip() or None
        isbn_raw = self.book_isbn.get().strip()
        isbn = isbn_raw or None
        anio_raw = self.book_anio.get().strip()

        dewey_ok, dewey_msg = validate_dewey(dewey)
        if not dewey_ok:
            messagebox.showerror("Código Dewey inválido", dewey_msg)
            return
        letra_ok, letra_msg = validate_letra_autor(letra)
        if not letra_ok:
            messagebox.showerror("Letra Autor inválida", letra_msg)
            return
        numero_ok, numero_msg = validate_numero_autor(numero)
        if not numero_ok:
            messagebox.showerror("Número Autor inválido", numero_msg)
            return
        anio_ok, anio_msg = validate_anio_impresion(anio_raw)
        if not anio_ok:
            messagebox.showerror("Año de impresión inválido", anio_msg)
            return
        anio = int(anio_raw) if anio_raw else None
        editorial = self.book_editorial.get().strip() or None
        tamano    = self.book_tamano.get().strip() or None
        paginas   = self.book_paginas.get().strip() or None

                                                                    
                                                                       
        excede, total_actual, total_tras, limite, candidatos = self.db.check_inventory_limit(ejemplares, exclude_id=book_id)
        if excede:
            aviso = format_inventory_limit_warning(total_actual, total_tras, limite, candidatos)
            if not messagebox.askyesno("Límite de inventario alcanzado", aviso + "\n\n¿Deseas continuar y guardar de todas formas?"):
                return

        try:
            self.db.update_book(book_id, ejemplares, adquisicion, letra, numero, dewey, titulo, autor, isbn, anio,
                                editorial, tamano, paginas)
            messagebox.showinfo("Éxito", "Libro actualizado. La numeración se recalculó automáticamente.")
            self.clear_book_form()
            self.refresh_books()
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def delete_book(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return
        sel = self.book_tree.selection()
        if not sel:
            return
        if not messagebox.askyesno("Confirmar", "¿Eliminar este libro?"):
            return
        try:
            book_id = int(sel[0])
        except (ValueError, TypeError):
            messagebox.showerror("Error", "No se pudo identificar el libro")
            return

        try:
            if self.db.delete_book(book_id):
                self.refresh_books()
                messagebox.showinfo("Éxito", "Libro eliminado. La numeración se recalculó automáticamente.")
            else:
                messagebox.showerror("Error", "Tiene préstamos activos")
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def clear_book_form(self):
        self._set_book_total_display('(automático)')
        self.book_ejemplares.delete(0, tk.END)
        self.book_ejemplares.insert(0, '1')
        self.book_adquisicion.delete(0, tk.END)
        self.book_cutter.delete(0, tk.END)
        self.book_dewey.delete(0, tk.END)
        self.book_titulo.delete(0, tk.END)
        self.book_autor.delete(0, tk.END)
        self.book_isbn.delete(0, tk.END)
        self.book_anio.delete(0, tk.END)
        self.book_editorial.delete(0, tk.END)
        self.book_tamano.delete(0, tk.END)
        self.book_paginas.delete(0, tk.END)

    # ------------------------------------------------------------------
    # Doble clic en "Registro de Libros": ventana de adquisiciones
    # ------------------------------------------------------------------
    def on_book_double_click(self, event):
        """Doble clic sobre un libro: abre la ventana con sus adquisiciones
        y las adquisiciones prestadas (ya no carga el formulario directo;
        eso se hace con el botón 'Editar en formulario' de esa ventana)."""
        item = self.book_tree.identify_row(event.y)
        if not item:
            return
        self.book_tree.selection_set(item)
        self.book_tree.focus(item)
        try:
            book_id = int(item)
        except (ValueError, TypeError):
            return
        self.show_book_acquisitions_window(book_id)

    def _adq_puede_cambiar(self, parent):
        if self.user_role not in ['admin', 'superadmin'] or not self.edit_mode:
            messagebox.showwarning(
                "Sin permiso",
                "Para cambiar una adquisición necesitas ser administrador y "
                "tener activado el Modo Edición.", parent=parent)
            return False
        return True

    def show_book_acquisitions_window(self, book_id):
        fila = self.db.get_book_by_id(book_id)
        if not fila:
            messagebox.showerror("Error", "No se encontró el libro.")
            return
        titulo = fila[7] or '(sin título)'
        autor = fila[8] or ''

        win = tk.Toplevel(self.root)
        win.title("Adquisiciones del libro")
        win.geometry("640x600")
        win.minsize(560, 500)
        win.transient(self.root)
        win.configure(bg='#F3F6FC')

        hdr = tk.Frame(win, bg='#1746A2', height=50)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="🔢 Adquisiciones del libro", font=('Arial', 12, 'bold'),
                 bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        tk.Label(win, text=titulo, font=('Arial', 11, 'bold'), bg='#F3F6FC', fg='#15264B',
                 wraplength=600, justify='left').pack(anchor='w', padx=14, pady=(10, 0))
        if autor:
            tk.Label(win, text=autor, font=('Arial', 9), bg='#F3F6FC', fg='#15264B').pack(anchor='w', padx=14)
        resumen_lbl = tk.Label(win, text="", font=('Arial', 9, 'italic'), bg='#F3F6FC', fg='#1746A2')
        resumen_lbl.pack(anchor='w', padx=14, pady=(2, 6))

        # Lista 1: todas las adquisiciones
        f1 = ttk.LabelFrame(win, text="Todas las adquisiciones", padding=8)
        f1.pack(fill='both', expand=True, padx=12, pady=(0, 6))
        t1 = ttk.Treeview(f1, columns=('Adquisición', 'Estado'), show='headings', height=6)
        t1.heading('Adquisición', text='Adquisición'); t1.column('Adquisición', width=200, anchor='center')
        t1.heading('Estado', text='Estado'); t1.column('Estado', width=200, anchor='center')
        t1.tag_configure('prestada', background='#ffe9d6', foreground='#8a4b00')
        t1.pack(side='left', fill='both', expand=True)
        sb1 = tk.Scrollbar(f1, orient='vertical', command=t1.yview)
        sb1.pack(side='right', fill='y')
        t1.configure(yscrollcommand=sb1.set)

        # Lista 2: adquisiciones prestadas
        f2 = ttk.LabelFrame(win, text="Adquisiciones prestadas", padding=8)
        f2.pack(fill='both', expand=True, padx=12, pady=(0, 6))
        t2 = ttk.Treeview(f2, columns=('Adquisición', 'Prestada a', 'Vence', 'Tipo'), show='headings', height=5)
        for c, w in (('Adquisición', 90), ('Prestada a', 250), ('Vence', 110), ('Tipo', 90)):
            t2.heading(c, text=c)
            t2.column(c, width=w, anchor='center' if c != 'Prestada a' else 'w')
        t2.pack(side='left', fill='both', expand=True)
        sb2 = tk.Scrollbar(f2, orient='vertical', command=t2.yview)
        sb2.pack(side='right', fill='y')
        t2.configure(yscrollcommand=sb2.set)

        def _cargar():
            fila_act = self.db.get_book_by_id(book_id)
            numeros = parse_adquisiciones(fila_act[3]) if fila_act else []
            detalle = self.db.get_loaned_adquisicion_details(book_id)
            prestadas = {d[0] for d in detalle}
            t1.delete(*t1.get_children())
            t2.delete(*t2.get_children())
            for n in numeros:
                if n in prestadas:
                    t1.insert('', 'end', values=(n, 'PRESTADA'), tags=('prestada',))
                else:
                    t1.insert('', 'end', values=(n, 'Disponible'))
            for n, usuario, vence, tipo in detalle:
                t2.insert('', 'end', values=(n, usuario, str(vence)[:10], tipo))
            if not numeros:
                t1.insert('', 'end', values=('(sin adquisiciones)', ''))
            if not detalle:
                t2.insert('', 'end', values=('—', 'Ninguna prestada', '', ''))
            resumen_lbl.config(text=f"{len(numeros)} adquisición(es) · {len(prestadas)} prestada(s) · "
                                    f"{max(len(numeros) - len(prestadas), 0)} disponible(s)")
            return numeros, detalle

        _cargar()

        def _al_terminar_cambio():
            _cargar()
            try:
                self.refresh_books()
                if self.book_tree.exists(str(book_id)):
                    self.book_tree.selection_set(str(book_id))
            except Exception:
                pass

        def _cambiar():
            if not self._adq_puede_cambiar(win):
                return
            numeros, detalle = _cargar()
            if not numeros:
                messagebox.showinfo("Sin adquisiciones",
                    "Este libro no tiene números de adquisición registrados.\n"
                    "Agrégalos desde el formulario con 'Editar en formulario'.", parent=win)
                return
            prestadas = {d[0] for d in detalle}
            if len(numeros) == 1:
                self._adq_replace_dialog(win, book_id, titulo, numeros[0],
                                         numeros[0] in prestadas, _al_terminar_cambio)
            else:
                self._adq_choose_window(win, titulo, numeros, prestadas,
                                        lambda viejo: self._adq_replace_dialog(
                                            win, book_id, titulo, viejo,
                                            viejo in prestadas, _al_terminar_cambio))

        def _editar_form():
            if not self.edit_mode:
                messagebox.showinfo("Modo lectura",
                    "Activa el Modo Edición para editar el libro en el formulario.", parent=win)
                return
            win.destroy()
            self.load_book_from_tree()

        btns = tk.Frame(win, bg='#F3F6FC')
        btns.pack(fill='x', padx=12, pady=(0, 12))
        tk.Button(btns, text="🔁 Cambiar / Reemplazar adquisición", bg='#e67e22', fg='white',
                  font=('Arial', 10, 'bold'), bd=0, padx=14, pady=6, cursor='hand2',
                  activebackground='#ca6510', command=_cambiar).pack(side='left')
        tk.Button(btns, text="✏ Editar en formulario", bg='#2980b9', fg='white',
                  font=('Arial', 10, 'bold'), bd=0, padx=14, pady=6, cursor='hand2',
                  command=_editar_form).pack(side='left', padx=8)
        tk.Button(btns, text="Cerrar", bg='#7f8c8d', fg='white',
                  font=('Arial', 10, 'bold'), bd=0, padx=14, pady=6, cursor='hand2',
                  command=win.destroy).pack(side='right')

    def _adq_choose_window(self, parent, titulo, numeros, prestadas, on_pick):
        """Cuando el libro tiene varias adquisiciones: pregunta cuál cambiar."""
        dlg = tk.Toplevel(parent)
        dlg.title("¿Cuál adquisición deseas cambiar?")
        dlg.geometry("420x440")
        dlg.minsize(380, 360)
        dlg.transient(parent)
        dlg.configure(bg='#F3F6FC')
        dlg.grab_set()

        hdr = tk.Frame(dlg, bg='#1746A2', height=42)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="🔁 Elige la adquisición a cambiar", font=('Arial', 11, 'bold'),
                 bg='#1746A2', fg='white').pack(expand=True)
        tk.Label(dlg, text=titulo, font=('Arial', 9, 'bold'), bg='#F3F6FC', fg='#15264B',
                 wraplength=380, justify='left').pack(anchor='w', padx=14, pady=(10, 2))
        tk.Label(dlg, text="Este libro tiene varias adquisiciones. Selecciona la que quieres reemplazar.",
                 font=('Arial', 9), bg='#F3F6FC', fg='#15264B', wraplength=380,
                 justify='left').pack(anchor='w', padx=14, pady=(0, 6))

        fr = tk.Frame(dlg, bg='#F3F6FC')
        fr.pack(fill='both', expand=True, padx=14, pady=(0, 6))
        tree = ttk.Treeview(fr, columns=('Adquisición', 'Estado'), show='headings', height=8,
                            selectmode='browse')
        tree.heading('Adquisición', text='Adquisición'); tree.column('Adquisición', width=160, anchor='center')
        tree.heading('Estado', text='Estado'); tree.column('Estado', width=140, anchor='center')
        tree.tag_configure('prestada', background='#ffe9d6', foreground='#8a4b00')
        tree.pack(side='left', fill='both', expand=True)
        sb = tk.Scrollbar(fr, orient='vertical', command=tree.yview)
        sb.pack(side='right', fill='y')
        tree.configure(yscrollcommand=sb.set)
        for n in numeros:
            if n in prestadas:
                tree.insert('', 'end', iid=n, values=(n, 'PRESTADA'), tags=('prestada',))
            else:
                tree.insert('', 'end', iid=n, values=(n, 'Disponible'))

        def _continuar(_e=None):
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Sin selección", "Selecciona la adquisición que deseas cambiar.", parent=dlg)
                return
            viejo = sel[0]
            dlg.destroy()
            on_pick(viejo)

        tree.bind('<Double-1>', _continuar)
        bf = tk.Frame(dlg, bg='#F3F6FC')
        bf.pack(pady=(4, 12))
        tk.Button(bf, text="Continuar ▶", bg='#1746A2', fg='white', font=('Arial', 10, 'bold'),
                  bd=0, padx=16, pady=5, cursor='hand2', command=_continuar).pack(side='left', padx=8)
        tk.Button(bf, text="✖ Cancelar", bg='#7f8c8d', fg='white', font=('Arial', 10, 'bold'),
                  bd=0, padx=16, pady=5, cursor='hand2', command=dlg.destroy).pack(side='left', padx=8)

    def _adq_replace_dialog(self, parent, book_id, titulo, viejo, esta_prestada, on_done):
        """Pide el número nuevo, verifica que esté libre y pide confirmación."""
        dlg = tk.Toplevel(parent)
        dlg.title("Reemplazar adquisición")
        dlg.geometry("460x360")
        dlg.minsize(420, 320)
        dlg.transient(parent)
        dlg.configure(bg='#F3F6FC')
        dlg.grab_set()

        hdr = tk.Frame(dlg, bg='#1746A2', height=42)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="🔁 Reemplazar adquisición", font=('Arial', 11, 'bold'),
                 bg='#1746A2', fg='white').pack(expand=True)
        tk.Label(dlg, text=titulo, font=('Arial', 9, 'bold'), bg='#F3F6FC', fg='#15264B',
                 wraplength=420, justify='left').pack(anchor='w', padx=14, pady=(10, 4))
        tk.Label(dlg, text=f"Adquisición actual:  {viejo}" + ("   (PRESTADA)" if esta_prestada else ""),
                 font=('Arial', 11, 'bold'), bg='#F3F6FC',
                 fg='#c0392b' if esta_prestada else '#1746A2').pack(anchor='w', padx=14)

        row = tk.Frame(dlg, bg='#F3F6FC')
        row.pack(anchor='w', padx=14, pady=(10, 2))
        tk.Label(row, text="Nueva adquisición:", bg='#F3F6FC', font=('Arial', 10)).pack(side='left')
        entry = ttk.Entry(row, width=18)
        entry.pack(side='left', padx=8)
        entry.focus_set()

        res_lbl = tk.Label(dlg, text="", bg='#F3F6FC', font=('Arial', 9), justify='left', wraplength=420)
        res_lbl.pack(anchor='w', padx=14, pady=(4, 0))
        sug_lbl = tk.Label(dlg, text="", bg='#F3F6FC', fg='#1746A2', font=('Arial', 9, 'italic'),
                           justify='left', wraplength=420)
        sug_lbl.pack(anchor='w', padx=14, pady=(2, 0))
        try:
            sug = self._suggest_free_adquisiciones(self.db.get_acquisition_map(), cantidad=6)
            sug_lbl.config(text="Números libres sugeridos: " + ", ".join(sug))
        except Exception:
            pass

        def _verificar(_e=None):
            nuevo = entry.get().strip().upper()
            if not nuevo:
                res_lbl.config(text="", fg='#15264B')
                return None
            if ',' in nuevo:
                res_lbl.config(text="❌ Escribe un solo número, sin comas.", fg='#c0392b')
                return False
            if nuevo == viejo:
                res_lbl.config(text="❌ Es el mismo número que el actual.", fg='#c0392b')
                return False
            mapa = self.db.get_acquisition_map()
            if nuevo in mapa:
                res_lbl.config(text=f"❌ {nuevo} ya está asignado a: \"{mapa[nuevo][1]}\".", fg='#c0392b')
                return False
            res_lbl.config(text=f"✅ {nuevo} está disponible.", fg='#27ae60')
            return True

        entry.bind('<KeyRelease>', _verificar)

        def _aplicar(_e=None):
            nuevo = entry.get().strip().upper()
            if not nuevo:
                messagebox.showwarning("Falta el número", "Escribe la nueva adquisición.", parent=dlg)
                return
            if _verificar() is not True:
                messagebox.showerror("No se puede usar", "Ese número no es válido o ya está en uso.", parent=dlg)
                return
            if not messagebox.askyesno(
                    "Confirmar cambio",
                    f"¿Cambiar la adquisición {viejo} por {nuevo}?\n\nLibro: {titulo}", parent=dlg):
                return
            if esta_prestada and not messagebox.askyesno(
                    "Ejemplar prestado",
                    f"La adquisición {viejo} está PRESTADA en este momento.\n\n"
                    f"Si continúas, el préstamo activo también quedará con el número {nuevo}.\n\n"
                    "¿Seguro que deseas continuar?", icon='warning', parent=dlg):
                return
            try:
                self.db.replace_book_adquisicion(book_id, viejo, nuevo)
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo cambiar la adquisición:\n{e}", parent=dlg)
                return
            try:
                audit("ADQUISICION_REEMPLAZADA", self.current_user or "-",
                      f"Libro id={book_id} \"{titulo}\": adquisición {viejo} -> {nuevo}"
                      + (" (estaba prestada; préstamo actualizado)" if esta_prestada else ""))
            except Exception:
                pass
            messagebox.showinfo("Listo", f"Adquisición cambiada: {viejo} → {nuevo}", parent=dlg)
            dlg.destroy()
            on_done()

        entry.bind('<Return>', _aplicar)
        bf = tk.Frame(dlg, bg='#F3F6FC')
        bf.pack(pady=(12, 10))
        tk.Button(bf, text="✅ Cambiar", bg='#1746A2', fg='white', font=('Arial', 10, 'bold'),
                  bd=0, padx=16, pady=5, cursor='hand2', command=_aplicar).pack(side='left', padx=8)
        tk.Button(bf, text="✖ Cancelar", bg='#7f8c8d', fg='white', font=('Arial', 10, 'bold'),
                  bd=0, padx=16, pady=5, cursor='hand2', command=dlg.destroy).pack(side='left', padx=8)

    def load_book_from_tree(self):
        if not self.edit_mode:
            return
        sel = self.book_tree.selection()
        if not sel:
            return
        v = self.book_tree.item(sel[0])['values']
                                                                               
                                                                                            
        self.clear_book_form()
        self._set_book_total_display(v[1] if v[1] else '')
                                                                                    
                                                                          
                                                                       
        try:
            book_id = int(sel[0])
            fila_actual = self.db.get_book_by_id(book_id)
        except Exception:
            book_id = None
            fila_actual = None

        ejemplares_raw = fila_actual[2] if fila_actual and len(fila_actual) > 2 and fila_actual[2] is not None else '1'
        self.book_ejemplares.delete(0, tk.END)
        self.book_ejemplares.insert(0, str(ejemplares_raw))

        adquisicion_raw = v[3] if v[3] else ''
        if fila_actual and len(fila_actual) > 3 and fila_actual[3]:
            adquisicion_raw = fila_actual[3]
        self.book_adquisicion.insert(0, adquisicion_raw)
        self.book_cutter.insert(0, v[5] if v[5] else '')
        self.book_dewey.insert(0, v[0] if v[0] else '')
        self.book_titulo.insert(0, v[6] if v[6] else '')
        self.book_autor.insert(0, v[7] if v[7] else '')
        self.book_isbn.insert(0, v[8] if v[8] else '')
        self.book_anio.insert(0, v[9] if v[9] else '')
        self.book_editorial.insert(0, v[10] if len(v) > 10 and v[10] else '')
        self.book_tamano.insert(0, v[11] if len(v) > 11 and v[11] else '')
        self.book_paginas.insert(0, v[12] if len(v) > 12 and v[12] else '')

    @staticmethod
    def _nv(v):
        """None-a-vacío: evita que Tkinter muestre el texto literal 'None'
        en las tablas cuando un campo viene vacío desde la base de datos
        (por ejemplo, filas 'sin título' insertadas a propósito)."""
        return '' if v is None else v

    def _format_adquisicion_con_prestados(self, book_id, adquisicion_str):
        """Devuelve el texto de adquisición mostrando entre corchetes y con
        un aviso los números que están actualmente prestados (no devueltos),
        sin quitarlos de la lista del libro. Ej: '101, [102 PRESTADO], 103'."""
        if not adquisicion_str:
            return ''
        try:
            prestados = set(self.db.get_loaned_adquisiciones_for_book(book_id))
        except Exception:
            prestados = set()
        if not prestados:
            return adquisicion_str
        partes = [p.strip() for p in str(adquisicion_str).split(',') if p.strip()]
        marcadas = [f"[{p} PRESTADO]" if p in prestados else p for p in partes]
        return ', '.join(marcadas)

    def _format_disponibles_total(self, book_id, ejemplares_disponibles):
        """Muestra 'disponibles / total' sin modificar el dato guardado en
        'ejemplares' (que sigue funcionando igual que siempre, restando al
        prestar y sumando al devolver). El total se calcula con la misma
        fuente que ya usa la pantalla de préstamos (get_available_copies),
        solo para presentación."""
        try:
            _total, prestados, _disp = self.db.get_available_copies(book_id)
        except Exception:
            prestados = 0
        disponibles = int(ejemplares_disponibles or 0)
        total = disponibles + prestados
        if prestados:
            return f"{disponibles} / {total}"
        return str(disponibles)

    def refresh_books(self):
        try:
            self._refresh_last_adquisicion_label()
            children = self.book_tree.get_children()
            if children:
                self.book_tree.delete(*children)
            for b in self.db.get_all_books():
                                                                                        
                                                                                        
                                                         
                editorial = b[11] if len(b) > 11 else ''
                tamano    = b[12] if len(b) > 12 else ''
                paginas   = b[13] if len(b) > 13 else ''
                letra_numero = self.db.combine_author_cutter(b[4], b[5])
                ejemplares_val = int(b[2] or 0)
                estado = 'NO DISPONIBLE' if ejemplares_val <= 0 else 'Disponible'
                adquisicion_fmt = self._format_adquisicion_con_prestados(b[0], b[3])
                disponibles_fmt = self._format_disponibles_total(b[0], ejemplares_val)
                item_id = self.book_tree.insert('', 'end', iid=str(b[0]), values=tuple(
                    self._nv(v) for v in (
                        b[6], b[1], disponibles_fmt, adquisicion_fmt, estado, letra_numero or '', b[7], b[8], b[9], b[10],
                        editorial or '', tamano or '', paginas or ''
                    )
                ))
                if ejemplares_val <= 0:
                    self.book_tree.item(item_id, tags=('sin_stock',))
            if hasattr(self, 'book_search_status_label'):
                total_disponibles = sum(int(b[2] or 0) for b in self.db.get_all_books())
                try:
                    total_en_prestamo = self.db.get_total_ejemplares_en_prestamo()
                except Exception:
                    total_en_prestamo = 0
                total_libros = total_disponibles + total_en_prestamo
                self.book_search_status_label.config(
                    text=f"Total de títulos: {len(self.book_tree.get_children())} | Total de libros: {total_libros}")
                if hasattr(self, 'book_en_prestamo_label'):
                    self.book_en_prestamo_label.config(text=f"Total en préstamo: {total_en_prestamo}")
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def _show_all_books_tab(self):
        """Limpia el filtro de búsqueda y muestra todos los libros en Registro de Libros."""
        self.book_search_entry.delete(0, tk.END)
        self.book_search_field.current(0)
        self._hide_book_suggestions()
        self.refresh_books()

    def filter_books_tab(self):
        """Filtra la lista de Registro de Libros según el campo y palabra de
        búsqueda seleccionados, sin necesidad de cambiar de pestaña."""
        field = self.book_search_field.get() or 'Todos'
        keyword = self.book_search_entry.get().strip()
        try:
            if not keyword:
                books = self.db.get_all_books()
            else:
                books = self.db.search_books(field, keyword)

            children = self.book_tree.get_children()
            if children:
                self.book_tree.delete(*children)

            for b in books:
                editorial = b[11] if len(b) > 11 else ''
                tamano    = b[12] if len(b) > 12 else ''
                paginas   = b[13] if len(b) > 13 else ''
                letra_numero = self.db.combine_author_cutter(b[4], b[5])
                ejemplares_val = int(b[2] or 0)
                estado = 'NO DISPONIBLE' if ejemplares_val <= 0 else 'Disponible'
                adquisicion_fmt = self._format_adquisicion_con_prestados(b[0], b[3])
                disponibles_fmt = self._format_disponibles_total(b[0], ejemplares_val)
                item_id = self.book_tree.insert('', 'end', iid=str(b[0]), values=tuple(
                    self._nv(v) for v in (
                        b[6], b[1], disponibles_fmt, adquisicion_fmt, estado, letra_numero or '', b[7], b[8], b[9], b[10],
                        editorial or '', tamano or '', paginas or ''
                    )
                ))
                if ejemplares_val <= 0:
                    self.book_tree.item(item_id, tags=('sin_stock',))

            total_disponibles = sum(int(b[2] or 0) for b in books)
            total_en_prestamo_filtrado = 0
            for b in books:
                try:
                    _total, activos, _disp = self.db.get_available_copies(b[0])
                    total_en_prestamo_filtrado += activos
                except Exception:
                    pass
            total_libros = total_disponibles + total_en_prestamo_filtrado

            if keyword:
                self.book_search_status_label.config(
                    text=f"Títulos encontrados: {len(books)} | Libros encontrados: {total_libros}")
            else:
                self.book_search_status_label.config(
                    text=f"Total de títulos: {len(books)} | Total de libros: {total_libros}")
            if hasattr(self, 'book_en_prestamo_label'):
                self.book_en_prestamo_label.config(text=f"Total en préstamo: {total_en_prestamo_filtrado}")
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def _on_book_search_keyrelease(self, event=None):
        """Se ejecuta mientras se escribe en el buscador de Registro de
        Libros: filtra la tabla en vivo y muestra sugerencias de títulos
        relacionados con lo que se va escribiendo."""
        if event is not None and event.keysym in ('Up', 'Down', 'Return', 'Escape'):
            return
        keyword = self.book_search_entry.get().strip()
        if not keyword:
            self._hide_book_suggestions()
            self.refresh_books()
            return
        self.filter_books_tab()
        self._show_book_suggestions(keyword)

    def _show_book_suggestions(self, keyword):
        """Muestra, debajo del campo de búsqueda, una lista desplegable con
        los títulos de libros que coinciden con lo escrito hasta el momento."""
        try:
            resultados = self.db.search_books('Título', keyword)
        except Exception:
            resultados = []

        titulos = []
        for b in resultados:
            t = b[7] if len(b) > 7 else ''
            if t and t not in titulos:
                titulos.append(t)
            if len(titulos) >= 8:
                break

        if not titulos:
            self._hide_book_suggestions()
            return

        self._book_suggest_list.delete(0, tk.END)
        for t in titulos:
            self._book_suggest_list.insert(tk.END, t)

        entry_h = self.book_search_entry.winfo_height()
        entry_w = self.book_search_entry.winfo_width()
        self._book_suggest_list.place(x=0, y=entry_h, width=max(entry_w, 260))
        self._book_suggest_list.lift()

    def _hide_book_suggestions(self):
        try:
            self._book_suggest_list.place_forget()
        except Exception:
            pass

    def _on_book_suggestion_pick(self, event=None):
        sel = self._book_suggest_list.curselection()
        if not sel:
            return
        titulo = self._book_suggest_list.get(sel[0])
        self.book_search_entry.delete(0, tk.END)
        self.book_search_entry.insert(0, titulo)
        self.book_search_field.set('Título')
        self._hide_book_suggestions()
        self.filter_books_tab()

                                                           
    def create_students_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="👨‍🎓 Registro de Alumnos")

        form = ttk.LabelFrame(tab, text="Agregar/Editar Alumno", padding=15)
        form.pack(fill='x', padx=10, pady=5)

        ttk.Label(form, text="N° Control:", width=12, anchor='e').grid(row=0, column=0, sticky='e', padx=5, pady=3)
        self.student_control = ttk.Entry(form, width=20)
        self.student_control.grid(row=0, column=1, padx=5, sticky='w')

        ttk.Label(form, text="Nombre:", width=8, anchor='e').grid(row=0, column=2, sticky='e', padx=5, pady=3)
        self.student_name = ttk.Entry(form, width=35)
        self.student_name.grid(row=0, column=3, columnspan=3, padx=5, sticky='w')

        ttk.Separator(form, orient='horizontal').grid(row=1, column=0, columnspan=6, sticky='ew', pady=5)

        ttk.Label(form, text="Carrera:", width=12, anchor='e').grid(row=2, column=0, sticky='e', padx=5, pady=3)
        self.student_career = ttk.Entry(form, width=30)
        self.student_career.grid(row=2, column=1, columnspan=2, padx=5, sticky='w')

        ttk.Label(form, text="Grado:", width=15, anchor='e').grid(row=2, column=3, sticky='e', padx=5, pady=3)
        self.student_grado = ttk.Entry(form, width=6)
        self.student_grado.grid(row=2, column=4, padx=(5, 2), sticky='w')

        ttk.Label(form, text="Grupo:", width=6, anchor='e').grid(row=2, column=5, sticky='e', padx=(2, 2), pady=3)
        self.student_grupo_letra = ttk.Entry(form, width=6)
        self.student_grupo_letra.grid(row=2, column=6, padx=5, sticky='w')

        ttk.Label(form, text="Sexo:", width=6, anchor='e').grid(row=3, column=0, sticky='e', padx=5, pady=3)
        self.student_sex = ttk.Combobox(form, values=['M', 'F'], state='readonly', width=5)
        self.student_sex.grid(row=3, column=1, padx=5, sticky='w')
        self.student_sex.set('M')

        btn_frame = ttk.Frame(form)
        btn_frame.grid(row=4, column=0, columnspan=7, pady=10)
        self.student_add_btn = ttk.Button(btn_frame, text="Agregar", command=self.add_student)
        self.student_add_btn.pack(side='left', padx=5)
        self.student_update_btn = ttk.Button(btn_frame, text="Actualizar", command=self.update_student)
        self.student_update_btn.pack(side='left', padx=5)
        self.student_delete_btn = ttk.Button(btn_frame, text="Eliminar", command=self.delete_student)
        self.student_delete_btn.pack(side='left', padx=5)
        self.student_clear_btn = ttk.Button(btn_frame, text="Limpiar", command=self.clear_student_form)
        self.student_clear_btn.pack(side='left', padx=5)
        self.student_load_btn = ttk.Button(btn_frame, text="Cargar seleccionado", command=self.load_student_from_tree)
        self.student_load_btn.pack(side='left', padx=5)
        self.student_semester_btn = ttk.Button(btn_frame, text="🔄 Cambio de Semestre", command=self.open_semester_change_dialog)
        self.student_semester_btn.pack(side='left', padx=5)
        self.student_groups_btn = ttk.Button(btn_frame, text="📋 Gestionar Grupos", command=self.open_manage_groups_dialog)
        self.student_groups_btn.pack(side='left', padx=5)

        search_frame = ttk.LabelFrame(tab, text="Buscar / Filtrar", padding=10)
        search_frame.pack(fill='x', padx=10, pady=(10, 5), before=form)
        ttk.Label(search_frame, text="🔎 Buscar:").pack(side='left', padx=(0, 5))
        self.student_search_var = tk.StringVar()
        self.student_search_entry = ttk.Entry(search_frame, textvariable=self.student_search_var, width=35)
        self.student_search_entry.pack(side='left', padx=5)
        self.student_search_var.trace_add('write', lambda *a: self.filter_students())
        ttk.Label(search_frame, text="Grado:").pack(side='left', padx=(15, 5))
        self.student_filter_grado = ttk.Combobox(search_frame, values=['Todos'], state='readonly', width=8)
        self.student_filter_grado.pack(side='left', padx=5)
        self.student_filter_grado.set('Todos')
        self.student_filter_grado.bind('<<ComboboxSelected>>', lambda e: self.filter_students())
        ttk.Label(search_frame, text="Grupo:").pack(side='left', padx=(10, 5))
        self.student_filter_grupo = ttk.Combobox(search_frame, values=['Todos'], state='readonly', width=8)
        self.student_filter_grupo.pack(side='left', padx=5)
        self.student_filter_grupo.set('Todos')
        self.student_filter_grupo.bind('<<ComboboxSelected>>', lambda e: self.filter_students())
        self.student_clear_search_btn = ttk.Button(search_frame, text="✖ Limpiar filtro", command=self.clear_student_search)
        self.student_clear_search_btn.pack(side='left', padx=(15, 5))
        self.student_search_count_lbl = ttk.Label(search_frame, text="")
        self.student_search_count_lbl.pack(side='right', padx=5)

        tree_frame = ttk.Frame(tab)
        tree_frame.pack(fill='both', expand=True, padx=10, pady=5)

        cols = ('N° Control', 'Nombre', 'Carrera', 'Grado', 'Grupo', 'Sexo')
        self.student_tree = ttk.Treeview(tree_frame, columns=cols, show='headings', height=12)
        col_widths = [120, 200, 150, 60, 60, 60]
        for col, w in zip(cols, col_widths):
            self.student_tree.heading(col, text=col)
            self.student_tree.column(col, width=w)
        self.student_tree.grid(row=0, column=0, sticky='nsew')
        scroll = tk.Scrollbar(tree_frame, orient='vertical', command=self.student_tree.yview, width=22, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.grid(row=0, column=1, sticky='ns')
        hscroll = tk.Scrollbar(tree_frame, orient='horizontal', command=self.student_tree.xview, width=22, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        hscroll.grid(row=1, column=0, sticky='ew')
        self.student_tree.configure(yscrollcommand=scroll.set, xscrollcommand=hscroll.set)
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)
        self.student_tree.bind('<Double-1>', self.on_student_select)
        self.refresh_students()

    def clear_student_search(self):
        self.student_search_var.set('')
        self.student_filter_grado.set('Todos')
        self.student_filter_grupo.set('Todos')
        self.filter_students()

    def filter_students(self):
        query = self.student_search_var.get().strip().lower()
        grado_f = self.student_filter_grado.get()
        grupo_f = self.student_filter_grupo.get()

        children = self.student_tree.get_children()
        if children:
            self.student_tree.delete(*children)

        total = 0
        for row in getattr(self, '_all_students_data', []):
            control, name, career, grado, grupo_letra, sex = row
            if grado_f != 'Todos' and str(grado or '') != grado_f:
                continue
            if grupo_f != 'Todos' and str(grupo_letra or '') != grupo_f:
                continue
            if query:
                haystack = ' '.join(str(v) for v in row if v).lower()
                if query not in haystack:
                    continue
            self.student_tree.insert('', 'end', values=row)
            total += 1

        if hasattr(self, 'student_search_count_lbl'):
            self.student_search_count_lbl.config(text=f"{total} alumno(s)")

    def set_students_editable(self, editable):
        state = 'normal' if editable else 'disabled'
        self.student_control.config(state=state)
        self.student_name.config(state=state)
        self.student_career.config(state=state)
        self.student_grado.config(state=state)
        self.student_grupo_letra.config(state=state)
        self.student_sex.config(state='readonly' if editable else 'disabled')
        
        btn_state = 'normal' if editable else 'disabled'
        self.student_add_btn.config(state=btn_state)
        self.student_update_btn.config(state=btn_state)
        self.student_delete_btn.config(state=btn_state)
        self.student_clear_btn.config(state=btn_state)
        self.student_load_btn.config(state=btn_state)
        self.student_semester_btn.config(state=btn_state)
        self.student_groups_btn.config(state=btn_state)

    def add_student(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return
        if not messagebox.askyesno("Confirmar", "¿Agregar este alumno?"):
            return
        control = self.student_control.get().strip()
        name = self.student_name.get().strip()
        if not control or not name:
            messagebox.showerror("Error", "N° Control y Nombre obligatorios")
            return
        career = self.student_career.get().strip() or None
        grado = self.student_grado.get().strip() or None
        grupo_letra = self.student_grupo_letra.get().strip().upper() or None
        sex = self.student_sex.get()

        try:
            if self.db.add_student(control, name, career, None, sex, grado=grado, grupo_letra=grupo_letra):
                messagebox.showinfo("Éxito", "Alumno agregado")
                self.clear_student_form()
                self.refresh_students()
            else:
                messagebox.showerror("Error", "No se pudo agregar")
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def update_student(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return
        sel = self.student_tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un alumno")
            return
        if not messagebox.askyesno("Confirmar", "¿Actualizar este alumno?"):
            return
        item = self.student_tree.item(sel[0])
        control = item['values'][0]
        name = self.student_name.get().strip()
        if not name:
            messagebox.showerror("Error", "Nombre obligatorio")
            return
        career = self.student_career.get().strip() or None
        grado = self.student_grado.get().strip() or None
        grupo_letra = self.student_grupo_letra.get().strip().upper() or None
        sex = self.student_sex.get()

        try:
            if self.db.update_student(control, name, career, None, sex, grado=grado, grupo_letra=grupo_letra):
                messagebox.showinfo("Éxito", "Alumno actualizado")
                self.clear_student_form()
                self.refresh_students()
            else:
                messagebox.showerror("Error", "No se pudo actualizar")
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def delete_student(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return
        sel = self.student_tree.selection()
        if not sel:
            return
        if not messagebox.askyesno("Confirmar", "¿Eliminar este alumno?"):
            return
        item = self.student_tree.item(sel[0])
        control = item['values'][0]
        try:
            if self.db.delete_student(control):
                self.refresh_students()
                messagebox.showinfo("Éxito", "Alumno eliminado")
            else:
                messagebox.showerror("Error", "Tiene préstamos activos")
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def clear_student_form(self):
        self.student_control.delete(0, tk.END)
        self.student_name.delete(0, tk.END)
        self.student_career.delete(0, tk.END)
        self.student_grado.delete(0, tk.END)
        self.student_grupo_letra.delete(0, tk.END)
        self.student_sex.set('M')

    def on_student_select(self, e):
        self.load_student_from_tree()

    def load_student_from_tree(self):
        if not self.edit_mode:
            return
        sel = self.student_tree.selection()
        if not sel:
            return
        v = self.student_tree.item(sel[0])['values']
        self.clear_student_form()
        self.student_control.insert(0, v[0])
        self.student_name.insert(0, v[1])
        self.student_career.insert(0, v[2] if v[2] else '')
        self.student_grado.insert(0, v[3] if v[3] else '')
        self.student_grupo_letra.insert(0, v[4] if v[4] else '')
        self.student_sex.set(v[5] if v[5] else 'M')

    def refresh_students(self):
        try:
            self._all_students_data = []
            grados_set, grupos_set = set(), set()
            for s in self.db.get_all_students():
                control, name, career, grupo_legado, sex, grado, grupo_letra = s
                row = (control, name, career, grado or '', grupo_letra or '', sex)
                self._all_students_data.append(row)
                if grado:
                    grados_set.add(str(grado))
                if grupo_letra:
                    grupos_set.add(str(grupo_letra))

            if hasattr(self, 'student_filter_grado'):
                cur_grado = self.student_filter_grado.get()
                self.student_filter_grado['values'] = ['Todos'] + sorted(grados_set)
                if cur_grado not in self.student_filter_grado['values']:
                    cur_grado = 'Todos'
                self.student_filter_grado.set(cur_grado)
            if hasattr(self, 'student_filter_grupo'):
                cur_grupo = self.student_filter_grupo.get()
                self.student_filter_grupo['values'] = ['Todos'] + sorted(grupos_set)
                if cur_grupo not in self.student_filter_grupo['values']:
                    cur_grupo = 'Todos'
                self.student_filter_grupo.set(cur_grupo)

            if hasattr(self, 'student_search_var'):
                self.filter_students()
            else:
                children = self.student_tree.get_children()
                if children:
                    self.student_tree.delete(*children)
                for row in self._all_students_data:
                    self.student_tree.insert('', 'end', values=row)
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

                                                                       
    def open_semester_change_dialog(self):
        pares = self.db.get_distinct_grados_grupos()
        if not pares:
            messagebox.showinfo("Sin grupos", "No hay alumnos con grado/grupo asignado todavía.")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Cambio de Semestre (masivo)")
        dialog.geometry("820x560")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')

        header = tk.Frame(dialog, bg='#1746A2', height=55)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="🔄 Cambio de Semestre (masivo)", font=('Arial', 13, 'bold'),
                bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        info_lbl = tk.Label(dialog,
            text="Selecciona uno o varios grados/grupos (Ctrl+clic o Shift+clic para varios).\n"
                 "\"+1 Grado\" sube el número de grado de TODOS los seleccionados sin tocar su letra "
                 "(ej. 4°A y 4°B → 5°A y 5°B, cada uno conserva su letra).",
            font=('Arial', 9), bg='#F3F6FC', fg='#1746A2', justify='left')
        info_lbl.pack(anchor='w', padx=15, pady=(10, 5))

        cols = ('Grado', 'Grupo', 'Alumnos')
        tree = ttk.Treeview(dialog, columns=cols, show='headings', height=14, selectmode='extended')
        for col, w in zip(cols, (100, 100, 100)):
            tree.heading(col, text=col)
            tree.column(col, width=w, anchor='center')
        tree.pack(fill='both', expand=True, padx=15, pady=5)

        scroll = tk.Scrollbar(dialog, orient='vertical', command=tree.yview, width=14, bd=0,
                               highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF',
                               activebackground='#1746A2')
        scroll.pack(side='right', fill='y')
        tree.configure(yscrollcommand=scroll.set)

        def _reload():
            tree.delete(*tree.get_children())
            for grado, letra, cantidad in self.db.get_distinct_grados_grupos():
                tree.insert('', 'end', values=(grado or '(sin grado)', letra or '(sin grupo)', cantidad))

        _reload()

        controls_frame = tk.Frame(dialog, bg='#F3F6FC')
        controls_frame.pack(fill='x', padx=15, pady=(6, 0))

        tk.Label(controls_frame, text="Nuevo grado manual (opcional):", font=('Arial', 9),
                 bg='#F3F6FC', fg='#1746A2').pack(side='left', padx=(0, 6))
        manual_grado_entry = ttk.Entry(controls_frame, width=8)
        manual_grado_entry.pack(side='left', padx=(0, 12))
        tk.Label(controls_frame, text="(deja vacío y usa \"+1 Grado\" para avanzar automáticamente)",
                 font=('Arial', 8, 'italic'), bg='#F3F6FC', fg='#2E5AAC').pack(side='left')

        def _selected_pairs():
            """Devuelve [(grado_real_o_None, letra_real_o_None, cantidad), ...]
            para las filas seleccionadas, restaurando None donde se mostró
            el texto '(sin grado)'/'(sin grupo)'."""
            out = []
            for item_id in tree.selection():
                grado_disp, letra_disp, cantidad = tree.item(item_id)['values']
                grado = None if grado_disp == '(sin grado)' else str(grado_disp)
                letra = None if letra_disp == '(sin grupo)' else str(letra_disp)
                out.append((grado, letra, cantidad))
            return out

        def _bump_grade(grado):
            """Suma 1 al grado si es numérico; si no lo es, lo deja igual
            y se avisa al usuario (no se puede adivinar el siguiente valor)."""
            try:
                return str(int(grado) + 1)
            except (TypeError, ValueError):
                return grado

        def aplicar_avance(modo):
            seleccion = _selected_pairs()
            if not seleccion:
                messagebox.showerror("Error", "Selecciona al menos un grado/grupo de la lista", parent=dialog)
                return

            manual_grado = manual_grado_entry.get().strip()
            if modo == 'manual' and not manual_grado:
                messagebox.showerror("Error", "Escribe el nuevo grado en el campo de arriba, o usa \"+1 Grado\"", parent=dialog)
                return

            cambios = []
            no_numericos = []
            for grado_actual, letra_actual, cantidad in seleccion:
                if modo == 'auto':
                    grado_nuevo = _bump_grade(grado_actual)
                    if grado_nuevo == grado_actual:
                        no_numericos.append(f"{grado_actual or '(sin grado)'} {letra_actual or ''}")
                        continue
                else:
                    grado_nuevo = manual_grado
                cambios.append((grado_actual, letra_actual, grado_nuevo, letra_actual, cantidad))

            if no_numericos:
                messagebox.showwarning(
                    "Grados no numéricos",
                    "No se pudo calcular '+1' para estos grados (no son números), se omitieron:\n"
                    + "\n".join(f"• {n}" for n in no_numericos),
                    parent=dialog
                )
            if not cambios:
                return

            resumen = "Se aplicarán los siguientes cambios (la letra de grupo NO se modifica):\n\n"
            for grado_actual, letra_actual, grado_nuevo, letra_igual, cantidad in cambios:
                resumen += f"• {grado_actual or '(sin grado)'} {letra_actual or ''} → {grado_nuevo} {letra_igual or ''}  ({cantidad} alumno(s))\n"
            resumen += "\nEsta acción no se puede deshacer. ¿Desea continuar?"
            if not messagebox.askyesno("Confirmar Cambio de Semestre", resumen, parent=dialog):
                return

            total_actualizados = 0
            errores = []
            for grado_actual, letra_actual, grado_nuevo, letra_igual, cantidad in cambios:
                try:
                    n = self.db.rename_grado_grupo(grado_actual, letra_actual, grado_nuevo, letra_igual)
                    total_actualizados += n
                except Exception as e:
                    errores.append(f"{grado_actual or '(sin grado)'} {letra_actual or ''}: {e}")

            self.refresh_students()
            _reload()

            msg = f"Proceso terminado.\n\n✓ {total_actualizados} alumno(s) actualizados."
            if errores:
                msg += "\n\n⚠️ Errores:\n" + "\n".join(f"• {e}" for e in errores)
            messagebox.showinfo("Resultado", msg, parent=dialog)

        def aplicar_baja():
            seleccion = _selected_pairs()
            if not seleccion:
                messagebox.showerror("Error", "Selecciona al menos un grado/grupo de la lista", parent=dialog)
                return

            resumen = "Se ELIMINARÁN todos los alumnos de:\n\n"
            for grado_actual, letra_actual, cantidad in seleccion:
                resumen += f"• {grado_actual or '(sin grado)'} {letra_actual or ''}  ({cantidad} alumno(s))\n"
            resumen += "\nLos alumnos con préstamos activos NO se eliminarán. Esta acción no se puede deshacer. ¿Continuar?"
            if not messagebox.askyesno("Confirmar Baja Masiva", resumen, parent=dialog):
                return

            total_eliminados = 0
            bloqueados = []
            errores = []
            for grado_actual, letra_actual, cantidad in seleccion:
                try:
                    ok, detalle = self.db.delete_grado_grupo(grado_actual, letra_actual)
                    if ok:
                        total_eliminados += cantidad
                    else:
                        bloqueados.extend(detalle)
                except Exception as e:
                    errores.append(f"{grado_actual or '(sin grado)'} {letra_actual or ''}: {e}")

            self.refresh_students()
            _reload()

            msg = f"Proceso terminado.\n\n✓ {total_eliminados} alumno(s) eliminados."
            if bloqueados:
                msg += "\n\n⚠️ No se pudieron eliminar (tienen préstamos activos):\n" + "\n".join(f"• {n}" for n in bloqueados)
            if errores:
                msg += "\n\n⚠️ Errores:\n" + "\n".join(f"• {e}" for e in errores)
            messagebox.showinfo("Resultado", msg, parent=dialog)

        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(fill='x', padx=15, pady=12)

        tk.Button(btn_frame, text="⬆️ +1 Grado (mantiene letra)",
                  bg='#27ae60', fg='white', bd=0, padx=15, pady=6,
                  activebackground='#229954', cursor='hand2',
                  command=lambda: aplicar_avance('auto')).pack(side='left', padx=5)

        tk.Button(btn_frame, text="✏️ Aplicar grado manual (mantiene letra)",
                  bg='#2980b9', fg='white', bd=0, padx=15, pady=6,
                  activebackground='#1f6391', cursor='hand2',
                  command=lambda: aplicar_avance('manual')).pack(side='left', padx=5)

        tk.Button(btn_frame, text="🗑️ Dar de baja seleccionados",
                  bg='#c0392b', fg='white', bd=0, padx=15, pady=6,
                  activebackground='#922b21', cursor='hand2',
                  command=aplicar_baja).pack(side='left', padx=5)

        tk.Button(btn_frame, text="Cerrar",
                  bg='#7f8c8d', fg='white', bd=0, padx=15, pady=6,
                  activebackground='#95a5a6', cursor='hand2',
                  command=dialog.destroy).pack(side='left', padx=5)

    def open_manage_groups_dialog(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Gestionar Grupos")
        dialog.geometry("700x540")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')
        dialog.update_idletasks()
        dialog.geometry(f"+{(dialog.winfo_screenwidth()-700)//2}+{(dialog.winfo_screenheight()-540)//2}")

        header = tk.Frame(dialog, bg='#1746A2', height=55)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="📋 Gestionar Grupos", font=('Arial', 13, 'bold'),
                bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        info_lbl = tk.Label(dialog,
                             text="Grados y grupos detectados automáticamente entre los alumnos registrados.\n"
                                  "Selecciona uno para eliminarlo o cambiarlo rápidamente.",
                             font=('Arial', 9, 'italic'), bg='#F3F6FC', fg='#2E5AAC', justify='left')
        info_lbl.pack(anchor='w', padx=15, pady=(10, 5))

                                                                                       
        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(side='bottom', fill='x', padx=15, pady=10)

                                                
        tree_frame = tk.Frame(dialog, bg='#F3F6FC')
        tree_frame.pack(fill='both', expand=True, padx=15, pady=(0, 5))

        cols = ('Grado', 'Grupo', 'N° Alumnos')
        tree = ttk.Treeview(tree_frame, columns=cols, show='headings', height=14)
        col_widths = [150, 150, 180]
        for col, w in zip(cols, col_widths):
            tree.heading(col, text=col)
            tree.column(col, width=w, anchor='center')

        scroll = tk.Scrollbar(tree_frame, orient='vertical', command=tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        tree.pack(side='left', fill='both', expand=True)

        def cargar_grupos():
            for row in tree.get_children():
                tree.delete(row)
            datos = self.db.get_distinct_grados_grupos()
            if not datos:
                tk.Label(dialog, text="").pack()                                 
            for grado, letra, cantidad in datos:
                tree.insert('', 'end', values=(grado or '—', letra or '—', cantidad))
            return datos

        datos_iniciales = cargar_grupos()
        if not datos_iniciales:
            messagebox.showinfo("Sin grupos", "No hay alumnos con grado/grupo asignado todavía.", parent=dialog)

        def get_seleccion():
            sel = tree.selection()
            if not sel:
                messagebox.showerror("Error", "Selecciona un grado y grupo de la lista", parent=dialog)
                return None
            values = tree.item(sel[0])['values']
                                                                                  
            grado = str(values[0]) if str(values[0]) != '—' else ''
            letra = str(values[1]) if str(values[1]) != '—' else ''
            return grado, letra

        def eliminar_grupo():
            sel_data = get_seleccion()
            if sel_data is None:
                return
            grado, letra = sel_data
            etiqueta = self.db.combine_grado_grupo(grado, letra) or "(sin grado/grupo)"

            students = self.db.get_students_by_grado_grupo(grado, letra)
            cantidad = len(students)
            if cantidad == 0:
                messagebox.showinfo("Sin alumnos", "Este grupo ya no tiene alumnos.", parent=dialog)
                cargar_grupos()
                return

            if not messagebox.askyesno(
                "Confirmar eliminación",
                f"¿Eliminar TODOS los {cantidad} alumno(s) del grupo \"{etiqueta}\"?\n\n"
                "Esta acción no se puede deshacer.",
                parent=dialog
            ):
                return

            ok, con_prestamos = self.db.delete_grado_grupo(grado, letra)
            if ok:
                messagebox.showinfo("Éxito", f"Se eliminaron {cantidad} alumno(s) del grupo \"{etiqueta}\".", parent=dialog)
                audit("GRUPO_ELIMINADO", self.current_user,
                      f"Se eliminó el grupo '{etiqueta}' con {cantidad} alumno(s) por '{self.current_user}'.")
                self.refresh_students()
                cargar_grupos()
            else:
                msg = f"No se eliminó ningún alumno del grupo \"{etiqueta}\" porque " \
                      f"{len(con_prestamos)} alumno(s) tienen préstamos activos:\n\n" +\
                      "\n".join(f"• {n}" for n in con_prestamos) +\
                      "\n\nPrimero registra la devolución de esos préstamos."
                messagebox.showwarning("No se pudo eliminar", msg, parent=dialog)

        def cambiar_grupo():
            sel_data = get_seleccion()
            if sel_data is None:
                return
            grado_actual, letra_actual = sel_data
            etiqueta_actual = self.db.combine_grado_grupo(grado_actual, letra_actual) or "(sin grado/grupo)"

            cantidad = len(self.db.get_students_by_grado_grupo(grado_actual, letra_actual))
            if cantidad == 0:
                messagebox.showinfo("Sin alumnos", "Este grupo ya no tiene alumnos.", parent=dialog)
                cargar_grupos()
                return

            cambio_dialog = tk.Toplevel(dialog)
            cambio_dialog.title("Cambiar Grado y Grupo")
            cambio_dialog.geometry("380x220")
            cambio_dialog.transient(dialog)
            cambio_dialog.grab_set()
            cambio_dialog.configure(bg='#F3F6FC')

            tk.Label(cambio_dialog, text=f"Grupo actual: {etiqueta_actual}  ({cantidad} alumno(s))",
                     font=('Arial', 10, 'bold'), bg='#F3F6FC', fg='#1746A2').pack(pady=(15, 10))

            form = ttk.Frame(cambio_dialog)
            form.pack(pady=5)

            ttk.Label(form, text="Nuevo grado:").grid(row=0, column=0, sticky='e', padx=5, pady=5)
            nuevo_grado_entry = ttk.Entry(form, width=10)
            nuevo_grado_entry.insert(0, grado_actual)
            nuevo_grado_entry.grid(row=0, column=1, padx=5, pady=5, sticky='w')

            ttk.Label(form, text="Nuevo grupo:").grid(row=1, column=0, sticky='e', padx=5, pady=5)
            nuevo_letra_entry = ttk.Entry(form, width=10)
            nuevo_letra_entry.insert(0, letra_actual)
            nuevo_letra_entry.grid(row=1, column=1, padx=5, pady=5, sticky='w')

            def confirmar_cambio():
                nuevo_grado = nuevo_grado_entry.get().strip()
                nuevo_letra = nuevo_letra_entry.get().strip().upper()
                if not nuevo_grado and not nuevo_letra:
                    messagebox.showerror("Error", "Indica al menos grado o grupo", parent=cambio_dialog)
                    return
                nueva_etiqueta = self.db.combine_grado_grupo(nuevo_grado, nuevo_letra)
                if not messagebox.askyesno(
                    "Confirmar cambio",
                    f"¿Cambiar {cantidad} alumno(s) de \"{etiqueta_actual}\" a \"{nueva_etiqueta}\"?",
                    parent=cambio_dialog
                ):
                    return
                filas = self.db.rename_grado_grupo(grado_actual, letra_actual, nuevo_grado, nuevo_letra)
                messagebox.showinfo("Éxito", f"Se actualizaron {filas} alumno(s) a \"{nueva_etiqueta}\".", parent=dialog)
                audit("GRUPO_CAMBIADO", self.current_user,
                      f"Se cambió el grupo '{etiqueta_actual}' a '{nueva_etiqueta}' afectando {filas} alumno(s), realizado por '{self.current_user}'.")
                cambio_dialog.destroy()
                self.refresh_students()
                cargar_grupos()

            btns = tk.Frame(cambio_dialog, bg='#F3F6FC')
            btns.pack(pady=15)
            tk.Button(btns, text="✅ Aplicar", bg='#27ae60', fg='white', bd=0, padx=15, pady=5,
                      activebackground='#229954', cursor='hand2', command=confirmar_cambio).pack(side='left', padx=5)
            tk.Button(btns, text="Cancelar", bg='#7f8c8d', fg='white', bd=0, padx=15, pady=5,
                      activebackground='#95a5a6', cursor='hand2', command=cambio_dialog.destroy).pack(side='left', padx=5)

        def ver_alumnos():
            sel_data = get_seleccion()
            if sel_data is None:
                return
            grado, letra = sel_data
            etiqueta = self.db.combine_grado_grupo(grado, letra) or "(sin grado/grupo)"
            students = self.db.get_students_by_grado_grupo(grado, letra)
            if not students:
                messagebox.showinfo("Sin alumnos", "Este grupo ya no tiene alumnos.", parent=dialog)
                return

            ver_dialog = tk.Toplevel(dialog)
            ver_dialog.title(f"Alumnos del grupo {etiqueta}")
            ver_dialog.geometry("520x400")
            ver_dialog.transient(dialog)
            ver_dialog.grab_set()
            ver_dialog.configure(bg='#F3F6FC')

            tk.Label(ver_dialog, text=f"Alumnos del grupo {etiqueta}", font=('Arial', 11, 'bold'),
                     bg='#F3F6FC', fg='#1746A2').pack(pady=10)

            cols2 = ('N° Control', 'Nombre', 'Carrera', 'Sexo')
            tree2 = ttk.Treeview(ver_dialog, columns=cols2, show='headings', height=14)
            for col, w in zip(cols2, [110, 220, 130, 50]):
                tree2.heading(col, text=col)
                tree2.column(col, width=w)
            tree2.pack(fill='both', expand=True, padx=15, pady=5)
            for s in students:
                control, name, career, _grupo, sex, _grado, _letra = s
                tree2.insert('', 'end', values=(control, name, career or '—', sex or 'M'))

            tk.Button(ver_dialog, text="Cerrar", bg='#7f8c8d', fg='white', bd=0, padx=15, pady=5,
                      activebackground='#95a5a6', cursor='hand2', command=ver_dialog.destroy).pack(pady=10)

        for text, bg, abg, cmd in [
            ("👁  Ver Alumnos",        '#2c83c4', '#1f6493', ver_alumnos),
            ("✏  Cambiar Grado/Grupo", '#e67e22', '#ca6510', cambiar_grupo),
            ("🗑  Eliminar Grupo",      '#c0392b', '#922b21', eliminar_grupo),
            ("🔄 Actualizar",           '#7f8c8d', '#95a5a6', cargar_grupos),
            ("Cerrar",                  '#1746A2', '#2563C2', dialog.destroy),
        ]:
            tk.Button(btn_frame, text=text, bg=bg, fg='white', bd=0,
                      padx=10, pady=7, activebackground=abg,
                      cursor='hand2', command=cmd,
                      font=('Arial', 9)).pack(side='left', padx=4, expand=True, fill='x')

                                                            
    def create_staff_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="👔 Registro de Personal")

        form = ttk.LabelFrame(tab, text="Agregar/Editar Personal", padding=15)
        form.pack(fill='x', padx=10, pady=5)

        ttk.Label(form, text="Nombre:", width=10, anchor='e').grid(row=0, column=0, sticky='e', padx=5, pady=3)
        self.staff_name = ttk.Entry(form, width=40)
        self.staff_name.grid(row=0, column=1, columnspan=3, padx=5, sticky='w')

        ttk.Separator(form, orient='horizontal').grid(row=1, column=0, columnspan=5, sticky='ew', pady=5)

        ttk.Label(form, text="Puesto:", width=10, anchor='e').grid(row=2, column=0, sticky='e', padx=5, pady=3)
        self.staff_position = ttk.Entry(form, width=30)
        self.staff_position.grid(row=2, column=1, padx=5, sticky='w')

        ttk.Label(form, text="Sexo:", width=6, anchor='e').grid(row=2, column=2, sticky='e', padx=5, pady=3)
        self.staff_sex = ttk.Combobox(form, values=['M', 'F'], state='readonly', width=5)
        self.staff_sex.grid(row=2, column=3, padx=5, sticky='w')
        self.staff_sex.set('M')

        ttk.Label(form, text="RFC:", width=10, anchor='e').grid(row=3, column=0, sticky='e', padx=5, pady=3)
        self.staff_rfc = ttk.Entry(form, width=20)
        self.staff_rfc.grid(row=3, column=1, padx=5, sticky='w')

        btn_frame = ttk.Frame(form)
        btn_frame.grid(row=4, column=0, columnspan=5, pady=10)
        self.staff_add_btn = ttk.Button(btn_frame, text="Agregar", command=self.add_staff)
        self.staff_add_btn.pack(side='left', padx=5)
        self.staff_update_btn = ttk.Button(btn_frame, text="Actualizar", command=self.update_staff)
        self.staff_update_btn.pack(side='left', padx=5)
        self.staff_delete_btn = ttk.Button(btn_frame, text="Eliminar", command=self.delete_staff)
        self.staff_delete_btn.pack(side='left', padx=5)
        self.staff_clear_btn = ttk.Button(btn_frame, text="Limpiar", command=self.clear_staff_form)
        self.staff_clear_btn.pack(side='left', padx=5)
        self.staff_load_btn = ttk.Button(btn_frame, text="Cargar seleccionado", command=self.load_staff_from_tree)
        self.staff_load_btn.pack(side='left', padx=5)

        search_frame = ttk.LabelFrame(tab, text="Buscar / Filtrar", padding=10)
        search_frame.pack(fill='x', padx=10, pady=(10, 5), before=form)
        ttk.Label(search_frame, text="🔎 Buscar:").pack(side='left', padx=(0, 5))
        self.staff_search_var = tk.StringVar()
        self.staff_search_entry = ttk.Entry(search_frame, textvariable=self.staff_search_var, width=35)
        self.staff_search_entry.pack(side='left', padx=5)
        self.staff_search_var.trace_add('write', lambda *a: self.filter_staff())
        ttk.Label(search_frame, text="Puesto:").pack(side='left', padx=(15, 5))
        self.staff_filter_position = ttk.Combobox(search_frame, values=['Todos'], state='readonly', width=20)
        self.staff_filter_position.pack(side='left', padx=5)
        self.staff_filter_position.set('Todos')
        self.staff_filter_position.bind('<<ComboboxSelected>>', lambda e: self.filter_staff())
        self.staff_clear_search_btn = ttk.Button(search_frame, text="✖ Limpiar filtro", command=self.clear_staff_search)
        self.staff_clear_search_btn.pack(side='left', padx=(15, 5))
        self.staff_search_count_lbl = ttk.Label(search_frame, text="")
        self.staff_search_count_lbl.pack(side='right', padx=5)

        tree_frame = ttk.Frame(tab)
        tree_frame.pack(fill='both', expand=True, padx=10, pady=5)

        cols = ('RFC', 'Nombre', 'Puesto', 'Sexo')
        self.staff_tree = ttk.Treeview(tree_frame, columns=cols, show='headings', height=12)
        col_widths = [120, 250, 200, 60]
        for col, w in zip(cols, col_widths):
            self.staff_tree.heading(col, text=col)
            self.staff_tree.column(col, width=w)
        self.staff_tree.grid(row=0, column=0, sticky='nsew')
        scroll = tk.Scrollbar(tree_frame, orient='vertical', command=self.staff_tree.yview, width=22, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.grid(row=0, column=1, sticky='ns')
        hscroll = tk.Scrollbar(tree_frame, orient='horizontal', command=self.staff_tree.xview, width=22, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        hscroll.grid(row=1, column=0, sticky='ew')
        self.staff_tree.configure(yscrollcommand=scroll.set, xscrollcommand=hscroll.set)
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)
        self.staff_tree.bind('<Double-1>', self.on_staff_select)
        self.refresh_staff()

    def clear_staff_search(self):
        self.staff_search_var.set('')
        self.staff_filter_position.set('Todos')
        self.filter_staff()

    def filter_staff(self):
        query = self.staff_search_var.get().strip().lower()
        position_f = self.staff_filter_position.get()

        children = self.staff_tree.get_children()
        if children:
            self.staff_tree.delete(*children)

        total = 0
        for db_id, row in getattr(self, '_all_staff_data', []):
            rfc, name, position, sex = row
            if position_f != 'Todos' and str(position or '') != position_f:
                continue
            if query:
                haystack = ' '.join(str(v) for v in row if v).lower()
                if query not in haystack:
                    continue
            self.staff_tree.insert('', 'end', iid=str(db_id), values=row)
            total += 1

        if hasattr(self, 'staff_search_count_lbl'):
            self.staff_search_count_lbl.config(text=f"{total} registro(s)")

    def set_staff_editable(self, editable):
        state = 'normal' if editable else 'disabled'
        self.staff_name.config(state=state)
        self.staff_position.config(state=state)
        self.staff_sex.config(state='readonly' if editable else 'disabled')
        self.staff_rfc.config(state=state)
        
        btn_state = 'normal' if editable else 'disabled'
        self.staff_add_btn.config(state=btn_state)
        self.staff_update_btn.config(state=btn_state)
        self.staff_delete_btn.config(state=btn_state)
        self.staff_clear_btn.config(state=btn_state)
        self.staff_load_btn.config(state=btn_state)

    def add_staff(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return
        if not messagebox.askyesno("Confirmar", "¿Agregar este personal?"):
            return
        name = self.staff_name.get().strip()
        if not name:
            messagebox.showerror("Error", "Nombre obligatorio")
            return
        position = self.staff_position.get().strip() or None
        sex = self.staff_sex.get()
        rfc = self.staff_rfc.get().strip().upper() or None

                                                                     
        if not rfc:
            messagebox.showerror("Error", "El RFC es obligatorio (se usa como identificador para eliminar al personal)")
            return
        if self.db.get_staff_by_rfc(rfc):
            messagebox.showerror("Error", f"Ya existe personal registrado con el RFC {rfc}")
            return

        try:
            result = self.db.add_staff(name, position, sex, rfc)
            if result is not None:
                messagebox.showinfo("Éxito", "Personal agregado")
                self.clear_staff_form()
                self.refresh_staff()
            else:
                messagebox.showerror("Error", "No se pudo agregar")
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def update_staff(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return
        sel = self.staff_tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un personal")
            return
        if not messagebox.askyesno("Confirmar", "¿Actualizar este personal?"):
            return
        staff_id = sel[0]
        name = self.staff_name.get().strip()
        if not name:
            messagebox.showerror("Error", "Nombre obligatorio")
            return
        position = self.staff_position.get().strip() or None
        sex = self.staff_sex.get()
        rfc = self.staff_rfc.get().strip().upper() or None

                                                                     
        if not rfc:
            messagebox.showerror("Error", "El RFC es obligatorio (se usa como identificador para eliminar al personal)")
            return
        existing = self.db.get_staff_by_rfc(rfc)
        if existing and str(existing[0]) != str(staff_id):
            messagebox.showerror("Error", f"Ya existe otro personal registrado con el RFC {rfc}")
            return

        try:
            self.db.update_staff(staff_id, name, position, sex, rfc)
            messagebox.showinfo("Éxito", "Personal actualizado")
            self.clear_staff_form()
            self.refresh_staff()
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def delete_staff(self):
        if not self.edit_mode or self.user_role not in ['admin', 'superadmin']:
            messagebox.showerror("Acceso Denegado", "No tienes permisos")
            return
        sel = self.staff_tree.selection()
        if not sel:
            return
        item = self.staff_tree.item(sel[0])
        v = item['values']
                                                                    
                                                          
        rfc = v[0] if len(v) > 0 and v[0] else None
        if not rfc:
            messagebox.showerror(
                "Error",
                "Este registro no tiene RFC asignado. Actualízalo con su RFC antes de poder eliminarlo."
            )
            return
        if not messagebox.askyesno("Confirmar", f"¿Eliminar al personal con RFC {rfc}?"):
            return
        try:
            result = self.db.delete_staff_by_rfc(rfc)
            if result is None:
                messagebox.showerror("Error", f"No se encontró personal con RFC {rfc}")
            elif result:
                self.refresh_staff()
                messagebox.showinfo("Éxito", "Personal eliminado")
            else:
                messagebox.showerror("Error", "Tiene préstamos activos")
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def clear_staff_form(self):
        self.staff_name.delete(0, tk.END)
        self.staff_position.delete(0, tk.END)
        self.staff_sex.set('M')
        self.staff_rfc.delete(0, tk.END)

    def on_staff_select(self, e):
        self.load_staff_from_tree()

    def load_staff_from_tree(self):
        if not self.edit_mode:
            return
        sel = self.staff_tree.selection()
        if not sel:
            return
        v = self.staff_tree.item(sel[0])['values']
        self.clear_staff_form()
        self.staff_name.insert(0, v[1])
        self.staff_position.insert(0, v[2] if v[2] else '')
        self.staff_sex.set(v[3] if v[3] in ('M', 'F') else 'M')
        if len(v) > 0 and v[0]:
            self.staff_rfc.insert(0, v[0])

    def refresh_staff(self):
        try:
            self._all_staff_data = []
            positions_set = set()
            for s in self.db.get_all_staff():
                db_id, name, position, sex, rfc = s
                row = (rfc, name, position, sex)
                self._all_staff_data.append((db_id, row))
                if position:
                    positions_set.add(str(position))

            if hasattr(self, 'staff_filter_position'):
                cur_pos = self.staff_filter_position.get()
                self.staff_filter_position['values'] = ['Todos'] + sorted(positions_set)
                if cur_pos not in self.staff_filter_position['values']:
                    cur_pos = 'Todos'
                self.staff_filter_position.set(cur_pos)

            if hasattr(self, 'staff_search_var'):
                self.filter_staff()
            else:
                children = self.staff_tree.get_children()
                if children:
                    self.staff_tree.delete(*children)
                for db_id, row in self._all_staff_data:
                    self.staff_tree.insert('', 'end', iid=str(db_id), values=row)
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

                                                             
    def show_acquisition_lookup(self):
        """Ventana para consultar qué números de adquisición están en uso
        (y por qué libro) y cuáles quedan disponibles. Como al eliminar un
        libro su fila desaparece de la base, sus números de adquisición
        quedan libres automáticamente para poder reutilizarse."""
        win = tk.Toplevel(self.root)
        win.title("Números de Adquisición")
        win.geometry("560x620")
        win.minsize(480, 480)
        win.transient(self.root)
        win.configure(bg='#F3F6FC')

        header = tk.Frame(win, bg='#1746A2', height=50)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="🔢 Números de Adquisición", font=('Arial', 12, 'bold'),
                 bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        check_frame = ttk.LabelFrame(win, text="Verificar un número", padding=10)
        check_frame.pack(fill='x', padx=10, pady=10)

        ttk.Label(check_frame, text="No. de adquisición:").grid(row=0, column=0, padx=5, pady=5, sticky='e')
        entry = ttk.Entry(check_frame, width=20)
        entry.grid(row=0, column=1, padx=5, pady=5, sticky='w')

        result_lbl = tk.Label(check_frame, text="", bg='#F3F6FC', font=('Arial', 10),
                               justify='left', wraplength=500)
        result_lbl.grid(row=1, column=0, columnspan=3, sticky='w', padx=5, pady=(5, 0))

        def _verificar():
            numero = entry.get().strip()
            if not numero:
                return
            mapa = self.db.get_acquisition_map()
            if numero in mapa:
                bid, titulo = mapa[numero]
                sugeridos = self._suggest_free_adquisiciones(mapa, cerca_de=numero, cantidad=5)
                sug_txt = ", ".join(sugeridos) if sugeridos else "—"
                result_lbl.config(
                    text=f"❌ El número {numero} YA está asignado al libro:\n"
                         f"    \"{titulo}\" (id {bid})\n\n"
                         f"Números disponibles sugeridos: {sug_txt}",
                    fg='#c0392b')
            else:
                result_lbl.config(text=f"✅ El número {numero} está DISPONIBLE, puedes usarlo.",
                                   fg='#27ae60')

        ttk.Button(check_frame, text="Verificar", command=_verificar).grid(row=0, column=2, padx=5)
        entry.bind('<Return>', lambda e: _verificar())

        list_frame = ttk.LabelFrame(win, text="Números en uso actualmente", padding=10)
        list_frame.pack(fill='both', expand=True, padx=10, pady=(0, 10))

        cols = ('Adquisición', 'Libro')
        tree = ttk.Treeview(list_frame, columns=cols, show='headings', height=12)
        tree.heading('Adquisición', text='Adquisición')
        tree.column('Adquisición', width=110, anchor='center')
        tree.heading('Libro', text='Libro')
        tree.column('Libro', width=350)
        tree.pack(side='left', fill='both', expand=True)
        scroll = tk.Scrollbar(list_frame, orient='vertical', command=tree.yview)
        scroll.pack(side='right', fill='y')
        tree.configure(yscrollcommand=scroll.set)

        mapa = self.db.get_acquisition_map()
        try:
            orden = sorted(mapa.keys(), key=lambda n: (0, int(n)) if n.isdigit() else (1, n))
        except Exception:
            orden = sorted(mapa.keys())
        for numero in orden:
            bid, titulo = mapa[numero]
            tree.insert('', 'end', values=(numero, titulo))

        bottom = tk.Frame(win, bg='#F3F6FC')
        bottom.pack(fill='x', padx=10, pady=(0, 10))
        sugeridos_generales = self._suggest_free_adquisiciones(mapa, cerca_de=None, cantidad=8)
        tk.Label(bottom, bg='#F3F6FC', fg='#1746A2', font=('Arial', 9, 'italic'),
                 justify='left', wraplength=520,
                 text=("Sugerencias de números libres: " + ", ".join(sugeridos_generales))
                 if sugeridos_generales else
                 "No hay números en uso todavía; puedes empezar con cualquiera.").pack(anchor='w')
        ttk.Button(bottom, text="Cerrar", command=win.destroy).pack(anchor='e', pady=(8, 0))

    def _suggest_free_adquisiciones(self, mapa, cerca_de=None, cantidad=5):
        """Sugiere números de adquisición libres. Si los números usados son
        numéricos, busca huecos entre el mínimo y el máximo (y, si se pide
        'cerca_de', prioriza los huecos más próximos a ese número) y, si no
        alcanzan, continúa la secuencia después del máximo usado."""
        numericos = sorted(int(n) for n in mapa.keys() if n.isdigit())
        if not numericos:
            return [str(n) for n in range(1, cantidad + 1)]

        usados = set(numericos)
        minimo, maximo = numericos[0], numericos[-1]
        huecos = [n for n in range(minimo, maximo + 1) if n not in usados]

        if cerca_de is not None and cerca_de.isdigit():
            centro = int(cerca_de)
            huecos.sort(key=lambda n: abs(n - centro))

        sugeridos = huecos[:cantidad]
        siguiente = maximo + 1
        while len(sugeridos) < cantidad:
            if siguiente not in usados:
                sugeridos.append(siguiente)
            siguiente += 1
        return [str(n) for n in sugeridos]

    def show_careers_manager(self):
        """Ventana para administrar el catálogo de carreras (agregar,
        modificar, eliminar) usado en los recibos de donación/subsidio."""
        win = tk.Toplevel(self.root)
        win.title("Gestionar Carreras")
        win.geometry("420x480")
        win.minsize(380, 400)
        win.transient(self.root)
        win.configure(bg='#F3F6FC')

        header = tk.Frame(win, bg='#1746A2', height=50)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="🎓 Gestionar Carreras", font=('Arial', 12, 'bold'),
                 bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        list_frame = ttk.Frame(win, padding=10)
        list_frame.pack(fill='both', expand=True)
        listbox = tk.Listbox(list_frame, font=('Arial', 10), activestyle='dotbox')
        listbox.pack(side='left', fill='both', expand=True)
        scroll = tk.Scrollbar(list_frame, orient='vertical', command=listbox.yview)
        scroll.pack(side='right', fill='y')
        listbox.configure(yscrollcommand=scroll.set)

        careers_cache = []

        def _reload():
            listbox.delete(0, 'end')
            careers_cache.clear()
            careers_cache.extend(self.db.get_all_careers())
            for cid, nombre in careers_cache:
                listbox.insert('end', nombre)

        def _agregar():
            nombre = simpledialog.askstring("Nueva carrera", "Nombre de la carrera:", parent=win)
            if nombre is None:
                return
            ok, err = self.db.add_career(nombre.strip().upper())
            if ok:
                _reload()
            else:
                messagebox.showerror("Error", err, parent=win)

        def _editar():
            sel = listbox.curselection()
            if not sel:
                messagebox.showwarning("Aviso", "Selecciona una carrera para modificar", parent=win)
                return
            cid, nombre_actual = careers_cache[sel[0]]
            nuevo = simpledialog.askstring("Modificar carrera", "Nuevo nombre:",
                                            initialvalue=nombre_actual, parent=win)
            if nuevo is None:
                return
            ok, err = self.db.update_career(cid, nuevo.strip().upper())
            if ok:
                _reload()
            else:
                messagebox.showerror("Error", err, parent=win)

        def _eliminar():
            sel = listbox.curselection()
            if not sel:
                messagebox.showwarning("Aviso", "Selecciona una carrera para eliminar", parent=win)
                return
            cid, nombre_actual = careers_cache[sel[0]]
            if messagebox.askyesno("Confirmar", f"¿Eliminar la carrera \"{nombre_actual}\"?", parent=win):
                ok, err = self.db.delete_career(cid)
                if ok:
                    _reload()
                else:
                    messagebox.showerror("Error", err, parent=win)

        btn_frame = tk.Frame(win, bg='#F3F6FC')
        btn_frame.pack(fill='x', padx=10, pady=10)
        tk.Button(btn_frame, text="➕ Agregar", bg='#27ae60', fg='white', bd=0, padx=10, pady=5,
                  cursor='hand2', command=_agregar).pack(side='left', padx=3)
        tk.Button(btn_frame, text="✏️ Modificar", bg='#2980b9', fg='white', bd=0, padx=10, pady=5,
                  cursor='hand2', command=_editar).pack(side='left', padx=3)
        tk.Button(btn_frame, text="🗑️ Eliminar", bg='#c0392b', fg='white', bd=0, padx=10, pady=5,
                  cursor='hand2', command=_eliminar).pack(side='left', padx=3)
        tk.Button(btn_frame, text="Cerrar", bg='#7f8c8d', fg='white', bd=0, padx=10, pady=5,
                  cursor='hand2', command=win.destroy).pack(side='right', padx=3)

        listbox.bind('<Double-1>', lambda e: _editar())
        _reload()

    def _pick_carrera_dialog(self, parent, current_value=''):
        """Diálogo para elegir una carrera del catálogo (o escribir una con
        'OTRO(A)'). Devuelve el nombre elegido, o None si se cancela."""
        careers = self.db.get_all_careers()
        opciones = [nombre for _, nombre in careers] + ["OTRO(A)"]

        win = tk.Toplevel(parent)
        win.title("Elegir Carrera")
        win.geometry("360x430")
        win.transient(parent)
        win.grab_set()
        win.configure(bg='#F3F6FC')

        tk.Label(win, text="Selecciona una carrera:", font=('Arial', 10, 'bold'),
                 bg='#F3F6FC', fg='#15264B').pack(anchor='w', padx=10, pady=(10, 5))

        list_frame = ttk.Frame(win)
        list_frame.pack(fill='both', expand=True, padx=10)
        listbox = tk.Listbox(list_frame, font=('Arial', 10), activestyle='dotbox')
        listbox.pack(side='left', fill='both', expand=True)
        scroll = tk.Scrollbar(list_frame, orient='vertical', command=listbox.yview)
        scroll.pack(side='right', fill='y')
        listbox.configure(yscrollcommand=scroll.set)
        for op in opciones:
            listbox.insert('end', op)
        if current_value in opciones:
            idx = opciones.index(current_value)
            listbox.selection_set(idx)
            listbox.see(idx)

        resultado = {'valor': None}

        def _confirmar():
            sel = listbox.curselection()
            if not sel:
                messagebox.showwarning("Aviso", "Selecciona una opción", parent=win)
                return
            elegido = opciones[sel[0]]
            if elegido == "OTRO(A)":
                texto = simpledialog.askstring("Otra carrera", "Escribe el nombre de la carrera:",
                                                parent=win)
                if not texto or not texto.strip():
                    return
                resultado['valor'] = texto.strip().upper()
            else:
                resultado['valor'] = elegido
            win.destroy()

        listbox.bind('<Double-1>', lambda e: _confirmar())

        btn_frame = tk.Frame(win, bg='#F3F6FC')
        btn_frame.pack(fill='x', padx=10, pady=10)
        tk.Button(btn_frame, text="✅ Elegir", bg='#1746A2', fg='white', bd=0, padx=12, pady=5,
                  cursor='hand2', command=_confirmar).pack(side='left', padx=3)
        tk.Button(btn_frame, text="✖ Cancelar", bg='#7f8c8d', fg='white', bd=0, padx=12, pady=5,
                  cursor='hand2', command=win.destroy).pack(side='left', padx=3)

        win.wait_window()
        return resultado['valor']

    # ------------------------------------------------------------------
    # Pestaña de Búsqueda (NUEVO): libros, alumnos y personal con tabla en
    # tiempo real. Doble clic en una fila = abrirla en su pestaña para editar.
    # ------------------------------------------------------------------
    _SEARCH_SPECS = {
        'Libros': (('Título', 'Autor', 'Dewey', 'Letra y Núm.', 'Adquisición',
                    'Disponibles / Total', 'Estado', 'Año', 'Editorial', 'ISBN'),
                   (260, 160, 80, 90, 150, 120, 110, 60, 130, 110)),
        'Alumnos': (('N° Control', 'Nombre', 'Carrera', 'Grado', 'Grupo', 'Sexo'),
                    (120, 260, 220, 60, 60, 60)),
        'Personal': (('RFC', 'Nombre', 'Puesto', 'Sexo'), (150, 280, 220, 60)),
    }
    _SEARCH_MAX_ROWS = 1000

    def create_search_tab(self):
        tab = ttk.Frame(self.notebook)
        self._search_tab = tab
        self.notebook.add(tab, text="🔎 Búsqueda")
        is_admin = self.user_role in ['admin', 'superadmin']
        cats = ['Libros'] + (['Alumnos', 'Personal'] if is_admin else [])
        self._srch_rows = []
        self._srch_after = None

        top = tk.Frame(tab, bg='#F3F6FC')
        top.pack(fill='x', padx=10, pady=(10, 2))
        tk.Label(top, text="Buscar en:", bg='#F3F6FC', font=('Arial', 10, 'bold'),
                 fg='#1746A2').pack(side='left', padx=(0, 5))
        self._srch_cat = ttk.Combobox(top, values=cats, state='readonly', width=10)
        self._srch_cat.pack(side='left', padx=(0, 12))
        self._srch_cat.set('Libros')
        self._srch_cat.bind('<<ComboboxSelected>>', lambda e: self._search_reload(clear=True))
        tk.Label(top, text="🔍", bg='#F3F6FC', font=('Arial', 11)).pack(side='left')
        self._srch_var = tk.StringVar()
        self._srch_var.trace_add('write', lambda *a: self._search_schedule())
        self._srch_entry = tk.Entry(top, textvariable=self._srch_var, font=('Arial', 11),
                                    relief='solid', bd=1, width=42)
        self._srch_entry.pack(side='left', padx=5, ipady=4)
        tk.Button(top, text="✖ Limpiar", bg='#2E5AAC', fg='white', bd=0, padx=10, pady=3,
                  cursor='hand2', activebackground='#2563C2',
                  command=lambda: (self._srch_var.set(''), self._srch_entry.focus_set())
                  ).pack(side='left', padx=5)
        self._srch_count = tk.Label(top, text="", bg='#F3F6FC', font=('Arial', 9, 'italic'), fg='#1746A2')
        self._srch_count.pack(side='left', padx=10)

        hint = ("💡 Escribe y la tabla se filtra al instante. Doble clic en una fila para abrirla "
                "en su pestaña y editarla (requiere Modo Edición)." if is_admin
                else "💡 Escribe y la tabla se filtra al instante.")
        tk.Label(tab, text=hint, bg='#F3F6FC', fg='#7f8c8d', font=('Arial', 9),
                 anchor='w').pack(fill='x', padx=12, pady=(0, 4))

        tree_frame = ttk.Frame(tab)
        tree_frame.pack(fill='both', expand=True, padx=10, pady=5)
        vsb = tk.Scrollbar(tree_frame, orient='vertical', width=14, bd=0, highlightthickness=0,
                           bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        hsb = tk.Scrollbar(tree_frame, orient='horizontal', width=14, bd=0, highlightthickness=0,
                           bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        self._srch_tree = ttk.Treeview(tree_frame, show='headings',
                                       yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.config(command=self._srch_tree.yview)
        hsb.config(command=self._srch_tree.xview)
        self._srch_tree.tag_configure('sin_stock', foreground='#c0392b')
        self._srch_tree.grid(row=0, column=0, sticky='nsew')
        vsb.grid(row=0, column=1, sticky='ns')
        hsb.grid(row=1, column=0, sticky='ew')
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)
        self._srch_tree.bind('<Double-1>', self._search_on_double_click)

        self.notebook.bind('<<NotebookTabChanged>>', self._on_search_tab_changed, add='+')
        self._search_reload(clear=True)

    def _on_search_tab_changed(self, event=None):
        try:
            if str(self.notebook.select()) == str(self._search_tab):
                self._search_reload()          # datos al día cada vez que se entra
                self._srch_entry.focus_set()
        except Exception:
            pass

    def _search_reload(self, clear=False):
        """Recarga los datos de la categoría elegida y vuelve a filtrar."""
        cat = self._srch_cat.get() or 'Libros'
        cols, widths = self._SEARCH_SPECS[cat]
        tree = self._srch_tree
        tree['columns'] = cols
        for c, w in zip(cols, widths):
            tree.heading(c, text=c)
            tree.column(c, width=w, anchor='w')
        if clear:
            self._srch_var.set('')
        norm = Database._norm_txt
        rows = []
        try:
            if cat == 'Libros':
                for b in self.db.get_all_books():
                    ej = int(b[2] or 0)
                    vals = (b[7], b[8], b[6], self.db.combine_author_cutter(b[4], b[5]) or '',
                            self._format_adquisicion_con_prestados(b[0], b[3]),
                            self._format_disponibles_total(b[0], ej),
                            'NO DISPONIBLE' if ej <= 0 else 'Disponible',
                            b[10], b[11], b[9])
                    vals = tuple(self._nv(v) for v in vals)
                    hay = norm(' '.join(str(v) for v in vals) + ' ' + str(b[3] or ''))
                    rows.append((str(b[0]), vals, hay, 'sin_stock' if ej <= 0 else ''))
            elif cat == 'Alumnos':
                for s in self.db.get_all_students():
                    control, name, career, _g, sex, grado, letra = s
                    vals = (control, name, career or '', grado or '', letra or '', sex or '')
                    rows.append((str(control), vals, norm(' '.join(str(v) for v in vals)), ''))
            else:
                for st in self.db.get_all_staff():
                    sid, name, pos, sex, rfc = st
                    vals = (rfc or '', name, pos or '', sex or '')
                    rows.append((str(sid), vals, norm(' '.join(str(v) for v in vals)), ''))
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo cargar la búsqueda: {e}")
        self._srch_rows = rows
        self._search_apply()

    def _search_schedule(self):
        """Filtra mientras se escribe (con un retraso mínimo para no
        redibujar la tabla en cada milisegundo)."""
        if self._srch_after is not None:
            try:
                self.root.after_cancel(self._srch_after)
            except Exception:
                pass
        self._srch_after = self.root.after(120, self._search_apply)

    def _search_apply(self):
        self._srch_after = None
        try:
            tree = self._srch_tree
            children = tree.get_children()
            if children:
                tree.delete(*children)
            tokens = Database._norm_txt(self._srch_var.get()).split()
            shown = matched = 0
            for iid, vals, hay, tag in self._srch_rows:
                if tokens and not all(t in hay for t in tokens):
                    continue
                matched += 1
                if shown < self._SEARCH_MAX_ROWS:
                    tree.insert('', 'end', iid=iid, values=vals, tags=((tag,) if tag else ()))
                    shown += 1
            extra = f" (mostrando {shown})" if matched > shown else ""
            self._srch_count.config(text=f"{matched} resultado(s) de {len(self._srch_rows)}{extra}")
        except Exception:
            pass

    def _search_on_double_click(self, event):
        tree = self._srch_tree
        if tree.identify_region(event.x, event.y) != 'cell':
            return
        iid = tree.identify_row(event.y)
        if not iid:
            return
        self._search_open_edit(self._srch_cat.get(), iid)

    def _select_tab_by_text(self, fragment):
        sources = getattr(self.notebook, '_libradat_tab_sources', {})
        for t in self.notebook.tabs():
            if fragment in sources.get(str(t), self.notebook.tab(t, 'text')):
                self.notebook.select(t)
                return True
        return False

    def _search_open_edit(self, cat, key):
        """Lleva la fila elegida a su pestaña de registro y la carga en el
        formulario, igual que si se hubiera seleccionado ahí y pulsado
        'cargar para editar'."""
        if self.user_role not in ['admin', 'superadmin']:
            messagebox.showinfo("Solo consulta", "Solo los administradores pueden editar registros.")
            return
        if not self.edit_mode:
            if messagebox.askyesno("Modo Edición",
                                   "Para editar necesitas activar el Modo Edición.\n\n"
                                   "¿Activarlo ahora? (después vuelve a hacer doble clic en la fila)"):
                self._show_edit_password_dialog()
            return
        try:
            if cat == 'Libros':
                self._show_all_books_tab()
                tree, loader, tab_txt = self.book_tree, self.load_book_from_tree, 'Registro de Libros'
                target = str(key)
            elif cat == 'Alumnos':
                self.clear_student_search()
                tree, loader, tab_txt = self.student_tree, self.load_student_from_tree, 'Registro de Alumnos'
                target = None
                for i in tree.get_children():
                    if str(tree.item(i, 'values')[0]).lstrip('0') == str(key).lstrip('0'):
                        target = i
                        break
            else:
                self.clear_staff_search()
                tree, loader, tab_txt = self.staff_tree, self.load_staff_from_tree, 'Registro de Personal'
                target = str(key)
            if target is None or not tree.exists(target):
                messagebox.showwarning("No encontrado",
                                       "No se encontró el registro en su pestaña (¿fue eliminado?).")
                return
            tree.selection_set(target)
            tree.focus(target)
            tree.see(target)
            self._select_tab_by_text(tab_txt)
            loader()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir el registro para editar: {e}")

    def create_loans_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="📋 Crear Préstamo")

        loan_frame = ttk.LabelFrame(tab, text="Nuevo Préstamo", padding=15)
        loan_frame.pack(fill='x', padx=10, pady=5)

        select_frame = ttk.Frame(loan_frame)
        select_frame.grid(row=0, column=0, columnspan=3, pady=5, sticky='w')
        ttk.Button(select_frame, text="Seleccionar Libro", command=self.select_book_dialog).pack(side='left', padx=5)
        self.selected_book_label = ttk.Label(select_frame, text="Ningún libro seleccionado", foreground="#c0392b")
        self.selected_book_label.pack(side='left', padx=10)

        self.loan_book_info_lbl = tk.Label(loan_frame, text="", justify='left',
                                            fg='#555555', font=('Arial', 9), anchor='w')
        self.loan_book_info_lbl.grid(row=1, column=0, columnspan=3, sticky='w', padx=5, pady=(0, 5))

        self.loan_adq_frame = ttk.Frame(loan_frame)
        self.loan_adq_frame.grid(row=2, column=0, columnspan=3, sticky='w', padx=5, pady=(0, 5))
        self.loan_adq_label = ttk.Label(self.loan_adq_frame, text="Adquisición a prestar:")
        self.loan_adquisicion_combo = ttk.Combobox(self.loan_adq_frame, state='readonly', width=15)
        self._selected_book_adquisiciones = []

        ttk.Separator(loan_frame, orient='horizontal').grid(row=3, column=0, columnspan=3, sticky='ew', pady=10)

        ttk.Label(loan_frame, text="Tipo de usuario:", font=('Arial', 10)).grid(row=4, column=0, sticky='e', padx=5, pady=5)
        self.loan_user_type = ttk.Combobox(loan_frame, values=['Alumno', 'Personal del Plantel'], state='readonly', width=20)
        self.loan_user_type.grid(row=4, column=1, padx=5, pady=5, sticky='w')
        self.loan_user_type.set('Alumno')

        ttk.Label(loan_frame, text="Usuario:").grid(row=5, column=0, sticky='e', padx=5, pady=5)
        self.selected_user_label = ttk.Label(loan_frame, text="Ningún usuario seleccionado", foreground="#c0392b")
        self.selected_user_label.grid(row=5, column=1, padx=5, sticky='w')
        ttk.Button(loan_frame, text="Seleccionar Usuario", command=self.open_user_selection_dialog).grid(row=5, column=2, padx=5)

        ttk.Separator(loan_frame, orient='horizontal').grid(row=6, column=0, columnspan=3, sticky='ew', pady=10)

        ttk.Label(loan_frame, text="Tipo de préstamo:").grid(row=7, column=0, sticky='e', padx=5, pady=5)
        self.loan_type = ttk.Combobox(loan_frame, values=['domicilio', 'sala', 'fotocopiado', 'salón', 'especial'], state='readonly', width=15)
        self.loan_type.grid(row=7, column=1, padx=5, pady=5, sticky='w')
        self.loan_type.current(0)

        ttk.Label(loan_frame, text="Días: domicilio(3), especial(7), otros(1)", foreground='#8b6b6f', font=('Arial', 9)).grid(row=8, column=0, columnspan=3, pady=5)

        ttk.Button(loan_frame, text="Realizar Préstamo", command=self.make_loan).grid(row=9, column=0, columnspan=3, pady=10)

        self.selected_book_id = None
        self.selected_user_id = None
        self.selected_user_name = ""
        self.selected_user_detail = ""
        self.selected_user_sex = ""

                                                                         
                                                                            
                                                                         
                                                                          
                        
    def create_returns_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="📕 Gestionar Devolución")

        return_frame = ttk.LabelFrame(tab, text="Devolución", padding=15)
        return_frame.pack(fill='x', padx=10, pady=5)

        ttk.Label(return_frame, text="Identificación:").grid(row=0, column=0, sticky='e', padx=5, pady=5)
        self.return_id_type = ttk.Combobox(return_frame, values=['Matrícula (Alumno)', 'RFC (Personal)'], state='readonly', width=20)
        self.return_id_type.grid(row=0, column=1, padx=5, pady=5, sticky='w')
        self.return_id_type.set('Matrícula (Alumno)')
        self.return_id_type.bind('<<ComboboxSelected>>', self._on_return_id_type_change)

        self.return_select_student_btn = ttk.Button(return_frame, text="Buscar Alumno",
                                                      command=self.open_return_student_dialog)

        self.return_select_staff_btn = ttk.Button(return_frame, text="Seleccionar Personal",
                                                    command=self.open_return_staff_dialog)

        self._return_selected_staff_id = None
        self._return_selected_staff_name = None
        self._on_return_id_type_change()

        active_frame = ttk.LabelFrame(tab, text="Préstamos Activos", padding=10)
        active_frame.pack(fill='both', expand=True, padx=10, pady=5)

        toolbar_frame = ttk.Frame(active_frame)
        toolbar_frame.pack(fill='x', side='top', pady=(0, 5))
        ttk.Button(toolbar_frame, text="📊 Exportar a Excel",
                   command=self.export_active_loans_to_excel).pack(side='right')

        if self.user_role in ['admin', 'superadmin']:
            cols = ('ID', 'Libro', 'Adquisición', 'Usuario', 'Detalle', 'Sexo', 'Fecha Préstamo', 'Fecha Límite', 'Tipo', 'Registrado por')
            col_widths = [50, 180, 90, 140, 140, 50, 100, 100, 85, 110]
        else:
            cols = ('ID', 'Libro', 'Adquisición', 'Usuario', 'Detalle', 'Sexo', 'Fecha Préstamo', 'Fecha Límite', 'Tipo')
            col_widths = [50, 200, 90, 160, 160, 50, 105, 105, 95]
        self.loan_tree = ttk.Treeview(active_frame, columns=cols, show='headings', height=8)
        for col, w in zip(cols, col_widths):
            self.loan_tree.heading(col, text=col)
            self.loan_tree.column(col, width=w)
        
        self.loan_tree.tag_configure('overdue', background='#ffcccc', foreground='#8b0000')
        
        self.loan_tree.pack(side='left', fill='both', expand=True)
        scroll = tk.Scrollbar(active_frame, orient='vertical', command=self.loan_tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.pack(side='right', fill='y')
        self.loan_tree.configure(yscrollcommand=scroll.set)
        self.loan_tree.bind('<Double-1>', self.show_loan_card)

        self.refresh_active_loans()

    def open_user_selection_dialog(self):
        user_type = self.loan_user_type.get()
        
        if not user_type:
            messagebox.showerror("Error", "Seleccione un tipo de usuario")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Seleccionar {user_type}")
        dialog_w, dialog_h = 850, 600
        dialog.geometry(f"{dialog_w}x{dialog_h}")
        dialog.minsize(650, 450)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')
        dialog.update_idletasks()
        dialog.geometry(f"+{(dialog.winfo_screenwidth()-dialog_w)//2}+{(dialog.winfo_screenheight()-dialog_h)//2}")
        
        header = tk.Frame(dialog, bg='#1746A2', height=50)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text=f"Seleccionar {user_type}", font=('Arial', 12, 'bold'),
                bg='#1746A2', fg='#F3F6FC').pack(expand=True)
        
        search_frame = ttk.Frame(dialog)
        search_frame.pack(fill='x', padx=10, pady=10)
        ttk.Label(search_frame, text="Buscar:").pack(side='left')
        search_entry = ttk.Entry(search_frame, width=40)
        search_entry.pack(side='left', padx=5)

        search_job = {'id': None}
        def _on_search_keyrelease(event=None):
            if search_job['id'] is not None:
                dialog.after_cancel(search_job['id'])
            search_job['id'] = dialog.after(200, lambda: self.filter_users_tree(tree, search_entry.get(), user_type))
        
        if user_type == "Alumno":
            cols = ('N° Control', 'Nombre', 'Carrera', 'Semestre y Grupo', 'Sexo')
            tree = ttk.Treeview(dialog, columns=cols, show='headings', height=15)
            col_widths = [120, 200, 150, 120, 60]
            for col, w in zip(cols, col_widths):
                tree.heading(col, text=col)
                tree.column(col, width=w)
            
            search_entry.bind('<KeyRelease>', _on_search_keyrelease)
            self.filter_users_tree(tree, "", user_type)
        else:
            cols = ('RFC', 'Nombre', 'Puesto', 'Sexo')
            tree = ttk.Treeview(dialog, columns=cols, show='headings', height=15)
            col_widths = [110, 250, 200, 50]
            for col, w in zip(cols, col_widths):
                tree.heading(col, text=col)
                tree.column(col, width=w)
            
            search_entry.bind('<KeyRelease>', _on_search_keyrelease)
            self.filter_users_tree(tree, "", user_type)
        search_entry.focus_set()
        
        tree.pack(fill='both', expand=True, padx=10, pady=5)
        
        scroll = tk.Scrollbar(dialog, orient='vertical', command=tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.pack(side='right', fill='y')
        tree.configure(yscrollcommand=scroll.set)
        
        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(fill='x', padx=10, pady=10)
        
        select_btn = tk.Button(btn_frame, text="Seleccionar", 
                              bg='#1746A2', fg='white', bd=0, padx=15, pady=5,
                              activebackground='#2563C2', cursor='hand2',
                              command=lambda: self.select_user_from_tree(tree, dialog, user_type))
        select_btn.pack(side='left', padx=5)

        history_btn = tk.Button(btn_frame, text="📋 Ver Historial",
                               bg='#2980b9', fg='white', bd=0, padx=15, pady=5,
                               activebackground='#1a5276', cursor='hand2',
                               command=lambda: self._show_user_loan_history(tree, user_type))
        history_btn.pack(side='left', padx=5)

        cancel_btn = tk.Button(btn_frame, text="Cancelar", 
                              bg='#7f8c8d', fg='white', bd=0, padx=15, pady=5,
                              activebackground='#95a5a6', cursor='hand2',
                              command=dialog.destroy)
        cancel_btn.pack(side='left', padx=5)
        
        tree.bind('<Double-1>', lambda e: self.select_user_from_tree(tree, dialog, user_type))
    
    def filter_users_tree(self, tree, keyword, user_type):
        try:
            for row in tree.get_children():
                tree.delete(row)
            
            if user_type == "Alumno":
                all_students = self.db.get_all_students()
                if keyword:
                    filtered = [s for s in all_students if keyword.lower() in str(s[0]).lower() or keyword.lower() in s[1].lower()]
                else:
                    filtered = all_students
                for student in filtered:
                    tree.insert('', 'end', values=student[:5])
            else:
                all_staff = self.db.get_all_staff()
                if keyword:
                    filtered = [s for s in all_staff if keyword.lower() in s[1].lower()
                                or keyword.lower() in str(s[4] or '').lower()]
                else:
                    filtered = all_staff
                for staff in filtered:
                    db_id, name, position, sex, rfc = staff
                    tree.insert('', 'end', iid=str(db_id), values=(rfc, name, position, sex))
        except Exception as e:
            print(f"Error al filtrar: {e}")
    
    def select_user_from_tree(self, tree, dialog, user_type):
        sel = tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un usuario", parent=dialog)
            return
        
        item = tree.item(sel[0])
        values = item['values']
        
        if user_type == "Alumno":
            self.selected_user_id = values[0]
            self.selected_user_name = values[1]
            detail_parts = []
            if values[2]:
                detail_parts.append(f"Carrera: {values[2]}")
            if values[3]:
                detail_parts.append(f"Semestre y Grupo: {values[3]}")
            self.selected_user_detail = " | ".join(detail_parts) if detail_parts else ""
            self.selected_user_sex = values[4] if values[4] else "M"
            
            self.selected_user_label.config(
                text=f"✓ {self.selected_user_name} (N° Control: {self.selected_user_id})",
                foreground="#27ae60"
            )
        else:
            self.selected_user_id = str(sel[0])
            self.selected_user_name = values[1]
            self.selected_user_detail = f"Puesto: {values[2]}" if values[2] else ""
            self.selected_user_sex = values[3] if values[3] else "M"
            rfc_display = values[0] if values[0] else "N/A"

            self.selected_user_label.config(
                text=f"✓ {self.selected_user_name} (RFC: {rfc_display})",
                foreground="#27ae60"
            )
        
        dialog.destroy()
    
    def _show_user_loan_history(self, tree, user_type):
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Aviso", "Seleccione un usuario primero.")
            return
        item = tree.item(sel[0])
        values = item['values']
        user_id = str(sel[0]) if user_type != "Alumno" else values[0]
        user_name = values[1]

        history = self.db.get_loan_history_for_user(user_id, user_type)

        win = tk.Toplevel(self.root)
        win.title(f"Historial de préstamos — {user_name}")
        win.geometry("900x480")
        win.transient(self.root)
        win.grab_set()
        win.configure(bg='#F3F6FC')
        win.update_idletasks()
        win.geometry(f"+{(win.winfo_screenwidth()-900)//2}+{(win.winfo_screenheight()-480)//2}")

        hdr = tk.Frame(win, bg='#2980b9', height=55)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text=f"📋 Historial de préstamos — {user_name}",
                 font=('Arial', 13, 'bold'), bg='#2980b9', fg='white').pack(expand=True)

        frame = tk.Frame(win, bg='#F3F6FC')
        frame.pack(fill='both', expand=True, padx=10, pady=10)

        cols = ('ID', 'Libro', 'Fecha Préstamo', 'Fecha Límite', 'Fecha Devolución', 'Estado', 'Tipo', 'Código')
        h_tree = ttk.Treeview(frame, columns=cols, show='headings', height=14)
        col_widths = [50, 240, 110, 110, 120, 90, 100, 150]
        for col, w in zip(cols, col_widths):
            h_tree.heading(col, text=col)
            h_tree.column(col, width=w, anchor='w')

        h_tree.tag_configure('returned', background='#e8f8e8')
        h_tree.tag_configure('overdue',  background='#ffe0e0', foreground='#8b0000')
        h_tree.tag_configure('active',   background='#e8f0ff')

        today = datetime.now().strftime("%Y-%m-%d")
        for row in history:
            lid, titulo, loan_date, due_date, return_date, status, ltype, barcode = row
            ret_str = return_date if return_date else "—"
            status_str = "✅ Devuelto" if status == 'returned' else "🔴 Vencido" if due_date < today else "📖 Activo"
            tag = 'returned' if status == 'returned' else ('overdue' if due_date < today else 'active')
            h_tree.insert('', 'end', values=(lid, titulo, loan_date, due_date, ret_str, status_str, ltype or '—', barcode or '—'), tags=(tag,))

        vsb = tk.Scrollbar(frame, orient='vertical', command=h_tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        hsb = tk.Scrollbar(frame, orient='horizontal', command=h_tree.xview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        h_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        h_tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='right', fill='y')

        tk.Label(win, text=f"Total: {len(history)} préstamo(s)",
                 bg='#F3F6FC', fg='#15264B', font=('Arial', 9, 'italic')).pack(anchor='w', padx=12)
        tk.Button(win, text="Cerrar", bg='#7f8c8d', fg='white', bd=0,
                  padx=20, pady=5, cursor='hand2', command=win.destroy).pack(pady=8)

    def select_book_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Seleccionar Libro")
        dialog_w, dialog_h = 950, 650
        dialog.geometry(f"{dialog_w}x{dialog_h}")
        dialog.minsize(750, 500)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')
        dialog.update_idletasks()
        dialog.geometry(f"+{(dialog.winfo_screenwidth()-dialog_w)//2}+{(dialog.winfo_screenheight()-dialog_h)//2}")
        
        header = tk.Frame(dialog, bg='#1746A2', height=50)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="Seleccionar Libro", font=('Arial', 12, 'bold'),
                bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        search_frame = ttk.Frame(dialog)
        search_frame.pack(fill='x', padx=10, pady=10)
        ttk.Label(search_frame, text="Buscar:").pack(side='left')
        search_entry = ttk.Entry(search_frame, width=40)
        search_entry.pack(side='left', padx=5)

        search_job = {'id': None}
        def _on_search_keyrelease(event=None):
            if search_job['id'] is not None:
                dialog.after_cancel(search_job['id'])
            search_job['id'] = dialog.after(200, lambda: self.filter_books_tree(tree, search_entry.get()))
        search_entry.bind('<KeyRelease>', _on_search_keyrelease)
        search_entry.focus_set()

        cols = ('id', 'Título', 'Autor', 'Disponibles', 'Adquisición')
        tree_frame = ttk.Frame(dialog)
        tree_frame.pack(fill='both', expand=True, padx=10, pady=5)
        tree = ttk.Treeview(tree_frame, columns=cols, show='headings', height=15)
        col_widths = {'id': 50, 'Título': 260, 'Autor': 190, 'Disponibles': 100, 'Adquisición': 220}
        col_anchors = {'id': 'center', 'Disponibles': 'center', 'Adquisición': 'center'}
        for col in cols:
            tree.heading(col, text=col)
            tree.column(col, width=col_widths[col], minwidth=col_widths[col],
                        anchor=col_anchors.get(col, 'w'), stretch=(col == 'Título'))
        tree.grid(row=0, column=0, sticky='nsew')
        scroll = tk.Scrollbar(tree_frame, orient='vertical', command=tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.grid(row=0, column=1, sticky='ns')
        hscroll = tk.Scrollbar(tree_frame, orient='horizontal', command=tree.xview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        hscroll.grid(row=1, column=0, sticky='ew')
        tree.configure(yscrollcommand=scroll.set, xscrollcommand=hscroll.set)
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(fill='x', padx=10, pady=10)
        
        select_btn = tk.Button(btn_frame, text="Seleccionar", 
                              bg='#1746A2', fg='white', bd=0, padx=15, pady=5,
                              activebackground='#2563C2', cursor='hand2',
                              command=lambda: self.select_book_from_tree(tree, dialog))
        select_btn.pack(side='left', padx=5)
        
        cancel_btn = tk.Button(btn_frame, text="Cancelar", 
                              bg='#7f8c8d', fg='white', bd=0, padx=15, pady=5,
                              activebackground='#95a5a6', cursor='hand2',
                              command=dialog.destroy)
        cancel_btn.pack(side='left', padx=5)

        self.filter_books_tree(tree, "")
        tree.bind('<Double-1>', lambda e: self.select_book_from_tree(tree, dialog))

    def filter_books_tree(self, tree, keyword):
        try:
            for row in tree.get_children():
                tree.delete(row)
            tree.tag_configure('no_stock', background='#ffe0e0', foreground='#8b0000')
            tree.tag_configure('low_stock', background='#fff8dc')
            if keyword:
                books = self.db.search_books("Todos", keyword)
            else:
                books = self.db.get_all_books()
            for b in books:
                total, activos, disponibles = self.db.get_available_copies(b[0])
                disp_str = f"{disponibles}/{total}"
                tag = ()
                if disponibles == 0:
                    tag = ('no_stock',)
                elif disponibles <= 1:
                    tag = ('low_stock',)
                tree.insert('', 'end', values=(b[0], b[7], b[8], disp_str, b[3] or '—'), tags=tag)
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def select_book_from_tree(self, tree, dialog):
        sel = tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccione un libro", parent=dialog)
            return
        item = tree.item(sel[0])
        book_id = item['values'][0]
        titulo = item['values'][1]
        self.selected_book_id = book_id
        self.selected_book_label.config(text=f"✓ {titulo}", foreground="#27ae60")
        self._populate_loan_book_details(book_id)
        dialog.destroy()

    def _populate_loan_book_details(self, book_id):
        """Muestra datos adicionales del libro seleccionado (autor, ISBN,
        editorial, disponibilidad) y, si tiene varios números de
        adquisición, deja elegir con cuál se hace el préstamo."""
        book = self.db.get_book_by_id(book_id)
        if not book:
            return
        total, activos, disponibles = self.db.get_available_copies(book_id)
        autor = book[8] if len(book) > 8 else "—"
        isbn = book[9] if len(book) > 9 else "—"
        editorial = book[11] if len(book) > 11 else "—"
        numeros = parse_adquisiciones(book[3] if len(book) > 3 else "")
        adq_txt = numeros[0] if len(numeros) == 1 else ("varias, elegir abajo" if len(numeros) > 1 else "—")
        info_txt = (f"Autor: {autor}    ISBN: {isbn}    Editorial: {editorial or '—'}    "
                    f"Adquisición: {adq_txt}    Disponibles: {disponibles}/{total}")
        self.loan_book_info_lbl.config(text=info_txt)

        self._selected_book_adquisiciones = numeros
        self.loan_adq_label.pack_forget()
        self.loan_adquisicion_combo.pack_forget()
        if len(numeros) > 1:
            self.loan_adq_label.pack(side='left', padx=(0, 5))
            self.loan_adquisicion_combo['values'] = numeros
            self.loan_adquisicion_combo.current(0)
            self.loan_adquisicion_combo.pack(side='left')
        else:
            self.loan_adquisicion_combo.set('')

    def _show_loan_confirm_card(self, loan):
        """Tarjeta que se muestra al registrar un préstamo — sin código, con datos del usuario."""
        card = tk.Toplevel(self.root)
        card.title("Préstamo Registrado")
        card.geometry("440x560")
        card.configure(bg='#F3F6FC')
        card.transient(self.root)
        card.grab_set()
        card.update_idletasks()
        card.geometry(f"+{(card.winfo_screenwidth()-440)//2}+{(card.winfo_screenheight()-560)//2}")

        hdr = tk.Frame(card, bg='#27ae60', height=58)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="✅  PRÉSTAMO REGISTRADO",
                 font=('Arial', 13, 'bold'), bg='#27ae60', fg='#ffffff').pack(expand=True)

        body = tk.Frame(card, bg='#F3F6FC')
        body.pack(fill='both', expand=True, padx=28, pady=16)

        Animations.fade_in_window(card)

        def _row(icon, label, value, bold=False):
            r = tk.Frame(body, bg='#F3F6FC')
            r.pack(fill='x', pady=4)
            if icon == "📖":
                book_img = get_icon_image(18)
                if book_img:
                    lbl = tk.Label(r, image=book_img, bg='#F3F6FC', width=3)
                    lbl.image = book_img
                    lbl.pack(side='left')
                else:
                    tk.Label(r, text=icon, font=('Arial', 12), bg='#F3F6FC',
                             fg='#27ae60', width=3).pack(side='left')
            else:
                tk.Label(r, text=icon, font=('Arial', 12), bg='#F3F6FC',
                         fg='#27ae60', width=3).pack(side='left')
            tk.Label(r, text=label + ": ", font=('Arial', 9, 'bold'),
                     bg='#F3F6FC', fg='#15264B').pack(side='left')
            tk.Label(r, text=str(value or '—'),
                     font=('Arial', 10, 'bold') if bold else ('Arial', 10),
                     bg='#F3F6FC', fg='#2c2c2c').pack(side='left')
            tk.Frame(body, bg='#DBE7FF', height=1).pack(fill='x')

                                                                
        (loan_id, book_id, user_type, user_id, user_name, user_detail, user_sex,
         loan_date, due_date, return_date, status, loan_type, barcode,
         registered_by, book_adquisicion, titulo) = loan

        tipo_usuario_str = "Alumno" if user_type == 'student' else "Personal"
        tipo_prestamo_str = {'domicilio': 'Domicilio', 'especial': 'Especial', 'otros': 'Otros'}.get(loan_type, loan_type)

        _row("📖", "Libro", titulo, bold=True)
        _row("🔢", "Adquisición", book_adquisicion)
        _row("👤", "Usuario", user_name)
        _row("🆔", tipo_usuario_str == "Alumno" and "N° Control" or "N° Empleado", user_id)
        _row("🏷️", "Tipo de usuario", tipo_usuario_str)
        if user_detail:
            _row("📋", "Detalle", user_detail)
        _row("📅", "Fecha de préstamo", loan_date)
        _row("⏰", "Fecha límite", due_date, bold=True)
        _row("🔖", "Tipo de préstamo", tipo_prestamo_str)
        _row("🔗", "Código de barras", barcode)
        if registered_by:
            _row("🧑‍💼", "Registrado por", registered_by)

        tk.Button(card, text="Aceptar", bg='#27ae60', fg='white',
                  bd=0, padx=30, pady=8, font=('Arial', 10, 'bold'),
                  activebackground='#229954', cursor='hand2',
                  command=card.destroy).pack(pady=14)

    def _confirm_return_with_id(self, loan, loan_id, titulo, on_confirmed):
        """
        Diálogo de verificación de identidad antes de registrar una devolución.
        - Alumnos  → pide número de matrícula
        - Personal → muestra sus datos (ya fue seleccionado por RFC)
        """
        user_type = loan[2]                       
        user_id   = str(loan[3])
        user_name = loan[4]

        dlg = tk.Toplevel(self.root)
        dlg.title("Verificar identidad")
        dlg.geometry("420x300")
        dlg.configure(bg='#F3F6FC')
        dlg.transient(self.root)
        dlg.grab_set()
        dlg.update_idletasks()
        dlg.geometry(f"+{(dlg.winfo_screenwidth()-420)//2}+{(dlg.winfo_screenheight()-300)//2}")

        hdr = tk.Frame(dlg, bg='#1746A2', height=52)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="🔍  Verificar identidad para devolución",
                 font=('Arial', 11, 'bold'), bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        Animations.fade_in_window(dlg)

        body = tk.Frame(dlg, bg='#F3F6FC')
        body.pack(fill='both', expand=True, padx=28, pady=14)

        book_row = tk.Frame(body, bg='#F3F6FC')
        book_row.pack(fill='x', pady=(0, 10))
        self._verify_book_icon_img = get_icon_image(18)
        if self._verify_book_icon_img:
            tk.Label(book_row, image=self._verify_book_icon_img, bg='#F3F6FC').pack(side='left', padx=(0, 6))
        tk.Label(book_row, text=titulo,
                 font=('Arial', 10, 'bold'), bg='#F3F6FC', fg='#2c2c2c',
                 wraplength=340, anchor='w', justify='left').pack(side='left', fill='x', expand=True)
        tk.Frame(body, bg='#DBE7FF', height=1).pack(fill='x', pady=(0, 12))

        if user_type == 'student':
            tk.Label(body,
                     text="Ingresa el número de matrícula del alumno para confirmar:",
                     font=('Arial', 9), bg='#F3F6FC', fg='#1746A2').pack(anchor='w')
            ent = tk.Entry(body, font=('Arial', 12), relief='solid', bd=1, justify='center')
            ent.pack(fill='x', ipady=7, pady=(6, 0))
            ent.focus_set()
            err_lbl = tk.Label(body, text="", font=('Arial', 9), bg='#F3F6FC', fg='#c0392b')
            err_lbl.pack(anchor='w')

            def _verify():
                ingresado = ent.get().strip()
                if ingresado != user_id:
                    err_lbl.config(text="❌  Matrícula incorrecta. Intenta de nuevo.")
                    ent.delete(0, tk.END)
                    ent.focus_set()
                    return
                dlg.destroy()
                on_confirmed()

            ent.bind('<Return>', lambda e: _verify())
            btn_frame = tk.Frame(body, bg='#F3F6FC')
            btn_frame.pack(pady=14)
            tk.Button(btn_frame, text="✅  Confirmar devolución",
                      bg='#27ae60', fg='white', bd=0, padx=16, pady=7,
                      activebackground='#229954', cursor='hand2',
                      font=('Arial', 10, 'bold'), command=_verify).pack(side='left', padx=5)
            tk.Button(btn_frame, text="Cancelar",
                      bg='#7f8c8d', fg='white', bd=0, padx=14, pady=7,
                      activebackground='#95a5a6', cursor='hand2',
                      command=dlg.destroy).pack(side='left', padx=5)

        else:                                                       
            tk.Label(body, text="Personal identificado:",
                     font=('Arial', 9, 'bold'), bg='#F3F6FC', fg='#1746A2').pack(anchor='w')
            tk.Label(body, text=f"👤  {user_name}",
                     font=('Arial', 12, 'bold'), bg='#F3F6FC', fg='#2c2c2c').pack(anchor='w', pady=4)
            tk.Label(body, text="¿Confirmar la devolución?",
                     font=('Arial', 10), bg='#F3F6FC', fg='#15264B').pack(anchor='w', pady=(8, 0))

            btn_frame = tk.Frame(body, bg='#F3F6FC')
            btn_frame.pack(pady=16)
            tk.Button(btn_frame, text="✅  Confirmar devolución",
                      bg='#27ae60', fg='white', bd=0, padx=16, pady=7,
                      activebackground='#229954', cursor='hand2',
                      font=('Arial', 10, 'bold'), command=lambda: [dlg.destroy(), on_confirmed()]).pack(side='left', padx=5)
            tk.Button(btn_frame, text="Cancelar",
                      bg='#7f8c8d', fg='white', bd=0, padx=14, pady=7,
                      activebackground='#95a5a6', cursor='hand2',
                      command=dlg.destroy).pack(side='left', padx=5)

    def make_loan(self):
        if not self.selected_book_id:
            messagebox.showerror("Error", "Primero seleccione un libro")
            return
        if not self.selected_user_id:
            messagebox.showerror("Error", "Primero seleccione un usuario")
            return
        if len(self._selected_book_adquisiciones) > 1 and not self.loan_adquisicion_combo.get():
            messagebox.showerror("Error", "Este libro tiene varios números de adquisición: elige con cuál se hace el préstamo")
            return
        if not messagebox.askyesno("Confirmar", "¿Realizar este préstamo?"):
            return
        utype = 'student' if self.loan_user_type.get() == 'Alumno' else 'staff'
        ltype = self.loan_type.get()
        adquisicion_elegida = self.loan_adquisicion_combo.get() or (
            self._selected_book_adquisiciones[0] if self._selected_book_adquisiciones else None)
        try:
            ok, result = self.db.create_loan(
                self.selected_book_id, utype, self.selected_user_id,
                self.selected_user_name, self.selected_user_detail, self.selected_user_sex,
                ltype, registered_by=self.current_user, book_adquisicion=adquisicion_elegida
            )
            if ok:
                self.refresh_active_loans()
                if hasattr(self, 'refresh_books'):
                    self.refresh_books()
                self.selected_book_id = None
                self.selected_user_id = None
                self.selected_user_name = ""
                self.selected_user_detail = ""
                self.selected_user_sex = ""
                self._selected_book_adquisiciones = []
                self.loan_book_info_lbl.config(text="")
                self.loan_adq_label.pack_forget()
                self.loan_adquisicion_combo.pack_forget()
                self.selected_book_label.config(text="Ningún libro seleccionado", foreground="#c0392b")
                self.selected_user_label.config(text="Ningún usuario seleccionado", foreground="#c0392b")
                                                            
                loan = self.db.get_loan_by_barcode(result)
                if loan:
                    self._show_loan_confirm_card(loan)
            else:
                messagebox.showerror("Error", result)
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def _on_return_id_type_change(self, event=None):
        id_type = self.return_id_type.get()
        self._return_selected_staff_id = None
        self._return_selected_staff_name = None
        if id_type == 'RFC (Personal)':
            self.return_select_student_btn.grid_remove()
            self.return_select_staff_btn.grid(row=0, column=2, padx=5, pady=5)
            self.return_select_staff_btn.config(text="Seleccionar Personal")
        else:                      
            self.return_select_staff_btn.grid_remove()
            self.return_select_student_btn.grid(row=0, column=2, padx=5, pady=5)

    def open_return_staff_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Seleccionar Personal")
        dialog.geometry("700x500")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')

        header = tk.Frame(dialog, bg='#1746A2', height=50)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="Seleccionar Personal", font=('Arial', 12, 'bold'),
                bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        search_frame = ttk.Frame(dialog)
        search_frame.pack(fill='x', padx=10, pady=10)
        ttk.Label(search_frame, text="Buscar:").pack(side='left')
        search_entry = ttk.Entry(search_frame, width=40)
        search_entry.pack(side='left', padx=5)

        cols = ('RFC', 'Nombre', 'Puesto', 'Sexo')
        tree = ttk.Treeview(dialog, columns=cols, show='headings', height=15)
        col_widths = [110, 250, 200, 50]
        for col, w in zip(cols, col_widths):
            tree.heading(col, text=col)
            tree.column(col, width=w)

        ttk.Button(search_frame, text="Buscar",
                  command=lambda: self.filter_users_tree(tree, search_entry.get(), "Personal del Plantel")).pack(side='left')
        search_entry.bind('<Return>', lambda e: self.filter_users_tree(tree, search_entry.get(), "Personal del Plantel"))

        self.filter_users_tree(tree, "", "Personal del Plantel")

        tree.pack(fill='both', expand=True, padx=10, pady=5)

        scroll = tk.Scrollbar(dialog, orient='vertical', command=tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.pack(side='right', fill='y')
        tree.configure(yscrollcommand=scroll.set)

        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(fill='x', padx=10, pady=10)

        def confirm_selection():
            sel = tree.selection()
            if not sel:
                messagebox.showerror("Error", "Seleccione un trabajador", parent=dialog)
                return
            values = tree.item(sel[0])['values']
            staff_id = str(sel[0])
            staff_name = values[1]
            self._return_selected_staff_id = staff_id
            self._return_selected_staff_name = staff_name
            self.return_select_staff_btn.config(text=f"✓ {staff_name}")
            dialog.destroy()
            self._lookup_and_show_returns('staff', staff_id, staff_name)

        select_btn = tk.Button(btn_frame, text="Seleccionar",
                              bg='#1746A2', fg='white', bd=0, padx=15, pady=5,
                              activebackground='#2563C2', cursor='hand2',
                              command=confirm_selection)
        select_btn.pack(side='left', padx=5)

        cancel_btn = tk.Button(btn_frame, text="Cancelar",
                              bg='#7f8c8d', fg='white', bd=0, padx=15, pady=5,
                              activebackground='#95a5a6', cursor='hand2',
                              command=dialog.destroy)
        cancel_btn.pack(side='left', padx=5)

        tree.bind('<Double-1>', lambda e: confirm_selection())

    def open_return_student_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Seleccionar Alumno")
        dialog.geometry("700x500")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')

        header = tk.Frame(dialog, bg='#1746A2', height=50)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="Seleccionar Alumno", font=('Arial', 12, 'bold'),
                bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        search_frame = ttk.Frame(dialog)
        search_frame.pack(fill='x', padx=10, pady=10)
        ttk.Label(search_frame, text="Buscar:").pack(side='left')
        search_entry = ttk.Entry(search_frame, width=40)
        search_entry.pack(side='left', padx=5)

        cols = ('N° Control', 'Nombre', 'Carrera', 'Semestre y Grupo', 'Sexo')
        tree = ttk.Treeview(dialog, columns=cols, show='headings', height=15)
        col_widths = [120, 200, 150, 120, 60]
        for col, w in zip(cols, col_widths):
            tree.heading(col, text=col)
            tree.column(col, width=w)

        ttk.Button(search_frame, text="Buscar",
                  command=lambda: self.filter_users_tree(tree, search_entry.get(), "Alumno")).pack(side='left')
        search_entry.bind('<Return>', lambda e: self.filter_users_tree(tree, search_entry.get(), "Alumno"))

        self.filter_users_tree(tree, "", "Alumno")

        tree.pack(fill='both', expand=True, padx=10, pady=5)

        scroll = tk.Scrollbar(dialog, orient='vertical', command=tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.pack(side='right', fill='y')
        tree.configure(yscrollcommand=scroll.set)

        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(fill='x', padx=10, pady=10)

        def confirm_selection():
            sel = tree.selection()
            if not sel:
                messagebox.showerror("Error", "Seleccione un alumno", parent=dialog)
                return
            values = tree.item(sel[0])['values']
            control = str(values[0])
            name = values[1]
            dialog.destroy()
            self._lookup_and_show_returns('student', control, name)

        select_btn = tk.Button(btn_frame, text="Seleccionar",
                              bg='#1746A2', fg='white', bd=0, padx=15, pady=5,
                              activebackground='#2563C2', cursor='hand2',
                              command=confirm_selection)
        select_btn.pack(side='left', padx=5)

        cancel_btn = tk.Button(btn_frame, text="Cancelar",
                              bg='#7f8c8d', fg='white', bd=0, padx=15, pady=5,
                              activebackground='#95a5a6', cursor='hand2',
                              command=dialog.destroy)
        cancel_btn.pack(side='left', padx=5)

        tree.bind('<Double-1>', lambda e: confirm_selection())

    def _lookup_and_show_returns(self, user_type, user_id, user_name):
        try:
            loans = self.db.get_active_loans_for_user(user_type, user_id)
            id_label = "N° Control" if user_type == 'student' else "ID"
            person_label = f"{user_name} ({id_label}: {user_id})"

            if not loans:
                messagebox.showinfo("Sin préstamos", f"{person_label} no tiene préstamos activos.")
                return

            self._show_return_selection_dialog(loans, person_label)
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def _show_return_selection_dialog(self, loans, person_label):
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Préstamos activos — {person_label}")
        dialog.geometry("720x440")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg='#F3F6FC')
        dialog.update_idletasks()
        dialog.geometry(f"+{(dialog.winfo_screenwidth()-720)//2}+{(dialog.winfo_screenheight()-440)//2}")

        header = tk.Frame(dialog, bg='#1746A2', height=55)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text=f"📋 Préstamos activos", font=('Arial', 12, 'bold'),
                bg='#1746A2', fg='#F3F6FC').pack()
        tk.Label(header, text=person_label, font=('Arial', 9),
                bg='#1746A2', fg='#DBE7FF').pack()

        tk.Label(dialog, text="Haz doble clic en un préstamo para devolverlo inmediatamente.",
                 font=('Arial', 9, 'italic'), bg='#F3F6FC', fg='#2E5AAC').pack(anchor='w', padx=12, pady=(6, 0))

                                                    
        btn_frame = tk.Frame(dialog, bg='#F3F6FC')
        btn_frame.pack(side='bottom', fill='x', padx=12, pady=10)

                                     
        tree_frame = tk.Frame(dialog, bg='#F3F6FC')
        tree_frame.pack(fill='both', expand=True, padx=12, pady=(4, 0))

        cols = ('ID', 'Libro', 'Fecha Préstamo', 'Fecha Límite', 'Tipo')
        tree = ttk.Treeview(tree_frame, columns=cols, show='headings', height=12)
        col_widths = [45, 330, 115, 115, 90]
        for col, w in zip(cols, col_widths):
            tree.heading(col, text=col)
            tree.column(col, width=w, anchor='center' if col != 'Libro' else 'w')

                                                       
        tree.column('ID', width=0, minwidth=0, stretch=False)
        tree.heading('ID', text='')

        scroll = tk.Scrollbar(tree_frame, orient='vertical', command=tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        tree.pack(side='left', fill='both', expand=True)

        today = datetime.now().strftime("%Y-%m-%d")
        tree.tag_configure('overdue', background='#ffcccc', foreground='#8b0000')
        for loan in loans:
            lid, book_id, utype, uid, uname, udetail, usex, loan_date, due_date, return_date, status, ltype, barcode, registered_by, book_adquisicion, titulo = loan
            tag = ('overdue',) if due_date < today else ()
            tree.insert('', 'end', values=(lid, titulo, loan_date, due_date, ltype or '—'), tags=tag)

        def do_return(loan_id, titulo, item):
            loan = self.db.get_loan_by_id(loan_id)
            if not loan:
                return
            def _execute():
                try:
                    self.db.return_loan(loan_id)
                    tree.delete(item)
                    self.refresh_active_loans()
                    if hasattr(self, 'refresh_books'):
                        self.refresh_books()
                    if hasattr(self, 'refresh_debtors'):
                        self.refresh_debtors()
                    if not tree.get_children():
                        messagebox.showinfo("Listo", "Todos los préstamos han sido devueltos.", parent=dialog)
                        self._return_selected_staff_id = None
                        self._return_selected_staff_name = None
                        if hasattr(self, 'return_select_staff_btn'):
                            self.return_select_staff_btn.config(text="Seleccionar Personal")
                        dialog.destroy()
                    else:
                        messagebox.showinfo("Éxito", f"Devolución de '{titulo}' registrada.", parent=dialog)
                except Exception as e:
                    messagebox.showerror("Error", f"Error: {e}", parent=dialog)
            self._confirm_return_with_id(loan, loan_id, titulo, _execute)

        def on_double_click(event):
            sel = tree.selection()
            if not sel:
                return
            vals = tree.item(sel[0])['values']
            do_return(vals[0], vals[1], sel[0])

        def on_return_btn():
            sel = tree.selection()
            if not sel:
                messagebox.showerror("Error", "Selecciona un préstamo de la lista.", parent=dialog)
                return
            vals = tree.item(sel[0])['values']
            do_return(vals[0], vals[1], sel[0])

        tree.bind('<Double-1>', on_double_click)

        def _reset_staff_selection():
            self._return_selected_staff_id = None
            self._return_selected_staff_name = None
            if hasattr(self, 'return_select_staff_btn'):
                self.return_select_staff_btn.config(text="Seleccionar Personal")

        def _close_dialog():
            _reset_staff_selection()
            dialog.destroy()

        tk.Button(btn_frame, text="📕 Registrar Devolución", bg='#27ae60', fg='white',
                  bd=0, padx=18, pady=7, activebackground='#229954', cursor='hand2',
                  font=('Arial', 10, 'bold'), command=on_return_btn).pack(side='left', padx=5)
        tk.Button(btn_frame, text="Cerrar", bg='#7f8c8d', fg='white',
                  bd=0, padx=15, pady=7, activebackground='#95a5a6', cursor='hand2',
                  command=_close_dialog).pack(side='left', padx=5)
        dialog.protocol("WM_DELETE_WINDOW", _close_dialog)

    def refresh_active_loans(self):
        try:
            children = self.loan_tree.get_children()
            if children:
                self.loan_tree.delete(*children)
            
            today = datetime.now().date()
            show_registered = self.user_role in ['admin', 'superadmin']
            
            for loan in self.db.get_active_loans():
                try:
                    due_date = datetime.strptime(loan[8], "%Y-%m-%d").date()
                    is_overdue = due_date < today
                except (ValueError, IndexError, TypeError):
                    is_overdue = False
                
                try:
                                                                                         
                    registered_by = loan[13] if len(loan) > 13 and loan[13] else "—"
                    adquisicion = loan[14] if len(loan) > 14 and loan[14] else "—"
                    if show_registered:
                        vals = (
                            loan[0],          
                            loan[-1],                     
                            adquisicion,
                            loan[4],               
                            loan[5],               
                            loan[6],            
                            loan[7],                      
                            loan[8],                    
                            loan[11],           
                            registered_by                 
                        )
                    else:
                        vals = (
                            loan[0],          
                            loan[-1],                     
                            adquisicion,
                            loan[4],               
                            loan[5],               
                            loan[6],            
                            loan[7],                      
                            loan[8],                    
                            loan[11],           
                        )
                    item_id = self.loan_tree.insert('', 'end', values=vals)
                    
                    if is_overdue:
                        self.loan_tree.item(item_id, tags=('overdue',))
                except (IndexError, TypeError) as e:
                    print(f"Error al insertar préstamo: {e}, loan: {loan}")
                    continue
        except Exception as e:
            messagebox.showerror("Error", f"Error al refrescar préstamos: {e}")

    def show_loan_card(self, e):
        sel = self.loan_tree.selection()
        if not sel:
            return
        item = self.loan_tree.item(sel[0])
                                                         
        loan_id = item['values'][0]
        loan = self.db.get_loan_by_id(loan_id)
        if not loan:
            return

        registered_by = loan[13] if len(loan) > 13 and loan[13] else "—"
        is_admin = self.user_role in ['admin', 'superadmin']

        card = tk.Toplevel(self.root)
        card.title("Tarjeta de Préstamo")
        card.geometry("460x480" if is_admin else "460x450")
        card.configure(bg='#F3F6FC')
        card.transient(self.root)
        card.update_idletasks()
        card.geometry(f"+{(card.winfo_screenwidth()-460)//2}+{(card.winfo_screenheight()-480)//2}")

                
        header = tk.Frame(card, bg='#1746A2', height=58)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="📋 TARJETA DE PRÉSTAMO",
                font=('Arial', 13, 'bold'), bg='#1746A2', fg='#F3F6FC').pack(expand=True)

        Animations.fade_in_window(card)

              
        info_frame = tk.Frame(card, bg='#F3F6FC')
        info_frame.pack(pady=12, padx=25, fill='both')

        def _row(icon, label, value, bold=False):
            r = tk.Frame(info_frame, bg='#F3F6FC')
            r.pack(fill='x', pady=2)
            if icon == "📖":
                book_img = get_icon_image(16)
                if book_img:
                    lbl = tk.Label(r, image=book_img, bg='#F3F6FC', width=3)
                    lbl.image = book_img
                    lbl.pack(side='left')
                else:
                    tk.Label(r, text=icon, font=('Arial', 11), bg='#F3F6FC',
                             fg='#1746A2', width=3).pack(side='left')
            else:
                tk.Label(r, text=icon, font=('Arial', 11), bg='#F3F6FC',
                         fg='#1746A2', width=3).pack(side='left')
            tk.Label(r, text=label + ": ", font=('Arial', 9, 'bold'),
                     bg='#F3F6FC', fg='#1746A2').pack(side='left')
            tk.Label(r, text=str(value or '—'),
                     font=('Arial', 10, 'bold') if bold else ('Arial', 10),
                     bg='#F3F6FC', fg='#2c2c2c', anchor='w').pack(side='left')
            tk.Frame(info_frame, bg='#DBE7FF', height=1).pack(fill='x', padx=2)

                                       
        is_returned = loan[9] is not None               

        adquisicion = loan[14] if len(loan) > 14 and loan[14] else "—"
        _row("📖", "Libro",     loan[-1], bold=True)
        _row("🔢", "Adquisición", adquisicion)
        _row("👤", "Usuario",   loan[4])
        _row("📋", "Detalle",   loan[5])
        _row("🎫", "Sexo",      loan[6])
        _row("🏷️", "Tipo",      loan[11])
        _row("📅", "Préstamo",  loan[7])
        _row("⏰", "Fecha límite", loan[8])
        if is_returned:
            _row("✅", "Devuelto el", loan[9])
        if is_admin:
            _row("🖊️", "Registrado por", registered_by)

                 
        btn_frame = tk.Frame(card, bg='#F3F6FC')
        btn_frame.pack(pady=14, padx=25, fill='x')

        if not is_returned:
            def devolver_ahora():
                titulo = str(loan[-1])
                def _execute():
                    try:
                        self.db.return_loan(loan_id)
                        messagebox.showinfo("Éxito", "Devolución registrada correctamente.", parent=card)
                        self.refresh_active_loans()
                        if hasattr(self, 'refresh_books'):
                            self.refresh_books()
                        if hasattr(self, 'refresh_debtors'):
                            self.refresh_debtors()
                        card.destroy()
                    except Exception as ex:
                        messagebox.showerror("Error", f"Error: {ex}", parent=card)
                self._confirm_return_with_id(loan, loan_id, titulo, _execute)

            tk.Button(btn_frame, text="✅  Devolver ahora",
                      bg='#27ae60', fg='white', bd=0, padx=18, pady=8,
                      activebackground='#229954', cursor='hand2',
                      font=('Arial', 10, 'bold'), command=devolver_ahora).pack(side='left', padx=(0, 8))

        tk.Button(btn_frame, text="Cerrar",
                  bg='#7f8c8d', fg='white', bd=0, padx=18, pady=8,
                  activebackground='#95a5a6', cursor='hand2',
                  command=card.destroy).pack(side='left')

    def create_reports_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="📊 Reporte Mensual de Libros")

        control = ttk.Frame(tab)
        control.pack(fill='x', padx=10, pady=8)

        ttk.Label(control, text="Mes (1-12):").pack(side='left', padx=5)
        self.report_month = ttk.Spinbox(control, from_=1, to=12, width=5)
        self.report_month.pack(side='left', padx=5)
        self.report_month.set(datetime.now().month)

        ttk.Label(control, text="Año:").pack(side='left', padx=5)
        self.report_year = ttk.Spinbox(control, from_=2000, to=2100, width=6)
        self.report_year.pack(side='left', padx=5)
        self.report_year.set(datetime.now().year)

        ttk.Label(control, text="Filtrar:").pack(side='left', padx=(15, 5))
        self.report_filter = ttk.Combobox(
            control, values=['Todos', 'Alumno', 'Personal'],
            state='readonly', width=10
        )
        self.report_filter.pack(side='left', padx=5)
        self.report_filter.set('Todos')

        ttk.Button(control, text="📊 Generar",
                   command=self.generate_report).pack(side='left', padx=10)
        ttk.Button(control, text="📥 Exportar Excel",
                   command=self.export_report_to_excel).pack(side='left', padx=5)

        self.report_summary = ttk.Label(tab, text="", font=('Arial', 9, 'italic'))
        self.report_summary.pack(anchor='w', padx=15, pady=(0, 4))

        tree_frame = ttk.Frame(tab)
        tree_frame.pack(fill='both', expand=True, padx=10, pady=5)

        vsb = tk.Scrollbar(tree_frame, orient='vertical', width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        hsb = tk.Scrollbar(tree_frame, orient='horizontal', width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')

        cols = (
            'ID', 'Libro', 'Tipo Usuario', 'Lector',
            'Especialidad / Carrera', 'Semestre y Grupo', 'Puesto',
            'Sexo', 'Fecha Salida', 'Fecha Límite', 'Tipo Préstamo'
        )
        self.report_tree = ttk.Treeview(
            tree_frame, columns=cols, show='headings',
            yscrollcommand=vsb.set, xscrollcommand=hsb.set
        )
        vsb.config(command=self.report_tree.yview)
        hsb.config(command=self.report_tree.xview)

        col_widths = [50, 220, 80, 160, 150, 120, 130, 50, 100, 110, 110]
        for col, w in zip(cols, col_widths):
            self.report_tree.heading(col, text=col)
            self.report_tree.column(col, width=w, anchor='w')

        self.report_tree.tag_configure('alumno',   background='#f0f8ff')
        self.report_tree.tag_configure('personal', background='#fff8f0')

        self.report_tree.grid(row=0, column=0, sticky='nsew')
        vsb.grid(row=0, column=1, sticky='ns')
        hsb.grid(row=1, column=0, sticky='ew')
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

    def generate_report(self):
        try:
            month = int(self.report_month.get())
            year  = int(self.report_year.get())
            if not (1 <= month <= 12):
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Mes (1-12) y año deben ser números válidos")
            return

        try:
            loans  = self.db.monthly_report(month, year)
            filtro = self.report_filter.get()

            children = self.report_tree.get_children()
            if children:
                self.report_tree.delete(*children)

                                                                             
            details_map = self.db.get_loan_details_batch(loans)

            total = alumnos = personal = 0
            for loan in loans:
                ud = details_map[(loan[2], str(loan[3]))]

                if filtro == 'Alumno'   and ud['tipo_usuario'] != 'Alumno':
                    continue
                if filtro == 'Personal' and ud['tipo_usuario'] != 'Personal':
                    continue

                tag = 'alumno' if ud['tipo_usuario'] == 'Alumno' else 'personal'
                self.report_tree.insert('', 'end', tags=(tag,), values=(
                    loan[0],
                    loan[-1],
                    ud['tipo_usuario'],
                    ud['nombre'],
                    ud['especialidad'],
                    ud['semestre_grupo'],
                    ud['puesto'],
                    ud['sexo'],
                    loan[7],
                    loan[8],
                    loan[11]
                ))
                total += 1
                if ud['tipo_usuario'] == 'Alumno':
                    alumnos += 1
                else:
                    personal += 1

            self.report_summary.config(
                text=f"Total: {total} préstamo(s)  |  Alumnos: {alumnos}  |  Personal: {personal}"
            )
            audit("REPORTE_GENERADO", self.current_user,
                  f"El usuario '{self.current_user}' generó un reporte mensual de libros de préstamo. Período: {month:02d}/{year}. Filtro aplicado: {filtro}. Resultados obtenidos: {total} préstamo(s) — Alumnos: {alumnos}, Personal: {personal}.")
        except Exception as e:
            messagebox.showerror("Error", f"Error al generar reporte: {e}")

    def export_report_to_excel(self):
        if not self.require_admin():
            return
        if not self.report_tree.get_children():
            messagebox.showwarning("Vacío", "Genere el reporte primero antes de exportar")
            return
        if not self.confirm_export_allowed("reporte mensual libros"):
            return

        try:
            month = int(self.report_month.get())
            year  = int(self.report_year.get())
        except ValueError:
            month = year = 0

        subir_a_drive = False
        if getattr(self, 'gdrive_manager', None) and self.gdrive_manager.is_connected():
            subir_a_drive = messagebox.askyesno(
                "Google Drive",
                "¿También quieres subir este reporte a la carpeta de Google Drive "
                "configurada para 'Reporte mensual de libros'\n"
                "(☰ Menú > Respaldo automático de reportes)?"
            )

        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx")],
            initialfile=f"reporte_{year}_{month:02d}.xlsx",
            title="Exportar reporte a Excel"
        )
        if not filepath:
            return

        try:
            from openpyxl.styles import Font, PatternFill, Alignment
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = f"Reporte {month:02d}-{year}"

            headers = [
                'ID', 'Libro', 'Tipo Usuario', 'Lector',
                'Especialidad / Carrera', 'Semestre y Grupo', 'Puesto',
                'Sexo', 'Fecha Salida', 'Fecha Límite', 'Tipo Préstamo'
            ]
            ws.append(headers)

            header_fill = PatternFill("solid", fgColor="1746A2")
            header_font = Font(bold=True, color="FFFFFF")
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal='center')

            fill_alumno   = PatternFill("solid", fgColor="EAF4FF")
            fill_personal = PatternFill("solid", fgColor="FFF4EA")

            for item in self.report_tree.get_children():
                vals = self.report_tree.item(item)['values']
                tags = self.report_tree.item(item)['tags']
                ws.append(list(vals))
                row_idx = ws.max_row
                fill = fill_alumno if 'alumno' in tags else fill_personal
                for cell in ws[row_idx]:
                    cell.fill = fill

            for col in ws.columns:
                max_len = max((len(str(c.value or '')) for c in col), default=0)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 3, 50)

            wb.save(filepath)

            drive_msg = ""
            if subir_a_drive:
                rm = getattr(self, 'reports_backup_manager', None)
                if rm is None:
                    drive_msg = "\n\n⚠️ No se pudo subir a Drive: el respaldo de reportes no está inicializado."
                else:
                    try:
                        ok, err = rm._upload_to_gdrive_folder(filepath, 'reporte_mensual')
                        drive_msg = "\n\n☁️ Subido a Google Drive." if ok else f"\n\n⚠️ No se pudo subir a Drive: {err}"
                    except Exception as e:
                        drive_msg = f"\n\n⚠️ No se pudo subir a Drive: {e}"

            messagebox.showinfo("Éxito", f"Reporte exportado a:\n{filepath}{drive_msg}")
            audit("REPORTE_EXPORTADO", self.current_user, f"El reporte mensual de libros fue exportado exitosamente a Excel por '{self.current_user}'. Ruta del archivo: {filepath}.{' Subido a Drive.' if subir_a_drive and 'Subido' in drive_msg else ''}")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo exportar: {e}")

                                                            
    # ------------------------------------------------------------------
    # Reportes periódicos (NUEVO)
    # ------------------------------------------------------------------
    _MESES_ES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio',
                 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']

    def _period_panel(self, parent, columns, widths):
        """Arma el esqueleto común de un sub-reporte: barra de controles,
        resumen y tabla con scroll. Devuelve (controles, resumen, tabla)."""
        controls = ttk.Frame(parent)
        controls.pack(fill='x', padx=10, pady=8)
        summary = ttk.Label(parent, text="", font=('Arial', 9, 'italic'))
        summary.pack(anchor='w', padx=15, pady=(0, 4))
        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill='both', expand=True, padx=10, pady=5)
        vsb = tk.Scrollbar(tree_frame, orient='vertical', width=14, bd=0, highlightthickness=0,
                           bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        hsb = tk.Scrollbar(tree_frame, orient='horizontal', width=14, bd=0, highlightthickness=0,
                           bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        tree = ttk.Treeview(tree_frame, columns=columns, show='headings',
                            yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.config(command=tree.yview)
        hsb.config(command=tree.xview)
        for col, w in zip(columns, widths):
            tree.heading(col, text=col)
            tree.column(col, width=w, anchor='w')
        tree.tag_configure('alumno', background='#f0f8ff')
        tree.tag_configure('personal', background='#fff8f0')
        tree.tag_configure('vencido', background='#ffcccc', foreground='#8b0000')
        tree.tag_configure('total', background='#EAF0FF', font=('Arial', 9, 'bold'))
        tree.grid(row=0, column=0, sticky='nsew')
        vsb.grid(row=0, column=1, sticky='ns')
        hsb.grid(row=1, column=0, sticky='ew')
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)
        return controls, summary, tree

    def create_periodic_reports_tab(self):
        tab = ttk.Frame(self.notebook)
        self._periodic_tab = tab
        self.notebook.add(tab, text="🗓️ Reportes Periódicos")
        self._period_state = {}
        nb = ttk.Notebook(tab)
        nb.pack(fill='both', expand=True, padx=6, pady=6)
        self._periodic_nb = nb
        now = datetime.now()

        # ---- 1) Préstamos por semestre (cada 6 meses) ----
        p1 = ttk.Frame(nb)
        nb.add(p1, text="Préstamos cada 6 meses")
        self._period_sub_semestral = p1
        cols1 = ('ID', 'Libro', 'Tipo Usuario', 'Lector', 'Especialidad / Carrera',
                 'Semestre y Grupo', 'Puesto', 'Sexo', 'Fecha Salida', 'Fecha Límite',
                 'Estado', 'Tipo Préstamo')
        c1, self._sem_summary, self._sem_tree = self._period_panel(
            p1, cols1, [50, 220, 80, 160, 150, 120, 130, 50, 100, 110, 80, 110])
        ttk.Label(c1, text="Año:").pack(side='left', padx=5)
        self._sem_year = ttk.Spinbox(c1, from_=2000, to=2100, width=6)
        self._sem_year.pack(side='left', padx=5)
        self._sem_year.set(now.year)
        ttk.Label(c1, text="Periodo:").pack(side='left', padx=(15, 5))
        self._sem_half = ttk.Combobox(c1, state='readonly', width=24,
                                      values=['1.er periodo (Ene – Jun)', '2.º periodo (Jul – Dic)'])
        self._sem_half.pack(side='left', padx=5)
        self._sem_half.current(0 if now.month <= 6 else 1)
        ttk.Label(c1, text="Filtrar:").pack(side='left', padx=(15, 5))
        self._sem_filter = ttk.Combobox(c1, values=['Todos', 'Alumno', 'Personal'],
                                        state='readonly', width=10)
        self._sem_filter.pack(side='left', padx=5)
        self._sem_filter.set('Todos')
        ttk.Button(c1, text="📊 Generar", command=self.generate_semester_report).pack(side='left', padx=10)
        ttk.Button(c1, text="📥 Exportar Excel",
                   command=lambda: self._period_export('semestral')).pack(side='left', padx=5)

        # ---- 2) Préstamos de libros cada mes ----
        p2 = ttk.Frame(nb)
        nb.add(p2, text="Préstamos de libros por mes")
        self._period_sub_mensual = p2
        cols2 = ('Mes', 'Préstamos', 'Devueltos', 'Activos', 'Vencidos',
                 'Alumnos', 'Personal', 'Libro más prestado')
        c2, self._mes_summary, self._mes_tree = self._period_panel(
            p2, cols2, [110, 90, 90, 80, 80, 80, 80, 320])
        ttk.Label(c2, text="Año:").pack(side='left', padx=5)
        self._mes_year = ttk.Spinbox(c2, from_=2000, to=2100, width=6)
        self._mes_year.pack(side='left', padx=5)
        self._mes_year.set(now.year)
        ttk.Button(c2, text="📊 Generar", command=self.generate_monthly_summary).pack(side='left', padx=10)
        ttk.Button(c2, text="📥 Exportar Excel",
                   command=lambda: self._period_export('mensual')).pack(side='left', padx=5)

        # ---- 3) Deudores por mes ----
        p3 = ttk.Frame(nb)
        nb.add(p3, text="Deudores por mes")
        self._period_sub_deudores = p3
        cols3 = ('ID', 'Libro', 'Usuario', 'Detalle', 'Sexo', 'Fecha Préstamo',
                 'Fecha Límite', 'Días Vencidos', 'Tipo')
        c3, self._deu_summary, self._deu_tree = self._period_panel(
            p3, cols3, [50, 200, 150, 150, 50, 100, 100, 100, 100])
        ttk.Label(c3, text="Mes:").pack(side='left', padx=5)
        self._deu_month = ttk.Combobox(c3, state='readonly', width=12, values=self._MESES_ES)
        self._deu_month.pack(side='left', padx=5)
        self._deu_month.current(now.month - 1)
        ttk.Label(c3, text="Año:").pack(side='left', padx=5)
        self._deu_year = ttk.Spinbox(c3, from_=2000, to=2100, width=6)
        self._deu_year.pack(side='left', padx=5)
        self._deu_year.set(now.year)
        ttk.Button(c3, text="📊 Generar", command=self.generate_debtors_by_month).pack(side='left', padx=10)
        ttk.Button(c3, text="📥 Exportar Excel",
                   command=lambda: self._period_export('deudores')).pack(side='left', padx=5)

        # ---- 4) Reporte mensual de libros (estadística por libro) ----
        p4 = ttk.Frame(nb)
        nb.add(p4, text="Reporte mensual de libros")
        self._period_sub_libros = p4
        cols4 = ('Libro', 'Autor', 'Dewey', 'Veces prestado', 'Devueltos',
                 'Pendientes', 'Alumnos', 'Personal')
        c4, self._lib_summary, self._lib_tree = self._period_panel(
            p4, cols4, [280, 180, 80, 100, 80, 90, 80, 80])
        ttk.Label(c4, text="Mes:").pack(side='left', padx=5)
        self._lib_month = ttk.Combobox(c4, state='readonly', width=12, values=self._MESES_ES)
        self._lib_month.pack(side='left', padx=5)
        self._lib_month.current(now.month - 1)
        ttk.Label(c4, text="Año:").pack(side='left', padx=5)
        self._lib_year = ttk.Spinbox(c4, from_=2000, to=2100, width=6)
        self._lib_year.pack(side='left', padx=5)
        self._lib_year.set(now.year)
        ttk.Button(c4, text="📊 Generar", command=self.generate_books_monthly_report).pack(side='left', padx=10)
        ttk.Button(c4, text="📥 Exportar Excel",
                   command=lambda: self._period_export('libros')).pack(side='left', padx=5)

    def show_periodic_report(self, which):
        """Lleva al usuario a un sub-reporte (lo usa el menú deslizante)."""
        tab = getattr(self, '_periodic_tab', None)
        if tab is None:
            messagebox.showerror("Acceso Denegado", "Se requieren permisos de administrador")
            return
        try:
            self.notebook.select(tab)
            self._periodic_nb.select(getattr(self, f'_period_sub_{which}'))
        except Exception:
            pass

    def _period_fill(self, tree, rows, tags=None):
        children = tree.get_children()
        if children:
            tree.delete(*children)
        for i, vals in enumerate(rows):
            tree.insert('', 'end', values=vals, tags=((tags[i],) if (tags and tags[i]) else ()))

    def generate_semester_report(self):
        try:
            year = int(self._sem_year.get())
            half = 1 + self._sem_half.current()
            if half not in (1, 2) or not (2000 <= year <= 2100):
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Año y periodo deben ser válidos")
            return
        try:
            filtro = self._sem_filter.get()
            t = self.db.semester_table(year, half, filtro)
            rows, tags, por_mes = t['rows'], t['tags'], t['por_mes']
            alumnos, personal, periodo = t['alumnos'], t['personal'], t['periodo']
            self._period_fill(self._sem_tree, rows, tags)
            desglose = "  ·  ".join(f"{self._MESES_ES[m - 1][:3]}: {por_mes.get(m, 0)}" for m in t['meses'])
            self._sem_summary.config(
                text=f"Total: {len(rows)} préstamo(s)  |  Alumnos: {alumnos}  |  Personal: {personal}   ({desglose})")
            self._period_state['semestral'] = {
                'label': 'préstamos cada 6 meses',
                'sheet': f"Préstamos {periodo} {year}"[:31],
                'file': f"prestamos_{year}_{'ene-jun' if half == 1 else 'jul-dic'}.xlsx",
                'headers': ['ID', 'Libro', 'Tipo Usuario', 'Lector', 'Especialidad / Carrera',
                            'Semestre y Grupo', 'Puesto', 'Sexo', 'Fecha Salida', 'Fecha Límite',
                            'Estado', 'Tipo Préstamo'],
                'rows': rows, 'tags': tags,
                'summary': [['Periodo', f"{periodo} {year}"], ['Filtro', filtro],
                            ['Total de préstamos', len(rows)], ['Alumnos', alumnos],
                            ['Personal', personal], []] +
                           [[self._MESES_ES[m - 1], por_mes.get(m, 0)] for m in t['meses']],
            }
            audit("REPORTE_PERIODICO_GENERADO", self.current_user,
                  f"El usuario '{self.current_user}' generó el reporte de préstamos cada 6 meses ({periodo} {year}). Filtro: {filtro}. Resultados: {len(rows)} préstamo(s).")
        except Exception as e:
            messagebox.showerror("Error", f"Error al generar reporte: {e}")

    def generate_monthly_summary(self):
        try:
            year = int(self._mes_year.get())
            if not (2000 <= year <= 2100):
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "El año debe ser un número válido")
            return
        try:
            t = self.db.monthly_table(year)
            rows, tags, tot = t['rows'], t['tags'], t['tot']
            self._period_fill(self._mes_tree, rows, tags)
            self._mes_summary.config(
                text=f"Año {year}: {tot['total']} préstamo(s)  |  Devueltos: {tot['devueltos']}  |  "
                     f"Activos: {tot['activos']}  |  Vencidos: {tot['vencidos']}")
            self._period_state['mensual'] = {
                'label': 'préstamos de libros por mes',
                'sheet': f"Préstamos por mes {year}"[:31],
                'file': f"prestamos_por_mes_{year}.xlsx",
                'headers': ['Mes', 'Préstamos', 'Devueltos', 'Activos', 'Vencidos',
                            'Alumnos', 'Personal', 'Libro más prestado'],
                'rows': rows, 'tags': tags, 'summary': [],
            }
            audit("REPORTE_PERIODICO_GENERADO", self.current_user,
                  f"El usuario '{self.current_user}' generó el resumen de préstamos de libros por mes del año {year}. Total: {tot['total']} préstamo(s).")
        except Exception as e:
            messagebox.showerror("Error", f"Error al generar reporte: {e}")

    def generate_debtors_by_month(self):
        try:
            month = self._deu_month.current() + 1
            year = int(self._deu_year.get())
            if not (1 <= month <= 12) or not (2000 <= year <= 2100):
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Mes y año deben ser válidos")
            return
        try:
            t = self.db.debtors_table(month, year)
            rows, personas = t['rows'], t['personas']
            self._period_fill(self._deu_tree, rows, ['vencido'] * len(rows))
            self._deu_summary.config(
                text=f"{self._MESES_ES[month - 1]} {year}: {len(rows)} préstamo(s) vencido(s) sin devolver  |  {personas} deudor(es)")
            self._period_state['deudores'] = {
                'label': 'deudores por mes',
                'sheet': f"Deudores {self._MESES_ES[month - 1]} {year}"[:31],
                'file': f"deudores_{year}_{month:02d}.xlsx",
                'headers': ['ID', 'Libro', 'Usuario', 'Detalle', 'Sexo', 'Fecha Préstamo',
                            'Fecha Límite', 'Días Vencidos', 'Tipo'],
                'rows': rows, 'tags': ['vencido'] * len(rows),
                'summary': [['Mes', f"{self._MESES_ES[month - 1]} {year}"],
                            ['Préstamos vencidos sin devolver', len(rows)], ['Deudores', personas],
                            ['Nota', 'Préstamos cuya fecha límite cae en el mes y siguen sin devolverse']],
            }
            audit("REPORTE_PERIODICO_GENERADO", self.current_user,
                  f"El usuario '{self.current_user}' generó el reporte de deudores del mes {month:02d}/{year}. Resultados: {len(rows)} préstamo(s), {personas} deudor(es).")
        except Exception as e:
            messagebox.showerror("Error", f"Error al generar reporte: {e}")

    def generate_books_monthly_report(self):
        try:
            month = self._lib_month.current() + 1
            year = int(self._lib_year.get())
            if not (1 <= month <= 12) or not (2000 <= year <= 2100):
                raise ValueError
        except ValueError:
            messagebox.showerror("Error", "Mes y año deben ser válidos")
            return
        try:
            rows = self.db.book_stats_for_month(month, year)
            self._period_fill(self._lib_tree, rows)
            total = sum(r[3] for r in rows)
            self._lib_summary.config(
                text=f"{self._MESES_ES[month - 1]} {year}: {len(rows)} libro(s) distinto(s) prestado(s)  |  {total} préstamo(s) en total")
            self._period_state['libros'] = {
                'label': 'reporte mensual de libros',
                'sheet': f"Libros {self._MESES_ES[month - 1]} {year}"[:31],
                'file': f"reporte_libros_{year}_{month:02d}.xlsx",
                'headers': ['Libro', 'Autor', 'Dewey', 'Veces prestado', 'Devueltos',
                            'Pendientes', 'Alumnos', 'Personal'],
                'rows': rows, 'tags': [], 'summary': [],
            }
            audit("REPORTE_PERIODICO_GENERADO", self.current_user,
                  f"El usuario '{self.current_user}' generó el reporte mensual de libros {month:02d}/{year}. Resultados: {len(rows)} libro(s), {total} préstamo(s).")
        except Exception as e:
            messagebox.showerror("Error", f"Error al generar reporte: {e}")

    def _period_export(self, key):
        if not self.require_admin():
            return
        st = getattr(self, '_period_state', {}).get(key)
        if not st or not st['rows']:
            messagebox.showwarning("Vacío", "Genere el reporte primero (y que tenga resultados) antes de exportar")
            return
        if not self.confirm_export_allowed(st['label']):
            return
        cat_key = {'semestral': 'prestamos_semestral', 'mensual': 'prestamos_por_mes',
                   'deudores': 'deudores_por_mes', 'libros': 'libros_por_mes'}[key]
        subir_a_drive = False
        if getattr(self, 'gdrive_manager', None) and self.gdrive_manager.is_connected():
            subir_a_drive = messagebox.askyesno(
                "Google Drive",
                f"¿También quieres subir este reporte a la carpeta de Google Drive "
                f"configurada para '{st['label']}'\n"
                f"(☰ Menú > Respaldo automático de reportes)?")
        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx", filetypes=[("Excel files", "*.xlsx")],
            initialfile=st['file'], title="Exportar reporte a Excel")
        if not filepath:
            return
        try:
            wb = openpyxl.Workbook()
            ws0 = wb.active
            hdr_fill = PatternFill("solid", fgColor="1746A2")
            hdr_font = Font(bold=True, color="FFFFFF")
            if st['summary']:
                ws0.title = "Resumen"
                for srow in st['summary']:
                    ws0.append(list(srow))
                for cell in ws0['A']:
                    cell.font = Font(bold=True)
                ws0.column_dimensions['A'].width = 34
                ws0.column_dimensions['B'].width = 34
                ws = wb.create_sheet(re.sub(r'[\\/*?:\[\]]', '-', st['sheet']))
            else:
                ws = ws0
                ws.title = re.sub(r'[\\/*?:\[\]]', '-', st['sheet'])
            ws.append(st['headers'])
            for cell in ws[1]:
                cell.fill = hdr_fill
                cell.font = hdr_font
                cell.alignment = Alignment(horizontal='center')
            fills = {'alumno': PatternFill("solid", fgColor="EAF4FF"),
                     'personal': PatternFill("solid", fgColor="FFF4EA"),
                     'vencido': PatternFill("solid", fgColor="FFE0E0"),
                     'total': PatternFill("solid", fgColor="EAF0FF")}
            tags = st.get('tags') or []
            for i, vals in enumerate(st['rows']):
                ws.append(list(vals))
                tg = tags[i] if i < len(tags) else ''
                if tg in fills:
                    for cell in ws[ws.max_row]:
                        cell.fill = fills[tg]
                        if tg == 'total':
                            cell.font = Font(bold=True)
            for col in ws.columns:
                max_len = max((len(str(c.value or '')) for c in col), default=0)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 3, 50)
            ws.freeze_panes = "A2"
            wb.save(filepath)
            drive_msg = ""
            if subir_a_drive:
                rm = getattr(self, 'reports_backup_manager', None)
                if rm is None:
                    drive_msg = "\n\n⚠️ No se pudo subir a Drive: el respaldo de reportes no está inicializado."
                else:
                    try:
                        ok, err = rm._upload_to_gdrive_folder(filepath, cat_key)
                        drive_msg = "\n\n☁️ Subido a Google Drive." if ok else f"\n\n⚠️ No se pudo subir a Drive: {err}"
                    except Exception as e:
                        drive_msg = f"\n\n⚠️ No se pudo subir a Drive: {e}"
            messagebox.showinfo("Éxito", f"Reporte exportado a:\n{filepath}{drive_msg}")
            audit("REPORTE_PERIODICO_EXPORTADO", self.current_user,
                  f"El reporte '{st['label']}' fue exportado a Excel por '{self.current_user}'. Registros: {len(st['rows'])}. Ruta: {filepath}.{' Subido a Drive.' if 'Subido' in drive_msg else ''}")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo exportar: {e}")

    def create_debtors_tab(self):
        tab = ttk.Frame(self.notebook)
        self._debtor_tab = tab
        self.notebook.add(tab, text="⚠️ Reporte Deudores")

                                                                        
                                                                      
                                                                    
                                                                        
                                                                     
                                                                    
        self.notebook.bind('<<NotebookTabChanged>>', self._on_notebook_tab_changed, add='+')

        search_bar = tk.Frame(tab, bg='#F3F6FC')
        search_bar.pack(fill='x', padx=10, pady=(8, 2))
        tk.Label(search_bar, text="🔍 Buscar:", bg='#F3F6FC', font=('Arial', 10)).pack(side='left', padx=(0, 5))
        self._debtor_search_var = tk.StringVar()
        self._debtor_search_var.trace_add('write', lambda *a: self._filter_debtors())
        search_debtor = tk.Entry(search_bar, textvariable=self._debtor_search_var,
                                 font=('Arial', 10), relief='solid', bd=1, width=30)
        search_debtor.pack(side='left', ipady=4)

        cols = ('ID', 'Libro', 'Usuario', 'Detalle', 'Sexo', 'Fecha Préstamo', 'Fecha Límite', 'Días Vencidos', 'Tipo')
        self.debtor_tree = ttk.Treeview(tab, columns=cols, show='headings', height=15)
        col_widths = [50, 200, 150, 150, 50, 100, 100, 100, 100]
        for col, w in zip(cols, col_widths):
            self.debtor_tree.heading(col, text=col)
            self.debtor_tree.column(col, width=w)
        
        self.debtor_tree.tag_configure('overdue', background='#ffcccc', foreground='#8b0000')
        
        self.debtor_tree.pack(fill='both', expand=True, padx=10, pady=5)
        scroll = tk.Scrollbar(tab, orient='vertical', command=self.debtor_tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        scroll.pack(side='right', fill='y')
        self.debtor_tree.configure(yscrollcommand=scroll.set)

        btn_frame = tk.Frame(tab, bg='#F3F6FC')
        btn_frame.pack(pady=10)
        
        tk.Button(btn_frame, text="🔄 Actualizar Lista", 
                  bg='#1746A2', fg='white', bd=0, padx=20, pady=5,
                  activebackground='#2563C2', cursor='hand2',
                  command=self.refresh_debtors).pack(side='left', padx=5)

        tk.Button(btn_frame, text="📥 Exportar a Excel",
                  bg='#27ae60', fg='white', bd=0, padx=20, pady=5,
                  activebackground='#1e8449', cursor='hand2',
                  command=self.export_debtors_to_excel).pack(side='left', padx=5)

        self._debtor_rows_cache = []
        self.refresh_debtors()

    def _on_notebook_tab_changed(self, event=None):
        """Refresca la pestaña de Deudores automáticamente cada vez que el
        usuario entra a ella, en lugar de mostrar solo los datos que había
        al momento de abrir el programa. También aplica una transición
        visual suave (fade) sobre la pestaña recién seleccionada."""
        try:
            tab_widget = getattr(self, '_debtor_tab', None)
            if tab_widget is None:
                return
            current = self.notebook.select()
            if current and str(current) == str(tab_widget):
                self.refresh_debtors()
        except Exception:
            pass

    def refresh_debtors(self):
        try:
            overdue = self.db.get_overdue_loans()
            today = datetime.now().date()
            rows = []
            for loan in overdue:
                due = Database._parse_date_lenient(loan[8])
                if due is None:
                                                                  
                                                                         
                    continue
                days = (today - due).days
                rows.append((
                    loan[0], loan[-1], loan[4], loan[5], loan[6], loan[7], loan[8], days, loan[11]
                ))
            self._debtor_rows_cache = rows
            self._filter_debtors()
        except Exception as e:
            messagebox.showerror("Error", f"Error: {e}")

    def _filter_debtors(self):
        kw = getattr(self, '_debtor_search_var', None)
        keyword = kw.get().lower() if kw else ""
        children = self.debtor_tree.get_children()
        if children:
            self.debtor_tree.delete(*children)
        for vals in self._debtor_rows_cache:
            if keyword and not any(keyword in str(v).lower() for v in vals):
                continue
            self.debtor_tree.insert('', 'end', values=vals, tags=('overdue',))

    def export_debtors_to_excel(self):
        if not self.require_admin():
            return
        if not self._debtor_rows_cache:
            messagebox.showwarning("Vacío", "No hay deudores para exportar. Actualice la lista primero.")
            return
        if not self.confirm_export_allowed("deudores"):
            return
        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx")],
            initialfile=f"deudores_{datetime.now().strftime('%Y-%m-%d')}.xlsx",
            title="Exportar deudores a Excel"
        )
        if not filepath:
            return
        try:
            from openpyxl.styles import Font, PatternFill, Alignment
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Deudores"
            headers = ['ID', 'Libro', 'Usuario', 'Detalle', 'Sexo',
                       'Fecha Préstamo', 'Fecha Límite', 'Días Vencidos', 'Tipo']
            ws.append(headers)
            hdr_fill = PatternFill("solid", fgColor="8B0000")
            hdr_font = Font(bold=True, color="FFFFFF")
            for cell in ws[1]:
                cell.fill = hdr_fill
                cell.font = hdr_font
                cell.alignment = Alignment(horizontal='center')
            row_fill = PatternFill("solid", fgColor="FFE0E0")
            for vals in self._debtor_rows_cache:
                ws.append(list(vals))
                for cell in ws[ws.max_row]:
                    cell.fill = row_fill
            for col in ws.columns:
                max_len = max((len(str(c.value or '')) for c in col), default=0)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 3, 50)
            wb.save(filepath)
            messagebox.showinfo("Éxito", f"Deudores exportados a:\n{filepath}")
            audit("DEUDORES_EXPORTADOS", self.current_user, f"La lista de deudores (préstamos vencidos) fue exportada a Excel por '{self.current_user}'. Total de registros exportados: {len(self._debtor_rows_cache)}. Ruta: {filepath}.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo exportar: {e}")

                                                         
    def export_active_loans_to_excel(self):
        if not self.require_admin():
            return
        rows = [self.loan_tree.item(iid, 'values') for iid in self.loan_tree.get_children()]
        if not rows:
            messagebox.showwarning("Vacío", "No hay préstamos activos para exportar.")
            return
        if not self.confirm_export_allowed("prestamos_activos"):
            return
        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx")],
            initialfile=f"prestamos_activos_{datetime.now().strftime('%Y-%m-%d')}.xlsx",
            title="Exportar préstamos activos a Excel"
        )
        if not filepath:
            return
        try:
            headers = list(self.loan_tree['columns'])
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Préstamos Activos"
            ws.append(headers)
            hdr_fill = PatternFill("solid", fgColor="1746A2")
            hdr_font = Font(bold=True, color="FFFFFF")
            for cell in ws[1]:
                cell.fill = hdr_fill
                cell.font = hdr_font
                cell.alignment = Alignment(horizontal='center')
            row_fill = PatternFill("solid", fgColor="FFE6EA")
            for vals in rows:
                ws.append(list(vals))
                for cell in ws[ws.max_row]:
                    cell.fill = row_fill
            for col in ws.columns:
                max_len = max((len(str(c.value or '')) for c in col), default=0)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 3, 50)

                                                                            
                                                                          
                                                                      
            try:
                full_rows = self.db.get_active_loans_full()
            except Exception:
                full_rows = []

            if full_rows:
                ws2 = wb.create_sheet("Préstamos - Libro y Préstamo completos")
                headers2 = [
                                                  
                    'ID Libro', 'Total Ejemplares Ficha', 'Ejemplares Disponibles',
                    'Adquisición (todas)', 'Letra Autor', 'Número Autor', 'Código Dewey',
                    'Título', 'Autor', 'ISBN', 'Año', 'Editorial', 'Tamaño', 'Páginas',
                                                    
                    'ID Préstamo', 'ID Libro (préstamo)', 'Tipo de Usuario', 'ID Usuario',
                    'Nombre Usuario', 'Detalle Usuario (carrera/puesto)', 'Sexo Usuario',
                    'Fecha de Préstamo', 'Fecha Límite', 'Fecha de Devolución', 'Estado Préstamo',
                    'Tipo de Préstamo', 'Folio/Código de Barras', 'Registrado Por',
                    'Adquisición Prestada (ejemplar específico)'
                ]
                ws2.append(headers2)
                for cell in ws2[1]:
                    cell.fill = hdr_fill
                    cell.font = hdr_font
                    cell.alignment = Alignment(horizontal='center')
                for r in full_rows:
                    ws2.append([self._nv(v) for v in r])
                    for cell in ws2[ws2.max_row]:
                        cell.fill = row_fill
                for col in ws2.columns:
                    max_len = max((len(str(c.value or '')) for c in col), default=0)
                    ws2.column_dimensions[col[0].column_letter].width = min(max_len + 3, 50)

            wb.save(filepath)

            drive_msg = ""
            if getattr(self, 'gdrive_manager', None) and self.gdrive_manager.is_connected():
                if messagebox.askyesno(
                    "Google Drive",
                    "¿También quieres subir este archivo a la carpeta de Google Drive "
                    "configurada para 'Préstamos activos'?"
                ):
                    rm = getattr(self, 'reports_backup_manager', None)
                    if rm is None:
                        drive_msg = "\n\n⚠️ No se pudo subir a Drive: el respaldo de reportes no está inicializado."
                    else:
                        try:
                            ok, err = rm._upload_to_gdrive_folder(filepath, 'prestamos_activos')
                            drive_msg = "\n\n☁️ Subido a Google Drive." if ok else f"\n\n⚠️ No se pudo subir a Drive: {err}"
                        except Exception as e:
                            drive_msg = f"\n\n⚠️ No se pudo subir a Drive: {e}"

            messagebox.showinfo("Éxito", f"Préstamos activos exportados a:\n{filepath}{drive_msg}")
            audit("PRESTAMOS_ACTIVOS_EXPORTADOS", self.current_user,
                  f"La lista de préstamos activos fue exportada a Excel por '{self.current_user}'. "
                  f"Total de registros exportados: {len(rows)}. Incluye hoja con datos completos "
                  f"de libro y préstamo. Ruta: {filepath}.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo exportar: {e}")

    def import_loans_from_excel(self, filepath=None, desde_inventario=False):
        """Importa préstamos ACTIVOS desde un Excel exportado por la app,
        con vista previa y confirmación antes de guardar. Si se llama desde
        la importación de libros (desde_inventario=True) usa el mismo archivo
        y no avisa nada cuando el archivo no trae hoja de préstamos."""
        if not self.require_admin():
            return
        if filepath is None:
            filepath = filedialog.askopenfilename(
                filetypes=[("Excel files", "*.xlsx")],
                title="Importar préstamos activos desde Excel")
            if not filepath:
                return
        try:
            records, skipped = self.db.parse_loans_excel(filepath)
        except ValueError as e:
            if desde_inventario:
                return          # el archivo no trae hoja de préstamos
            messagebox.showerror("Error", f"No se pudo leer el archivo:\n{e}")
            return
        except Exception as e:
            if desde_inventario:
                return
            messagebox.showerror("Error", f"No se pudo leer el archivo:\n{e}")
            return
        if desde_inventario and not records and not skipped:
            return

        def _lista(items, fmt, n=8):
            txt = "\n".join(fmt(x) for x in items[:n])
            return txt + (f"\n… y {len(items) - n} más" if len(items) > n else "")

        omitidos_txt = ""
        if skipped:
            omitidos_txt = (f"\n\nSe OMITIRÁN {len(skipped)} fila(s):\n" +
                            _lista(skipped, lambda s: f"  • Fila {s[0]}: {s[1]}"))
        if not records:
            messagebox.showwarning("Nada que importar",
                                   "No hay préstamos nuevos para importar." + omitidos_txt)
            return
        intro = ("El archivo también trae la hoja de préstamos.\n\n" if desde_inventario else "")
        con_adv = [r for r in records if r['advertencias']]
        adv_txt = ""
        if con_adv:
            adv_txt = (f"\n\nAdvertencias ({len(con_adv)}):\n" +
                       _lista(con_adv, lambda r: f"  • Fila {r['fila']}: {r['advertencias'][0]}", 5))
        resumen = _lista(records, lambda r: f"  • {r['titulo']} → {r['user_name']} (vence {r['due_date']})")
        if not messagebox.askyesno(
                "Confirmar importación de préstamos",
                f"{intro}Se importarán {len(records)} préstamo(s) ACTIVO(S):\n\n{resumen}"
                f"{adv_txt}{omitidos_txt}\n\nCada uno restará 1 ejemplar disponible del libro "
                "y los vencidos aparecerán en deudores.\n\n¿Continuar?"):
            return
        if not messagebox.askyesno(
                "Última confirmación",
                f"Se guardarán {len(records)} préstamo(s) en la base de datos.\n"
                "Te recomendamos tener un respaldo reciente.\n\n¿Guardar ahora?",
                icon='warning'):
            return
        try:
            res = self.db.commit_loans_import(records, registered_by=self.current_user)
        except Exception as e:
            messagebox.showerror("Error", f"No se importó ningún préstamo (se revirtió todo):\n{e}")
            return
        try:
            audit("PRESTAMOS_IMPORTADOS", self.current_user or "-",
                  f"Se importaron {res['insertados']} préstamos activos desde '{filepath}'. "
                  f"Omitidos: {len(skipped)}.")
        except Exception:
            pass
        for fn in ('refresh_active_loans', 'refresh_debtors', 'refresh_books'):
            try:
                getattr(self, fn)()
            except Exception:
                pass
        extra = (f"\n\n⚠️ {res['sin_stock']} libro(s) ya estaban en 0 disponibles; "
                 "se registró el préstamo sin restar más.") if res['sin_stock'] else ""
        messagebox.showinfo("Listo", f"Préstamos importados: {res['insertados']}.{extra}")

    def import_excel_inventory(self):
        if not self.require_admin():
            return
        filepath = filedialog.askopenfilename(
            filetypes=[("Excel files", "*.xlsx"), ("Excel files", "*.xls")],
            title="Importar libros desde Excel"
        )
        if not filepath:
            return

        try:
            records = self.db.parse_excel_inventory(filepath)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo leer el archivo: {e}")
            return

        if not records:
            messagebox.showwarning("Sin datos", "El archivo no tiene filas con datos para importar.")
            return

        filas_observadas = [r for r in records if not r.get('sin_titulo') and not r['valid']]
        filas_sin_titulo = [r for r in records if r.get('sin_titulo')]
        duplicados_excel = self.db.detect_duplicate_adquisiciones_in_records(records)

        include_invalid = True
        include_sin_titulo = False
        if filas_observadas or duplicados_excel or filas_sin_titulo:
            popup = ImportIssuesTableWindow(self.root, filas_observadas, duplicados_excel, filas_sin_titulo)
            decision, include_sin_titulo = popup.show()
            if decision is None:
                return
            include_invalid = (decision == 'all')

                                                                            
                                                                         
                                                    
        ejemplares_a_importar = sum(
            (r.get('ejemplares', 1) if r.get('sin_titulo') else r['ejemplares'])
            for r in records
            if (r.get('sin_titulo') and include_sin_titulo) or (not r.get('sin_titulo') and (r['valid'] or include_invalid))
        )
        excede, total_actual, total_tras, limite, candidatos = self.db.check_inventory_limit(ejemplares_a_importar)
        if excede:
            aviso = format_inventory_limit_warning(total_actual, total_tras, limite, candidatos)
            if not messagebox.askyesno("Límite de inventario alcanzado", aviso + "\n\n¿Deseas continuar con la importación de todas formas?"):
                return

        try:
            resultado = self.db.commit_parsed_inventory(records, include_invalid, include_sin_titulo)
            mensajes = [f"Se importaron {resultado['count']} libros."]
            hay_observaciones = False

            if resultado['inserted_with_warnings']:
                hay_observaciones = True
                mensajes.append(
                    f"{resultado['inserted_with_warnings']} de ellos se incrustaron tal cual, "
                    "sin cumplir el formato bibliográfico estándar."
                )
            if resultado.get('inserted_sin_titulo'):
                hay_observaciones = True
                mensajes.append(
                    f"{resultado['inserted_sin_titulo']} se incrustaron sin título (se dejó vacío)."
                )
            if resultado['omitted_invalid']:
                hay_observaciones = True
                mensajes.append(
                    f"{resultado['omitted_invalid']} fila(s) se omitieron por no cumplir el formato "
                    "(elegiste corregirlas manualmente)."
                )
            if resultado['omitted_sin_titulo']:
                hay_observaciones = True
                mensajes.append(f"{resultado['omitted_sin_titulo']} fila(s) se omitieron por no tener título.")
            if resultado['errores_insercion']:
                hay_observaciones = True
                detalle_err = "\n".join(f"• {e}" for e in resultado['errores_insercion'][:25])
                mensajes.append(f"Errores al insertar:\n{detalle_err}")

            texto_final = "\n\n".join(mensajes)
            if hay_observaciones:
                messagebox.showwarning("Importación completada", texto_final)
            else:
                messagebox.showinfo("Éxito", texto_final)
            self.refresh_books()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo importar: {e}")
            return

        # Mismo archivo: si trae la hoja de préstamos ("En Préstamo"),
        # se importan también (con vista previa y confirmación).
        try:
            self.import_loans_from_excel(filepath, desde_inventario=True)
        except Exception as e:
            messagebox.showerror("Error", f"Los libros se importaron, pero no los préstamos: {e}")

    def export_excel_inventory(self):
        if not self.require_admin():
            return
        if not self.confirm_export_allowed("inventario de libros"):
            return

        subir_a_drive = False
        if getattr(self, 'gdrive_manager', None) and self.gdrive_manager.is_connected():
            subir_a_drive = messagebox.askyesno(
                "Google Drive",
                "¿También quieres subir este inventario a la carpeta de Google Drive "
                "configurada para 'Inventario (exportación manual)'?"
            )

        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel files", "*.xlsx")],
            title="Exportar libros a Excel"
        )
        if filepath:
            try:
                self.db.export_to_excel_inventory(filepath)

                drive_msg = ""
                if subir_a_drive:
                    rm = getattr(self, 'reports_backup_manager', None)
                    if rm is None:
                        drive_msg = "\n\n⚠️ No se pudo subir a Drive: el respaldo de reportes no está inicializado."
                    else:
                        try:
                            ok, err = rm._upload_to_gdrive_folder(filepath, 'inventario_manual')
                            drive_msg = "\n\n☁️ Subido a Google Drive." if ok else f"\n\n⚠️ No se pudo subir a Drive: {err}"
                        except Exception as e:
                            drive_msg = f"\n\n⚠️ No se pudo subir a Drive: {e}"

                messagebox.showinfo("Éxito", f"Libros exportados a {filepath}{drive_msg}")
                audit("EXPORTACION_MANUAL", self.current_user,
                      f"El usuario '{self.current_user}' exportó el inventario de libros a Excel. Ruta: {filepath}."
                      f"{' Subido a Drive.' if subir_a_drive and 'Subido' in drive_msg else ''}")
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo exportar: {e}")

    def reset_database(self):
        if not self.require_admin():
            return
        DangerResetDialog(self.root, self)



                                                                                 
    def open_donations_tab(self):
        """Cambia a la pestaña de donaciones si existe."""
        sources = getattr(self.notebook, '_libradat_tab_sources', {})
        for i in range(self.notebook.index('end')):
            tab_id = self.notebook.tabs()[i]
            title = sources.get(str(tab_id), self.notebook.tab(tab_id, 'text'))
            if "Donación" in title:
                self.notebook.select(i)
                return

    def open_donation_history(self):
        """Abre el historial de recibos de donación/subsidio en PDF, para
        consultarlos en cualquier momento (nombre de quien donó, grado y
        grupo, carrera y generación), sin importar en qué pestaña esté."""
        DonationHistoryWindow(
            self.root, self.db,
            gdrive_manager=getattr(self, 'gdrive_manager', None),
            donations_pdf_dir=os.path.join(BACKUPS_PATH, "donaciones_pdf")
        )

    def create_donations_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="📄 Reporte Donación/Subsidio")

                                                                            
                                                                      
                                                                       
                                                                         
                                                           
        outer = tk.Frame(tab, bg='#F3F6FC')
        outer.pack(fill='both', expand=True)

        don_canvas = tk.Canvas(outer, bg='#F3F6FC', highlightthickness=0)
        don_vsb = tk.Scrollbar(outer, orient='vertical', command=don_canvas.yview,
                                width=14, bd=0, highlightthickness=0,
                                bg='#9DB9F5', troughcolor='#EAF0FF',
                                activebackground='#1746A2')
        don_canvas.configure(yscrollcommand=don_vsb.set)
        don_vsb.pack(side='right', fill='y')
        don_canvas.pack(side='left', fill='both', expand=True)

        content = tk.Frame(don_canvas, bg='#F3F6FC')
        content_win = don_canvas.create_window((0, 0), window=content, anchor='nw')

        def _don_on_content_configure(event=None):
            don_canvas.configure(scrollregion=don_canvas.bbox("all"))
        content.bind("<Configure>", _don_on_content_configure)

        def _don_on_canvas_configure(event):
                                                                           
            don_canvas.itemconfig(content_win, width=event.width)
        don_canvas.bind("<Configure>", _don_on_canvas_configure)

        def _don_on_mousewheel(event):
            try:
                if not don_canvas.winfo_exists():
                    return
                if event.num == 4:
                    don_canvas.yview_scroll(-1, "units")
                elif event.num == 5:
                    don_canvas.yview_scroll(1, "units")
                else:
                    don_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            except tk.TclError:
                pass

        def _don_bind_mousewheel(event=None):
            don_canvas.bind_all("<MouseWheel>", _don_on_mousewheel)
            don_canvas.bind_all("<Button-4>", _don_on_mousewheel)
            don_canvas.bind_all("<Button-5>", _don_on_mousewheel)

        def _don_unbind_mousewheel(event=None):
            don_canvas.unbind_all("<MouseWheel>")
            don_canvas.unbind_all("<Button-4>")
            don_canvas.unbind_all("<Button-5>")

        don_canvas.bind("<Enter>", _don_bind_mousewheel)
        don_canvas.bind("<Leave>", _don_unbind_mousewheel)
        don_canvas.bind("<Destroy>", _don_unbind_mousewheel)

                                                                          
                                                                            
        tab = content

                                                                              
        hdr = tk.Frame(tab, bg='#1746A2', height=55)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr,
                 text="📄 Reporte de Donación de Acervo Bibliográfico / Subsidio Federal",
                 font=('Arial', 13, 'bold'), bg='#1746A2', fg='#F3F6FC').pack(expand=True)

                                                                               
        filter_frame = tk.Frame(tab, bg='#F3F6FC')
        filter_frame.pack(fill='x', padx=12, pady=(10, 4))

        tk.Label(filter_frame, text="Tipo de adquisición:",
                 font=('Arial', 10, 'bold'), bg='#F3F6FC').pack(side='left', padx=(0, 6))
        self._don_tipo_var = tk.StringVar(value="Todos")
        combo_tipo = ttk.Combobox(filter_frame,
                                  textvariable=self._don_tipo_var,
                                  values=["Todos", "Donación", "Subsidio Federal"],
                                  state='readonly', width=20)
        combo_tipo.pack(side='left', padx=4)

        tk.Label(filter_frame, text="Buscar (nombre/título/ISBN):",
                 font=('Arial', 10), bg='#F3F6FC').pack(side='left', padx=(14, 4))
        self._don_search_var = tk.StringVar()
        search_e = tk.Entry(filter_frame, textvariable=self._don_search_var,
                            font=('Arial', 10), relief='solid', bd=1, width=28)
        search_e.pack(side='left', ipady=3, padx=4)

        tk.Button(filter_frame, text="🔍 Filtrar",
                  bg='#1746A2', fg='white', bd=0, padx=12, pady=4,
                  activebackground='#2563C2', cursor='hand2',
                  command=self._refresh_donations).pack(side='left', padx=6)

        self._don_search_var.trace_add('write', lambda *a: self._refresh_donations())
        self._don_tipo_var.trace_add('write', lambda *a: self._refresh_donations())

                                                                               
        tree_frame = tk.Frame(tab, bg='#F3F6FC')
        tree_frame.pack(fill='both', expand=True, padx=12, pady=4)

        cols_don = ('Sel', 'N° Libro', 'Título', 'Autor', 'Editorial', 'ISBN',
                    'Año', 'Adquisición', 'Ejemplares', 'Tamaño', 'Páginas')
        self._don_tree = ttk.Treeview(tree_frame, columns=cols_don,
                                      show='headings', height=14)
        cw = [40, 70, 220, 150, 110, 110, 55, 110, 70, 90, 65]
        for col, w in zip(cols_don, cw):
            self._don_tree.heading(col, text=col)
            self._don_tree.column(col, width=w,
                                  anchor='center' if col in ('Sel', 'N° Libro', 'Año', 'Ejemplares', 'Páginas') else 'w')
        self._don_tree.tag_configure('donacion',   background='#eaf4ea')
        self._don_tree.tag_configure('subsidio',   background='#eaf0f8')
        self._don_tree.tag_configure('otro',       background='#ffffff')
        self._don_tree.tag_configure('selected',   background='#fff3cd')

        vsb = tk.Scrollbar(tree_frame, orient='vertical',   command=self._don_tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        hsb = tk.Scrollbar(tree_frame, orient='horizontal', command=self._don_tree.xview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        self._don_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side='right', fill='y')
        hsb.pack(side='bottom', fill='x')
        self._don_tree.pack(fill='both', expand=True)
        self._don_tree.bind('<ButtonRelease-1>', self._toggle_don_selection)
        self._don_tree.bind('<Double-1>', self._don_open_ejemplar_dialog_from_event)

                                                                              
        bottom = tk.Frame(tab, bg='#EAF0FF', relief='solid', bd=1)
        bottom.pack(fill='x', padx=12, pady=(0, 8))

        tk.Label(bottom,
                 text="Datos para el recibo (se imprimirán en el PDF)",
                 font=('Arial', 10, 'bold'), bg='#EAF0FF', fg='#15264B').pack(anchor='w', padx=10, pady=(6, 2))

        fields_frame = tk.Frame(bottom, bg='#EAF0FF')
        fields_frame.pack(fill='x', padx=10, pady=(0, 8))

        cfg = self.app_cfg

        def _lbl_entry(parent, label, default='', width=22, row=0, col=0):
            tk.Label(parent, text=label + ":", font=('Arial', 9, 'bold'),
                     bg='#EAF0FF', fg='#15264B', anchor='e', width=18).grid(
                row=row, column=col*2, sticky='e', padx=(8, 4), pady=3)
            var = tk.StringVar(value=default)
            e = tk.Entry(parent, textvariable=var, font=('Arial', 9),
                         relief='solid', bd=1, width=width)
            e.grid(row=row, column=col*2+1, sticky='w', padx=(0, 12), pady=3)
            return var

                                                                              
                                                                          
                                                                     
                                                   
        self._don_nombre_label = tk.Label(fields_frame, text="Nombre del Alumno:", font=('Arial', 9, 'bold'),
                 bg='#EAF0FF', fg='#15264B', anchor='e', width=18)
        self._don_nombre_label.grid(row=0, column=0, sticky='e', padx=(8, 4), pady=3)

        nombre_frame = tk.Frame(fields_frame, bg='#EAF0FF')
        nombre_frame.grid(row=0, column=1, sticky='w', padx=(0, 4), pady=3)
        self._don_nombre_var = tk.StringVar()
        self._don_nombre_entry = tk.Entry(nombre_frame, textvariable=self._don_nombre_var,
                 font=('Arial', 9), relief='solid', bd=1, width=26)
        self._don_nombre_entry.pack(side='left')
        self._don_buscar_btn = tk.Button(nombre_frame, text="👤 Buscar",
                  bg='#1746A2', fg='white', font=('Arial', 8, 'bold'),
                  bd=0, padx=6, pady=2, cursor='hand2',
                  activebackground='#2563C2',
                  command=self._don_open_student_picker)
        self._don_buscar_btn.pack(side='left', padx=(4, 0))
                                                                            
                                                                           
                                                                          
                                                                       
        self._don_agregar_btn = tk.Button(nombre_frame, text="➕ Agregar a la lista",
                  bg='#27ae60', fg='white', font=('Arial', 8, 'bold'),
                  bd=0, padx=6, pady=2, cursor='hand2',
                  activebackground='#229954',
                  command=self._don_agregar_donante)
        self._don_agregar_btn.pack(side='left', padx=(4, 0))

                                                                       
                                                                           
                                                                        
                                                                         
                                      
        self._don_carrera_label = tk.Label(fields_frame, text="Carrera:", font=('Arial', 9, 'bold'),
                 bg='#EAF0FF', fg='#15264B', anchor='e', width=18)
        self._don_carrera_var = tk.StringVar()
        carrera_frame = tk.Frame(fields_frame, bg='#EAF0FF')
        self._don_carrera_frame = carrera_frame
        self._don_carrera_entry = tk.Entry(carrera_frame, textvariable=self._don_carrera_var,
                 font=('Arial', 9), relief='solid', bd=1, width=22, state='readonly')
        self._don_carrera_entry.pack(side='left')

        def _elegir_carrera():
            valor = self._pick_carrera_dialog(self.root, self._don_carrera_var.get())
            if valor:
                self._don_carrera_var.set(valor)

        self._don_carrera_btn = tk.Button(carrera_frame, text="✏️", font=('Arial', 8, 'bold'),
                  bg='#1746A2', fg='white', bd=0, padx=6, pady=1, cursor='hand2',
                  activebackground='#2563C2', command=_elegir_carrera)
        self._don_carrera_btn.pack(side='left', padx=(4, 0))

        self._don_gen_label = tk.Label(fields_frame, text="Generación:", font=('Arial', 9, 'bold'),
                 bg='#EAF0FF', fg='#15264B', anchor='e', width=18)
        self._don_gen_var = tk.StringVar()
        self._don_gen_entry = tk.Entry(fields_frame, textvariable=self._don_gen_var,
                 font=('Arial', 9), relief='solid', bd=1, width=14)

        self._don_grado_grupo_label = tk.Label(fields_frame, text="Grado y Grupo:", font=('Arial', 9, 'bold'),
                 bg='#EAF0FF', fg='#15264B', anchor='e', width=18)
        self._don_grado_grupo_var = tk.StringVar()
        self._don_grado_grupo_entry = tk.Entry(fields_frame, textvariable=self._don_grado_grupo_var,
                 font=('Arial', 9), relief='solid', bd=1, width=14, state='readonly')

        def _don_grid_carrera_gen():
            self._don_carrera_label.grid(row=0, column=2, sticky='e', padx=(8, 4), pady=3)
            self._don_carrera_frame.grid(row=0, column=3, sticky='w', padx=(0, 12), pady=3)
            self._don_gen_label.grid(row=0, column=4, sticky='e', padx=(8, 4), pady=3)
            self._don_gen_entry.grid(row=0, column=5, sticky='w', padx=(0, 12), pady=3)
            self._don_grado_grupo_label.grid(row=1, column=4, sticky='e', padx=(8, 4), pady=3)
            self._don_grado_grupo_entry.grid(row=1, column=5, sticky='w', padx=(0, 12), pady=3)

        self._don_instit_var   = _lbl_entry(fields_frame, "Institución",
                                             cfg.get('institution_full', ''), 35, 1, 0)
        self._don_ciudad_var   = _lbl_entry(fields_frame, "Ciudad",
                                             "Tula de Allende, Hgo.", 22, 1, 1)
        self._don_fecha_var    = _lbl_entry(fields_frame, "Fecha",
                                             datetime.now().strftime("%d/%m/%Y"), 14, 1, 2)
        self._don_jefe_bib_var = _lbl_entry(fields_frame, "Jefe de Biblioteca",
                                             "Gustavo Blas Cruz Corona", 28, 2, 0)
        self._don_jefe_ser_var = _lbl_entry(fields_frame, "Jefe Serv. Escolares",
                                             "Ing. Rubén Cruz Muciño", 28, 2, 1)
                                                                       
                                                                          
                                                                            
                                                                       
        tk.Label(fields_frame, text="Tipo de recibo:", font=('Arial', 9, 'bold'),
                 bg='#EAF0FF', fg='#15264B', anchor='e', width=18).grid(
            row=2, column=4, sticky='e', padx=(8, 4), pady=3)
        self._don_tipo_rec_var = tk.StringVar(value="")
        tipo_rec_combo = ttk.Combobox(fields_frame, textvariable=self._don_tipo_rec_var,
                                       values=["Donación (Alumno)",
                                               "Donación (Empresa/Persona)",
                                               "Subsidio Federal"],
                                       state='readonly', width=26)
        tipo_rec_combo.grid(row=2, column=5, sticky='w', padx=(0, 12), pady=3)

        def _don_on_tipo_change(*_a):
            tipo = self._don_tipo_rec_var.get()
            es_alumno = (tipo == "Donación (Alumno)")
            if tipo == "Donación (Alumno)":
                self._don_nombre_label.config(text="Nombre del Alumno:")
            elif tipo == "Donación (Empresa/Persona)":
                self._don_nombre_label.config(text="Nombre de la Empresa/Persona:")
            elif tipo == "Subsidio Federal":
                self._don_nombre_label.config(text="Nombre del Subsidio:")
            else:
                self._don_nombre_label.config(text="Nombre del Alumno:")
            if es_alumno:
                _don_grid_carrera_gen()
                                                                                     
                                                                                
                self._don_carrera_entry.config(state='readonly')
                self._don_carrera_btn.config(state='normal')
                self._don_gen_entry.config(state='normal')
                self._don_grado_grupo_entry.config(state='normal')
                self._don_buscar_btn.config(state='normal')
                self._don_nombre_entry.config(state='normal')
            else:
                self._don_carrera_var.set("")
                self._don_gen_var.set("")
                self._don_grado_grupo_var.set("")
                self._don_carrera_label.grid_remove()
                self._don_carrera_frame.grid_remove()
                self._don_gen_label.grid_remove()
                self._don_gen_entry.grid_remove()
                self._don_grado_grupo_label.grid_remove()
                self._don_grado_grupo_entry.grid_remove()
                                                                            
                                                     
                self._don_buscar_btn.config(state='disabled')
                self._don_nombre_entry.config(state='normal')
        self._don_tipo_rec_var.trace_add('write', _don_on_tipo_change)
        _don_on_tipo_change()

                                                                             
                                                                            
                                                             
                                                                         
                                                                       
        self._don_secretaria_var = _lbl_entry(fields_frame, "Secretaría/Dependencia",
                                               "SECRETARÍA DE EDUCACIÓN PÚBLICA", 35, 3, 0)
        self._don_area_var       = _lbl_entry(fields_frame, "Área/Oficina",
                                               "RECURSOS DIDÁCTICOS Y BIBLIOGRÁFICOS", 35, 3, 1)
                                     
        self._don_students_data = []
        self._don_load_students_combos()
                                         
        self._don_donantes_list = []                                                    

        donantes_frame = tk.Frame(bottom, bg='#EAF0FF')
        donantes_frame.pack(fill='x', padx=10, pady=(2, 8))

        tk.Label(donantes_frame,
                 text="Donantes agregados (opcional — para donación entre varios alumnos):",
                 font=('Arial', 9, 'bold'), bg='#EAF0FF', fg='#15264B').pack(anchor='w')

        donantes_body = tk.Frame(donantes_frame, bg='#EAF0FF')
        donantes_body.pack(fill='x', pady=(3, 0))

        self._don_donantes_tree = ttk.Treeview(
            donantes_body, columns=('Nombre', 'Carrera', 'Generación', 'Grado y Grupo'),
            show='headings', height=3)
        self._don_donantes_tree.heading('Nombre', text='Nombre')
        self._don_donantes_tree.heading('Carrera', text='Carrera')
        self._don_donantes_tree.heading('Generación', text='Generación')
        self._don_donantes_tree.heading('Grado y Grupo', text='Grado y Grupo')
        self._don_donantes_tree.column('Nombre', width=220)
        self._don_donantes_tree.column('Carrera', width=160)
        self._don_donantes_tree.column('Generación', width=100, anchor='center')
        self._don_donantes_tree.column('Grado y Grupo', width=100, anchor='center')
        self._don_donantes_tree.pack(side='left', fill='x', expand=True)

        donantes_btns = tk.Frame(donantes_body, bg='#EAF0FF')
        donantes_btns.pack(side='left', padx=(8, 0))
        tk.Button(donantes_btns, text="🗑 Quitar seleccionado",
                  bg='#c0392b', fg='white', font=('Arial', 8, 'bold'),
                  bd=0, padx=8, pady=3, cursor='hand2',
                  activebackground='#922b21',
                  command=self._don_quitar_donante).pack(fill='x', pady=(0, 4))
        tk.Button(donantes_btns, text="🧹 Vaciar lista",
                  bg='#7f8c8d', fg='white', font=('Arial', 8, 'bold'),
                  bd=0, padx=8, pady=3, cursor='hand2',
                  activebackground='#95a5a6',
                  command=self._don_vaciar_donantes).pack(fill='x')

                                                                              
        btn_row = tk.Frame(tab, bg='#F3F6FC')
        btn_row.pack(pady=(0, 10))

        tk.Button(btn_row, text="✅ Seleccionar todo",
                  bg='#27ae60', fg='white', bd=0, padx=14, pady=5,
                  activebackground='#229954', cursor='hand2',
                  command=self._don_select_all).pack(side='left', padx=5)

        tk.Button(btn_row, text="☐ Deseleccionar todo",
                  bg='#7f8c8d', fg='white', bd=0, padx=14, pady=5,
                  activebackground='#95a5a6', cursor='hand2',
                  command=self._don_deselect_all).pack(side='left', padx=5)

        tk.Button(btn_row, text="📦 Elegir ejemplar/adquisición",
                  bg='#F0B84A', fg='white', bd=0, padx=14, pady=5,
                  activebackground='#8f7143', cursor='hand2',
                  command=self._don_choose_ejemplar).pack(side='left', padx=5)

        tk.Button(btn_row, text="🔄 Actualizar lista",
                  bg='#2980b9', fg='white', bd=0, padx=14, pady=5,
                  activebackground='#1a5276', cursor='hand2',
                  command=lambda: [self._don_load_students_combos(), self._refresh_donations(force_reload=True)]).pack(side='left', padx=5)

        tk.Button(btn_row, text="📄 Generar PDF del recibo",
                  bg='#1746A2', fg='white', bd=0, padx=18, pady=5,
                  activebackground='#2563C2', cursor='hand2',
                  command=self._generate_donation_pdf).pack(side='left', padx=5)

        self._don_selected_ids = set()
        self._don_ejemplar_overrides = {}
        self._don_books_cache = None
        self._refresh_donations()

                                                                             
    def _don_load_students_combos(self):
        """Carga los nombres y carreras de estudiantes en los combos del recibo."""
        try:
            students = self.db.get_all_students()
            self._don_students_data = []
            for s in students:
                name    = s[1] or ''
                career  = s[2] or ''
                grado   = s[5] or ''
                gletter = s[6] or ''
                grupo   = s[3] or ''
                gen_str = self.db.combine_grado_grupo(grado, gletter) or grupo or ''
                self._don_students_data.append((name, career, gen_str))
        except Exception as e:
            print(f"Error cargando combos de donación: {e}")

                                                                             
    def _don_refresh_donantes_tree(self):
        for row in self._don_donantes_tree.get_children():
            self._don_donantes_tree.delete(row)
        for d in self._don_donantes_list:
            self._don_donantes_tree.insert('', 'end',
                values=(d['nombre'], d.get('carrera', ''), d.get('gen', ''), d.get('grado_grupo', '')))

    def _don_agregar_donante(self):
        """Agrega el donante capturado actualmente (campo Nombre + Carrera/
        Generación si aplica) a la lista de donantes del recibo, y limpia
        los campos para poder capturar al siguiente. Así se puede armar un
        recibo donde varios alumnos donan un mismo libro (o lote de libros)
        en conjunto."""
        nombre = self._don_nombre_var.get().strip()
        if not nombre:
            messagebox.showwarning("Nombre requerido",
                "Escribe o busca un nombre antes de agregarlo a la lista de donantes.")
            return
        carrera = self._don_carrera_var.get().strip()
        gen     = self._don_gen_var.get().strip()
        grado_grupo = self._don_grado_grupo_var.get().strip()
                                   
        for d in self._don_donantes_list:
            if d['nombre'] == nombre and d.get('carrera', '') == carrera and d.get('gen', '') == gen:
                messagebox.showinfo("Ya agregado", "Ese donante ya está en la lista.")
                return
        self._don_donantes_list.append({'nombre': nombre, 'carrera': carrera, 'gen': gen,
                                         'grado_grupo': grado_grupo})
        self._don_refresh_donantes_tree()
                                                               
        self._don_nombre_var.set('')
        self._don_carrera_var.set('')
        self._don_gen_var.set('')
        self._don_grado_grupo_var.set('')

    def _don_quitar_donante(self):
        sel = self._don_donantes_tree.selection()
        if not sel:
            messagebox.showwarning("Sin selección",
                "Selecciona en la tabla el donante que quieres quitar de la lista.")
            return
        idx = self._don_donantes_tree.index(sel[0])
        if 0 <= idx < len(self._don_donantes_list):
            del self._don_donantes_list[idx]
        self._don_refresh_donantes_tree()

    def _don_vaciar_donantes(self):
        if not self._don_donantes_list:
            return
        if messagebox.askyesno("Vaciar lista",
                                "¿Quitar a todos los donantes agregados a la lista?"):
            self._don_donantes_list.clear()
            self._don_refresh_donantes_tree()

    def _don_open_student_picker(self):
        """Abre ventana emergente con tabla de alumnos para seleccionar donante."""
        win = tk.Toplevel(self.root)
        win.title("Seleccionar Alumno Donante")
        win.geometry("780x480")
        win.resizable(True, True)
        win.grab_set()         

                    
        hdr = tk.Frame(win, bg='#1746A2', height=42)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="👤 Seleccionar Alumno — haz doble clic o presiona Seleccionar",
                 font=('Arial', 11, 'bold'), bg='#1746A2', fg='white').pack(expand=True)

                           
        search_frame = tk.Frame(win, bg='#f5f5f5', pady=6)
        search_frame.pack(fill='x', padx=10)
        tk.Label(search_frame, text="🔍 Buscar:", font=('Arial', 10, 'bold'),
                 bg='#f5f5f5').pack(side='left', padx=(0, 6))
        search_var = tk.StringVar()
        search_entry = tk.Entry(search_frame, textvariable=search_var,
                                font=('Arial', 10), relief='solid', bd=1, width=40)
        search_entry.pack(side='left', ipady=3)
        search_entry.focus_set()

                          
        cols = ('N° Control', 'Nombre', 'Carrera', 'Grado/Grupo')
        tree = ttk.Treeview(win, columns=cols, show='headings', height=16)
        tree.heading('N° Control', text='N° Control')
        tree.heading('Nombre',     text='Nombre')
        tree.heading('Carrera',    text='Carrera')
        tree.heading('Grado/Grupo', text='Grado/Grupo')
        tree.column('N° Control', width=110, anchor='center')
        tree.column('Nombre',     width=260)
        tree.column('Carrera',    width=200)
        tree.column('Grado/Grupo', width=110, anchor='center')

        vsb = tk.Scrollbar(win, orient='vertical', command=tree.yview, width=14, bd=0, highlightthickness=0, bg='#9DB9F5', troughcolor='#EAF0FF', activebackground='#1746A2')
        tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side='right', fill='y', padx=(0, 4))
        tree.pack(fill='both', expand=True, padx=10, pady=4)

                      
        all_students = self.db.get_all_students()
                                                                                                           

        def _fill_tree(keyword=''):
            for row in tree.get_children():
                tree.delete(row)
            kw = keyword.lower().strip()
            for s in all_students:
                control = s[0] or ''
                name    = s[1] or ''
                career  = s[2] or ''
                grado   = s[5] or ''
                gletter = s[6] or ''
                grupo   = s[3] or ''
                grado_grupo = self.db.combine_grado_grupo(grado, gletter) or grupo or ''
                if kw and not any(kw in str(v).lower() for v in [control, name, career, grado_grupo]):
                    continue
                tree.insert('', 'end', values=(control, name, career, grado_grupo))

        _fill_tree()

        def _on_search(*_):
            _fill_tree(search_var.get())

        search_var.trace_add('write', _on_search)

                             
        def _confirm():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Sin selección", "Selecciona un alumno de la tabla.", parent=win)
                return
            vals = tree.item(sel[0], 'values')
                                                           
            nombre  = vals[1]
            carrera = vals[2]
            grado_grupo = vals[3] if len(vals) > 3 else ''
                                                              
            gen = ''
            for n, c, g in self._don_students_data:
                if n == nombre and c == carrera:
                    gen = g
                    break
            self._don_nombre_var.set(nombre)
            self._don_carrera_var.set(carrera)
            self._don_grado_grupo_var.set(grado_grupo)
            win.destroy()

        tree.bind('<Double-1>', lambda e: _confirm())

                            
        btn_f = tk.Frame(win, bg='#f0f0f0', pady=6)
        btn_f.pack(fill='x')
        tk.Button(btn_f, text="✅ Seleccionar", bg='#1746A2', fg='white',
                  font=('Arial', 10, 'bold'), bd=0, padx=16, pady=5,
                  activebackground='#2563C2', cursor='hand2',
                  command=_confirm).pack(side='left', padx=12)
        tk.Button(btn_f, text="✖ Cancelar", bg='#7f8c8d', fg='white',
                  font=('Arial', 10), bd=0, padx=14, pady=5,
                  activebackground='#95a5a6', cursor='hand2',
                  command=win.destroy).pack(side='left')

                                                                             
    def _toggle_don_selection(self, event):
        item = self._don_tree.identify_row(event.y)
        if not item:
            return
        vals = list(self._don_tree.item(item, 'values'))
        book_id = self._don_tree.item(item, 'tags')[0] if self._don_tree.item(item, 'tags') else None
        if book_id and book_id.startswith('id_'):
            bid = int(book_id.replace('id_', ''))
            tags_actuales = self._don_tree.item(item, 'tags')
            category_tag = next((t for t in tags_actuales
                                  if t != 'selected' and not t.startswith('id_')), 'otro')
            if bid in self._don_selected_ids:
                self._don_selected_ids.discard(bid)
                self._don_ejemplar_overrides.pop(bid, None)
                vals[0] = '☐'
            else:
                self._don_selected_ids.add(bid)
                vals[0] = '☑'
            new_tags = (book_id, category_tag) + (('selected',) if bid in self._don_selected_ids else ())
            self._don_tree.item(item, values=vals, tags=new_tags)
            if bid not in self._don_selected_ids:
                self._don_apply_override_to_row(item, bid)

    def _don_select_all(self):
        for item in self._don_tree.get_children():
            tags = self._don_tree.item(item, 'tags')
            id_tag = next((t for t in tags if t.startswith('id_')), None)
            if id_tag:
                bid = int(id_tag.replace('id_', ''))
                self._don_selected_ids.add(bid)
                vals = list(self._don_tree.item(item, 'values'))
                vals[0] = '☑'
                category_tag = next((t for t in tags if t != 'selected' and not t.startswith('id_')), 'otro')
                self._don_tree.item(item, values=vals, tags=(id_tag, category_tag, 'selected'))

    def _don_deselect_all(self):
        self._don_selected_ids.clear()
        self._don_ejemplar_overrides.clear()
        for item in self._don_tree.get_children():
            tags = self._don_tree.item(item, 'tags')
            id_tag = next((t for t in tags if t.startswith('id_')), None)
            if id_tag:
                bid = int(id_tag.replace('id_', ''))
                vals = list(self._don_tree.item(item, 'values'))
                vals[0] = '☐'
                category_tag = next((t for t in tags if t != 'selected' and not t.startswith('id_')), 'otro')
                self._don_tree.item(item, values=vals, tags=(id_tag, category_tag))
                self._don_apply_override_to_row(item, bid)

    def _don_open_ejemplar_dialog_from_event(self, event):
        """Doble clic sobre una fila: abre el diálogo de ejemplares/
        adquisiciones específicos para ese libro (autoselecciona la fila
        si aún no estaba marcada)."""
        item = self._don_tree.identify_row(event.y)
        if not item:
            return
        tags = self._don_tree.item(item, 'tags')
        id_tag = next((t for t in tags if t.startswith('id_')), None)
        if not id_tag:
            return
        bid = int(id_tag.replace('id_', ''))
                                                                            
                                                                       
        if bid not in self._don_selected_ids:
            self._don_selected_ids.add(bid)
            vals = list(self._don_tree.item(item, 'values'))
            vals[0] = '☑'
            category_tag = next((t for t in tags if t != 'selected' and not t.startswith('id_')), 'otro')
            self._don_tree.item(item, values=vals, tags=(id_tag, category_tag, 'selected'))
        self._don_choose_ejemplar(item=item)

    def _don_choose_ejemplar(self, item=None):
        """Permite elegir, para el libro seleccionado/enfocado en la tabla,
        qué números de ejemplar/adquisición específicos (uno o varios, vía
        checkboxes) se incluirán en el recibo de Donación/Subsidio. La
        cantidad de ejemplares se autodetecta según cuántos se marquen."""
        if item is None:
            item = self._don_tree.focus()
            if not item:
                sel = self._don_tree.selection()
                item = sel[0] if sel else None
        if not item:
            messagebox.showwarning("Sin selección",
                "Haz doble clic (o clic y luego este botón) sobre la fila "
                "del libro al que quieres elegir ejemplares/adquisiciones "
                "específicos.")
            return

        tags = self._don_tree.item(item, 'tags')
        id_tag = next((t for t in tags if t.startswith('id_')), None)
        if not id_tag:
            return
        bid = int(id_tag.replace('id_', ''))

        if bid not in self._don_selected_ids:
            messagebox.showinfo("Selecciona primero el libro",
                "Marca (☑) el libro en la lista antes de elegir ejemplares "
                "específicos para el recibo.")
            return

        vals = list(self._don_tree.item(item, 'values'))
        titulo = str(vals[2]) if len(vals) > 2 else ''
                                                                        
                                                                        
        b = next((bb for bb in (self._don_books_cache or []) if bb[0] == bid), None)
        adq_completa = (b[3] if b and len(b) > 3 else '') or (str(vals[7]) if len(vals) > 7 else '')
        numeros = parse_adquisiciones(adq_completa)
        total_ejemplares = b[2] if b and len(b) > 2 else (vals[8] if len(vals) > 8 else 1)

        if len(numeros) <= 1:
            messagebox.showinfo("Sin variantes",
                "Este libro tiene un solo número de adquisición/ejemplar; "
                "se incluirá completo en el recibo.")
            return

        win = tk.Toplevel(self.root)
        win.title("Elegir ejemplares / adquisiciones")
        win.geometry("440x560")
        win.minsize(400, 420)
        win.resizable(True, True)
        win.grab_set()
        win.configure(bg='#F3F6FC')

        hdr = tk.Frame(win, bg='#1746A2', height=42)
        hdr.pack(fill='x')
        hdr.pack_propagate(False)
        tk.Label(hdr, text="📦 Elegir ejemplares / adquisiciones",
                 font=('Arial', 11, 'bold'), bg='#1746A2', fg='white').pack(expand=True)

        tk.Label(win, text=titulo,
                 font=('Arial', 9, 'bold'), bg='#F3F6FC', fg='#15264B',
                 wraplength=400, justify='left').pack(anchor='w', padx=14, pady=(10, 2))

        tk.Label(win, text="Marca los números de adquisición que se "
                            "incluirán en este recibo. La cantidad de "
                            "ejemplares se ajusta automáticamente.",
                 font=('Arial', 9), bg='#F3F6FC', fg='#15264B',
                 wraplength=400, justify='left').pack(anchor='w', padx=14, pady=(0, 6))

                                                                    
        override_actual = self._don_ejemplar_overrides.get(bid)
        # Por defecto NO se marca ningún ejemplar: así el usuario elige
        # explícitamente cuál(es) quiere incluir, en vez de tener que
        # desmarcar los que no quiere (lo que causaba que, al dejar
        # "sin querer" los 3 marcados, se jalara el libro completo).
        seleccion_previa = set(override_actual['numeros']) if override_actual else set()

        contador_var = tk.StringVar()

        def _actualizar_contador():
            n = sum(1 for v in check_vars.values() if v.get())
            contador_var.set(f"Ejemplares seleccionados: {n} de {len(numeros)}")

        list_frame = tk.Frame(win, bg='#F3F6FC')
        list_frame.pack(fill='both', expand=True, padx=14, pady=(0, 4))

        canvas = tk.Canvas(list_frame, bg='#F3F6FC', highlightthickness=0)
        scrollbar = tk.Scrollbar(list_frame, orient='vertical', command=canvas.yview)
        inner = tk.Frame(canvas, bg='#F3F6FC')
        inner.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.create_window((0, 0), window=inner, anchor='nw')
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')

        check_vars = {}
        for numero in numeros:
            var = tk.BooleanVar(value=(numero in seleccion_previa))
            check_vars[numero] = var
            cb = tk.Checkbutton(inner, text=numero, variable=var,
                                 font=('Arial', 10), bg='#F3F6FC', fg='#15264B',
                                 selectcolor='#EAF0FF', anchor='w',
                                 command=_actualizar_contador)
            cb.pack(fill='x', padx=4, pady=1, anchor='w')

        _actualizar_contador()
        tk.Label(win, textvariable=contador_var, font=('Arial', 9, 'bold'),
                 bg='#F3F6FC', fg='#1746A2').pack(anchor='w', padx=14, pady=(2, 4))

        sel_btns = tk.Frame(win, bg='#F3F6FC')
        sel_btns.pack(anchor='w', padx=14, pady=(0, 4))

        def _marcar_todos(valor):
            for var in check_vars.values():
                var.set(valor)
            _actualizar_contador()

        tk.Button(sel_btns, text="Marcar todos", bg='#2980b9', fg='white',
                  font=('Arial', 8, 'bold'), bd=0, padx=8, pady=2, cursor='hand2',
                  command=lambda: _marcar_todos(True)).pack(side='left', padx=(0, 6))
        tk.Button(sel_btns, text="Desmarcar todos", bg='#7f8c8d', fg='white',
                  font=('Arial', 8, 'bold'), bd=0, padx=8, pady=2, cursor='hand2',
                  command=lambda: _marcar_todos(False)).pack(side='left')

        def _confirmar():
            elegidos = [n for n in numeros if check_vars[n].get()]
            if not elegidos:
                messagebox.showwarning(
                    "Sin ejemplares marcados",
                    "Marca al menos un número de adquisición/ejemplar, o "
                    "usa 'Marcar todos' si quieres incluir el libro "
                    "completo en el recibo.", parent=win)
                return
            if len(elegidos) == len(numeros):
                                                                          
                self._don_ejemplar_overrides.pop(bid, None)
            else:
                self._don_ejemplar_overrides[bid] = {
                    'numeros': elegidos,
                    'adquisicion': format_adquisiciones(elegidos),
                    'ejemplares': str(len(elegidos)),
                }
            self._don_apply_override_to_row(item, bid)
            win.destroy()

        btn_f = tk.Frame(win, bg='#F3F6FC')
        btn_f.pack(pady=(4, 10))
        tk.Button(btn_f, text="✅ Aplicar", bg='#1746A2', fg='white',
                  font=('Arial', 10, 'bold'), bd=0, padx=16, pady=5,
                  activebackground='#2563C2', cursor='hand2',
                  command=_confirmar).pack(side='left', padx=8)
        tk.Button(btn_f, text="✖ Cancelar", bg='#7f8c8d', fg='white',
                  font=('Arial', 10, 'bold'), bd=0, padx=16, pady=5,
                  activebackground='#95a5a6', cursor='hand2',
                  command=win.destroy).pack(side='left', padx=8)

    def _don_apply_override_to_row(self, item, bid):
        """Refleja en la tabla de donaciones los ejemplares/adquisiciones
        elegidos específicamente para un libro, sin perder su estado de
        selección."""
        vals = list(self._don_tree.item(item, 'values'))
        override = self._don_ejemplar_overrides.get(bid)
        if override:
            vals[7] = override['adquisicion'] + '  (elegido)'
            vals[8] = override['ejemplares']
        else:
                                                                     
            b = next((b for b in (self._don_books_cache or []) if b[0] == bid), None)
            if b:
                vals[7] = b[3] or ''
                vals[8] = b[2] or 1
        self._don_tree.item(item, values=vals)

    def _refresh_donations(self, force_reload=False):
        tipo  = self._don_tipo_var.get()
        kw    = self._don_search_var.get().lower().strip()
                                                                         
        if force_reload or self._don_books_cache is None:
            self._don_books_cache = self.db.get_all_books()
        books = self._don_books_cache

        children = self._don_tree.get_children()
        if children:
            self._don_tree.delete(*children)

        for b in books:
                                                                                    
                                                                                    
                                                     
            adq = (b[3] or '').strip()
            adq_lower = adq.lower()
      
            if tipo == "Donación"        and 'donacion' not in adq_lower and 'donación' not in adq_lower:
                continue
            if tipo == "Subsidio Federal" and 'subsidio' not in adq_lower and 'federal' not in adq_lower:
                continue
                
            if kw and not any(kw in str(v).lower() for v in [b[7], b[8], b[9], adq]):
                continue

            sel  = '☑' if b[0] in self._don_selected_ids else '☐'
                                 
            if 'donacion' in adq_lower or 'donación' in adq_lower:
                ctag = 'donacion'
            elif 'subsidio' in adq_lower or 'federal' in adq_lower:
                ctag = 'subsidio'
            else:
                ctag = 'otro'
            ftag = ctag
            selected_tags = (f'id_{b[0]}', ctag) + (('selected',) if b[0] in self._don_selected_ids else ())

            editorial = b[11] if len(b) > 11 else ''
            tamano    = b[12] if len(b) > 12 else ''
            paginas   = b[13] if len(b) > 13 else ''

            self._don_tree.insert('', 'end',
                values=(sel, b[1] or '', b[7] or '', b[8] or '', editorial or '',
                        b[9] or '', b[10] or '', adq, b[2] or 1, tamano or '', paginas or ''),
                tags=selected_tags)

                                                                             
    def _generate_donation_pdf(self):
        """Genera un PDF con el recibo oficial de donación/subsidio."""
                                        
        selected_books = []
        for item in self._don_tree.get_children():
            tags = self._don_tree.item(item, 'tags')
            id_tag = next((t for t in tags if t.startswith('id_')), None)
            if id_tag:
                bid = int(id_tag.replace('id_', ''))
                if bid in self._don_selected_ids:
                    vals = list(self._don_tree.item(item, 'values'))
                                                                                       
                                                                                        
                    override = self._don_ejemplar_overrides.get(bid)
                    if override:
                        vals[7] = override['adquisicion']
                        vals[8] = override['ejemplares']
                    elif len(vals) > 7 and isinstance(vals[7], str) and vals[7].endswith('  (elegido)'):
                        vals[7] = vals[7].replace('  (elegido)', '')
                    selected_books.append(vals)

        if not selected_books:
            messagebox.showwarning("Sin selección",
                "Seleccione al menos un libro para incluir en el recibo.")
            return

        if not self._don_tipo_rec_var.get().strip():
            messagebox.showwarning("Tipo requerido",
                "Seleccione el tipo de recibo: Donación (Alumno), Donación "
                "(Empresa/Persona) o Subsidio Federal.")
            return

                                                                        
                                                                           
                                                                        
                                                                         
        donantes = list(self._don_donantes_list)
        nombre_actual  = self._don_nombre_var.get().strip()
        carrera_actual = self._don_carrera_var.get().strip()
        gen_actual     = self._don_gen_var.get().strip()
        grado_grupo_actual = self._don_grado_grupo_var.get().strip()
        if nombre_actual and not any(
                d['nombre'] == nombre_actual and d.get('carrera', '') == carrera_actual
                and d.get('gen', '') == gen_actual for d in donantes):
            donantes.append({'nombre': nombre_actual, 'carrera': carrera_actual, 'gen': gen_actual,
                              'grado_grupo': grado_grupo_actual})

        if not donantes:
            messagebox.showwarning("Donante requerido",
                "Escriba/busque un nombre de donante, o agregue uno o varios "
                "a la lista de donantes.")
            return

        filepath = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf")],
            initialfile=f"recibo_donacion_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.pdf",
            title="Guardar recibo de donación/subsidio"
        )
        if not filepath:
            return

        try:
            self._build_donation_pdf(filepath, selected_books, donantes)
            mirror_path = None
            try:
                mirror_dir = os.path.join(BACKUPS_PATH, "donaciones_pdf")
                os.makedirs(mirror_dir, exist_ok=True)
                mirror_path = os.path.join(mirror_dir, os.path.basename(filepath))
                shutil.copy2(filepath, mirror_path)
            except Exception:
                pass

            try:
                donantes_texto = "; ".join(d['nombre'] for d in donantes)
                carreras_texto = "; ".join(sorted({d.get('carrera', '') for d in donantes if d.get('carrera')}))
                gens_texto = "; ".join(sorted({d.get('gen', '') for d in donantes if d.get('gen')}))
                grados_texto = "; ".join(sorted({d.get('grado_grupo', '') for d in donantes if d.get('grado_grupo')}))
                self.db.add_donation_receipt(
                    filename=os.path.basename(filepath),
                    filepath=mirror_path or filepath,
                    tipo=self._don_tipo_rec_var.get().strip(),
                    donantes_texto=donantes_texto,
                    grado_grupo=grados_texto,
                    carrera=carreras_texto,
                    generacion=gens_texto,
                    num_libros=len(selected_books),
                    registrado_por=self.current_user
                )
            except Exception:
                pass

            messagebox.showinfo("Éxito", f"PDF generado correctamente:\n{filepath}")
            audit("RECIBO_DONACION_GENERADO", self.current_user,
                  f"Se generó recibo de donación/subsidio con {len(selected_books)} libro(s) "
                  f"y {len(donantes)} donante(s). Ruta: {filepath}")
                                   
            if platform.system() == 'Windows':
                os.startfile(filepath)
            elif platform.system() == 'Darwin':
                subprocess.call(['open', filepath])
            else:
                subprocess.call(['xdg-open', filepath])
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo generar el PDF:\n{e}")

    def _build_donation_pdf(self, filepath, selected_books, donantes):
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.lib.units import cm
        from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                        Table, TableStyle, Image as RLImage, HRFlowable)
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

        cfg        = self.app_cfg
        instit_full = cfg.get('institution_full', '')

                                                                               
                                                                             
                                                                      
                                   
        instit      = self._don_instit_var.get().strip() or instit_full
        ciudad      = self._don_ciudad_var.get().strip()
        fecha       = self._don_fecha_var.get().strip()
        jefe_bib    = self._don_jefe_bib_var.get().strip()
        jefe_ser    = self._don_jefe_ser_var.get().strip()
        tipo_rec    = self._don_tipo_rec_var.get().strip()
        secretaria  = self._don_secretaria_var.get().strip()
        area_oficina = self._don_area_var.get().strip()

        es_alumno = (tipo_rec == "Donación (Alumno)")
        es_grupal = len(donantes) > 1
        titulo_tipo = "SUBSIDIO FEDERAL" if tipo_rec == "Subsidio Federal" else "DONACIÓN"
        if tipo_rec == "Donación (Alumno)":
            etiqueta_nombre = "ALUMNOS DONANTES" if es_grupal else "NOMBRE DEL ALUMNO(A)"
        elif tipo_rec == "Donación (Empresa/Persona)":
            etiqueta_nombre = "EMPRESAS/PERSONAS DONANTES" if es_grupal else "NOMBRE DE LA EMPRESA/PERSONA"
        elif tipo_rec == "Subsidio Federal":
            etiqueta_nombre = "SUBSIDIOS" if es_grupal else "NOMBRE DEL SUBSIDIO"
        else:
            etiqueta_nombre = "DONANTES" if es_grupal else "NOMBRE"

                                                                        
                                                                     
        folio  = datetime.now().strftime('%Y%m%d-%H%M%S')
        gen_ts = datetime.now().strftime('%d/%m/%Y %H:%M')

                                                                               
        COLOR_BORDO      = colors.HexColor('#1746A2')
        COLOR_BORDO_DARK = colors.HexColor('#102B63')
        COLOR_TINT       = colors.HexColor('#EAF0FF')
        COLOR_TINT_SOFT  = colors.HexColor('#fbf2f3')
        COLOR_TEXT       = colors.HexColor('#1a1a1a')
        COLOR_GRAY       = colors.HexColor('#9a9a9a')
        COLOR_ACCENT     = colors.HexColor('#F0B84A')

                                                                            
                                                                             
        n_libros = max(1, len(selected_books))
        if n_libros <= 2:
            fs_field, ld_field, sp_book, sp_gap, card_pad = 9.6, 12.5, 0.26*cm, 0.08*cm, 9
        elif n_libros <= 4:
            fs_field, ld_field, sp_book, sp_gap, card_pad = 9.2, 11.5, 0.18*cm, 0.06*cm, 7
        elif n_libros <= 6:
            fs_field, ld_field, sp_book, sp_gap, card_pad = 8.6, 10.5, 0.12*cm, 0.05*cm, 6
        else:
            fs_field, ld_field, sp_book, sp_gap, card_pad = 8.0, 9.5, 0.08*cm, 0.03*cm, 5

        doc = SimpleDocTemplate(filepath, pagesize=letter,
                                topMargin=1.0*cm, bottomMargin=1.3*cm,
                                leftMargin=1.8*cm, rightMargin=1.8*cm)

        styles = getSampleStyleSheet()
        style_inst   = ParagraphStyle('inst', parent=styles['Normal'], fontName='Helvetica-Bold',
                                      fontSize=12.5, textColor=colors.white, leading=15,
                                      alignment=TA_CENTER)
        style_folio  = ParagraphStyle('folio', parent=styles['Normal'], fontName='Helvetica',
                                      fontSize=7.5, textColor=colors.white, alignment=TA_RIGHT, leading=10)
        style_pill   = ParagraphStyle('pill', parent=styles['Normal'], fontName='Helvetica-Bold',
                                      fontSize=10.3, textColor=COLOR_BORDO, alignment=TA_CENTER, leading=13)
        style_nombre = ParagraphStyle('nombre', parent=styles['Normal'], fontName='Helvetica',
                                      fontSize=10.3, textColor=COLOR_TEXT, leading=14.5)
        style_section = ParagraphStyle('section', parent=styles['Normal'], fontName='Helvetica-Bold',
                                      fontSize=fs_field + 0.6, textColor=COLOR_BORDO, leading=ld_field + 2)
        style_field  = ParagraphStyle('field', parent=styles['Normal'], fontName='Helvetica',
                                      fontSize=fs_field, textColor=COLOR_TEXT, leading=ld_field)
        style_badge  = ParagraphStyle('badge', parent=styles['Normal'], fontName='Helvetica-Bold',
                                      fontSize=9, textColor=colors.white, alignment=TA_CENTER, leading=11)
        style_fecha  = ParagraphStyle('fecha', parent=styles['Normal'], fontName='Helvetica',
                                      fontSize=9.5, textColor=COLOR_TEXT, leading=12)
        style_dep    = ParagraphStyle('dep', parent=styles['Normal'], fontName='Helvetica',
                                      fontSize=7.6, textColor=COLOR_BORDO_DARK, alignment=TA_CENTER, leading=9.6)
        style_vobo   = ParagraphStyle('vobo', parent=styles['Normal'], fontName='Helvetica-BoldOblique',
                                      fontSize=10, textColor=COLOR_BORDO, alignment=TA_CENTER)
        style_sign_name = ParagraphStyle('signname', parent=styles['Normal'], fontName='Helvetica-Bold',
                                      fontSize=9, textColor=COLOR_TEXT, alignment=TA_CENTER, leading=11)
        style_sign_role = ParagraphStyle('signrole', parent=styles['Normal'], fontName='Helvetica',
                                      fontSize=7.4, textColor=colors.HexColor('#444444'),
                                      alignment=TA_CENTER, leading=9.2)

        story = []

                                                                              
        header_txt = f"<b>{instit.upper()}</b>"
        if ciudad:
            header_txt += f"<br/><font size=9>{ciudad}</font>"
        folio_txt = f"FOLIO<br/><font size=9.5><b>{folio}</b></font>"
        t_header = Table(
            [[Paragraph(header_txt, style_inst), Paragraph(folio_txt, style_folio)]],
            colWidths=[doc.width * 0.68, doc.width * 0.32]
        )
        t_header.setStyle(TableStyle([
            ('BACKGROUND',    (0, 0), (-1, -1), COLOR_BORDO),
            ('ROUNDEDCORNERS', [12, 12, 12, 12]),
            ('VALIGN',        (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING',    (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('LEFTPADDING',   (0, 0), (-1, -1), 14),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 14),
        ]))
        story.append(t_header)
        story.append(Spacer(1, 0.28*cm))

                                                                              
        t_pill = Table(
            [[Paragraph(f"RECIBO POR {titulo_tipo} DE ACERVO BIBLIOGRÁFICO", style_pill)]],
            colWidths=[doc.width]
        )
        t_pill.setStyle(TableStyle([
            ('BACKGROUND',    (0, 0), (-1, -1), COLOR_TINT),
            ('BOX',           (0, 0), (-1, -1), 0.75, COLOR_BORDO),
            ('ROUNDEDCORNERS', [10, 10, 10, 10]),
            ('VALIGN',        (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING',    (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(t_pill)
        story.append(Spacer(1, 0.32*cm))

                                                                              
        if not es_grupal:
            d = donantes[0]
            nombre  = d.get('nombre', '')
            carrera = d.get('carrera', '')
            gen     = d.get('gen', '')
            if es_alumno:
                nombre_txt = (
                    f"<b>{etiqueta_nombre}:</b> <font size=11.5><b>{nombre}</b></font><br/>"
                    f"<b>CARRERA:</b> {carrera} &nbsp;&nbsp;&nbsp;&nbsp; <b>GENERACIÓN:</b> {gen}"
                )
            else:
                nombre_txt = f"<b>{etiqueta_nombre}:</b> <font size=11.5><b>{nombre}</b></font>"
        else:
                                                                         
                                                                           
                                                       
            renglones = [f"<b>{etiqueta_nombre}:</b>"]
            for i, d in enumerate(donantes, start=1):
                nombre_d  = d.get('nombre', '')
                carrera_d = d.get('carrera', '')
                gen_d     = d.get('gen', '')
                if es_alumno and (carrera_d or gen_d):
                    renglones.append(
                        f"{i}. <b>{nombre_d}</b> — {carrera_d} — GEN. {gen_d}"
                    )
                else:
                    renglones.append(f"{i}. <b>{nombre_d}</b>")
            nombre_txt = "<br/>".join(renglones)
        t_nombre = Table([[Paragraph(nombre_txt, style_nombre)]], colWidths=[doc.width])
        t_nombre.setStyle(TableStyle([
            ('BACKGROUND',    (0, 0), (-1, -1), COLOR_TINT_SOFT),
            ('BOX',           (0, 0), (-1, -1), 0.6, COLOR_ACCENT),
            ('ROUNDEDCORNERS', [8, 8, 8, 8]),
            ('LEFTPADDING',   (0, 0), (-1, -1), 12),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 12),
            ('TOPPADDING',    (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ]))
        story.append(t_nombre)
        story.append(Spacer(1, 0.32*cm))
                                                                                 
        badge_w = 2.7*cm
        text_w  = doc.width - 2*card_pad - badge_w - 6

        for i, vals in enumerate(selected_books, start=1):
            titulo     = str(vals[2]) if vals[2] else ''
            autor      = str(vals[3]) if vals[3] else ''
            editorial  = str(vals[4]) if len(vals) > 4 and vals[4] else ''
            isbn       = str(vals[5]) if len(vals) > 5 and vals[5] else ''
            adq        = str(vals[7]) if len(vals) > 7 and vals[7] else ''
            ejemplares = str(vals[8]) if len(vals) > 8 and vals[8] else '1'
            tamano     = str(vals[9]) if len(vals) > 9 and vals[9] else ''
            paginas    = str(vals[10]) if len(vals) > 10 and vals[10] else ''
            paginas_txt = f"{paginas} P." if paginas else ''

            if len(selected_books) > 1:
                header_book = f"DESCRIPCIÓN DEL LIBRO ({i} de {len(selected_books)}):"
            else:
                header_book = "DESCRIPCIÓN DEL LIBRO:"

            izq_lineas = [f"<b>TÍTULO:</b> {titulo}", f"<b>AUTOR:</b> {autor}"]
            if editorial:
                izq_lineas.append(f"<b>EDITORIAL:</b> {editorial}")
            if tamano:
                izq_lineas.append(f"<b>TAMAÑO:</b> {tamano}")
            if paginas_txt:
                izq_lineas.append(f"<b>PAGINAS:</b> {paginas_txt}")
            izquierda = "<br/>".join(izq_lineas)

            t_badge = Table(
                [[Paragraph(f"<font size=6.5>CANTIDAD</font><br/><font size=15><b>{ejemplares}</b></font>",
                            style_badge)]],
                colWidths=[badge_w]
            )
            t_badge.setStyle(TableStyle([
                ('BACKGROUND',    (0, 0), (-1, -1), COLOR_BORDO),
                ('ROUNDEDCORNERS', [9, 9, 9, 9]),
                ('VALIGN',        (0, 0), (-1, -1), 'MIDDLE'),
                ('TOPPADDING',    (0, 0), (-1, -1), 6),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ]))

            t_ficha = Table(
                [[Paragraph(izquierda, style_field), t_badge]],
                colWidths=[text_w, badge_w]
            )
            t_ficha.setStyle(TableStyle([
                ('VALIGN',        (0, 0), (0, 0), 'TOP'),
                ('VALIGN',        (1, 0), (1, 0), 'MIDDLE'),
                ('LEFTPADDING',   (0, 0), (-1, -1), 0),
                ('RIGHTPADDING',  (0, 0), (-1, -1), 0),
                ('TOPPADDING',    (0, 0), (-1, -1), 0),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
            ]))

            cola = f"<b>ISBN:</b> {isbn}"
            if adq:
                cola += f"&nbsp;&nbsp;&nbsp;&nbsp;<b>ADQUISICIÓN:</b> {adq}"

            card_content = [
                Paragraph(header_book, style_section),
                Spacer(1, sp_gap),
                t_ficha,
                Spacer(1, sp_gap),
                Paragraph(cola, style_field),
            ]
            t_card = Table([[card_content]], colWidths=[doc.width])
            t_card.setStyle(TableStyle([
                ('BACKGROUND',    (0, 0), (-1, -1), COLOR_TINT_SOFT if i % 2 == 0 else colors.white),
                ('BOX',           (0, 0), (-1, -1), 0.6, COLOR_BORDO),
                ('ROUNDEDCORNERS', [8, 8, 8, 8]),
                ('LEFTPADDING',   (0, 0), (-1, -1), card_pad),
                ('RIGHTPADDING',  (0, 0), (-1, -1), card_pad),
                ('TOPPADDING',    (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ]))
            story.append(t_card)
            story.append(Spacer(1, sp_book))

                                                                            
        story.append(Paragraph(f'<font color="#1746A2"><b>Fecha:</b></font> {fecha}', style_fecha))
        story.append(Spacer(1, 3.5*cm))

                                                                             
        vobo_cell = [
            Paragraph("<b>Vo.Bo</b>", style_vobo),
            Spacer(1, 0.85*cm),
            Paragraph("_" * 26, style_sign_name),
            Paragraph(jefe_ser.upper(), style_sign_name),
            Paragraph("JEFE DEL DEPARTAMENTO<br/>DE SERVICIOS ESCOLARES<br/>TURNO VESPERTINO",
                        style_sign_role),
        ]
        recibio_cell = [
            Paragraph("<b>Recibió</b>", style_vobo),
            Spacer(1, 0.85*cm),
            Paragraph("_" * 26, style_sign_name),
            Paragraph(jefe_bib.upper(), style_sign_name),
            Paragraph("JEFE DE LA OFICINA<br/>DE BIBLIOTECA ESCOLAR", style_sign_role),
        ]
        firma_data = [
            [vobo_cell, recibio_cell],
        ]
        t_firmas = Table(firma_data, colWidths=[doc.width/2, doc.width/2])
        t_firmas.setStyle(TableStyle([
            ('VALIGN',        (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING',    (0, 0), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('LEFTPADDING',   (0, 0), (-1, -1), 4),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 4),
        ]))
        story.append(t_firmas)

                                                                             
        def _page_deco(canvas_obj, _doc):
            canvas_obj.saveState()
            canvas_obj.setFillColor(COLOR_BORDO)
            canvas_obj.rect(0, 0, 0.28*cm, letter[1], fill=1, stroke=0)
            canvas_obj.setFont('Helvetica', 6.8)
            canvas_obj.setFillColor(COLOR_GRAY)
            canvas_obj.drawCentredString(
                letter[0] / 2.0, 0.55*cm,
                f"Libradat  ·  Folio {folio}  ·  Generado el {gen_ts}"
            )
            canvas_obj.restoreState()

        doc.build(story, onFirstPage=_page_deco, onLaterPages=_page_deco)
                                                                  
def _log_uncaught_exception(exc_type, exc_value, exc_tb):
    import traceback
    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    try:
        with open(ERROR_LOG_PATH, 'a', encoding='utf-8') as _f:
            _f.write(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]\n{text}\n")
    except Exception:
        pass
    return text

def install_global_error_handler(root):
    def _tk_callback_exception(exc_type, exc_value, exc_tb):
        text = _log_uncaught_exception(exc_type, exc_value, exc_tb)
        print(text)
                                                                
        try:
            is_stale_widget_error = (
                exc_type is tk.TclError
                and "invalid command name" in str(exc_value)
            )
        except Exception:
            is_stale_widget_error = False
        if is_stale_widget_error:
            return

        try:
            messagebox.showerror(
                "Ocurrió un error",
                "La acción no se pudo completar por un error inesperado.\n\n"
                f"{exc_value}\n\n"
                f"Se guardó el detalle técnico en:\n{ERROR_LOG_PATH}\n\n"
                "Comparte ese archivo para poder corregirlo.",
                parent=root
            )
        except Exception:
            pass
    root.report_callback_exception = _tk_callback_exception

class DangerResetDialog:
    """Panel guiado para borrar conjuntos de datos con confirmación explícita."""

    CONFIRM_PHRASE = "BORRAR DATOS"

    def __init__(self, parent, app):
        self.app = app
        self.confirm_phrase = 'DELETE DATA' if get_language() == 'en' else self.CONFIRM_PHRASE
        self.win = tk.Toplevel(parent)
        self.win.title("LIBRADAT · Borrar datos")
        self.win.configure(bg='#F3F6FC')
        self.win.transient(parent)
        self.win.grab_set()

        try:
            self.win.attributes('-topmost', True)
        except Exception:
            pass

        self.win.update_idletasks()
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        w = int(sw * 0.9)
        h = int(sh * 0.88)
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.win.geometry(f"{w}x{h}+{x}+{y}")
        self.win.minsize(700, 500)

        outer = tk.Frame(self.win, bg='#F3F6FC', highlightbackground='#DCE5F4', highlightthickness=1)
        outer.pack(fill='both', expand=True, padx=14, pady=14)

        header = tk.Frame(outer, bg='#102B63')
        header.pack(fill='x')
        tk.Label(
            header, text="⚠  BORRAR DATOS",
            bg='#102B63', fg='white', font=('Segoe UI', 24, 'bold')
        ).pack(anchor='w', padx=24, pady=(16, 2))
        tk.Label(
            header, text="Elige qué conjuntos de datos deseas borrar",
            bg='#102B63', fg='#DBE7FF', font=('Segoe UI', 10)
        ).pack(anchor='w', padx=26, pady=(0, 16))

        tk.Label(
            outer,
            text="Los elementos seleccionados se eliminarán de forma permanente. "
                 "Los demás conjuntos de datos y la configuración de LIBRADAT no se modificarán.",
            bg='#F3F6FC', fg='#34445F', font=('Segoe UI', 11), justify='left', wraplength=1100
        ).pack(anchor='w', padx=24, pady=(16, 12))

        # Layout de dos columnas que se reparte el ancho real de la ventana:
        # izquierda = checklist de qué borrar, derecha = confirmación y acción.
        columns = tk.Frame(outer, bg='#F3F6FC')
        columns.pack(fill='both', expand=True, padx=24, pady=(0, 16))
        columns.grid_columnconfigure(0, weight=3, uniform='col')
        columns.grid_columnconfigure(1, weight=2, uniform='col')
        columns.grid_rowconfigure(0, weight=1)

        left_col = tk.Frame(columns, bg='#F3F6FC')
        left_col.grid(row=0, column=0, sticky='nsew', padx=(0, 20))

        right_col = tk.Frame(columns, bg='#F3F6FC')
        right_col.grid(row=0, column=1, sticky='nsew')

        self.var_books = tk.BooleanVar(value=False)
        self.var_students = tk.BooleanVar(value=False)
        self.var_staff = tk.BooleanVar(value=False)
        self.var_loans = tk.BooleanVar(value=False)

        opts_frame = tk.Frame(left_col, bg='white', highlightbackground='#DCE5F4', highlightthickness=1)
        opts_frame.pack(fill='both', expand=True)

        def make_row(text, var, detalle):
            row = tk.Frame(opts_frame, bg='white')
            row.pack(fill='x', padx=18, pady=10)
            cb = tk.Checkbutton(
                row, text=text, variable=var, bg='white', fg='#102B63',
                activebackground='white', activeforeground='#1746A2',
                selectcolor='#EAF0FF', font=('Segoe UI', 12, 'bold'),
                anchor='w', command=self._sync_confirm_state
            )
            cb.pack(anchor='w')
            tk.Label(row, text=detalle, bg='white', fg='#62708A', font=('Segoe UI', 9)).pack(anchor='w', padx=32)

        make_row("Acervo", self.var_books, "Quita todos los títulos y ejemplares registrados")
        make_row("Lectores", self.var_students, "Quita todos los registros de lectores")
        make_row("Equipo", self.var_staff, "Quita todos los registros del personal")
        make_row("Préstamos", self.var_loans, "Quita los préstamos activos y su historial")

        btns_frame = tk.Frame(left_col, bg='#F3F6FC')
        btns_frame.pack(fill='x', pady=(14, 0))
        tk.Button(
            btns_frame, text="Seleccionar todos", bg='#1746A2', fg='white',
            activebackground='#2563C2', font=('Segoe UI', 10, 'bold'), relief='flat',
            padx=14, pady=6, command=self._select_all
        ).pack(side='left', padx=(0, 10))
        tk.Button(
            btns_frame, text="Limpiar selección", bg='#EAF0FF', fg='#1746A2',
            activebackground='#DCE5F4', font=('Segoe UI', 10, 'bold'), relief='flat',
            padx=14, pady=6, command=self._select_none
        ).pack(side='left')

        tk.Label(
            right_col,
            text=(f'To confirm, type exactly:\n"{self.confirm_phrase}"'
                  if get_language() == 'en' else
                  f'Para confirmar, escribe exactamente:\n"{self.confirm_phrase}"'),
            bg='#F3F6FC', fg='#102B63', font=('Segoe UI', 12, 'bold'), justify='left'
        ).pack(anchor='w', pady=(0, 10))

        self.confirm_var = tk.StringVar()
        self.confirm_entry = tk.Entry(
            right_col, textvariable=self.confirm_var, font=('Consolas', 15, 'bold'),
            bg='white', fg='#102B63', insertbackground='#1746A2',
            relief='flat', highlightbackground='#DCE5F4', highlightthickness=1,
            justify='center'
        )
        self.confirm_entry.pack(fill='x', ipady=10, pady=(0, 20))
        self.confirm_var.trace_add('write', lambda *a: self._sync_confirm_state())

        tk.Frame(right_col, bg='#DCE5F4', height=1).pack(fill='x', pady=(0, 20))

        action_frame = tk.Frame(right_col, bg='#F3F6FC')
        action_frame.pack(fill='x')

        self.execute_btn = tk.Button(
            action_frame, text="🗑  BORRAR PERMANENTEMENTE",
            bg='#C74444', fg='white', activebackground='#9D3030', activeforeground='white',
            font=('Segoe UI', 14, 'bold'), relief='flat', state='disabled',
            command=self._execute
        )
        self.execute_btn.pack(fill='x', ipady=14)

        tk.Button(
            action_frame, text="Cancelar (recomendado)",
            bg='#EAF0FF', fg='#1746A2', activebackground='#DCE5F4',
            font=('Segoe UI', 12), relief='flat',
            command=self._close
        ).pack(fill='x', pady=(12, 0), ipady=8)

        self.win.protocol("WM_DELETE_WINDOW", self._close)
        self.win.bind('<Escape>', lambda e: self._close())
        self.confirm_entry.focus_set()

    def _close(self):
        self.win.destroy()

    def _select_all(self):
        for v in (self.var_books, self.var_students, self.var_staff, self.var_loans):
            v.set(True)
        self._sync_confirm_state()

    def _select_none(self):
        for v in (self.var_books, self.var_students, self.var_staff, self.var_loans):
            v.set(False)
        self._sync_confirm_state()

    def _any_selected(self):
        return any(v.get() for v in (self.var_books, self.var_students, self.var_staff, self.var_loans))

    def _sync_confirm_state(self):
        phrase_ok = self.confirm_var.get().strip() == self.confirm_phrase
        if phrase_ok and self._any_selected():
            self.execute_btn.config(state='normal', bg='#C74444')
        else:
            self.execute_btn.config(state='disabled', bg='#DDA3A3')

    def _execute(self):
        if not self._any_selected():
            return
        tables = []
        labels = []
        if self.var_loans.get():
            tables.append('loans')
            labels.append("Préstamos")
        if self.var_books.get():
            tables.append('books')
            labels.append("Libros")
        if self.var_students.get():
            tables.append('students')
            labels.append("Alumnos")
        if self.var_staff.get():
            tables.append('staff')
            labels.append("Personal")

        if get_language() == 'en':
            confirmation_title = "Final confirmation"
            confirmation_text = (
                "You are about to PERMANENTLY delete:\n\n"
                + "\n".join(f"  • {tr(label)}" for label in labels)
                + "\n\nThis cannot be undone unless you restore an earlier backup. Continue?"
            )
        else:
            confirmation_title = "Última advertencia"
            confirmation_text = (
                "Estás a punto de borrar PERMANENTEMENTE:\n\n"
                + "\n".join(f"  • {l}" for l in labels)
                + "\n\nNo hay forma de deshacer esto (salvo que restaures un\n"
                  "respaldo anterior manualmente). ¿Continuar?"
            )
        final_check = messagebox.askyesno(
            confirmation_title, confirmation_text,
            parent=self.win, icon='warning'
        )
        if not final_check:
            return

        try:
            app = self.app
            if app.db.reset_database(tables=tables):
                if 'books' in tables:
                    app.refresh_books()
                if 'students' in tables and hasattr(app, 'refresh_students'):
                    app.refresh_students()
                if 'staff' in tables and hasattr(app, 'refresh_staff'):
                    app.refresh_staff()
                if 'loans' in tables:
                    app.refresh_active_loans()
                    if hasattr(app, 'refresh_debtors'):
                        app.refresh_debtors()
                messagebox.showinfo("Listo", "Los datos seleccionados fueron eliminados.", parent=self.win.master)
                self._close()
            else:
                messagebox.showerror("Error", "No se pudo completar el reinicio.", parent=self.win)
        except Exception as e:
            messagebox.showerror("Error", f"Ocurrió un error: {e}", parent=self.win)


_single_instance_lock_file = None
_single_instance_mutex = None

def _acquire_single_instance():
    """Impide una segunda ventana, incluso si el programa se abre desde otra carpeta."""
    global _single_instance_lock_file, _single_instance_mutex
    if os.name == "nt":
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
            kernel32.CreateMutexW.restype = ctypes.c_void_p
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            ctypes.set_last_error(0)
            handle = kernel32.CreateMutexW(None, False, r"Local\LIBRADAT_1_0_1_PRE")
            if not handle:
                return False
            if ctypes.get_last_error() == 183:
                kernel32.CloseHandle(handle)
                return False
            _single_instance_mutex = handle
            return True
        except Exception:
            return False

    path = os.path.join(DATA_DIR, "libradat.instance.lock")
    handle = open(path, "a+b")
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\\0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False
    _single_instance_lock_file = handle
    return True


if __name__ == "__main__":
    if not _acquire_single_instance():
        notice = "LIBRADAT ya está abierto. Usa la ventana que ya está en ejecución."
        if platform.system() == "Windows":
            try:
                ctypes.windll.user32.MessageBoxW(None, notice, "LIBRADAT", 0x40)
            except Exception:
                print(notice)
        else:
            print(notice)
        sys.exit(0)

                                                                                                               
    if platform.system() == "Windows":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Libradat.LibraryApp.1")
        except Exception as e:
            print(f"No se pudo establecer AppUserModelID: {e}")

    set_language(load_config().get('language', 'es'))
    root = tk.Tk()
    root.withdraw()

    splash_data = show_splash_screen(root)
                                        
    _global_icon_path = load_icon()
    if _global_icon_path:
        try:
            root.iconbitmap(default=_global_icon_path)
        except Exception as e:
            print(f"No se pudo establecer el icono global: {e}")

    install_global_error_handler(root)

    _boot_result = {'failed': False}

    def _boot():
        global app
        try:
            app = ModernLibraryApp(root)
        except Exception:
            exc_type, exc_value, exc_tb = sys.exc_info()
            text = _log_uncaught_exception(exc_type, exc_value, exc_tb)
            splash_data['stop']()
            try:
                splash_data['window'].destroy()
            except Exception:
                pass
            try:
                messagebox.showerror(
                    "No se pudo iniciar Libradat",
                    "Ocurrió un error al iniciar la aplicación.\n\n"
                    f"{exc_value}\n\n"
                    f"Se guardó el detalle técnico en:\n{ERROR_LOG_PATH}\n\n"
                    "Comparte ese archivo al correo electronico de contacto para poder darte solución al problema, adjunta una captura y agrega los detalles de tu problema."
                )
            except Exception:
                print(text)
            _boot_result['failed'] = True
            root.destroy()
            return

        splash_data['stop']()

        def _reveal():
            root.deiconify()

        splash_data['fade_out'](callback=_reveal)

                                                                                
    root.after(1100, _boot)
    root.mainloop()

    if _boot_result['failed']:
        sys.exit(1)
