"""
Servidor MCP para generacion de contratos B2B con CrewAI.

Expone 3 tools:
- listar_servicios: Consulta el catalogo de servicios disponibles
- validar_contrato: Valida las condiciones contra las politicas sin generar el contrato
- generar_contrato: Ejecuta el crew completo (Writer + Reviewer + PDF + Supabase)

Ejecutar:
    source .venv/bin/activate
    python mcp_server.py

O con fastmcp:
    fastmcp run mcp_server.py
"""

import os

from fastmcp import FastMCP

mcp = FastMCP(
    name="TechNova Contratos B2B",
    instructions=(
        "Servidor para generar contratos B2B de TechNova Solutions. "
        "Usa 'listar_servicios' para ver el catalogo, "
        "'validar_contrato' para verificar condiciones antes de generar, "
        "y 'generar_contrato' para crear el contrato completo con PDF."
    ),
)


def _load_crew():
    """Import lazy de crew_simple para no bloquear el arranque del servidor."""
    from crew_simple import CATALOGO, validar_politicas, run_contract_crew
    return CATALOGO, validar_politicas, run_contract_crew


# ============================================
# Tool 1: Listar servicios del catalogo
# ============================================
@mcp.tool()
def listar_servicios() -> dict:
    """
    Lista todos los servicios disponibles en el catalogo de TechNova Solutions.
    Devuelve codigo, nombre, precio mensual, costo de implementacion y SLA de cada servicio.
    Usa esto para saber que servicios se pueden contratar y sus precios.
    """
    CATALOGO, _, _ = _load_crew()
    return {
        "servicios": [
            {
                "codigo": codigo,
                "nombre": info["nombre"],
                "precio_mensual_usd": info["precio_mensual"],
                "implementacion_usd": info["implementacion"],
                "sla": info["sla"],
            }
            for codigo, info in CATALOGO.items()
        ],
        "total_servicios": len(CATALOGO),
    }


# ============================================
# Tool 2: Validar condiciones del contrato
# ============================================
@mcp.tool()
def validar_contrato(
    codigo_servicio: str,
    tipo_cliente: str,
    descuento: float,
    plazo_pago: int,
    duracion_meses: int,
) -> dict:
    """
    Valida que las condiciones comerciales cumplan las politicas de TechNova
    SIN generar el contrato. Util para verificar antes de enviar a generar.

    Args:
        codigo_servicio: Codigo del servicio del catalogo (ej: "CLD-002")
        tipo_cliente: "nuevo" o "recurrente"
        descuento: Porcentaje de descuento (ej: 10)
        plazo_pago: Dias de plazo de pago (30, 45, 60 o 90)
        duracion_meses: Duracion del contrato en meses (minimo 6)
    """
    CATALOGO, validar_politicas, _ = _load_crew()

    if codigo_servicio not in CATALOGO:
        return {
            "valido": False,
            "errores": [f"Servicio '{codigo_servicio}' no existe en el catalogo"],
        }

    datos = {
        "cliente": {"tipo": tipo_cliente},
        "servicio": {"codigo": codigo_servicio},
        "condiciones": {
            "descuento": descuento,
            "plazo_pago": plazo_pago,
            "duracion_meses": duracion_meses,
        },
    }

    valido, errores = validar_politicas(datos)
    return {"valido": valido, "errores": errores}


# ============================================
# Tool 3: Generar contrato completo
# ============================================
@mcp.tool()
def generar_contrato(
    nombre_empresa: str,
    ruc_nit: str,
    direccion: str,
    representante: str,
    tipo_cliente: str,
    sector: str,
    codigo_servicio: str,
    descuento: float,
    plazo_pago: int,
    duracion_meses: int,
    vendedor: str,
    notas: str = "",
) -> dict:
    """
    Genera un contrato B2B completo usando el crew de agentes CrewAI.
    El Writer redacta el contrato, el Reviewer lo valida, se genera un PDF
    y se sube a Supabase Storage.

    Args:
        nombre_empresa: Nombre de la empresa cliente (ej: "Acme Corp S.A.S.")
        ruc_nit: RUC o NIT de la empresa (ej: "900.123.456-7")
        direccion: Direccion fiscal de la empresa
        representante: Nombre del representante legal
        tipo_cliente: "nuevo" o "recurrente"
        sector: Sector economico de la empresa (ej: "Manufactura", "Tecnologia")
        codigo_servicio: Codigo del servicio del catalogo (ej: "CLD-002")
        descuento: Porcentaje de descuento (ej: 10)
        plazo_pago: Dias de plazo de pago (30, 45, 60 o 90)
        duracion_meses: Duracion del contrato en meses (minimo 6)
        vendedor: Nombre del vendedor que genera el contrato
        notas: Notas adicionales opcionales
    """
    CATALOGO, _, run_contract_crew = _load_crew()

    if codigo_servicio not in CATALOGO:
        return {
            "aprobado": False,
            "problemas": [f"Servicio '{codigo_servicio}' no existe en el catalogo"],
            "contrato_texto": "",
            "pdf_local": "",
            "pdf_url": "",
        }

    servicio = CATALOGO[codigo_servicio]

    datos = {
        "cliente": {
            "nombre": nombre_empresa,
            "ruc_nit": ruc_nit,
            "direccion": direccion,
            "representante": representante,
            "tipo": tipo_cliente,
            "sector": sector,
        },
        "servicio": {
            "codigo": codigo_servicio,
            "nombre": servicio["nombre"],
            "precio_mensual": servicio["precio_mensual"],
            "implementacion": servicio["implementacion"],
            "sla": servicio["sla"],
        },
        "condiciones": {
            "descuento": descuento,
            "plazo_pago": plazo_pago,
            "duracion_meses": duracion_meses,
            "vendedor": vendedor,
            "notas": notas,
        },
    }

    return run_contract_crew(datos)


# ============================================
# Punto de entrada
# ============================================
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
