"""Módulo de integración con Google Drive para Libradat.

Extraído de libradat_1_6_1.py sin cambiar el comportamiento de ninguna
clase o función: es un mover-y-pegar, no una reescritura. Contiene:

  - Google Drive OAuth with a local client file for each installation.
  - GDriveBackupManager: manages Drive sessions and backup files.
  - GDriveExplorer / GDriveExplorerWindow / GDriveFolderPickerWindow:
    the in-app Drive file browser.

Antes de usar nada de este módulo, el programa principal DEBE llamar a
init(...) una sola vez al arrancar (ver la función más abajo), pasándole
las rutas y utilidades que dependen de dónde vive la instalación de
Libradat en el equipo del usuario (DATA_DIR, la función de auditoría,
etc.), para no duplicar esa lógica aquí ni crear un import circular con
el archivo principal.
"""
import os
import json
import time
import tkinter as tk
from tkinter import ttk, messagebox
from libradat_i18n import translate as tr

from libradat_theme import (
    UI_BORDO, UI_BORDO_DARK, UI_BG, UI_ACCENT, UI_GOLD, UI_TEXT,
    UI_GREEN, UI_GREEN_DARK, UI_BLUE, UI_BLUE_DARK, UI_GRAY, UI_GRAY_DARK,
    UI_RED, UI_RED_DARK, MIME_FOLDER, MIME_XLSX, MIME_XLS, MIME_GSHEET,
)

try:
    from google_auth_oauthlib.flow import InstalledAppFlow as _GoogleInstalledAppFlow
    from google.auth.transport.requests import Request as _GoogleAuthRequest
    from google.oauth2.credentials import Credentials as _GoogleCredentials
    from googleapiclient.discovery import build as _gdrive_build
    from googleapiclient.http import MediaFileUpload as _GDriveMediaUpload, MediaIoBaseDownload as _GDriveMediaDownload
    GDRIVE_LIBS_OK = True
except Exception:
    GDRIVE_LIBS_OK = False

                                                                         
                                                                          
                                                                       
                                                                        
# GDRIVE_CLIENT_SECRET_PATH y GDRIVE_TOKEN_PATH se calculan en init(),
# una vez que el programa principal nos pasa su DATA_DIR real.
GDRIVE_CLIENT_SECRET_PATH = None
GDRIVE_TOKEN_PATH = None
GDRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.readonly", "https://www.googleapis.com/auth/drive.file"]
GDRIVE_FOLDER_NAME = "Libradat_Backups"

GDRIVE_OAUTH_REDIRECT_PORT = 0  # 0 lets the OS choose an unused local port.


# --- Valores inyectados por el programa principal --------------------------
# Se llenan al llamar a init() una sola vez, al arrancar la app, para que
# este módulo no tenga que duplicar la lógica de DATA_DIR/auditoría del
# archivo principal ni crear un import circular con él.
DATA_DIR = None
audit = lambda action, user="-", detail="": None
_write_file_restricted = None
_ExcelImportPreviewWindow_cls = None
load_config = lambda: {}
save_config = lambda cfg: None


def init(data_dir, audit_func, write_file_restricted_func,
         load_config_func=None, save_config_func=None,
         excel_preview_window_cls=None):
    """Debe llamarse una sola vez, apenas arranca Libradat, antes de usar
    cualquier otra cosa de este módulo.

    - data_dir: la misma carpeta de datos (DATA_DIR) que ya calcula
      libradat_1_6_1.py al iniciar.
    - audit_func: la función audit(accion, usuario, detalle) del programa
      principal, para que los eventos de Google Drive queden en el mismo
      audit.log de siempre.
    - write_file_restricted_func: la función _write_file_restricted del
      programa principal, para guardar el token con los mismos permisos
      restringidos que el resto de archivos sensibles.
    - excel_preview_window_cls: opcional, la clase ExcelImportPreviewWindow
      del programa principal. Se usa solo cuando alguien descarga un Excel
      desde el explorador de Drive con la idea de importarlo directo a la
      base de libros.
    """
    global DATA_DIR, audit, _write_file_restricted, GDRIVE_CLIENT_SECRET_PATH
    global GDRIVE_TOKEN_PATH, _ExcelImportPreviewWindow_cls
    global load_config, save_config
    DATA_DIR = data_dir
    audit = audit_func
    _write_file_restricted = write_file_restricted_func
    _ExcelImportPreviewWindow_cls = excel_preview_window_cls
    if load_config_func is not None:
        load_config = load_config_func
    if save_config_func is not None:
        save_config = save_config_func
    GDRIVE_CLIENT_SECRET_PATH = os.path.join(DATA_DIR, "gdrive_client_secret.json")
    GDRIVE_TOKEN_PATH = os.path.join(DATA_DIR, "gdrive_token.json")


