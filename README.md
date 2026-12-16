# Project LibOnix

## English

LIBRADAT is a Windows desktop application for managing a library collection, readers, staff, loans, returns, reports, and backups. Its interface supports Spanish and English.

### Screenshots

The catalog screen includes book search and filtering, an add/edit form, and the collection table.

![LIBRADAT catalog: search, book editor, and collection table](docs/screenshots/catalogo.png)

### Run on Windows

1. Install Python 3.10 or newer with Tcl/Tk.
2. Open this folder in PowerShell or Command Prompt.
3. Install dependencies: `python -m pip install -r requirements.txt`.
4. Start the app with `iniciar_libradat.bat` or `python libradat_app.py`.
5. Follow the first-run setup to create the library and administrator account.

The application keeps its database, user accounts, settings, logs, and backups in `%LOCALAPPDATA%\Libradat` on Windows. These local files are not part of the repository.

### Build release files

Install the packages from `requirements.txt` and `build-requirements.txt`, install Inno Setup, then run `powershell -ExecutionPolicy Bypass -File .\build_release.ps1`. The script creates a portable ZIP containing the application, README, MIT license, and example configuration, plus a Windows installer.

### Optional Google Drive backups

Google Drive uses a desktop OAuth client supplied by each installation. Enable the Google Drive API in a Google Cloud project, create an OAuth client for a desktop application, and save its JSON file as `%LOCALAPPDATA%\Libradat\gdrive_client_secret.json`. Then connect from LIBRADAT's cloud backup settings. OAuth tokens stay in the local application data folder. Never commit the client file or token file.

## Español

LIBRADAT es una aplicación de escritorio para Windows que permite administrar el acervo, lectores, personal, préstamos, devoluciones, informes y respaldos. La interfaz está disponible en español e inglés.

### Captura de pantalla

El catálogo reúne la búsqueda y los filtros de libros, el formulario para agregar o editar registros y la tabla del acervo.

![Catálogo de LIBRADAT: búsqueda, editor de libros y tabla del acervo](docs/screenshots/catalogo.png)

### Ejecutar en Windows

1. Instala Python 3.10 o posterior con Tcl/Tk.
2. Abre esta carpeta en PowerShell o Símbolo del sistema.
3. Instala las dependencias: `python -m pip install -r requirements.txt`.
4. Inicia con `iniciar_libradat.bat` o `python libradat_app.py`.
5. Completa el asistente inicial para configurar la biblioteca y crear la cuenta administradora.

La aplicación guarda la base de datos, las cuentas, la configuración, las bitácoras y los respaldos en `%LOCALAPPDATA%\Libradat`. Esos archivos locales no forman parte del repositorio.

### Crear los archivos de distribución

Instala los paquetes de `requirements.txt` y `build-requirements.txt`, instala Inno Setup y ejecuta `powershell -ExecutionPolicy Bypass -File .\build_release.ps1`. El guion crea un ZIP portátil con la aplicación, el README, la licencia MIT y la configuración de ejemplo, además de un instalador para Windows.

### Respaldos opcionales en Google Drive

Google Drive utiliza credenciales OAuth de escritorio que proporciona cada instalación. Habilita Google Drive API en un proyecto de Google Cloud, crea un cliente OAuth para aplicación de escritorio y guarda su archivo JSON como `%LOCALAPPDATA%\Libradat\gdrive_client_secret.json`. Después, conecta la cuenta desde la configuración de respaldos en la nube de LIBRADAT. Los tokens OAuth permanecen en la carpeta local de datos. Nunca agregues al repositorio el archivo de cliente ni el archivo de tokens.
