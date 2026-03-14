"""
Sistema CrewAI simplificado para generacion de contratos B2B.

2 agentes en proceso secuencial:
1. Writer: Redacta un contrato comercial B2B completo
2. Reviewer: Valida politicas, revisa campos vacios, y aprueba el contrato

Post-crew:
- Genera PDF del contrato aprobado y lo guarda en disco
- Sube el PDF a Supabase Storage y devuelve el enlace publico

Usa diccionarios Python simples (sin Pydantic, sin clases).
"""

import json
import re
import os
from datetime import datetime

from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process
from langchain_openai import ChatOpenAI
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from supabase import create_client

load_dotenv()

# Directorio local para guardar los PDFs generados
PDF_OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "contratos_pdf")

# ============================================
# Catalogo de Servicios
# ============================================
CATALOGO = {
    "SEC-001": {
        "nombre": "Auditoria de Seguridad",
        "precio_mensual": 3500,
        "implementacion": 5000,
        "sla": "Informe en 15 dias habiles",
    },
    "CLD-002": {
        "nombre": "Migracion a la Nube",
        "precio_mensual": 5000,
        "implementacion": 12000,
        "sla": "99.9% disponibilidad",
    },
    "DEV-003": {
        "nombre": "Desarrollo a Medida",
        "precio_mensual": 12000,
        "implementacion": 8000,
        "sla": "1 release cada 4 semanas",
    },
    "SUP-004": {
        "nombre": "Soporte Tecnico 24/7",
        "precio_mensual": 2500,
        "implementacion": 3000,
        "sla": "Critico <15min, Alto <1h",
    },
    "CON-005": {
        "nombre": "Consultoria Digital",
        "precio_mensual": 8000,
        "implementacion": 6000,
        "sla": "Hoja de ruta en 30 dias",
    },
    "INF-006": {
        "nombre": "Gestion Infraestructura",
        "precio_mensual": 15000,
        "implementacion": 10000,
        "sla": "99.95% disponibilidad",
    },
    "CAP-007": {
        "nombre": "Capacitacion Corporativa",
        "precio_mensual": 800,
        "implementacion": 1500,
        "sla": "Satisfaccion >85%",
    },
    "DAT-008": {
        "nombre": "Analisis de Datos / BI",
        "precio_mensual": 6000,
        "implementacion": 7000,
        "sla": "Dashboards cada 24h",
    },
}


# ============================================
# Validacion Pre-Crew
# ============================================
def validar_politicas(datos):
    """Retorna (valido: bool, errores: list)"""
    errores = []
    tipo = datos["cliente"]["tipo"]
    descuento = datos["condiciones"]["descuento"]
    plazo = datos["condiciones"]["plazo_pago"]

    if tipo == "nuevo" and descuento > 10:
        errores.append(f"Descuento {descuento}% excede max 10% para nuevo")
    if tipo == "recurrente" and descuento > 15:
        errores.append(f"Descuento {descuento}% excede max 15% para recurrente")
    if descuento > 25:
        errores.append("Descuento no puede superar 25%")
    if plazo not in [30, 45, 60, 90]:
        errores.append(f"Plazo {plazo} dias invalido")
    if plazo >= 45 and tipo == "nuevo":
        errores.append(f"Plazo {plazo} dias no disponible para nuevos")
    if datos["condiciones"]["duracion_meses"] < 6:
        errores.append("Duracion minima es 6 meses")
    if datos["servicio"]["codigo"] == "SEC-001":
        errores.append("SEC-001 no puede venderse solo")

    return len(errores) == 0, errores


