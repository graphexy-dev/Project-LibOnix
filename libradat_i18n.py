"""LIBRADAT interface translation and shared classic-widget styling."""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk

LANGUAGE = 'es'
_COMBO_VAR_TRANSLATIONS = {}

# Source strings are Spanish so legacy flows can stay readable in the app code.
TRANSLATIONS = {
    'LIBRADAT': 'LIBRADAT', 'Qué gusto verte': 'Welcome back',
    'Inicia sesión para continuar con tu biblioteca.': 'Sign in to continue to your library.',
    'CUENTA': 'ACCOUNT', 'CONTRASEÑA': 'PASSWORD', 'Entrar': 'Sign in',
    'Salir': 'Exit', 'Cerrar': 'Close', 'Cerrar sesión': 'Sign out',
    'LIBRADAT · Acceso': 'LIBRADAT · Sign in', 'Borrar datos…': 'Delete data…',
    '☰  Centro de herramientas': '☰  Tools', 'ESPACIO LIBRADAT': 'LIBRADAT',
    'TRÁNSITO DE DATOS': 'DATA TRANSFER', 'PULSO DE LA BIBLIOTECA': 'LIBRARY INSIGHTS',
    'RESGUARDO Y CONEXIONES': 'BACKUPS & CONNECTIONS', 'REGLAS DEL ACERVO': 'COLLECTION RULES',
    'APORTACIONES': 'CONTRIBUTIONS', 'CONTROL Y SEGURIDAD': 'CONTROL & SECURITY',
    'Integrar acervo y préstamos': 'Import collection and loans',
    'Descargar acervo en Excel': 'Export collection to Excel',
    'Integrar movimientos desde Excel': 'Import transactions from Excel',
    'Descargar padrón de lectores': 'Export reader directory',
    'Descargar directorio del equipo': 'Export staff directory',
    'Descargar historial de préstamos': 'Export loan history',
    'Integrar lectores desde Excel': 'Import readers from Excel',
    'Integrar equipo desde Excel': 'Import staff from Excel',
    'Actividad semestral': 'Six-month activity',
    'Actividad mensual del acervo': 'Monthly collection activity',
    'Seguimiento mensual de préstamos': 'Monthly loan follow-up',
    'Resumen mensual de títulos': 'Monthly title summary',
    'Centro de resguardo': 'Backup center',
    'Conexión con almacenamiento nube': 'Cloud storage connection',
    'Explorar archivos en Drive': 'Browse Drive files',
    'Programar resguardo de informes': 'Schedule report backups',
    'Capacidad de colección': 'Collection capacity', 'Áreas académicas': 'Academic areas',
    'Registrar una aportación': 'Record a contribution',
    'Comprobantes de aportación': 'Contribution receipts',
    'Bitácora de actividad': 'Activity log', 'Identidad de LIBRADAT': 'About LIBRADAT',
    'Asistente de LIBRADAT': 'LIBRADAT setup assistant', 'Cerrar LIBRADAT': 'Exit LIBRADAT',
    'ℹ️   Identidad de LIBRADAT': 'ℹ️   About LIBRADAT',
    'Identidad de libradat': 'About LIBRADAT',
    'Acerca de Libradat': 'About LIBRADAT', 'Sistema': 'System',
    'Aplicación': 'Application', 'Institución': 'Institution',
    'Desarrolladores': 'Credits', 'Sistema operativo': 'Operating system',
    'Arquitectura': 'Architecture', 'Fecha del sistema': 'System date',
    'Versión': 'Version', 'Plantel': 'Campus', 'Nombre completo': 'Full name',
    'Desarrollo': 'Project', 'Contacto': 'Contact', 'Desarrollado por': 'Developed by',
    'Catálogo': 'Catalog', 'Explorar': 'Discover', 'Lectores': 'Readers',
    'Equipo': 'Staff', 'Por devolver': 'Due soon', 'Nuevo préstamo': 'New loan',
    'Registrar devolución': 'Check in', 'Pulso del acervo': 'Collection activity',
    'Tendencias': 'Trends', 'Aportaciones': 'Contributions',
    'ACERVO  /  COLECCIÓN': 'COLLECTION  /  CATALOG',
    'ACERVO  /  DESCUBRIMIENTO': 'COLLECTION  /  DISCOVERY',
    'COMUNIDAD  /  LECTORES': 'COMMUNITY  /  READERS',
    'COMUNIDAD  /  EQUIPO': 'COMMUNITY  /  STAFF',
    'CIRCULACIÓN  /  SEGUIMIENTO': 'CIRCULATION  /  FOLLOW-UP',
    'CIRCULACIÓN  /  PRÉSTAMOS': 'CIRCULATION  /  LOANS',
    'CIRCULACIÓN  /  DEVOLUCIONES': 'CIRCULATION  /  RETURNS',
    'ANÁLISIS  /  ACTIVIDAD': 'INSIGHTS  /  ACTIVITY',
    'ANÁLISIS  /  TENDENCIAS': 'INSIGHTS  /  TRENDS',
    'ACERVO  /  APORTACIONES': 'COLLECTION  /  CONTRIBUTIONS',
    'ESPACIO  /  LIBRADAT': 'LIBRADAT WORKSPACE',
    'LIBRADAT · Borrar datos': 'LIBRADAT · Delete data',
    'Administración de Usuarios - Libradat': 'User Administration — LIBRADAT',
    '👑 SUPERADMIN - Administración Total del Sistema': '👑 SUPER ADMIN — Full System Administration',
    'SUPERADMIN - Administración Total del Sistema': 'SUPER ADMIN — Full System Administration',
    '👑 SuperAdmin': '👑 Super Admin', '⚙️ Admin': '⚙️ Administrator', '👤 Usuario': '👤 User',
    '⛔ Bloqueado': '⛔ Locked', '🔑 Cambiar contraseña': '🔑 Change password',
    '✅ Activo': '✅ Active',
    '⚠  BORRAR DATOS': '⚠  DELETE DATA',
    'Elige qué conjuntos de datos deseas borrar': 'Choose which data sets to delete',
    'Los elementos seleccionados se eliminarán de forma permanente. Los demás conjuntos de datos y la configuración de LIBRADAT no se modificarán.':
        'Selected items will be permanently deleted. Other data sets and LIBRADAT settings will not be changed.',
    'Acervo': 'Collection', 'Quita todos los títulos y ejemplares registrados': 'Removes all registered titles and copies',
    'Lectores': 'Readers', 'Quita todos los registros de lectores': 'Removes all reader records',
    'Equipo': 'Staff', 'Quita todos los registros del personal': 'Removes all staff records',
    'Préstamos': 'Loans', 'Quita los préstamos activos y su historial': 'Removes active loans and their history',
    'Seleccionar todos': 'Select all', 'Limpiar selección': 'Clear selection',
    'Para confirmar, escribe exactamente:\n"BORRAR DATOS"': 'To confirm, type exactly:\n"DELETE DATA"',
    '🗑  BORRAR PERMANENTEMENTE': '🗑  DELETE PERMANENTLY',
    'Cancelar (recomendado)': 'Cancel (recommended)',
    'Última advertencia': 'Final confirmation', 'Listo': 'Done',
    'Los datos seleccionados fueron eliminados.': 'The selected data was deleted.',
    'No se pudo completar el reinicio.': 'The data reset could not be completed.',
    'Falta información': 'Information required', 'Cancelar': 'Cancel', 'Aceptar': 'OK',
    'Agregar': 'Add', 'Actualizar': 'Update', 'Eliminar': 'Delete', 'Guardar': 'Save',
    'Limpiar': 'Clear', 'Buscar': 'Search', 'Filtrar': 'Filter', 'Mostrar': 'Show',
    'Verificar': 'Verify', 'Seleccionar': 'Select', 'Seleccionar todos': 'Select all',
    'Desmarcar todos': 'Deselect all', 'Marcar todos': 'Select all',
    'No': 'No', 'Sí': 'Yes', 'General': 'General', 'Cada': 'Every',
    'Cerrar ventana': 'Close window', 'Confirmar': 'Confirm', 'Continuar': 'Continue',
    'Nombre:': 'Name:', 'Título:': 'Title:', 'Autor:': 'Author:',
    'Autor': 'Author', 'Editorial:': 'Publisher:', 'ISBN:': 'ISBN:',
    'Año:': 'Year:', 'Año Impresión:': 'Print year:', 'Páginas:': 'Pages:',
    'Tamaño:': 'Size:', 'Código Dewey:': 'Dewey code:',
    'Buscar:': 'Search:', 'Buscar por:': 'Search by:', 'Buscar en:': 'Search in:',
    'Buscar / Filtrar': 'Search / Filter', '🔎 Buscar:': '🔎 Search:',
    '🔍 Buscar:': '🔍 Search:', '🔍  Buscar / Filtrar Libros': '🔍  Search / Filter Books',
    'Registro de Libros': 'Book Catalog', 'Búsqueda': 'Search',
    'Registro de Alumnos': 'Reader Records', 'Registro de Personal': 'Staff Records',
    'Crear Préstamo': 'Create Loan', 'Gestionar Devolución': 'Process Return',
    'Reporte Deudores': 'Overdue Loans', 'Reporte Mensual de Libros': 'Monthly Book Report',
    'Reportes Periódicos': 'Periodic Reports', 'Reporte Donación': 'Contribution Report',
    'Buscar (nombre/título/ISBN):': 'Search (name/title/ISBN):',
    'Buscar Alumno': 'Find Reader', 'Seleccionar Alumno': 'Select Reader',
    'Seleccionar Libro': 'Select Book', 'Seleccionar Personal': 'Select Staff',
    'Seleccionar Usuario': 'Select User', 'Usuario:': 'User:', 'Nombre de usuario:': 'Username:',
    'Contraseña:': 'Password:', 'Confirmar contraseña:': 'Confirm password:',
    'Nueva contraseña': 'New password', 'Confirmar nueva contraseña': 'Confirm new password',
    'Nuevo nombre de usuario': 'New username', 'Nuevo rol:': 'New role:',
    'Rol del usuario': 'User role', 'Cambiar Rol': 'Change Role',
    'Agregar/Editar Libro': 'Add/Edit Book', 'Agregar/Editar Alumno': 'Add/Edit Reader',
    'Agregar/Editar Personal': 'Add/Edit Staff', 'Agregar/Editar': 'Add/Edit',
    'Nombre del Alumno:': 'Reader name:', 'Carrera:': 'Program:', 'Grado:': 'Grade:',
    'Grupo:': 'Group:', 'Grado y Grupo:': 'Grade and Group:', 'Generación:': 'Cohort:',
    'Sexo:': 'Gender:', 'Puesto:': 'Position:', 'RFC:': 'Tax ID:',
    'N° Control:': 'Student ID:', 'Tipo de usuario:': 'User type:',
    'Tipo de préstamo:': 'Loan type:', 'Tipo de adquisición:': 'Acquisition type:',
    'Devolución': 'Return', '¿Confirmar la devolución?': 'Confirm this return?',
    'Realizar Préstamo': 'Create Loan', 'Nuevo Préstamo': 'New Loan',
    'Préstamos Activos': 'Active Loans', 'Haz doble clic en un préstamo para devolverlo inmediatamente.':
        'Double-click a loan to check it in immediately.',
    '✅  Confirmar devolución': '✅  Confirm return',
    '✅  Devolver ahora': '✅  Check in now', '✅ PRÉSTAMO REGISTRADO': '✅ LOAN RECORDED',
    'Límite de Inventario': 'Collection Limit', 'Límite de ejemplares': 'Copy limit',
    'Local': 'This computer', 'Nube': 'Cloud', 'Ambos': 'Both destinations',
    'Imágenes': 'Images', 'Todos los archivos': 'All files',
    '0 = sin tope': '0 = no limit', 'Cantidad fija de ejemplares:': 'Fixed number of copies:',
    'Variable (sin límite)': 'Variable (no limit)', 'Buscar / Filtrar Libros': 'Search / Filter Books',
    'Agregar/Editar Libro': 'Add/Edit Book', 'N° Libro (auto):': 'Book No. (auto):',
    'Ejemplares (total):': 'Copies (total):', 'Última adquisición registrada: —': 'Last acquisition recorded: —',
    'Adquisición:': 'Acquisition:', 'Nueva adquisición:': 'New acquisition:',
    'Tipo de recibo:': 'Receipt type:', 'Datos para el recibo (se imprimirán en el PDF)':
        'Receipt details (printed on the PDF)',
    '📄 Generar PDF del recibo': '📄 Generate receipt PDF',
    '📄 Historial de recibos de Donación / Subsidio': '📄 Contribution / Grant Receipt History',
    'Donantes agregados (opcional — para donación entre varios alumnos):':
        'Contributors (optional — for contributions from multiple readers):',
    '🗂️ Respaldo automático de reportes': '🗂️ Automatic report backups',
    '💾 Gestor de Respaldos Automáticos': '💾 Automatic Backup Manager',
    'Guardar configuración': 'Save settings', 'Guardar cambios': 'Save changes',
    'Activar respaldo automático de reportes': 'Enable automatic report backups',
    '¿Dónde guardar los respaldos automáticos?': 'Where should automatic backups be saved?',
    'Almacenamiento y respaldo automático': 'Storage and automatic backups',
    'Carpetas por categoría': 'Folders by category', 'Horario': 'Schedule',
    'Diario a las': 'Daily at', 'horas': 'hours', 'Guardar en:': 'Save to:',
    'Local:': 'Local:', 'Nube:': 'Cloud:', 'Ejecutar ahora': 'Run now',
    '▶️ Generar y respaldar todo ahora': '▶️ Generate and back up everything now',
    '☁️ Config. Nube': '☁️ Cloud settings', '☁️ Elegir en Drive...': '☁️ Choose in Drive…',
    '☁️ Respaldo Seguro en la Nube': '☁️ Secure Cloud Backup',
    '☁️ Subiendo respaldos a Google Drive': '☁️ Uploading backups to Google Drive',
    '📁 Abrir Carpeta': '📁 Open Folder', '📂 Abrir PDF seleccionado': '📂 Open selected PDF',
    '🔌 Desconectar': '🔌 Disconnect', '🔗 Conectar cuenta de Google': '🔗 Connect Google account',
    '🔗 Conectar Google Drive ahora': '🔗 Connect Google Drive now',
    'Subir reportes': 'Upload reports', 'Recordatorio de \'Subir reportes\' al salir':
        '“Upload reports” reminder on exit',
    '¿Deseas subir los reportes a la nube antes de salir?\n\n(Esto puede tardar unos segundos según tu conexión)':
        'Would you like to upload reports to the cloud before exiting?\n\n(This may take a few seconds depending on your connection)',
    'Se recomienda conectar una cuenta de Google Drive': 'Connecting a Google Drive account is recommended',
    '01  IDENTIDAD   ·   02  INVENTARIO   ·   03  RESPALDOS': '01  IDENTITY   ·   02  COLLECTION   ·   03  BACKUPS',
    'Tu biblioteca, lista para empezar': 'Your library is ready to set up',
    'Personaliza los datos y define cómo quieres organizar el acervo.':
        'Set your library details and choose how to organize the collection.',
    'Identidad': 'Identity', 'Nombre de biblioteca': 'Library name',
    'Institución (corto)': 'Institution (short name)', 'Institución (completo)': 'Institution (full name)',
    'Ej. Biblioteca Central': 'e.g. Central Library', 'Ej. Campus Norte': 'e.g. North Campus',
    'Nombre oficial de la institución': 'Official institution name',
    'Control del acervo': 'Collection controls',
    'Puedes cambiar esta política después desde Opciones.': 'You can change this policy later in Settings.',
    'Límite de ejemplares': 'Copy limit', 'Respaldo automático': 'Automatic backup',
    'Guardar respaldos en': 'Save backups to',
    'Local · En la nube · En ambos destinos (requiere conectar Drive para nube).':
        'Local · Cloud · Both destinations (connect Drive to use cloud storage).',
    'Imagen de marca': 'Brand images', 'Banner principal': 'Main banner',
    'Logo secundario': 'Secondary logo', 'Sin imagen': 'No image', 'Elegir…': 'Choose…',
    'CONFIGURACIÓN': 'SETUP', 'Un inicio limpio': 'A fresh start',
    'LIBRADAT creará los archivos de datos en este equipo al guardar. Después podrás importar tu catálogo desde Excel.':
        'LIBRADAT will create its data files on this computer when you save. You can import your catalog from Excel later.',
    '1  Identidad': '1  Identity', 'Nombre de la biblioteca y logotipos': 'Library name and logos',
    '2  Inventario': '2  Collection', 'Límite ajustable según el acervo': 'Adjustable collection limit',
    '3  Respaldo': '3  Backup', 'Destino local, nube o ambos': 'Local, cloud, or both destinations',
    '4  Seguridad': '4  Security', 'Crearás tu propio superadministrador': 'Create your own super administrator',
    'La configuración se puede modificar más adelante desde Opciones.': 'You can change these settings later.',
    'Guardar configuración y continuar  →': 'Save settings and continue  →',
    'Ahora no, configurar más tarde': 'Not now, set up later',
    'Continuar ▶': 'Continue ▶', 'Identificación:': 'Identification:',
    'CREAR USUARIO': 'CREATE USER', 'CREAR SUPERADMINISTRADOR': 'CREATE SUPER ADMINISTRATOR',
    '✅ CREAR SUPERADMINISTRADOR': '✅ CREATE SUPER ADMINISTRATOR',
    '⚠️ Este será el primer usuario con control total del sistema':
        '⚠️ This will be the first user with full system access',
    '🔐 Creación del SuperAdministrador': '🔐 Create the super administrator',
    '👤 Datos del Administrador': '👤 Administrator details',
    'Mín. 8 caracteres, 1 letra y 1 número': 'At least 8 characters, 1 letter, and 1 number',
    '🔑 Requisitos: mínimo 8 caracteres, 1 letra y 1 número': '🔑 Requirements: at least 8 characters, 1 letter, and 1 number',
    '🎲 Generar contraseña segura': '🎲 Generate a secure password',
    'Buscar / Filtrar': 'Search / Filter', 'Actualizar lista': 'Refresh list',
    '🔄 Actualizar lista': '🔄 Refresh list', '🔄 Actualizar Lista': '🔄 Refresh list',
    '📊 Exportar a Excel': '📊 Export to Excel', '📤 Exportar a Excel': '📤 Export to Excel',
    '📥 Exportar Excel': '📥 Export Excel', '📥 Exportar a Excel': '📥 Export to Excel',
    '📥 Importar libros desde Excel': '📥 Import books from Excel',
    '✅ Importar todo tal cual': '✅ Import everything as is', '✅ Importar libros': '✅ Import books',
    'Importar solo válidos': 'Import valid rows only',
    'Indica qué columna del Excel corresponde a cada campo. Título y Autor son obligatorios.':
        'Match each field to its Excel column. Title and Author are required.',
    'Sin duplicados detectados.': 'No duplicates found.',
    'Sin filas sin título detectadas.': 'No untitled rows found.',
    'Sin observaciones de formato.': 'No formatting issues found.',
    'Hoja:': 'Sheet:', 'Buscar en:': 'Search in:', 'Periodo:': 'Period:',
    'Mes:': 'Month:', 'Mes (1-12):': 'Month (1–12):', 'Mes/año fijo:': 'Fixed month/year:',
    'Reporte mensual de libros — período': 'Monthly book report — period',
    'Todas las adquisiciones': 'All acquisitions', 'Adquisiciones prestadas': 'Loaned acquisitions',
    'Adquisición a prestar:': 'Acquisition to loan:', 'Tipo de adquisición:': 'Acquisition type:',
    'Elige o crea, para cada tipo de reporte, la carpeta local y/o de Drive donde se guardará por separado.':
        'Choose a local and/or Drive folder for each report type.',
    'Automático (siempre el mes anterior al actual)': 'Automatic (always the previous month)',
    'Aplica al respaldo automático y a "Ejecutar ahora". La pestaña "Reporte Mensual de Libros" siempre deja elegir mes/año aparte.':
        'Applies to automatic backups and “Run now.” The “Monthly Book Report” tab always lets you choose a separate month and year.',
    'Fijo': 'Fixed', 'Variable': 'Variable', 'General': 'General',
    '¿Confirmar la devolución?': 'Confirm this return?', 'Verificar un número': 'Verify a number',
    'Ingresa el número de matrícula del alumno para confirmar:': 'Enter the reader ID to confirm:',
    'Selecciona una carrera:': 'Select a program:',
    'Selecciona uno o varios grados/grupos (Ctrl+clic o Shift+clic para varios).':
        'Select one or more grades/groups (Ctrl-click or Shift-click for multiple selections).',
    'Grados y grupos detectados automáticamente entre los alumnos registrados.':
        'Grades and groups detected automatically from registered readers.',
    'Selecciona uno para eliminarlo o cambiarlo rápidamente.': 'Select one to delete or edit it quickly.',
    'Donantes agregados (opcional — para donación entre varios alumnos):': 'Contributors (optional — for a group contribution):',
    'Marcar todos': 'Select all', '☐ Deseleccionar todo': '☐ Deselect all',
    'Desmarcar todos': 'Deselect all', '🧹 Vaciar lista': '🧹 Clear list',
    '🗑 Quitar seleccionado': '🗑 Remove selected', '🗑️ Eliminar': '🗑️ Delete',
    '🗑️ Dar de baja seleccionados': '🗑️ Remove selected', '✖ Cancelar': '✖ Cancel',
    '✖ Cerrar': '✖ Close', '❌ Cerrar': '❌ Close', '👁': '👁', '☰': '☰',
    'Selecciona un usuario': 'Select a user', 'Ningún usuario seleccionado': 'No user selected',
    'Ningún libro seleccionado': 'No book selected',
    'Gestión bibliotecaria': 'Library management',
    'Biblioteca digital': 'Digital library',
    '(1 por ejemplar, separados por coma: 1234, 1235)': '(1 per copy, comma-separated: 1234, 1235)',
    '(deja vacío y usa "+1 Grado" para avanzar automáticamente)': '(leave blank and use “+1 Grade” to advance automatically)',
    '(ej. M35)': '(e.g. M35)', '/': '/', ':': ':',
    'Cambiar': 'Change', 'Cargar seleccionado': 'Load selected',
    'Confirmar contraseña': 'Confirm password',
    'Conservar estas filas al importar (se guardarán con título vacío)': 'Keep these rows during import (they will be saved with an empty title)',
    'Conservar los últimos': 'Keep the most recent',
    'Días: domicilio(3), especial(7), otros(1)': 'Days: standard (3), special (7), other (1)',
    'Este libro tiene varias adquisiciones. Selecciona la que quieres reemplazar.': 'This book has multiple acquisitions. Select the one you want to replace.',
    'Esto permite confirmar el respaldo automático de la base de datos en la nube de manera segura, evitando la pérdida de información ante fallas del equipo.': 'This safely backs up the database to the cloud and helps prevent data loss if the computer fails.',
    'Filtrar:': 'Filter:',
    'Grados y grupos detectados automáticamente entre los alumnos registrados.\nSelecciona uno para eliminarlo o cambiarlo rápidamente.': 'Grades and groups detected from registered readers.\nSelect one to quickly edit or remove it.',
    'Guardando datos antes de salir...': 'Saving data before exit…',
    'Letra y Número Autor:': 'Author Cutter:',
    'Marca los números de adquisición que se incluirán en este recibo. La cantidad de ejemplares se ajusta automáticamente.': 'Select the acquisition numbers to include on this receipt. The copy count updates automatically.',
    "Modo 'Fijo': el acervo tiene una cantidad máxima de ejemplares definida.\nAl superarla en una alta, edición o importación, el sistema SOLO advierte y sugiere qué libro antiguo (por año de impresión) podría sustituirse; nunca bloquea la operación.\n\nModo 'Variable': no se aplica ningún límite.": "Fixed mode: the collection has a maximum number of copies.\nIf an add, edit, or import exceeds it, LIBRADAT warns you and suggests an older title to replace; it never blocks the operation.\n\nVariable mode: no limit is applied.",
    'No volver a preguntarme esto': 'Do not ask me again',
    'No volver a recordarme esto': 'Do not remind me again',
    'No. de adquisición:': 'Acquisition No.:',
    "Nota: si eliges 'Solo Nube' o 'Ambos' sin tener Google Drive\nconectado, los respaldos programados se conservan localmente\nhasta que vuelvas a conectar la cuenta.": 'Note: if you choose “Cloud only” or “Both” without a connected Google Drive account, scheduled backups stay on this computer until you reconnect.',
    'Nueva contraseña (vacío = no cambiar)': 'New password (leave blank to keep current)',
    'Nuevo grado manual (opcional):': 'New grade (optional):',
    'Nuevo grado:': 'New grade:', 'Nuevo grupo:': 'New group:',
    'Números en uso actualmente': 'Numbers currently in use',
    'Organiza tu acervo.\nConecta a tu comunidad.': 'Organize your collection.\nConnect with your community.',
    'Personal identificado:': 'Staff member:',
    'Puedes importar todos los libros tal cual (incluidos los que tienen observaciones), importar solo los que cumplen el formato, o cancelar la importación. Las filas sin título se incluirán solo si lo indicas en la pestaña correspondiente.': 'Import all books as they are (including rows with issues), import only valid rows, or cancel. Rows without a title are included only when selected on the corresponding tab.',
    'Reemplazar': 'Replace', 'Importar': 'Import', 'Exportar': 'Export',
    'Total de títulos:': 'Total titles:', 'Total de libros:': 'Total books:',
    'Total en préstamo:': 'Currently on loan:', 'Disponibles': 'Available',
    'Estado': 'Status', 'Autor': 'Author', 'Título': 'Title', 'Ejemplares': 'Copies',
    'Adquisición': 'Acquisition', 'Año': 'Year', 'Editorial': 'Publisher',
    'Código Dewey': 'Dewey code', 'N° Libro': 'Book No.', 'N° Libro (auto):': 'Book No. (auto):',
    'ISBN': 'ISBN', 'Páginas': 'Pages', 'Buscar por': 'Search by', 'Buscar en': 'Search in',
    'Todos': 'All', 'Título': 'Title', 'Nombre': 'Name', 'Autor': 'Author',
    'Alumno': 'Reader', 'Personal': 'Staff', 'Préstamo': 'Loan', 'Devolución': 'Return',
    'Biblioteca digital ·': 'Digital library ·',
    'Acceso Denegado': 'Access denied', 'No tienes permisos': 'You do not have permission',
    'Se requieren permisos de administrador': 'Administrator permission is required',
    'Error': 'Error', 'Éxito': 'Success', 'Advertencia': 'Warning',
    'No se pudo guardar': 'Could not save',
    'Crear': 'Create', 'Nombre de la nueva carpeta:': 'New folder name:',
    '✅ Usar esta carpeta': '✅ Use this folder', '⬆️ Subir un nivel': '⬆️ Go up one level',
    '📁 Explorador de Google Drive': '📁 Google Drive browser',
    '📂 Nueva carpeta': '📂 New folder',
    '📥 Importar libros desde este Excel': '📥 Import books from this Excel file',
    '🔄 Actualizar': '🔄 Refresh', '›': '›',
    'Administrar': 'Administration', 'Edición': 'Edit mode', 'Respaldos': 'Backups',
    'Solo consulta': 'View only', 'Modo Edición': 'Edit mode', 'Buscar': 'Search',
    'Libradat': 'LIBRADAT', 'GESTIÓN BIBLIOTECARIA': 'LIBRARY MANAGEMENT',
    'Personal del Plantel': 'Staff member', 'domicilio': 'Take home',
    'sala': 'Reading room', 'fotocopiado': 'Photocopy', 'salón': 'Classroom',
    'especial': 'Special', 'Matrícula (Alumno)': 'Reader ID', 'RFC (Personal)': 'Staff tax ID',
    '1.er periodo (Ene – Jun)': 'Term 1 (Jan – Jun)',
    '2.º periodo (Jul – Dic)': 'Term 2 (Jul – Dec)',
    'Enero': 'January', 'Febrero': 'February', 'Marzo': 'March', 'Abril': 'April',
    'Mayo': 'May', 'Junio': 'June', 'Julio': 'July', 'Agosto': 'August',
    'Septiembre': 'September', 'Octubre': 'October', 'Noviembre': 'November',
    'Diciembre': 'December',
    'Subsidio Federal': 'Federal grant', 'Donación (Alumno)': 'Reader contribution',
    'Donación (Empresa/Persona)': 'Organization/individual contribution',
    'Nombre de la biblioteca': 'Library name', 'Usuarios del Sistema': 'System users',
    '📋 Usuarios del Sistema': '📋 System users', 'Cambiar Rol': 'Change role',
    '🔐 Activar Modo Edición': '🔐 Enable edit mode', '🔐 Modo Edición': '🔐 Edit mode',
    '📋 Registro de Cambios/Intentos': '📋 Activity log',
    '🎓 Gestionar Carreras': '🎓 Manage academic programs',
    '📄 Reporte de Donación/Subsidio': '📄 Contribution / Grant Report',
    'Donación': 'Contribution', 'Subsidio': 'Grant', 'Alumno': 'Reader',
    'Alumnos': 'Readers', 'Personal Administrativo': 'Staff',
    'Crear Nuevo Usuario': 'Create user', '🔢 Números de Adquisición': '🔢 Acquisition numbers',
    'Números de Adquisición': 'Acquisition numbers',
    '📦 Elegir ejemplar/adquisición': '📦 Choose copy/acquisition',
    '📦 Elegir ejemplares / adquisiciones': '📦 Choose copies / acquisitions',
    'Última adquisición registrada: —': 'Last acquisition recorded: —',
    'No volver a preguntarme esto': 'Do not ask me again',
    'No volver a recordarme esto': 'Do not remind me again',
    '¿Dónde guardar los respaldos automáticos?': 'Where should automatic backups be saved?',
    'Selecciona uno o varios grados/grupos (Ctrl+clic o Shift+clic para varios).\n"+1 Grado" sube el número de grado de TODOS los seleccionados sin tocar su letra (ej. 4°A y 4°B → 5°A y 5°B, cada uno conserva su letra).': 'Select one or more grades/groups (Ctrl-click or Shift-click for multiple selections).\n“+1 Grade” advances the selected grades without changing their group letter (e.g. 4A and 4B → 5A and 5B).',
    'archivo(s) por categoría': 'file(s) per category',
    '⚙️ Admin': '⚙️ Admin', '✅  PRÉSTAMO REGISTRADO': '✅  LOAN RECORDED',
    '✅ Aplicar': '✅ Apply', '✅ Cambiar': '✅ Change', '✅ Elegir': '✅ Choose',
    '✅ Seleccionar': '✅ Select', '✅ Seleccionar todo': '✅ Select all',
    '✏ Editar en formulario': '✏ Edit in form',
    '✏️ Aplicar grado manual (mantiene letra)': '✏️ Apply grade manually (keep group letter)',
    '✏️ Modificar': '✏ Edit', '✖ Limpiar': '✖ Clear', '✖ Limpiar filtro': '✖ Clear filter',
    '➕ Agregar': '➕ Add', '➕ Agregar a la lista': '➕ Add to list',
    '➕ Crear Nuevo Usuario': '➕ Create user', '⬆️ +1 Grado (mantiene letra)': '⬆️ +1 Grade (keep group letter)',
    '🎲 Generar Aleatoria': '🎲 Generate random', '👑 SuperAdmin': '👑 Super Admin',
    '👤 Buscar': '👤 Find', '👤 Seleccionar Alumno — haz doble clic o presiona Seleccionar': '👤 Select reader — double-click or press Select',
    '👤 Usuario': '👤 User', '💾 Guardar cambios': '💾 Save changes',
    '💾 Guardar configuración': '💾 Save settings', '💾 Guardar preferencia': '💾 Save preference',
    '📁 Elegir...': '📁 Choose…',
    '📄 Reporte de Donación de Acervo Bibliográfico / Subsidio Federal': '📄 Collection Contribution / Federal Grant Report',
    '📊 Generar': '📊 Generate', '📋 Gestionar Grupos': '📋 Manage groups',
    '📋 Respaldos disponibles:': '📋 Available backups:', '📋 TARJETA DE PRÉSTAMO': '📋 LOAN CARD',
    '📋 Ver Historial': '📋 View history', '📕 Registrar Devolución': '📕 Check in',
    '📥 Restaurar Seleccionado': '📥 Restore selected',
    '🔁 Cambiar / Reemplazar adquisición': '🔁 Change / Replace acquisition',
    '🔁 Elige la adquisición a cambiar': '🔁 Choose the acquisition to change',
    '🔁 Reemplazar adquisición': '🔁 Replace acquisition',
    '🔄 Cambio de Semestre': '🔄 Semester change', '🔄 Cambio de Semestre (masivo)': '🔄 Semester change (bulk)',
    '🔍  Verificar identidad para devolución': '🔍  Verify identity for check-in',
    '🔍 Buscar (donante, grado/grupo, carrera, generación):': '🔍 Search (contributor, grade/group, program, cohort):',
    '🔍 Buscar / Filtrar Libros': '🔍 Search / Filter Books', '🔍 Filtrar': '🔍 Filter',
    '🔔 Reactivar recordatorio': '🔔 Re-enable reminder',
    '🔢 Adquisiciones Disponibles': '🔢 Available acquisitions',
    '🔢 Adquisiciones del libro': '🔢 Book acquisitions', '🔴 Respaldar Ahora': '🔴 Back up now',
    '🛠️  Desarrollado por Graphexy Technologies México': '🛠️  Developed by Graphexy Technologies México',
    'Solo los administradores pueden editar registros.': 'Only administrators can edit records.',
    'Sistema Administrativo de Gestión Bibliotecaria (SAGB)': 'Library Management System',
    '⚙️ Configuración Inicial del Sistema': '⚙️ Initial system setup',
    'Panel de SuperAdministrador': 'Super Administrator Panel',
    'Control total del sistema - Gestión de todos los usuarios y roles': 'Full system control — manage all users and roles',
    'Administración de Usuarios': 'User Administration',
    'Gestiona usuarios del sistema (solo usuarios normales)': 'Manage system users (regular users only)',
    'Idioma': 'Language',
    'Administrador': 'Administrator', 'Superadministrador': 'Super administrator',
    'Usuario': 'User', 'Usuario:': 'User:', 'Administrador:': 'Administrator:',
    'Editar': 'Edit', 'Edición': 'Edit mode', 'Configuración': 'Settings',
    'Opciones': 'Settings', 'Biblioteca': 'Library', 'Biblioteca digital': 'Digital library',
    'Títulos': 'Titles', 'Libro': 'Book', 'Libros': 'Books', 'Reporte': 'Report',
    'Deudores': 'Overdue loans', 'Donación': 'Contribution', 'Donaciones': 'Contributions',
    'Personal': 'Staff', 'Alumnos': 'Readers', 'Carrera': 'Program',
    'Generación': 'Cohort', 'Grado': 'Grade', 'Grupo': 'Group',
    'Grado y Grupo': 'Grade and Group', 'Prestada a': 'Checked out to',
    'Tipo': 'Type', 'Vence': 'Due date', 'Letra y Número': 'Cutter number',
    'Fecha Creación': 'Created on',
    'Rol': 'Role', 'Contraseña': 'Password', 'Rol rápido': 'Quick role',
    'Desbloquear': 'Unlock',
    'Fila': 'Row', 'Problemas detectados': 'Issues found',
    'Fila del Excel sin título': 'Excel row without a title',
    'No. de adquisición': 'Acquisition No.',
    'Repetido en filas del Excel': 'Repeated in Excel rows',
    'Ya existe en la base de datos': 'Already in the database',
    'N° Control': 'Student ID', 'Grado/Grupo': 'Grade/Group',
    'Config. Nube': 'Cloud settings',
    '  Mapeo de columnas  ': '  Column mapping  ', '  Vista previa  ': '  Preview  ',
    '👨‍🎓 Registro de Alumnos': '👨‍🎓 Reader Records',
    '👔 Registro de Personal': '👔 Staff Records', '🔎 Búsqueda': '🔎 Search',
    '📋 Crear Préstamo': '📋 Create Loan', '📕 Gestionar Devolución': '📕 Process Return',
    '📊 Reporte Mensual de Libros': '📊 Monthly Book Report',
    '🗓️ Reportes Periódicos': '🗓️ Periodic Reports',
    'Préstamos cada 6 meses': 'Loans every six months',
    'Préstamos de libros por mes': 'Books loaned each month',
    'Deudores por mes': 'Overdue loans by month',
    'Reporte mensual de libros': 'Monthly book report',
    '⚠️ Reporte Deudores': '⚠️ Overdue Loans Report',
    '📄 Reporte Donación/Subsidio': '📄 Contribution / Grant Report',
    ' Registro de Libros': ' Book Catalog', '📚 Registro de Libros': '📚 Book Catalog',
}

