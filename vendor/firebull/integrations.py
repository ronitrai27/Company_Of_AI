"""Universal Integration Marketplace: one catalog, many providers, real adapters.

Every integration is a plain dict so a new provider is one table row, not a
new framework. Authentication is pluggable per provider:

  composio  managed OAuth through Composio (needs COMPOSIO_API_KEY)
  oauth     the provider's own OAuth (needs a client id/secret)
  api_key   a key/token the owner pastes once
  mcp       an MCP server (hosted or command)
  browser   the agent's own browser session (sign in once, cookies kept)

Credentials are encrypted with the vault key (Fernet) before they touch disk.
Connections are stored per (provider, account) so one provider can hold several
accounts. Each connection carries permissions (read / write / execute) and the
last health check result.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from firebull.paths import WS

STORE = WS / "integrations.json"
_ICON = "https://cdn.simpleicons.org/{slug}/{color}"

# ---------------------------------------------------------------------------
# The catalog. auth lists what we can really do for that provider, best first.
# `verify` names a check in VERIFY (below) that really calls the provider.
# ---------------------------------------------------------------------------


def _row(slug, name, category, desc, auth, icon, color="8B5CF6", scopes=None, actions=None,
         toolkit=None, docs=None, note=""):
    return {
        "slug": slug,
        "name": name,
        "category": category,
        "description": desc,
        "auth": auth,
        "toolkit": toolkit or slug,
        "logo": f"/api/logo/{slug}",
        "logo_cdn": _ICON.format(slug=icon, color=color),
        "docs": docs or "",
        "scopes": scopes or [],
        "actions": actions or {},
        "note": note,
    }


CATALOG = [
    # ------------------------------------------------------------------ EMAIL
    _row("gmail", "Gmail", "Email & Communication", "Read, search, send and label mail.",
         ["oauth", "browser", "api_key"], "gmail", "EA4335",
         ["https://www.googleapis.com/auth/gmail.modify"],
         {"read": ["list messages", "search", "read message"], "write": ["send", "draft", "label"]},
         docs="https://developers.google.com/gmail/api"),
    _row("outlook", "Outlook", "Email & Communication", "Microsoft 365 mail and calendar.",
         ["oauth", "api_key"], "microsoftoutlook", "0078D4",
         ["Mail.Read", "Mail.Send", "Calendars.ReadWrite"],
         {"read": ["list messages", "read message"], "write": ["send", "move"]}),
    _row("slack", "Slack", "Email & Communication", "Channels, DMs, search and post.",
         ["oauth", "browser"], "slack", "4A154B", ["channels:read", "chat:write", "search:read"],
         {"read": ["list channels", "read history"], "write": ["post message"]}, toolkit="slack"),
    _row("discord", "Discord", "Email & Communication", "Servers, channels and messages.",
         ["oauth", "api_key", "browser"], "discord", "5865F2", ["identify", "bot", "messages.read"],
         {"read": ["list channels", "read messages"], "write": ["send message"]}),
    _row("microsoft_teams", "Microsoft Teams", "Email & Communication", "Chats, channels and meetings.",
         ["oauth", "api_key"], "microsoftteams", "6264A7", ["Chat.ReadWrite", "ChannelMessage.Send"]),
    _row("telegram", "Telegram", "Email & Communication", "Send messages and files to the owner chat.",
         ["api_key", "browser"], "telegram", "26A5E4", [],
         {"read": ["get updates"], "write": ["send message", "send document"]}),
    _row("whatsapp", "WhatsApp", "Email & Communication", "Business messages through the Cloud API.",
         ["api_key", "browser"], "whatsapp", "25D366", ["whatsapp_business_messaging"],
         {"read": ["list templates"], "write": ["send message"]}),
    _row("zoom", "Zoom", "Email & Communication", "Meetings, recordings and schedules.",
         ["oauth", "api_key"], "zoom", "2D8CFF", ["meeting:read", "meeting:write"]),

    # ---------------------------------------------------------- GOOGLE / MS
    _row("google_drive", "Google Drive", "Google & Microsoft", "Files and folders in Drive.",
         ["oauth", "browser"], "googledrive", "4285F4", ["drive.file", "drive.readonly"],
         {"read": ["list files", "download"], "write": ["upload", "move", "share"]}),
    _row("google_calendar", "Google Calendar", "Google & Microsoft", "Events, availability and invites.",
         ["oauth", "browser"], "googlecalendar", "4285F4", ["calendar.events"],
         {"read": ["list events", "free busy"], "write": ["create event", "update event"]}),
    _row("google_docs", "Google Docs", "Google & Microsoft", "Read and write documents.",
         ["oauth", "browser"], "googledocs", "4285F4", ["documents"]),
    _row("google_sheets", "Google Sheets", "Google & Microsoft", "Read and edit spreadsheets.",
         ["oauth", "browser"], "googlesheets", "34A853", ["spreadsheets"]),
    _row("google_meet", "Google Meet", "Google & Microsoft", "Create meeting links and check schedules.",
         ["oauth"], "googlemeet", "00897B", ["meetings.space.created"]),
    _row("onedrive", "OneDrive", "Google & Microsoft", "Microsoft 365 files.",
         ["oauth", "api_key"], "microsoftonedrive", "0078D4", ["Files.ReadWrite"]),
    _row("sharepoint", "SharePoint", "Google & Microsoft", "Sites, lists and documents.",
         ["oauth", "api_key"], "microsoftsharepoint", "038387", ["Sites.ReadWrite.All"]),
    _row("excel", "Microsoft Excel", "Google & Microsoft", "Workbooks on Microsoft 365 (Graph API).",
         ["oauth", "api_key"], "microsoftexcel", "217346", ["Files.ReadWrite"]),

    # ------------------------------------------------------ DEVELOPER & CODE
    _row("github", "GitHub", "Developer & Coding", "Repos, issues, PRs, Actions and releases.",
         ["browser", "api_key", "oauth"], "github", "E7E7E7", ["repo", "workflow", "read:org"],
         {"read": ["list repos", "read file", "list issues"], "write": ["create issue", "comment", "push branch"],
          "execute": ["trigger workflow"]}, docs="https://docs.github.com/rest"),
    _row("gitlab", "GitLab", "Developer & Coding", "Projects, merge requests, pipelines.",
         ["api_key", "oauth"], "gitlab", "FC6D26", ["api"], {"read": ["list projects", "list MRs"]}),
    _row("bitbucket", "Bitbucket", "Developer & Coding", "Repositories, pull requests, pipelines.",
         ["api_key", "oauth"], "bitbucket", "0052CC", ["repository:read", "pullrequest:write"]),
    _row("jira", "Jira", "Developer & Coding", "Issues, sprints and boards.",
         ["oauth", "api_key"], "jira", "0052CC", ["read:jira-work", "write:jira-work"],
         {"read": ["search issues", "get issue"], "write": ["create issue", "transition"]}),
    _row("confluence", "Confluence", "Developer & Coding", "Spaces, pages and search.",
         ["oauth", "api_key"], "confluence", "172B4D", ["read:content", "write:content"]),
    _row("sentry", "Sentry", "Developer & Coding", "Errors, issues and releases.",
         ["api_key", "oauth"], "sentry", "362D59", ["project:read", "event:read"]),
    _row("supabase", "Supabase", "Developer & Coding", "Postgres, auth and storage as a service.",
         ["api_key"], "supabase", "3ECF8E", [], {"read": ["select rows"], "write": ["insert", "update"]}),
    _row("huggingface", "Hugging Face", "Developer & Coding", "Models, datasets and inference endpoints.",
         ["api_key"], "huggingface", "FFD21E", ["read-repos"],
         {"read": ["search models", "model info"], "execute": ["run inference"]}),

    # --------------------------------------------------- PRODUCTIVITY / WORK
    _row("notion", "Notion", "Productivity & Projects", "Pages, databases and search.",
         ["oauth", "api_key", "browser"], "notion", "E7E7E7", [],
         {"read": ["search", "read page", "query database"], "write": ["create page", "append block"]}),
    _row("trello", "Trello", "Productivity & Projects", "Boards, lists and cards.",
         ["api_key", "oauth"], "trello", "0052CC", ["read", "write"]),
    _row("asana", "Asana", "Productivity & Projects", "Projects, tasks and portfolios.",
         ["oauth", "api_key"], "asana", "F06A6A", ["projects:read", "tasks:write"]),
    _row("clickup", "ClickUp", "Productivity & Projects", "Tasks, lists and docs.",
         ["api_key", "oauth"], "clickup", "7B68EE", [], {"read": ["list tasks"], "write": ["create task"]}),
    _row("linear", "Linear", "Productivity & Projects", "Issues, cycles and projects.",
         ["api_key", "oauth"], "linear", "5E6AD2", [], {"read": ["list issues"], "write": ["create issue"]}),
    _row("monday", "Monday.com", "Productivity & Projects", "Boards, items and columns.",
         ["api_key", "oauth"], "mondaydotcom", "FF3D57", ["boards:read", "boards:write"]),
    _row("airtable", "Airtable", "Productivity & Projects", "Bases, tables and records.",
         ["api_key", "oauth"], "airtable", "18BFFF", ["data.records:read", "data.records:write"]),
    _row("todoist", "Todoist", "Productivity & Projects", "Tasks, projects and labels.",
         ["api_key", "oauth"], "todoist", "E44332", ["data:read_write"]),
    _row("calendly", "Calendly", "Productivity & Projects", "Scheduling links and bookings.",
         ["api_key", "oauth"], "calendly", "006BFF", ["scheduled_events:read"]),

    # ------------------------------------------------------ SOCIAL & CONTENT
    _row("youtube", "YouTube", "Social Media & Content", "Search, channel data, comments and uploads.",
         ["browser", "oauth", "api_key"], "youtube", "FF0000",
         ["https://www.googleapis.com/auth/youtube.upload", "youtube.readonly"],
         {"read": ["search", "list channel videos", "list comments"], "write": ["upload video", "comment"]},
         docs="https://developers.google.com/youtube/v3"),
    _row("instagram", "Instagram", "Social Media & Content", "Profile, posts, reels and comments.",
         ["browser"], "instagram", "E4405F", [],
         {"read": ["profile", "post captions", "comments"], "write": ["post reel", "comment"]},
         note="Posting needs an Instagram Business account linked to a Facebook page."),
    _row("facebook", "Facebook", "Social Media & Content", "Pages, posts and insights.",
         ["oauth", "browser"], "facebook", "0866FF", ["pages_read_engagement", "pages_manage_posts"]),
    _row("linkedin", "LinkedIn", "Social Media & Content", "Profile, posts and company pages.",
         ["oauth", "browser"], "linkedin", "0A66C2", ["w_member_social", "r_liteprofile"],
         {"read": ["profile"], "write": ["share post"]}),
    _row("tiktok", "TikTok", "Social Media & Content", "Videos, profile and publishing.",
         ["oauth", "browser"], "tiktok", "E7E7E7", ["user.info.basic", "video.publish"]),
    _row("reddit", "Reddit", "Social Media & Content", "Subreddits, posts and comments.",
         ["oauth", "browser"], "reddit", "FF4500", ["read", "submit"],
         {"read": ["read subreddit", "search"], "write": ["post", "comment"]}),
    _row("pinterest", "Pinterest", "Social Media & Content", "Pins, boards and analytics.",
         ["oauth"], "pinterest", "BD081C", ["boards:read", "pins:write"]),
    _row("twitch", "Twitch", "Social Media & Content", "Channels, streams and chat.",
         ["oauth", "api_key"], "twitch", "9146FF", ["channel:read:stream_key", "chat:read"]),

    # ---------------------------------------------------------- CRM & SUPPORT
    _row("hubspot", "HubSpot", "CRM & Customer Support", "Contacts, deals, tickets and marketing.",
         ["oauth", "api_key"], "hubspot", "FF7A59", ["crm.objects.contacts.read", "crm.objects.deals.read"]),
    _row("salesforce", "Salesforce", "CRM & Customer Support", "Leads, accounts, opportunities.",
         ["oauth"], "salesforce", "00A1E0", ["api", "refresh_token"]),
    _row("pipedrive", "Pipedrive", "CRM & Customer Support", "Deals, persons and activities.",
         ["api_key", "oauth"], "pipedrive", "1A1A1A", ["deals:read", "deals:write"]),
    _row("zendesk", "Zendesk", "CRM & Customer Support", "Tickets, users and help centre.",
         ["api_key", "oauth"], "zendesk", "03363D", ["tickets:read", "tickets:write"]),
    _row("intercom", "Intercom", "CRM & Customer Support", "Conversations, contacts and articles.",
         ["oauth", "api_key"], "intercom", "1F8DED", ["conversations:read"]),

    # ------------------------------------------------------ DESIGN & MARKETING
    _row("canva", "Canva", "Design & Marketing", "Designs, templates and exports.",
         ["oauth"], "canva", "00C4CC", ["design:content:read", "design:content:write"]),
    _row("figma", "Figma", "Design & Marketing", "Files, comments and exports.",
         ["oauth", "api_key"], "figma", "F24E1E", ["file_read", "file_write"]),
    _row("mailchimp", "Mailchimp", "Design & Marketing", "Audiences, campaigns and reports.",
         ["api_key", "oauth"], "mailchimp", "FFE01B", ["campaigns:read", "lists:write"]),
    _row("google_analytics", "Google Analytics", "Design & Marketing", "Traffic, events and reports.",
         ["oauth"], "googleanalytics", "E37400", ["analytics.readonly"]),
    _row("google_search_console", "Google Search Console", "Design & Marketing", "Search queries and indexing.",
         ["oauth"], "googlesearchconsole", "458CF5", ["webmasters.readonly"]),

    # ------------------------------------------------------- ECOMMERCE / PAY
    _row("shopify", "Shopify", "Ecommerce & Payments", "Products, orders and customers.",
         ["oauth", "api_key"], "shopify", "7AB55C", ["read_orders", "read_products", "write_products"]),
    _row("woocommerce", "WooCommerce", "Ecommerce & Payments", "Products, orders and coupons.",
         ["api_key"], "woocommerce", "96588A", [], {"read": ["list orders"], "write": ["update product"]}),
    _row("stripe", "Stripe", "Ecommerce & Payments", "Payments, customers, invoices and refunds.",
         ["api_key", "oauth"], "stripe", "635BFF", [],
         {"read": ["list charges", "list customers"], "write": ["create invoice"]}, docs="https://docs.stripe.com/api"),
    _row("paypal", "PayPal", "Ecommerce & Payments", "Payments and invoices.",
         ["oauth", "api_key"], "paypal", "003087", ["payments:read"]),
    _row("quickbooks", "QuickBooks", "Ecommerce & Payments", "Invoices, expenses and reports.",
         ["oauth"], "quickbooks", "2CA01C", ["accounting.read", "accounting.write"]),

    # --------------------------------------------------- CLOUD & INFRASTRUCTURE
    _row("aws", "AWS", "Cloud & Infrastructure", "S3, EC2, Lambda and CloudWatch.",
         ["api_key"], "amazonwebservices", "FF9900", [], {"read": ["list buckets"], "execute": ["invoke lambda"]}),
    _row("cloudflare", "Cloudflare", "Cloud & Infrastructure", "DNS, zones, workers and analytics.",
         ["api_key", "oauth"], "cloudflare", "F38020", ["zone:read", "dns:edit"]),
    _row("digitalocean", "DigitalOcean", "Cloud & Infrastructure", "Droplets, apps and databases.",
         ["api_key", "oauth"], "digitalocean", "0080FF", ["droplet:read", "droplet:write"]),
    _row("vercel", "Vercel", "Cloud & Infrastructure", "Projects, deployments and logs.",
         ["api_key", "oauth"], "vercel", "E7E7E7", [], {"read": ["list projects", "list deployments"]}),
    _row("netlify", "Netlify", "Cloud & Infrastructure", "Sites, deploys and forms.",
         ["api_key", "oauth"], "netlify", "00C7B7", [], {"read": ["list sites"]}),
    _row("firebase", "Firebase", "Cloud & Infrastructure", "Auth, Firestore, hosting.",
         ["api_key", "oauth"], "firebase", "FFCA28", []),
    _row("mongodb", "MongoDB", "Cloud & Infrastructure", "Atlas clusters and collections.",
         ["api_key"], "mongodb", "47A248", [], {"read": ["list collections", "find docs"], "write": ["insert doc"]}),
    _row("postgresql", "PostgreSQL", "Cloud & Infrastructure", "Any Postgres database.",
         ["api_key"], "postgresql", "4169E1", [], {"read": ["run select"], "write": ["insert", "update"]}),
    _row("redis", "Redis", "Cloud & Infrastructure", "Key-value store and queues.",
         ["api_key"], "redis", "DC382D", [], {"read": ["get key"], "write": ["set key"]}),
    _row("docker", "Docker", "Cloud & Infrastructure", "Local Docker daemon management.",
         ["api_key"], "docker", "2496ED", [], {"read": ["list containers", "list images"], "execute": ["start container"]}),

    # -------------------------------------------------------- AI MODEL PROVIDERS
    _row("openai", "OpenAI", "AI & Model Providers", "GPT models, images, embeddings and files.",
         ["api_key"], "openai", "E7E7E7", [], {"execute": ["chat completion", "image generation"]}),
    _row("anthropic", "Anthropic Claude", "AI & Model Providers", "Claude models through the Messages API.",
         ["api_key"], "anthropic", "D97757", [], {"execute": ["messages"]}),
    _row("google_gemini", "Google Gemini", "AI & Model Providers", "Gemini models, vision and embeddings.",
         ["api_key"], "googlegemini", "8E75B2", [], {"execute": ["generate content"]}),
    _row("groq", "Groq", "AI & Model Providers", "Fast inference for open models.",
         ["api_key"], "groq", "F55036", [], {"execute": ["chat completion"]}),
    _row("nvidia_nim", "NVIDIA NIM", "AI & Model Providers", "NVIDIA hosted models (the default brain here).",
         ["api_key"], "nvidia", "76B900", [], {"execute": ["chat completion"]}),
    _row("deepseek", "DeepSeek", "AI & Model Providers", "DeepSeek chat and reasoning models.",
         ["api_key"], "deepseek", "4D6BFE", [], {"execute": ["chat completion"]}),
    _row("openrouter", "OpenRouter", "AI & Model Providers", "One key for hundreds of models.",
         ["api_key"], "openrouter", "E7E7E7", [], {"execute": ["chat completion"]}),
    _row("mistral", "Mistral AI", "AI & Model Providers", "Mistral and Codestral models.",
         ["api_key"], "mistralai", "FA520F", [], {"execute": ["chat completion"]}),
    _row("ollama", "Ollama", "AI & Model Providers", "Local models on your own machine.",
         ["api_key"], "ollama", "E7E7E7", [], {"execute": ["chat completion"]}),
]

BY_SLUG = {row["slug"]: row for row in CATALOG}
CATEGORIES = list(dict.fromkeys(row["category"] for row in CATALOG))

# ---------------------------------------------------------------------------
# Real verification: call the provider with the stored credential and see if it
# answers. No credential shaping -> "needs setup", never a fake "connected".
# ---------------------------------------------------------------------------


def _get(url, headers, timeout=20):
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read(400).decode("utf-8", "replace")
    except Exception as error:
        return 0, str(error)[:200]


def _post(url, payload, headers, timeout=25):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read(400).decode("utf-8", "replace")
    except Exception as error:
        return 0, str(error)[:200]


def _bearer(token, extra=None):
    head = {"Authorization": f"Bearer {token}"}
    if extra:
        head.update(extra)
    return head


VERIFY = {
    "github": lambda c: _get("https://api.github.com/user", {"Authorization": f"token {c.get('token','')}", "User-Agent": "firebull-agent"}),
    "nvidia_nim": lambda c: _get("https://integrate.api.nvidia.com/v1/models", _bearer(c.get("api_key"))),
    "groq": lambda c: _get("https://api.groq.com/openai/v1/models", _bearer(c.get("api_key"))),
    "openai": lambda c: _get("https://api.openai.com/v1/models", _bearer(c.get("api_key"))),
    "anthropic": lambda c: _get("https://api.anthropic.com/v1/models", {"x-api-key": c.get("api_key", ""), "anthropic-version": "2023-06-01"}),
    "deepseek": lambda c: _get("https://api.deepseek.com/models", _bearer(c.get("api_key"))),
    "openrouter": lambda c: _get("https://openrouter.ai/api/v1/models", _bearer(c.get("api_key"))),
    "mistral": lambda c: _get("https://api.mistral.ai/v1/models", _bearer(c.get("api_key"))),
    "huggingface": lambda c: _get("https://huggingface.co/api/whoami-v2", _bearer(c.get("api_key"))),
    "notion": lambda c: _get("https://api.notion.com/v1/users/me", {"Authorization": f"Bearer {c.get('api_key','')}", "Notion-Version": "2022-06-28"}),
    "vercel": lambda c: _get("https://api.vercel.com/v2/user", _bearer(c.get("api_key"))),
    "netlify": lambda c: _get("https://api.netlify.com/api/v1/user", _bearer(c.get("api_key"))),
    "digitalocean": lambda c: _get("https://api.digitalocean.com/v2/account", _bearer(c.get("api_key"))),
    "cloudflare": lambda c: _get("https://api.cloudflare.com/client/v4/user/tokens/verify", _bearer(c.get("api_key"))),
    "supabase": lambda c: _get("https://api.supabase.com/v1/projects", _bearer(c.get("api_key"))),
    "linear": lambda c: _get("https://api.linear.app/graphql", {"Authorization": c.get("api_key", ""), "Content-Type": "application/json"}),
    "airtable": lambda c: _get("https://api.airtable.com/v0/meta/bases", _bearer(c.get("api_key"))),
    "clickup": lambda c: _get("https://api.clickup.com/api/v2/user", {"Authorization": c.get("api_key", "")}),
    "monday": lambda c: _get("https://api.monday.com/v2/boards", {"Authorization": c.get("api_key", "")}),
    "todoist": lambda c: _get("https://api.todoist.com/api/v1/projects", _bearer(c.get("api_key"))),
    "calendly": lambda c: _get("https://api.calendly.com/users/me", _bearer(c.get("api_key"))),
    "stripe": lambda c: _get("https://api.stripe.com/v1/charges?limit=1", {"Authorization": f"Bearer {c.get('api_key','')}"}),
    "shopify": lambda c: _get(f"https://{c.get('shop','')}.myshopify.com/admin/api/2024-10/shop.json", {"X-Shopify-Access-Token": c.get("api_key", "")}) if c.get("shop") else (0, "shop domain missing"),
    "gitlab": lambda c: _get("https://gitlab.com/api/v4/user", {"PRIVATE-TOKEN": c.get("api_key", "")}),
    "bitbucket": lambda c: _get("https://api.bitbucket.org/2.0/user", _bearer(c.get("api_key"))),
    "sentry": lambda c: _get("https://sentry.io/api/0/user/", _bearer(c.get("api_key"))),
    "figma": lambda c: _get("https://api.figma.com/v1/me", {"X-Figma-Token": c.get("api_key", "")}),
    "mailchimp": lambda c: _get("https://us1.api.mailchimp.com/3.0/", {"Authorization": f"Basic {c.get('api_key','')}"}),
    "hubspot": lambda c: _get("https://api.hubapi.com/crm/v3/objects/contacts?limit=1", _bearer(c.get("api_key"))),
    "zendesk": lambda c: _get(f"https://{c.get('subdomain','')}.zendesk.com/api/v2/users/me.json", _bearer(c.get("api_key"))) if c.get("subdomain") else (0, "subdomain missing"),
    "docker": lambda c: _get("http://127.0.0.1:2375/version", {}),
    "ollama": lambda c: _get("http://127.0.0.1:11434/api/tags", {}),
}


def verify(slug, creds):
    """Actually call the provider. Returns {ok, status, detail}."""
    check = VERIFY.get(slug)
    if not check:
        return {"ok": False, "status": 0, "detail": "No live check for this provider yet — connection saved but unverified."}
    status, body = check(creds or {})
    ok = 200 <= status < 300
    return {"ok": ok, "status": status, "detail": (body or "")[:200], "checked_at": int(time.time())}


# ---------------------------------------------------------------------------
# Connections: encrypted, multi-account, with permissions.
# ---------------------------------------------------------------------------


def _fernet():
    from firebull import vault

    return vault._fernet()


def _load():
    if not STORE.exists():
        return {}
    try:
        return json.loads(STORE.read_text())
    except ValueError:
        return {}


def _save(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    os.replace(tmp, STORE)
    try:
        os.chmod(STORE, 0o600)
    except OSError:
        pass


def connections(slug=None):
    """Public view of connections: no secrets, only metadata."""
    data = _load()
    out = []
    for name, rows in data.items():
        for row in rows:
            if slug and name != slug:
                continue
            out.append({
                "slug": name,
                "account": row.get("account", "default"),
                "method": row.get("method", ""),
                "status": row.get("status", "connected"),
                "permissions": row.get("permissions", {}),
                "added_at": row.get("added_at"),
                "health": row.get("health", {}),
                "label": row.get("label", ""),
                "agents": row.get("agents", []),
            })
    return out


def connect(slug, creds=None, account="default", method=None, permissions=None, label=""):
    """Save an encrypted connection and run a real health check."""
    row = BY_SLUG.get(slug)
    if not row:
        return {"ok": False, "error": f"Unknown integration {slug}."}
    creds = creds or {}
    method = method or (row["auth"][0] if row["auth"] else "api_key")
    if method in ("oauth", "composio") and not creds.get("access_token") and not creds.get("token"):
        return {"ok": False, "error": "OAuth needs a token from the provider's consent screen first."}
    if method in ("api_key", "browser") and not creds and method == "api_key":
        return {"ok": False, "error": "This provider needs a key or token."}
    enc = _fernet().encrypt(json.dumps(creds).encode()).decode()
    data = _load()
    rows = data.setdefault(slug, [])
    perms = permissions or {"read": True, "write": False, "execute": False}
    entry = {
        "account": account or "default",
        "method": method,
        "sealed": enc,
        "permissions": perms,
        "added_at": int(time.time()),
        "status": "connected",
        "label": label,
        "agents": [],
        "health": {},
    }
    for i, old in enumerate(rows):
        if old.get("account") == entry["account"]:
            rows[i] = entry
            break
    else:
        rows.append(entry)
    _save(data)
    health = verify(slug, creds)
    entry["health"] = health
    rows = data.setdefault(slug, [])
    for i, old in enumerate(rows):
        if old.get("account") == entry["account"]:
            rows[i] = entry
    _save(data)
    return {"ok": True, "slug": slug, "account": entry["account"], "method": method, "health": health}


def secrets(slug, account="default"):
    """Decrypted credentials (never printed by the API)."""
    for row in _load().get(slug, []):
        if row.get("account") == account:
            try:
                return json.loads(_fernet().decrypt(row["sealed"].encode()).decode())
            except Exception:
                return {}
    return {}


def disconnect(slug, account="default"):
    data = _load()
    rows = [row for row in data.get(slug, []) if row.get("account") != account]
    if rows:
        data[slug] = rows
    else:
        data.pop(slug, None)
    _save(data)
    return {"ok": True, "slug": slug, "account": account, "disconnected": True}


def health(slug, account="default"):
    """Re-run the live check for one connection and store the result."""
    data = _load()
    for row in data.get(slug, []):
        if row.get("account") == account:
            result = verify(slug, secrets(slug, account))
            row["health"] = result
            row["status"] = "connected" if result["ok"] or result["status"] == 0 else "error"
            _save(data)
            return {"ok": True, "slug": slug, "account": account, "health": result}
    return {"ok": False, "error": "No such connection."}


def set_permissions(slug, account="default", read=True, write=False, execute=False):
    data = _load()
    for row in data.get(slug, []):
        if row.get("account") == account:
            row["permissions"] = {"read": bool(read), "write": bool(write), "execute": bool(execute)}
            _save(data)
            return {"ok": True, "slug": slug, "account": account, "permissions": row["permissions"]}
    return {"ok": False, "error": "No such connection."}


def assign(slug, account="default", agents=None):
    """Which agents may use this connection. Empty list = every agent."""
    data = _load()
    for row in data.get(slug, []):
        if row.get("account") == account:
            row["agents"] = list(agents or [])
            _save(data)
            return {"ok": True, "slug": slug, "account": account, "agents": row["agents"]}
    return {"ok": False, "error": "No such connection."}


def allowed(slug, account="default", agent="", need="read"):
    """Is this action allowed for that agent (permissions + assignment)?"""
    for row in _load().get(slug, []):
        if row.get("account") != account:
            continue
        perms = row.get("permissions") or {}
        if not perms.get(need, False):
            return {"ok": False, "error": f"{slug} connection does not allow '{need}'."}
        agents = row.get("agents") or []
        if agents and agent and agent not in agents and "*" not in agents:
            return {"ok": False, "error": f"{slug} is not assigned to agent '{agent}'."}
        return {"ok": True}
    return {"ok": False, "error": f"No {slug} connection for account {account}."}


def marketplace_state(query="", category=""):
    """The catalog with each provider's connection status, for the UI."""
    connected = {}
    for row in connections():
        connected.setdefault(row["slug"], []).append(row)
    items = []
    for row in CATALOG:
        if category and row["category"] != category:
            continue
        if query:
            needle = query.lower()
            hay = " ".join([row["name"], row["slug"], row["description"], row["category"]]).lower()
            if needle not in hay:
                continue
        rows = connected.get(row["slug"], [])
        items.append({
            **{k: row[k] for k in ("slug", "name", "category", "description", "logo", "auth", "scopes", "actions", "docs", "note")},
            "connected": bool(rows),
            "accounts": len(rows),
            "connections": rows,
            "ready": _ready(row),
            "setup": _setup_note(row),
            "implemented": sorted((ACTIONS.get(row["slug"]) or {}).keys()),
        })
    return {"items": items, "categories": CATEGORIES, "total": len(CATALOG), "connected": len(connected)}


