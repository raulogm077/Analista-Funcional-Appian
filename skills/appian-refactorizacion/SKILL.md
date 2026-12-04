---
name: appian-refactorizacion
description: "Refactorización de aplicaciones Appian: a partir de lo que documentó la ingeniería inversa (as-is/), plantea cómo debería estar hecha una aplicación existente. Escribe refactorizacion/propuesta.md: el diagnóstico de cada problema con su evidencia y la regla de buenas prácticas que incumple, la solución por capas (datos, seguridad, procesos, pantallas, integraciones), la migración y la convivencia con lo actual, la hoja de ruta y lo que falta por decidir. Úsala después de ingeniería inversa cuando se quiera plantear cómo debería estar hecha la aplicación, entera o una parte, con buenas prácticas y eficiencia, o decidir si se rehace o se evoluciona, aunque no se diga «refactorización». No documenta la aplicación (appian-reverse-engineering), no escribe requisitos ni la especificación objeto a objeto (appian-functional-analyst), no revisa un objeto suelto (appian-best-practices) y no crea ni modifica objetos (appian-best-practices)."
---

# Refactorización · Appian

Plantea cómo debería estar hecha una aplicación Appian que ya existe, entera o una parte, a partir de lo que documentó
la ingeniería inversa. Un solo documento, `refactorizacion/propuesta.md`: qué está mal hecho y por qué, cómo debería
estar, cómo se pasa de lo que hay a lo nuevo y qué falta por decidir.

`<skill>` es la carpeta de este fichero y `<p>`, la del proyecto. En Windows, `python` (o `py -3`, si `python` no arranca) en vez de `python3`.

## Qué hace y qué no

| Esta skill | Lo hace otra |
|---|---|
| Diagnostica cada problema con su evidencia en `as-is/` y la regla de buenas prácticas que incumple | Documentar la aplicación: `appian-reverse-engineering` |
| Propone la solución por capas, hasta entidades, procesos y patrones de pantalla | Bajarla a objetos, campos y nodos: el técnico de `appian-functional-analyst`, que cita cada REF |
| Dice cómo pasan los datos y cómo conviven lo viejo y lo nuevo | Requisitos y DF para el cliente: `appian-functional-analyst` |
| Aplica las reglas de buenas prácticas a la aplicación entera o a una parte | La doctrina y la revisión de un objeto suelto: `appian-best-practices` |
| — | Dibujar procesos: `appian-diagramas-bpmn` |
| — | Crear o modificar objetos en un entorno |

## Requisitos

Antes de la primera tarea: `python3 <skill>/../../requisitos.py --skill appian-refactorizacion`. Dice qué falta en el
equipo, qué se pierde y cómo se instala. Si falta algo para esta tarea, díselo una vez y sigue. Sin `requisitos.py` (copia suelta), sigue sin comprobar.

## Entradas

- **`as-is/`**, escrito por `appian-reverse-engineering`. No se vuelve a leer el entorno.
  - `as-is/datos/`: inventario, dependencias, hallazgos, procesos y lo que quedó sin verificar. Es la base del
    diagnóstico. Formato en `<skill>/../appian-reverse-engineering/references/datos.md`.
  - `as-is/LEEME.md` (entorno, versión de Appian, confianza y lo que no incluye), los documentos `01`–`11`,
    `INVENTARIO.md` y el `anexo/`: se leen para entender y se enlazan como evidencia.
  - «Base:» de la propuesta lleva la fecha del `as-is/` que da `LEEME.md`. Si el `as-is/` se rehace, la propuesta se
    revisa contra el nuevo `as-is/`: `<skill>/../appian-reverse-engineering/scripts/build_registry.py` conserva los IDs de los `H-…` y NV que reconoce del registro
    anterior. Comprueba sus cambios y los IDs listados como retirados en `datos/`; las citas de estos últimos ya no valen.
  - La extracción en bruto es interna de ingeniería inversa: no se lee ni se enlaza.
- **El alcance**: la aplicación entera o qué módulos y procesos.
- **Los límites del equipo**: plazo y lo que no se puede tocar (otras aplicaciones, contratos externos, tablas
  compartidas).

Sin `as-is/datos/inventario.json` no se empieza: primero, ingeniería inversa.

## Flujo

1. **Base.** Lee `as-is/LEEME.md` y `as-is/datos/`. Di al usuario en pocas líneas qué hay: objetos, procesos,
   hallazgos por severidad y lo que quedó sin verificar.
2. **Alcance y límites.** Si no los ha dado, pregúntalos en un solo mensaje: qué se rehace, plazo y qué no se puede
   tocar. Sin respuesta, la aplicación entera y sin plazo, y el Alcance lo dice en la línea «- **Supuestos sin
   respuesta:** …».
3. **Propuesta.** Lee entero `agents/arquitecto-refactorizacion.md` y síguelo, o pásaselo a un subagente con
   `<skill>`, `<p>`, el alcance, los límites, el apartado «Dudas de Appian» de este fichero y, en Windows, que el
   comando es `python` y no `python3`. Escribe
   `refactorizacion/propuesta.md` con `assets/plantillas/propuesta.md` y las señales de `references/senales.md`.
