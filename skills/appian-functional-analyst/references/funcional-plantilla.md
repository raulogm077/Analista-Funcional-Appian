# Análisis funcional (`analisis/funcional.md`)

Es lo que el cliente valida. De aquí sale el DF en Word (`df_docx.js`) y lo leen el prototipo y la
especificación técnica. Los fragmentos de los apartados 4, 5, 9 y 11 son de un caso ficticio (solicitudes de
autorización) y tienen el formato exacto que leen los scripts.

## Lo que leen los scripts

- Cabecera: `# <Proyecto> — Diseño funcional` y la línea `Versión: 1.0 · Estado: borrador`
  (estados: borrador, en validación, validado).
- Apartados `## N. Título` con los números de abajo; dentro, `### …` libre.
- **Ficha**: `**HU-07 — Título**` y, en la misma línea, el comentario de trazabilidad
  `<!-- ✅ FU-03 00:14:32; FU-05 -->`. Llega hasta la siguiente ficha o título.
- **Fila**: `| AV-03 | … |`, con la trazabilidad en un comentario dentro de la última celda.
- **Criterio**: `` - `HU-07.1` Dado…, cuando…, entonces… ``, en una línea y dentro de su historia (o `` `INT-02.1` ``,
  dentro de la ficha de un intercambio). Cómo se escribe, en el apartado 4.
- **Trazabilidad**: el comentario lleva el estado y las fuentes. El Word no lo enseña.

  | | Estado |
  |---|---|
  | 🔒 | Validado: el cliente lo aprobó por escrito o en la revisión del DF |
  | ✅ | Decidido: lo dice una fuente |
  | 🔶 | Inferido de lo que dicen las fuentes |
  | ⚠️ | Propuesta o pendiente: tiene su PC |
  | ❓ | No se sabe: tiene su PC |

- **IDs estables**: no se renumeran ni se reutilizan; el siguiente libre lo da `indice.py siguientes`.
  Lo que deja de valer se tacha y dice qué lo anuló, y el Word no lo enseña:
  `**~~HU-11~~ — Título** Anulada por D-02`, `| ~~PC-03~~ | … | Respondida por D-01 |`,
  `` - ~~`HU-07.2`~~ Anulado por D-04: ~~texto~~ ``.

## Lo que no va en el DF

El cliente lo lee para decidir si es lo que quiere. Por eso:
- Las fuentes, los estados y los nombres de las personas van solo en los comentarios.
- Los IDs de otras skills (hallazgos H-…, NV-… y REF-…), solo en el comentario, dentro de su cita: «[FU-01 H-DAT-01]».
- Nada de Appian: ni objetos, ni componentes, ni términos técnicos. Eso es la especificación técnica.
- Lo que está pendiente se dice en la frase que afecta, «(pendiente: PC-04)», y se pregunta en el 11.
- Los campos que solo sirven a la lógica de la aplicación no van: solo los datos que el cliente reconoce,
  aunque no salgan en ninguna pantalla.
- Se escribe como dice `redaccion.md`.

## Apartados

### 1. Objetivo y alcance
Qué problema hay hoy, qué se construye y qué cambia para el cliente, en dos o tres párrafos. Lo que queda
fuera, con su motivo y la fase en que irá. Tabla `Término · Significa` con las palabras del cliente que
tienen un significado preciso.

### 2. Perfiles
Tabla `Perfil · Quién es · Qué hace en la aplicación`. Un perfil es un grupo de personas, no una persona.
Normalmente de 3 a 6. Los nombres de esta tabla son los que usan las historias, las pantallas y los
carriles del diagrama.

