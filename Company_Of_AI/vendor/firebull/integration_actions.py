"""Real read actions for the marketplace apps.

Every entry makes an actual HTTP call to the provider's public API with the
stored credential. Nothing is faked: a missing credential or an endpoint that
needs an extra id returns a plain error telling the agent what is missing.

Kept apart from agent/integrations.py so the catalog stays readable.
"""
import base64
import datetime
import hashlib
import hmac
import json
import subprocess
import urllib.error
import urllib.parse
import urllib.request


def _get(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read(400).decode("utf-8", "replace")
    except Exception as error:
        return 0, str(error)[:200]


def _post(url, payload=None, headers=None, timeout=25, raw=None):
    data = raw if raw is not None else json.dumps(payload or {}).encode()
    head = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=data, method="POST", headers=head)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read(400).decode("utf-8", "replace")
    except Exception as error:
        return 0, str(error)[:200]


def _bearer(token, extra=None):
    head = {"Authorization": f"Bearer {token}"}
    head.update(extra or {})
    return head


def _tok(c):
    """The token a connection stored, whatever key it used."""
    return c.get("access_token") or c.get("token") or c.get("api_key") or ""


def _basic(user, password):
    raw = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": f"Basic {raw}"}


def _graph(path, c, extra=None):
    token = _tok(c)
    if not token:
        return (0, "Microsoft Graph token missing")
    return _get("https://graph.microsoft.com/v1.0" + path, _bearer(token, extra))


def _atlassian(site, path, c):
    if not site:
        return (0, "site missing — pass args.site (your org name, e.g. 'acme' for acme.atlassian.net)")
    token = _tok(c)
    head = _bearer(token) if token else _basic(c.get("email", ""), c.get("api_key", ""))
    return _get(f"https://{site}.atlassian.net{path}", head)


def _sigv4(method, host, service, region, path, query, access_key, secret_key, body=""):
    """Sign one AWS request with Signature Version 4."""
    if not access_key or not secret_key:
        return (0, "AWS access_key / secret_key missing")
    now = datetime.datetime.utcnow()
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date = now.strftime("%Y%m%d")
    canonical_headers = f"host:{host}\nx-amz-date:{amz_date}\n"
    signed_headers = "host;x-amz-date"
    payload_hash = hashlib.sha256(body.encode()).hexdigest()
    canonical = "\n".join([method, path, query, canonical_headers, signed_headers, payload_hash])
    scope = f"{date}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256", amz_date, scope,
        hashlib.sha256(canonical.encode()).hexdigest(),
    ])
    k_date = hmac.new(("AWS4" + secret_key).encode(), date.encode(), hashlib.sha256).digest()
    k_region = hmac.new(k_date, region.encode(), hashlib.sha256).digest()
    k_service = hmac.new(k_region, service.encode(), hashlib.sha256).digest()
    k_signing = hmac.new(k_service, b"aws4_request", hashlib.sha256).digest()
    signature = hmac.new(k_signing, string_to_sign.encode(), hashlib.sha256).hexdigest()
    auth = (f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}")
    url = f"https://{host}{path}" + (f"?{query}" if query else "")
    head = {"X-Amz-Date": amz_date, "Authorization": auth, "Host": host}
    return _get(url, head)


def _pg(c, a):
    """PostgreSQL over psql, connection string from the connection."""
    dsn = c.get("dsn") or c.get("api_key") or c.get("connection_string")
    if not dsn:
        return (0, "PostgreSQL connection string missing")
    sql = a.get("sql") or "select version()"
    try:
        done = subprocess.run(["psql", dsn, "-At", "-c", sql], capture_output=True, text=True, timeout=25)
    except Exception as error:
        return (0, str(error)[:200])
    if done.returncode != 0:
        return (400, (done.stderr or "").strip()[:300])
    return (200, (done.stdout or "").strip()[:500])


def _mongo(c, a):
    uri = c.get("dsn") or c.get("api_key") or c.get("uri")
    if not uri:
        return (0, "MongoDB connection string missing")
    try:
        import pymongo
    except ImportError:
        return (0, "pymongo not installed (pip install pymongo)")
    try:
        client = pymongo.MongoClient(uri, serverSelectionTimeoutMS=6000)
        return (200, json.dumps({"databases": client.list_database_names()}))
    except Exception as error:
        return (0, str(error)[:300])


