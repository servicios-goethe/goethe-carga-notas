# Plan de mejoras / registro de pendientes

> Registro único de pendientes de **este** repo (`goethe-carga-notas`), según la
> regla de "registro único de pedidos" de la metodología estándar. Cuando exista
> el repo nuevo (`goethe-mapas`), este rol pasa a
> `PLAN_MEJORAS_WORKFLOW.md` + `BACKLOG_AJUSTES.md` allá.
>
> Contexto general: [`AUDITORIA.md`](AUDITORIA.md) ·
> [`PLAN_MIGRACION_AZURE.md`](PLAN_MIGRACION_AZURE.md)

## Estado del sistema actual

El sistema está en producción y estable tras los fixes de la última sesión.
**Decisión de Joaquín: no se toca más el GAS productivo.** El sistema nuevo se
construye **en paralelo** en Azure y, cuando esté listo, se apaga todo lo viejo
(corte). Nada de parches sobre la plataforma que se va a apagar.

## Pendientes (todos se resuelven en la migración, no en GAS)

| ID | Prioridad | Pendiente | Estado |
|---|---|---|---|
| M-01 | Alta | **Autorización por curso** (relación docente↔curso↔alumno): que cada docente solo vea y cargue **sus** cursos autorizados. Hoy cualquier docente ve cualquier curso. **En algún momento —Claude decide cuándo, según cómo avance la migración— puede convenir introducir la lectura de esa tabla de relación**; el lugar natural es el sistema nuevo (Hito 2 `DocentesAsignaciones` + Hito 3 auth por endpoint del [plan](PLAN_MIGRACION_AZURE.md)). Cierra ALTA-1 de la auditoría. | Planificado en la migración |
| M-02 | Crítica | **Cierre de carga server-side**: que una evaluación cerrada no se pueda reabrir/sobrescribir desde el backend. Cierra CRÍTICA-2. | Planificado en la migración (Hito 3) |
| M-03 | Baja | Expiración/limpieza de borradores en `localStorage`. | Planificado en la migración (Hito 4) |
| M-04 | Alta | **Endurecer networking de los Key Vaults** (2026-07-11): `kv-goethe-mapas-dev|prod` se crearon con acceso desde **todas las redes públicas** (el portal lo advierte y Joaquín pidió documentarlo para corregirlo SÍ O SÍ). Mitiga mientras tanto: RBAC exige identidad de Azure AD para leer secretos aunque la red sea pública. **Corrección en el Hito 1**, cuando existan las Container Apps: en cada vault → Networking → **Allow public access from specific virtual networks and IP addresses** → (a) habilitar **"Allow trusted Microsoft services to bypass this firewall"**, (b) agregar las IPs fijas del colegio (181.30.18.114-118, para administrar por portal) y (c) la salida (egress) de las Container Apps si hiciera falta. Alternativa más fuerte (private endpoints + deshabilitar acceso público) queda descartada por costo salvo que se pida. | **Pendiente — se ejecuta en Hito 1** |

> Nota: estos pendientes **no se parchean en GAS**. El riesgo residual (entre
> docentes; los alumnos no pueden loguear porque usan `@goethemail.net`) se
> acepta como acotado hasta el corte.

## Ya resuelto en esta sesión

- Validación server-side del `idToken` (aud + dominio).
- Cargas por curso en el servidor (mitiga el límite de payload del bootstrap).
- Jerarquía Competencia / Eje / Período; calificación conceptual con escala por
  consigna.
- Refactor del editor de consignas (borrador, nueva evaluación, duplicar).
- Avisos en modal propio (sin `alert()`/`confirm()` nativos).
- Orden alfabético de alumnos; export XLSX real.
- Cache-busting por versión (`?v=`) para el iframe de Treffpunkt.
- Fix de la race condition que perdía cargas al cambiar de curso.
- Flujo de selección gated Materia→Período→Evaluación→Curso.
- Modal bloqueante mientras cargan los registros de un curso.

## Preguntas abiertas para el ETL de export a LakeGoetheSee

Estas venían de [`integracion-sql-server.md`](integracion-sql-server.md); siguen
vigentes, pero ahora aplican al **ETL de export** (Hito 5b del plan), no al
diseño de la base del sistema (que es Azure SQL propia). Condicionan la
automatización del export:

1. **Backend del Lake**: ¿la API de LakeGoetheSee (RefreshToken/Fidu) está
   activa, en qué tecnología, y puede recibir el export? ¿O el export escribe
   directo a tablas/vistas del SQL Server on-prem?
2. **Asignatura madre**: ¿`EsMadre`/`ID_Madre` representa la materia transversal
   y la Evaluación debe colgar de ahí en el Lake?
3. **Período**: `Calificaciones.Periodo` es `int` — ¿la convención es 1/2/3
   (trimestres)? El sistema hoy usa texto ("1er Trimestre").
4. **KG**: ¿los mapas de KG califican directo a nivel Competencia (sin
   consignas) en el modelo del Lake?