4. **Comprobar.** `python3 <skill>/scripts/comprobar_propuesta.py <p>`, sin errores antes de entregar: apartados y
   fichas completos, evidencia que existe en `as-is/`, reglas que buenas prácticas tiene, objetos del Diagnóstico que
   están en el inventario, cada REF con su alternativa en la Solución y los `H-…` y NV que existen. Sus avisos (una REF
   fuera de la tabla de la Hoja de ruta o sin su «Verificar H-…» antes, un hallazgo inferido marcado ✅, un hallazgo
   Alta o Media sin REF, ni Pendientes, ni la línea «- **Fuera del alcance:** H-…» del Alcance, un NV sin citar) se
   corrigen.
5. **Entregar.** En pocas líneas: qué se rehace, los problemas de prioridad Alta, la estrategia, las fases, los
   supuestos sin respuesta y lo que tiene que decidir el equipo o el cliente. Después, el analista escribe el funcional (lo que se conserva y lo que
   cambia) y el técnico, que baja a objetos cada REF.

Reglas que no se negocian:

- **Hechos del as-is, propuesta propia.** El Diagnóstico solo afirma lo que está en `as-is/` y lo enlaza; la Solución
  propone, y un objeto nuevo que proponga no está en el inventario.
- **Una REF por problema.** Si dos hallazgos tratan del mismo objeto y del mismo problema visto por dos señales (un
  proceso huérfano y sin ejecuciones), una sola REF cita los dos `H-…`. Varios hallazgos con una causa común y
  distinta severidad: una REF si la solución es una, con la prioridad del más grave y citando todos; si las soluciones
  son distintas, una REF por solución. Al revés, un hallazgo que mezcla varios problemas da una REF por problema, y
  cada una lo cita.
- **Lo pendiente no se da por hecho.** Una REF sobre un hallazgo inferido (🔶) o pendiente (❓) lo dice, y la Hoja de
  ruta pone antes «Verificar H-…». Lo que ingeniería inversa no pudo verificar y condiciona la solución va a
  Pendientes con su NV.
- **Cada regla, de buenas prácticas.** La Regla de una REF es una sección de `appian-best-practices` («BP nn §x»),
  nunca un consejo de memoria.

## Qué escribe

En `<p>`:
- `refactorizacion/propuesta.md`: la propuesta, del Diagnóstico a los Pendientes

Nada más: no toca `as-is/` ni `analisis/`.

## Dudas de Appian

Lo que no sepas con certeza de Appian se consulta en el MCP de documentación `appian-docs` (sus herramientas llevan `appian-docs` en el nombre o su descripción habla de buscar en la documentación de Appian) antes de escribirlo, nunca de memoria: si existe un componente, una función, un parámetro o un objeto, qué admite, sus límites, si depende de la licencia y desde qué versión.
- Una duda por consulta, escrita como una frase completa.
- Vale lo que diga la documentación de la versión del entorno del proyecto (va en la URL: `/help/26.6/`). Si solo lo dice una versión posterior, se avisa de que puede no estar disponible.
- Lo que se escribe a partir de la respuesta lleva la URL de la página y la versión consultadas (`/suite/help/<versión>/…`).
- Sin el MCP (también en los subagentes que no lo tengan), se consulta docs.appian.com con WebFetch o WebSearch, con la versión del entorno en la URL (`/suite/help/26.9/…`): `/latest/` es la última versión, que puede haber cambiado el nombre de la página. Si tampoco se puede, se escribe «sin verificar» y la duda pasa a pendientes.
- Qué conviene hacer (qué mecanismo elegir, cómo diseñarlo) no es una duda de documentación: se consulta en `appian-best-practices`, solo la sección que toca. Esa skill está junto a esta: `python3 <esta skill>/../appian-best-practices/scripts/seccion.py 02 4.8` imprime solo §4.8 del doc 02.

**En la refactorización**, buenas prácticas es la fuente principal: la Regla de cada REF es la sección que imprime
`seccion.py nn x`, y cada decisión de la Solución se apoya en ella (`00-solution-decisions.md` dice qué mecanismo
elegir). Al MCP de documentación se le pregunta si lo que se propone existe en la versión del entorno, que dice
`as-is/LEEME.md`, y sus límites (filas de un record type sincronizado, eventos de record, tier). Su URL va en el «Por
qué» de la Solución; lo que quede sin verificar va a Pendientes.

## Recursos

| Fichero | Cuándo |
|---|---|
| `agents/arquitecto-refactorizacion.md` | Al empezar la propuesta: criterio y pasos |
| `references/senales.md` | En el diagnóstico: qué buscar en `as-is/` y qué sección de buenas prácticas lo trata |
| `assets/plantillas/propuesta.md` | Al escribir la propuesta |
| `scripts/comprobar_propuesta.py` | Antes de entregar |