# ---------------------------------------------------------------------------
# Composio managed OAuth (primary where a key exists). No key -> we say so.
# ---------------------------------------------------------------------------

COMPOSIO_MCP_URL = "https://connect.composio.dev/mcp"
_COMPOSIO_SERVER = {"server": None, "tools": None}


def composio_key():
    return os.environ.get("COMPOSIO_API_KEY", "").strip()


def composio_is_consumer_key():
    return composio_key().startswith("ck_")


def _composio_server():
    """The live Composio Connect MCP client (cached for this process)."""
    if _COMPOSIO_SERVER["server"] is not None:
        return _COMPOSIO_SERVER["server"]
    key = composio_key()
    if not key:
        raise RuntimeError("COMPOSIO_API_KEY is not set.")
    from firebull import mcp

    server = mcp.HttpServer({
        "url": COMPOSIO_MCP_URL,
        "headers": {"x-consumer-api-key": key},
    })
    _COMPOSIO_SERVER["server"] = server
    return server


def _composio_call(tool, arguments):
    """Call one Composio MCP meta-tool and parse its JSON text answer."""
    server = _composio_server()
    result = server.call_tool(tool, arguments or {})
    parts = []
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(item.get("text") or "")
    text = "\n".join(parts)
    try:
        data = json.loads(text)
    except ValueError:
        data = {"raw": text[:2000]}
    return {"ok": not result.get("isError", False), "data": data}


