# automatizacion-content

Pipeline multi-agente en LangGraph para generar contenido desde investigación hasta video, con pausa humana antes de cada decisión cara.

Investigación → escritura → copywriting → imágenes → video. Cinco etapas, cada una orquestada por un agente, todas pausables por un humano antes de gastar tokens caros.

---

## Stack

- **LangGraph** — grafo de agentes con state persistido y fan-out
- **Tavily** — búsqueda neural para research general
- **Jina Reader** — markdown limpio para scraping dirigido (en paralelo via `Send`)
- **Claude Sonnet 4.6** — writing, copywriting, prompts de imagen/video
- **Claude Haiku 4.5** — extracción structured de cada URL scrapeada
- **OpenAI gpt-image-2** — generación de imágenes (sync, fan-out por prompt)
- **Higgsfield Cloud** — generación de video (async + polling, image-to-video con DoP)
- **Postgres** — checkpointer (cada super-step persistido, sesiones reanudables semanas después)
- **FastAPI** — API REST con optimistic concurrency, SSE para progreso, admin auth para gestión de niches

---

## Arquitectura

```mermaid
flowchart TD
    START([START]) --> init[init<br/>valida config]

    init -->|fan-out| research["research<br/>Tavily"]
    init -->|fan-out × N| scrape["scrape_one × N<br/>Jina → Haiku 4.5"]

    research --> collect["collect<br/>join barrier"]
    scrape --> collect

    collect --> rdata{{"review_data ⏸"}}
    rdata -->|approve/edit| writing["writing<br/>Sonnet 4.6"]
    rdata -.->|abort| END_C([END · cancelled])

    writing --> copy["copywriting<br/>Sonnet 4.6"]
    copy --> rcopy{{"review_copy ⏸"}}
    rcopy -->|approve/edit| branch[branch_visuals]
    rcopy -.->|abort| END_C

    branch -->|generate_images| iprompts["image_prompts<br/>Sonnet 4.6"]
    branch -.->|no visuals| END_OK([END])

    iprompts --> aimg{{"approve_image_prompts ⏸"}}
    aimg -->|approve/edit| isubmit["image_submit<br/>OpenAI gpt-image-2"]
    aimg -.->|abort| END_C

    isubmit -->|generate_video| vprompts["video_prompts<br/>Sonnet 4.6"]
    isubmit -.->|no video| END_OK

    vprompts --> avid{{"approve_video_prompts ⏸"}}
    avid -->|approve/edit| vsubmit["video_submit<br/>Higgsfield I2V"]
    avid -.->|abort| END_C

    vsubmit --> END_OK

    classDef data fill:#0f766e,stroke:#134e4a,color:#fff,stroke-width:2px
    classDef text fill:#7c3aed,stroke:#5b21b6,color:#fff,stroke-width:2px
    classDef visual fill:#dc2626,stroke:#991b1b,color:#fff,stroke-width:2px
    classDef hitl fill:#f59e0b,stroke:#b45309,color:#000,stroke-width:2px
    classDef terminal fill:#1f2937,stroke:#111827,color:#fff,stroke-width:2px

    class research,scrape,collect data
    class writing,copy text
    class iprompts,isubmit,vprompts,vsubmit visual
    class rdata,rcopy,aimg,avid hitl
    class START,END_OK,END_C terminal
```

---

## Quickstart

