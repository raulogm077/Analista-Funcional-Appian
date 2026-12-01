---
name: appian-prototipos
description: "Crea prototipos navegables (maquetas, mockups) de aplicaciones Appian, con componentes SAIL reales, patrones de pantalla repetibles, la marca de un cliente (la busca si solo se sabe su nombre) y capturas PNG que se enlazan en el diseño funcional. Úsala siempre que se pida un prototipo, maqueta, mockup o propuesta de pantallas navegable, sea cual sea el material de partida (primero obtiene el análisis funcional del proyecto, analisis/funcional.md, con appian-functional-analyst), capturas de las pantallas para el DF o aplicar la marca de un cliente al prototipo. No redacta requisitos ni decide el modelo de datos o la seguridad (appian-functional-analyst) y no construye en Appian (appian-best-practices): parte del funcional y, si existe, de la especificación técnica. Una maqueta para enseñar o validar es de esta skill; el código SAIL para pegar en Appian, de appian-sail-generator."
---

# Prototipos Appian

Convierte el análisis funcional de un proyecto en un **prototipo navegable de la aplicación Appian tal y como quedará construida**:

- **Replicable en Appian**: cada pantalla es un árbol de funciones SAIL reales (`a!cardLayout`, `a!gridField`, `a!wizardLayout`...) con sus parámetros y valores válidos. El validador rechaza cualquier cosa que no exista en SAIL.
- **Marca**: por defecto, el aspecto estándar de Appian (`assets/brand-appian.json`: los valores por defecto del objeto Site, sin logo ni perfil CSS). La de un cliente es un fichero de su proyecto, como sus fuentes: `<p>/prototipo/brand-<id>.json` con su logo y, si lo tiene, su perfil CSS de Appian 26.9 (`references/marca.md`).
- **Catálogo completo de Appian 26.10**: los 147 componentes de interfaz (navegadores, organigrama, vídeo, contenido web, firma, chats de IA…) se validan y se pintan con su aspecto real; `galerias/componentes/` los enseña todos, agrupados como en la documentación de Appian.
- **Genérica para cualquier proceso**: compras, subvenciones, incidencias, informes, expedientes… El kit no sabe de ningún dominio: entidades, perfiles, estados, códigos, textos, reglas y datos salen siempre del análisis funcional del proyecto. Las plantillas y las galerías enseñan técnica (cómo se resuelve una pantalla), nunca un dominio que copiar (`galerias/README.md`).
- **Patrón repetible y UX cuidada**: toda pantalla declara uno de los 12 patrones de `templates/patterns.json` y sigue `references/design-rules.md`, que es la guía de diseño: el SAIL Design System oficial de Appian, que vale para cualquier marca. El validador avisa de lo que la incumple (`UX ·`).
- **Tres usos**: demo en reunión con cliente (navegación, validaciones, diálogos), capturas PNG para el documento funcional y referencia para desarrollo (inspector SAIL + `app.json` + trazabilidad).

**Qué no hace:**
- No redacta requisitos. Lo que el análisis no dice va a `openQuestions` o a un `$assumption`, y el analista lo pregunta.
- No decide el modelo de datos ni la seguridad. Marca qué ve cada perfil y la especificación técnica dice cómo lo aplica Appian.
- No construye en Appian. El `app.json` es la referencia de pantalla para quien construye.

## Flujo

### 0. Kit y requisitos
`KIT` = la carpeta de este SKILL.md: scripts, runtime, schemas, plantillas, marca estándar y galerías vienen dentro del plugin. Todos los comandos usan `python3 $KIT/scripts/...` (en Windows, `python`) y las rutas `references/`, `templates/`, `galerias/` son relativas a `$KIT`.

Antes de la primera tarea: `python3 $KIT/../../requisitos.py --skill appian-prototipos`. Dice qué falta en el equipo, qué se pierde y cómo se instala. Si falta algo para esta tarea, díselo una vez y sigue. Sin `requisitos.py` (copia suelta), sigue sin comprobar.