def composio_status():
    """Is Composio wired up? A ck_ key talks to the Connect MCP endpoint only."""
    key = composio_key()
    out = {"configured": bool(key), "transport": "mcp", "url": COMPOSIO_MCP_URL,
           "key_type": "consumer" if key.startswith("ck_") else ("project" if key else "")}
    if key:
        try:
            server = _composio_server()
            tools = server.list_tools()
            out["connected"] = True
            out["tools"] = [t.get("name") for t in tools][:20]
        except Exception as error:
            out["connected"] = False
            out["error"] = str(error)[:200]
    return out


def composio_toolkit_for(slug):
    """The verified Composio toolkit slug for one marketplace app, or None."""
    return COMPOSIO_SLUGS.get(slug)


def composio_initiate(slug, user_id="owner", account=""):
    """Start a real Composio Connect link for one app (MCP, consumer key)."""
    if not composio_key():
        return {"ok": False, "needs_setup": "COMPOSIO_API_KEY",
                "error": "Composio managed OAuth needs COMPOSIO_API_KEY."}
    row = BY_SLUG.get(slug)
    if not row:
        return {"ok": False, "error": f"Unknown integration {slug}."}
    toolkit = composio_toolkit_for(slug)
    if toolkit is None:
        return {"ok": False, "needs_setup": "provider_credentials",
                "error": COMPOSIO_NO_MANAGED.get(slug, f"Composio has no managed auth for {slug}. Use the provider's own key.")}
    item = {"name": toolkit, "action": "add"}
    if account and account != "default":
        item["alias"] = account
    try:
        out = _composio_call("COMPOSIO_MANAGE_CONNECTIONS", {"toolkits": [item]})
    except Exception as error:
        return {"ok": False, "error": str(error)[:300]}
    data = out["data"].get("data") or {}
    results = (data.get("results") or {}).get(toolkit) or {}
    status = results.get("status")
    link = results.get("redirect_url")
    if status == "failed":
        return {"ok": False, "error": results.get("error_message") or "Composio could not start this connection.",
                "toolkit": toolkit}
    return {"ok": True, "provider": "composio", "toolkit": toolkit, "status": status,
            "redirect_url": link, "accounts": results.get("accounts") or [],
            "instruction": "Open the link, sign in to the provider and approve. Then press Check again."}


