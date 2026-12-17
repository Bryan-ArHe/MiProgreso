import math
import random
from sqlalchemy.orm import Session

from app.models.anamnesis import AnamnesisUsuario
from app.models.ejercicio import Ejercicio
from app.models.entrenamiento import Rutina, RutinaEjercicio

DISTRIBUCION_SPLITS = {
    "full_body": {
        1: ["cuadriceps", "pecho", "espalda", "hombro_lateral", "biceps", "triceps", "abdomen"],
        2: ["isquiotibiales", "espalda", "pecho", "gluteos", "hombro_empuje", "pantorrillas", "abdomen"],
        3: ["cuadriceps", "pecho", "espalda", "isquiotibiales", "hombro_lateral", "biceps", "triceps"],
    },
    "torso_pierna": {
        1: ["pecho", "espalda", "hombro_empuje", "hombro_lateral", "biceps", "triceps"],
        2: ["cuadriceps", "isquiotibiales", "gluteos", "pantorrillas", "abdomen"],
        3: ["espalda", "pecho", "hombro_lateral", "triceps", "biceps"],
        4: ["isquiotibiales", "cuadriceps", "gluteos", "pantorrillas", "abdomen"],
    },
    "ulppl": {
        1: ["pecho", "espalda", "hombro_lateral", "biceps", "triceps"],
        2: ["cuadriceps", "isquiotibiales", "gluteos", "pantorrillas", "abdomen"],
        3: ["pecho", "hombro_empuje", "hombro_lateral", "triceps"],
        4: ["espalda", "hombro_lateral", "biceps", "abdomen"],
        5: ["isquiotibiales", "cuadriceps", "gluteos", "pantorrillas"],
    },
    "ppl": {
        1: ["pecho", "hombro_empuje", "hombro_lateral", "triceps"],
        2: ["espalda", "biceps", "abdomen"],
        3: ["cuadriceps", "isquiotibiales", "gluteos", "pantorrillas"],
        4: ["pecho", "hombro_empuje", "hombro_lateral", "triceps"],
        5: ["espalda", "biceps", "abdomen"],
        6: ["isquiotibiales", "cuadriceps", "gluteos", "pantorrillas"],
    },
}

PARAMETROS_OBJETIVO = {
    "fuerza": {"reps_min": 4, "reps_max": 6, "rir": 2, "descanso": 180, "tempo": "2-1-X-0"},
    "hipertrofia": {"reps_min": 8, "reps_max": 12, "rir": 2, "descanso": 150, "tempo": "2-0-1-0"},
    "perdida_grasa": {"reps_min": 10, "reps_max": 15, "rir": 2, "descanso": 120, "tempo": "2-0-1-0"},
    "salud": {"reps_min": 10, "reps_max": 15, "rir": 3, "descanso": 120, "tempo": "2-0-2-0"},
}

# Prioridad biomecánica para ordenar la sesión de mayor a menor demanda neural/sistémica
ORDEN_GRUPO_SESION = {
    "cuadriceps": 1,
    "isquiotibiales": 2,
    "gluteos": 3,
    "pecho": 4,
    "espalda": 5,
    "hombro_empuje": 6,
    "hombro_lateral": 7,
    "biceps": 8,
    "triceps": 9,
    "pantorrillas": 10,
    "abdomen": 11,
}

PARES_ANTAGONISTAS = {
    ("pecho", "espalda"),
    ("espalda", "pecho"),
    ("biceps", "triceps"),
    ("triceps", "biceps"),
    ("cuadriceps", "isquiotibiales"),
    ("isquiotibiales", "cuadriceps"),
}


def elegir_split(dias_semana: int) -> str:
    if dias_semana <= 3:
        return "full_body"
    if dias_semana == 4:
        return "torso_pierna"
    if dias_semana == 5:
        return "ulppl"
    return "ppl"


