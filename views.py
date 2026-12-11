"""Presentación HTML: el repositorio no necesita conocer la interfaz."""
from html import escape
from datetime import date
from storage import ESTADOS


def e(value):
    # Evita interpretar como HTML los textos escritos por los usuarios.
    return escape(str(value), quote=True)


def options(current, all_option=False):
    """Genera las <option> de un <select> de estados; marca la actual."""
    prefix = '<option value="">Todos los estados</option>' if all_option else ''
    return prefix + ''.join(f'<option value="{e(s)}" {"selected" if s == current else ""}>{e(s)}</option>' for s in ESTADOS)


def page(tasks, totals, token, estado='', buscar='', error='', vencidas=False):
    """Devuelve la página completa en HTML.

    tasks: lista de dicts del repositorio; totals: conteo por estado;
    token: token CSRF que se incrusta en cada formulario de modificación;
    estado/buscar/vencidas: valores actuales de los filtros (se vuelven a mostrar).
    """
    rows = []  # Un bloque <article> por tarea
    for t in tasks:
        ident = t['id']
        # Distingue las tareas vencidas y permite completarlas sin editar el formulario.
        overdue = t['fecha'] < date.today().isoformat() and t['estado'] != 'Completada'
        badge = '<span class="overdue">Vencida</span>' if overdue else ''
        quick = '' if t['estado'] == 'Completada' else f'<form method="post" action="/completar"><input type="hidden" name="csrf" value="{e(token)}"><input type="hidden" name="id" value="{ident}"><button class="quick">Marcar completada</button></form>'
        rows.append(f'''<article class="task"><div class="tasktop"><strong>{e(t['titulo'])}</strong><span class="status">{e(t['estado'])}</span>{badge}</div>
        <p>{e(t['materia'])} · Entrega: {e(t['fecha'])}</p>
        <details><summary>Editar tarea</summary><form method="post" action="/editar" class="edit">
        <input type="hidden" name="csrf" value="{e(token)}"><input type="hidden" name="id" value="{ident}">
        <label>Título<input name="titulo" required maxlength="120" value="{e(t['titulo'])}"></label>
        <label>Materia<input name="materia" required maxlength="80" value="{e(t['materia'])}"></label>
        <label>Fecha<input type="date" name="fecha" required value="{e(t['fecha'])}"></label>
        <label>Estado<select name="estado">{options(t['estado'])}</select></label><button>Guardar cambios</button></form></details>
        {quick}<form method="post" action="/eliminar" onsubmit="return confirm('¿Eliminar esta tarea?')">
        <input type="hidden" name="csrf" value="{e(token)}"><input type="hidden" name="id" value="{ident}"><button class="danger">Eliminar</button></form></article>''')
    # Todo texto del usuario pasa por e() para evitar inyección de HTML (XSS).
    results = ''.join(rows) or '<p class="empty">No hay tareas para mostrar.</p>'
    warning = f'<p role="alert" class="warning">{e(error)}</p>' if error else ''
    return f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Agenda académica</title><link rel="stylesheet" href="/estilos.css"></head>
    <body><header><div class="wrap"><span class="brand">Agenda académica</span><small>Avance 3</small></div></header><main class="wrap">
    <h1>Mis tareas</h1><p class="muted">Organiza tus entregas y revisa su estado.</p>
    <section class="stats" aria-label="Resumen"><div><span>Total</span><b>{sum(totals.values())}</b></div>{''.join(f'<div><span>{e(s)}</span><b>{totals[s]}</b></div>' for s in ESTADOS)}</section>
    {warning}<section class="panel"><h2>Nueva tarea</h2><form method="post" action="/crear" class="edit">
    <input type="hidden" name="csrf" value="{e(token)}"><label>Título<input name="titulo" required maxlength="120" placeholder="Ej. Taller SOLID"></label>
    <label>Materia<input name="materia" required maxlength="80" placeholder="Construcción de software"></label>
    <label>Fecha de entrega<input name="fecha" type="date" required></label><button>Agregar tarea</button></form></section>
    <section class="panel"><h2>Tareas registradas</h2><p><a href="/exportar">Descargar tareas en CSV</a></p><form method="get" action="/" class="filters"><label>Buscar<input name="buscar" value="{e(buscar)}" placeholder="Título o materia"></label><label>Estado<select name="estado">{options(estado, True)}</select></label><label class="check"><input type="checkbox" name="vencidas" value="1" {"checked" if vencidas else ""}> Solo vencidas</label><button>Filtrar</button><a href="/">Limpiar</a></form>{results}</section></main></body></html>'''