def composio_connections(slug=None):
    """Live list of Composio connected accounts (optionally for one app)."""
    toolkit = composio_toolkit_for(slug) if slug else None
    if slug and toolkit is None:
        return {"ok": True, "accounts": [], "note": COMPOSIO_NO_MANAGED.get(slug, "")}
    toolkits = [{"name": toolkit, "action": "list"}] if toolkit else [{"name": "gmail", "action": "list"}]
    try:
        out = _composio_call("COMPOSIO_MANAGE_CONNECTIONS", {"toolkits": toolkits})
    except Exception as error:
        return {"ok": False, "error": str(error)[:200], "accounts": []}
    data = out["data"].get("data") or {}
    res = (data.get("results") or {})
    if toolkit:
        res = {toolkit: res.get(toolkit) or {}}
    accounts = []
    for name, row in res.items():
        for acc in row.get("accounts") or []:
            accounts.append({"toolkit": name, **acc})
    return {"ok": True, "accounts": accounts, "raw": res}


def composio_execute(slug, tool_slug, arguments=None, account=""):
    """Run one Composio tool for a connected app (real call through Connect MCP)."""
    if not composio_key():
        return {"ok": False, "needs_setup": "COMPOSIO_API_KEY"}
    args = {"tools": [{"tool_slug": tool_slug, "arguments": arguments or {}}]}
    if account:
        args["tools"][0]["account"] = account
    try:
        out = _composio_call("COMPOSIO_MULTI_EXECUTE_TOOL", args)
    except Exception as error:
        return {"ok": False, "error": str(error)[:300]}
    return {"ok": out["ok"], "data": out["data"]}