# Complete the literal dialog catalog in one place. These are used by classic
# message boxes, whose titles and bodies are translated at display time.
TRANSLATIONS.update({
    'Acceso correcto. Abriendo tu espacio…': 'Access granted. Opening your workspace…',
    'Selecciona una cuenta para continuar.': 'Select an account to continue.',
    'Escribe tu contraseña.': 'Enter your password.',
    'La contraseña no coincide. Inténtalo otra vez.': 'The password does not match. Try again.',
    'Activa el Modo Edición para editar el libro en el formulario.': 'Enable Edit Mode to edit the book in the form.',
    'Alumno actualizado': 'Reader updated', 'Alumno agregado': 'Reader added', 'Alumno eliminado': 'Reader deleted',
    'Año y periodo deben ser válidos': 'Year and term must be valid.',
    'Conecta primero tu cuenta de Google Drive desde\n☰ Menú > Configurar Respaldo en la Nube.': 'Connect your Google Drive account first from\n☰ Menu > Configure cloud backups.',
    'Configuración de límite de inventario actualizada.': 'Collection limit settings updated.',
    'Configuración de respaldo de reportes guardada.': 'Report backup settings saved.',
    'Contraseña incorrecta': 'Incorrect password.',
    'Debes mapear al menos las columnas de Título y Autor.': 'Map at least the Title and Author columns.',
    'Devolución registrada correctamente.': 'Return recorded successfully.',
    'Ejemplares debe ser número': 'Copies must be a number.',
    'El RFC es obligatorio (se usa como identificador para eliminar al personal)': 'The tax ID is required; it is used to identify staff records for deletion.',
    'El archivo no se encuentra localmente y no fue posible localizarlo en Google Drive. Verifica la conexión a la nube.': 'The file is not available locally or in Google Drive. Check your cloud connection.',
    'El archivo no tiene filas con datos para importar.': 'The file has no data rows to import.',
    'El año debe ser un número válido': 'Enter a valid year.',
    'El límite debe ser un número entero igual o mayor que cero.': 'The limit must be a whole number greater than or equal to zero.',
    'El respaldo automático de reportes aún no está inicializado.': 'Automatic report backups have not been initialized.',
    'El archivo local de credenciales OAuth de Google no está configurado.': 'The local Google OAuth credentials file is not configured.',
    'Coloca un cliente OAuth de escritorio en los datos locales de LIBRADAT.': 'Place a Google desktop OAuth client file in LIBRADAT’s local data folder.',
    'Escriba/busque un nombre de donante, o agregue uno o varios a la lista de donantes.': 'Enter or search for a contributor, or add one or more contributors to the list.',
    'Escribe el nombre de la biblioteca para continuar.': 'Enter the library name to continue.',
    'Escribe el nuevo grado en el campo de arriba, o usa "+1 Grado"': 'Enter the new grade above or use “+1 Grade”.',
    'Escribe la nueva adquisición.': 'Enter the new acquisition number.',
    'Escribe o busca un nombre antes de agregarlo a la lista de donantes.': 'Enter or search for a name before adding it to the contributor list.',
    'Ese donante ya está en la lista.': 'That contributor is already on the list.',
    'Ese número no es válido o ya está en uso.': 'That number is invalid or already in use.',
    'Esta hoja no tiene datos.': 'This sheet has no data.',
    'Este es el último Administrador. ¿Estás seguro de eliminarlo?': 'This is the last administrator. Are you sure you want to delete this account?',
    'Este grupo ya no tiene alumnos.': 'This group has no readers.',
    "Este libro no tiene números de adquisición registrados.\nAgrégalos desde el formulario con 'Editar en formulario'.": "This book has no acquisition numbers.\nAdd them in the form using 'Edit in form'.",
    'Este libro tiene un solo número de adquisición/ejemplar; se incluirá completo en el recibo.': 'This book has only one acquisition number/copy; it will be included in full on the receipt.',
    'Este libro tiene varios números de adquisición: elige con cuál se hace el préstamo': 'This book has multiple acquisition numbers. Choose which copy to loan.',
    'Este registro no tiene RFC asignado. Actualízalo con su RFC antes de poder eliminarlo.': 'This record has no tax ID. Add the tax ID before deleting it.',
    'Estás a punto de quitarte tu propio rol de SuperAdmin.\n\nPerderás acceso a este panel de inmediato. ¿Continuar?': 'You are about to remove your own Super Admin role.\n\nYou will immediately lose access to this panel. Continue?',
    'Faltan las librerías de Google Drive en esta instalación.\nInstala: pip install google-auth-oauthlib google-api-python-client': 'Google Drive libraries are missing from this installation.\nInstall: pip install google-auth-oauthlib google-api-python-client',
    'Genere el reporte primero (y que tenga resultados) antes de exportar': 'Generate a report with results before exporting.',
    'Genere el reporte primero antes de exportar': 'Generate a report before exporting.',
    'Haz doble clic (o clic y luego este botón) sobre la fila del libro al que quieres elegir ejemplares/adquisiciones específicos.': 'Double-click a book row (or select it and click this button) to choose specific copies/acquisitions.',
    'Indica al menos grado o grupo': 'Enter at least a grade or group.',
    'Ingresa una cantidad fija válida (entero mayor a 0)': 'Enter a valid fixed amount (a whole number greater than 0).',
    'Ingrese un nombre de usuario': 'Enter a username.', 'Ingrese una contraseña': 'Enter a password.',
    'La sesión cerró por inactividad.\nInicie sesión de nuevo.': 'Your session ended due to inactivity.\nSign in again.',
    'Las contraseñas no coinciden': 'The passwords do not match.',
    'Libro actualizado. La numeración se recalculó automáticamente.': 'Book updated. Its number was recalculated automatically.',
    'Libro agregado. El número de libro se asignó automáticamente según Código Dewey y Año.': 'Book added. Its number was assigned automatically from its Dewey code and year.',
    'Libro eliminado. La numeración se recalculó automáticamente.': 'Book deleted. The remaining numbers were recalculated automatically.',
    'Marca (☑) el libro en la lista antes de elegir ejemplares específicos para el recibo.': 'Select the book in the list before choosing specific copies for the receipt.',
    "Marca al menos un número de adquisición/ejemplar, o usa 'Marcar todos' si quieres incluir el libro completo en el recibo.": "Select at least one acquisition number/copy, or use 'Select all' to include the entire book on the receipt.",
    'Mes (1-12) y año deben ser números válidos': 'Enter a valid month (1–12) and year.',
    'Mes y año deben ser válidos': 'Month and year must be valid.',
    'Modo de solo lectura activado': 'View-only mode enabled.',
    'No hay alumnos con grado/grupo asignado todavía.': 'No readers have a grade/group assigned yet.',
    'No hay deudores para exportar. Actualice la lista primero.': 'There are no overdue loans to export. Refresh the list first.',
    'No hay préstamos activos para exportar.': 'There are no active loans to export.',
    'No hay una cuenta de Google Drive conectada todavía.\n\nPuedes guardar esta preferencia igual; los respaldos se quedarán en espera local hasta que conectes la cuenta. ¿Guardar de todas formas?': 'No Google Drive account is connected yet.\n\nYou can still save this preference; backups will remain on this computer until you connect an account. Save anyway?',
    'No puedes cambiar el rol del último SuperAdministrador': 'You cannot change the role of the last Super Administrator.',
    'No se encontró el libro.': 'Book not found.',
    'No se encontró el registro en su pestaña (¿fue eliminado?).': 'The record was not found in its tab. Was it deleted?',
    'No se encontró la base de datos de la aplicación.': 'The application database was not found.',
    'No se importaron alumnos': 'No readers were imported.', 'No se importaron registros': 'No records were imported.',
    'No se pudo actualizar': 'Could not update.', 'No se pudo agregar': 'Could not add.',
    'No se pudo crear el respaldo.': 'Could not create the backup.', 'No se pudo identificar el libro': 'Could not identify the book.',
    'No se realizaron cambios': 'No changes were made.', 'No se seleccionó ningún cambio': 'No changes were selected.',
    'No tienes permisos de administrador': 'You do not have administrator permissions.',
    'Nombre obligatorio': 'Name is required.', 'N° Control y Nombre obligatorios': 'Student ID and name are required.',
    'Para cambiar una adquisición necesitas ser administrador y tener activado el Modo Edición.': 'You must be an administrator with Edit Mode enabled to change an acquisition number.',
    'Para editar necesitas activar el Modo Edición.\n\n¿Activarlo ahora? (después vuelve a hacer doble clic en la fila)': 'Enable Edit Mode to make changes.\n\nEnable it now? Then double-click the row again.',
    'Personal actualizado': 'Staff record updated', 'Personal agregado': 'Staff record added', 'Personal eliminado': 'Staff record deleted',
    'Preferencia de respaldo actualizada.': 'Backup preference updated.',
    'Primero seleccione un libro': 'Select a book first.', 'Primero seleccione un usuario': 'Select a user first.',
    'Respaldo manual creado exitosamente.': 'Manual backup created successfully.',
    'Se te volverá a preguntar antes de salir.': 'You will be asked again before signing out.',
    'Selecciona al menos un grado/grupo de la lista': 'Select at least one grade/group from the list.',
    'Selecciona en la tabla el donante que quieres quitar de la lista.': 'Select the contributor you want to remove from the list.',
    'Selecciona la adquisición que deseas cambiar.': 'Select the acquisition number you want to change.',
    'Selecciona un alumno de la tabla.': 'Select a reader from the table.',
    'Selecciona un grado y grupo de la lista': 'Select a grade and group from the list.',
    'Selecciona un préstamo de la lista.': 'Select a loan from the list.', 'Selecciona un recibo de la tabla.': 'Select a receipt from the table.',
    'Selecciona una carrera para eliminar': 'Select a program to delete.', 'Selecciona una carrera para modificar': 'Select a program to edit.',
    'Selecciona una opción': 'Select an option.',
    'Seleccione al menos un libro para incluir en el recibo.': 'Select at least one book to include on the receipt.',
    'Seleccione el tipo de recibo: Donación (Alumno), Donación (Empresa/Persona) o Subsidio Federal.': 'Select the receipt type: reader contribution, organization/individual contribution, or federal grant.',
    'Seleccione un alumno': 'Select a reader.', 'Seleccione un libro': 'Select a book.', 'Seleccione un personal': 'Select a staff member.',
    'Seleccione un respaldo para restaurar': 'Select a backup to restore.', 'Seleccione un tipo de usuario': 'Select a user type.',
    'Seleccione un trabajador': 'Select a staff member.', 'Seleccione un usuario': 'Select a user.',
    'Seleccione un usuario para editar': 'Select a user to edit.', 'Seleccione un usuario primero.': 'Select a user first.',
    'Solo el SuperAdmin puede cambiar roles': 'Only the Super Admin can change roles.',
    'Tiene préstamos activos': 'This record has active loans.', 'Todos los préstamos han sido devueltos.': 'All loans have been returned.',
    'Título obligatorio': 'Title is required.', 'Usuario actualizado correctamente': 'User updated successfully.',
    'Ya existe un SuperAdmin. ¿Estás seguro de crear otro?': 'A Super Admin already exists. Are you sure you want to create another?',
    '¿Actualizar este alumno?': 'Update this reader?', '¿Actualizar este libro?': 'Update this book?', '¿Actualizar este personal?': 'Update this staff record?',
    '¿Agregar este alumno?': 'Add this reader?', '¿Agregar este libro?': 'Add this book?', '¿Agregar este personal?': 'Add this staff record?',
    '¿Desactivar modo edición?': 'Turn off Edit Mode?',
    '¿Deseas abrir el asistente de configuración?\nPodrás cambiar nombres, imágenes e icono.\n\nLa sesión actual se cerrará temporalmente.': 'Open the setup assistant?\nYou can change names, images, and the app icon.\n\nYour current session will close temporarily.',
    '¿Desvincular la cuenta de Google Drive de este equipo?\n\nEsto también revocará el acceso del lado de Google (no solo se borra localmente). Los respaldos ya subidos NO se borrarán de Drive, pero los próximos respaldos programados no podrán subirse hasta conectar de nuevo.': 'Unlink the Google Drive account from this computer?\n\nThis also revokes access on Google’s side. Existing Drive backups will not be deleted, but scheduled backups cannot upload until you reconnect.',
    '¿Eliminar este alumno?': 'Delete this reader?', '¿Eliminar este libro?': 'Delete this book?',
    '¿Está seguro de que desea cerrar sesión?': 'Are you sure you want to sign out?', '¿Quieres cerrar LIBRADAT ahora?': 'Do you want to close LIBRADAT now?',
    '¿Quitar a todos los donantes agregados a la lista?': 'Remove all contributors from the list?',
    '¿Realizar este préstamo?': 'Create this loan?',
    "¿También quieres subir este archivo a la carpeta de Google Drive configurada para 'Préstamos activos'?": "Would you also like to upload this file to the Google Drive folder configured for 'Active loans'?",
    "¿También quieres subir este inventario a la carpeta de Google Drive configurada para 'Inventario (exportación manual)'?": "Would you also like to upload this inventory to the Google Drive folder configured for 'Inventory (manual export)'?",
    "¿También quieres subir este reporte a la carpeta de Google Drive configurada para 'Reporte mensual de libros'\n(☰ Menú > Respaldo automático de reportes)?": "Would you also like to upload this report to the Google Drive folder configured for 'Monthly book report'\n(☰ Menu > Automatic report backups)?",
    '✏️ Modo de edición activado': '✏️ Edit Mode enabled',
    # Dialog titles
    'Adquisición(es) repetida(s)': 'Duplicate acquisition number(s)', 'Alertas del sistema': 'System alerts',
    'Aviso': 'Notice', 'Año de impresión inválido': 'Invalid print year', 'Cerrar Sesión': 'Sign out',
    'Confirmar Baja Masiva': 'Confirm bulk removal', 'Confirmar Cambio de Semestre': 'Confirm term change',
    'Confirmar cambio': 'Confirm change', 'Confirmar eliminación': 'Confirm deletion', 'Confirmar exportación': 'Confirm export',
    'Confirmar importación': 'Confirm import', 'Confirmar importación de préstamos': 'Confirm loan import',
    'Confirmar restauración': 'Confirm restore', 'Cuenta desbloqueada': 'Account unlocked', 'Código Dewey inválido': 'Invalid Dewey code',
    'Desbloquear cuenta': 'Unlock account', 'Desconectado': 'Disconnected', 'Desconectado con aviso': 'Disconnected with warning',
    'Desconectar': 'Disconnect', 'Detalles': 'Details', 'Detalles de importación': 'Import details', 'Donante requerido': 'Contributor required',
    'Ejemplar prestado': 'Copy is checked out', 'Ejemplares vs. Adquisición': 'Copies vs. acquisitions', 'Error de conexión': 'Connection error',
    'Falta el número': 'Number required', 'Faltan campos obligatorios': 'Required fields are missing', 'Google Drive': 'Google Drive',
    'Grados no numéricos': 'Non-numeric grades', 'Guardado': 'Saved', 'Hoja vacía': 'Empty sheet',
    'Importación completada': 'Import complete', 'Importación terminada': 'Import finished', 'Info': 'Information',
    'Letra Autor inválida': 'Invalid author cutter letter', 'Límite de inventario alcanzado': 'Collection limit reached',
    'Límite no válido': 'Invalid limit', 'Modo Lectura': 'View-only mode', 'Modo lectura': 'View-only mode',
    'Nada que importar': 'Nothing to import', 'No disponible': 'Unavailable', 'No encontrado': 'Not found',
    'No se pudo copiar la imagen': 'Could not copy image', 'No se pudo eliminar': 'Could not delete',
    'No se pudo iniciar Libradat': 'Could not start LIBRADAT', 'No se puede usar': 'Cannot use this value',
    'Nombre requerido': 'Name required', 'Número Autor inválido': 'Invalid author cutter number', 'Ocurrió un error': 'An error occurred',
    'Reconfigurar sistema': 'Reconfigure system', 'Recordatorio reactivado': 'Reminder re-enabled', 'Resultado': 'Result',
    'Salir de LIBRADAT': 'Exit LIBRADAT', 'Selecciona primero el libro': 'Select the book first.', 'Sesión expirada': 'Session expired',
    'Sin adquisiciones': 'No acquisitions', 'Sin alumnos': 'No readers', 'Sin cambios': 'No changes', 'Sin conexión': 'No connection',
    'Sin conexión a Drive': 'Not connected to Drive', 'Sin datos': 'No data', 'Sin ejemplares marcados': 'No copies selected',
    'Sin grupos': 'No groups', 'Sin permiso': 'Permission denied', 'Sin préstamos': 'No loans', 'Sin selección': 'No selection',
    'Sin variantes': 'No variants', 'Tipo requerido': 'Type required', 'Vaciar lista': 'Clear list', 'Vacío': 'Empty',
    'Ya agregado': 'Already added', 'Última confirmación': 'Final confirmation',
})

