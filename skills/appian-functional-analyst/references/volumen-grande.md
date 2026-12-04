# Muchas fuentes o una aplicación grande

Cuándo: más de unas 5 reuniones largas para arrancar, más de 5 procesos o el análisis base de una aplicación existente
(§4). Probado con 25 reuniones (≈27.000 líneas), una aplicación de 5 módulos y, para el DF del cliente, 24 reuniones
(≈250.000 palabras).

## 1. Una nota por fuente, antes de escribir
Nadie retiene 25 reuniones a la vez. Primero una nota por fuente en `notas/FU-xx.md`, proporcional a la fuente (siempre más
corta que ella, sin dejar fuera decisiones, cambios ni preguntas) y solo con las secciones de esta lista con contenido:
Resumen · Hablantes → rol (la única con nombres) · Decisiones (con cita y rol que decide) · Perfiles ·
Procesos, pasos y estados · Pantallas (partes, datos, filtros, acciones, quién ve qué, textos literales) ·
Datos · Reglas · Avisos, documentos y otros sistemas · Condiciones de uso · Contradicciones y cambios de
criterio · Pendientes · Fuera de alcance. Todo con cita `[FU-xx hh:mm:ss]`; en un análisis nuevo, con `ingesta-fuentes.md`.
Para el DF del cliente, además: Actividades (quién, cuándo empieza, cada acción con su nombre exacto y el estado al
que lleva) · Reglas que valen para todo el proceso · Avisos con su texto, si se dice · Integraciones (qué se pide y qué
devuelve cada sistema) · Cifras para los indicadores. La cabecera de la nota dice si la fuente es del cliente o interna
(`ingesta-fuentes.md` §3) y qué reunión anterior sustituye, si cambia de criterio.

Si la sesión permite lanzar agentes, reparte las fuentes en bloques **cronológicos** de unas 20.000 a 25.000
palabras (el catálogo las cuenta): las fuentes pequeñas se juntan con las siguientes y una que supera el bloque se lee
por tramos conservando sus citas. Si no, fuente a fuente, guardando cada nota antes de seguir. Las duplicadas que el
catálogo marca explícitamente como cubiertas por otra no se vuelven a leer.

Las notas son extracción, no redacción: si la sesión deja elegir el modelo de los agentes, uno más barato basta (en
Claude Code, `model: "sonnet"`). Cuesta: cada bloque gasta del orden de 150.000 tokens, porque cada agente lee su
bloque entero; con 20 o más reuniones, avisa antes al usuario. A cada agente, este encargo, con su bloque y su carpeta:

```text
Lee entera cada fuente de tu bloque (<ficheros de fuentes/>) y escribe su nota en <p>/notas/FU-xx.md, en castellano.
Cabecera: «# FU-xx · <título> · <fecha>», si es del cliente o interna y qué reunión anterior sustituye, si cambia de
criterio. Después, solo las secciones con contenido, en este orden: <la lista de arriba, con las del DF del cliente si
lo hay>. Cada dato con su cita [FU-xx hh:mm:ss]; los nombres de las personas solo en «Hablantes → rol»; lo demás, por
su rol. Siempre más corta que la fuente, sin dejar fuera decisiones, cambios ni preguntas. No escribas nada más.
Devuelve en cinco líneas qué fuentes has hecho y las contradicciones con fuentes anteriores que has visto.
```

## 2. Checkpoint
El resumen del paso 2 del SKILL.md se hace desde las notas. Propón ahí los módulos (uno por proceso o
área). Fija un módulo dueño por cada concepto y contradicción compartidos: lo redacta y resuelve una vez;
los demás lo citan por su ID. Una contradicción no desaparece al unir los módulos.

## 3. Lo común y los módulos
1. Escribe tú lo común del funcional: §1, §2 y §10, y del técnico: §0, §1, §4, §10 y §11.
   Fija perfiles y términos para todos.