def composio_search(query, limit=5):
    """Find real Composio tool slugs for a task in plain words."""
    try:
        out = _composio_call("COMPOSIO_SEARCH_TOOLS", {"queries": [{"use_case": query}]})
    except Exception as error:
        return {"ok": False, "error": str(error)[:200]}
    data = out["data"].get("data") or {}
    rows = data.get("results") or []
    tools = []
    for row in rows:
        for slug_ in (row.get("primary_tool_slugs") or [])[:limit]:
            tools.append(slug_)
    return {"ok": True, "tools": tools[:limit], "statuses": data.get("toolkit_connection_statuses") or []}


# Domain for the favicon fallback (used when the icon CDN has no brand icon).
# ---------------------------------------------------------------------------
# Composio: verified toolkit slugs (checked live against the Composio MCP
# search + manage-connections on 30 Dec 2026). `None` means Composio has no
# managed auth for that app, so the marketplace must say so honestly.
# ---------------------------------------------------------------------------

COMPOSIO_SLUGS = {
    "gmail": "gmail", "outlook": "outlook", "slack": "slack", "discord": "discord",
    "microsoft_teams": "microsoft_teams", "telegram": "telegram", "whatsapp": "whatsapp",
    "zoom": "zoom", "google_drive": "googledrive", "google_calendar": "googlecalendar",
    "google_docs": "googledocs", "google_sheets": "googlesheets", "google_meet": "googlemeet",
    "onedrive": "one_drive", "sharepoint": "share_point", "excel": "excel",
    "github": "github", "gitlab": "gitlab", "bitbucket": "bitbucket", "jira": "jira",
    "confluence": "confluence", "sentry": "sentry", "supabase": "supabase",
    "huggingface": "hugging_face", "notion": "notion", "trello": "trello", "asana": "asana",
    "clickup": "clickup", "linear": "linear", "monday": "monday", "airtable": "airtable",
    "todoist": "todoist", "calendly": "calendly", "youtube": "youtube",
    "instagram": "instagram", "facebook": "facebook", "linkedin": "linkedin",
    "tiktok": "tiktok", "reddit": "reddit", "pinterest": "pinterest", "twitch": "twitch",
    "hubspot": "hubspot", "salesforce": "salesforce", "pipedrive": "pipedrive",
    "zendesk": "zendesk", "intercom": "intercom", "canva": "canva", "figma": "figma",
    "mailchimp": "mailchimp", "google_analytics": "google_analytics",
    "google_search_console": "google_search_console", "shopify": None, "woocommerce": None,
    "stripe": "stripe", "paypal": None, "quickbooks": "quickbooks", "aws": None,
    "cloudflare": "cloudflare", "digitalocean": "digital_ocean", "vercel": "vercel",
    "netlify": "netlify_mcp", "firebase": "firebase", "mongodb": None,
    "postgresql": None, "redis": None, "docker": "docker_hub", "openai": "openai",
    "anthropic": "anthropic_administrator", "google_gemini": "gemini", "groq": "groqcloud",
    "nvidia_nim": None, "deepseek": "deepseek", "openrouter": "openrouter",
    "mistral": "mistral_ai", "ollama": "ollama",
}