def filtrar_ejercicios_seguros(
    db: Session,
    zonas_lesion: list[str],
    equipamiento: str,
    nivel_id: str = "principiante",
) -> list[Ejercicio]:
    todos = db.query(Ejercicio).filter(Ejercicio.activo.is_(True)).all()
    lesiones_set = {z.strip().lower() for z in (zonas_lesion or [])}
    equip_lower = (equipamiento or "gimnasio_completo").strip().lower()

    # 1. Restricción dura de equipamiento (nunca hacer fallback a máquinas de gym)
    equipos_permitidos = {
        "casa": {"peso_corporal", "mancuernas", "banda", "pesa_rusa"},
        "peso_corporal": {"peso_corporal"},
        "bodyweight": {"peso_corporal"},
        "sin_equipo": {"peso_corporal"},
        "solo_mancuernas": {"mancuernas", "peso_corporal"},
        "mancuernas": {"mancuernas", "peso_corporal"},
    }

    seguros = []
    for ej in todos:
        estres = {z.strip().lower() for z in (ej.zonas_estres_articular or [])}
        if lesiones_set.intersection(estres):
            continue
        if nivel_id == "principiante" and ej.nivel_recomendado == "avanzado":
            continue
        if equip_lower in equipos_permitidos:
            if (ej.equipo_requerido or "").lower() not in equipos_permitidos[equip_lower]:
                continue
        seguros.append(ej)

    if equip_lower not in equipos_permitidos:
        gym_top = [ej for ej in seguros if ej.prioridad_gym <= 2]
        return gym_top if len(gym_top) >= 20 else seguros

    return seguros

def obtener_alternativas_ejercicio(
    db: Session,
    ejercicio_base: Ejercicio,
    zonas_lesion: list[str] | None = None,
    equipamiento: str = "gimnasio_completo",
    nivel_id: str = "principiante",
    excluir_ids: set[int] | None = None,
    limite: int = 2,
) -> list[Ejercicio]:
    """
    Devuelve hasta `limite` ejercicios alternativos seguros respetando:
    lesiones, nivel y equipamiento. Prioriza mismo grupo + mismo patrón + distinto equipo.
    """
    lesiones_set = {z.strip().lower() for z in (zonas_lesion or [])}
    equip_lower = (equipamiento or "gimnasio_completo").strip().lower()
    excluidos = set(excluir_ids or set())
    excluidos.add(ejercicio_base.id)

    equipos_permitidos = {
        "casa": {"peso_corporal", "mancuernas", "banda", "pesa_rusa"},
        "peso_corporal": {"peso_corporal"},
        "bodyweight": {"peso_corporal"},
        "sin_equipo": {"peso_corporal"},
        "solo_mancuernas": {"mancuernas", "peso_corporal"},
        "mancuernas": {"mancuernas", "peso_corporal"},
    }

    candidatos = (
        db.query(Ejercicio)
        .filter(
            Ejercicio.activo.is_(True),
            Ejercicio.grupo_muscular == ejercicio_base.grupo_muscular,
            ~Ejercicio.id.in_(excluidos),
        )
        .all()
    )

    seguros: list[Ejercicio] = []
    for ej in candidatos:
        estres = {z.strip().lower() for z in (ej.zonas_estres_articular or [])}
        if lesiones_set.intersection(estres):
            continue
        if nivel_id == "principiante" and ej.nivel_recomendado == "avanzado":
            continue
        if equip_lower in equipos_permitidos:
            if (ej.equipo_requerido or "").lower() not in equipos_permitidos[equip_lower]:
                continue
        seguros.append(ej)

    def puntuar(ej: Ejercicio) -> float:
        puntos = 0.0
        mismo_patron = (
            ej.patron_movimiento
            and ejercicio_base.patron_movimiento
            and ej.patron_movimiento == ejercicio_base.patron_movimiento
        )
        if mismo_patron:
            puntos += 10.0
        if ej.mecanica == ejercicio_base.mecanica:
            puntos += 5.0
        if (ej.equipo_requerido or "").lower() != (ejercicio_base.equipo_requerido or "").lower():
            puntos += 4.0
        if ej.prioridad_gym == 1:
            puntos += 2.0
        elif ej.prioridad_gym == 2:
            puntos += 1.0
        return puntos

    seguros.sort(key=puntuar, reverse=True)
    return seguros[:limite]

