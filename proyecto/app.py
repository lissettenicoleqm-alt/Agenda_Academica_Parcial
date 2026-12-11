"""Servidor local del prototipo. Ejecutar: python app.py."""
import argparse
import csv
import io
import hmac
import secrets
import sqlite3
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from storage import TaskRepository, ESTADOS, DatabaseBusy
from views import page

ROOT = Path(__file__).resolve().parent


def csv_safe(value):
    """Prefija con apóstrofo los textos que Excel/Calc podrían tratar como fórmula."""
    # Evita que un texto introducido por el usuario se ejecute como fórmula.
    if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')):
        return "'" + value
    return value


def make_server(db_path, port=8000):
    """Crea (sin iniciar) el servidor HTTP asociado a la base en `db_path`.

    Se separa de __main__ para que las pruebas levanten un servidor con una
    base temporal y un puerto libre.
    """
    repo = TaskRepository(db_path)
    # Token CSRF aleatorio: se genera al iniciar y se exige en todo POST.
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        """Atiende cada petición; las rutas válidas están en handle_get/handle_post."""

        def respond(self, body, status=200, content_type='text/html; charset=utf-8'):
            data = body.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(data)

        def show(self, estado='', buscar='', error='', status=200, vencidas=False):
            totals = {s: 0 for s in ESTADOS}
            for task in repo.list():
                totals[task['estado']] += 1
            self.respond(page(repo.list(estado, buscar, vencidas), totals, token, estado, buscar, error, vencidas), status)

        def database_error(self, exc):
            # No se consulta la base otra vez para mostrar el error.
            if isinstance(exc, DatabaseBusy):
                self.respond('Base de datos ocupada. Intenta nuevamente.', 503, 'text/plain; charset=utf-8')
            else:
                logging.exception('Error de almacenamiento')
                self.respond('No se pudo acceder a los datos.', 500, 'text/plain; charset=utf-8')

        def do_GET(self):
            try:
                self.handle_get()
            except (DatabaseBusy, sqlite3.Error) as exc:
                self.database_error(exc)

        def handle_get(self):
            """Rutas GET: /, /estilos.css y /exportar (cualquier otra devuelve 404)."""
            url = urlsplit(self.path)
            if url.path == '/estilos.css':
                self.respond((ROOT / 'estilos.css').read_text(encoding='utf-8'), content_type='text/css; charset=utf-8')
            elif url.path == '/':
                values = parse_qs(url.query)
                self.show(values.get('estado', [''])[0], values.get('buscar', [''])[0][:120], vencidas=values.get('vencidas', [''])[0] == '1')
            elif url.path == '/exportar':
                # Exporta todos los registros; neutraliza fórmulas de hojas de cálculo.
                output = io.StringIO(newline='')
                writer = csv.writer(output)
                writer.writerow(['ID', 'Título', 'Materia', 'Fecha', 'Estado'])
                for task in repo.list():
                    writer.writerow([task['id'], csv_safe(task['titulo']), csv_safe(task['materia']), task['fecha'], task['estado']])
                data = ('\ufeff' + output.getvalue()).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/csv; charset=utf-8')
                self.send_header('Content-Disposition', 'attachment; filename=agenda.csv')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(data)
            else:
                self.respond('No encontrado', 404, 'text/plain; charset=utf-8')

        def do_POST(self):
            try:
                self.handle_post()
            except (DatabaseBusy, sqlite3.Error) as exc:
                self.database_error(exc)

        def handle_post(self):
            """Rutas POST: /crear, /editar, /eliminar y /completar.

            400 = datos inválidos, 403 = token CSRF incorrecto, 404 = ruta desconocida,
            303 = operación correcta (redirige al listado).
            """
            route = urlsplit(self.path).path
            if route not in ('/crear', '/editar', '/eliminar', '/completar'):
                return self.respond('No encontrado', 404, 'text/plain; charset=utf-8')
            # Las modificaciones son POST y necesitan un token del formulario.
            try:
                length = int(self.headers.get('Content-Length', '0'))
                # Límite de 8 KB: rechaza cuerpos vacíos o excesivos.
                if not 0 < length <= 8192:
                    raise ValueError('Solicitud no válida.')
                data = parse_qs(self.rfile.read(length).decode('utf-8'), keep_blank_values=True)
                def field(key):
                    return data.get(key, [''])[0]
                # compare_digest evita filtrar información por tiempos de comparación.
                if not hmac.compare_digest(field('csrf').encode('utf-8'), token.encode('utf-8')):
                    return self.respond('Solicitud no autorizada', 403, 'text/plain; charset=utf-8')
                if route == '/crear':
                    repo.create(field('titulo'), field('materia'), field('fecha'))
                elif route == '/editar':
                    repo.update(int(field('id')), field('titulo'), field('materia'), field('fecha'), field('estado'))
                elif route == '/completar':
                    repo.complete(int(field('id')))
                else:
                    repo.delete(int(field('id')))
            except (ValueError, UnicodeError) as exc:
                return self.show(error=str(exc), status=400)
            # Redirección para que recargar la página no repita la operación.
            self.send_response(303)
            self.send_header('Location', '/')
            self.send_header('Content-Length', '0')
            self.end_headers()

    # Solo accesible desde el mismo equipo: no es un servicio de producción.
    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


if __name__ == '__main__':
    # Punto de entrada: la base se guarda en proyecto/datos/agenda.db.
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    with make_server(ROOT / 'datos' / 'agenda.db', args.port) as server:
        print(f'Abre http://127.0.0.1:{server.server_port} en el navegador.')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print('\nServidor detenido.')