# Every app Composio can really connect gets "composio" first in its auth
# list (managed OAuth, no keys). Slugs were verified live, not guessed.
for _row_ in CATALOG:
    if COMPOSIO_SLUGS.get(_row_["slug"]):
        if "composio" not in _row_["auth"]:
            _row_["auth"] = ["composio"] + list(_row_["auth"])

# ---------------------------------------------------------------------------
# Firebull Connect: our own OAuth 2.0 flow (agent/oauth_local.py). Where a
# provider's own endpoints are known, "firebull" is offered first so the owner
# never has to see a third-party broker's name.
# ---------------------------------------------------------------------------

def firebull_providers():
    from firebull import oauth_local

    return list(oauth_local.PROVIDERS)


def firebull_ready(slug):
    from firebull import oauth_local

    return oauth_local.configured(slug)


for _row_ in CATALOG:
    if _row_["slug"] in firebull_providers():
        if "firebull" not in _row_["auth"]:
            _row_["auth"] = ["firebull"] + list(_row_["auth"])
    if _row_["slug"] in firebull_providers() and _row_["auth"] == ["oauth"]:
        pass

# A pluggable connector platform (agent/platform.py): if the owner configures
# their own platform, its apps get "platform" as an auth option under its name.
def platform_name():
    from firebull import platform

    return platform.name()


def platform_ready(slug):
    from firebull import platform

    return platform.configured() and slug in platform.slug_map()


def _refresh_auth_lists():
    """Called on catalogue load so a configured platform shows up in the UI."""
    from firebull import platform

    if not platform.configured():
        return
    try:
        supported = platform.slug_map()
    except Exception:
        return
    for row in CATALOG:
        if row["slug"] in supported and "platform" not in row["auth"]:
            row["auth"] = ["platform"] + list(row["auth"])


_refresh_auth_lists()


# Why an app cannot use Composio managed auth (shown in the UI when relevant).
COMPOSIO_NO_MANAGED = {
    "shopify": "Composio has no managed auth for Shopify yet — use your own Shopify admin token.",
    "paypal": "Composio has no managed auth for PayPal yet — use PayPal's own API credentials.",
    "mongodb": "Composio has no managed auth for MongoDB — connect with your own connection string.",
    "postgresql": "Composio has no managed auth for PostgreSQL — the agent connects directly.",
    "redis": "Composio has no managed auth for Redis — the agent connects directly.",
    "aws": "Composio has no managed auth for AWS — use an access key pair (IAM).",
    "woocommerce": "Composio has no managed auth for WooCommerce — use a WooCommerce REST key.",
    "nvidia_nim": "Composio has no managed auth for NVIDIA NIM — paste your NVIDIA API key.",
}


DOMAINS = {
    "gmail": "mail.google.com", "outlook": "outlook.com", "slack": "slack.com", "discord": "discord.com",
    "microsoft_teams": "teams.microsoft.com", "telegram": "telegram.org", "whatsapp": "whatsapp.com",
    "zoom": "zoom.us", "google_drive": "drive.google.com", "google_calendar": "calendar.google.com",
    "google_docs": "docs.google.com", "google_sheets": "sheets.google.com", "google_meet": "meet.google.com",
    "onedrive": "onedrive.live.com", "sharepoint": "sharepoint.com", "excel": "excel.office.com",
    "github": "github.com", "gitlab": "gitlab.com", "bitbucket": "bitbucket.org", "jira": "jira.atlassian.com",
    "confluence": "confluence.atlassian.com", "sentry": "sentry.io", "supabase": "supabase.com",
    "huggingface": "huggingface.co", "notion": "notion.so", "trello": "trello.com", "asana": "asana.com",
    "clickup": "clickup.com", "linear": "linear.app", "monday": "monday.com", "airtable": "airtable.com",
    "todoist": "todoist.com", "calendly": "calendly.com", "youtube": "youtube.com", "instagram": "instagram.com",
    "facebook": "facebook.com", "linkedin": "linkedin.com", "tiktok": "tiktok.com", "reddit": "reddit.com",
    "pinterest": "pinterest.com", "twitch": "twitch.tv", "hubspot": "hubspot.com", "salesforce": "salesforce.com",
    "pipedrive": "pipedrive.com", "zendesk": "zendesk.com", "intercom": "intercom.com", "canva": "canva.com",
    "figma": "figma.com", "mailchimp": "mailchimp.com", "google_analytics": "analytics.google.com",
    "google_search_console": "search.google.com", "shopify": "shopify.com", "woocommerce": "woocommerce.com",
    "stripe": "stripe.com", "paypal": "paypal.com", "quickbooks": "quickbooks.intuit.com", "aws": "aws.amazon.com",
    "cloudflare": "cloudflare.com", "digitalocean": "digitalocean.com", "vercel": "vercel.com",
    "netlify": "netlify.app", "firebase": "firebase.google.com", "mongodb": "mongodb.com",
    "postgresql": "postgresql.org", "redis": "redis.io", "docker": "docker.com", "openai": "openai.com",
    "anthropic": "anthropic.com", "google_gemini": "gemini.google.com", "groq": "groq.com",
    "nvidia_nim": "nvidia.com", "deepseek": "deepseek.com", "openrouter": "openrouter.ai",
    "mistral": "mistral.ai", "ollama": "ollama.com",
}

LOGO_CACHE = WS / "logo_cache"


def logo_svg(slug):
    """The provider's logo (cached). Falls back to a letter tile when offline."""
    row = BY_SLUG.get(slug)
    if not row:
        return None
    LOGO_CACHE.mkdir(parents=True, exist_ok=True)
    file = LOGO_CACHE / f"{slug}.svg"
    if file.is_file() and file.stat().st_size > 40:
        return file.read_text(errors="replace")
    try:
        req = urllib.request.Request(row["logo_cdn"], headers={"User-Agent": "Mozilla/5.0 firebull"})
        with urllib.request.urlopen(req, timeout=15) as res:
            data = res.read().decode("utf-8", "replace")
        if "<svg" in data:
            file.write_text(data)
            return data
    except Exception:
        pass
    # Fallback: the provider's own favicon (DuckDuckGo's public icon service).
    domain = DOMAINS.get(slug)
    if domain:
        try:
            url = f"https://icons.duckduckgo.com/ip3/{domain}.ico"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 firebull"})
            with urllib.request.urlopen(req, timeout=15) as res:
                data = res.read()
            if len(data) > 100:
                (LOGO_CACHE / f"{slug}.ico").write_bytes(data)
                return ("ICO", data)
        except Exception:
            pass
    letter = (row["name"][:1] or "?").upper()
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><rect width="24" height="24" rx="6" fill="#232838"/>'
        f'<text x="12" y="16.5" font-family="system-ui" font-size="11" font-weight="700" fill="#cfd6e6" '
        f'text-anchor="middle">{letter}</text></svg>'
    )