_COLOR_MAP = {
    '#8a2638': '#1746A2', '#d4a5ac': '#DBE7FF', '#4a1420': '#1746A2',
    '#c9909a': '#5F91ED', '#7f8c8d': '#66758D', '#95a5a6': '#53627A',
    '#27ae60': '#1746A2', '#2ecc71': '#2563C2', '#2980b9': '#1746A2',
    '#3498db': '#2563C2', '#2c83c4': '#1746A2', '#1f6493': '#102B63',
    '#c0392b': '#C74444', '#922b21': '#9D3030', '#e67e22': '#2E5AAC',
    '#ca6510': '#1746A2', '#d9c2c8': '#DCE5F4',
    '#1a5276': '#1746A2', '#2471a3': '#2563C2', '#d35400': '#2563C2',
    '#9b59b6': '#2563C2', '#8e44ad': '#1746A2', '#1f618d': '#2563C2',
    '#1f6391': '#2563C2', '#229954': '#2563C2', '#e74c3c': '#C74444',
    '#e8daf0': '#EAF0FF',
    '#f5f5f5': '#F3F6FC', '#f0f0f0': '#F3F6FC', '#fafafa': '#F3F6FC',
    '#f0f8ff': '#EAF0FF', '#fff8f0': '#EAF0FF', '#e8daf0': '#EAF0FF',
}