### 3. Proceso
Por cada proceso, `### 3.n <Proceso>`:
- La imagen completa del diagrama, `![Proceso de …](diagramas/<proceso>.png)`, que dibuja `appian-diagramas-bpmn`. Aunque quede pequeña, se conserva su resolución para ampliar; el Word añade «Ver detalle» al `.drawio` de la misma carpeta si existe. Entrega ese editable junto al documento, conservando la estructura de carpetas.
- Una ficha por paso, con el mismo `ACT-nn` que el diagrama. Tabla `Quién · Empieza cuando · Pantalla ·
  Plazo` y un párrafo con lo que hace. Si decide algo, una línea por opción y adónde lleva. Los plazos y
  los avisos (AV-nn) van en el paso, y solo ahí: las historias y los escenarios citan el paso en vez de
  repetir la cifra. En «Quién», el perfil, «Aplicación» si es automático (el mismo nombre que su carril en el
  diagrama) o el organismo de fuera. En «Pantalla», `PAN-nn`, «—» si lo hace la aplicación o «Fuera de la
  aplicación».

Después de los procesos:
- **Estados**: tabla `Estado · Qué significa` y tabla `De · A · Quién · Paso`, donde «Paso» es el ACT que
  hace el cambio (lo que pasa en él ya está en su ficha). Con 3 o más estados, el diagrama de estados
  (`mermaid-diagrams.md`). Un estado que la aplicación actual no guarda (`as-is/`) se escribe como lo entiende el
  cliente; cómo se guarda y qué pasa con lo que ya hay es del técnico (§5 y §3).
- **Escenarios**: de 3 a 6 fichas `ESC-nn`, cada una contada como una historia corta con un caso concreto
  (quién, qué pide, qué pasa) y la línea `Pasos: ACT-01, ACT-02…`. Uno por camino: el normal, una
  devolución, un rechazo, un plazo vencido. Son lo que mejor entiende el cliente y después sirven de
  pruebas de extremo a extremo.

### 4. Funcionalidades
Historias agrupadas por área (`### Área`). Cada una:
1. Título `**HU-nn — Verbo y objeto**` con su trazabilidad.
2. Tabla `Perfil · Pantalla · Paso · Prioridad`. El perfil es el de §2; «Aplicación» si lo hace la propia aplicación
   (sin darla de alta en §2). Pantalla y paso, el ID o «—». Prioridad: Imprescindible
   o Deseable; si las fuentes no priorizan, la que se propone, inferida (`prioridad 🔶`), y la priorización propuesta
   va a la fila de supuestos del 11, nunca «Pendiente»; con una aplicación existente (`as-is/`), «—» en lo que ya hace. Si es nueva, cambia o se conserva no se
   escribe: lo deriva `indice.py cambios` (`cambios.md`). Si la historia corrige un hallazgo, su cita va en la
   trazabilidad, no en el DF: `**HU-02 — …** <!-- ✅ FU-03 00:09:20; [FU-01 H-DAT-01] -->`.
3. «Como <perfil>, quiero <qué> para <para qué>.»
4. Descripción con sus reglas, en frases cortas; si hay varios casos, uno por línea. Lo que ya dice una
   regla común se cita («Se aplica RB-01»).
5. «Se acepta si:» y los criterios `HU-nn.m`, uno por comportamiento. Cada uno, una línea con tres partes: «Dado
   <la situación de partida>, cuando <lo que hace el perfil o lo que ocurre>, entonces <lo que se puede comprobar
   en la aplicación>»; «Dada», «Dados» o «Dadas», según lo que siga. En palabras del cliente y sin pasos de pantalla
   (pulsar, rellenar): «cuando la reenvía», no «cuando pulsa Reenviar»; los datos, con el nombre que les da el
   cliente. Un solo «cuando»: si no cabe en una frase, son dos criterios. Los textos literales (un mensaje, un
   estado), entre comillas. Toda acción que borre o anule algo dice su confirmación literal; si no se sabe,
   se propone y va a la fila de supuestos del 11. Lo que depende de la fecha de hoy se escribe con una fecha fija («Dado que hoy es el 15/03/2026…»);
   el técnico prueba así la lógica que depende de la fecha (caso de prueba de regla, §14); su efecto (no se guarda,
   no arranca el proceso, sale el mensaje) se prueba en su capa. Con las tres partes, un script escribe la prueba de cada criterio en Gherkin, sin interpretarlo. Los
   criterios que ya estaban escritos de otra forma (un análisis anterior, el DF del cliente) se quedan como están
   y se reescriben así cuando cambian.

