# ERD — Agent-Ready Store

Database: Postgres (Neon free tier). The benchmark and sample report are also exported as static JSON for Netlify, so those pages never depend on the database.

## Entities

### Store
| Field | Type | Notes |
|-------|------|-------|
| domain | text | PK; normalised (lower-case, no scheme, no `www.`) |
| display_name | text | From the shop's meta/title when available |
| category | text | Benchmark category; null for live-only stores |
| is_shopify | boolean | Result of Shopify detection |
| is_benchmark | boolean | True for the ~100 curated stores |
| first_seen_at | timestamptz | |

### Audit
| Field | Type | Notes |
|-------|------|-------|
| id | text | PK; short random slug used in share links (`/r/{id}`) |
| store_domain | text | FK → Store.domain |
| created_at | timestamptz | |
| source | text | `live` \| `benchmark` |
| status | text | `running` \| `complete` \| `partial` \| `failed` |
| rules_version | text | e.g. `2026.12.1`; scores are only compared within a version |
| overall_score | smallint | 0–100 |
| dimension_scores | jsonb | `{crawler_access: 80, structured_data: 45, ...}` |
| percentile_overall | smallint | Against the benchmark snapshot |
| percentile_category | smallint | Null if category unknown |
| products_total | integer | As reported or counted |
| products_sampled | integer | ≤ 1,000 catalog; ~10 product pages |
| partial_reason | text | e.g. `products_json_blocked` |
| error | text | Null unless failed |
| duration_ms | integer | |

### Issue
| Field | Type | Notes |
|-------|------|-------|
| id | bigserial | PK |
| audit_id | text | FK → Audit.id |
| dimension | text | One of the 6 dimensions |
| check_id | text | Stable id, e.g. `title.no_type_word` |
| severity | text | `high` \| `medium` \| `low` |
| affected_count | integer | Products affected (or 1 for store-level checks) |
| affected_share | real | affected_count ÷ products checked |
| example_product_ids | bigint[] | Up to 5 |
| fix_text | text | Plain-English fix |
| priority_rank | smallint | Order in the fix list |

### ProductSnapshot
| Field | Type | Notes |
|-------|------|-------|
| audit_id | text | PK part; FK → Audit.id |
| product_id | bigint | PK part; Shopify product id |
| handle | text | For the product URL |
| title | text | |
| product_type | text | |
| vendor | text | |
| tags | text[] | |
| options | jsonb | `[{name, values}]` |
| variant_count | integer | |
| image_count | integer | |
| images_with_alt | integer | |
| desc_chars | integer | Text length after stripping HTML |
| has_jsonld | boolean | Null if the page wasn't sampled |
| product_score | smallint | 0–100; used for the worst-products table |

### AgentRead
| Field | Type | Notes |
|-------|------|-------|
| id | bigserial | PK |
| audit_id | text | FK → Audit.id |
| product_id | bigint | FK → ProductSnapshot (with audit_id) |
| model | text | e.g. `claude-haiku-5-5`, `claude-opus-5-5` |
| run_kind | text | `live` \| `benchmark` \| `pilot` |
| extracted_attributes | jsonb | `{material: {value, confidence, evidence}, ...}` |
| missing_attributes | text[] | Couldn't be determined |
| comprehension_score | smallint | 0–100 |
| input_tokens | integer | From `response.usage` |
| output_tokens | integer | |
| cost_usd | numeric(10,5) | Computed from usage × price table |
| created_at | timestamptz | |

### BenchmarkRun
| Field | Type | Notes |
|-------|------|-------|
| id | serial | PK |
| run_at | timestamptz | |
| rules_version | text | |
| model | text | Model used for agent reads |
| batch_id | text | Anthropic Message Batch id |
| store_count | integer | |
| total_cost_usd | numeric(10,4) | |
| snapshot_path | text | e.g. `benchmark-2026-12-17.json` |

### UsageCounter
| Field | Type | Notes |
|-------|------|-------|
| day | date | PK |
| llm_audits | integer | Live agent-read runs today |
| est_cost_usd | numeric(10,4) | Summed from AgentRead.cost_usd |

### RateLimit
| Field | Type | Notes |
|-------|------|-------|
| ip_hash | text | PK part; salted hash, raw IP never stored |
| window_start | timestamptz | PK part; hourly window |
| audit_count | integer | |

## Relationships
| Entity A | Relationship | Entity B | Notes |
|----------|-------------|----------|-------|
| Store | one-to-many | Audit | A store can be audited many times; latest complete audit ≤ 7 days old is reused as the cache |
| Audit | one-to-many | Issue | |
| Audit | one-to-many | ProductSnapshot | |
| ProductSnapshot | one-to-many | AgentRead | Usually one per model per run |
| BenchmarkRun | one-to-many | Audit | Via `source = 'benchmark'` and run timestamp (logical link) |
| UsageCounter | aggregates | AgentRead | Live reads only; enforces the daily/monthly cap |

## Mermaid Diagram
```mermaid
erDiagram
  STORE {
    text domain PK
    text display_name
    text category
    boolean is_shopify
    boolean is_benchmark
  }
  AUDIT {
    text id PK
    text store_domain FK
    text source
    text status
    text rules_version
    smallint overall_score
    jsonb dimension_scores
  }
  ISSUE {
    bigserial id PK
    text audit_id FK
    text dimension
    text check_id
    text severity
    integer affected_count
    smallint priority_rank
  }
  PRODUCT_SNAPSHOT {
    text audit_id PK
    bigint product_id PK
    text title
    text product_type
    jsonb options
    smallint product_score
  }
  AGENT_READ {
    bigserial id PK
    text audit_id FK
    bigint product_id FK
    text model
    jsonb extracted_attributes
    smallint comprehension_score
    numeric cost_usd
  }
  BENCHMARK_RUN {
    serial id PK
    text rules_version
    text model
    numeric total_cost_usd
  }
  USAGE_COUNTER {
    date day PK
    integer llm_audits
    numeric est_cost_usd
  }
  STORE ||--o{ AUDIT : "audited in"
  AUDIT ||--o{ ISSUE : "finds"
  AUDIT ||--o{ PRODUCT_SNAPSHOT : "samples"
  PRODUCT_SNAPSHOT ||--o{ AGENT_READ : "read by LLM"
  BENCHMARK_RUN ||--o{ AUDIT : "produces"
```

## Design Decisions
- **Postgres on Neon (free)** gives shareable report links, the 7-day cache and a spend cap that survives server restarts, all in one place.
- **Static JSON for the benchmark and sample report** means the hiring-manager path never waits on a sleeping backend or the database.
- **`rules_version` on every audit and benchmark run:** checks will evolve as agentic-commerce standards move, so scores are compared only within a version.
- **The cache is the latest complete audit ≤ 7 days old.** Re-auditing the same store within 7 days returns the stored report and LLM reads, at no cost.
- **Spend cap enforced before every live LLM call:** if today's `llm_audits` ≥ 15 or month-to-date cost ≥ $5, the agent panel is disabled and the rule-based report still renders. A dedicated API key for this app keeps the bill isolated.
- **Privacy:** only public store data is stored; visitor IPs are kept as salted hashes for rate limiting and expire after 24 hours.
- **Share-link ids are random slugs**, not sequential, so reports can't be enumerated.