def calcular_frecuencia_semanal_grupos(plantilla_dias: dict[int, list[str]], dias_semana: int) -> dict[str, int]:
    """Cuenta cuántas veces aparece cada grupo muscular en la semana para repartir series equilibradamente."""
    frecuencia: dict[str, int] = {}
    for dia in range(1, dias_semana + 1):
        for grupo in set(plantilla_dias.get(dia, plantilla_dias[1])):
            frecuencia[grupo] = frecuencia.get(grupo, 0) + 1
    return frecuencia


def seleccionar_mejor_candidato(
    candidatos: list[Ejercicio],
    usados_semana: set[int],
    patrones_hoy: set[str],
    preferir_multiarticular: bool,
) -> Ejercicio:
    """Puntúa candidatos evitando repetir ejercicios de la semana o patrones duplicados en el mismo día."""
    def score(ej: Ejercicio) -> float:
        puntos = 10.0
        # Penalizar fuertemente si ya se usó esta semana (fomenta variedad de ángulos)
        if ej.id in usados_semana:
            puntos -= 6.0
        # Penalizar si ya hicimos ese mismo patrón hoy (ej. dos presses planos)
        if ej.patron_movimiento and ej.patron_movimiento in patrones_hoy:
            puntos -= 4.0
        # Bonificar multiarticulares al inicio de cada grupo
        if preferir_multiarticular and ej.mecanica == "multiarticular":
            puntos += 3.0
        elif not preferir_multiarticular and ej.mecanica == "analitico":
            puntos += 2.0
        # Bonificar prioridad técnica en gimnasio
        if ej.prioridad_gym == 1:
            puntos += 2.0
        # Pequeño ruido controlado para que no genere siempre idéntica rutina entre usuarios
        puntos += random.uniform(0, 1.5)
        return puntos

    return max(candidatos, key=score)


def estimar_tiempo_ejercicio_seg(mecanica: str, series: int, descanso_seg: int) -> int:
    prep_y_aprox = 180 if mecanica == "multiarticular" else 90
    ejecucion = series * 40
    descansos = max(0, series - 1) * descanso_seg
    return prep_y_aprox + ejecucion + descansos


def detectar_superseries_por_tiempo(
    ejercicios_dia: list[tuple[Ejercicio, int]],
    minutos_sesion: int,
    objetivo: str,
) -> dict[int, str]:
    """
    Si el usuario tiene poco tiempo (<= 45 min) y no busca fuerza máxima,
    agrupa pares antagonistas analíticos/secundarios en superseries (A1/A2).
    Retorna un mapa {indice_ejercicio: etiqueta_superserie}.
    """
    if minutos_sesion > 45 or objetivo == "fuerza":
        return {}

    etiquetas: dict[int, str] = {}
    usados: set[int] = set()
    letra_actual = ord("A")

    for i in range(len(ejercicios_dia)):
        if i in usados:
            continue
        ej_a, _ = ejercicios_dia[i]
        # Evitar superseriar dos multiarticulares pesados de tren inferior
        if ej_a.mecanica == "multiarticular" and ej_a.grupo_muscular in {"cuadriceps", "isquiotibiales"}:
            continue

        for j in range(i + 1, len(ejercicios_dia)):
            if j in usados:
                continue
            ej_b, _ = ejercicios_dia[j]
            if (ej_a.grupo_muscular, ej_b.grupo_muscular) in PARES_ANTAGONISTAS:
                grupo_letra = chr(letra_actual)
                etiquetas[i] = f"{grupo_letra}1"
                etiquetas[j] = f"{grupo_letra}2"
                usados.update({i, j})
                letra_actual += 1
                break

    return etiquetas