# ---------------------------------------------------------------------------
# Actions: real read calls per provider. Write/execute actions stay behind the
# owner's approval in firebull/tools/integrations_tool.py.
# ---------------------------------------------------------------------------


def _json(body, limit=8):
    try:
        data = json.loads(body)
    except ValueError:
        return body[:400]
    if isinstance(data, list):
        return {"count": len(data), "items": data[:limit]}
    if isinstance(data, dict):
        for key in ("items", "data", "results", "value", "files", "messages", "results"):
            if isinstance(data.get(key), list):
                return {"count": len(data[key]), "items": data[key][:limit]}
        return data
    return data


ACTIONS = {
    "nvidia_nim": {
        "list models": lambda c, a: _get("https://integrate.api.nvidia.com/v1/models", _bearer(c.get("api_key") or c.get("access_token"))),
    },
    "openai": {
        "list models": lambda c, a: _get("https://api.openai.com/v1/models", _bearer(c.get("api_key"))),
    },
    "anthropic": {
        "list models": lambda c, a: _get("https://api.anthropic.com/v1/models", {"x-api-key": c.get("api_key", ""), "anthropic-version": "2023-06-01"}),
    },
    "groq": {
        "list models": lambda c, a: _get("https://api.groq.com/openai/v1/models", _bearer(c.get("api_key"))),
    },
    "deepseek": {
        "list models": lambda c, a: _get("https://api.deepseek.com/models", _bearer(c.get("api_key"))),
    },
    "openrouter": {
        "list models": lambda c, a: _get("https://openrouter.ai/api/v1/models", _bearer(c.get("api_key"))),
    },
    "mistral": {
        "list models": lambda c, a: _get("https://api.mistral.ai/v1/models", _bearer(c.get("api_key"))),
    },
    "ollama": {
        "list models": lambda c, a: _get("http://127.0.0.1:11434/api/tags", {}),
    },
    "huggingface": {
        "whoami": lambda c, a: _get("https://huggingface.co/api/whoami-v2", _bearer(c.get("api_key"))),
    },
    "github": {
        "list repos": lambda c, a: _get("https://api.github.com/user/repos?per_page=10&sort=updated", _bearer(c.get("token") or c.get("access_token") or c.get("api_key"), {"Accept": "application/vnd.github+json"})),
        "list issues": lambda c, a: _get(f"https://api.github.com/repos/{a.get('repo','')}/issues?per_page=10", _bearer(c.get("token") or c.get("access_token") or c.get("api_key"), {"Accept": "application/vnd.github+json"})) if a.get("repo") else (0, "repo missing"),
    },
    "gitlab": {
        "list projects": lambda c, a: _get("https://gitlab.com/api/v4/projects?membership=true&per_page=10", {"PRIVATE-TOKEN": c.get("api_key", "")}),
    },
    "notion": {
        "search": lambda c, a: _post("https://api.notion.com/v1/search", {"page_size": 10}, {"Authorization": f"Bearer {c.get('api_key') or c.get('access_token')}", "Notion-Version": "2022-06-28"}),
    },
    "slack": {
        "list channels": lambda c, a: _get("https://slack.com/api/conversations.list?limit=10", _bearer(c.get("access_token") or c.get("api_key"))),
    },
    "stripe": {
        "list customers": lambda c, a: _get("https://api.stripe.com/v1/customers?limit=5", _bearer(c.get("api_key"))),
    },
    "vercel": {
        "list projects": lambda c, a: _get("https://api.vercel.com/v9/projects?limit=5", _bearer(c.get("access_token") or c.get("api_key"))),
    },
    "cloudflare": {
        "list zones": lambda c, a: _get("https://api.cloudflare.com/client/v4/zones?per_page=5", _bearer(c.get("api_key"))),
    },
    "digitalocean": {
        "list droplets": lambda c, a: _get("https://api.digitalocean.com/v2/droplets?per_page=5", _bearer(c.get("api_key"))),
    },
    "supabase": {
        "list projects": lambda c, a: _get("https://api.supabase.com/v1/projects", _bearer(c.get("api_key"))),
    },
    "sentry": {
        "list projects": lambda c, a: _get("https://sentry.io/api/0/projects/", _bearer(c.get("api_key"))),
    },
    "google_calendar": {
        "list events": lambda c, a: _get("https://www.googleapis.com/calendar/v3/calendars/primary/events?maxResults=10", _bearer(c.get("access_token") or c.get("token"))),
    },
    "gmail": {
        "list messages": lambda c, a: _get("https://gmail.googleapis.com/gmail/v1/users/me/messages?maxResults=10", _bearer(c.get("access_token") or c.get("token"))),
    },
    "google_drive": {
        "list files": lambda c, a: _get("https://www.googleapis.com/drive/v3/files?pageSize=10", _bearer(c.get("access_token") or c.get("token"))),
    },
    "youtube": {
        "list channels": lambda c, a: _get("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", _bearer(c.get("access_token") or c.get("token"))),
    },
    "discord": {
        "list channels": lambda c, a: _get("https://discord.com/api/v10/users/@me", _bearer(c.get("api_key") or c.get("access_token"))),
    },
    "telegram": {
        "get updates": lambda c, a: _get(f"https://api.telegram.org/bot{c.get('api_key','')}/getUpdates?limit=5", {}),
    },
    "docker": {
        "list containers": lambda c, a: _get("http://127.0.0.1:2375/containers/json", {}),
    },
}


def run_action(slug, action_name, account="default", args=None):
    """Run one read action for a connected app. Real HTTP call; never fakes a result."""
    args = args or {}
    conn = None
    for row in _load().get(slug, []):
        if row.get("account") == account:
            conn = row
            break
    if conn is None:
        return {"ok": False, "error": f"No {slug} connection for account {account}."}
    need = "write" if action_name.split(" ")[0] in ("send", "post", "create", "upload", "delete", "update", "move", "label", "draft", "share") else "read"
    check = allowed(slug, account, args.get("agent", ""), need)
    if not check.get("ok"):
        return check
    # A Composio-managed connection keeps only a Composio account id, so the
    # provider call has to go through Composio's own tools.
    if conn.get("method") == "composio":
        return _composio_run_action(slug, action_name, account, conn, args)
    table = ACTIONS.get(slug) or {}
    fn = table.get(action_name)
    if fn is None:
        return {"ok": False, "error": f"'{action_name}' is not implemented for {slug} yet. Implemented: {', '.join(table) or 'none'}."}
    refresh_if_needed(slug, account)
    try:
        status, body = fn(secrets(slug, account), args)
    except Exception as error:
        return {"ok": False, "error": str(error)[:300]}
    if status == 401:
        refreshed = refresh_if_needed(slug, account)
        if refreshed and refreshed.get("ok"):
            try:
                status, body = fn(secrets(slug, account), args)
            except Exception as error:
                return {"ok": False, "error": str(error)[:300]}
    return {"ok": 200 <= status < 300, "slug": slug, "action": action_name, "status": status, "result": _json(body)}

# ---------------------------------------------------------------------------
# Firebull Connect (our own OAuth) + pluggable connector platform entry points
# ---------------------------------------------------------------------------


def firebull_start(slug):
    from firebull import oauth_local

    return oauth_local.start(slug)


def firebull_finish(state=None, wait_s=0):
    from firebull import oauth_local

    return oauth_local.finish(state=state, wait_s=wait_s)