def set_language(language: str) -> str:
    global LANGUAGE
    LANGUAGE = 'en' if str(language).lower().startswith('en') else 'es'
    return LANGUAGE


def get_language() -> str:
    return LANGUAGE


def _translate_dynamic_message(value):
    """Translate common parameterized confirmations without altering values."""
    rules = (
        (r"¿Eliminar al usuario '(.+)'\?", lambda m: f"Delete user '{m[1]}'?"),
        (r"¿Desbloquear la cuenta de '(.+)'\?\n\nEl usuario deberá establecer una nueva contraseña al ingresar\.",
         lambda m: f"Unlock the account for '{m[1]}'?\n\nThe user will be asked to set a new password at sign-in."),
        (r"Contraseña cambiada para '(.+)'\n\nNueva contraseña: (.+)",
         lambda m: f"Password changed for '{m[1]}'\n\nNew password: {m[2]}"),
        (r"Usuario '(.+)' creado correctamente\.\n\nRol: (.+)\nContraseña: (.+)",
         lambda m: f"User '{m[1]}' created successfully.\n\nRole: {m[2]}\nPassword: {m[3]}"),
        (r"✅ '(.+)' ha sido desbloqueado\.\n\nSe le pedirá establecer una nueva contraseña al iniciar sesión\.",
         lambda m: f"✅ '{m[1]}' has been unlocked.\n\nThey will be asked to set a new password at sign-in."),
        (r"¿También quieres subir este archivo a la carpeta de Google Drive configurada para '(.+)'\?",
         lambda m: f"Would you also like to upload this file to the Google Drive folder configured for '{m[1]}'?"),
        (r"¿También quieres subir este reporte a la carpeta de Google Drive configurada para '(.+)'\n\(☰ Menú > Respaldo automático de reportes\)\?",
         lambda m: f"Would you also like to upload this report to the Google Drive folder configured for '{m[1]}'\n(☰ Menu > Automatic report backups)?"),
        (r"⚠️ ¿Restaurar el respaldo '(.+)'\?\n\nEsto reemplazará la base de datos actual\.\nSe creará un respaldo de seguridad antes de continuar\.",
         lambda m: f"⚠️ Restore backup '{m[1]}'?\n\nThis will replace the current database.\nA safety backup will be created first."),
        (r"¿Confirmas que la exportación de \"(.+)\" está permitida y deseas continuar\?",
         lambda m: f"Do you confirm that exporting '{m[1]}' is authorized and want to continue?"),
        (r"¿Cambiar la adquisición (.+) por (.+)\?\n\nLibro: (.+)",
         lambda m: f"Change acquisition number {m[1]} to {m[2]}?\n\nBook: {m[3]}"),
        (r"La adquisición (.+) está PRESTADA en este momento\.\n\nSi continúas, el préstamo activo también quedará con el número (.+)\.\n\n¿Seguro que deseas continuar\?",
         lambda m: f"Acquisition number {m[1]} is currently checked out.\n\nIf you continue, the active loan will also use number {m[2]}.\n\nContinue?"),
        (r"Se importarán (\d+) libro\(s\) a la biblioteca\.\n\nEsta acción no se puede deshacer automáticamente \(tendrías que borrar los libros uno por uno\)\. ¿Continuar\?",
         lambda m: f"{m[1]} book(s) will be imported into the library.\n\nThis cannot be undone automatically; you would have to delete the books one by one. Continue?"),
        (r"Se guardarán (\d+) préstamo\(s\) en la base de datos\.\nTe recomendamos tener un respaldo reciente\.\n\n¿Guardar ahora\?",
         lambda m: f"{m[1]} loan(s) will be saved to the database.\nWe recommend making a recent backup.\n\nSave now?"),
        (r"¿Eliminar TODOS los (\d+) alumno\(s\) del grupo \"(.+)\"\?\n\nEsta acción no se puede deshacer\.",
         lambda m: f"Delete all {m[1]} reader(s) in group '{m[2]}'?\n\nThis action cannot be undone."),
        (r"¿Eliminar al personal con RFC (.+)\?", lambda m: f"Delete the staff record with tax ID {m[1]}?"),
        (r"¿Eliminar la carrera \"(.+)\"\?", lambda m: f"Delete the program '{m[1]}'?"),
        (r"¿Cambiar (\d+) alumno\(s\) de \"(.+)\" a \"(.+)\"\?",
         lambda m: f"Move {m[1]} reader(s) from '{m[2]}' to '{m[3]}'?"),
        (r"Se actualizaron (\d+) alumno\(s\) a \"(.+)\"\.",
         lambda m: f"Updated {m[1]} reader(s) to '{m[2]}'."),
        (r"Se eliminaron (\d+) alumno\(s\) del grupo \"(.+)\"\.",
         lambda m: f"Removed {m[1]} reader(s) from group '{m[2]}'."),
        (r"Préstamos importados: (\d+)\.(.*)", lambda m: f"Loans imported: {m[1]}.{m[2]}"),
        (r"Devolución de '(.+)' registrada\.", lambda m: f"Return for '{m[1]}' recorded."),
        (r"El usuario '(.+)' ya existe", lambda m: f"User '{m[1]}' already exists."),
        (r"El usuario '(.+)' no está bloqueado permanentemente\.", lambda m: f"User '{m[1]}' is not permanently locked."),
        (r"No tienes permisos para cambiar contraseña de usuarios con rol '(.+)'", lambda m: f"You do not have permission to change passwords for users with the '{m[1]}' role."),
        (r"No tienes permisos para editar usuarios con rol '(.+)'", lambda m: f"You do not have permission to edit users with the '{m[1]}' role."),
        (r"✅ SuperAdministrador '(.+)' creado correctamente\.\n\nAhora puedes iniciar sesión con tus credenciales\.", lambda m: f"✅ Super Administrator '{m[1]}' created successfully.\n\nYou can now sign in with your credentials."),
        (r"Adquisición cambiada: (.+) → (.+)", lambda m: f"Acquisition number changed: {m[1]} → {m[2]}"),
        (r"Se importaron (\d+) alumnos\.\n(\d+) errores?\.", lambda m: f"Imported {m[1]} readers.\n{m[2]} errors."),
        (r"Se importaron (\d+) registros\.\n(\d+) errores?\.", lambda m: f"Imported {m[1]} records.\n{m[2]} errors."),
        (r"(.+) no tiene préstamos activos\.", lambda m: f"{m[1]} has no active loans."),
        (r"No se importó ningún préstamo \(se revirtió todo\):\n(.*)", lambda m: f"No loans were imported (everything was rolled back):\n{m[1]}"),
        (r"Los libros se importaron, pero no los préstamos: (.*)", lambda m: f"Books were imported, but loans were not: {m[1]}"),
    )
    for pattern, render in rules:
        match = re.fullmatch(pattern, value, flags=re.DOTALL)
        if match:
            return render(match)
    return value


