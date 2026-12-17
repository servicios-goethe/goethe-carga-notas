# Importar notas de un cuestionario de Moodle a la solapa Cargas

Herramienta: [`etl/moodle_a_cargas.py`](../etl/moodle_a_cargas.py) (M-08 en
[`PLAN_MEJORAS.md`](PLAN_MEJORAS.md)).

Moodle exporta **una fila por alumno** con una columna por pregunta
(`Q. 1 /1.00` … `Q. 15 /1.50`). La solapa `Cargas` necesita **una fila por
alumno × consigna**, con DNI y curso, que Moodle no trae. El script:

1. Identifica a cada alumno en la solapa `Alumnos`: primero por *ID number*
   de Moodle (si trae el DNI), después por **email** (`@goethemail.net`, el
   mismo en ambos sistemas) y, si no, por apellido y nombre (solo si hay un
   único candidato; queda marcado para revisar).
2. Toma las consignas activas de la evaluación en `Mapas` para el curso del
   alumno, ordenadas por `ConsignaOrden`: **la pregunta 1 de Moodle va a la
   consigna 1, la 2 a la 2, etc.**
3. Arma `CargaID = EvaluacionID-DNI-ConsignaID`, igual que la app.

## Qué controla (si algo falla, no genera el archivo)

- Misma cantidad de preguntas que de consignas activas.
- **Mismo puntaje máximo** en cada pregunta y su consigna.
- Cada nota dentro de rango y **múltiplo del incremento** de la consigna (si
  no, la app la marcaría inválida: ajustar el incremento en el editor de
  Consignas, por ejemplo a 0.25).
- La suma de las preguntas igual a la nota total de Moodle (detecta columnas
  corridas).
- Alumnos que no encuentra en `Alumnos`.

## Cómo resuelve los casos especiales

| Caso en Moodle | Qué hace |
|---|---|
| `-` en una pregunta (sin responder) | **No resuelto**: Puntaje 0 + `PudoResolver = NR` (M-05) |
| "Requires grading" / "Requiere calificación" | Deja esa consigna vacía y avisa |
| Intento no finalizado ("In progress") | Lo omite y avisa |
| Varios intentos del mismo alumno | Usa el de **mayor nota** (default de Moodle) y avisa |
| Fila "Overall average" | La ignora |
| La celda ya existe en `Cargas` (cargada a mano) | **No la pisa ni la duplica**; avisa |
| El curso ya tiene la carga **finalizada** | Omite todo ese curso y avisa |

Las filas salen como `borrador` (el docente revisa y finaliza desde la app),
con `DocenteEmail = importacion-moodle` para que se sepa de dónde vinieron.

## Paso a paso

1. **Moodle**: cuestionario → Resultados → Calificaciones → descargar en
   Excel o CSV (inglés o español, da igual).
2. **Planilla del sistema**: Archivo → Descargar → Microsoft Excel (.xlsx).
   **Bajarla de nuevo antes de cada importación**: el script mira la solapa
   `Cargas` de ese archivo para no duplicar; con una descarga vieja, no ve lo
   importado después.
3. **Confirmar con el docente que el orden de las preguntas de Moodle es el
   mismo que el de las consignas.** El script compara puntajes máximos, pero no
   detecta dos preguntas con el mismo máximo cambiadas de lugar.
4. Correr el script:
   ```
   pip install openpyxl
   python3 etl/moodle_a_cargas.py --moodle notas_moodle.xlsx \
       --planilla planilla.xlsx --evaluacion "EVALUACIÓN-FINAL-EP5" --salida salida/
   ```
   `--evaluacion` es el `EvaluacionID` exacto de `Mapas` (con tildes). Opcional:
   `--estado cerrado` para cargarlas ya finalizadas.
5. Leer `salida/reporte.md`: errores, avisos, alumnos sin intento y cómo se
   identificó a cada uno.
6. En la planilla, **parado en la solapa `Cargas`**: Archivo → Importar →
   Subir `cargas_para_anexar.xlsx` → **Anexar a la hoja actual**. El archivo
   no trae encabezado y las notas van como números (no se convierten en 150
   por la coma decimal).
7. Verificar en la app un curso con el docente.

Conviene importar cuando nadie esté cargando notas (riesgo M-07: un guardado
simultáneo puede pisar filas).

**Datos personales**: los archivos de Moodle y la descarga de la planilla
tienen datos de alumnos. No se suben a este repositorio (es público).