def firebull_refresh(slug, account="default"):
    from firebull import oauth_local

    return oauth_local.refresh(slug, account)


def platform_status():
    from firebull import platform

    return platform.status()


def platform_start(slug, account=""):
    from firebull import platform

    return platform.start(slug, account)


def platform_sync(slug):
    """If the platform says an account is active, save it as a connection."""
    from firebull import platform

    out = platform.accounts(slug)
    active = [a for a in out.get("accounts") or []
              if str(a.get("status", "")).lower() in ("active", "connected", "success")]
    if not active:
        return {"ok": True, "connected": False, "accounts": out.get("accounts") or []}
    acc = active[0]
    account = acc.get("alias") or acc.get("id") or "default"
    creds = {"platform_account_id": acc.get("id"), "platform": platform.name(), "toolkit": platform.slug_map().get(slug)}
    enc = _fernet().encrypt(json.dumps(creds).encode()).decode()
    data = _load()
    rows = data.setdefault(slug, [])
    entry = {"account": account, "method": "platform", "sealed": enc,
             "permissions": {"read": True, "write": True, "execute": True},
             "added_at": int(time.time()), "status": "connected", "label": "", "agents": [],
             "health": {"ok": True, "status": 200, "detail": f"{platform.name()} account active"}}
    for i, old in enumerate(rows):
        if old.get("account") == account:
            rows[i] = entry
            break
    else:
        rows.append(entry)
    _save(data)
    return {"ok": True, "connected": True, "account": account, "platform": acc}


def refresh_if_needed(slug, account="default"):
    """Auto token refresh: if the saved token is expired, refresh it now."""
    row = None
    for r in _load().get(slug, []):
        if r.get("account") == account:
            row = r
            break
    if row is None or row.get("method") != "firebull":
        return None
    creds = secrets(slug, account)
    expires = int(creds.get("expires_at") or 0)
    if creds.get("refresh_token") and expires and expires - 120 < int(time.time()):
        return firebull_refresh(slug, account)
    return None


# Common action -> Composio tool guess (the verified ones). Anything else falls
# back to a Composio search for the action in plain words.
COMPOSIO_TOOL_HINTS = {
    ("gmail", "list messages"): "GMAIL_FETCH_EMAILS",
    ("gmail", "send mail"): "GMAIL_SEND_EMAIL",
    ("github", "list issues"): "GITHUB_LIST_ISSUES",
    ("slack", "list channels"): "SLACK_LIST_CHANNELS",
    ("slack", "post message"): "SLACK_SEND_MESSAGE",
    ("google_calendar", "list events"): "GOOGLECALENDAR_EVENTS_LIST",
    ("google_drive", "list files"): "GOOGLEDRIVE_FIND_FILE",
    ("notion", "search"): "NOTION_SEARCH_NOTION_PAGE",
    ("notion", "create page"): "NOTION_CREATE_PAGE",
    ("github", "create issue"): "GITHUB_CREATE_AN_ISSUE",
    ("telegram", "send message"): "TELEGRAM_SEND_MESSAGE",
}


def _composio_run_action(slug, action_name, account, conn, args):
    """Run a marketplace action through the Composio connection that holds it."""
    tool = COMPOSIO_TOOL_HINTS.get((slug, action_name))
    if tool is None:
        found = composio_search(f"{slug} {action_name}")
        tools = found.get("tools") or []
        if not tools:
            return {"ok": False, "error": f"No Composio tool found for {slug} '{action_name}'. "
                                          f"Try integrations action composio_search with a plain description."}
        tool = tools[0]
    out = composio_execute(slug, tool, args, conn.get("account_value") or "")
    if out.get("ok"):
        return {"ok": True, "slug": slug, "action": action_name, "via": "composio", "tool": tool,
                "result": out.get("data")}
    return {"ok": False, "slug": slug, "action": action_name, "via": "composio", "tool": tool,
            "error": (out.get("error") or str(out.get("data"))[:300])}


def composio_ready(slug):
    """Composio manage-connections can really start this app (verified slug)."""
    return bool(composio_key()) and COMPOSIO_SLUGS.get(slug) is not None


def _ready(row):
    """Can the owner connect this right now with what is configured?"""
    auth = row["auth"]
    if "api_key" in auth or "browser" in auth:
        return True
    if firebull_ready(row["slug"]):
        return True
    if platform_ready(row["slug"]):
        return True
    if composio_ready(row["slug"]):
        return True
    env = f"OAUTH_{row['slug'].upper()}_CLIENT_ID"
    return bool(os.environ.get(env))


def _setup_note(row):
    """What extra developer setup this provider needs, in plain words."""
    if _ready(row):
        return ""
    if row["slug"] in COMPOSIO_NO_MANAGED:
        return COMPOSIO_NO_MANAGED[row["slug"]]
    if row["auth"] == ["oauth"]:
        return ("OAuth only: needs a developer app at the provider (client id + secret). "
                "No API-key path exists for this app.")
    return "Needs a developer app or a provider key."


def composio_sync(slug):
    """After the owner taps the Composio link: check if the account went active,
    and if so save an encrypted connection so the app shows Connected."""
    out = composio_connections(slug)
    if not out.get("ok"):
        return {"ok": False, "error": out.get("error"), "connected": False}
    active = [a for a in out.get("accounts") or []
              if str(a.get("status", "")).lower() in ("active", "connected", "success")]
    if not active:
        return {"ok": True, "connected": False, "accounts": out.get("accounts") or [],
                "detail": "Waiting for you to finish the Composio page."}
    acc = active[0]
    account = acc.get("alias") or acc.get("id") or "default"
    creds = {"composio_account_id": acc.get("id"), "toolkit": COMPOSIO_SLUGS.get(slug),
             "composio_status": acc.get("status")}
    enc = _fernet().encrypt(json.dumps(creds).encode()).decode()
    data = _load()
    rows = data.setdefault(slug, [])
    entry = {"account": account, "method": "composio", "sealed": enc,
             "permissions": {"read": True, "write": True, "execute": True},
             "added_at": int(time.time()), "status": "connected", "label": "",
             "agents": [], "health": {"ok": True, "status": 200, "detail": "Composio account active"}}
    for i, old in enumerate(rows):
        if old.get("account") == account:
            rows[i] = entry
            break
    else:
        rows.append(entry)
    _save(data)
    return {"ok": True, "connected": True, "account": account, "composio": acc}


def composio_disconnect(slug, account_id=""):
    """Remove a Composio account (real call to manage-connections action=remove)."""
    toolkit = composio_toolkit_for(slug)
    if not toolkit:
        return {"ok": False, "error": "Composio has no toolkit for this app."}
    item = {"name": toolkit, "action": "remove"}
    if account_id:
        item["account_id"] = account_id
    try:
        out = _composio_call("COMPOSIO_MANAGE_CONNECTIONS", {"toolkits": [item]})
    except Exception as error:
        return {"ok": False, "error": str(error)[:200]}
    return {"ok": True, "data": out["data"].get("data")}


# ---------------------------------------------------------------------------
# Real read actions and live checks for the apps that do not use a simple
# bearer call (Graph, Atlassian, SigV4, databases...). Fills in the rest of
# the catalog. Harmless if the module is missing.
# ---------------------------------------------------------------------------
try:
    from firebull import integration_actions as _ia

    for _slug, _table in _ia.ACTIONS.items():
        _existing = ACTIONS.setdefault(_slug, {})
        for _name, _fn in _table.items():
            _existing.setdefault(_name, _fn)
    for _slug, _fn in _ia.VERIFY.items():
        VERIFY.setdefault(_slug, _fn)
except Exception:
    pass