def translate(value):
    if LANGUAGE != 'en' or not isinstance(value, str):
        return value
    if value in TRANSLATIONS:
        return TRANSLATIONS[value]
    stripped = value.strip()
    translated = TRANSLATIONS.get(stripped)
    if translated is not None:
        leading = value[:len(value) - len(value.lstrip())]
        trailing = value[len(value.rstrip()):]
        return leading + translated + trailing
    # About-screen row labels append a colon after their canonical label.
    # Keep punctuation while translating the label itself.
    if stripped.endswith(':'):
        base = stripped[:-1]
        translated_base = TRANSLATIONS.get(base)
        if translated_base is not None:
            leading = value[:len(value) - len(value.lstrip())]
            trailing = value[len(value.rstrip()):]
            return leading + translated_base + ':' + trailing
    dynamic_translation = _translate_dynamic_message(value)
    if dynamic_translation != value:
        return dynamic_translation
    icon_prefix = re.match(r'^([^\w\s][^\s]*)(\s+)(.+)$', value)
    if icon_prefix:
        tail = translate(icon_prefix.group(3))
        if tail != icon_prefix.group(3):
            return icon_prefix.group(1) + icon_prefix.group(2) + tail
    if value.startswith('Seleccionar '):
        suffix = value[len('Seleccionar '):]
        return 'Select ' + TRANSLATIONS.get(suffix, TRANSLATIONS.get(suffix.title(), suffix))
    # Dynamic catalog counters include values, so exact-key translations do not
    # match them. Translate the labels while keeping the computed totals intact.
    count = r'([\d,]+)'
    match = re.fullmatch(rf'Total de títulos:\s*{count}\s*\|\s*Total de libros:\s*{count}', value)
    if match:
        return f'Total titles: {match.group(1)} | Total copies: {match.group(2)}'
    match = re.fullmatch(rf'Títulos encontrados:\s*{count}\s*\|\s*Libros encontrados:\s*{count}', value)
    if match:
        return f'Titles found: {match.group(1)} | Copies found: {match.group(2)}'
    match = re.fullmatch(rf'Total en préstamo:\s*{count}', value)
    if match:
        return f'On loan: {match.group(1)}'
    if value.startswith('Última adquisición registrada:'):
        return value.replace('Última adquisición registrada:', 'Last acquisition recorded:', 1)
    match = re.fullmatch(r'Demasiados intentos\. Prueba en (\d+) min (\d+) s\.', value)
    if match:
        return f'Too many attempts. Try again in {match.group(1)} min {match.group(2)} sec.'
    match = re.fullmatch(r'Cuenta bloqueada\. Prueba en (\d+) min (\d+) s\.', value)
    if match:
        return f'Account locked. Try again in {match.group(1)} min {match.group(2)} sec.'
    replacements = (
        ('fila(s) con observaciones de formato', 'row(s) with formatting issues'),
        ('número(s) de adquisición en conflicto', 'conflicting acquisition number(s)'),
        ('Cambiar Rol de ', 'Change role for '),
        ('Rol actual: ', 'Current role: '),
        ('Editar — ', 'Edit — '),
        ('Biblioteca digital · ', 'Digital library · '),
        ('Total de ejemplares actualmente en el acervo: ', 'Total copies currently in the collection: '),
        ('Contraseña de ', 'Password for '),
        ('Seleccionar ', 'Select '),
        ('Historial de préstamos — ', 'Loan history — '),
        (' préstamo(s)', ' loan(s)'),
        ('Préstamos activos', 'Active loans'),
        ('Grupo actual: ', 'Current group: '),
        (' alumno(s)', ' reader(s)'),
        ('Alumnos del grupo ', 'Readers in group '),
        ('Superadministrador', 'Super administrator'),
        ('Administrador', 'Administrator'),
        ('Usuario', 'User'),
        ('SUPERADMINISTRADOR', 'SUPER ADMINISTRATOR'),
        ('ADMINISTRADOR', 'ADMINISTRATOR'),
        ('USUARIO', 'USER'),
        ('No se pudo abrir el Excel:', 'Could not open the Excel file:'),
        ('No se pudo abrir el archivo:', 'Could not open the file:'),
        ('No se pudo abrir el registro para editar:', 'Could not open the record for editing:'),
        ('No se pudo cambiar la adquisición:', 'Could not change the acquisition number:'),
        ('No se pudo cargar la búsqueda:', 'Could not load the search results:'),
        ('No se pudo descargar el PDF desde Google Drive:', 'Could not download the PDF from Google Drive:'),
        ('No se pudo exportar:', 'Could not export:'),
        ('No se pudo generar el PDF:', 'Could not generate the PDF:'),
        ('No se pudo importar:', 'Could not import:'),
        ('No se pudo leer el archivo:', 'Could not read the file:'),
        ('No se encontró personal con RFC ', 'No staff record found with tax ID '),
        ('Ya existe personal registrado con el RFC ', 'A staff record already exists with tax ID '),
        ('Ya existe otro personal registrado con el RFC ', 'Another staff record already exists with tax ID '),
        ('Los libros se importaron, pero no los préstamos:', 'Books were imported, but loans were not:'),
        ('No se importó ningún préstamo (se revirtió todo):', 'No loans were imported (everything was rolled back):'),
        ('Ocurrió un error al iniciar la aplicación.', 'An error occurred while starting the application.'),
        ('La acción no se pudo completar por un error inesperado.', 'The action could not be completed due to an unexpected error.'),
        ('Se guardó el detalle técnico en:', 'Technical details were saved to:'),
        ('Comparte ese archivo para poder corregirlo.', 'Share that file so the issue can be fixed.'),
        ('Datos exportados a:', 'Data exported to:'),
        ('Libros exportados a ', 'Books exported to '),
        ('Deudores exportados a:', 'Overdue loans exported to:'),
        ('Préstamos activos exportados a:', 'Active loans exported to:'),
        ('Reporte exportado a:', 'Report exported to:'),
        ('Revisión exportada a:', 'Review exported to:'),
        ('PDF generado correctamente:', 'PDF created successfully:'),
        ('Error al generar reporte:', 'Could not generate report:'),
        ('Error al refrescar préstamos:', 'Could not refresh loans:'),
        ('Ocurrió un error:', 'An error occurred:'),
    )
    changed = value
    for source, target in replacements:
        changed = changed.replace(source, target)
    if changed != value:
        return changed
    # Window captions include the application version or an institution name.
    if '· Acceso' in value:
        return value.replace('· Acceso', '· Sign in').replace('Libradat v', 'LIBRADAT ')
    if '· Configuración inicial' in value:
        return value.replace('· Configuración inicial', '· Initial setup').replace('Libradat v', 'LIBRADAT ')
    if value.startswith('Libradat v'):
        return value.replace('Libradat v', 'LIBRADAT ')
    if value.startswith('Versión '):
        return value.replace('Versión ', 'Version ', 1)
    if value.startswith('Cargando sistema y metadatos'):
        return value.replace('Cargando sistema y metadatos', 'Loading LIBRADAT', 1)
    if value.startswith('🛠️  Desarrollado por'):
        return value.replace('Desarrollado por', 'Developed by', 1).replace('(en nombre de', '(on behalf of', 1)
    return value