### 1. Entrada: el análisis funcional (`analisis/funcional.md`)
El prototipo parte de `<p>/analisis/funcional.md`, el diseño funcional que escribe **`appian-functional-analyst`** (en este mismo plugin); `<p>` es la carpeta del proyecto. Si hay `analisis/tecnico.md`, se usa también: versión de Appian, record types y campos, y capa de seguridad de cada perfil. Si el proyecto ya existe, empieza por `python3 $KIT/../appian-functional-analyst/scripts/proyecto.py estado <p>`: versión, pantallas sin captura y pantallas validadas por el cliente.

| El usuario da… | Antes del prototipo |
|---|---|
| Un proyecto con `analisis/funcional.md` | Nada: úsalo |
| Un proyecto con el DF del cliente (`analisis/df-cliente.md`) y sin funcional | Nada: el inventario sale de sus pantallas de 2.3, con `ingesta-requisitos.md` §0.5 (la estructura general de cada registro, los filtros, cada botón y su modal) |
| Un DF o una ERS del cliente (.pptx, .docx, .pdf) | Analista en **modo «DF ya hecho»** |
| Transcripciones, correos, notas, diagramas de flujo | Analista en **modo síntesis**, sin el Word salvo que el usuario lo pida |
| Una aplicación existente que hay que cambiar | Analista en **modo evolutivo** |
| Un funcional y reuniones, correos o comentarios posteriores | Analista en **modo actualización** |
| Una pantalla que alguien explica, con o sin captura | Analista en **modo pantalla suelta**: su ficha PAN y sus historias |

Carga la skill del analista para ese paso y vuelve aquí con el funcional. Así el prototipo recibe siempre el mismo formato, con IDs estables y la fuente de cada dato.

**Retoque.** Tras una actualización, ya aplicada y comprobada (§7 de su `actualizacion.md`), el analista dice qué pantallas cambian: la línea «Pantallas afectadas (prototipo)» de `indice.py impacto`. Se rehacen y se vuelven a capturar solo esas (`capture.py … --solo`, paso 4), sin checkpoint y sin leer nada entero: de `ingesta-requisitos.md`, solo §1 con una pantalla nueva, §2 con un campo nuevo y §0.4 con una pieza pendiente; del script del proyecto, el tramo de cada pantalla (busca `PAN-` en él, con números de línea: cada una lleva su ficha en `ref`); del funcional, su ficha (`indice.py ficha <p> PAN-nn`, junto a ese `proyecto.py`); de `design-rules.md`, el apartado de lo que cambia de estructura (§6 con una pantalla nueva o un cambio de patrón, §7 un grid, §8 una ficha, §9 un formulario) y nada si solo cambian textos, campos, columnas o datos.

En un prototipo nuevo, sigue `references/ingesta-requisitos.md`: qué apartado del funcional va a qué parte del spec, el patrón de cada pantalla, el componente de cada tipo de dato y qué hacer con lo que el funcional no define.

**Brief de diseño** (antes de escribir el spec, guía §0). Para cada pantalla anota:
- la **tarea principal** del usuario y quién la usa (ocasional o experto);
- el **patrón**;
- los **bloques** que usa, del catálogo `references/bloques.md`: franja de KPI, franja de datos clave, aviso de acción, grid consolidado, grid con detalle, drilldown, selección con cards, cards-botón, comentarios, timeline…;
- qué va **en vistas o diálogos** para no cargar la pantalla.

En las fichas, decide qué áreas 1:N son vistas (máximo 7) y qué datos van en la franja de datos clave. En los listados, decide las ≤7 columnas y qué se consolida.

**Checkpoint**: presenta al usuario en un único mensaje el inventario (`Id · Pantalla · Patrón · Tarea principal · Historias`), la navegación y las preguntas abiertas, y espera confirmación. Si pidió ir directo o no está presente, sigue con la lectura más razonable y déjalo en `openQuestions` y `$assumption`.

