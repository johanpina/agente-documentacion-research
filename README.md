# TechNova Contratos B2B - Agente MCP con CrewAI

Sistema multiagente que genera contratos comerciales B2B de forma automatizada. Expuesto como servidor **MCP (Model Context Protocol)** para que cualquier cliente MCP (Claude Desktop, Cursor, agentes custom, etc.) pueda generar contratos con una sola llamada.

**Servidor publico:** `https://agente-documentacion-research.onrender.com/mcp`

---

## Que hace el sistema

Un vendedor pide un contrato (por chat, API o MCP client) y el sistema:

1. **Valida** las condiciones comerciales contra las politicas de la empresa
2. **Redacta** el contrato completo usando un agente Writer (CrewAI + GPT-4o-mini)
3. **Revisa** el contrato con un agente Reviewer que verifica clausulas, montos y politicas
4. **Genera un PDF** profesional con ReportLab
5. **Sube el PDF** a Supabase Storage y devuelve el enlace publico

```
Vendedor -> MCP Client -> MCP Server -> CrewAI (Writer + Reviewer) -> PDF -> Supabase -> URL publica
```

## Arquitectura

```
mcp_server.py          Servidor FastMCP - expone 3 tools via HTTP
    |
    +-- crew_simple.py     Motor CrewAI con 2 agentes:
          |                  - Writer: redacta el contrato
          |                  - Reviewer: valida politicas y clausulas
          |
          +-- generar_pdf()       Genera PDF con ReportLab
          +-- subir_a_supabase()  Sube a Supabase Storage
```

## Tools MCP disponibles

| Tool | Descripcion |
|------|-------------|
| `listar_servicios` | Devuelve el catalogo completo: codigos, nombres, precios y SLA |
| `validar_contrato` | Verifica condiciones contra politicas sin generar nada (rapido) |
| `generar_contrato` | Ejecuta todo el flujo: Writer -> Reviewer -> PDF -> Supabase |

## Catalogo de servicios

| Codigo | Servicio | Precio/mes | Implementacion | SLA |
|--------|----------|-----------|----------------|-----|
| SEC-001 | Auditoria de Seguridad | $3,500 | $5,000 | Informe en 15 dias |
| CLD-002 | Migracion a la Nube | $5,000 | $12,000 | 99.9% disponibilidad |
| DEV-003 | Desarrollo a Medida | $12,000 | $8,000 | 1 release / 4 semanas |
| SUP-004 | Soporte Tecnico 24/7 | $2,500 | $3,000 | Critico <15min |
| CON-005 | Consultoria Digital | $8,000 | $6,000 | Hoja de ruta en 30 dias |
| INF-006 | Gestion Infraestructura | $15,000 | $10,000 | 99.95% disponibilidad |
| CAP-007 | Capacitacion Corporativa | $800 | $1,500 | Satisfaccion >85% |
| DAT-008 | Analisis de Datos / BI | $6,000 | $7,000 | Dashboards cada 24h |

## Politicas comerciales que el sistema valida

**Descuentos:**
- Cliente nuevo: max 10%
- Cliente recurrente: max 15%
- Absoluto: nunca mayor a 25%
- Solo aplican al precio mensual, nunca a implementacion

**Plazos de pago:**
- 30 dias: todos los clientes
- 45 dias: solo recurrentes
- 60 dias: recurrentes con >12 meses (requiere gerente)
- 90 dias: solo contratos >$100,000/mes (requiere director)

**Clausulas obligatorias:**
- Confidencialidad (2 anos post-terminacion)
- SLA con penalidad 5% mensual por incidente, max 25%
- Terminacion con 30 dias preaviso y penalidad de 2 meses
- Duracion minima 6 meses
- Propiedad intelectual

**Restricciones:**
- SEC-001 no se vende solo
- INF-006 requiere evaluacion previa de 5 dias
- Max 3 servicios por contrato sin aprobacion de director

---

## Instalacion local

### Requisitos
- Python 3.10 - 3.13 (CrewAI no soporta 3.14+)
- API key de OpenAI
- Proyecto en Supabase con bucket de Storage

### Pasos

```bash
# 1. Clonar el repositorio
git clone https://github.com/johanpina/agente-documentacion-research.git
cd agente-documentacion-research

# 2. Crear entorno virtual e instalar dependencias
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Configurar variables de entorno
cp .env.example .env
# Editar .env con tus credenciales
```

### Variables de entorno (.env)

