"""Pruebas del repositorio y del flujo web, sin usar datos reales."""
import re
import csv
import io
from datetime import date, timedelta
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from storage import TaskRepository
from app import make_server

class RepositoryTests(unittest.TestCase):
    """Pruebas directas del repositorio (capa de datos, sin HTTP)."""

    def setUp(self):
        # Cada prueba usa una base temporal que se borra al terminar.
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'test.db'
        self.repo = TaskRepository(self.path)

    def test_create_and_persistence(self):
        task = self.repo.create('Taller', 'Software', '2026-12-17')
        self.assertEqual(TaskRepository(self.path).list()[0]['id'], task)

    def test_edit_and_filter(self):
        task = self.repo.create('Taller', 'Software', '2026-12-17')
        self.repo.update(task, 'Taller SOLID', 'Software', '2026-12-18', 'Completada')
        self.assertEqual(len(self.repo.list('Completada', 'SOLID')), 1)
        self.assertEqual(self.repo.list('Pendiente'), [])

    def test_delete(self):
        task = self.repo.create('Taller', 'Software', '2026-12-17')
        self.repo.delete(task)
        self.assertEqual(self.repo.list(), [])

    def test_validation(self):
        for args in [('', 'Software', '2026-12-17'), ('Taller', 'Software', '2026-02-30'), ('Taller', 'Software', '2026-12-17', 'X')]:
            with self.assertRaises(ValueError):
                self.repo.create(*args)

    def test_missing_task(self):
        with self.assertRaises(ValueError):
            self.repo.delete(999)

class WebTests(unittest.TestCase):
    """Pruebas del flujo HTTP completo contra un servidor local temporal."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = make_server(Path(self.temp.name) / 'test.db', 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.token = re.search(r'name="csrf" value="([^"]+)"', self.get('/')).group(1)

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(); self.temp.cleanup()

    def get(self, route):
        with urlopen(self.url + route) as response:
            return response.read().decode()

    def post(self, route, data):
        request = Request(self.url + route, data=urlencode(data).encode())
        with urlopen(request) as response:
            return response.read().decode()

    def test_web_crud(self):
        data = {'csrf': self.token, 'titulo': '<Taller>', 'materia': 'Software', 'fecha': '2026-12-17'}
        html = self.post('/crear', data)
        self.assertIn('&lt;Taller&gt;', html)
        self.assertNotIn('<Taller>', html)
        data.update(id='1', titulo='Taller editado', estado='Completada')
        self.post('/editar', data)
        self.assertIn('Taller editado', self.get('/?estado=Completada'))
        self.assertNotIn('Taller editado', self.get('/?estado=Pendiente'))
        self.assertNotIn('Taller editado', self.post('/eliminar', {'csrf': self.token, 'id':'1'}))

    def test_reject_bad_token(self):
        with self.assertRaises(HTTPError) as error:
            self.post('/crear', {'csrf':'incorrecto'})
        self.assertEqual(error.exception.code, 403)

    def test_quick_complete(self):
        self.post('/crear', {'csrf':self.token,'titulo':'Practica','materia':'Software','fecha':'2026-12-17'})
        self.post('/completar', {'csrf':self.token,'id':'1'})
        html = self.get('/?estado=Completada')
        self.assertIn('Practica', html)
        self.assertNotIn('Marcar completada', html)
        self.assertIn('2026-12-17', html)

    def test_overdue_filter(self):
        yesterday = (date.today()-timedelta(days=1)).isoformat()
        today = date.today().isoformat()
        for title, due in [('Atrasada',yesterday),('Hoy',today),('Terminada',yesterday)]:
            self.post('/crear', {'csrf':self.token,'titulo':title,'materia':'Software','fecha':due})
        self.post('/completar', {'csrf':self.token,'id':'3'})
        html = self.get('/?vencidas=1')
        self.assertIn('Atrasada',html)
        self.assertIn('Vencida</span>',html)
        self.assertNotIn('Terminada',html)
        self.assertNotIn('>Hoy<',html)
        self.assertIn('>Hoy<',self.get('/'))

    def test_export_csv(self):
        self.post('/crear', {'csrf':self.token,'titulo':'Tarea, prueba','materia':'Diseño','fecha':'2026-12-17'})
        with urlopen(self.url+'/exportar') as response:
            self.assertIn('attachment',response.headers['Content-Disposition'])
            self.assertIn('text/csv',response.headers['Content-Type'])
            records = list(csv.reader(io.StringIO(response.read().decode('utf-8-sig'))))
        self.assertEqual(records[0],['ID','Título','Materia','Fecha','Estado'])
        self.assertEqual(records[1],['1','Tarea, prueba','Diseño','2026-12-17','Pendiente'])

    def test_csv_formula_neutralization(self):
        self.post('/crear', {'csrf':self.token,'titulo':'=1+1','materia':'@prueba','fecha':'2026-12-17'})
        records = list(csv.reader(io.StringIO(self.get('/exportar').lstrip('\ufeff'))))
        self.assertEqual(records[1][1:3],["'=1+1","'@prueba"])

    def test_bad_form(self):
        with self.assertRaises(HTTPError) as error:
            self.post('/crear', {'csrf':self.token,'titulo':'','materia':'Software','fecha':'2026-12-17'})
        self.assertEqual(error.exception.code,400)
        self.assertIn('No hay tareas',self.get('/'))

    def test_complete_missing(self):
        with self.assertRaises(HTTPError) as error:
            self.post('/completar', {'csrf':self.token,'id':'999'})
        self.assertEqual(error.exception.code,400)

    def test_unknown_route(self):
        with self.assertRaises(HTTPError) as error:
            self.get('/no-existe')
        self.assertEqual(error.exception.code,404)

if __name__ == '__main__':
    unittest.main()