def _redis(c, a):
    url = c.get("url") or c.get("api_key") or c.get("connection_string")
    if not url:
        return (0, "Redis URL missing")
    try:
        import redis
    except ImportError:
        return (0, "redis not installed (pip install redis)")
    try:
        client = redis.from_url(url, socket_timeout=6)
        return (200, json.dumps({"ping": client.ping(), "keys": client.dbsize()}))
    except Exception as error:
        return (0, str(error)[:300])


def _q(text):
    return urllib.parse.quote(text, safe="")


ACTIONS = {
    # ---------------------------------------------------- Microsoft 365 / Graph
    "outlook": {
        "list messages": lambda c, a: _graph(f"/me/messages?$top={a.get('limit', 10)}", c),
        "list folders": lambda c, a: _graph("/me/mailFolders", c),
    },
    "microsoft_teams": {
        "list teams": lambda c, a: _graph("/me/joinedTeams", c),
        "list chats": lambda c, a: _graph("/me/chats", c),
    },
    "onedrive": {
        "list files": lambda c, a: _graph("/me/drive/root/children", c),
        "quota": lambda c, a: _graph("/me/drive", c),
    },
    "sharepoint": {
        "list sites": lambda c, a: _graph("/sites?search=" + _q(a.get("query", "*")), c),
    },
    "excel": {
        "list files": lambda c, a: _graph("/me/drive/root/children", c),
    },
    # ---------------------------------------------------- Google Workspace
    "google_docs": {
        "list docs": lambda c, a: _get(
            "https://www.googleapis.com/drive/v3/files?pageSize=10&q="
            + _q("mimeType='application/vnd.google-apps.document'"), _bearer(_tok(c))),
        "read doc": lambda c, a: _get(f"https://docs.googleapis.com/v1/documents/{a.get('doc_id', '')}",
                                      _bearer(_tok(c))) if a.get("doc_id") else (0, "doc_id missing"),
    },
    "google_sheets": {
        "list sheets": lambda c, a: _get(
            "https://www.googleapis.com/drive/v3/files?pageSize=10&q="
            + _q("mimeType='application/vnd.google-apps.spreadsheet'"), _bearer(_tok(c))),
        "read range": lambda c, a: _get(
            f"https://sheets.googleapis.com/v4/spreadsheets/{a.get('sheet_id', '')}"
            f"/values/{_q(a.get('range', 'A1:D10'))}", _bearer(_tok(c)))
        if a.get("sheet_id") else (0, "sheet_id missing"),
    },
    "google_meet": {
        "list spaces": lambda c, a: _get("https://meet.googleapis.com/v2/spaces", _bearer(_tok(c))),
    },
    "google_analytics": {
        "list accounts": lambda c, a: _get("https://analyticsadmin.googleapis.com/v1beta/accountSummaries",
                                          _bearer(_tok(c))),
    },
    "google_search_console": {
        "list sites": lambda c, a: _get("https://www.googleapis.com/webmasters/v3/sites", _bearer(_tok(c))),
    },
    "google_gemini": {
        "list models": lambda c, a: _get(
            "https://generativelanguage.googleapis.com/v1beta/models?key=" + _q(_tok(c))),
    },
    # ---------------------------------------------------- project tools
    "jira": {
        "search issues": lambda c, a: _atlassian(
            a.get("site"), "/rest/api/3/search?maxResults=" + str(a.get("limit", 10))
            + "&jql=" + _q(a.get("jql", "order by created DESC")), c),
        "list projects": lambda c, a: _atlassian(a.get("site"), "/rest/api/3/project/search", c),
    },
    "confluence": {
        "list spaces": lambda c, a: _atlassian(a.get("site"), "/wiki/rest/api/space?limit=10", c),
    },
    "bitbucket": {
        "list repos": lambda c, a: _get(
            "https://api.bitbucket.org/2.0/repositories?role=member&pagelen=10",
            _bearer(_tok(c)) if _tok(c) else _basic(c.get("username", ""), c.get("api_key", ""))),
    },
    "trello": {
        "list boards": lambda c, a: _get(
            f"https://api.trello.com/1/members/me/boards?key={c.get('api_key', '')}&token={c.get('token', '')}"),
    },
    "asana": {
        "list workspaces": lambda c, a: _get("https://app.asana.com/api/1.0/workspaces", _bearer(_tok(c))),
    },
    "clickup": {
        "list teams": lambda c, a: _get("https://api.clickup.com/api/v2/team", {"Authorization": _tok(c)}),
        "list tasks": lambda c, a: _get(
            f"https://api.clickup.com/api/v2/list/{a.get('list_id', '')}/task?page=0",
            {"Authorization": _tok(c)}) if a.get("list_id") else (0, "list_id missing"),
    },
    "linear": {
        "list issues": lambda c, a: _post(
            "https://api.linear.app/graphql",
            {"query": "{ issues(first: 10) { nodes { identifier title state { name } } } }"},
            {"Authorization": _tok(c)}),
    },
    "monday": {
        "list boards": lambda c, a: _post(
            "https://api.monday.com/v2", {"query": "{ boards(limit: 10) { id name } }"},
            {"Authorization": _tok(c), "API-Version": "2024-10"}),
    },
    "airtable": {
        "list bases": lambda c, a: _get("https://api.airtable.com/v0/meta/bases", _bearer(_tok(c))),
    },
    "todoist": {
        "list projects": lambda c, a: _get("https://api.todoist.com/api/v1/projects", _bearer(_tok(c))),
    },
    "calendly": {
        "me": lambda c, a: _get("https://api.calendly.com/users/me", _bearer(_tok(c))),
    },
    # ---------------------------------------------------- social
    "instagram": {
        "me": lambda c, a: _get("https://graph.facebook.com/v19.0/me?fields=id,username", _bearer(_tok(c))),
        "list media": lambda c, a: _get(
            "https://graph.facebook.com/v19.0/me/media?fields=id,caption,media_type,permalink",
            _bearer(_tok(c))),
    },
    "facebook": {
        "me": lambda c, a: _get("https://graph.facebook.com/v19.0/me?fields=id,name", _bearer(_tok(c))),
    },
    "linkedin": {
        "me": lambda c, a: _get("https://api.linkedin.com/v2/userinfo", _bearer(_tok(c))),
    },
    "tiktok": {
        "me": lambda c, a: _get("https://open.tiktokapis.com/v2/user/info/?fields=display_name,username,follower_count",
                                _bearer(_tok(c))),
    },
    "reddit": {
        "me": lambda c, a: _get("https://oauth.reddit.com/api/v1/me",
                                _bearer(_tok(c), {"User-Agent": "firebull-agent/1.0"})),
    },
    "pinterest": {
        "me": lambda c, a: _get("https://api.pinterest.com/v5/user_account", _bearer(_tok(c))),
    },
    "twitch": {
        "me": lambda c, a: _get("https://api.twitch.tv/helix/users",
                                _bearer(_tok(c), {"Client-Id": c.get("client_id", "")})),
    },
    # ---------------------------------------------------- CRM / support
    "hubspot": {
        "list contacts": lambda c, a: _get("https://api.hubapi.com/crm/v3/objects/contacts?limit=10", _bearer(_tok(c))),
        "list deals": lambda c, a: _get("https://api.hubapi.com/crm/v3/objects/deals?limit=10", _bearer(_tok(c))),
    },
    "salesforce": {
        "list accounts": lambda c, a: _get(
            f"https://{a.get('instance', '')}.salesforce.com/services/data/v60.0/query"
            "?q=SELECT+Id,Name+FROM+Account+LIMIT+10", _bearer(_tok(c)))
        if a.get("instance") else (0, "instance missing — pass args.instance (your org domain)"),
    },
    "pipedrive": {
        "list deals": lambda c, a: _get(
            f"https://api.pipedrive.com/v1/deals?limit=10&api_token={c.get('api_key', '')}"),
    },
    "zendesk": {
        "list tickets": lambda c, a: _get(
            f"https://{a.get('subdomain', '')}.zendesk.com/api/v2/tickets.json", _bearer(_tok(c)))
        if a.get("subdomain") else (0, "subdomain missing"),
    },
    "intercom": {
        "me": lambda c, a: _get("https://api.intercom.io/me", _bearer(_tok(c), {"Intercom-Version": "2.11"})),
    },
    # ---------------------------------------------------- design / marketing
    "canva": {
        "me": lambda c, a: _get("https://api.canva.com/rest/v1/users/me", _bearer(_tok(c))),
    },
    "figma": {
        "me": lambda c, a: _get("https://api.figma.com/v1/me", {"X-Figma-Token": _tok(c)}),
    },
    "mailchimp": {
        "list lists": lambda c, a: _get(
            f"https://{c.get('dc', 'us1')}.api.mailchimp.com/3.0/lists?count=10",
            _basic("anystring", c.get("api_key", ""))),
    },
    # ---------------------------------------------------- commerce
    "shopify": {
        "shop info": lambda c, a: _get(
            f"https://{c.get('shop', '')}.myshopify.com/admin/api/2024-10/shop.json",
            {"X-Shopify-Access-Token": c.get("api_key", "")}) if c.get("shop") else (0, "shop domain missing"),
        "list products": lambda c, a: _get(
            f"https://{c.get('shop', '')}.myshopify.com/admin/api/2024-10/products.json?limit=10",
            {"X-Shopify-Access-Token": c.get("api_key", "")}) if c.get("shop") else (0, "shop domain missing"),
    },
    "woocommerce": {
        "list products": lambda c, a: _get(
            f"https://{c.get('store', '')}/wp-json/wc/v3/products?per_page=10",
            _basic(c.get("consumer_key", ""), c.get("consumer_secret", "")))
        if c.get("store") else (0, "store domain missing — pass 'store' at connect"),
    },
    "paypal": {
        "balances": lambda c, a: _get("https://api-m.paypal.com/v1/reporting/balances", _bearer(_tok(c))),
    },
    "quickbooks": {
        "company info": lambda c, a: _get(
            f"https://quickbooks.api.intuit.com/v3/company/{c.get('realm_id', '')}/companyinfo/"
            f"{c.get('realm_id', '')}", _bearer(_tok(c), {"Accept": "application/json"}))
        if c.get("realm_id") else (0, "realm_id missing — pass 'realm_id' at connect"),
    },
    # ---------------------------------------------------- cloud
    "aws": {
        "caller identity": lambda c, a: _sigv4(
            "GET", "sts.amazonaws.com", "sts", c.get("region", "us-east-1"), "/",
            "Action=GetCallerIdentity&Version=2011-06-15", c.get("access_key", ""), c.get("secret_key", "")),
        "list buckets": lambda c, a: _sigv4(
            "GET", "s3.amazonaws.com", "s3", c.get("region", "us-east-1"), "/", "",
            c.get("access_key", ""), c.get("secret_key", "")),
    },
    "netlify": {
        "list sites": lambda c, a: _get("https://api.netlify.com/api/v1/sites", _bearer(_tok(c))),
    },
    "firebase": {
        "list projects": lambda c, a: _get("https://firebase.googleapis.com/v1beta1/projects", _bearer(_tok(c))),
    },
    "mongodb": {"list databases": _mongo},
    "postgresql": {"query": _pg},
    "redis": {"ping": _redis},
    "whatsapp": {
        "me": lambda c, a: _get(
            f"https://graph.facebook.com/v19.0/{c.get('phone_number_id', 'me')}", _bearer(_tok(c))),
    },
    "zoom": {
        "me": lambda c, a: _get("https://api.zoom.us/v2/users/me", _bearer(_tok(c))),
    },
}