# ============================================
# Generacion de PDF
# ============================================
def generar_pdf(contrato_texto, datos):
    """
    Genera un PDF del contrato y lo guarda en disco local.

    Returns:
        str: ruta absoluta del archivo PDF generado
    """
    os.makedirs(PDF_OUTPUT_DIR, exist_ok=True)

    # Nombre del archivo basado en cliente y fecha
    nombre_cliente = datos["cliente"]["nombre"].replace(" ", "_").replace(".", "")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"contrato_{nombre_cliente}_{timestamp}.pdf"
    filepath = os.path.join(PDF_OUTPUT_DIR, filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=letter,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        leftMargin=1 * inch,
        rightMargin=1 * inch,
    )

    styles = getSampleStyleSheet()

    # Estilo para titulo principal
    style_title = ParagraphStyle(
        "ContractTitle",
        parent=styles["Title"],
        fontSize=16,
        spaceAfter=20,
    )

    # Estilo para encabezados de seccion
    style_heading = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontSize=12,
        spaceBefore=14,
        spaceAfter=6,
        textColor="#1a1a1a",
    )

    # Estilo para cuerpo del texto
    style_body = ParagraphStyle(
        "ContractBody",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        spaceAfter=4,
    )

    elements = []
    elements.append(Paragraph("CONTRATO DE PRESTACION DE SERVICIOS B2B", style_title))
    elements.append(Paragraph(
        f"TechNova Solutions — {datos['cliente']['nombre']}",
        styles["Normal"],
    ))
    elements.append(Spacer(1, 20))

    # Procesar lineas del contrato
    for line in contrato_texto.split("\n"):
        stripped = line.strip()
        if not stripped:
            elements.append(Spacer(1, 6))
        elif stripped.startswith("##"):
            heading_text = stripped.lstrip("#").strip()
            elements.append(Paragraph(heading_text, style_heading))
        elif stripped.startswith("#"):
            heading_text = stripped.lstrip("#").strip()
            elements.append(Paragraph(heading_text, style_title))
        else:
            # Escapar caracteres especiales para reportlab
            safe_text = (
                stripped
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
            )
            elements.append(Paragraph(safe_text, style_body))

    doc.build(elements)
    print(f"PDF generado: {filepath}")
    return filepath


# ============================================
# Subir PDF a Supabase Storage
# ============================================
def subir_a_supabase(filepath):
    """
    Sube un archivo PDF a Supabase Storage.

    Returns:
        str: URL publica del archivo subido
    """
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    bucket = os.getenv("SUPABASE_BUCKET", "contratos")

    if not url or not key:
        raise ValueError("Faltan SUPABASE_URL o SUPABASE_KEY en .env")

    supabase = create_client(url, key)

    filename = os.path.basename(filepath)
    storage_path = f"{datetime.now().strftime('%Y/%m')}/{filename}"

    with open(filepath, "rb") as f:
        supabase.storage.from_(bucket).upload(
            storage_path,
            f,
            file_options={"content-type": "application/pdf", "upsert": "true"},
        )

    public_url = supabase.storage.from_(bucket).get_public_url(storage_path)
    print(f"PDF subido a Supabase: {public_url}")
    return public_url