**Marca**: si el proyecto tiene `prototipo/brand-<id>.json`, el prototipo se construye con esa marca. Si no la tiene y se sabe para qué empresa es (lo dice el usuario o `proyecto.md`), saca su configuración de marca (`references/marca.md`):
1. Busca con WebSearch («<empresa> manual de identidad corporativa», «<empresa> brand guidelines», «<empresa> logo SVG») su guía de marca o su sala de prensa y su web oficial. Solo fuentes de la propia empresa.
2. `python3 $KIT/scripts/marca.py web <url>` da sus colores, con su uso y su contraste, sus logos y sus tipografías. Si sale con 2 porque el terminal no llega a esa web, usa WebFetch pidiendo los colores en hex, la tipografía y la URL del logo. Si la guía de marca es un PDF, léela con la skill de PDF.
3. Guarda el logo como SVG en `<p>/prototipo/` (por ejemplo, `logo-web.svg`): el campo `svg` de `logos`, tal cual, o la descarga de su `url`. `crear` admite SVG o PNG con fondo transparente para fondo oscuro; el SVG es lo preferido si existe. Si solo hay JPG, busca el SVG o un PNG transparente en su sala de prensa o en su guía de marca; si no aparece, crea la marca sin `--logo` (la cabecera del prototipo va sin logo y `marca-<id>.md` lo deja pendiente).
4. Decide qué color hace cada papel: oscuro (la cabecera del site, con texto blanco), realce (la página seleccionada), acento (enlaces y botones) y botón principal. Para la cabecera, el logo en su versión para fondo oscuro. La forma (`--formas`) se elige mirando los botones y los campos de su web: esquinas rectas, `SQUARED`; redondeadas, `SEMI_ROUNDED`; píldora, `ROUNDED`. Sin ella, `SQUARED`, la de Appian.
5. `python3 $KIT/scripts/marca.py crear --id <id> --nombre "<empresa>" --fuente "<fuente>, <fecha>" --oscuro <hex> --realce <hex> --acento <hex> --logo <svg|png> <p>/prototipo/` deja en el proyecto `brand-<id>.json`, el logo, `perfil-css-<id>.txt` y `marca-<id>.md`, con lo que no llegaba a WCAG 2.2 AA ya ajustado.
6. Valida y construye con `--brand <id>` (paso 3) y pasa la auditoría de contraste (paso 4). Enseña al usuario la cabecera con su logo y el resumen de `marca-<id>.md`, y anota en el `$assumption` de `app` el supuesto que imprime `crear`: «Marca de <empresa> sacada de <fuente> el <fecha>; falta que la confirme el cliente».

Si no se sabe la empresa o no encuentras nada fiable, pide su guía de marca en el mismo mensaje del checkpoint. Sin respuesta, usa `appian`, el aspecto estándar de Appian, y anótalo en el `$assumption` de `app` («Marca: aspecto estándar de Appian; falta la del cliente»).