class GDriveBackupManager:
    """Maneja la conexión OAuth Desktop con Google Drive y la subida/listado/
    descarga de respaldos dentro de una carpeta dedicada (GDRIVE_FOLDER_NAME).

    El flujo OAuth Desktop abre el navegador del usuario para que inicie
    sesión con SU cuenta de Google y autorice el acceso; el token resultante
    se guarda cifrado-por-el-sistema-operativo... en realidad se guarda tal
    cual en GDRIVE_TOKEN_PATH (dentro de DATA_DIR, que ya está fuera de
    Program Files) y se refresca solo en cada arranque mientras siga siendo
    válido, sin pedir login de nuevo.
    """

    def __init__(self):
        self.service = None
        self.folder_id = None
        self.account_email = ""
        self._creds = None

    @staticmethod
    def client_secret_available() -> bool:
        """Return whether a local Google OAuth client file is configured."""
        if not GDRIVE_LIBS_OK or not GDRIVE_CLIENT_SECRET_PATH:
            return False
        try:
            with open(GDRIVE_CLIENT_SECRET_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
            client = data.get('installed') or data.get('web') or {}
            return bool(client.get('client_id') and client.get('client_secret'))
        except (OSError, ValueError, TypeError):
            return False

    @staticmethod
    def _load_client_config() -> dict:
        with open(GDRIVE_CLIENT_SECRET_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data.get('installed') or data.get('web') or {}

    def is_connected(self) -> bool:
        return self.service is not None

    def load_saved_session(self) -> bool:
        """Restore and, when needed, refresh the locally stored Drive session."""
        if (not GDRIVE_LIBS_OK or not os.path.exists(GDRIVE_TOKEN_PATH)
                or not self.client_secret_available()):
            return False
        try:
            client = self._load_client_config()
            with open(GDRIVE_TOKEN_PATH, 'r', encoding='utf-8') as f:
                stored = json.load(f)

            # Older Libradat versions stored Google's tokens without the local
            # OAuth client metadata. Add it in memory so the session can refresh.
            stored.setdefault('client_id', client.get('client_id'))
            stored.setdefault('client_secret', client.get('client_secret'))
            stored.setdefault('token_uri', client.get(
                'token_uri', 'https://oauth2.googleapis.com/token'))
            if not stored.get('expiry'):
                expires_at = stored.get('obtained_at', 0) + stored.get('expires_in', 0)
                if expires_at:
                    from datetime import datetime, timezone
                    stored['expiry'] = datetime.fromtimestamp(
                        expires_at, timezone.utc).isoformat()

            creds = _GoogleCredentials.from_authorized_user_info(
                stored, GDRIVE_SCOPES)
            if creds.expired and creds.refresh_token:
                creds.refresh(_GoogleAuthRequest())
                _write_file_restricted(GDRIVE_TOKEN_PATH, creds.to_json())
            if not creds.valid:
                return False

            self._creds = creds
            self._refresh_token = creds.refresh_token
            self.service = _gdrive_build('drive', 'v3', credentials=creds)
            self._ensure_backup_folder()
            self._fetch_account_email()
            return True
        except Exception as e:
            audit("GDRIVE_SESION_ERROR", "system",
                  f"No se pudo reanudar la sesión guardada de Google Drive: {e}")
        return False

    def connect_interactive(self) -> tuple:
        """Connect through Google's installed-app OAuth flow.

        Each installation supplies its own OAuth client file locally. The
        file and resulting tokens stay in the user's private data directory.
        """
        if not GDRIVE_LIBS_OK:
            return False, ("Faltan las librerías de Google Drive. Instala:\n"
                           "pip install google-auth-oauthlib google-api-python-client")
        if not self.client_secret_available():
            return False, (
                tr("El archivo local de credenciales OAuth de Google no está configurado.")
                + "\n" + tr("Coloca un cliente OAuth de escritorio en los datos locales de LIBRADAT.")
                + f"\n{GDRIVE_CLIENT_SECRET_PATH}")
        try:
            flow = _GoogleInstalledAppFlow.from_client_secrets_file(
                GDRIVE_CLIENT_SECRET_PATH, scopes=GDRIVE_SCOPES)
            creds = flow.run_local_server(
                host='localhost', port=GDRIVE_OAUTH_REDIRECT_PORT,
                open_browser=True, access_type='offline', prompt='consent')
            _write_file_restricted(GDRIVE_TOKEN_PATH, creds.to_json())

            self._creds = creds
            self._refresh_token = creds.refresh_token
            self.service = _gdrive_build('drive', 'v3', credentials=creds)
            self._ensure_backup_folder()
            self._fetch_account_email()
            audit("GDRIVE_CONECTADO", "system",
                  f"Cuenta de Google Drive vinculada: {self.account_email}")
            return True, f"Conectado a Google Drive como {self.account_email}"
        except Exception as e:
            audit("GDRIVE_CONEXION_ERROR", "system",
                  f"Error al conectar con Google Drive: {e}")
            return False, f"No se pudo conectar con Google Drive: {e}"

    def disconnect(self, revoke: bool = True) -> tuple:
        """Cierra la sesión de Google Drive.

        Antes esto solo borraba el token guardado en el equipo (lo cual
        deja de usar la cuenta desde Libradat, pero NO invalida el
        acceso del lado de Google: si alguien tuviera una copia de ese
        token, seguiría funcionando). Ahora, cuando 'revoke' es True (caso
        normal, botón 'Desconectar' de la UI), se llama primero al
        endpoint de revocación de Google (oauth2.googleapis.com/revoke)
        para invalidar el access_token/refresh_token de verdad del lado
        de Google, y solo después se borra el token local.

        revoke=False se usa en casos internos donde solo interesa olvidar
        la sesión localmente sin tocar el estado en Google (por ejemplo,
        al reemplazar las credenciales de la API por unas nuevas, donde
        el token viejo ya no sirve para nada de todas formas).

        Devuelve (revoked_ok, mensaje) para que la UI pueda avisar si la
        revocación remota falló (por ejemplo sin internet): en ese caso
        el token local se borra igual, pero el acceso del lado de Google
        puede seguir vivo hasta que expire solo o se revoque manualmente
        desde https://myaccount.google.com/permissions."""
        revoked_remote = None
        detail = ""

        if revoke and GDRIVE_LIBS_OK and self._creds is not None:
            token_to_revoke = getattr(self._creds, 'token', None)
            try:
                import urllib.request as _urlreq
                import urllib.parse as _urlparse
                data = _urlparse.urlencode({'token': token_to_revoke}).encode('utf-8')
                req = _urlreq.Request('https://oauth2.googleapis.com/revoke', data=data,
                                       headers={'content-type': 'application/x-www-form-urlencoded'})
                with _urlreq.urlopen(req, timeout=10) as resp:
                    revoked_remote = (resp.status == 200)
                if revoked_remote:
                    audit("GDRIVE_REVOCADO", "system", "Acceso a Google Drive revocado del lado de Google (token invalidado remotamente).")
                else:
                    detail = f"Google respondió con estado {resp.status}"
            except Exception as e:
                revoked_remote = False
                detail = str(e)
                audit("GDRIVE_REVOCACION_ERROR", "system",
                      f"No se pudo revocar el acceso en Google (sí se cerró la sesión local): {e}")

        self.service = None
        self._creds = None
        self.account_email = ""
        try:
            if os.path.exists(GDRIVE_TOKEN_PATH):
                os.remove(GDRIVE_TOKEN_PATH)
        except Exception:
            pass
        audit("GDRIVE_DESCONECTADO", "system", "Sesión de Google Drive desvinculada de este equipo")

        if not revoke:
            return True, "Sesión local cerrada"
        if revoked_remote:
            return True, "Sesión cerrada y acceso revocado en Google correctamente."
        elif revoked_remote is False:
            return False, (f"La sesión se cerró en este equipo, pero no se pudo revocar el "
                            f"acceso del lado de Google ({detail}). Puedes revocarlo manualmente "
                            f"en https://myaccount.google.com/permissions si lo deseas.")
        else:
            return True, "Sesión local cerrada (no había credenciales activas que revocar)."

    def _fetch_account_email(self):
        try:
            about = self.service.about().get(fields="user").execute()
            self.account_email = about.get('user', {}).get('emailAddress', '')
        except Exception:
            self.account_email = ""

    def _ensure_backup_folder(self):
        """Busca la carpeta Libradat_Backups en la raíz del Drive del
        usuario; si no existe, la crea. Guarda el folder_id en config para
        no tener que buscarla cada vez."""
        cfg = load_config()
        saved_id = cfg.get('gdrive_folder_id', '')
        if saved_id:
            try:
                meta = self.service.files().get(fileId=saved_id, fields="id, trashed").execute()
                if not meta.get('trashed'):
                    self.folder_id = saved_id
                    return
            except Exception:
                pass

        query = (f"mimeType='application/vnd.google-apps.folder' and "
                  f"name='{GDRIVE_FOLDER_NAME}' and trashed=false")
        results = self.service.files().list(q=query, fields="files(id, name)").execute()
        files = results.get('files', [])
        if files:
            self.folder_id = files[0]['id']
        else:
            folder_metadata = {'name': GDRIVE_FOLDER_NAME, 'mimeType': 'application/vnd.google-apps.folder'}
            folder = self.service.files().create(body=folder_metadata, fields='id').execute()
            self.folder_id = folder.get('id')

        cfg['gdrive_folder_id'] = self.folder_id
        save_config(cfg)

    def upload_backup(self, local_path: str, retries: int = 2, retry_wait: int = 5) -> tuple:
        """Sube un archivo de respaldo a la carpeta de Drive. Reintenta
        hasta 'retries' veces con espera 'retry_wait' segundos entre
        intentos, para tolerar caídas breves de internet sin perder el
        respaldo de esa corrida."""
        if not self.is_connected():
            return False, "No hay conexión activa con Google Drive"

        filename = os.path.basename(local_path)
        last_error = None
        for attempt in range(1, retries + 2):
            try:
                _mime = MIME_XLSX if local_path.lower().endswith('.xlsx') else 'application/octet-stream'
                media = _GDriveMediaUpload(local_path, mimetype=_mime, resumable=True)
                file_metadata = {'name': filename, 'parents': [self.folder_id]}
                uploaded = self.service.files().create(
                    body=file_metadata, media_body=media, fields='id'
                ).execute()
                audit("GDRIVE_BACKUP_SUBIDO", "system",
                      f"Respaldo '{filename}' subido a Google Drive (carpeta {GDRIVE_FOLDER_NAME}), id={uploaded.get('id')}")
                return True, uploaded.get('id')
            except Exception as e:
                last_error = str(e)
                if attempt <= retries:
                    time.sleep(retry_wait)
        audit("GDRIVE_BACKUP_ERROR", "system",
              f"No se pudo subir el respaldo '{filename}' a Google Drive tras {retries + 1} intentos: {last_error}")
        return False, last_error

    def list_backups(self) -> list:
        if not self.is_connected() or not self.folder_id:
            return []
        try:
            query = f"'{self.folder_id}' in parents and trashed=false"
            results = self.service.files().list(
                q=query, orderBy="createdTime desc",
                fields="files(id, name, createdTime, size)"
            ).execute()
            return results.get('files', [])
        except Exception as e:
            audit("GDRIVE_LISTADO_ERROR", "system", f"Error al listar respaldos en Drive: {e}")
            return []

    def delete_old_backups(self, keep: int = 30):
        """Igual que la limpieza local: conserva solo los 'keep' respaldos
        más recientes en la carpeta de Drive."""
        if not self.is_connected():
            return
        try:
            backups = self.list_backups()
            for old in backups[keep:]:
                try:
                    self.service.files().delete(fileId=old['id']).execute()
                    audit("GDRIVE_BACKUP_LIMPIEZA", "system", f"Respaldo antiguo eliminado de Drive: {old['name']}")
                except Exception as e:
                    audit("GDRIVE_BACKUP_LIMPIEZA_ERROR", "system", f"Error al eliminar '{old['name']}' de Drive: {e}")
        except Exception as e:
            audit("GDRIVE_BACKUP_LIMPIEZA_ERROR", "system", f"Error en limpieza de respaldos en Drive: {e}")


                                                                  
import tempfile

try:
    from googleapiclient.http import MediaIoBaseDownload as _GDriveMediaDownload
    import io as _io
except Exception:
    pass


class GDriveExplorer:

    def __init__(self, backup_manager):
        self.bm = backup_manager                                    

    @property
    def service(self):
        return self.bm.service

    def is_ready(self) -> bool:
        return self.bm is not None and self.bm.is_connected()

    def list_children(self, folder_id: str = 'root') -> tuple:
        if not self.is_ready():
            return [], []
        try:
            query = f"'{folder_id}' in parents and trashed=false"
            results = self.service.files().list(
                q=query,
                orderBy="folder,name",
                fields="files(id, name, mimeType, size, modifiedTime)",
                pageSize=200
            ).execute()
            items = results.get('files', [])
            carpetas = [f for f in items if f['mimeType'] == MIME_FOLDER]
            archivos = [f for f in items if f['mimeType'] != MIME_FOLDER]
            return carpetas, archivos
        except Exception as e:
            raise RuntimeError(f"No se pudo listar el contenido de la carpeta: {e}")

    def get_item(self, item_id: str) -> dict:
        return self.service.files().get(
            fileId=item_id, fields="id, name, mimeType, parents"
        ).execute()

    def create_folder(self, name: str, parent_id: str = 'root') -> dict:
        if not name or not name.strip():
            raise ValueError("El nombre de la carpeta no puede estar vacío.")
        metadata = {
            'name': name.strip(),
            'mimeType': MIME_FOLDER,
            'parents': [parent_id]
        }
        try:
            return self.service.files().create(body=metadata, fields='id, name, mimeType').execute()
        except Exception as e:
            raise RuntimeError(f"No se pudo crear la carpeta: {e}")

    def download_to_temp(self, file_id: str, file_name: str) -> str:
        suffix = os.path.splitext(file_name)[1] or '.xlsx'
        tmp_path = os.path.join(tempfile.gettempdir(), f"libradat_import_{file_id}{suffix}")

        meta = self.get_item(file_id)
        if meta.get('mimeType') == MIME_GSHEET:
            request = self.service.files().export_media(fileId=file_id, mimeType=MIME_XLSX)
            tmp_path = os.path.join(tempfile.gettempdir(), f"libradat_import_{file_id}.xlsx")
        else:
            request = self.service.files().get_media(fileId=file_id)

        try:
            fh = _io.FileIO(tmp_path, 'wb')
            downloader = _GDriveMediaDownload(fh, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
            fh.close()
            return tmp_path
        except Exception as e:
            raise RuntimeError(f"No se pudo descargar el archivo: {e}")

class GDriveExplorerWindow:

    def __init__(self, parent, gdrive_manager, app_ref=None):
        self.parent = parent
        self.app_ref = app_ref
        self.explorer = GDriveExplorer(gdrive_manager)

        if not self.explorer.is_ready():
            messagebox.showwarning(
                "Sin conexión",
                "Conecta primero tu cuenta de Google Drive desde\n"
                "☰ Menú > Configurar Respaldo en la Nube.",
                parent=parent
            )
            return

        self.path_stack = [('root', 'Mi unidad')]

        self.win = tk.Toplevel(parent)
        self.win.title("📁 Explorador de Google Drive")
        self.win.geometry("760x560")
        self.win.minsize(600, 420)
        self.win.transient(parent)
        self.win.grab_set()
        self.win.configure(bg=UI_BG)
        self.win.update_idletasks()
        self.win.geometry(f"+{(self.win.winfo_screenwidth()-760)//2}+{(self.win.winfo_screenheight()-560)//2}")

        self._build_ui()
        self._load_current_folder()

    def _build_ui(self):
        header = tk.Frame(self.win, bg=UI_BORDO, height=56)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text="📁 Explorador de Google Drive", font=('Arial', 13, 'bold'),
                 bg=UI_BORDO, fg=UI_BG).pack(side='left', padx=16, expand=True, anchor='w')

        email = getattr(self.explorer.bm, 'account_email', '') or ''
        if email:
            tk.Label(header, text=email, font=('Arial', 8), bg=UI_BORDO, fg='#DBE7FF').pack(
                side='right', padx=16)

        self.breadcrumb_frame = tk.Frame(self.win, bg='#f0e0e2', height=34)
        self.breadcrumb_frame.pack(fill='x')
        self.breadcrumb_frame.pack_propagate(False)

        toolbar = tk.Frame(self.win, bg=UI_BG)
        toolbar.pack(fill='x', padx=14, pady=(10, 4))

        tk.Button(toolbar, text="⬆️ Subir un nivel", font=('Arial', 9),
                  bg=UI_GRAY, fg='white', bd=0, padx=10, pady=4,
                  activebackground=UI_GRAY_DARK, cursor='hand2',
                  command=self._go_up).pack(side='left', padx=(0, 6))

        tk.Button(toolbar, text="🔄 Actualizar", font=('Arial', 9),
                  bg=UI_BLUE, fg='white', bd=0, padx=10, pady=4,
                  activebackground=UI_BLUE_DARK, cursor='hand2',
                  command=self._load_current_folder).pack(side='left', padx=(0, 6))

        tk.Button(toolbar, text="📂 Nueva carpeta", font=('Arial', 9),
                  bg=UI_GOLD, fg='white', bd=0, padx=10, pady=4,
                  activebackground='#96774a', cursor='hand2',
                  command=self._new_folder_dialog).pack(side='left', padx=(0, 6))

        self.status_var = tk.StringVar(value="Cargando...")
        tk.Label(toolbar, textvariable=self.status_var, font=('Arial', 8),
                 bg=UI_BG, fg=UI_GRAY).pack(side='right')

        list_frame = tk.Frame(self.win, bg=UI_BG)
        list_frame.pack(fill='both', expand=True, padx=14, pady=(4, 6))

        columns = ('tipo', 'modificado')
        self.tree = ttk.Treeview(list_frame, columns=columns, show='tree headings', selectmode='browse')
        self.tree.heading('#0', text='Nombre')
        self.tree.heading('tipo', text='Tipo')
        self.tree.heading('modificado', text='Modificado')
        self.tree.column('#0', width=420, anchor='w')
        self.tree.column('tipo', width=110, anchor='center')
        self.tree.column('modificado', width=140, anchor='center')

        vscroll = ttk.Scrollbar(list_frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=vscroll.set)
        self.tree.pack(side='left', fill='both', expand=True)
        vscroll.pack(side='right', fill='y')

        self.tree.bind('<Double-1>', self._on_double_click)

        style = ttk.Style()
        style.configure("Treeview", rowheight=26, font=('Arial', 9))
        style.configure("Treeview.Heading", font=('Arial', 9, 'bold'))

        footer = tk.Frame(self.win, bg=UI_BG)
        footer.pack(fill='x', padx=14, pady=(0, 12))

        self.import_btn = tk.Button(
            footer, text="📥 Importar libros desde este Excel", font=('Arial', 10, 'bold'),
            bg=UI_GREEN, fg='white', bd=0, padx=14, pady=8,
            activebackground=UI_GREEN_DARK, cursor='hand2', state='disabled',
            command=self._import_selected_excel
        )
        self.import_btn.pack(side='left')

        tk.Button(footer, text="Cerrar", font=('Arial', 10),
                  bg=UI_GRAY, fg='white', bd=0, padx=16, pady=8,
                  activebackground=UI_GRAY_DARK, cursor='hand2',
                  command=self.win.destroy).pack(side='right')

        self.tree.bind('<<TreeviewSelect>>', self._on_select)

    def _render_breadcrumb(self):
        for w in self.breadcrumb_frame.winfo_children():
            w.destroy()
        inner = tk.Frame(self.breadcrumb_frame, bg='#f0e0e2')
        inner.pack(side='left', padx=10, pady=4)
        for i, (fid, name) in enumerate(self.path_stack):
            is_last = (i == len(self.path_stack) - 1)
            lbl = tk.Label(inner, text=name, font=('Arial', 9, 'bold' if is_last else 'normal'),
                            bg='#f0e0e2', fg=UI_BORDO if is_last else UI_ACCENT,
                            cursor='hand2' if not is_last else 'arrow')
            lbl.pack(side='left')
            if not is_last:
                lbl.bind('<Button-1>', lambda e, idx=i: self._jump_to(idx))
                tk.Label(inner, text="  ›  ", font=('Arial', 9), bg='#f0e0e2', fg=UI_GRAY).pack(side='left')

    def _jump_to(self, index):
        self.path_stack = self.path_stack[:index + 1]
        self._load_current_folder()

    def _go_up(self):
        if len(self.path_stack) > 1:
            self.path_stack.pop()
            self._load_current_folder()

    def _load_current_folder(self):
        self._render_breadcrumb()
        self.tree.delete(*self.tree.get_children())
        if self.import_btn.winfo_exists():
            self.import_btn.configure(state='disabled')
        self.status_var.set("Cargando...")
        self.win.update_idletasks()

        current_id, _ = self.path_stack[-1]
        try:
            carpetas, archivos = self.explorer.list_children(current_id)
        except RuntimeError as e:
            self.status_var.set("Error al cargar")
            messagebox.showerror("Error", str(e), parent=self.win)
            return

        self._item_meta = {}                                                      

        for c in carpetas:
            iid = self.tree.insert('', 'end', text=f"📁  {c['name']}", values=('Carpeta', ''))
            self._item_meta[iid] = c

        for a in archivos:
            icon = self._icon_for(a['mimeType'])
            fecha = (a.get('modifiedTime') or '')[:10]
            tipo_legible = self._tipo_legible(a['mimeType'])
            iid = self.tree.insert('', 'end', text=f"{icon}  {a['name']}", values=(tipo_legible, fecha))
            self._item_meta[iid] = a

        total = len(carpetas) + len(archivos)
        self.status_var.set(f"{len(carpetas)} carpeta(s), {len(archivos)} archivo(s)")

    @staticmethod
    def _icon_for(mimetype):
        if mimetype in (MIME_XLSX, MIME_XLS, MIME_GSHEET):
            return "📊"
        if mimetype == 'application/pdf':
            return "📕"
        if mimetype.startswith('image/'):
            return "🖼️"
        return "📄"

    @staticmethod
    def _tipo_legible(mimetype):
        return {
            MIME_XLSX: 'Excel',
            MIME_XLS: 'Excel (.xls)',
            MIME_GSHEET: 'Google Sheets',
            'application/pdf': 'PDF',
        }.get(mimetype, 'Archivo')

    def _on_double_click(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        item = self._item_meta.get(sel[0])
        if not item:
            return
        if item['mimeType'] == MIME_FOLDER:
            self.path_stack.append((item['id'], item['name']))
            self._load_current_folder()
        elif item['mimeType'] in (MIME_XLSX, MIME_XLS, MIME_GSHEET):
            self._import_selected_excel()

    def _on_select(self, event):
        if not self.import_btn.winfo_exists():
            return
        sel = self.tree.selection()
        if not sel:
            self.import_btn.configure(state='disabled')
            return
        item = self._item_meta.get(sel[0])
        is_excel = item and item['mimeType'] in (MIME_XLSX, MIME_XLS, MIME_GSHEET)
        self.import_btn.configure(state='normal' if is_excel else 'disabled')

    def _new_folder_dialog(self):
        dialog = tk.Toplevel(self.win)
        dialog.title("Nueva carpeta")
        dialog.geometry("360x150")
        dialog.resizable(False, False)
        dialog.transient(self.win)
        dialog.grab_set()
        dialog.configure(bg=UI_BG)
        dialog.update_idletasks()
        dialog.geometry(f"+{(dialog.winfo_screenwidth()-360)//2}+{(dialog.winfo_screenheight()-150)//2}")

        tk.Label(dialog, text="Nombre de la nueva carpeta:", font=('Arial', 10),
                 bg=UI_BG, fg=UI_TEXT).pack(pady=(18, 6), padx=16, anchor='w')
        entry = tk.Entry(dialog, font=('Arial', 10), relief='solid', bd=1)
        entry.pack(fill='x', padx=16)
        entry.focus_set()

        def _create():
            name = entry.get().strip()
            if not name:
                messagebox.showwarning("Falta el nombre", "Escribe un nombre para la carpeta.", parent=dialog)
                return
            current_id, _ = self.path_stack[-1]
            try:
                self.explorer.create_folder(name, current_id)
                dialog.destroy()
                self._load_current_folder()
            except (RuntimeError, ValueError) as e:
                messagebox.showerror("Error", str(e), parent=dialog)

        entry.bind('<Return>', lambda e: _create())

        btns = tk.Frame(dialog, bg=UI_BG)
        btns.pack(fill='x', padx=16, pady=16, side='bottom')
        tk.Button(btns, text="Crear", font=('Arial', 9, 'bold'), bg=UI_GREEN, fg='white',
                  bd=0, padx=14, pady=6, cursor='hand2', command=_create).pack(side='left', expand=True, fill='x', padx=(0, 4))
        tk.Button(btns, text="Cancelar", font=('Arial', 9), bg=UI_GRAY, fg='white',
                  bd=0, padx=14, pady=6, cursor='hand2', command=dialog.destroy).pack(side='left', expand=True, fill='x', padx=(4, 0))

    def _import_selected_excel(self):
        sel = self.tree.selection()
        if not sel:
            return
        item = self._item_meta.get(sel[0])
        if not item or item['mimeType'] not in (MIME_XLSX, MIME_XLS, MIME_GSHEET):
            return

        self.status_var.set(f"Descargando {item['name']}...")
        self.win.update_idletasks()
        try:
            local_path = self.explorer.download_to_temp(item['id'], item['name'])
        except RuntimeError as e:
            self.status_var.set("Error al descargar")
            messagebox.showerror("Error", str(e), parent=self.win)
            return
        self.status_var.set("Listo")

        if self.app_ref is None:
            messagebox.showinfo(
                "Descargado",
                f"El archivo se descargó a:\n{local_path}\n\n"
                "(No hay una app de biblioteca vinculada a esta ventana para importar directo.)",
                parent=self.win
            )
            return

        if _ExcelImportPreviewWindow_cls is not None:
            _ExcelImportPreviewWindow_cls(self.win, local_path, item['name'], self.app_ref)
        else:
            messagebox.showwarning(
                "No disponible",
                "No se pudo abrir la vista previa de importación de Excel.",
                parent=self.win
            )
class GDriveFolderPickerWindow(GDriveExplorerWindow):
    def __init__(self, parent, gdrive_manager, on_select):
        self.on_select = on_select
        super().__init__(parent, gdrive_manager, app_ref=None)

    def _build_ui(self):
        super()._build_ui()
        footer = self.import_btn.master
        self.import_btn.pack_forget()
        self.confirm_btn = tk.Button(
            footer, text="✅ Usar esta carpeta", font=('Arial', 10, 'bold'),
            bg=UI_GREEN, fg='white', bd=0, padx=14, pady=8,
            activebackground=UI_GREEN_DARK, cursor='hand2',
            command=self._confirm
        )
        self.confirm_btn.pack(side='left')

    def _confirm(self):
        if not self.win.winfo_exists():
            return
        folder_id, folder_name = self.path_stack[-1]
        self.win.destroy()
        self.on_select(folder_id, folder_name)

