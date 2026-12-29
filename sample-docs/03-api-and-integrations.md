# API and Integrations Guide

## Base URL and authentication
The NovaDesk REST API base URL is **https://api.novadesk.example/v2**. All requests and responses use JSON. Authentication uses either a **Bearer API key** (`Authorization: Bearer ndsk_live_...`) or **OAuth 2.0 client credentials** for partner apps.

API keys are created under **Settings → Developer → API keys**. A workspace can have at most **10 active API keys**. The full key is shown only once at creation time.

## Rate limits
| Plan | Requests per minute |
|---|---:|
| Starter | 60 |
| Growth | 120 |
| Scale | 600 |
| Enterprise | Custom (default 1,200) |

Every API response includes the headers `X-RateLimit-Limit`, `X-RateLimit-Remaining` and `X-RateLimit-Reset`. When a limit is exceeded, the API returns **HTTP 429 Too Many Requests** with a **`Retry-After`** header giving the number of seconds to wait. Clients should use exponential backoff.

## Webhooks
Webhook events are sent as HTTP POST requests with a JSON body. Supported events are:
- `ticket.created`
- `ticket.updated`
- `ticket.closed`
- `sla.breached`
- `customer.created`

Each webhook request includes an **`X-NovaDesk-Signature`** header containing an **HMAC-SHA256** signature of the raw request body, created with the webhook secret. Consumers must verify this signature before processing the event.

Failed deliveries are retried up to **3 attempts** with exponential backoff after 1 minute, 5 minutes and 30 minutes. After the third failed attempt the event is marked as failed and appears under **Dashboard → Developer → Webhooks**. Webhooks time out after 10 seconds; consumers should acknowledge quickly and process asynchronously.

## Selected endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | `/tickets` | List tickets with filters (`status`, `assignee`, `updated_since`) |
| POST | `/tickets` | Create a ticket |
| GET | `/tickets/{id}` | Fetch one ticket with conversations |
| PATCH | `/tickets/{id}` | Update status, assignee, tags or priority |
| GET | `/customers` | List customers |
| POST | `/webhooks` | Register a webhook endpoint |

Pagination uses `limit` (max 100) and `cursor`. Error responses use standard HTTP status codes with a JSON body containing `error.code` and `error.message`.

## Native integrations
NovaDesk has native two-way integrations with **Slack, Microsoft Teams, Shopify, WooCommerce, Jira, HubSpot and Salesforce**, plus a connector for **Zapier**. Two-way sync is supported for Slack, Jira and Shopify; the others are one-way or action-based. Integrations are installed from **Settings → Integrations**.