### 2. Escribir el `app.json`
- **Lee `references/design-rules.md` antes de escribir la primera pantalla** de un prototipo nuevo (en un retoque, lo que dice el paso 1): fondo y cards, jerarquía de títulos, paleta de estados, botones, estructura por patrón, grids y ficha. Formato: `references/spec-format.md`. Componentes y equivalencias: `references/componentes.md`.
- Usuarios, grupos y documentos de ejemplo (`users` con cargo y responsable, `groups`, `documents`) alimentan selectores, navegadores y organigrama (`references/spec-format.md`).
- `app.appianVersion`: la versión de Appian del entorno, del apartado «0. Entorno» de `analisis/tecnico.md` del proyecto. Si no existe, `26.9` con un `"$assumption"` en `app` y una pregunta abierta para confirmarla. El validador da error si una pantalla usa un componente, un parámetro o un valor más nuevos (`schemas/appian-versions.json`).
- Parte siempre del patrón de la pantalla: `templates/PNN-*.json` enseña el resultado y `templates/generar_plantillas.py`, el código con los helpers que lo produce. Copia de ahí la pantalla de ese patrón y sustituye sus textos, campos, estados y datos (un dominio genérico de expedientes) por los del proyecto. Hay 12: P01 listado, P02 vista de registro, P03 formulario, P04 asistente, P05 tarea de aprobación, P06 inicio, P07 diálogo, P08 informe, P09 maestro-detalle, P10 portada de módulo, P11 asistente de IA y P12 revisión de datos sugeridos por IA (`templates/patterns.json` dice cuándo usar cada uno). `templates/catalogo-patrones.json` los reúne en una app construible (galería para enseñar al equipo o al cliente); se regenera con `templates/generar_plantillas.py`. `galerias/bloques/` es la galería de bloques (con los patrones de 26.9: calendario, hilo de comentarios y kanban), `galerias/ia/` la de componentes de IA y `galerias/componentes/` la de los 147 componentes de Appian 26.10 (dónde ver cómo se configura cada uno); `galerias/README.md` las describe.
- **Con más de unas 10 pantallas**, el script se parte desde el principio en módulos de 3–5 pantallas (`p_listados.py`, `p_ficha_<registro>.py`, `comun.py` con los datos y las funciones comunes), y `generar_app.py` solo los une: escrito de una vez, se queda a medias.
- Datos de ejemplo realistas del dominio del proyecto (el del funcional, nunca el de una plantilla o un ejemplo), 10–20 filas en la entidad principal, todos los estados representados, los casos de los escenarios y los mismos datos en todas las pantallas. Fija `app.today` para que las fechas relativas no cambien entre demos.
- Cada pantalla lleva en `ref` su ficha PAN y en `req` las historias y el paso que cubre. Lo que el funcional no define va con `$assumption`; las dudas, a `openQuestions`.
- Define `captures` con los estados que el documento funcional necesita (errores de validación, pasos del asistente, diálogos, vistas de registro).
- Escribe el JSON con un script Python en `<p>/prototipo/`, no a mano, importando `scripts/sail_helpers.py`. El script no lleva la ruta del kit ni la del proyecto, que cambian de un equipo a otro (si uno ya escrito las lleva, cámbialas al retocarlo): recibe la del kit como argumento y, si falta, dice cómo se lanza (`sys.dont_write_bytecode = True`, para no dejar `__pycache__` en el kit; `sys.path.insert(0, sys.argv[1] if sys.argv[1:] else sys.exit("Uso: python3 generar_app.py <KIT>/scripts"))`; `from sail_helpers import *`), se lanza con `python3 <script> $KIT/scripts` y escribe el `app.json` junto a él (`Path(__file__).parent`). Cada pantalla, en su función y con `# PAN-nn` encima, para encontrarla en un retoque. Con la marca del proyecto, antes de `from sail_helpers import *`, `import sail_helpers; sail_helpers.usar_marca("<id>", sail_helpers.Path(__file__).parent)`: así los helpers usan sus colores. Los helpers ya aplican la guía:
  - listados: `filter_card` + `filter_locals` (los filtros en su tarjeta plegable, encima del grid) y `search_bar` (la búsqueda, encima del grid);
  - ficha y tarea con la estructura que da el análisis: `record_header` (banda del estado y botones, datos generales y progreso), `collapsible_section` + `collapsible_locals` (secciones desplegables y la abierta al entrar), `block_card`, `data_pairs`;
  - página: `page_header` (con `crumbs`), `hero_header`, `filter_bar`, `side_nav`, `content_card`, `section_card` (título H2 encima de la card), `subsection`, `action_banner`, `empty_state`, `link_all`, `inline_stats`;
  - datos: `key_facts`, `field_summary`, `kpi` / `kpi_strip`, `kpi_sparkline`, `kpi_progress`, `two_line`, `doc_line`, `milestone`, `duration`, `stamp_steps`, `checklist`, `leaderboard`, `user_list`;
  - listas y grids: `grid`, `gcol`, `gcol_num`, `gcol_link`, `tag` + `state_map` (paleta de estados), `state_chart_colors` (barras con el color de su estado) y `CHART` (colores de series en orden, todos con 3:1 sobre blanco), `alert_icons`, `grid_with_detail`, `grid_with_selection`, `drilldown` + `drill_link`, `chart_link`, `chart_table` (gráfico ↔ tabla, obligatorio en todo gráfico), `more_less`, `document_list`, `comments`, `dual_picklist`, `dynamic_inputs`;
  - patrones de 26.9: `calendar_month` / `calendar_week` (con `event_maps()` en `maps`), `comment_thread` (con `ATTACH_MAPS`), `kanban`;
  - cards: `cards_as_buttons`, `cards_as_info`, `call_to_action`, `choice_cards`;
  - botones: `primary` (uno por pantalla), `secondary`, `danger` (GHOST rojo con confirmación obligatoria, solo para pérdida real de datos), `tool_button`, `bl`;
  - formularios: `txt`, `par`, `date`, `dd`, `upload`, `choice_cards`, `cols`, `subsection_with_link` (revisión con «Editar»);
  - IA: `ai_agent_chat`, `ai_side_pane` + `ai_toggle` + `ai_data_chat`, `ai_records_chat`, `ai_doc_chat` + `ai_answer` + `ai_citation`, `ai_review_grid` + `ai_review_validation`, `match_quality`, `ai_notice`, `ai_feedback` (con `AI_MAPS` en `maps`);
  - diálogos P07: `dialog` (formulario a FULL; el ancho del cuadro, en `$dialogWidth`; `icon=`, el icono de su acción en el título) y `form_block` (bloques con título, icono y línea);
  - visibilidad por perfil: `por_perfil` (`$note` con la capa de seguridad de Appian que lo aplica).

  Los `generar_app.py` de `galerias/` los usan en pantallas completas; `references/bloques.md` dice cuándo usar cada bloque.