```env
OPENAI_API_KEY=sk-proj-tu-key-de-openai
SUPABASE_URL=https://tu-proyecto.supabase.co
SUPABASE_KEY=tu-anon-key-de-supabase
SUPABASE_BUCKET=contratos-docs
```

### Ejecutar localmente

```bash
source .venv/bin/activate
python mcp_server.py
# Servidor MCP escuchando en http://localhost:8080/mcp
```

---

## Conectar desde un MCP client

### Servidor publico (ya desplegado)

```json
{
  "mcpServers": {
    "technova-contratos": {
      "url": "https://agente-documentacion-research.onrender.com/mcp"
    }
  }
}
```

### Servidor local

```json
{
  "mcpServers": {
    "technova-contratos": {
      "url": "http://localhost:8080/mcp"
    }
  }
}
```

### Modo stdio (Claude Desktop con binario local)

```json
{
  "mcpServers": {
    "technova-contratos": {
      "command": "/ruta/a/.venv/bin/python",
      "args": ["/ruta/a/mcp_server.py"]
    }
  }
}
```

---

## Desplegar en Render

### 1. Fork o clona el repo en tu GitHub

### 2. Crea un Web Service en Render

- Ve a [dashboard.render.com](https://dashboard.render.com) -> **New -> Web Service**
- Conecta tu repositorio de GitHub
- Configura:

| Campo | Valor |
|-------|-------|
| **Language** | Python 3 |
| **Branch** | main |
| **Build Command** | `pip install -r requirements.txt` |
| **Start Command** | `python mcp_server.py` |

### 3. Agrega las variables de entorno

En la seccion **Environment** del servicio en Render:

| Variable | Valor |
|----------|-------|
| `OPENAI_API_KEY` | Tu API key de OpenAI |
| `SUPABASE_URL` | URL de tu proyecto Supabase |
| `SUPABASE_KEY` | Anon key (publica) de Supabase |
| `SUPABASE_BUCKET` | `contratos-docs` |

### 4. Deploy

Render detectara el archivo `.python-version` y usara Python 3.11.12. El servidor arrancara automaticamente en el puerto que Render asigne.

Tu endpoint MCP quedara en: `https://tu-servicio.onrender.com/mcp`

---

## Ejemplo de uso desde Python

```python
from fastmcp import Client

async def main():
    async with Client("https://agente-documentacion-research.onrender.com/mcp") as client:
        # Ver servicios disponibles
        servicios = await client.call_tool("listar_servicios", {})
        print(servicios)

        # Validar antes de generar
        validacion = await client.call_tool("validar_contrato", {
            "codigo_servicio": "CLD-002",
            "tipo_cliente": "recurrente",
            "descuento": 10,
            "plazo_pago": 30,
            "duracion_meses": 12,
        })
        print(validacion)

        # Generar contrato completo
        resultado = await client.call_tool("generar_contrato", {
            "nombre_empresa": "Acme Corp S.A.S.",
            "ruc_nit": "900.123.456-7",
            "direccion": "Calle 93 #11-24, Bogota",
            "representante": "Carlos Mendoza",
            "tipo_cliente": "recurrente",
            "sector": "Manufactura",
            "codigo_servicio": "CLD-002",
            "descuento": 10,
            "plazo_pago": 30,
            "duracion_meses": 12,
            "vendedor": "Juan Perez",
            "notas": "Inicio en abril 2026",
        })
        print(resultado)

import asyncio
asyncio.run(main())
```

---

## Estructura del proyecto

```
agente-documentacion-research/
├── .python-version      # Python 3.11.12 (requerido por CrewAI)
├── .env                 # Variables de entorno (no se sube a git)
├── .gitignore
├── requirements.txt     # Dependencias: crewai, fastmcp, reportlab, supabase
├── render.yaml          # Configuracion de despliegue en Render
├── crew_simple.py       # Motor CrewAI: Writer + Reviewer + PDF + Supabase
├── mcp_server.py        # Servidor FastMCP con 3 tools
└── README.md
```

## Tecnologias

- **[CrewAI](https://github.com/crewAIInc/crewAI)** - Framework multiagente
- **[FastMCP](https://github.com/jlowin/fastmcp)** - Servidor MCP en Python
- **[GPT-4o-mini](https://platform.openai.com/)** - LLM para redaccion y revision
- **[ReportLab](https://www.reportlab.com/)** - Generacion de PDF
- **[Supabase Storage](https://supabase.com/)** - Almacenamiento de PDFs
- **[Render](https://render.com/)** - Hosting del servidor MCP