2. Da a cada módulo un **rango de IDs** propio para que no choquen, por ejemplo:

   | Módulo | ACT | HU | PAN | AV | PC |
   |---|---|---|---|---|---|
   | M1 | 01–19 | 01–39 | 01–19 | 01–09 | 01–19 |
   | M2 | 20–39 | 40–79 | 20–39 | 10–19 | 20–39 |

   Reparte también rangos para RB, INT, DOC, DT y PT, y los subapartados técnicos `3.n` y `6.n`.
   Un ID de un concepto compartido pertenece al módulo dueño, aunque otros lo citen.

3. Cada módulo (tú o un agente por módulo) escribe `modulos/Mx-funcional.md` con los apartados
   `## N. Título` del funcional que le tocan (3, 4, 5, 6, 7, 8, 9, 11) y solo su parte, siguiendo
   `funcional-plantilla.md`. Busca en **todas** las notas, porque la información de un módulo está
   repartida, y se queda con la última decisión. Cada cambio de criterio es una fila
   `| D-? | fecha | fuente | tipo | … |` en un apartado `## Decisiones` del módulo.
4. Une:
   ```bash
   python3 <skill>/scripts/unir_modulos.py <p> modulos/M*-funcional.md --escribir
   python3 <skill>/scripts/indice.py derivadas <p> --escribir
   python3 <skill>/scripts/comprobar.py <p> --fuentes <p>/fuentes/
   ```
   `unir_modulos.py` añade cada apartado al del proyecto y numera las decisiones por fecha.
5. Escribe tú los escenarios que cruzan módulos. Después, cada reunión nueva entra con `actualizacion.md`.

La especificación técnica se escribe igual, con `modulos/Mx-tecnico.md`, cuando el funcional esté estable.

## 4. Una aplicación existente entera (análisis base)
Antes de cualquier evolutivo, el análisis base tiene **toda** la aplicación, coherente y con detalle (E1), desde
`as-is/` y, si existe, el DF del cliente (modo «DF ya hecho»):
- Un módulo por proceso o área de `as-is/` (sus documentos de procesos, pantallas, datos y reglas), cada uno con su
  rango de IDs como arriba y, si la sesión permite agentes, en paralelo. Cada módulo lee solo los documentos de su área
  y `as-is/datos/`.
- Historias con criterios y escenarios que describen el comportamiento real con su evidencia: ✅ si es directa, 🔶 si es
  inferida; nada es 🔒 salvo lo que venga de un DF validado. Las historias de lo que ya existe no llevan prioridad («—»).
- Es la versión 1.0, sin unidad de cambio: construida y en producción por definición (`cambios.md`). El Word, solo si se
  pide.

## 5. El DF del cliente con muchas fuentes
Las notas de 20 reuniones no caben junto con las plantillas en el contexto de quien escribe el DF. Entre las notas y
la redacción va un paso:
1. **El esqueleto de lo vigente**, `notas/00-esqueleto.md`, desde todas las notas (tú o un agente): los roles; los
   estados; las actividades con su ACT, su rol y cada acción con su nombre exacto y el estado al que lleva; las
   pantallas por área con su nombre exacto (también los modales y las secciones de cada registro); las reglas comunes
   con su título, solo las que mueven el flujo (lo de una sección va con su pantalla); los correos con su NOT y su
   nombre; las contradicciones con la decisión que vale y su cita. Cada cambio de criterio, ya como fila D de
   `decisiones.md`.
2. **La redacción repartida**: un agente para 1, 2.1 y 2.2; uno por área de pantallas de 2.3; uno para 2.4 a 2.6. Cada
   uno lee el esqueleto, las notas que le tocan y `df-cliente-plantilla.md` (solo su sección), y escribe
   `analisis/partes/<n>.md` y sus filas de fuentes y de pendientes. **El esqueleto es el contrato**: los nombres de
   pantallas, reglas, acciones y correos se copian de él, ni se traducen ni se inventan; lo que falte en él se pide a
   quien reparte, no se crea.
3. **Unir** las partes en `df-cliente.md`, en el orden de la plantilla; borrar `analisis/partes/` (la carpeta no se
   queda en el proyecto) y `comprobar.py <p> --df-cliente`, que encuentra lo citado por un nombre que no existe.