- **IA solo si el análisis la pide.** Si crees que aporta (resumir, extraer datos de documentos, buscar por significado, preguntar a los datos), propónla con `$assumption` («Propuesta: …») y el beneficio, sin quitar el flujo manual. Reglas en `design-rules.md` §14.

### 3. Validar y construir
```bash
python3 $KIT/scripts/validate.py app.json [--brand <id>]          # 0 errores obligatorio; revisa los avisos
python3 $KIT/scripts/build.py app.json -o prototipo-<app>.html [--brand <id>]
```
Sin `--brand`, la marca del proyecto si hay una sola (`brand-<id>.json` junto al `app.json`; lo dice al empezar) y, si no hay ninguna, la estándar de Appian. `--brand <id>` elige entre varias; `--brand appian` fuerza la estándar.
El validador termina con la línea «Calidad UX: N avisos». Resuelve los avisos `UX ·` (también los de contraste, que traen un color alternativo) y, si alguno está justificado, explica el motivo en un `$uxIgnore`. Las pantallas que el cliente ha validado (fichas PAN con 🔒 en el funcional; `proyecto.py estado <p>` las imprime con el `--confirmadas` listo) y no se cambian sin el visto bueno del analista: antes de cambiar el prototipo se guarda una copia `app-vX.Y.json` y se valida con `--anterior app-vX.Y.json --confirmadas PAN-02,PAN-05` (error si cambia una de esas pantallas o un diálogo que abre). `build.py` valida de nuevo, genera un único HTML autocontenido (runtime, marca, fuente Open Sans, iconos y, si la marca lo tiene, el logo embebidos: se abre sin internet), `prototipo-<app>-trazabilidad.md` (requisitos ↔ pantallas, preguntas abiertas, supuestos) y, si la marca lleva perfil CSS, `prototipo-<app>-perfil-css.txt` (para Admin Console › Branding › CSS Profiles; `design-rules.md` §1). Nunca edites el HTML generado: cambia el `app.json` y reconstruye.

### 4. Demostrar que funciona
Si hay Playwright y un navegador (ver paso 0):
```bash
python3 $KIT/scripts/smoke_test.py prototipo-<app>.html app.json      # pulsa todo; falla con errores JS o componentes sin pintar
python3 $KIT/scripts/contrast_audit.py prototipo-<app>.html app.json  # contraste WCAG 2.2 AA de cada texto, campo y gráfico: debe dar 0
python3 $KIT/scripts/capture.py prototipo-<app>.html app.json -o capturas/                        # todas: prototipo nuevo
python3 $KIT/scripts/capture.py prototipo-<app>.html app.json -o capturas/ --solo PAN-02,PAN-04   # retoque: solo las que cambian
```
Con `--solo` (el código del `ref` de la pantalla o de la vista, o su id) se capturan solo esas y `capturas/indice.md` se fusiona: cambian sus filas y las demás se quedan.
Revisa **visualmente** las capturas (Read sobre los PNG): textos cortados, columnas desalineadas, pantallas vacías, datos incoherentes. Antes de enseñar al cliente un prototipo nuevo, o un cambio de estructura, navegación o flujo, pasa la **rúbrica UX** (`references/design-rules.md` §17): 25 criterios, marcados ✅, ⚠️ o ❌ por pantalla; si puedes lanzar agentes, que la aplique uno que no haya diseñado las pantallas, con las capturas y la guía como única entrada. Corrige los incumplimientos concretos de la guía; las preferencias de estilo del revisor se valoran, pero no bloquean la entrega. En pantallas que ya la pasaron, revisa solo lo que cambia y lo que afecta (un texto puede cambiar el sentido de una acción; un color, el contraste), sin repetir lo que sigue igual. Después recorre los **criterios de aceptación** (`HU-nn.m`) de las historias de cada pantalla y comprueba en el prototipo los que se pueden ver (validaciones, visibilidad, botones, textos, estados); los que dependen de algo que el prototipo no hace (avisos, plazos, integraciones) quedan en un `$note`. Corrige el `app.json` y repite. Para flujos críticos (alta con validaciones, decisión de una tarea) haz además una prueba dirigida con Playwright rellenando campos y pulsando botones: los escenarios `ESC-nn` del funcional son los recorridos y los criterios, lo que se comprueba. El prototipo expone `window.PROTO` (espera a `PROTO.ready`): `PROTO.show("pantalla", {params: {id: 4}, view: "documentos", step: 1, state: {"local!x": …}, showValidation: true})` abre una pantalla en ese estado; después, pulsa y escribe con Playwright sobre lo visible (`page.get_by_role("button", name="Enviar")`, `page.get_by_label("Título")`). `scripts/capture.py` es un ejemplo completo.