def _atlassian_verify(c, extra=""):
    if not c.get("site"):
        return (0, "site missing")
    tok = _tok(c)
    return _get(f"https://{c['site']}.atlassian.net{extra}",
                _bearer(tok) if tok else _basic(c.get("email", ""), c.get("api_key", "")))


VERIFY = {
    # Microsoft 365
    "outlook": lambda c: _graph("/me", c),
    "microsoft_teams": lambda c: _graph("/me/joinedTeams", c),
    "onedrive": lambda c: _graph("/me/drive", c),
    "sharepoint": lambda c: _graph("/sites?search=*", c),
    "excel": lambda c: _graph("/me/drive/root", c),
    # Google Workspace
    "google_docs": lambda c: _get("https://www.googleapis.com/drive/v3/files?pageSize=1", _bearer(_tok(c))),
    "google_sheets": lambda c: _get("https://www.googleapis.com/drive/v3/files?pageSize=1", _bearer(_tok(c))),
    "google_meet": lambda c: _get("https://meet.googleapis.com/v2/spaces", _bearer(_tok(c))),
    "google_analytics": lambda c: _get("https://analyticsadmin.googleapis.com/v1beta/accountSummaries",
                                       _bearer(_tok(c))),
    "google_search_console": lambda c: _get("https://www.googleapis.com/webmasters/v3/sites", _bearer(_tok(c))),
    "google_gemini": lambda c: _get("https://generativelanguage.googleapis.com/v1beta/models?key=" + _q(_tok(c))),
    # Atlassian
    "jira": lambda c: _atlassian_verify(c, "/rest/api/3/myself"),
    "confluence": lambda c: _atlassian_verify(c, "/wiki/rest/api/space?limit=1"),
    # projects
    "bitbucket": lambda c: _get("https://api.bitbucket.org/2.0/user", _bearer(_tok(c))) if _tok(c)
    else _basic(c.get("username", ""), c.get("api_key", "")),
    "trello": lambda c: _get(f"https://api.trello.com/1/members/me?key={c.get('api_key', '')}&token={c.get('token', '')}"),
    "asana": lambda c: _get("https://app.asana.com/api/1.0/users/me", _bearer(_tok(c))),
    "clickup": lambda c: _get("https://api.clickup.com/api/v2/user", {"Authorization": _tok(c)}),
    "linear": lambda c: _post("https://api.linear.app/graphql", {"query": "{ viewer { id name } }"},
                              {"Authorization": _tok(c)}),
    "monday": lambda c: _post("https://api.monday.com/v2", {"query": "{ me { id name } }"},
                              {"Authorization": _tok(c), "API-Version": "2024-10"}),
    "airtable": lambda c: _get("https://api.airtable.com/v0/meta/bases", _bearer(_tok(c))),
    "todoist": lambda c: _get("https://api.todoist.com/api/v1/projects", _bearer(_tok(c))),
    "calendly": lambda c: _get("https://api.calendly.com/users/me", _bearer(_tok(c))),
    # social
    "instagram": lambda c: _get("https://graph.facebook.com/v19.0/me?fields=id,username", _bearer(_tok(c))),
    "facebook": lambda c: _get("https://graph.facebook.com/v19.0/me?fields=id,name", _bearer(_tok(c))),
    "linkedin": lambda c: _get("https://api.linkedin.com/v2/userinfo", _bearer(_tok(c))),
    "tiktok": lambda c: _get("https://open.tiktokapis.com/v2/user/info/?fields=display_name", _bearer(_tok(c))),
    "reddit": lambda c: _get("https://oauth.reddit.com/api/v1/me", _bearer(_tok(c), {"User-Agent": "firebull-agent/1.0"})),
    "pinterest": lambda c: _get("https://api.pinterest.com/v5/user_account", _bearer(_tok(c))),
    "twitch": lambda c: _get("https://api.twitch.tv/helix/users",
                             _bearer(_tok(c), {"Client-Id": c.get("client_id", "")})),
    # CRM
    "hubspot": lambda c: _get("https://api.hubapi.com/crm/v3/objects/contacts?limit=1", _bearer(_tok(c))),
    "salesforce": lambda c: _get(f"https://{c.get('instance', '')}.salesforce.com/services/data/v60.0",
                                 _bearer(_tok(c))) if c.get("instance") else (0, "instance missing"),
    "pipedrive": lambda c: _get(f"https://api.pipedrive.com/v1/users/me?api_token={c.get('api_key', '')}"),
    "zendesk": lambda c: _get(f"https://{c.get('subdomain', '')}.zendesk.com/api/v2/users/me.json", _bearer(_tok(c)))
    if c.get("subdomain") else (0, "subdomain missing"),
    "intercom": lambda c: _get("https://api.intercom.io/me", _bearer(_tok(c), {"Intercom-Version": "2.11"})),
    # design
    "canva": lambda c: _get("https://api.canva.com/rest/v1/users/me", _bearer(_tok(c))),
    "figma": lambda c: _get("https://api.figma.com/v1/me", {"X-Figma-Token": _tok(c)}),
    "mailchimp": lambda c: _get(f"https://{c.get('dc', 'us1')}.api.mailchimp.com/3.0/?count=1",
                                 _basic("anystring", c.get("api_key", ""))),
    # commerce
    "shopify": lambda c: _get(f"https://{c.get('shop', '')}.myshopify.com/admin/api/2024-10/shop.json",
                              {"X-Shopify-Access-Token": c.get("api_key", "")}) if c.get("shop") else (0, "shop missing"),
    "woocommerce": lambda c: _get(f"https://{c.get('store', '')}/wp-json/wc/v3/products?per_page=1",
                                  _basic(c.get("consumer_key", ""), c.get("consumer_secret", "")))
    if c.get("store") else (0, "store missing"),
    "paypal": lambda c: _get("https://api-m.paypal.com/v1/reporting/balances", _bearer(_tok(c))),
    "quickbooks": lambda c: _get(f"https://quickbooks.api.intuit.com/v3/company/{c.get('realm_id', '')}/companyinfo/"
                                 f"{c.get('realm_id', '')}", _bearer(_tok(c)))
    if c.get("realm_id") else (0, "realm_id missing"),
    # cloud
    "aws": lambda c: _sigv4("GET", "sts.amazonaws.com", "sts", c.get("region", "us-east-1"), "/",
                            "Action=GetCallerIdentity&Version=2011-06-15",
                            c.get("access_key", ""), c.get("secret_key", "")),
    "netlify": lambda c: _get("https://api.netlify.com/api/v1/user", _bearer(_tok(c))),
    "firebase": lambda c: _get("https://firebase.googleapis.com/v1beta1/projects", _bearer(_tok(c))),
    "mongodb": lambda c: _mongo(c, {}),
    "postgresql": lambda c: _pg(c, {}),
    "redis": lambda c: _redis(c, {}),
    "whatsapp": lambda c: _get(f"https://graph.facebook.com/v19.0/{c.get('phone_number_id', 'me')}", _bearer(_tok(c))),
    "zoom": lambda c: _get("https://api.zoom.us/v2/users/me", _bearer(_tok(c))),
    # the apps that already had checks
    "google_calendar": lambda c: _get("https://www.googleapis.com/calendar/v3/users/me/calendarList", _bearer(_tok(c))),
    "slack": lambda c: _get("https://slack.com/api/auth.test", _bearer(_tok(c))),
    "notion": lambda c: _get("https://api.notion.com/v1/users/me",
                             {"Authorization": f"Bearer {_tok(c)}", "Notion-Version": "2022-06-28"}),
    "telegram": lambda c: _get(f"https://api.telegram.org/bot{c.get('api_key', '')}/getMe"),
    "github": lambda c: _get("https://api.github.com/user",
                             {"Authorization": f"token {c.get('token') or c.get('api_key') or ''}",
                              "User-Agent": "firebull-agent"}),
}