Cada registro con ficha tiene, además, su **historia general** («Consultar la ficha de la solicitud»), aunque nadie la
pida: la estructura del registro, con un criterio para la cabecera (qué datos, estado y botones muestra), otro para las
secciones (cuáles y en qué orden) y otro para la que está abierta al entrar, en la ficha y en la tarea. Lo de cada
sección va en su historia.

```markdown
**HU-03 — Subsanar una solicitud** <!-- ✅ FU-01 00:15:30 -->

| Perfil | Pantalla | Paso | Prioridad |
|---|---|---|---|
| Unidad solicitante | PAN-03 | ACT-06 | Imprescindible |

Como unidad solicitante, quiero corregir la solicitud devuelta para que siga su curso sin empezar de nuevo.

Se acepta si:
- `HU-03.1` Dada una solicitud devuelta, cuando la unidad solicitante la reenvía, entonces vuelve a «En revisión» con el mismo número.
- `HU-03.2` Dada una solicitud en revisión, cuando la unidad solicitante intenta cambiarla, entonces no puede.
```

Al final, `### Reglas comunes`: tabla `ID · Regla · Historias` con las `RB-nn` que afectan a varias
historias. Una regla de una sola historia va en su historia.

### 5. Pantallas
Una ficha `PAN-nn` por pantalla, vista o diálogo:
- La captura del prototipo, `![PAN-04 Revisar documentación](../prototipo/capturas/04-revisar.png)`, o
  varias si la pantalla tiene estados que el cliente debe ver (pasos, vistas, errores). Las pone el prototipo.
- Para qué sirve, quién entra y desde dónde se abre, en una o dos frases.
- Tabla `Parte · Qué permite · Quién`. Lo que ve cada perfil dentro de la pantalla (un filtro, una columna, un botón)
  va aquí y lleva un criterio en su historia, con su escenario: así llega a la issue de la pantalla y el QA lo prueba.
- `Historias: HU-04, HU-05.`

```markdown
**PAN-03 — Registrar o subsanar solicitud** <!-- ✅ FU-01 00:04:10 -->

![PAN-03 Registrar o subsanar solicitud](../prototipo/capturas/03-solicitud.png)

Formulario de la solicitud. Se abre con «Nueva solicitud» o desde la tarea de subsanar.

| Parte | Qué permite | Quién |
|---|---|---|
| Comentario del técnico | Leer lo que falta, solo al subsanar | Unidad solicitante |
| Documentos | Adjuntar la memoria y el plano | Unidad solicitante |

Historias: HU-03.
```

Cuando el cliente valida una pantalla, pasa a 🔒: el prototipo ya no la cambia sin el visto bueno del analista.

Lo que hace cada parte está en las historias. Cómo está compuesta (componentes, columnas, campos) está en
el prototipo. Aquí no se repite.

### 6. Información que gestiona
Por entidad de negocio, `### 6.n <Entidad>`:
- Qué es, cuántas hay y cuánto tiempo se conservan.
- Tabla `Dato · Qué significa · Formato · Obligatorio · Dónde se ve`. «Dónde se ve»: las pantallas, o
  «No se muestra: …» con para qué sirve.
- Las relaciones, en una frase.

Al final, `### 6.n Listas de valores`: `Lista · Valores · Quién la mantiene`.

### 7. Avisos
Tabla con IDs `AV-nn`: `ID · Cuándo · A quién · Qué dice · Cómo llega`. «Cómo llega»: correo, tarea o los dos.