Sin Playwright o sin navegador (los scripts salen con código 2 y dicen qué falta): valida, construye y revisa al menos el HTML generado.

### 5. Entregar
- Todo queda en `<p>/prototipo/`: el script que escribe el spec, `app.json`, la marca del cliente si la tiene (`brand-<id>.json` y su logo), el HTML, la trazabilidad y `capturas/` con `indice.md`. Di cómo abrirlo.
- Con la marca de un cliente, entrega también el perfil CSS para pegar en Admin Console, si la marca lo lleva: `prototipo-<app>-perfil-css.txt`, que `build.py` deja junto al HTML con cualquier marca. Si la marca salió de `marca.py`, entrega además `marca-<id>.md`, la guía para quien construye (el Site para copiar, el perfil CSS, la paleta, los estados, los gráficos y el logo).
- **Claude (web / escritorio)**: envía además con SendUserFile el HTML (se abre en cualquier navegador), `app.json`, la trazabilidad y las capturas. **Publícalo como artefacto solo si el usuario lo pide**: puede llevar la marca del cliente y un enlace publicado se puede compartir. Si lo pide, usa la herramienta Artifact (el fichero ya cumple el contrato de página: empieza por `<title>`, recursos embebidos, tema claro deliberado como un Site de Appian; `icon: "layout"`) y, en iteraciones, reconstruye y republica **en la misma ruta** para mantener el enlace.
- **Vuelta al documento**: cada captura va enlazada en su ficha PAN de `analisis/funcional.md`, debajo del título, con la ruta relativa desde `analisis/` (`![PAN-04 Revisar documentación](../prototipo/capturas/04-revisar.png)`). Lo hace `capture.py`, que dice cuáles ha enlazado y cuáles no tienen ficha; la línea de cada una queda en `capturas/indice.md` (sale del `ref` de la pantalla). No cuenta como cambio de la ficha: no sube la versión. Después, `comprobar.py <p>` del analista ya no avisa de pantallas sin captura.
  - Las preguntas nuevas del prototipo (`Q-nn`) se devuelven al analista, que las convierte en PC.
  - Si ya hay un Word, el analista lo regenera ahora con estas capturas (`df_docx.js`; `cambios.md` §5 del analista); si el de esta versión ya se entregó, no se pisa: sale una revisión con otro nombre (`df_docx.js <p> -o "<p>/entregables/<su nombre>-r2.docx"`, con la ruta del proyecto) y, al enviarla, `proyecto.py entregar <p> --word <ese fichero>`. Si el cliente sigue con su propio documento (modo «DF ya hecho»), entrega además las capturas con su índice para pegarlas en él.
- Resume en pocas líneas: pantallas, cobertura de historias, qué se revisó con la rúbrica UX y qué queda pendiente, y preguntas abiertas pendientes.

