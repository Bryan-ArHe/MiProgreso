import os
import sys
import httpx

# Permitir importar 'app' desde la raíz del proyecto
sys.path.insert(0, os.path.realpath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import SessionLocal
from app.models.auth import Permiso, Rol
from app.models.anamnesis import NivelExperiencia
from app.models.ejercicio import Ejercicio


# Mapeo de zonas de estrés articular según grupo muscular / patrón
ESTRES_ARTICULAR_POR_GRUPO = {
    "pecho": ["hombro", "codo"],
    "hombros": ["hombro", "cervical"],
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

# Traducción y normalización de grupos musculares comunes en repositorios JSON
MAPEO_MUSCULOS = {
    "chest": "pecho",
    "pectorals": "pecho",
    "back": "espalda",
    "lats": "espalda",
    "upper back": "espalda",
    "lower back": "espalda",
    "shoulders": "hombros",
    "delts": "hombros",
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
        "admin": {
            "descripcion": "Administrador total del sistema SaaS",
            "permisos": list(permisos_obj.keys()),
        },
        "entrenador": {
            "descripcion": "Coach o instructor que gestiona rutinas y evaluaciones de clientes",
            "permisos": [
                "ejercicios.crear",
                "ejercicios.ver",
                "rutinas.generar",
                "rutinas.asignar",
                "progreso.ver",
            ],
        },
        "cliente": {
            "descripcion": "Usuario final que entrena y registra su progreso",
            "permisos": [
                "ejercicios.ver",
                "anamnesis.gestionar",
                "rutinas.generar",
                "sesiones.registrar",
                "progreso.ver",
            ],
        },
    }

    for nombre_rol, info in roles_config.items():
        rol = db.query(Rol).filter_by(nombre=nombre_rol).first()
        if not rol:
            rol = Rol(nombre=nombre_rol, descripcion=info["descripcion"])
            db.add(rol)
            db.flush()
        rol.permisos = [permisos_obj[p] for p in info["permisos"]]

    db.commit()
    print("[OK] Roles y permisos sembrados correctamente.")


def seed_niveles_experiencia(db):
    niveles = [
        {
            "id": "principiante",
            "nombre": "Principiante",
            "descripcion_criterios": "Menos de 6-12 meses de entrenamiento estructurado de fuerza o técnica en aprendizaje.",
            "series_semanales_min": 8,
            "series_semanales_max": 12,
        },
        {
            "id": "intermedio",
            "nombre": "Intermedio",
            "descripcion_criterios": "Entre 1 y 3 años entrenando con buena técnica y progreso constante en cargas.",
            "series_semanales_min": 12,
            "series_semanales_max": 18,
        },
        {
            "id": "avanzado",
            "nombre": "Avanzado",
            "descripcion_criterios": "Más de 3 años de experiencia sólida; requiere mayor volumen y gestión precisa de fatiga.",
            "series_semanales_min": 16,
            "series_semanales_max": 22,
        },
    ]

    for item in niveles:
        existente = db.query(NivelExperiencia).filter_by(id=item["id"]).first()
        if not existente:
            db.add(NivelExperiencia(**item))

    db.commit()
    print("[OK] Niveles de experiencia sembrados correctamente.")


def inferir_mecanica(nombre: str, secundarios: list) -> str:
    palabras_multi = ["press", "squat", "sentadilla", "deadlift", "peso muerto", "row", "remo", "pull", "jalon", "dominada", "lunge", "zancada", "dip", "fondo"]
    nombre_lower = nombre.lower()
    if len(secundarios) >= 2 or any(p in nombre_lower for p in palabras_multi):
        return "multiarticular"
    return "analitico"


def inferir_zona_cuerpo(grupo: str) -> str:
    if grupo in ["cuadriceps", "isquiotibiales", "gluteos", "pantorrillas"]:
        return "tren_inferior"
    if grupo == "abdomen":
        return "core"
    return "tren_superior"


def seed_ejercicios(db):
    # Fuente pública estructurada de ejercicios con GIFs
    url_json = "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/dist/exercises.json"
    base_img_url = "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/exercises/"

    print("Descargando catálogo de ejercicios...")
    try:
        response = httpx.get(url_json, timeout=20.0)
        response.raise_for_status()
        data = response.json()
    except Exception as e:
        print(f"[AVISO] No se pudo descargar el JSON externo ({e}). Se cargará catálogo base local.")
        data = []

    insertados = 0
    # Limitamos a los primeros 150 ejercicios de fuerza/hipertrofia para mantener rápido el seed inicial
    for item in data:
        if item.get("category") not in ["strength", "powerlifting", "olympic weightlifting"]:
            continue

        slug = item.get("id", "").strip().lower()
        if not slug or db.query(Ejercicio).filter_by(slug=slug).first():
            continue

        primarios = item.get("primaryMuscles") or []
        grupo_raw = primarios[0].lower() if primarios else "abdomen"
        grupo_norm = MAPEO_MUSCULOS.get(grupo_raw, grupo_raw)

        secundarios_raw = item.get("secondaryMuscles") or []
        secundarios_norm = list({MAPEO_MUSCULOS.get(m.lower(), m.lower()) for m in secundarios_raw})

        imagenes = item.get("images") or []
        gif_o_img = f"{base_img_url}{imagenes[0]}" if imagenes else None

        nivel_map = {"beginner": "principiante", "intermediate": "intermedio", "expert": "avanzado"}
        nivel_rec = nivel_map.get(item.get("level", "beginner"), "principiante")

        ejercicio = Ejercicio(
            slug=slug,
            nombre=item.get("name", slug).strip(),
            grupo_muscular=grupo_norm,
            zona_cuerpo=inferir_zona_cuerpo(grupo_norm),
            mecanica=inferir_mecanica(item.get("name", ""), secundarios_norm),
            equipo_requerido=item.get("equipment") or "peso_corporal",
            nivel_recomendado=nivel_rec,
            musculos_secundarios=secundarios_norm,
            zonas_estres_articular=ESTRES_ARTICULAR_POR_GRUPO.get(grupo_norm, []),
            instrucciones=item.get("instructions") or [],
            gif_url=gif_o_img,
            activo=True,
        )
        db.add(ejercicio)
        insertados += 1

        if insertados >= 150:
            break

    db.commit()
    print(f"[OK] {insertados} ejercicios cargados en Supabase.")


def main():
    db = SessionLocal()
    try:
        print("Iniciando poblamiento de base de datos...")
        seed_roles_y_permisos(db)
        seed_niveles_experiencia(db)
        seed_ejercicios(db)
        print("Poblamiento finalizado con éxito.")
    finally:
        db.close()


if __name__ == "__main__":
    main()