def _font_value(value):
    if isinstance(value, (tuple, list)) and value and str(value[0]).lower() == 'arial':
        return ('Segoe UI', *value[1:])
    if isinstance(value, str) and value.lower().startswith('arial '):
        return 'Segoe UI ' + value[6:]
    return value


def _modern_options(options, widget_type=None, apply_defaults=True):
    cooked = dict(options)
    if 'font' in cooked:
        cooked['font'] = _font_value(cooked['font'])
    for key in ('bg', 'background', 'activebackground', 'highlightbackground',
                'highlightcolor', 'selectcolor', 'troughcolor', 'fg', 'foreground',
                'activeforeground', 'selectforeground', 'disabledforeground'):
        value = cooked.get(key)
        if isinstance(value, str):
            cooked[key] = _COLOR_MAP.get(value.lower(), value)
    if isinstance(cooked.get('text'), str):
        cooked['text'] = translate(cooked['text'])
    widget_type = str(widget_type or '').lower()
    is_ttk = widget_type.startswith('ttk::') or widget_type in {
        'tbutton', 'tentry', 'tcheckbutton', 'tradiobutton', 'tlabel', 'tframe', 'tcombobox'
    }
    if is_ttk:
        # ttk controls do not implement Tk's insertbackground option. Their
        # caret color belongs to the active ttk theme instead.
        cooked.pop('insertbackground', None)
    elif widget_type == 'listbox':
        cooked.pop('insertbackground', None)
    if apply_defaults and not is_ttk and widget_type in {'button', 'menubutton'}:
        if 'bg' not in cooked and 'background' not in cooked:
            cooked['bg'] = '#EAF0FF'
        if 'fg' not in cooked and 'foreground' not in cooked:
            cooked['fg'] = '#1746A2'
        cooked.setdefault('activebackground', '#DCE7FF')
        cooked.setdefault('activeforeground', '#1746A2')
        cooked['relief'] = 'flat'
        cooked['bd'] = 0
        cooked.setdefault('cursor', 'hand2')
    elif apply_defaults and not is_ttk and widget_type == 'entry':
        cooked.setdefault('relief', 'flat')
        cooked.setdefault('highlightthickness', 1)
        cooked.setdefault('highlightbackground', '#DCE5F4')
        cooked.setdefault('highlightcolor', '#1746A2')
        cooked.setdefault('insertbackground', '#1746A2')
    elif apply_defaults and not is_ttk and widget_type in ('checkbutton', 'radiobutton'):
        cooked.setdefault('selectcolor', '#EAF0FF')
        cooked.setdefault('activeforeground', '#1746A2')
    elif apply_defaults and not is_ttk and widget_type in ('listbox', 'text'):
        cooked.setdefault('background', 'white')
        cooked.setdefault('foreground', '#15264B')
        cooked.setdefault('highlightthickness', 1)
        cooked.setdefault('highlightbackground', '#DCE5F4')
        if widget_type == 'listbox':
            cooked.setdefault('selectbackground', '#1746A2')
            cooked.setdefault('selectforeground', 'white')
        else:
            cooked.setdefault('insertbackground', '#1746A2')
    return cooked


