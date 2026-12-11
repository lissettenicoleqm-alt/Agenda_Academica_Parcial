# Agenda académica — U1 S6, entrega parcial

Prototipo local para organizar tareas por materia, fecha y estado.

## Requisitos
- Python 3.10 o superior (https://www.python.org/downloads/).
- Visual Studio Code (https://code.visualstudio.com/).
- Extensión Python de Microsoft (opcional para ejecución desde terminal, recomendada para depuración).
- Navegador web. No se necesitan paquetes pip, conexión a internet durante la ejecución ni servidor de base de datos externo.

## Abrir y ejecutar en Visual Studio Code (Windows)
1. Extraer el ZIP en una carpeta local. Abrir VS Code.
2. Elegir Archivo > Abrir carpeta y seleccionar `Agenda_Academica_Parcial` (la carpeta que contiene este README).
3. Instalar la extensión Python desde la sección Extensiones. Presionar Ctrl+Shift+P, elegir `Python: Select Interpreter` y seleccionar Python 3.10 o superior.
4. Abrir Terminal > Nueva terminal. Ejecutar `cd proyecto` y `python --version` (si no se reconoce python, usar `py --version`).
5. Ejecutar `python app.py` (o `py app.py`). La terminal mostrará la dirección local.
6. Abrir http://127.0.0.1:8000 en el navegador. No cerrar la terminal mientras se utilice el programa.
7. Para detenerlo, regresar a la terminal y presionar Ctrl+C. Si el puerto está ocupado, ejecutar `python app.py --port 8001` y abrir http://127.0.0.1:8001.

En macOS/Linux, usar `python3` si el comando `python` no está disponible. No se requiere configurar la base de datos: al iniciar se crea `proyecto/datos/agenda.db` automáticamente.

## Funciones de la entrega parcial
- Marcado directo de tareas completadas.
- Indicador y filtro de vencidas (fecha anterior a hoy y estado distinto de Completada).
- Exportación CSV de todas las tareas, con encabezados y protección de fórmulas.
- Se mantienen los registros existentes: el esquema SQLite no cambia.

- Reintentos limitados ante SQLite ocupado, rollback y respuesta HTTP 503 si persiste el bloqueo.

## Prueba manual sugerida
1. Registrar una tarea con título «Taller SOLID», materia «Construcción de software» y fecha de entrega 17/12/2026.
2. Comprobar que aparece como Pendiente y que aumenta el contador.
3. Abrir Editar tarea, cambiar el estado a Completada y guardar.
4. Filtrar por Completada o buscar «SOLID»; la tarea debe aparecer.
5. Detener y volver a iniciar el servidor: la tarea debe conservarse.
6. Registrar otra tarea con fecha anterior a hoy; activar Solo vencidas y comprobar que se muestra. Marcarla completada y verificar que desaparece del filtro.
7. Descargar tareas en CSV y comprobar las columnas ID, Título, Materia, Fecha y Estado.
8. Eliminar la tarea y confirmar la operación; debe desaparecer.

## Ejecutar pruebas automatizadas
Desde la carpeta `proyecto`, ejecutar `python -m unittest -v` (o `py -m unittest -v`). Se utiliza una base temporal independiente. El resultado de ejecución de este avance está en `documentos/Resultado_pruebas.txt`.

## Organización del código
- `app.py`: servidor HTTP, rutas, validación de formularios y respuestas.
- `storage.py`: creación de base de datos, validación y operaciones CRUD.
- `views.py`: generación de HTML y escape de entradas.
- `estilos.css`: interfaz adaptable a diferentes tamaños de pantalla.
- `test_app.py`: 14 pruebas de persistencia y flujo HTTP.
- `test_resilience.py`: siete pruebas de bloqueos reales de SQLite, rollback y manejo HTTP de fallos.

## Documentación de entrega
- `documentos/Plan_de_pruebas.docx`: 21 casos automatizados y cuatro manuales pendientes.
- `documentos/Diseno_detallado_actualizado.docx`: arquitectura, datos, rutas y tolerancia a fallos.
- `documentos/Bitacora_de_actividades.docx`: avance por módulo y registro individual por confirmar.
- `documentos/Articulo_de_investigacion.docx`: artículo actualizado con resultados y fuentes.
- `documentos/Resultado_pruebas.txt`: salida real de unittest.
- `documentos/Politica_de_mantenimiento.docx`: tipos de mantenimiento, gestión de cambios, respaldos, revisiones y límites de uso.

## Alcance
El avance es un prototipo local de un solo usuario. No incluye inicio de sesión, sincronización entre dispositivos, notificaciones ni despliegue público. No exponer el servidor a internet. Los porcentajes de la bitácora se refieren únicamente a los criterios de este avance; la asignación de responsables y las horas individuales requieren confirmación del grupo.

## Tolerancia a fallos
Se ejecutan hasta tres intentos por operación cuando SQLite devuelve SQLITE_BUSY. Cada conexión espera hasta 150 ms ante contención; las pausas son 100 y 200 ms. Si persiste el bloqueo, se devuelve HTTP 503; un error permanente devuelve 500. Cada intento usa una conexión nueva y las transacciones fallidas se revierten. No protege contra pérdida de disco, corrupción ni solicitudes duplicadas manualmente. Las pruebas provocan fallos solo en bases temporales. Para repetir específicamente estas pruebas, usar `python -m unittest -v test_resilience`.


## Mantenimiento
Resumen: antes de aceptar cualquier cambio se ejecuta `python -m unittest -v` (21 pruebas deben aprobar) y, antes de actualizar o cambiar el esquema, se copia `proyecto/datos/agenda.db` con el servidor detenido. La política completa está en `documentos/Politica_de_mantenimiento.docx`.
