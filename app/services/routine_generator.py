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
        1: ["pecho", "espalda", "hombro_lateral", "biceps", "triceps"],           # Upper (Torso)
        2: ["cuadriceps", "isquiotibiales", "gluteos", "pantorrillas", "abdomen"],  # Lower (Pierna)
        3: ["pecho", "hombro_empuje", "hombro_lateral", "triceps"],                 # Push (Empuje)
        4: ["espalda", "hombro_lateral", "biceps", "abdomen"],                      # Pull (Tirón)
        5: ["isquiotibiales", "cuadriceps", "gluteos", "pantorrillas"],             # Legs (Pierna)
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

    seguros = []
    for ej in todos:
        estres = {z.strip().lower() for z in (ej.zonas_estres_articular or [])}
        if lesiones_set.intersection(estres):
            continue
        if nivel_id == "principiante" and ej.nivel_recomendado == "avanzado":
            continue
        seguros.append(ej)

    if equip_lower in ["casa", "peso_corporal", "bodyweight", "sin_equipo"]:
        en_casa = [
            ej for ej in seguros
            if (ej.equipo_requerido or "").lower() in ["peso_corporal", "mancuernas", "banda", "pesa_rusa"]
        ]
        if len(en_casa) >= 12:
            return en_casa

    if equip_lower in ["solo_mancuernas", "mancuernas"]:
        mancuernas = [
            ej for ej in seguros
            if (ej.equipo_requerido or "").lower() in ["mancuernas", "peso_corporal"]
        ]
        if len(mancuernas) >= 12:
            return mancuernas

    gym_top = [ej for ej in seguros if ej.prioridad_gym <= 2]
    return gym_top if len(gym_top) >= 20 else seguros


def estimar_tiempo_ejercicio_seg(mecanica: str, series: int, descanso_seg: int) -> int:
    prep_y_aprox = 180 if mecanica == "multiarticular" else 90
    ejecucion = series * 40
    descansos = max(0, series - 1) * descanso_seg
    return prep_y_aprox + ejecucion + descansos


def obtener_alternativas_ejercicio(
    db: Session,
    ejercicio_base: Ejercicio,
    zonas_lesion: list[str] | None = None,
    limite: int = 2,
) -> list[Ejercicio]:
    lesiones_set = {z.strip().lower() for z in (zonas_lesion or [])}

    candidatos = (
        db.query(Ejercicio)
        .filter(
            Ejercicio.activo.is_(True),
            Ejercicio.id != ejercicio_base.id,
            Ejercicio.grupo_muscular == ejercicio_base.grupo_muscular,
            Ejercicio.patron_movimiento == ejercicio_base.patron_movimiento,
            Ejercicio.prioridad_gym <= 2,
        )
        .all()
    )

    seguros = [
        ej for ej in candidatos
        if not lesiones_set.intersection({z.strip().lower() for z in (ej.zonas_estres_articular or [])})
    ]

    distinto_equipo = [ej for ej in seguros if ej.equipo_requerido != ejercicio_base.equipo_requerido]
    mismo_equipo = [ej for ej in seguros if ej.equipo_requerido == ejercicio_base.equipo_requerido]
    return (distinto_equipo + mismo_equipo)[:limite]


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

    volumen_acumulado: dict[str, float] = {}
    presupuesto_tiempo_seg = max(1800, (anamnesis.minutos_por_sesion * 60) - 300)

    for dia in range(1, anamnesis.dias_semana + 1):
        grupos_del_dia = plantilla_dias.get(dia, plantilla_dias[1])
        ejercicios_dia: list[tuple[Ejercicio, int]] = []
        usados_en_dia: set[int] = set()
        series_en_dia_por_grupo: dict[str, int] = {}
        tiempo_usado_seg = 0

        for grupo in grupos_del_dia:
            vol_semanal_actual = volumen_acumulado.get(grupo, 0.0)
            if vol_semanal_actual >= volumen_objetivo_semanal:
                continue

            if series_en_dia_por_grupo.get(grupo, 0) >= 10:
                continue

            candidatos = [
                ej for ej in ejercicios_disponibles
                if ej.grupo_muscular == grupo and ej.id not in usados_en_dia
            ]
            if not candidatos:
                continue

            multi_top = [e for e in candidatos if e.mecanica == "multiarticular" and e.prioridad_gym == 1]
            multi = [e for e in candidatos if e.mecanica == "multiarticular"]
            pool = multi_top or multi or candidatos
            elegido = random.choice(pool)

            series = 3 if anamnesis.nivel_id == "principiante" else 4
            if vol_semanal_actual + series > nivel.series_semanales_max:
                series = max(2, int(nivel.series_semanales_max - vol_semanal_actual))

            es_analitico = elegido.mecanica == "analitico"
            descanso_est = 90 if es_analitico else params["descanso"]
            tiempo_ej = estimar_tiempo_ejercicio_seg(elegido.mecanica, series, descanso_est)

            if tiempo_usado_seg + tiempo_ej > presupuesto_tiempo_seg and len(ejercicios_dia) >= 3:
                continue

            usados_en_dia.add(elegido.id)
            ejercicios_dia.append((elegido, series))
            tiempo_usado_seg += tiempo_ej
            series_en_dia_por_grupo[grupo] = series_en_dia_por_grupo.get(grupo, 0) + series

            volumen_acumulado[grupo] = vol_semanal_actual + series
            for sec in (elegido.musculos_secundarios or []):
                volumen_acumulado[sec] = volumen_acumulado.get(sec, 0.0) + (series * 0.5)

        ejercicios_dia.sort(key=lambda item: 0 if item[0].mecanica == "multiarticular" else 1)

        for orden, (ej, series) in enumerate(ejercicios_dia, start=1):
            es_analitico = ej.mecanica == "analitico"
            reps_min = params["reps_min"] + (2 if es_analitico and anamnesis.objetivo_principal != "fuerza" else 0)
            reps_max = params["reps_max"] + (3 if es_analitico and anamnesis.objetivo_principal != "fuerza" else 0)
            descanso = 90 if es_analitico else params["descanso"]

            nota_progresion = (
                f"Doble progresión: {reps_min}-{reps_max} reps @ RIR {params['rir']}. "
                f"Al completar {series}×{reps_max} con técnica limpia, sube 2.5 kg."
            )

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