### 8. Documentos e informes
Tabla con IDs `DOC-nn`: `ID · Qué es · Quién lo genera o lo sube · Cuándo · Formato`. Si no hay, «No hay.».

### 9. Relación con otros sistemas
Tabla con IDs `INT-nn`: `ID · Sistema · Qué se intercambia · Cuándo · Si falla`. Si no hay, «No hay.». Un
intercambio con reglas (qué pide el otro sistema, qué devuelve, qué pasa con cada error) va en una ficha debajo de la
tabla, en vez de en una fila, con criterios `INT-nn.m` que se escriben y se prueban como los de una historia. Las
historias siguen siendo de personas.

```markdown
**INT-02 — Comprobar el organismo en su registro** <!-- ✅ FU-04 00:12:00 -->

| Sistema | Cuándo | Qué pide | Qué devuelve | Si falla |
|---|---|---|---|---|
| Registro de organismos | Al enviar la solicitud | El código del organismo | Si está de alta | Se envía y se comprueba al revisarla |

Se acepta si:
- `INT-02.1` Dada una solicitud con un organismo de baja en su registro, cuando la unidad solicitante la envía, entonces no se envía.
```

### 10. Condiciones de uso
Una línea por tema, en lenguaje del cliente: personas que la usan y cuántas a la vez, volumen y
crecimiento, conservación y borrado, carga inicial, horario y tiempo máximo sin servicio, idiomas,
accesibilidad, móvil, personas de fuera de la organización, quién mantiene las listas, días hábiles o
naturales. Lo que no se sabe y cambia la solución, el alcance o una regla de negocio es un PC; lo demás que se propone,
a la fila de supuestos del 11. De aquí sale el apartado Entorno de la especificación técnica.

### 11. Pendiente de confirmar
Tabla con IDs `PC-nn`: `ID · Pregunta · Opciones · A quién · Afecta a`. Una pregunta por fila, cerrada y con opciones
cuando se puede. Lo respondido se tacha con la decisión que lo responde. El Word solo enseña las abiertas.

Los supuestos van juntos en una sola fila: lo que se propone sin fuente y no cambia la solución, el alcance ni una
regla de negocio (un texto literal, un dato de entorno, la prioridad propuesta). En «Pregunta», «Damos por buenos estos
supuestos salvo que nos digáis otra cosa:» y cada uno con su pieza entre paréntesis, separados por punto y coma; en
«Opciones», «De acuerdo / Indicad cuál cambia». Las piezas que dependen de uno citan esa fila como cualquier PC. Lo que
cambia la solución, el alcance o una regla de negocio lleva su propia fila.

```markdown
| ID | Pregunta | Opciones | A quién | Afecta a |
|---|---|---|---|---|
| PC-02 | ¿Qué pasa si la unidad no subsana en 10 días hábiles? | Se archiva / Se le recuerda cada 10 días | Responsable de la unidad | ACT-06, HU-03 <!-- ❓ FU-03 00:16:20 --> |
```

Las preguntas nuevas del prototipo (Q-nn de su trazabilidad) son PC con la PAN en «Afecta a» y
`<!-- ❓ prototipo Q-03 -->`. Una decisión tomada sin respuesta, en lo que no requiere aprobación, va a la fila de
supuestos con la opción aplicada; si cambia la solución, el alcance o una regla de negocio, a su propia PC «Supuesto:
¿confirmas que…?», con la opción aplicada primero.

Lo que ingeniería inversa no pudo verificar y tiene que resolver negocio (un NV de `as-is/` cuyo «Qué hace falta»
empieza por «Negocio») es también un PC: la pregunta en palabras del cliente, sin objetos de Appian, y la cita en el
comentario de su fila (`<!-- ❓ [FU-01 NV-PRO-01] -->`). Así llega al guion de la próxima reunión.

### Anexo. Quién puede hacer qué
Lo genera `indice.py derivadas --escribir` a partir del 5. No se edita a mano.