5. **Matriculaciones**: ¿`Personas_Asignatura` está poblada para todos los
   niveles/materias donde se carga, o el ETL debe generarla/reportarla?
6. **Conectividad**: ¿el SQL/API del Lake es accesible desde Azure
   (brazilsouth), o es solo red interna? Define si el export corre desde Azure,
   desde on-prem, o vía un componente puente.

## Pedidos nuevos

| ID | Fecha | Pedido | Estado |
|---|---|---|---|
| M-05 | 2026-11-25 | **Distinguir "no lo resolvió" de "lo resolvió mal"** en consignas numéricas. Pedido docente: ambos valen 0 puntos, pero "no lo hizo" tiene que quedar identificado. Propuesta descartada: `-1` excluido de promedios (contradice el pedido —el docente dice que vale 0— y premia no intentar: el máximo baja y el % sube). Propuesta recomendada: el puntaje queda en **0** y la marca va **aparte**, en la columna `PudoResolver` de Cargas (ya existe en `CARGAS_HEADERS` y el frontend hoy la escribe vacía, así que **no requiere tocar GAS**). En la grilla, el docente tipea `-` en la celda → se muestra `NR` con otro color. En el sistema nuevo: columna con CHECK constraint en `Cargas` (sumar a COBERTURA_VS_CHECKLIST_GAS.md). | **En producción** (v2026-11-25.1, 2026-11-25; probado por Joaquín en `/dev/`) — decidido por Joaquín: cuenta **0** y va a la versión en producción. Se acepta `-`, `n` o `nr`; la celda muestra `NR` en violeta; el export XLSX muestra `NR`. Solo frontend, GAS sin cambios. Limitación: el teclado decimal del iPhone no tiene `-` (en escritorio y Android sí). |
| M-06 | 2026-12-02 | **Incidente: a un docente "se le perdió todo" mientras cargaba.** Pedido: autoguardado cada 20 s. Diagnóstico (reproducido con test sobre el código de producción): (1) después de un **Guardar exitoso** el re-sync vaciaba la selección y la grilla desaparecía (los datos estaban guardados, pero parecía pérdida); (2) la copia local solo se escribía al tocar "Guardar borrador": una **recarga, el cierre del iframe o el re-login por sesión vencida** (~1 h) perdían todo lo tipeado desde el último guardado. Solución: **copia local automática en cada cambio** (500 ms, y al ocultar/cerrar la página), recuperación automática al volver al curso con aviso, lo guardado en Sheets después de la copia manda, la copia se borra al confirmarse un guardado, no se mezcla entre docentes del mismo navegador; el re-sync conserva la selección. Sin cambios en GAS. **Autoguardado en Sheets cada 20 s: descartado** (ver M-07). | **En producción** (v2026-12-02.3, 2026-12-02; probado por Joaquín en `/dev/`). Estado visible: `Recordá tocar "Guardar borrador" · último cambio HH:MM` (24 h). |
| M-07 | 2026-12-02 | **Riesgo: guardados simultáneos pueden pisarse en GAS.** `upsertRows` (`Codigo.gs:190-225`) no usa `LockService`: dos guardados en paralelo calculan la misma última fila y el segundo sobrescribe las filas nuevas del primero. Hoy es poco probable (guardados manuales), pero un autoguardado a Sheets lo multiplicaría — por eso se descartó en M-06. Corregirlo es agregar `LockService` en `upsertRows` (cambio chico, pero toca GAS: decisión de Joaquín). En el sistema nuevo lo resuelven las transacciones SQL. | **Registrado** — decidir si se corrige en GAS o se acepta hasta la migración |
| M-08 | 2026-12-17 | **Importar notas de cuestionarios de Moodle a Cargas.** Moodle exporta una fila por alumno con una columna por pregunta; Cargas necesita una fila por alumno × consigna, con DNI y curso que Moodle no trae. Script `etl/moodle_a_cargas.py` (procedimiento en [ETL_MOODLE.md](ETL_MOODLE.md)): identifica por email `@goethemail.net` contra `Alumnos`, valida cantidad de preguntas, máximos, incrementos y suma contra la nota de Moodle, `-` → NR, no pisa celdas cargadas a mano ni cursos finalizados; genera un .xlsx para "Anexar a la hoja actual". Probado con datos sintéticos y leyendo el resultado con la app real. Sin cambios en la app ni en GAS. | **Disponible** — primera corrida: `EVALUACIÓN-FINAL-EP6` (2026-12-17), 85 alumnos, 1253 filas, importada y cerrada. Requirió corregir en Mapas el incremento de C06, C09 (1 → 0,5), C14 (0 → 0,25) y C15 (0,75 → 0,25): la corrección de Moodle usaba medios puntos y 1,25. Lección: antes de cada importación, comparar incrementos de Mapas con las notas de Moodle (el script lo detecta y frena). En el sistema nuevo: importador integrado (COBERTURA 6.4) |