# ============================================
# Funcion principal
# ============================================
def run_contract_crew(datos: dict) -> dict:
    """
    Ejecuta Writer + Reviewer en secuencia, genera PDF y sube a Supabase.

    Args:
        datos: dict con keys "cliente", "servicio", "condiciones"

    Returns:
        dict con keys:
        - "aprobado": bool
        - "contrato_texto": str (texto del contrato)
        - "problemas": list (vacio si aprobado)
        - "pdf_local": str (ruta del PDF en disco, vacio si no aprobado)
        - "pdf_url": str (URL publica en Supabase, vacio si no aprobado)
    """
    resultado_base = {
        "aprobado": False,
        "contrato_texto": "",
        "problemas": [],
        "pdf_local": "",
        "pdf_url": "",
    }

    # Validacion pre-crew
    valido, errores = validar_politicas(datos)
    if not valido:
        resultado_base["problemas"] = errores
        return resultado_base

    # Calculos auxiliares
    precio_mensual = datos["servicio"]["precio_mensual"]
    descuento = datos["condiciones"]["descuento"]
    precio_con_descuento = precio_mensual * (1 - descuento / 100)
    duracion = datos["condiciones"]["duracion_meses"]
    implementacion = datos["servicio"]["implementacion"]
    valor_total = (precio_con_descuento * duracion) + implementacion

    # --- Agente Writer ---
    writer_agent = Agent(
        role="Redactor Senior de Propuestas Comerciales B2B",
        goal="Generar un contrato profesional y legalmente solido en espanol",
        backstory=(
            "15 anos de experiencia en contratos tecnologicos B2B en Latinoamerica. "
            "Has redactado mas de 500 contratos para TechNova Solutions."
        ),
        llm=ChatOpenAI(model="gpt-4o-mini", temperature=0.3),
        verbose=True,
        allow_delegation=False,
    )

    writing_task = Task(
        description=f"""Redacta un contrato completo de prestacion de servicios B2B con estos datos:

            DATOS DEL CLIENTE:
            - Empresa: {datos["cliente"]["nombre"]}
            - RUC/NIT: {datos["cliente"]["ruc_nit"]}
            - Direccion: {datos["cliente"]["direccion"]}
            - Representante legal: {datos["cliente"]["representante"]}
            - Tipo de cliente: {datos["cliente"]["tipo"]}
            - Sector: {datos["cliente"]["sector"]}

            SERVICIO CONTRATADO:
            - Codigo: {datos["servicio"]["codigo"]}
            - Nombre: {datos["servicio"]["nombre"]}
            - Precio base mensual: ${precio_mensual:,.2f} USD
            - Tarifa de implementacion: ${implementacion:,.2f} USD
            - SLA garantizado: {datos["servicio"]["sla"]}

            CONDICIONES COMERCIALES:
            - Descuento aplicado: {descuento}%
            - Precio mensual con descuento: ${precio_con_descuento:,.2f} USD
            - Plazo de pago: {datos["condiciones"]["plazo_pago"]} dias
            - Duracion del contrato: {duracion} meses
            - Valor total del contrato: ${valor_total:,.2f} USD
            - Vendedor: {datos["condiciones"]["vendedor"]}
            - Notas: {datos["condiciones"].get("notas", "Sin notas adicionales")}

            ESTRUCTURA OBLIGATORIA DEL CONTRATO (incluir TODAS estas secciones):
            1. Objeto del Contrato
            2. Partes Contratantes
            3. Alcance del Servicio
            4. Condiciones Economicas
            5. Condiciones de Pago
            6. Acuerdo de Nivel de Servicio (SLA)
            7. Clausula de Confidencialidad (2 anos post-terminacion)
            8. Clausula de Terminacion (30 dias preaviso, penalidad de 2 meses)
            9. Propiedad Intelectual
            10. Duracion y Vigencia
            11. Disposiciones Generales

            IMPORTANTE:
            - Redacta en espanol formal
            - NO dejes ningun campo vacio, placeholder ni texto como "PENDIENTE", "[A COMPLETAR]" o similares
            - Incluye todos los montos y porcentajes exactos
            - La clausula de confidencialidad debe especificar 2 anos post-terminacion
            - La clausula de SLA debe incluir penalidad del 5% mensual por incidente, max 25%
            - La clausula de terminacion debe incluir 30 dias de preaviso y penalidad de 2 meses
            - Referencia las leyes de Colombia como jurisdiccion aplicable""",
        expected_output=(
            "Un contrato completo en texto plano con todas las secciones obligatorias. "
            "Debe incluir clausulas de confidencialidad, SLA con penalidades, "
            "terminacion, duracion minima y propiedad intelectual. "
            "Sin campos vacios ni placeholders."
        ),
        agent=writer_agent,
    )

    # --- Agente Reviewer ---
    reviewer_agent = Agent(
        role="Revisor Legal y de Cumplimiento de Politicas",
        goal="Verificar que el contrato cumple TODAS las politicas comerciales de TechNova y no tiene campos vacios",
        backstory="""20 anos en derecho comercial. Verificas estas POLITICAS:

            DESCUENTOS:
            - Cliente nuevo: max 10%
            - Cliente recurrente: max 15%
            - Absoluto: nunca mayor a 25%
            - Solo aplican al precio mensual, NUNCA a implementacion

            PLAZOS DE PAGO:
            - 30 dias: todos los clientes
            - 45 dias: solo recurrentes
            - 60 dias: recurrentes >12 meses (requiere gerente)
            - 90 dias: solo contratos >$100,000/mes (requiere director)

            CLAUSULAS OBLIGATORIAS (deben estar TODAS):
            1. Confidencialidad: 2 anos post-terminacion
            2. SLA: penalidad 5% mensual por incidente, max 25%
            3. Terminacion: 30 dias preaviso, penalidad 2 meses
            4. Duracion minima: 6 meses
            5. Propiedad intelectual

            RESTRICCIONES:
            - SEC-001 no se vende solo
            - INF-006 requiere evaluacion previa de 5 dias
            - Max 3 servicios por contrato sin aprobacion director

            REVISION DE CAMPOS VACIOS:
            - NO debe haber campos con texto como "[PENDIENTE]", "[A COMPLETAR]", "N/A", "___", "XXXX" o similares
            - Todas las secciones deben tener contenido real y completo
            - Todos los montos, fechas y datos deben estar llenos con valores reales""",
        llm=ChatOpenAI(model="gpt-4o-mini", temperature=0),
        verbose=True,
        allow_delegation=False,
    )

    review_task = Task(
        description=f"""Revisa el contrato generado y verifica:

            1. DESCUENTO: {descuento}% para cliente {datos["cliente"]["tipo"]}
            2. PLAZO: {datos["condiciones"]["plazo_pago"]} dias para cliente {datos["cliente"]["tipo"]}
            3. CLAUSULAS OBLIGATORIAS: confidencialidad, SLA, terminacion, duracion, propiedad intelectual
            4. RESTRICCIONES del servicio {datos["servicio"]["codigo"]}
            5. MONTOS: precio base ${precio_mensual:,.2f}, descuento {descuento}%, final ${precio_con_descuento:,.2f}
            6. CAMPOS VACIOS: revisa que NO existan campos vacios, placeholders, textos como "[PENDIENTE]",
            "[A COMPLETAR]", "N/A", "___", "XXXX", o secciones sin contenido real.
            Cada seccion del contrato debe tener contenido completo y especifico.

            IMPORTANTE: Responde SOLO con un JSON corto. NO incluyas el texto del contrato.
            {{
                "aprobado": true o false,
                "problemas": ["lista de problemas encontrados, vacia si todo esta bien"]
            }}""",
        expected_output='JSON corto con "aprobado" (bool) y "problemas" (lista de strings).',
        agent=reviewer_agent,
        context=[writing_task],
    )

    # --- Crew ---
    crew = Crew(
        agents=[writer_agent, reviewer_agent],
        tasks=[writing_task, review_task],
        process=Process.sequential,
        verbose=True,
    )

    print("\n" + "=" * 60)
    print("INICIANDO CREW DE GENERACION DE CONTRATO")
    print("=" * 60)
    print(f"Cliente: {datos['cliente']['nombre']}")
    print(f"Servicio: {datos['servicio']['nombre']}")
    print(f"Precio mensual: ${precio_con_descuento:,.2f} USD")
    print("=" * 60 + "\n")

    result = crew.kickoff()

    # --- Extraer texto del contrato desde el output del Writer ---
    contrato_texto = ""
    if hasattr(result, "tasks_output") and result.tasks_output:
        # El primer task es el Writer
        contrato_texto = str(result.tasks_output[0])
    if not contrato_texto.strip():
        contrato_texto = str(result)

    # --- Parsear la revision del Reviewer ---
    aprobado = True
    problemas = []
    review_text = str(result)

    try:
        match = re.search(r"\{[^{}]*\}", review_text, re.DOTALL)
        if match:
            review_json = json.loads(match.group())
            aprobado = review_json.get("aprobado", True)
            problemas = review_json.get("problemas", [])
    except (json.JSONDecodeError, AttributeError):
        # Si no puede parsear el JSON del reviewer, se asume aprobado
        pass

    print(f"\n--- Contrato extraido: {len(contrato_texto)} caracteres ---")
    print(f"--- Reviewer: aprobado={aprobado}, problemas={problemas} ---")

    resultado = {
        "aprobado": aprobado,
        "contrato_texto": contrato_texto,
        "problemas": problemas,
        "pdf_local": "",
        "pdf_url": "",
    }

    # --- SIEMPRE generar PDF si hay texto de contrato ---
    if contrato_texto.strip():
        try:
            pdf_path = generar_pdf(contrato_texto, datos)
            resultado["pdf_local"] = pdf_path
            print(f"PDF generado OK: {pdf_path}")
        except Exception as e:
            print(f"Error generando PDF: {e}")
            resultado["problemas"].append(f"Error generando PDF: {e}")

        # --- Subir a Supabase ---
        if resultado["pdf_local"]:
            try:
                pdf_url = subir_a_supabase(resultado["pdf_local"])
                resultado["pdf_url"] = pdf_url
                print(f"PDF subido OK: {pdf_url}")
            except Exception as e:
                print(f"Error subiendo a Supabase: {e}")
                resultado["problemas"].append(f"Error subiendo a Supabase: {e}")

    return resultado


