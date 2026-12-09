import json
import os
import sys
import httpx

sys.path.insert(0, os.path.realpath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal
from app.models.auth import Permiso, Rol, Usuario
from app.models.anamnesis import NivelExperiencia
from app.models.ejercicio import Ejercicio
from app.core.security import get_password_hash

ESTRES_ARTICULAR_POR_GRUPO = {
    "pecho": ["hombro", "codo"],
    "hombro_empuje": ["hombro", "cervical"],
    "hombro_lateral": ["hombro"],
    "espalda": ["lumbar", "hombro"],
    "biceps": ["codo", "muneca"],
    "triceps": ["codo", "hombro"],
    "antebrazos": ["muneca", "codo"],
    "cuadriceps": ["rodilla", "lumbar"],
    "isquiotibiales": ["lumbar", "rodilla"],
    "gluteos": ["lumbar", "cadera"],
    "pantorrillas": ["tobillo"],
    "abdomen": ["lumbar", "cervical"],
}

MAPEO_MUSCULOS = {
    "chest": "pecho",
    "pectorals": "pecho",
    "back": "espalda",
    "lats": "espalda",
    "upper back": "espalda",
    "lower back": "espalda",
    "shoulders": "hombro_empuje",
    "delts": "hombro_empuje",
    "biceps": "biceps",
    "triceps": "triceps",
    "forearms": "antebrazos",
    "quadriceps": "cuadriceps",
    "quads": "cuadriceps",
    "hamstrings": "isquiotibiales",
    "glutes": "gluteos",
    "calves": "pantorrillas",
    "abs": "abdomen",
    "abdominals": "abdomen",
    "core": "abdomen",
}

URL_GYM_GIFS_ES = "https://cdn.jsdelivr.net/gh/JahelCuadrado/ExerciseGymGifsDB@v1.1.0/api/es/exercises.json"

EQUIPO_MAP = {
    "barbell": "barra",
    "dumbbell": "mancuernas",
    "cable": "polea",
    "machine": "maquina",
    "smith": "multipower",
    "ez-bar": "barra_z",
    "lever": "maquina_palanca",
    "bodyweight": "peso_corporal",
    "kettlebell": "pesa_rusa",
    "band": "banda",
}

# (keywords_es, patron_movimiento, mecanica, prioridad_base, id_en_json_v2)
REGLAS_BIOMECANICAS = [
    (["press inclinado"], "empuje_inclinado", "multiarticular", 1, "press_inclinado_30"),
    (["press de banca", "press plano", "press declinado", "press de pecho"], "empuje_horizontal", "multiarticular", 1, "press_banca_plano"),
    (["aperturas", "cruce", "peck deck", "contractora", "vuelos pecho"], "empuje_horizontal", "analitico", 2, "press_banca_plano"),
    (["press militar", "press de hombros", "press arnold"], "empuje_vertical", "multiarticular", 1, "press_militar_sentado"),
    (["elevaciones laterales", "elevacion lateral"], "aislamiento_hombro", "analitico", 2, "elevaciones_laterales"),
    (["pajaros", "pájaros", "face pull", "posterior"], "aislamiento_hombro_post", "analitico", 2, "pajaros_o_face_pull"),
    (["remo unilateral", "remo con mancuerna", "serrucho"], "traccion_horizontal", "multiarticular", 1, "remo_unilateral_mancuerna"),
    (["remo", "seal row", "t-bar"], "traccion_horizontal", "multiarticular", 1, "remo_apoyo_pecho"),
    (["jalon", "jalón", "dominadas", "pulldown", "pull-up", "chin-up"], "traccion_vertical", "multiarticular", 1, "jalon_al_pecho"),
    (["pullover"], "traccion_vertical", "analitico", 3, None),
    (["sentadilla", "prensa", "hack", "zancada", "bulgara", "búlgara", "step up"], "dominante_rodilla", "multiarticular", 1, "prensa_piernas_45"),
    (["extension de cuadriceps", "extensión de cuádriceps", "extension de pierna"], "dominante_rodilla", "analitico", 2, "extensiones_cuadriceps"),
    (["peso muerto rumano", "peso muerto", "buenos dias", "buenos días", "hip thrust", "empuje de cadera", "puente de gluteo"], "dominante_cadera", "multiarticular", 1, "peso_muerto_rumano"),
    (["curl femoral", "femoral tumbado", "femoral sentado", "nordico", "nórdico"], "dominante_cadera", "analitico", 2, "curl_femoral"),
    (["curl", "predicador", "scott", "martillo", "concentrado"], "aislamiento_biceps", "analitico", 2, "curl_biceps"),
    (["triceps", "tríceps", "press frances", "press francés", "rompecraneos", "fondos", "patada"], "aislamiento_triceps", "analitico", 2, "extension_triceps_polea"),
    (["gemelos", "talones", "pantorrilla", "soleo", "sóleo"], "pantorrilla", "analitico", 2, "elevacion_talones_pie"),
    (["crunch", "plancha", "elevacion de piernas", "elevación de piernas", "rueda abdominal", "ab wheel"], "core", "analitico", 2, "core_plancha_crunch"),
]

PALABRAS_EXCLUIDAS = [
    "salto", "jump", "plyo", "explosivo", "lanzamiento", "burpee",
    "snatch", "arrancada", "clean", "cargada", "jerk", "envion", "envión"
]


def cargar_diccionario_tecnico_v2() -> dict[str, dict]:
    ruta_v2 = os.path.join(os.path.dirname(__file__), "data", "rutina_ppl_biomecanica-v2.json")
    if not os.path.exists(ruta_v2):
        print(f"[AVISO] No se encontró {ruta_v2}. Se usarán cues genéricos.")
        return {}

    with open(ruta_v2, "r", encoding="utf-8") as f:
        data = json.load(f)

    indice = {}
    for dia_info in data.get("dias", {}).values():
        for ej in dia_info.get("ejercicios", []):
            indice[ej["id"]] = {
                "biomecanica": ej.get("biomecanica", ""),
                "cues_tecnicos": ej.get("cues_tecnicos", []),
                "errores_comunes": ej.get("errores_comunes", []),
            }
    return indice


def clasificar_biomecanica(nombre: str, equipo_norm: str) -> tuple[str, str, int, str | None]:
    nombre_l = nombre.lower()
    patron, mecanica, prioridad, ref_v2 = "general", "analitico", 3, None

    for keywords, pat, mec, prio, v2_id in REGLAS_BIOMECANICAS:
        if any(k in nombre_l for k in keywords):
            patron, mecanica, prioridad, ref_v2 = pat, mec, prio, v2_id
            break

    if equipo_norm in ["peso_corporal", "banda", "pesa_rusa"] and patron not in ["traccion_vertical", "aislamiento_triceps", "core"]:
        prioridad = 3

    return patron, mecanica, prioridad, ref_v2


def inferir_nivel_ejercicio(equipo_norm: str, nombre: str) -> str:
    nombre_l = nombre.lower()
    if any(k in nombre_l for k in ["peso muerto convencional", "sentadilla frontal", "bulgara", "búlgara", "nordico", "nórdico"]):
        return "avanzado"
    if equipo_norm in ["maquina", "maquina_palanca", "polea", "multipower"]:
        return "principiante"
    return "intermedio"


def inferir_zona_cuerpo(grupo: str) -> str:
    if grupo in ["cuadriceps", "isquiotibiales", "gluteos", "pantorrillas"]:
        return "tren_inferior"
    if grupo == "abdomen":
        return "core"
    return "tren_superior"


def seed_roles_y_permisos(db):
    permisos_data = [
        ("usuarios.gestionar", "Crear, editar o desactivar usuarios y roles"),
        ("ejercicios.crear", "Agregar o editar ejercicios en el catálogo"),
        ("ejercicios.ver", "Consultar catálogo de ejercicios"),
        ("anamnesis.gestionar", "Registrar y actualizar anamnesis propia"),
        ("rutinas.generar", "Generar rutinas automáticas basadas en anamnesis"),
        ("rutinas.asignar", "Crear o modificar rutinas para clientes"),
        ("sesiones.registrar", "Registrar series, pesos y RIR en entrenamiento"),
        ("progreso.ver", "Consultar analíticas y evaluaciones corporales"),
    ]
    permisos_obj = {}
    for codigo, desc in permisos_data:
        permiso = db.query(Permiso).filter_by(codigo=codigo).first()
        if not permiso:
            permiso = Permiso(codigo=codigo, descripcion=desc)
            db.add(permiso)
            db.flush()
        permisos_obj[codigo] = permiso

    roles_config = {
        "admin": {"descripcion": "Administrador total del sistema SaaS", "permisos": list(permisos_obj.keys())},
        "entrenador": {"descripcion": "Coach o instructor que gestiona rutinas y evaluaciones", "permisos": ["ejercicios.crear", "ejercicios.ver", "rutinas.generar", "rutinas.asignar", "progreso.ver"]},
        "cliente": {"descripcion": "Usuario final que entrena y registra su progreso", "permisos": ["ejercicios.ver", "anamnesis.gestionar", "rutinas.generar", "sesiones.registrar", "progreso.ver"]},
    }
    for nombre_rol, info in roles_config.items():
        rol = db.query(Rol).filter_by(nombre=nombre_rol).first()
        if not rol:
            rol = Rol(nombre=nombre_rol, descripcion=info["descripcion"])
            db.add(rol)
            db.flush()
        rol.permisos = [permisos_obj[p] for p in info["permisos"]]
    db.commit()


def seed_niveles_experiencia(db):
    niveles = [
        {"id": "principiante", "nombre": "Principiante", "descripcion_criterios": "Menos de 6-12 meses entrenando.", "series_semanales_min": 8, "series_semanales_max": 12},
        {"id": "intermedio", "nombre": "Intermedio", "descripcion_criterios": "Entre 1 y 3 años entrenando.", "series_semanales_min": 12, "series_semanales_max": 18},
        {"id": "avanzado", "nombre": "Avanzado", "descripcion_criterios": "Más de 3 años de experiencia.", "series_semanales_min": 16, "series_semanales_max": 22},
    ]
    for item in niveles:
        if not db.query(NivelExperiencia).filter_by(id=item["id"]).first():
            db.add(NivelExperiencia(**item))
    db.commit()


def seed_ejercicios(db):
    diccionario_v2 = cargar_diccionario_tecnico_v2()
    print("Descargando catálogo en español desde ExerciseGymGifsDB...")
    response = httpx.get(URL_GYM_GIFS_ES, timeout=30.0)
    response.raise_for_status()
    raw_data = response.json()
    lista = raw_data if isinstance(raw_data, list) else raw_data.get("exercises", [])

    db.query(Ejercicio).update({"activo": False})

    insertados = 0
    for item in lista:
        if item.get("category") != "strength":
            continue

        equip_raw = (item.get("equipment") or "other").lower()
        if equip_raw not in EQUIPO_MAP:
            continue
        equipo_norm = EQUIPO_MAP[equip_raw]

        nombre = (item.get("name") or "").strip()
        if not nombre or any(p in nombre.lower() for p in PALABRAS_EXCLUIDAS):
            continue

        patron, mecanica, prioridad, ref_v2 = clasificar_biomecanica(nombre, equipo_norm)
        if patron == "general":
            continue

        musculo_raw = (item.get("target") or item.get("muscle") or item.get("bodyPart") or "abdomen").lower()
        grupo_norm = MAPEO_MUSCULOS.get(musculo_raw, musculo_raw)
        if patron in ["aislamiento_hombro", "aislamiento_hombro_post"]:
            grupo_norm = "hombro_lateral"

        if grupo_norm not in ESTRES_ARTICULAR_POR_GRUPO:
            continue

        secundarios_raw = item.get("secondaryMuscles") or []
        secundarios_norm = list({
            MAPEO_MUSCULOS.get(m.lower(), m.lower())
            for m in secundarios_raw
            if MAPEO_MUSCULOS.get(m.lower(), m.lower()) in ESTRES_ARTICULAR_POR_GRUPO
        })

        tech_info = diccionario_v2.get(ref_v2, {}) if ref_v2 else {}
        cues = tech_info.get("cues_tecnicos") or item.get("instructions") or [
            "Ajusta la carga y adopta una postura estable antes de iniciar.",
            "Controla la fase excéntrica (bajada) durante 2 a 3 segundos.",
            "Realiza la fase concéntrica (subida) con control manteniendo la técnica.",
        ]

        slug = f"gym-{item.get('id', insertados)}".lower()
        existente = db.query(Ejercicio).filter_by(slug=slug).first()

        datos_ej = dict(
            nombre=nombre,
            grupo_muscular=grupo_norm,
            zona_cuerpo=inferir_zona_cuerpo(grupo_norm),
            patron_movimiento=patron,
            mecanica=mecanica,
            equipo_requerido=equipo_norm,
            nivel_recomendado=inferir_nivel_ejercicio(equipo_norm, nombre),
            prioridad_gym=prioridad,
            musculos_secundarios=secundarios_norm,
            zonas_estres_articular=ESTRES_ARTICULAR_POR_GRUPO.get(grupo_norm, []),
            biomecanica=tech_info.get("biomecanica") or f"Patrón {patron.replace('_', ' ')} orientado a {grupo_norm}.",
            instrucciones=cues,
            errores_comunes=tech_info.get("errores_comunes") or [],
            gif_url=item.get("gifUrl"),
            activo=True,
        )

        if existente:
            for k, v in datos_ej.items():
                setattr(existente, k, v)
        else:
            db.add(Ejercicio(slug=slug, **datos_ej))

        insertados += 1

    db.commit()
    print(f"[OK] {insertados} ejercicios curados en español con biomecánica y cues activos en Supabase.")


def seed_admin_user(db):
    admin_email = os.getenv("ADMIN_EMAIL", "admin@elevationgym.com")
    admin_password = os.getenv("ADMIN_PASSWORD", "admin123!")

    rol_admin = db.query(Rol).filter_by(nombre="admin").first()
    if not rol_admin:
        raise RuntimeError("El rol 'admin' no existe. Ejecuta seed_roles_y_permisos primero.")

    admin = db.query(Usuario).filter_by(email=admin_email).first()
    if admin:
        if admin.rol_id != rol_admin.id:
            admin.rol_id = rol_admin.id
            db.commit()
        print(f"[OK] Usuario admin verificado: {admin_email}")
        return

    nuevo_admin = Usuario(
        rol_id=rol_admin.id,
        nombres="Dueño",
        apellidos="Elevation Gym",
        email=admin_email,
        password_hash=get_password_hash(admin_password),
        activo=True,
    )
    db.add(nuevo_admin)
    db.commit()
    print(f"[OK] Usuario admin creado: {admin_email}")


def main():
    db = SessionLocal()
    try:
        seed_roles_y_permisos(db)
        seed_admin_user(db)
        seed_niveles_experiencia(db)
        seed_ejercicios(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()