def _variable_name(value):
    return getattr(value, '_name', value if isinstance(value, str) else None)


def _register_combo_language(widget, source_values, variable_name=None, current_source=None):
    source_values = tuple(source_values or ())
    reverse = {}
    forward = {}
    display_values = []
    source_by_text = {str(value): value for value in source_values}
    for source in source_values:
        display = translate(str(source))
        display_values.append(display)
        if display != str(source):
            reverse[display] = source
            forward[str(source)] = display
    widget._libradat_combo_source_values = source_values
    widget._libradat_combo_reverse = reverse
    widget._libradat_combo_forward = forward
    if variable_name:
        widget._libradat_combo_variable_name = str(variable_name)
        key = (id(widget.tk), str(variable_name))
        _COMBO_VAR_TRANSLATIONS[key] = (reverse, forward)
        try:
            raw_value = widget.tk.globalgetvar(str(variable_name))
            source_value = current_source if current_source is not None else reverse.get(raw_value, raw_value)
            canonical = str(source_value)
            if canonical in source_by_text:
                shown = translate(canonical)
                if str(raw_value) != shown:
                    widget.tk.globalsetvar(str(variable_name), shown)
        except tk.TclError:
            pass
    return tuple(display_values)


def _retranslate_combo(widget):
    source_values = getattr(widget, '_libradat_combo_source_values', None)
    if source_values is None:
        return
    variable_name = getattr(widget, '_libradat_combo_variable_name', None)
    current_source = None
    if variable_name:
        try:
            raw = widget.tk.globalgetvar(variable_name)
            current_source = getattr(widget, '_libradat_combo_reverse', {}).get(raw, raw)
        except tk.TclError:
            pass
    displayed = _register_combo_language(widget, source_values, variable_name, current_source)
    widget._libradat_applying_combo = True
    try:
        widget.configure(values=displayed)
    except tk.TclError:
        pass
    finally:
        widget._libradat_applying_combo = False


