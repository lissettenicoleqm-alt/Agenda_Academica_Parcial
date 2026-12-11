"""Persistencia de tareas académicas en SQLite.

Capa de datos del prototipo. No conoce HTML ni HTTP: recibe valores simples,
los valida y los guarda dentro de transacciones. Si se cambia de motor de base
de datos en el futuro, solo debería modificarse este archivo.
"""
import sqlite3
import time
import logging
from pathlib import Path
from datetime import date
from contextlib import contextmanager

# Excepción propia: permite a app.py distinguir "base ocupada" (HTTP 503)
# de un error permanente (HTTP 500) sin depender de textos de SQLite.
class DatabaseBusy(Exception):
    """El bloqueo temporal no pudo resolverse dentro del límite."""


def is_busy(exc):
    """Indica si un error de SQLite es el bloqueo temporal SQLITE_BUSY."""
    # Python 3.11+ expone el código; en 3.10 se usa el mensaje de SQLite.
    code = getattr(exc, 'sqlite_errorcode', None)
    return (code & 255 == sqlite3.SQLITE_BUSY) if code is not None else str(exc) == 'database is locked'


# Lista única de estados válidos. La usan la validación, la interfaz (views.py)
# y la restricción CHECK de la tabla; si se agrega un estado, actualizar los tres.
ESTADOS = ('Pendiente', 'En progreso', 'Completada')

class TaskRepository:
    """Repositorio de tareas: único punto de acceso a la tabla `tareas`."""

    def __init__(self, path):
        # Crea la carpeta y la tabla si no existen. CREATE TABLE IF NOT EXISTS
        # conserva los registros previos, de modo que el esquema no cambia.
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.execute(lambda db: db.execute('''CREATE TABLE IF NOT EXISTS tareas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL, materia TEXT NOT NULL,
                fecha TEXT NOT NULL, estado TEXT NOT NULL
                    CHECK(estado IN ('Pendiente','En progreso','Completada'))
            )'''), write=True)

    @contextmanager
    def connect(self):
        """Abre una conexión nueva por operación (timeout de 150 ms ante bloqueo)."""
        # Confirma o revierte cambios y cierra la conexión al terminar.
        db = sqlite3.connect(self.path, timeout=0.15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def execute(self, operation, write=False):
        """Ejecuta `operation(db)` con hasta 3 intentos si SQLite está ocupado.

        write=True inicia BEGIN IMMEDIATE para tomar el bloqueo de escritura
        desde el principio. Pausas entre intentos: 100 ms y 200 ms.
        """
        # Reintento acotado: cada intento abre una conexión y una transacción nueva.
        # El contexto revierte cualquier cambio si ocurre una excepción.
        for attempt in range(3):
            try:
                with self.connect() as db:
                    if write:
                        db.execute('BEGIN IMMEDIATE')
                    result = operation(db)
                return result  # Solo se confirma éxito después del commit.
            except sqlite3.OperationalError as exc:
                if not is_busy(exc):
                    raise
                logging.warning('SQLite ocupado: intento %s de 3', attempt + 1)
                if attempt == 2:
                    raise DatabaseBusy('Base de datos ocupada. Intenta nuevamente.') from exc
                time.sleep(0.1 * (attempt + 1))

    @staticmethod
    def validate(titulo, materia, fecha, estado):
        # Validamos en el servidor, aunque el formulario también lo haga.
        titulo, materia = titulo.strip(), materia.strip()
        if not titulo or not materia or len(titulo) > 120 or len(materia) > 80:
            raise ValueError('Escribe un título y una materia válidos.')
        try:
            if date.fromisoformat(fecha).isoformat() != fecha:
                raise ValueError()
        except ValueError:
            raise ValueError('Selecciona una fecha válida.') from None
        if estado not in ESTADOS:
            raise ValueError('Estado no válido.')
        return titulo, materia, fecha, estado

    def create(self, titulo, materia, fecha, estado='Pendiente'):
        """Registra una tarea y devuelve su id. Lanza ValueError si los datos no son válidos."""
        values = self.validate(titulo, materia, fecha, estado)
        return self.execute(lambda db: db.execute('INSERT INTO tareas(titulo,materia,fecha,estado) VALUES(?,?,?,?)', values).lastrowid, write=True)

    def list(self, estado='', buscar='', vencidas=False):
        """Devuelve tareas como lista de dicts, ordenadas por fecha e id.

        Filtros opcionales: estado exacto, texto en título/materia y vencidas
        (fecha anterior a hoy y estado distinto de Completada).
        """
        # Los parámetros se pasan por separado para evitar inyección SQL.
        query = 'SELECT * FROM tareas WHERE 1=1'
        args = []
        if estado in ESTADOS:
            query += ' AND estado=?'
            args.append(estado)
        if buscar:
            query += ' AND (titulo LIKE ? OR materia LIKE ?)'
            args += ['%' + buscar + '%'] * 2
        if vencidas:
            query += ' AND fecha < ? AND estado != ?'
            args += [date.today().isoformat(), 'Completada']
        query += ' ORDER BY fecha, id'
        return self.execute(lambda db: [dict(row) for row in db.execute(query, args)])

    def update(self, task_id, titulo, materia, fecha, estado):
        """Reemplaza los datos de una tarea. ValueError si no existe o es inválida."""
        values = self.validate(titulo, materia, fecha, estado)
        def change(db):
            if not db.execute('UPDATE tareas SET titulo=?,materia=?,fecha=?,estado=? WHERE id=?', (*values, task_id)).rowcount:
                raise ValueError('La tarea no existe.')
        self.execute(change, write=True)

    def delete(self, task_id):
        """Elimina una tarea. ValueError si el id no existe."""
        def change(db):
            if not db.execute('DELETE FROM tareas WHERE id=?', (task_id,)).rowcount:
                raise ValueError('La tarea no existe.')
        self.execute(change, write=True)

    def complete(self, task_id):
        """Marca una tarea como Completada. ValueError si el id no existe."""
        # Cambia únicamente el estado; conserva el resto de los datos.
        def change(db):
            if not db.execute("UPDATE tareas SET estado=? WHERE id=?", ('Completada', task_id)).rowcount:
                raise ValueError('La tarea no existe.')
        self.execute(change, write=True)
