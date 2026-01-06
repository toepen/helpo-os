# Fallback Mode & Support (Gastro Ops)

When a Friday rush hits, support links alone are not enough. Helpo needs an
in-product manual fallback plus an outage-proof path.

## In-Product Manual Fallback (when Helpo is up)

Goal: Keep orders flowing without AI or external providers.

Behavior when enabled:
- AI calls are paused.
- Inbox switches to human handling.
- Customers receive a short, fixed reply with a menu link + phone number.

Suggested customer message (DE):
```
Wir haben gerade sehr viel zu tun.
Bitte bestelle hier: <MENU_LINK>
Oder ruf uns an: <PHONE>
```

## Outage-Proof Fallback (when Helpo is down)

Helpo cannot respond if the whole system is offline. Use an out-of-band path:
- Static fallback page on separate hosting (menu link + phone + opening hours).
- WhatsApp Business App auto-reply (if using the app, not the API).
- Google Business Profile updated with the same fallback link + phone.

## Support Entry (Owner UI)

Always-visible support actions should exist in the sidebar:
- WhatsApp support
- E-mail
- Status page (optional)

Environment variables used in frontend:
- `VITE_SUPPORT_EMAIL`
- `VITE_SUPPORT_WHATSAPP`
- `VITE_SUPPORT_STATUS_URL`

## WhatsApp Auto-Reply (Important)

The WhatsApp Business **Platform** (Cloud API) does not provide a native,
programmatic "away message" toggle in Meta that works during outages.

What you can do:
- Send auto-replies from Helpo **while it is running**.
- If you need true offline auto-replies, use WhatsApp Business **App** on a
  fallback number or an external provider that supports SLA-based failover.

## Operational Checklist (Owner)

- Add fallback menu link + phone number.
- Verify WhatsApp support channel.
- Test manual fallback mode once before Friday.
- Keep the fallback page updated.
