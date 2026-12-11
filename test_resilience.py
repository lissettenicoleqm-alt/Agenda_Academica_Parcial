"""Pruebas de fallos controlados con bases temporales; no tocan datos reales."""
import sqlite3
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError
from test_app import RepositoryTests, WebTests
import storage

# No heredamos las pruebas anteriores: se importan las clases como auxiliares.
class ResilienceRepository(TestCase):
    setUp = RepositoryTests.setUp

    def test_retry_recovers_once(self):
        # La primera espera libera un bloqueo REAL mantenido por otra conexión.
        with sqlite3.connect(self.path) as blocker:
            blocker.execute('BEGIN IMMEDIATE')
            with patch('storage.time.sleep', side_effect=lambda _: blocker.rollback()) as wait:
                self.repo.create('Recuperada', 'Software', '2026-12-17')
                self.assertEqual(wait.call_count, 1)
        self.assertEqual([t['titulo'] for t in self.repo.list()], ['Recuperada'])

    def test_retry_exhausted_no_insert(self):
        with sqlite3.connect(self.path) as blocker:
            blocker.execute('BEGIN IMMEDIATE')
            with patch('storage.time.sleep') as wait:
                with self.assertRaises(storage.DatabaseBusy):
                    self.repo.create('Bloqueada', 'Software', '2026-12-17')
                self.assertEqual(wait.call_count, 2)
            blocker.rollback()
        self.assertEqual(self.repo.list(), [])
        self.repo.create('Nueva', 'Software', '2026-12-17')
        self.assertEqual(len(self.repo.list()), 1)

    def test_rollback_partial_transaction(self):
        def fail(db):
            db.execute("INSERT INTO tareas(titulo,materia,fecha,estado) VALUES('Parcial','Software','2026-12-17','Pendiente')")
            raise RuntimeError('Fallo controlado')
        with self.assertRaises(RuntimeError):
            self.repo.execute(fail, write=True)
        self.assertEqual(self.repo.list(), [])

    def test_permanent_error_not_retried(self):
        with patch('storage.time.sleep') as wait:
            with self.assertRaises(sqlite3.OperationalError):
                self.repo.execute(lambda db: db.execute('SELECT * FROM tabla_inexistente'))
            wait.assert_not_called()

class ResilienceWeb(TestCase):
    setUp = WebTests.setUp
    tearDown = WebTests.tearDown
    get = WebTests.get
    post = WebTests.post

    def test_http_busy_write_and_recovery(self):
        data = {'csrf': self.token, 'titulo': 'Recuperacion', 'materia': 'Software', 'fecha': '2026-12-17'}
        with sqlite3.connect(self.temp.name + '/test.db') as blocker:
            blocker.execute('BEGIN IMMEDIATE')
            with self.assertRaises(HTTPError) as error:
                self.post('/crear', data)
            self.assertEqual(error.exception.code, 503)
            self.assertIn('ocupada', error.exception.read().decode())
            blocker.rollback()
        self.assertNotIn('Recuperacion', self.get('/'))
        self.assertIn('Recuperacion', self.post('/crear', data))

    def test_http_busy_read(self):
        with sqlite3.connect(self.temp.name + '/test.db') as blocker:
            blocker.execute('BEGIN EXCLUSIVE')
            with self.assertRaises(HTTPError) as error:
                self.get('/')
            self.assertEqual(error.exception.code, 503)
            blocker.rollback()
        self.assertIn('No hay tareas', self.get('/'))

    def test_http_permanent_error(self):
        with sqlite3.connect(self.temp.name + '/test.db') as db:
            db.execute('DROP TABLE tareas')
        with self.assertRaises(HTTPError) as error:
            self.get('/')
        self.assertEqual(error.exception.code, 500)
        self.assertNotIn('no such table', error.exception.read().decode())

# Evita que unittest descubra las clases importadas como casos duplicados.
del RepositoryTests, WebTests