def install_tk_hooks():
    """Localize classic and themed widgets, dialogs, menus, and tab labels."""
    if getattr(install_tk_hooks, '_installed', False):
        return
    install_tk_hooks._installed = True

    original_init = tk.BaseWidget.__init__
    def basewidget_init(self, master, widgetName, cnf={}, kw={}, extra=()):
        options = dict(cnf or {})
        options.update(dict(kw or {}))
        source = options.get('text')
        combo_source_values = None
        combo_variable = None
        if str(widgetName).lower().endswith('combobox') and 'values' in options:
            combo_source_values = tuple(options['values'])
            combo_variable = _variable_name(options.get('textvariable'))
            options['values'] = tuple(translate(str(value)) for value in combo_source_values)
        options = _modern_options(options, widgetName)
        result = original_init(self, master, widgetName, {}, options, extra)
        if isinstance(source, str):
            self._libradat_source_text = source
        if combo_source_values is not None:
            _register_combo_language(self, combo_source_values, combo_variable)
        return result
    tk.BaseWidget.__init__ = basewidget_init

    def patch_configure(cls):
        original = cls.configure
        def configure(self, cnf=None, **kw):
            combo_source_values = None
            ttk_widget = isinstance(self, ttk.Widget)
            widget_type = f"ttk::{self.winfo_class().lower()}" if ttk_widget else self.winfo_class()
            is_combo = ttk_widget and self.winfo_class().lower() == 'tcombobox'
            if is_combo and 'values' in kw and not getattr(self, '_libradat_applying_combo', False):
                combo_source_values = tuple(kw['values'])
                kw['values'] = tuple(translate(str(value)) for value in combo_source_values)
            if isinstance(cnf, dict):
                cnf = _modern_options(cnf, widget_type, apply_defaults=False)
                source = cnf.get('text')
            else:
                source = None
            if 'text' in kw:
                source = kw['text']
            cooked = _modern_options(kw, widget_type, apply_defaults=False)
            if isinstance(source, str) and not getattr(self, '_libradat_applying_text', False):
                self._libradat_source_text = source
            result = original(self, cnf, **cooked)
            if combo_source_values is not None:
                _register_combo_language(
                    self, combo_source_values,
                    getattr(self, '_libradat_combo_variable_name', None))
            return result
        cls.configure = configure
        cls.config = configure
    patch_configure(tk.Misc)
    patch_configure(ttk.Widget)

    original_stringvar_get = tk.StringVar.get
    original_stringvar_set = tk.StringVar.set
    def stringvar_get(self):
        value = original_stringvar_get(self)
        maps = _COMBO_VAR_TRANSLATIONS.get((id(self._tk), self._name))
        return maps[0].get(value, value) if maps else value
    def stringvar_set(self, value):
        maps = _COMBO_VAR_TRANSLATIONS.get((id(self._tk), self._name))
        if maps:
            value = maps[1].get(str(value), value)
        return original_stringvar_set(self, value)
    tk.StringVar.get = stringvar_get
    tk.StringVar.set = stringvar_set

    original_combo_get = ttk.Combobox.get
    original_combo_set = ttk.Combobox.set
    def combo_get(self):
        value = original_combo_get(self)
        return getattr(self, '_libradat_combo_reverse', {}).get(value, value)
    def combo_set(self, value):
        shown = getattr(self, '_libradat_combo_forward', {}).get(str(value), value)
        return original_combo_set(self, shown)
    ttk.Combobox.get = combo_get
    ttk.Combobox.set = combo_set

    original_add = ttk.Notebook.add
    def notebook_add(self, child, **kw):
        source = kw.get('text')
        if isinstance(source, str):
            kw['text'] = translate(source)
        result = original_add(self, child, **kw)
        if isinstance(source, str):
            sources = getattr(self, '_libradat_tab_sources', {})
            sources[str(child)] = source
            self._libradat_tab_sources = sources
        return result
    ttk.Notebook.add = notebook_add
    original_notebook_insert = ttk.Notebook.insert
    def notebook_insert(self, pos, child, **kw):
        source = kw.get('text')
        if isinstance(source, str):
            kw['text'] = translate(source)
        result = original_notebook_insert(self, pos, child, **kw)
        if isinstance(source, str):
            sources = getattr(self, '_libradat_tab_sources', {})
            sources[str(child)] = source
            self._libradat_tab_sources = sources
        return result
    ttk.Notebook.insert = notebook_insert

    original_tree_heading = ttk.Treeview.heading
    def tree_heading(self, column, option=None, **kw):
        source = kw.get('text')
        if isinstance(source, str):
            kw['text'] = translate(source)
            if not getattr(self, '_libradat_applying_headings', False):
                sources = getattr(self, '_libradat_heading_sources', {})
                sources[str(column)] = source
                self._libradat_heading_sources = sources
        return original_tree_heading(self, column, option, **kw)
    ttk.Treeview.heading = tree_heading

    original_menu_add = tk.Menu.add_command
    def menu_add(self, cnf=None, **kw):
        opts = dict(cnf or {})
        opts.update(kw)
        source = opts.get('label')
        if isinstance(source, str):
            opts['label'] = translate(source)
        result = original_menu_add(self, **opts)
        if isinstance(source, str):
            sources = getattr(self, '_libradat_menu_sources', [])
            sources.append((self.index('end'), source))
            self._libradat_menu_sources = sources
        return result
    tk.Menu.add_command = menu_add
    original_menu_cascade = tk.Menu.add_cascade
    def menu_cascade(self, cnf=None, **kw):
        opts = dict(cnf or {})
        opts.update(kw)
        source = opts.get('label')
        if isinstance(source, str):
            opts['label'] = translate(source)
        result = original_menu_cascade(self, **opts)
        if isinstance(source, str):
            sources = getattr(self, '_libradat_menu_sources', [])
            sources.append((self.index('end'), source))
            self._libradat_menu_sources = sources
        return result
    tk.Menu.add_cascade = menu_cascade

    original_canvas_text = tk.Canvas.create_text
    def canvas_create_text(self, *args, **kw):
        source = kw.get('text')
        if 'font' in kw:
            kw['font'] = _font_value(kw['font'])
        if isinstance(kw.get('fill'), str):
            kw['fill'] = _COLOR_MAP.get(kw['fill'].lower(), kw['fill'])
        if isinstance(source, str):
            kw['text'] = translate(source)
        item = original_canvas_text(self, *args, **kw)
        if isinstance(source, str) and not getattr(self, '_libradat_applying_canvas', False):
            sources = getattr(self, '_libradat_canvas_texts', {})
            sources[item] = source
            self._libradat_canvas_texts = sources
        return item
    tk.Canvas.create_text = canvas_create_text

    original_canvas_itemconfigure = tk.Canvas.itemconfigure
    def canvas_itemconfigure(self, tagOrId, cnf=None, **kw):
        if isinstance(cnf, dict):
            cnf = dict(cnf)
            source = cnf.get('text')
            if isinstance(source, str):
                cnf['text'] = translate(source)
        else:
            source = None
        if 'text' in kw and isinstance(kw['text'], str):
            source = kw['text']
            kw['text'] = translate(source)
        if 'font' in kw:
            kw['font'] = _font_value(kw['font'])
        if isinstance(kw.get('fill'), str):
            kw['fill'] = _COLOR_MAP.get(kw['fill'].lower(), kw['fill'])
        result = original_canvas_itemconfigure(self, tagOrId, cnf, **kw)
        if isinstance(source, str) and not getattr(self, '_libradat_applying_canvas', False):
            try:
                sources = getattr(self, '_libradat_canvas_texts', {})
                sources[int(tagOrId)] = source
                self._libradat_canvas_texts = sources
            except (TypeError, ValueError, tk.TclError):
                pass
        return result
    tk.Canvas.itemconfigure = canvas_itemconfigure
    tk.Canvas.itemconfig = canvas_itemconfigure

    original_title = tk.Wm.title
    def window_title(self, string=None):
        if string is None:
            return original_title(self)
        self._libradat_source_title = string
        return original_title(self, translate(string))
    tk.Wm.title = window_title

    import tkinter.messagebox as mb
    for name in ('showinfo', 'showwarning', 'showerror', 'askyesno', 'askokcancel',
                 'askretrycancel', 'askquestion', 'askyesnocancel'):
        original = getattr(mb, name)
        def make_box_wrapper(fn):
            def call(title=None, message=None, *args, **kwargs):
                return fn(translate(title), translate(message), *args, **kwargs)
            return call
        setattr(mb, name, make_box_wrapper(original))

    import tkinter.filedialog as fd
    for name in ('askopenfilename', 'askopenfilenames', 'asksaveasfilename',
                 'askdirectory'):
        original = getattr(fd, name)
        def make_dialog_wrapper(fn):
            def call(*args, **kwargs):
                if isinstance(kwargs.get('title'), str):
                    kwargs['title'] = translate(kwargs['title'])
                if LANGUAGE == 'en' and isinstance(kwargs.get('filetypes'), (tuple, list)):
                    kwargs['filetypes'] = tuple(
                        (translate(item[0]), *item[1:]) if isinstance(item, (tuple, list)) and item else item
                        for item in kwargs['filetypes'])
                return fn(*args, **kwargs)
            return call
        setattr(fd, name, make_dialog_wrapper(original))

    import tkinter.simpledialog as sd
    for name in ('askstring', 'askinteger', 'askfloat'):
        original = getattr(sd, name)
        def make_simpledialog_wrapper(fn):
            def call(title, prompt, *args, **kwargs):
                return fn(translate(title), translate(prompt), *args, **kwargs)
            return call
        setattr(sd, name, make_simpledialog_wrapper(original))


def translate_widget_tree(root):
    """Repaint existing widget text after a language change."""
    def visit(widget):
        if isinstance(widget, ttk.Combobox):
            _retranslate_combo(widget)
        source = getattr(widget, '_libradat_source_text', None)
        if isinstance(source, str):
            try:
                widget._libradat_applying_text = True
                widget.configure(text=translate(source))
            except (tk.TclError, TypeError):
                pass
            finally:
                widget._libradat_applying_text = False
        title = getattr(widget, '_libradat_source_title', None)
        if isinstance(title, str):
            try:
                widget.title(translate(title))
            except tk.TclError:
                pass
        tab_sources = getattr(widget, '_libradat_tab_sources', {})
        for child, tab_source in tab_sources.items():
            try:
                widget.tab(child, text=translate(tab_source))
            except tk.TclError:
                pass
        heading_sources = getattr(widget, '_libradat_heading_sources', {})
        widget._libradat_applying_headings = True
        for column, heading_source in heading_sources.items():
            try:
                widget.heading(column, text=translate(heading_source))
            except tk.TclError:
                pass
        widget._libradat_applying_headings = False
        refresh_callback = getattr(widget, '_libradat_refresh_on_language_change', None)
        if callable(refresh_callback):
            try:
                refresh_callback()
            except (tk.TclError, AttributeError, KeyError):
                pass
        for index, menu_source in getattr(widget, '_libradat_menu_sources', []):
            try:
                widget.entryconfigure(index, label=translate(menu_source))
            except tk.TclError:
                pass
        canvas_texts = getattr(widget, '_libradat_canvas_texts', {})
        widget._libradat_applying_canvas = True
        for item, canvas_source in canvas_texts.items():
            try:
                widget.itemconfigure(item, text=translate(canvas_source))
            except tk.TclError:
                pass
        widget._libradat_applying_canvas = False
        try:
            children = widget.winfo_children()
        except (tk.TclError, AttributeError):
            children = []
        for child in children:
            visit(child)
    visit(root)


def apply_modern_ttk_theme(root):
    """Apply consistent blue controls and readable typography to every view."""
    style = ttk.Style(root)
    try:
        style.theme_use('clam')
    except tk.TclError:
        pass
    style.configure('.', font=('Segoe UI', 9), background='#F3F6FC', foreground='#15264B')
    style.configure('TFrame', background='#F3F6FC')
    style.configure('TLabel', background='#F3F6FC', foreground='#15264B', font=('Segoe UI', 9))
    style.configure('TButton', font=('Segoe UI', 9, 'bold'), padding=(11, 6),
                    background='#EAF0FF', foreground='#1746A2', borderwidth=0)
    style.map('TButton', background=[('active', '#DCE7FF'), ('pressed', '#C7D8FF')],
              foreground=[('disabled', '#8A96AA')])
    style.configure('TEntry', padding=(7, 6), fieldbackground='white',
                    foreground='#15264B', bordercolor='#DCE5F4')
    style.configure('TCombobox', padding=(7, 5), fieldbackground='white',
                    foreground='#15264B', arrowcolor='#1746A2')
    style.map('TCombobox', fieldbackground=[('readonly', 'white')],
              selectbackground=[('readonly', '#EAF0FF')],
              selectforeground=[('readonly', '#15264B')])
    style.configure('TCheckbutton', background='#F3F6FC', foreground='#15264B',
                    font=('Segoe UI', 9))
    style.map('TCheckbutton', background=[('active', '#F3F6FC')])
    style.configure('TRadiobutton', background='#F3F6FC', foreground='#15264B',
                    font=('Segoe UI', 9))
    style.configure('TNotebook', background='#F3F6FC', borderwidth=0)
    style.configure('TNotebook.Tab', padding=(14, 8), font=('Segoe UI', 9, 'bold'),
                    background='#EAF0FF', foreground='#1746A2')
    style.map('TNotebook.Tab', background=[('selected', '#1746A2')],
              foreground=[('selected', 'white')])
    style.configure('Treeview', rowheight=30, font=('Segoe UI', 9),
                    background='white', fieldbackground='white', foreground='#15264B')
    style.configure('Treeview.Heading', font=('Segoe UI', 9, 'bold'),
                    background='#EAF0FF', foreground='#102B63', padding=(8, 7))
    style.map('Treeview', background=[('selected', '#DCE7FF')],
              foreground=[('selected', '#102B63')])
    try:
        root.option_add('*Font', ('Segoe UI', 9))
    except tk.TclError:
        pass