Requiere Python 3.11+, [uv](https://docs.astral.sh/uv/), Docker.

```bash
# 1. Clonar y instalar deps
git clone https://github.com/juanxmartel/automatizacion-content.git
cd automatizacion-content
uv sync --extra dev

# 2. Levantar Postgres local
docker compose up -d postgres

# 3. Configurar credenciales
cp .env.example .env
# editar .env y agregar ANTHROPIC_API_KEY, TAVILY_API_KEY, OPENAI_API_KEY,
# HF_KEY (Higgsfield), ADMIN_TOKEN (para CRUD de niches)

# 4. Correr el server (uvicorn vía wrapper con WindowsSelectorEventLoopPolicy)
uv run python -m automatizacion_content
```

El server queda en `http://127.0.0.1:8765`. `GET /healthz` para chequear que arrancó.

---

## Cuatro decisiones de diseño

Lo que distingue este pipeline de un wrapper de LangChain hecho en una tarde:

### 1. `interrupt()` adentro de los nodos, no `interrupt_before` estático

`interrupt_before=[...]` en el `compile()` es para debug. Es estático, no recibe payload, y el nodo no sabe que está siendo interrumpido. Para producto se usa `interrupt(payload)` adentro de un nodo dedicado de review, que recibe la decisión del humano vía `Command(resume=...)` y la usa para decidir el siguiente paso.

### 2. Split raw vs curated en el state

Los reducers de LangGraph (como `operator.add`) son append-only. Si dejás que el humano "edite" un campo con ese reducer vía `update_state`, terminás **concatenando** la edición a lo que ya había, no reemplazando. Solución: campos `raw_*` (append-only, los nodos los pueblan) y `curated_*` (last-wins, el humano edita libremente). Los nodos downstream consumen los `curated_*`.

### 3. Status derivado, no leído directo del state

`state["status"]` no se flippea solo a `"interrupted"` cuando `interrupt()` dispara. Si la API reporta `running` cuando hay un interrupt activo, mentís al cliente. El fix: derivar el status surfaced desde `snap.tasks[*].interrupts` (para `interrupted`) y `snap.next` (para `complete`).

### 4. SSRF protection desde el día 1

El feature de "niches" deja al admin guardar URLs que el server después scrapea. Sin filtro, un atacante puede pedirle al server que pegue a `http://169.254.169.254/...` (cloud metadata) o `http://10.0.0.5/...` (servicios internos) y exfiltrar la respuesta vía el output del scraping. El módulo `niches/security.py` rechaza: schemas no-https, IP literales, hosts que resuelven a IPs privadas/loopback/link-local/multicast/reserved, URLs largas y `extract` largos.

---

## Tests

```bash
# Unit + HITL + state reducers (no requieren red ni DB)
uv run pytest tests/

# Suite completa incluyendo CRUD de niches contra Postgres real
RUN_INTEGRATION=1 uv run pytest tests/
```

Cobertura actual: **52 tests** verde, incluyendo:

- Reducers raw vs curated (semántica append vs replace)
- HITL: approve/edit/abort en `review_data`, `review_copy`, `approve_image_prompts`
- Nodos aislados con providers mockeados (httpx)
- Status derivation (interrupt activo, complete cuando no hay next nodes, respeta failed/cancelled explícitos)
- SSRF: rechazo de http, file, data, localhost, IP literal IPv4/IPv6, URL larga
- CRUD de niches: create, list (con source_count), get, update parcial, delete, 404 en missing, 409 en dup slug, 400 en URLs inseguras
- Niche resolution: expansión a scrape_targets, merge ad-hoc con override del extract, 400 con `available` list en niche desconocido

---

## API endpoints

| Método | Path | Auth | Descripción |
|---|---|---|---|
| `POST` | `/sessions` | público | Crear sesión, corre sync hasta primer interrupt |
| `GET` | `/sessions/{tid}` | público | Snapshot del estado actual + interrupt si lo hay |
| `POST` | `/sessions/{tid}/resume` | público | Reanuda con `{checkpoint_id, command}` (409 si stale) |
| `POST` | `/sessions/{tid}/cancel` | público | Setea `cancel_requested=True` |
| `GET` | `/sessions/{tid}/events` | público | SSE con diff de checkpoint + jobs hasta terminal |
| `POST` | `/niches` | admin | Crear niche con sources prefijadas |
| `GET` | `/niches` | público | Listar nichos (slug, name, source_count) |
| `GET` | `/niches/{slug}` | admin | Detalle con sources |
| `PUT` | `/niches/{slug}` | admin | Update parcial |
| `DELETE` | `/niches/{slug}` | admin | Borrar niche |

Auth admin: header `X-Admin-Token` contra `ADMIN_TOKEN` env. Sin token configurado, los endpoints admin devuelven 503.

---

## Lo que NO está implementado (a propósito)

Decisiones explícitas para que el scope no se desbordara:

- **Background runs / queue real.** `POST /sessions` y `/resume` son síncronos hasta el siguiente interrupt o terminal. Sirve para v1; para alta concurrencia hay que mover `graph.ainvoke` a un worker async (Arq/Dramatiq) con SSE como source of truth de progreso.
- **Idempotency-Key real en `/resume`.** Hoy un retry post-advance devuelve 409 stale. La solución completa es una tabla `request_idempotency(thread_id, key) → response_json`.
- **`all-scrape-failed → status=failed`** enforcement. Si todas las URLs de scraping fallan y había targets, el grafo igual avanza con `curated_scraped=[]`. Para enforce hay que contar targets esperados vs poblados en `collect_node`.
- **RSS / sitemap niche sources.** Hoy las URLs de un niche son fijas. Soporte de feeds con discovery dinámico de últimos N posts viene después.
- **User auth real.** El `ADMIN_TOKEN` es un single static token. Para multi-usuario hace falta accounts + ownership por niche.
- **Niche versioning** para auditar cambios en `sources` over time.

---

## Layout

```
src/automatizacion_content/
  __main__.py                # entrypoint (Windows-compatible event loop)
  config.py                  # pydantic-settings
  state.py                   # TypedDicts con raw/curated split
  graph.py                   # build_graph con fan-out Send + branches
  checkpointer.py            # AsyncPostgresSaver con asynccontextmanager
  reliability.py             # timeouts, retries, semáforos, idempotency hash
  nodes/                     # init, research, scraping, collect, review,
                             # writing, copywriting, branch_visuals,
                             # image_prompts, image_submit,
                             # video_prompts, video_submit
  jobs/poller.py             # polls Higgsfield video jobs
  tools/                     # tavily, jina, openai_images, higgsfield
  api/                       # routes, sse, schemas, niches_routes, admin_auth
  niches/                    # schemas, repository, migrations, security (SSRF)
tests/                       # unit + integration (gated por RUN_INTEGRATION)
```

---

## Licencia

MIT