# The four apps whose checks were missing from the merge.
VERIFY.update({
    "gmail": lambda c: _get("https://gmail.googleapis.com/gmail/v1/users/me/profile", _bearer(_tok(c))),
    "discord": lambda c: _get("https://discord.com/api/v10/users/@me", _bearer(_tok(c))),
    "google_drive": lambda c: _get("https://www.googleapis.com/drive/v3/files?pageSize=1", _bearer(_tok(c))),
    "youtube": lambda c: _get("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", _bearer(_tok(c))),
})


# ---------------------------------------------------------------------------
# Write actions. run_action() checks the 'write' permission and the tool asks
# the owner in chat before any of these runs.
# ---------------------------------------------------------------------------


def _gmail_send(c, a):
    to = a.get("to") or ""
    if not to:
        return (0, "to missing")
    subject = a.get("subject") or "(no subject)"
    body = a.get("body") or ""
    from email.message import EmailMessage

    msg = EmailMessage()
    msg["To"] = to
    msg["Subject"] = subject
    if a.get("from"):
        msg["From"] = a["from"]
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    return _post("https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                 {"raw": raw}, _bearer(_tok(c)))


def _github_create_issue(c, a):
    repo = a.get("repo") or ""
    if not repo:
        return (0, "repo missing (owner/name)")
    title = a.get("title") or ""
    if not title:
        return (0, "title missing")
    token = c.get("token") or c.get("access_token") or c.get("api_key") or ""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues",
        data=json.dumps({"title": title, "body": a.get("body") or ""}).encode(),
        method="POST",
        headers={"Authorization": f"token {token}", "Accept": "application/vnd.github+json",
                 "User-Agent": "firebull-agent", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=25) as res:
            return res.status, res.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read(400).decode("utf-8", "replace")
    except Exception as error:
        return (0, str(error)[:200])


def _slack_post(c, a):
    channel = a.get("channel") or ""
    text = a.get("text") or ""
    if not channel or not text:
        return (0, "channel and text are required")
    return _post("https://slack.com/api/chat.postMessage", {"channel": channel, "text": text},
                 _bearer(_tok(c)))


def _telegram_send(c, a):
    chat = a.get("chat_id") or ""
    text = a.get("text") or ""
    if not chat or not text:
        return (0, "chat_id and text are required")
    return _post(f"https://api.telegram.org/bot{c.get('api_key', '')}/sendMessage",
                 {"chat_id": chat, "text": text})


def _discord_send(c, a):
    channel = a.get("channel_id") or ""
    text = a.get("text") or ""
    if not channel or not text:
        return (0, "channel_id and text are required")
    return _post(f"https://discord.com/api/v10/channels/{channel}/messages", {"content": text},
                 _bearer(_tok(c)))


def _calendar_create(c, a):
    start = a.get("start") or ""
    end = a.get("end") or ""
    if not start:
        return (0, "start missing (ISO time, e.g. 2026-12-31T10:00:00+05:30)")
    payload = {"summary": a.get("title") or "Event",
               "description": a.get("description") or "",
               "start": {"dateTime": start, "timeZone": a.get("timezone") or "Asia/Kolkata"},
               "end": {"dateTime": end or start, "timeZone": a.get("timezone") or "Asia/Kolkata"}}
    return _post("https://www.googleapis.com/calendar/v3/calendars/primary/events", payload, _bearer(_tok(c)))


def _notion_create(c, a):
    parent = a.get("page_id") or ""
    if not parent:
        return (0, "page_id missing (the parent page to create inside)")
    payload = {"parent": {"page_id": parent},
               "properties": {"title": [{"text": {"content": a.get("title") or "Untitled"}}]}}
    return _post("https://api.notion.com/v1/pages", payload,
                 {"Authorization": f"Bearer {_tok(c)}", "Notion-Version": "2022-06-28"})


def _drive_upload(c, a):
    name = a.get("name") or "firebull.txt"
    content = a.get("content") or ""
    boundary = "firebullboundary"
    body = (
        f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
        + json.dumps({"name": name})
        + f"\r\n--{boundary}\r\nContent-Type: text/plain\r\n\r\n{content}\r\n--{boundary}--\r\n"
    ).encode()
    url = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart"
    return _post(url, None, {**_bearer(_tok(c)), "Content-Type": f"multipart/related; boundary={boundary}"},
                 raw=body)


def _youtube_upload(c, a):
    return (0, "YouTube upload needs a resumable session and a video file path; use the connector tool "
               "(youtube upload) for uploads — it handles the resumable flow.")


WRITE_ACTIONS = {
    "gmail": {"send mail": _gmail_send},
    "github": {"create issue": _github_create_issue},
    "slack": {"post message": _slack_post},
    "telegram": {"send message": _telegram_send},
    "discord": {"send message": _discord_send},
    "google_calendar": {"create event": _calendar_create},
    "notion": {"create page": _notion_create},
    "google_drive": {"upload text": _drive_upload},
    "youtube": {"upload video": _youtube_upload},
}


for _slug, _table in WRITE_ACTIONS.items():
    ACTIONS.setdefault(_slug, {}).update(_table)