def generar_rutina_personalizada(
    db: Session,
    anamnesis: AnamnesisUsuario,
    creado_por_id=None,
) -> Rutina:
    split_tipo = elegir_split(anamnesis.dias_semana)
    plantilla_dias = DISTRIBUCION_SPLITS[split_tipo]
    params = PARAMETROS_OBJETIVO.get(anamnesis.objetivo_principal, PARAMETROS_OBJETIVO["hipertrofia"])

    nivel = anamnesis.nivel
    volumen_objetivo_semanal = (nivel.series_semanales_min + nivel.series_semanales_max) // 2
    frecuencia_grupos = calcular_frecuencia_semanal_grupos(plantilla_dias, anamnesis.dias_semana)

    ejercicios_disponibles = filtrar_ejercicios_seguros(
        db=db,
        zonas_lesion=anamnesis.zonas_lesion,
        equipamiento=anamnesis.equipamiento_disponible,
        nivel_id=anamnesis.nivel_id,
    )

    db.query(Rutina).filter(
        Rutina.usuario_id == anamnesis.usuario_id,
        Rutina.activa.is_(True),
    ).update({"activa": False})

    nombres_split = {
        "full_body": "Full Body Estructurado",
        "torso_pierna": "Torso / Pierna",
        "ulppl": "Torso / Pierna / Empuje / Tirón / Pierna",
        "ppl": "Empuje / Tirón / Pierna (PPL)",
    }

    nueva_rutina = Rutina(
        usuario_id=anamnesis.usuario_id,
        creado_por=creado_por_id or anamnesis.usuario_id,
        nombre=f"{nombres_split[split_tipo]} - {anamnesis.dias_semana} Días ({anamnesis.objetivo_principal.replace('_', ' ').title()})",
        split_tipo=split_tipo,
        activa=True,
    )
    db.add(nueva_rutina)
    db.flush()

    volumen_directo_semanal: dict[str, int] = {}
    volumen_total_semanal: dict[str, float] = {}
    usados_semana: set[int] = set()
    presupuesto_tiempo_seg = max(1800, (anamnesis.minutos_por_sesion * 60) - 300)

    for dia in range(1, anamnesis.dias_semana + 1):
        grupos_del_dia = plantilla_dias.get(dia, plantilla_dias[1])
        ejercicios_dia: list[tuple[Ejercicio, int]] = []
        usados_en_dia: set[int] = set()
        patrones_en_dia: set[str] = set()
        series_en_dia_por_grupo: dict[str, int] = {}
        tiempo_usado_seg = 0

        # Hacemos hasta 2 rondas sobre los grupos del día si sobra tiempo y falta volumen
        for ronda in range(2):
            for grupo in grupos_del_dia:
                freq = max(1, frecuencia_grupos.get(grupo, 1))
                # Cuota de series directas que le corresponde a este grupo en la sesión de hoy
                cuota_series_hoy = min(8, math.ceil(volumen_objetivo_semanal / freq))

                # Grupos secundarios pequeños necesitan menos volumen directo si ya recibieron trabajo indirecto
                if grupo in {"biceps", "triceps", "hombro_lateral"} and volumen_total_semanal.get(grupo, 0.0) >= nivel.series_semanales_max:
                    continue

                if series_en_dia_por_grupo.get(grupo, 0) >= cuota_series_hoy:
                    continue

                if volumen_directo_semanal.get(grupo, 0) >= nivel.series_semanales_max:
                    continue

                candidatos = [
                    ej for ej in ejercicios_disponibles
                    if ej.grupo_muscular == grupo and ej.id not in usados_en_dia
                ]
                if not candidatos:
                    continue

                elegido = seleccionar_mejor_candidato(
                    candidatos=candidatos,
                    usados_semana=usados_semana,
                    patrones_hoy=patrones_en_dia,
                    preferir_multiarticular=(ronda == 0),
                )

                series_base = 3 if anamnesis.nivel_id == "principiante" else 4
                restante_hoy = cuota_series_hoy - series_en_dia_por_grupo.get(grupo, 0)
                series = max(2, min(series_base, restante_hoy))

                es_analitico = elegido.mecanica == "analitico"
                descanso_est = 90 if es_analitico else params["descanso"]
                tiempo_ej = estimar_tiempo_ejercicio_seg(elegido.mecanica, series, descanso_est)

                if tiempo_usado_seg + tiempo_ej > presupuesto_tiempo_seg and len(ejercicios_dia) >= 3:
                    continue

                usados_en_dia.add(elegido.id)
                usados_semana.add(elegido.id)
                if elegido.patron_movimiento:
                    patrones_en_dia.add(elegido.patron_movimiento)

                ejercicios_dia.append((elegido, series))
                tiempo_usado_seg += tiempo_ej
                series_en_dia_por_grupo[grupo] = series_en_dia_por_grupo.get(grupo, 0) + series

                volumen_directo_semanal[grupo] = volumen_directo_semanal.get(grupo, 0) + series
                volumen_total_semanal[grupo] = volumen_total_semanal.get(grupo, 0.0) + series
                for sec in (elegido.musculos_secundarios or []):
                    volumen_total_semanal[sec] = volumen_total_semanal.get(sec, 0.0) + (series * 0.5)

        # Ordenamiento inteligente: multiarticular primero, luego jerarquía muscular (pierna -> torso -> brazos -> core)
        ejercicios_dia.sort(
            key=lambda item: (
                0 if item[0].mecanica == "multiarticular" else 1,
                ORDEN_GRUPO_SESION.get(item[0].grupo_muscular, 99),
            )
        )

        # Detectar superseries si la sesión es corta (<= 45 min) y no es fuerza máxima
        superseries = detectar_superseries_por_tiempo(
            ejercicios_dia=ejercicios_dia,
            minutos_sesion=anamnesis.minutos_por_sesion,
            objetivo=anamnesis.objetivo_principal,
        )

        for orden, (ej, series) in enumerate(ejercicios_dia, start=1):
            etiqueta_ss = superseries.get(orden - 1)
            es_analitico = ej.mecanica == "analitico"
            es_hold = bool(getattr(ej, "es_isometrico", False))

            if es_hold:
                reps_min, reps_max = 30, 45
                descanso = 60
                nota_progresion = (
                    f"Isométrico: sostener {reps_min}-{reps_max} seg @ RIR {params['rir']}. "
                    f"Al completar {series}×{reps_max}s con control, añade 5 seg o carga externa."
                )
            else:
                reps_min = params["reps_min"] + (2 if es_analitico and anamnesis.objetivo_principal != "fuerza" else 0)
                reps_max = params["reps_max"] + (3 if es_analitico and anamnesis.objetivo_principal != "fuerza" else 0)
                descanso = 90 if es_analitico else params["descanso"]
                nota_progresion = (
                    f"Doble progresión: {reps_min}-{reps_max} reps @ RIR {params['rir']}. "
                    f"Al completar {series}×{reps_max} con técnica limpia, sube 2.5 kg."
                )

            if etiqueta_ss:
                nota_progresion = f"[Superserie {etiqueta_ss}] " + nota_progresion
                if etiqueta_ss.endswith("1"):
                    descanso = 30

            detalle = RutinaEjercicio(
                rutina_id=nueva_rutina.id,
                ejercicio_id=ej.id,
                dia_numero=dia,
                orden=orden,
                series_objetivo=series,
                reps_min=reps_min,
                reps_max=reps_max,
                rir_objetivo=params["rir"],
                tempo=params["tempo"],
                descanso_segundos=descanso,
                notas_tecnicas=nota_progresion,
            )
            db.add(detalle)

    db.commit()
    db.refresh(nueva_rutina)
    return nueva_rutina