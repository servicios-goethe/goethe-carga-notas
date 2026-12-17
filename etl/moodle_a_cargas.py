#!/usr/bin/env python3
"""Convierte el reporte de calificaciones de un cuestionario de Moodle (una fila
por alumno, una columna por pregunta) en filas de la solapa Cargas (una fila
por alumno x consigna), listas para anexar a la planilla del sistema.

Uso:
  python3 moodle_a_cargas.py --moodle cuestionario.xlsx --planilla planilla.xlsx \
      --evaluacion "EVALUACIÓN-FINAL-EP5" --salida carpeta/

  --planilla es la descarga completa de la planilla del sistema
  (Archivo > Descargar > Microsoft Excel): se leen las solapas Alumnos, Mapas
  y Cargas. Ver docs/ETL_MOODLE.md.

Es todo o nada: si encuentra un error, escribe solo el reporte y no genera el
archivo para anexar.
"""
import argparse
import csv
import datetime as dt
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

try:
    import openpyxl
except ImportError:  # pragma: no cover
    sys.exit("Falta openpyxl: pip install openpyxl")

CARGAS_HEADERS = [
    "CargaID", "EvaluacionID", "ConsignaID", "DNI", "Curso", "DocenteEmail",
    "Puntaje", "UsoMaterial", "PudoResolver", "Observacion", "EstadoCarga",
    "FechaGuardado", "FechaCierre", "EstadoAlumno",
]
NO_RESUELTO = "NR"
TOLERANCIA = 0.001

# Encabezados de Moodle en ingles y en español.
COLUMNAS_MOODLE = {
    "apellido": ["last name", "surname", "apellido(s)", "apellidos", "apellido"],
    "nombre": ["first name", "nombre"],
    "email": ["email address", "dirección de correo", "direccion de correo", "correo electrónico", "email"],
    "id": ["id number", "idnumber", "número de id", "numero de id", "número id"],
    "estado": ["status", "estado"],
    "finalizado": ["completed", "finalizado", "completado"],
    "nota": ["grade", "calificación", "calificacion"],
}
ESTADOS_FINALIZADOS = {"finished", "finalizado", "terminado"}
REQUIERE_CALIFICACION = {"requires grading", "requiere calificación", "requiere calificacion"}
# En el reporte de Moodle, "-" en una pregunta de un intento finalizado es
# "sin responder": se carga como No resuelto (vale 0, queda marcado NR).
SIN_RESPONDER = {"-", "–"}
PREGUNTA = re.compile(r"^(?:q|p|pregunta)\.?\s*(\d+)\s*/\s*([\d.,]+)$", re.IGNORECASE)


def normalizar(texto):
    texto = unicodedata.normalize("NFD", str(texto or "").strip().lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", texto)


def clave_dni(valor):
    texto = str(valor or "").strip()
    if re.fullmatch(r"\d+\.0", texto):
        texto = texto[:-2]
    return re.sub(r"[^0-9a-z]", "", normalizar(texto))


def numero(valor):
    """Numero desde '1.50', '1,50' o un float de Excel; None si no es numero."""
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor or "").strip().replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return None


def texto_celda(valor):
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def es_multiplo(valor, paso):
    return paso > 0 and abs(valor / paso - round(valor / paso)) < TOLERANCIA


def leer_tabla(ruta, hoja=None):
    """Lista de filas (listas de celdas) desde xlsx, csv o tsv/txt."""
    ruta = Path(ruta)
    if ruta.suffix.lower() in {".xlsx", ".xlsm"}:
        libro = openpyxl.load_workbook(ruta, data_only=True, read_only=True)
        if hoja is None:
            ws = libro.worksheets[0]
        else:
            nombres = {normalizar(n): n for n in libro.sheetnames}
            if normalizar(hoja) not in nombres:
                raise SystemExit(f"La planilla no tiene la solapa '{hoja}' (tiene: {', '.join(libro.sheetnames)}).")
            ws = libro[nombres[normalizar(hoja)]]
        return [list(fila) for fila in ws.iter_rows(values_only=True)]
    texto = ruta.read_text(encoding="utf-8-sig")
    separador = "\t" if "\t" in texto.splitlines()[0] else (";" if texto.splitlines()[0].count(";") > texto.splitlines()[0].count(",") else ",")
    return [fila for fila in csv.reader(texto.splitlines(), delimiter=separador)]


