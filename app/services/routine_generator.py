import random
from sqlalchemy.orm import Session

from app.models.anamnesis import AnamnesisUsuario
from app.models.ejercicio import Ejercicio
from app.models.entrenamiento import Rutina, RutinaEjercicio


# Estructura de grupos musculares por día según el split elegido
DISTRIBUCION_SPLITS = {
    "full_body": {
        1: ["cuadriceps", "pecho", "espalda", "hombros", "biceps", "triceps", "abdomen"],
        2: ["isquiotibiales", "espalda", "pecho", "gluteos", "hombros", "pantorrillas", "abdomen"],
        3: ["cuadriceps", "pecho", "espalda", "isquiotibiales", "biceps", "triceps", "abdomen"],
    },
    "torso_pierna": {
        1: ["pecho", "espalda", "hombros", "biceps", "triceps"],  # Torso A
        2: ["cuadriceps", "isquiotibiales", "gluteos", "pantorrillas", "abdomen"],  # Pierna A
        3: ["espalda", "pecho", "hombros", "triceps", "biceps"],  # Torso B
        4: ["isquiotibiales", "cuadriceps", "gluteos", "pantorrillas", "abdomen"],  # Pierna B
    },
    "ppl": {
        1: ["pecho", "hombros", "triceps"],  # Push A
        2: ["espalda", "biceps", "antebrazos", "abdomen"],  # Pull A
        3: ["cuadriceps", "isquiotibiales", "gluteos", "pantorrillas"],  # Legs A
        4: ["pecho", "hombros", "triceps"],  # Push B
        5: ["espalda", "biceps", "abdomen"],  # Pull B
        6: ["isquiotibiales", "cuadriceps", "gluteos", "pantorrillas"],  # Legs B
    },
}

PARAMETROS_OBJETIVO = {
    "fuerza": {"reps_min": 4, "reps_max": 6, "rir": 2, "descanso": 180, "tempo": "2-1-X-0"},
    "hipertrofia": {"reps_min": 8, "reps_max": 12, "rir": 2, "descanso": 120, "tempo": "3-0-1-0"},
    "perdida_grasa": {"reps_min": 10, "reps_max": 15, "rir": 2, "descanso": 75, "tempo": "2-0-1-0"},
    "salud": {"reps_min": 10, "reps_max": 15, "rir": 3, "descanso": 90, "tempo": "2-0-2-0"},
}


def elegir_split(dias_semana: int) -> str:
    if dias_semana <= 3:
        return "full_body"
    if dias_semana == 4:
        return "torso_pierna"
    return "ppl"


def filtrar_ejercicios_seguros(
    db: Session,
    zonas_lesion: list[str],
    equipamiento: str,
) -> list[Ejercicio]:
    todos = db.query(Ejercicio).filter(Ejercicio.activo.is_(True)).all()
    lesiones_set = {z.strip().lower() for z in (zonas_lesion or [])}
    equip_lower = equipamiento.strip().lower()

    seguros = []
    for ej in todos:
        estres = {z.strip().lower() for z in (ej.zonas_estres_articular or [])}
        if lesiones_set.intersection(estres):
            continue
        seguros.append(ej)

    # Si el usuario especificó entrenamiento en casa / peso corporal, priorizar equipo compatible
    if equip_lower in ["casa", "peso_corporal", "bodyweight", "sin_equipo"]:
        en_casa = [
            ej for ej in seguros
            if (ej.equipo_requerido or "").lower() in ["body only", "peso_corporal", "dumbbell", "bands", "kettlebells"]
        ]
        if len(en_casa) >= 15:
            return en_casa

    return seguros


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
    )

    # Desactivar rutinas previas activas del usuario
    db.query(Rutina).filter(
        Rutina.usuario_id == anamnesis.usuario_id,
        Rutina.activa.is_(True),
    ).update({"activa": False})

    nombres_split = {
        "full_body": "Full Body Estructurado",
        "torso_pierna": "Torso / Pierna",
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
    max_ejercicios_por_sesion = max(4, min(8, anamnesis.minutos_por_sesion // 12))

    for dia in range(1, anamnesis.dias_semana + 1):
        grupos_del_dia = plantilla_dias.get(dia, plantilla_dias[1])
        ejercicios_dia: list[tuple[Ejercicio, int]] = []
        usados_en_dia: set[int] = set()

        for grupo in grupos_del_dia:
            if len(ejercicios_dia) >= max_ejercicios_por_sesion:
                break

            vol_actual = volumen_acumulado.get(grupo, 0.0)
            if vol_actual >= nivel.series_semanales_max:
                continue

            candidatos = [
                ej for ej in ejercicios_disponibles
                if ej.grupo_muscular == grupo and ej.id not in usados_en_dia
            ]
            if not candidatos:
                continue

            # Priorizar multiarticulares si aún no hay en el grupo; luego analíticos
            multi = [e for e in candidatos if e.mecanica == "multiarticular"]
            pool = multi if multi else candidatos
            elegido = random.choice(pool)

            series = 3 if anamnesis.nivel_id == "principiante" else 4
            # Ajustar si está cerca del tope semanal
            if vol_actual + series > nivel.series_semanales_max:
                series = max(2, int(nivel.series_semanales_max - vol_actual))

            usados_en_dia.add(elegido.id)
            ejercicios_dia.append((elegido, series))

            # Conteo fraccional: 1.0 directo + 0.5 secundarios
            volumen_acumulado[grupo] = vol_actual + series
            for sec in (elegido.musculos_secundarios or []):
                volumen_acumulado[sec] = volumen_acumulado.get(sec, 0.0) + (series * 0.5)

        # Ordenar dentro del día: primero multiarticulares, luego analíticos
        ejercicios_dia.sort(key=lambda item: 0 if item[0].mecanica == "multiarticular" else 1)

        for orden, (ej, series) in enumerate(ejercicios_dia, start=1):
            es_analitico = ej.mecanica == "analitico"
            reps_min = params["reps_min"] + (2 if es_analitico and anamnesis.objetivo_principal != "fuerza" else 0)
            reps_max = params["reps_max"] + (3 if es_analitico and anamnesis.objetivo_principal != "fuerza" else 0)
            descanso = max(60, params["descanso"] - 30) if es_analitico else params["descanso"]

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
                notas_tecnicas=f"Enfoque {ej.grupo_muscular} ({ej.mecanica})",
            )
            db.add(detalle)

    db.commit()
    db.refresh(nueva_rutina)
    return nueva_rutina