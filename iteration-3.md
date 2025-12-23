# Iteration 3 Plan — Multi-Vertical, Pluggable Bot

## Goal
Create a modular, industry-standard architecture for multi-turn assistants with:
- LLM intent/entity extraction
- semantic cache
- vertical-specific graphs (Gastro, Fahrschule, Handwerk/Service)
- transport-agnostic messaging (WhatsApp/Web/Simulator)
- consistent templates + formatting

## Principles
- **Generic core** handles intent classification, caching, routing, and state/memory.
- **Vertical graphs** handle domain logic and tool calls.
- **Web-first ordering for Gastro**: menu + checkout via web shop only.
- **Dynamic but accurate responses**: structured data + optional LLM paraphrase.
- **Templates are DB-backed** and localized per tenant + per customer language.

---

## Architecture Overview

### 1) Core Pipeline (Generic)
1) **LLM Intent + Entity Extraction** (structured output)
2) **Semantic Cache Check** for stable intents (greeting/faq/menu)
3) **Router** → chooses a vertical graph
4) **Vertical Graph** → tool calls + state updates
5) **Transport Layer** → WhatsApp / Web / Simulator
6) **Memory Layer** → Redis state + DB conversation history

### 2) Vertical Graphs (Pluggable)
- **Gastro graph**
  - Order intents → send web menu link
  - Status + FAQ in chat
  - Change/cancel via headless edit link
- **Fahrschule graph**
  - Availability tool
  - Booking creation tool
  - Reschedule/cancel
- **Service graph**
  - Intake / description / photos
  - Quote + schedule
  - Status updates

---

## Template Contract (Shared Schema)

### Template Slots
- header_text (bold title)
- body_text (main content)
- footer_text (optional guidance)

### Standard Variables
- {order_code}, {items}, {total}, {eta}, {address}, {time}

### Formatting Rules
- **Blank line between header/body/footer**
- **Labels for summaries**
  - Artikel: {items}
  - Gesamt: {total}
- Buttons (if present) must be interactive, not literal text.

---

## Template Set (Core)

### Universal
- WELCOME
- FAQ_ANSWER
- REVIEW_REQUEST

### Commerce
- MENU_LINK
- ORDER_CREATED
- ORDER_STATUS
- ORDER_CANCELLED
- ORDER_CHANGE_LINK

### Booking
- BOOKING_CONFIRM
- BOOKING_STATUS
- BOOKING_CANCELLED
- BOOKING_CHANGE_LINK

---

## Gastro-Specific Behavior

### Chat Flow
- Greeting → welcome + menu link
- Order intent → menu link only
- Status → structured status template + optional LLM paraphrase
- Change/Cancel → headless edit link (if status allows)

### Web Flow
- Menu + ordering + checkout happen in the web shop
- Confirmation triggers WhatsApp status template

---

## Status Response Pipeline

1) Retrieve latest order for the phone
2) Fill template with structured data
3) Optional LLM paraphrase (preserve variables + facts)
4) Send via transport

---

## Cache Strategy
- Cache only stable intents: greeting / faq / menu
- Cache key: tenant_id + vertical + locale + menu_signature
- Invalidate on menu updates

---

## Implementation Phases

### Phase 1 — Core Router + Graph Registry
- Add vertical registry and router
- Use tenant.business_type to select graph

### Phase 2 — Template Contract Enforcement
- Normalize formatting
- Ensure labels in summaries
- Enforce interactive buttons for options

### Phase 3 — Gastro Graph Refactor
- Menu/ordering via web only
- Remove cart tool path in WhatsApp
- Keep FAQ/status/change/cancel

### Phase 4 — Status Pipeline + Paraphrase
- Template fill
- Optional paraphrase for natural tone

### Phase 5 — Simulator Parity
- Button rendering for notifications
- Identical behavior to WhatsApp

---

## Open Decisions
- Whether to keep reorder in chat for Gastro
- How to disambiguate multiple active orders
- Default tone per vertical (DU/SIE)

---

## Success Criteria
- Gastro ordering only via web
- Status/change/cancel handled in chat
- Templates are consistent, localized, and cleanly formatted
- Router supports multiple verticals without code duplication

---

## Vertical-Aware UI Shell (Sidebar + Content)

### Goal
Render sidebar navigation and dashboard content dynamically based on the tenant's vertical while keeping a single codebase and consistent UX.

### Key Ideas
- **VerticalConfig** is the single source of truth for navigation, routes, widgets, and tone.
- **Layout shell** renders nav + routes from the active vertical, no hard-coded menus.
- **Feature flags** and **roles** gate visibility of sections and actions.
- **Composable slots** allow vertical-specific widgets without forking pages.
- **I18n + tone** are per-vertical and per-locale, not global.

### Data Model (Server)
Store on tenant settings:
- `vertical_id` (e.g., `gastro`, `fahrschule`, `handwerk`)
- `features` (array or map)
- `theme` (optional overrides: color, logo, font)
- `locale_defaults` (default language + fallback)

### Frontend Registry (Static, versioned)
`frontend/src/config/verticals.ts`
- `VerticalConfig` type:
  - `id`, `label`, `theme`, `nav`, `routes`, `widgets`, `features`
- Each vertical provides:
  - **Nav items**: label + icon + href + feature flag
  - **Routes**: path + component + guard
  - **Widgets**: quick actions, stats, banners
  - **Tone**: copy defaults (e.g., friendly vs formal)

### Runtime Resolution
1) Fetch tenant config (`/api/tenant/settings`)
2) Resolve `activeVertical = registry[tenant.vertical_id]`
3) Merge `tenant.features` and `activeVertical.features`
4) Render shell:
   - Sidebar = `activeVertical.nav` filtered by features/roles
   - Routes = `activeVertical.routes`
   - Dashboard slots = `activeVertical.widgets`

### UI Composition (Slots)
Use slot names that are stable across verticals:
- `DashboardTop`
- `OrdersSidePanel`
- `QuickActions`
- `InsightCards`
Each vertical injects components for these slots.

### Reusable Pages (Schema-Driven)
Use shared pages with vertical-specific schema:
- `OrdersPage` uses column schema from `VerticalConfig`
- `ReportsPage` uses report cards from `VerticalConfig`
- `SettingsPage` shows only relevant sections

### Feature Gating
- Each nav item/route has:
  - `featureFlag` (e.g., `reports.tax`)
  - `roles` (e.g., `owner`, `staff`)
- Shell hides items not enabled.

### Theming + Branding
Allow per-tenant theme overrides:
- `primary_color`, `accent_color`, `font_family`, `logo_url`
- Applied on top of vertical base theme

### Vertical UX Patterns
- **Gastro**: prioritize Orders, Menu, Bot, Shop.
- **Fahrschule**: prioritize Booking, Instructor, Availability.
- **Handwerk**: prioritize Requests, Scheduling, Jobs, Invoices.

### Migration Strategy
1) Add `vertical_id` to tenant settings (default `gastro`).
2) Build VerticalConfig registry (start with gastro).
3) Move sidebar to use registry.
4) Move routes to registry.
5) Add per-vertical widgets and schemas.

### Success Criteria (UI)
- Sidebar and routes update based on tenant vertical.
- Minimal branching in component code.
- Vertical-specific widgets render without duplicating pages.
- Feature flags cleanly hide unavailable sections.