def a_diccionarios(filas):
    encabezados = [texto_celda(h) for h in filas[0]]
    salida = []
    for fila in filas[1:]:
        if not any(texto_celda(c) for c in fila):
            continue
        salida.append({h: (fila[i] if i < len(fila) else None) for i, h in enumerate(encabezados) if h})
    return salida


def columna(encabezados, clave):
    candidatos = COLUMNAS_MOODLE[clave]
    for indice, encabezado in enumerate(encabezados):
        base = normalizar(encabezado).split("/")[0].strip()
        if base in candidatos:
            return indice
    return None


def aplica_al_curso(fila_mapa, curso, nivel):
    curso_mapa = texto_celda(fila_mapa.get("Curso"))
    if curso_mapa == curso:
        return True
    if curso_mapa in ("", "*"):
        nivel_mapa = texto_celda(fila_mapa.get("Nivel"))
        return not nivel_mapa or nivel_mapa == nivel
    return False


def consigna_activa(fila_mapa):
    return normalizar(texto_celda(fila_mapa.get("ConsignaActiva")) or "true") not in {"false", "0", "no", "n"}


def leer_moodle(ruta):
    filas = leer_tabla(ruta)
    encabezados = [texto_celda(h) for h in filas[0]]
    idx = {clave: columna(encabezados, clave) for clave in COLUMNAS_MOODLE}
    faltan = [c for c in ("apellido", "nombre", "email") if idx[c] is None]
    if faltan:
        raise SystemExit(f"No encuentro en el archivo de Moodle las columnas: {', '.join(faltan)}. Encabezados: {encabezados}")
    preguntas = []
    for indice, encabezado in enumerate(encabezados):
        m = PREGUNTA.match(encabezado.strip())
        if m:
            preguntas.append({"indice": indice, "numero": int(m.group(1)), "max": numero(m.group(2)), "titulo": encabezado})
    if not preguntas:
        raise SystemExit("No encuentro columnas de preguntas (tipo 'Q. 1 /1.00' o 'P. 1 /1,00').")
    intentos = []
    for numero_fila, fila in enumerate(filas[1:], start=2):
        def celda(clave):
            i = idx[clave]
            return texto_celda(fila[i]) if i is not None and i < len(fila) else ""
        if not celda("email") and not celda("apellido"):
            continue  # fila vacia o "Overall average" / "Promedio general"
        if normalizar(celda("apellido")) in {"overall average", "promedio general", "promedio total"}:
            continue
        intentos.append({
            "fila": numero_fila,
            "apellido": celda("apellido"),
            "nombre": celda("nombre"),
            "email": celda("email").lower(),
            "id": celda("id"),
            "estado": celda("estado"),
            "finalizado": celda("finalizado"),
            "nota": numero(fila[idx["nota"]]) if idx["nota"] is not None and idx["nota"] < len(fila) else None,
            "respuestas": [fila[p["indice"]] if p["indice"] < len(fila) else None for p in preguntas],
        })
    return preguntas, intentos


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--moodle", required=True, help="Reporte de calificaciones del cuestionario (xlsx, csv o tsv)")
    parser.add_argument("--planilla", required=True, help="Descarga .xlsx completa de la planilla del sistema")
    parser.add_argument("--evaluacion", required=True, help="EvaluacionID exacto de la solapa Mapas")
    parser.add_argument("--salida", required=True, help="Carpeta donde escribir el resultado")
    parser.add_argument("--docente", default="importacion-moodle", help="Valor para la columna DocenteEmail")
    parser.add_argument("--estado", choices=["borrador", "cerrado"], default="borrador")
    args = parser.parse_args()

    errores, avisos = [], []
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)

    alumnos = a_diccionarios(leer_tabla(args.planilla, "Alumnos"))
    mapas = a_diccionarios(leer_tabla(args.planilla, "Mapas"))
    cargas_existentes = a_diccionarios(leer_tabla(args.planilla, "Cargas"))
    preguntas, intentos = leer_moodle(args.moodle)

    filas_eval = [f for f in mapas if texto_celda(f.get("EvaluacionID")) == args.evaluacion]
    if not filas_eval:
        similares = sorted({texto_celda(f.get("EvaluacionID")) for f in mapas if normalizar(args.evaluacion)[:6] in normalizar(texto_celda(f.get("EvaluacionID")))})
        raise SystemExit(f"No hay filas en Mapas con EvaluacionID '{args.evaluacion}'." + (f" ¿Quisiste decir: {', '.join(similares)}?" if similares else ""))
    nombre_eval = texto_celda(filas_eval[0].get("EvaluacionNombre"))

    # --- Identidad: Moodle -> Alumnos (DNI y Curso) ---
    por_email = {texto_celda(a.get("eMail")).lower(): a for a in alumnos if texto_celda(a.get("eMail"))}
    por_dni = {clave_dni(a.get("DNI")): a for a in alumnos if texto_celda(a.get("DNI"))}
    por_nombre = defaultdict(list)
    for a in alumnos:
        por_nombre[(normalizar(a.get("Apellido")), normalizar(a.get("Nombres")))].append(a)

    def en_alcance(alumno):
        curso, nivel = texto_celda(alumno.get("Curso")), texto_celda(alumno.get("Nivel"))
        return any(aplica_al_curso(f, curso, nivel) and consigna_activa(f) for f in filas_eval)

    # --- Varios intentos por alumno: se queda el de mayor nota (default de Moodle) ---
    finalizados = []
    for intento in intentos:
        if normalizar(intento["estado"]) and normalizar(intento["estado"]) not in ESTADOS_FINALIZADOS:
            avisos.append(f"Fila {intento['fila']}: {intento['apellido']}, {intento['nombre']} — intento '{intento['estado']}' (no finalizado): se omite.")
            continue
        finalizados.append(intento)
    mejores = {}
    for intento in finalizados:
        clave = intento["email"] or (normalizar(intento["apellido"]), normalizar(intento["nombre"]))
        previo = mejores.get(clave)
        if previo is None or (intento["nota"] or 0) > (previo["nota"] or 0):
            if previo is not None:
                avisos.append(f"{intento['apellido']}, {intento['nombre']}: varios intentos, se usa el de nota {intento['nota']} (fila {intento['fila']}).")
            mejores[clave] = intento
        else:
            avisos.append(f"{intento['apellido']}, {intento['nombre']}: varios intentos, se descarta el de nota {intento['nota']} (fila {intento['fila']}).")

    consignas_por_curso = {}
    resultado, procesados = [], []
    dnis_en_moodle = set()
    ahora = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.datetime.now(dt.timezone.utc).microsecond // 1000:03d}Z"

    for intento in mejores.values():
        quien = f"{intento['apellido']}, {intento['nombre']} ({intento['email'] or 'sin email'})"
        alumno, metodo = None, ""
        if intento["id"] and clave_dni(intento["id"]) in por_dni:
            alumno, metodo = por_dni[clave_dni(intento["id"])], "DNI (ID number)"
        elif intento["email"] and intento["email"] in por_email:
            alumno, metodo = por_email[intento["email"]], "email"
        else:
            candidatos = [a for a in por_nombre[(normalizar(intento["apellido"]), normalizar(intento["nombre"]))] if en_alcance(a)]
            if len(candidatos) == 1:
                alumno, metodo = candidatos[0], "apellido y nombre"
                avisos.append(f"{quien}: identificado por apellido y nombre (el email no está en Alumnos). Verificalo.")
            elif len(candidatos) > 1:
                errores.append(f"{quien}: hay {len(candidatos)} alumnos con ese apellido y nombre en los cursos de la evaluación; no puedo decidir cuál es.")
                continue
        if alumno is None:
            errores.append(f"{quien}: no lo encuentro en la solapa Alumnos (ni por email ni por apellido y nombre).")
            continue

        dni, curso, nivel = texto_celda(alumno.get("DNI")), texto_celda(alumno.get("Curso")), texto_celda(alumno.get("Nivel"))
        dnis_en_moodle.add(dni)
        if curso not in consignas_por_curso:
            filas = [f for f in filas_eval if aplica_al_curso(f, curso, nivel) and consigna_activa(f)]
            filas.sort(key=lambda f: numero(f.get("ConsignaOrden")) or 0)
            consignas_por_curso[curso] = filas
        consignas = consignas_por_curso[curso]
        if not consignas:
            errores.append(f"{quien}: su curso {curso} no tiene consignas activas de '{args.evaluacion}' en Mapas.")
            continue
        if len(consignas) != len(preguntas):
            errores.append(f"Curso {curso}: la evaluación tiene {len(consignas)} consignas activas y el cuestionario de Moodle {len(preguntas)} preguntas.")
            continue

        filas_alumno, error_alumno = [], False
        suma = 0.0
        for pregunta, consigna, valor in zip(preguntas, consignas, intento["respuestas"]):
            cid = texto_celda(consigna.get("ConsignaID"))
            maximo = numero(consigna.get("ConsignaPuntajeMax")) or 0
            paso = numero(consigna.get("ConsignaIncremento")) or 0.5
            if normalizar(consigna.get("TipoCalificacion")) == "conceptual":
                errores.append(f"Curso {curso}: la consigna {cid} es conceptual; Moodle trae puntajes numéricos.")
                error_alumno = True
                break
            if abs((pregunta["max"] or 0) - maximo) > TOLERANCIA:
                errores.append(f"Curso {curso}: {pregunta['titulo']} vale {pregunta['max']:g} en Moodle pero {cid} vale {maximo:g} en Mapas.")
                error_alumno = True
                break
            texto = texto_celda(valor)
            if normalizar(texto) in REQUIERE_CALIFICACION:
                avisos.append(f"{quien}: {pregunta['titulo']} → {cid} sin corregir en Moodle ('{texto}'): queda vacía.")
                continue
            if texto == "":
                continue
            if texto in SIN_RESPONDER:
                puntaje, marca = 0.0, NO_RESUELTO
            else:
                puntaje, marca = numero(valor), ""
                if puntaje is None:
                    errores.append(f"{quien}: {pregunta['titulo']} tiene un valor que no es número: '{texto}'.")
                    error_alumno = True
                    continue
                if puntaje < -TOLERANCIA or puntaje > maximo + TOLERANCIA:
                    errores.append(f"{quien}: {pregunta['titulo']} = {puntaje:g} está fuera de rango (0 a {maximo:g}).")
                    error_alumno = True
                    continue
                if not es_multiplo(puntaje, paso):
                    errores.append(f"{quien}: {pregunta['titulo']} = {puntaje:g} no es múltiplo del incremento de {cid} ({paso:g}); el sistema lo marcaría inválido. Cambiá el incremento de {cid} en el editor de Consignas (por ejemplo a 0.25) y volvé a correr.")
                    error_alumno = True
                    continue
            suma += puntaje
            carga_id = f"{args.evaluacion}-{dni}-{cid}"
            filas_alumno.append([
                carga_id, args.evaluacion, cid, dni, curso, args.docente,
                round(puntaje, 4), "", marca, "", args.estado, ahora,
                ahora if args.estado == "cerrado" else "", "Presente",
            ])
        if error_alumno:
            continue
        if intento["nota"] is not None and abs(suma - intento["nota"]) > 0.01:
            errores.append(f"{quien}: la suma de las preguntas ({suma:g}) no coincide con la nota de Moodle ({intento['nota']:g}). Revisá que no haya columnas corridas.")
            continue
        procesados.append((intento, dni, curso, metodo, len(filas_alumno)))
        resultado.extend(filas_alumno)

    # --- No pisar lo que ya está en Cargas ---
    existentes = {texto_celda(f.get("CargaID")): f for f in cargas_existentes}
    cursos_cerrados = {texto_celda(f.get("Curso")) for f in cargas_existentes
                       if texto_celda(f.get("EvaluacionID")) == args.evaluacion and normalizar(f.get("EstadoCarga")) == "cerrado"}
    final, omitidas_existentes, omitidas_cerradas = [], 0, defaultdict(int)
    for fila in resultado:
        if fila[4] in cursos_cerrados:
            omitidas_cerradas[fila[4]] += 1
        elif fila[0] in existentes:
            omitidas_existentes += 1
        else:
            final.append(fila)
    for curso, n in sorted(omitidas_cerradas.items()):
        avisos.append(f"Curso {curso}: la carga de esta evaluación ya está FINALIZADA en el sistema; se omiten sus {n} filas.")
    if omitidas_existentes:
        avisos.append(f"{omitidas_existentes} filas ya existían en Cargas (cargadas a mano): se omiten para no pisarlas ni duplicarlas.")

    # --- Quién del curso no tiene intento en Moodle ---
    cursos_tocados = sorted({curso for _, _, curso, _, _ in procesados})
    sin_intento = defaultdict(list)
    for a in alumnos:
        curso = texto_celda(a.get("Curso"))
        if curso in cursos_tocados and texto_celda(a.get("DNI")) not in dnis_en_moodle:
            sin_intento[curso].append(f"{texto_celda(a.get('Apellido'))}, {texto_celda(a.get('Nombres'))}")

    # --- Reporte ---
    nr = sum(1 for f in final if f[8] == NO_RESUELTO)
    lineas = [
        f"# Importación Moodle → Cargas: {args.evaluacion} ({nombre_eval})",
        "",
        f"- Archivo de Moodle: {Path(args.moodle).name} — {len(intentos)} intentos, {len(preguntas)} preguntas",
        f"- Alumnos identificados: {len(procesados)} — filas generadas: {len(resultado)}, para anexar: {len(final)} (de ellas {nr} NR)",
        f"- Estado de las filas: {args.estado} · DocenteEmail: {args.docente}",
        f"- Cursos: {', '.join(cursos_tocados) or '—'}",
        "",
    ]
    errores = list(dict.fromkeys(errores))  # un error estructural se repite por alumno: una vez alcanza
    if errores:
        lineas += ["## ERRORES — no se generó el archivo para anexar", ""] + [f"- {e}" for e in errores] + [""]
    if avisos:
        lineas += ["## Avisos", ""] + [f"- {a}" for a in avisos] + [""]
    if sin_intento:
        lineas += ["## Alumnos de esos cursos sin intento finalizado en Moodle (no se cargó nada)", ""]
        for curso in sorted(sin_intento):
            lineas.append(f"- **{curso}** ({len(sin_intento[curso])}): " + "; ".join(sorted(sin_intento[curso])))
        lineas.append("")
    lineas += ["## Alumnos procesados", "", "| Alumno | DNI | Curso | Identificado por | Filas |", "|---|---|---|---|---|"]
    for intento, dni, curso, metodo, n in sorted(procesados, key=lambda p: (p[2], normalizar(p[0]["apellido"]))):
        lineas.append(f"| {intento['apellido']}, {intento['nombre']} | {dni} | {curso} | {metodo} | {n} |")
    (salida / "reporte.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")

    destino = salida / "cargas_para_anexar.xlsx"
    if destino.exists():
        destino.unlink()
    if errores:
        print(f"ERRORES: {len(errores)}. No se generó el archivo para anexar. Ver {salida / 'reporte.md'}")
        return 1
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = "Cargas"
    for fila in final:  # sin encabezado: se anexa debajo de la solapa Cargas
        hoja.append(fila)
    libro.save(destino)
    print(f"OK: {len(final)} filas en {destino} · reporte en {salida / 'reporte.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