### Después de una demo
Los comentarios de una demo los incorpora antes el analista: informe de impacto («Feedback de una demo» de su `actualizacion.md`), con aprobación para lo que toca una pantalla validada (🔒). Con el informe aplicado:
1. Guarda la versión que se enseñó: `app-vX.Y.json`.
2. Rehaz **solo las PAN del informe**, como retoque (paso 1 del flujo). Una PAN 🔒 cuyo punto sigue «Pendiente» no se toca.
3. Valida con `validate.py app.json --anterior app-vX.Y.json --confirmadas …` y las PAN 🔒 que el informe no aprueba (`proyecto.py estado <p>` del analista da las 🔒): es error si cambia una de ellas o un diálogo que abre.
4. Construye, captura las pantallas que cambian (`--solo`, paso 4 del flujo) y sigue con «Entregar».

## Qué escribe

En `<p>`:
- `prototipo/`: el script que escribe el spec, `app.json`, las versiones enseñadas (`app-vX.Y.json`) y, si hace falta, `prototype-extensions.json`
- `prototipo/brand-<id>.json`: la marca del cliente, con su logo, `perfil-css-<id>.txt` y `marca-<id>.md`
- `prototipo/prototipo-<app>.html`: el prototipo, con su trazabilidad y, si la marca lo lleva, su perfil CSS
- `prototipo/capturas/`: las capturas PNG y su `indice.md`
- `analisis/funcional.md`: solo el enlace de cada captura en su ficha PAN; el documento es del analista

## Uso del prototipo (explícalo al entregar la primera vez)
- **Reunión**: navegación por las páginas del site, filtros, búsqueda, fichas, asistentes con validación, diálogos. Barra inferior: **Pantallas** (índice para saltar a cualquier pantalla o diálogo) y **Requisitos** (cobertura, preguntas abiertas, supuestos).
- **Documento funcional**: `capturas/*.png` + `capturas/indice.md` (pie de figura, ficha PAN, la línea que la enlaza en ella, patrón e historias). En capturas la barra del prototipo no aparece.
- **Desarrollo**: **Inspector** (tecla `I`) muestra el componente SAIL y sus parámetros al pasar el ratón y al hacer clic; los supuestos aparecen con borde naranja.

## Dudas de Appian

Lo que no sepas con certeza de Appian se consulta en el MCP de documentación `appian-docs` (sus herramientas llevan `appian-docs` en el nombre o su descripción habla de buscar en la documentación de Appian) antes de escribirlo, nunca de memoria: si existe un componente, una función, un parámetro o un objeto, qué admite, sus límites, si depende de la licencia y desde qué versión.
- Una duda por consulta, escrita como una frase completa.
- Vale lo que diga la documentación de la versión del entorno del proyecto (va en la URL: `/help/26.6/`). Si solo lo dice una versión posterior, se avisa de que puede no estar disponible.
- Lo que se escribe a partir de la respuesta lleva la URL de la página y la versión consultadas (`/suite/help/<versión>/…`).
- Sin el MCP (también en los subagentes que no lo tengan), se consulta docs.appian.com con WebFetch o WebSearch, con la versión del entorno en la URL (`/suite/help/26.9/…`): `/latest/` es la última versión, que puede haber cambiado el nombre de la página. Si tampoco se puede, se escribe «sin verificar» y la duda pasa a pendientes.
- Qué conviene hacer (qué mecanismo elegir, cómo diseñarlo) no es una duda de documentación: se consulta en `appian-best-practices`, solo la sección que toca. Esa skill está junto a esta: `python3 <esta skill>/../appian-best-practices/scripts/seccion.py 02 4.8` imprime solo §4.8 del doc 02.

**En el prototipo**, las dudas típicas son si un componente, parámetro o valor existe en `app.appianVersion`, qué admite de verdad un Site, un record type o una acción de registro antes de enseñarlo en una pantalla, y qué poner en los `$note` para desarrollo. Lo que quede sin verificar va a `openQuestions` o a un `$note`.

**Si el validador rechaza algo que la documentación confirma** para esa versión, créalo en un `prototype-extensions.json` junto al `app.json` (mismo formato que `schemas/prototype-extensions.json`: los parámetros y valores se fusionan con los del componente) con la URL en `source`. validate y build lo leen automáticamente. No edites la carpeta del plugin: puede ser de solo lectura y se sobrescribe al actualizar. Díselo al usuario para que se incorpore al plugin. La documentación complementa al validador, no lo sustituye.

