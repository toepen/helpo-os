# Iteration 2 - Bot Lab Flows

## Scope
- Soft intent routing: always answer via LLM, but guide toward ordering with intent + entities as hints.
- Cart mutation via tools: add/remove/update + confirmation before adding.
- Menu preview: 10-item list + menu media (image/PDF).
- Bot Simulator: full-page debug view for intent/entities/cart.

## Implemented Flows
- Greeting/Smalltalk: short reply + offer menu/highlights.
- Menu request / order intent: send menu highlights (list) and menu media; no payment until checkout confirmed.
- Add to cart (LLM tool):
  - `add_to_order` validates against DB.
  - If multiple matches, send a disambiguation list.
  - If single match, stage in `pending_cart` and ask for confirmation.
  - Confirm button/text merges into `order_cart`.
- Cart summary + checkout intent:
  - After confirmation, show cart summary + total.
  - Ask to proceed to checkout or continue ordering.
  - Only after checkout is confirmed (and fulfillment chosen) does payment flow start.
- Headless storefront (mini catalog):
  - `/s/:tenantId` mobile-first menu with cart and checkout wizard.
  - Cash checkout uses short token and wa.me deep link.
  - Online checkout creates Stripe session and returns a success URL.

## New Tools
- `add_to_order(item_name, quantity, notes)`
- `remove_from_order(item_name)`
- `update_quantity(item_name, quantity)`

## Disambiguation
- If a query matches multiple menu items, the bot sends an interactive list to select the exact item.
- List selection triggers quantity → customization → confirmation.

## Guardrails
- No fulfillment prompt until checkout confirmed.
- No payment/order finalization until:
  - `checkout_confirmed == true`
  - `order_type` is set
  - WhatsApp business number is tenant-specific (stored in `tenant_settings`).

## Next Recommended Flows
1) Address parsing & confirmation for manual delivery addresses.
2) Order summary confirmation before payment link.
3) Modification flow for customization updates (e.g., “ohne Tomaten”).
4) Upsell/cross-sell after add confirmation.

## Status (Iteration 2)
- Added tenant WhatsApp business number to settings + UI; shop links now use tenant-specific wa.me.
- Added shop success page and order status endpoint.