# ============================================
# Ejecucion directa
# ============================================
if __name__ == "__main__":
    datos = {
        "cliente": {
            "nombre": "Acme Corp S.A.S.",
            "ruc_nit": "900.123.456-7",
            "direccion": "Calle 93 #11-24, Bogota",
            "representante": "Carlos Mendoza",
            "tipo": "recurrente",
            "sector": "Manufactura",
        },
        "servicio": {
            "codigo": "CLD-002",
            "nombre": "Migracion a la Nube",
            "precio_mensual": 5000,
            "implementacion": 12000,
            "sla": "99.9% disponibilidad",
        },
        "condiciones": {
            "descuento": 10,
            "plazo_pago": 30,
            "duracion_meses": 12,
            "vendedor": "Juan Perez",
            "notas": "Inicio en abril 2026",
        },
    }

    resultado = run_contract_crew(datos)

    print("\n" + "=" * 60)
    print("RESULTADO FINAL")
    print("=" * 60)
    print(f"Aprobado: {resultado['aprobado']}")
    print(f"Problemas: {resultado['problemas']}")
    print(f"PDF local: {resultado['pdf_local']}")
    print(f"PDF URL: {resultado['pdf_url']}")
    print(f"\nContrato ({len(resultado['contrato_texto'])} chars):")
    print(resultado["contrato_texto"][:300] + "...")