## Reglas que no se negocian
- Solo funciones y parámetros SAIL reales; lo exclusivo del prototipo empieza por `$`. Nada de CSS, HTML ni componentes inventados.
- La guía de diseño manda: un solo botón SOLID por pantalla, cards blancas con sombra sobre fondo gris, títulos de sección encima de la card, ≤7 columnas por grid, áreas 1:N en vistas (no en secciones plegables, salvo que el análisis las pida así: guía §8.1) y la paleta de estados común.
- **Todo botón y enlace hace algo** en el prototipo: abre su diálogo o pantalla, cambia algo o va desactivado con su motivo en un `$note` (guía §5). Un botón que no responde parece roto en la demo.
- La estructura del registro que da el análisis (cabecera, secciones y la abierta al entrar) se reproduce tal cual (guía §8.1).
- Un patrón por pantalla; si ninguno encaja, usa el más cercano y avisa al usuario en vez de crear un layout nuevo.
- No inventar requisitos, campos ni estados. Supuestos siempre visibles (`$assumption`).
- Personas y datos ficticios; nunca datos personales reales.
- Un artefacto publicado es privado hasta que el usuario lo comparte; si el prototipo muestra información sensible del cliente, avísale antes de que lo comparta fuera del proyecto.

## Errores frecuentes
- `a!cardLayout(style: "STANDARD")` es **gris** en Appian: las cards de contenido van con `style: "NONE"` (blanco, el valor por defecto), o usa `content_card()`.
- Las secciones son de color de acento por defecto: los títulos de sección llevan `labelColor: "STANDARD"` (H2) o `"SECONDARY"` (subsecciones).
- Un tag muestra como máximo 40 caracteres: si el estado es más largo, Appian lo recorta.
- Un valor vacío se muestra como «–»: añade `|dash` a la expresión (`{rv!record.importe|eur|dash}`); los helpers `field_summary` y `key_facts` ya lo hacen.
- Anidaciones que Appian no admite (el validador las detecta): botones fuera de `a!buttonArrayLayout`/`a!buttonLayout`, `a!formLayout` o `a!headerContentLayout` anidados, cards o grids dentro de `a!sideBySideItem`, campos editables o layouts en columnas de `a!gridField`, `a!tabLayout` dentro de side-by-side o grids.
- Valores de enumerado mal escritos (`"PRIMARY"`, `"END"` en celdas de `a!gridLayoutHeaderCell`, que usa LEFT/CENTER/RIGHT): el validador indica los permitidos.
- `showWhen`, `required` y `disabled` en texto son expresiones SAIL (`"local!x = \"A\""`); el texto a mostrar usa interpolación (`"Vence el {rv!record.fechaFin|date}"`).
- Enlaces a variables anidadas: `"value": "local!exp.titulo"` con el mismo `saveInto`.
- Diálogos en `captures`: indica `hostParams` para abrirlos sobre el registro correcto.
- Precarga de formularios de edición: `local` con `"{rv!record.campo}"`, no `value` apuntando al registro.
- Restar fechas: `todate(b) - todate(a)`; sin `todate()` las fechas son texto y la resta no funciona.
- Las acciones no modifican los datos de ejemplo: enseña el resultado con un banner (`params` → `ri!`) o una captura con `state`.
- `a!styledTextEditorField` guarda HTML: el valor inicial va en párrafos `<p>…</p>`, no con saltos de línea.
- Grids con muchas columnas: el ancho declarado de cada columna se respeta y, si no caben, la tabla se desplaza en horizontal (como en Appian) y la captura corta las últimas. Deja sin `width` las columnas cortas y usa `spacing: "DENSE"`.
- Secciones plegables que deben salir abiertas en una captura: `isInitiallyCollapsed: "ri!abrir <> \"id\""` y `params: {"abrir": "id"}` en la captura.

## Marca del cliente
La marca es un fichero del proyecto: `<p>/prototipo/brand-<id>.json` y su logo, junto al `app.json`. `references/marca.md` da el formato y cómo sacarla de la guía de marca o de la web pública del cliente. `--brand <id>` en validate y build la busca junto al `app.json`; si no está, el error dice dónde ponerla. Sin `--brand`, la única que haya junto al `app.json` o, si no hay ninguna, `appian` (`assets/brand-appian.json`). Una marca nueva sale de `scripts/marca.py crear` (paso 1), que se niega a escribir en la carpeta del plugin: puede ser de solo lectura y se sobrescribe al actualizar.
