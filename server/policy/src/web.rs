//! Searching the web and reading pages. Each search has a first choice and, where there is one, a backup
//! that is tried when the first is down or finds nothing.
//!
//! | tool           | first choice             | backup              |
//! |----------------|--------------------------|---------------------|
//! | search_web     | Tavily                   | Firecrawl           |
//! | search_news    | Tavily, news only        | Firecrawl           |
//! | search_papers  | arXiv, for a few words   | Tavily on arxiv.org |
//! | search_patents | Tavily on patents.google.com, for a description | SerpApi (Google Patents) |
//! | search_law     | Tavily on official sites |                     |
//! | search_maps    | SerpApi (Google Maps) |                        |
//! | read_page      | Firecrawl                | Tavily. For a patent SerpApi: its claims |
//!
//! Tavily finds by meaning, arXiv and SerpApi by exact words. So a long description of a paper goes to Tavily first, and a
//! patent search with brackets, quotes, a class code or an owner goes to SerpApi first.
//!
//! Calls run at the same time, except where a provider forbids it (see `Limits`).

use std::collections::HashSet;
use std::time::Duration;

use reqwest::{RequestBuilder, StatusCode};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use time::OffsetDateTime;
use tokio::sync::{Mutex, Semaphore};
use tokio::time::{Instant, sleep_until, timeout};

use crate::error::Error;
use crate::rules::{is_blocked, public_page};

// List prices in dollars, checked 2026-12-28. Free plans pay nothing, but budgets count the list price.
const TAVILY_SEARCH: f64 = 0.008; // 1 credit
const TAVILY_READ: f64 = 0.0016; // 1 credit for 5 pages
const FIRECRAWL_CREDIT: f64 = 0.002; // $5 for 2,500
const FIRECRAWL_SEARCH: f64 = 2.0 * FIRECRAWL_CREDIT;
const SERPAPI_SEARCH: f64 = 0.025; // $25 for 1,000

const PDF_PAGES: u32 = 10; // Firecrawl takes 1 credit per page of a PDF
const SNIPPET: usize = 1_500; // characters
const WHOLE_PAGE: usize = 30_000;
const WHOLE_PATENT: usize = 1_000_000; // the claims come after the description, so a cut would lose what matters most

const MOST_EXACT_WORDS: usize = 4; // arXiv wants every word in the paper, so more than this finds nothing
const PATENTS: &str = "patents.google.com";
/// Governments, courts, patent offices, and the places that keep the text of laws.
const OFFICIAL: [&str; 13] = [
    "*.gov", "*.gov.in", "*.nic.in", "*.gov.uk", "*.europa.eu", "*.gc.ca", "*.gov.au", "epo.org", "wipo.int", "law.cornell.edu",
    "indiankanoon.org", "courtlistener.com", "gesetze-im-internet.de",
];

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SearchArgs {
    pub query: String,
    #[serde(default = "five")]
    pub results: usize,
    pub days: Option<u16>,
}

fn five() -> usize {
    5
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ReadArgs {
    pub url: String,
}

/// A web call that has been checked and is ready to run.
#[derive(Debug)]
pub enum Job {
    Search { tool: String, args: SearchArgs },
    Read { url: String },
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Page {
    pub url: String,
    pub title: String,
    pub text: String,
    pub date: Option<String>,
}

#[derive(Debug)]
pub struct Found {
    pub provider: &'static str,
    pub usd: f64,
    pub pages: Vec<Page>,
}

impl Job {
    pub fn new(tool: &str, args: &Value, blocked: &[String]) -> Result<Self, Error> {
        let bad = |e: serde_json::Error| Error::BadRequest(e.to_string());
        if tool == "read_page" {
            let args: ReadArgs = serde_json::from_value(args.clone()).map_err(bad)?;
            if args.url.len() > 2000 {
                return Err(Error::BadRequest("url is too long".into()));
            }
            let url = public_page(&args.url)?.to_string();
            if is_blocked(&url, blocked) {
                return Err(Error::Refused("the founder has blocked this site".into()));
            }
            return Ok(Job::Read { url });
        }
        let mut args: SearchArgs = serde_json::from_value(args.clone()).map_err(bad)?;
        args.query = args.query.split_whitespace().collect::<Vec<_>>().join(" ");
        if !(2..=400).contains(&args.query.chars().count()) {
            return Err(Error::BadRequest("query must have 2 to 400 characters".into()));
        }
        let most = if tool == "search_maps" { 20 } else { 10 }; // Maps gives 20 businesses for the price of one search
        if !(1..=most).contains(&args.results) || args.days.is_some_and(|d| !(1..=3650).contains(&d)) {
            return Err(Error::BadRequest(format!("results must be 1 to {most}, days 1 to 3650")));
        }
        Ok(Job::Search { tool: tool.into(), args })
    }

    /// What we show and store: the words searched, or the address.
    pub fn what(&self) -> &str {
        match self {
            Job::Search { args, .. } => &args.query,
            Job::Read { url } => url,
        }
    }

    /// The most this can cost, backup included. Reserved before the call runs.
    pub fn most_usd(&self) -> f64 {
        match self {
            Job::Read { url } if patent_id(url).is_some() => FIRECRAWL_CREDIT + SERPAPI_SEARCH,
            Job::Read { .. } => f64::from(PDF_PAGES) * FIRECRAWL_CREDIT + TAVILY_READ,
            Job::Search { tool, .. } => match tool.as_str() {
                "search_papers" | "search_law" => TAVILY_SEARCH,
                "search_patents" => SERPAPI_SEARCH + TAVILY_SEARCH,
                "search_maps" => SERPAPI_SEARCH,
                _ => TAVILY_SEARCH + FIRECRAWL_SEARCH,
            },
        }
    }
}

#[derive(Clone, Default)]
pub struct Keys {
    pub tavily: String,
    pub firecrawl: String,
    pub serpapi: String,
}

/// Where the providers are. Tests point these at a fake server.
#[derive(Clone)]
pub struct Urls {
    pub tavily: String,
    pub firecrawl: String,
    pub serpapi: String,
    pub arxiv: String,
}

impl Default for Urls {
    fn default() -> Self {
        Self {
            tavily: "https://api.tavily.com".into(),
            firecrawl: "https://api.firecrawl.dev/v2".into(),
            serpapi: "https://serpapi.com".into(),
            arxiv: "https://export.arxiv.org".into(),
        }
    }
}

/// What the providers allow. This only works while one policy server runs.
struct Limits {
    /// Firecrawl's free plan runs 2 requests at once.
    firecrawl: Semaphore,
    /// arXiv: one request at a time and one every 3 seconds, for everyone together. Holds when the next may start.
    arxiv: Mutex<Instant>,
}

pub struct Web {
    http: reqwest::Client,
    keys: Keys,
    urls: Urls,
    limits: Limits,
    arxiv_gap: Duration,
}

impl Web {
    pub fn new(http: reqwest::Client, keys: Keys, urls: Urls, arxiv_gap: Duration) -> Self {
        let limits = Limits { firecrawl: Semaphore::new(2), arxiv: Mutex::new(Instant::now()) };
        Self { http, keys, urls, limits, arxiv_gap }
    }

    pub async fn run(&self, job: &Job, blocked: &[String]) -> Result<Found, Error> {
        let mut found = match job {
            Job::Read { url } if patent_id(url).is_some() => or_backup(self.firecrawl_read(url), self.serpapi_patent(url)).await?,
            Job::Read { url } => or_backup(self.firecrawl_read(url), self.tavily_read(url)).await?,
            Job::Search { tool, args } => match tool.as_str() {
                "search_web" => or_backup(self.tavily(args, "general", &[], blocked), self.firecrawl_search(args, "web")).await?,
                "search_news" => or_backup(self.tavily(args, "news", &[], blocked), self.firecrawl_search(args, "news")).await?,
                "search_papers" if args.query.split(' ').count() > MOST_EXACT_WORDS => {
                    or_backup(self.tavily(args, "general", &["arxiv.org"], blocked), self.arxiv(args)).await?
                }
                "search_papers" => or_backup(self.arxiv(args), self.tavily(args, "general", &["arxiv.org"], blocked)).await?,
                "search_maps" => self.serpapi_maps(args).await?,
                "search_patents" if is_exact(&args.query) => or_backup(self.serpapi(args), self.tavily(args, "general", &[PATENTS], blocked)).await?,
                "search_patents" => or_backup(self.tavily(args, "general", &[PATENTS], blocked), self.serpapi(args)).await?,
                "search_law" => self.tavily(args, "general", &OFFICIAL, blocked).await?,
                other => return Err(Error::Internal(format!("{other} is on the list but not built"))),
            },
        };
        let longest = match job {
            Job::Read { url } if patent_id(url).is_some() => WHOLE_PATENT,
            Job::Read { .. } => WHOLE_PAGE,
            Job::Search { .. } => SNIPPET,
        };
        found.pages.retain(|page| !is_blocked(&page.url, blocked)); // also catches a page that sent us on to a blocked site
        if matches!(job, Job::Search { tool, .. } if tool == "search_patents") {
            for page in &mut found.pages {
                page.url = in_english(&page.url);
            }
        }
        let mut seen = HashSet::new();
        found.pages.retain(|page| seen.insert(same_paper(&page.url)));
        for page in &mut found.pages {
            page.text = cut(&page.text, longest);
        }
        if matches!(job, Job::Read { .. }) && found.pages.is_empty() {
            let why = Error::Refused("this page leads to a site the founder has blocked".into());
            return Err(Error::paid(found.usd, why));
        }
        Ok(found)
    }

    async fn tavily(&self, args: &SearchArgs, topic: &str, only: &[&str], blocked: &[String]) -> Result<Found, Error> {
        #[derive(Deserialize)]
        struct Reply {
            results: Vec<Hit>,
        }
        #[derive(Deserialize)]
        struct Hit {
            url: String,
            title: Option<String>,
            content: Option<String>,
            published_date: Option<String>,
        }
        let mut body = json!({
            "query": args.query, "topic": topic, "search_depth": "basic", "max_results": args.results, "exclude_domains": blocked,
        });
        if !only.is_empty() {
            body["include_domains"] = json!(only);
        }
        if let Some(days) = args.days {
            body["start_date"] = json!(days_ago(days).to_string());
            body["filter_by_published_date"] = json!(true);
        }
        let request = self.http.post(format!("{}/search", self.urls.tavily)).bearer_auth(&self.keys.tavily).json(&body);
        let reply: Reply = read_json("tavily", &self.keys.tavily, request).await?;
        let pages = reply
            .results
            .into_iter()
            .map(|hit| page(hit.url, hit.title, hit.content, hit.published_date))
            .collect();
        Ok(Found { provider: "tavily", usd: TAVILY_SEARCH, pages })
    }

    async fn firecrawl_search(&self, args: &SearchArgs, source: &str) -> Result<Found, Error> {
        let mut body = json!({ "query": args.query, "limit": args.results, "sources": [source] });
        if let Some(days) = args.days {
            let (from, to) = (days_ago(days), days_ago(0));
            let us = |d: time::Date| format!("{}/{}/{}", u8::from(d.month()), d.day(), d.year());
            body["tbs"] = json!(format!("cdr:1,cd_min:{},cd_max:{}", us(from), us(to)));
        }
        let _slot = self.limits.firecrawl.acquire().await;
        let request = self.http.post(format!("{}/search", self.urls.firecrawl)).bearer_auth(&self.keys.firecrawl).json(&body);
        let reply: Value = read_json("firecrawl", &self.keys.firecrawl, request).await?;
        let text = |hit: &Value, name: &str| hit[name].as_str().map(str::to_owned);
        let pages = reply["data"][source]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|hit| {
                let about = text(hit, "description").or_else(|| text(hit, "snippet")); // web says one, news the other
                Some(page(text(hit, "url")?, text(hit, "title"), about, text(hit, "date")))
            })
            .collect();
        Ok(Found { provider: "firecrawl", usd: FIRECRAWL_SEARCH, pages })
    }

    async fn firecrawl_read(&self, url: &str) -> Result<Found, Error> {
        let body = json!({
            "url": url, "formats": ["markdown"], "onlyMainContent": true, "timeout": 30_000,
            "parsers": [{ "type": "pdf", "maxPages": PDF_PAGES }],
        });
        let _slot = self.limits.firecrawl.acquire().await;
        let request = self.http.post(format!("{}/scrape", self.urls.firecrawl)).bearer_auth(&self.keys.firecrawl).json(&body);
        let reply: Value = read_json("firecrawl", &self.keys.firecrawl, request).await?;
        let about = &reply["data"]["metadata"];
        let usd = about["creditsUsed"].as_f64().unwrap_or(1.0) * FIRECRAWL_CREDIT; // an error page costs a credit too
        let no_use = |why: String| Error::paid(usd, Error::Provider(why));
        if let Some(code) = about["statusCode"].as_u64().filter(|code| *code >= 400) {
            return Err(no_use(format!("the page answered with error {code}")));
        }
        let text = reply["data"]["markdown"].as_str().unwrap_or_default();
        if text.trim().is_empty() {
            return Err(no_use("the page has no text we can read".into()));
        }
        let word = |name: &str| about[name].as_str().map(str::to_owned);
        let landed = word("url").unwrap_or_else(|| url.to_owned()); // after redirects
        let pages = vec![page(landed, word("title"), Some(text.to_owned()), word("publishedTime"))];
        Ok(Found { provider: "firecrawl", usd, pages })
    }

    async fn tavily_read(&self, url: &str) -> Result<Found, Error> {
        let body = json!({ "urls": [url], "extract_depth": "basic", "format": "markdown" });
        let request = self.http.post(format!("{}/extract", self.urls.tavily)).bearer_auth(&self.keys.tavily).json(&body);
        let reply: Value = read_json("tavily", &self.keys.tavily, request).await?;
        let hit = &reply["results"][0]; // a page that did not open is not in here, and costs nothing
        let word = |name: &str| hit[name].as_str().map(str::to_owned);
        let Some(text) = word("raw_content").filter(|text| !text.trim().is_empty()) else {
            return Err(Error::Provider("the page did not open".into()));
        };
        let pages = vec![page(word("url").unwrap_or_else(|| url.to_owned()), word("title"), Some(text), None)];
        Ok(Found { provider: "tavily", usd: TAVILY_READ, pages })
    }

    /// Businesses on Google Maps: name, address, phone and website.
    async fn serpapi_maps(&self, args: &SearchArgs) -> Result<Found, Error> {
        let request = self.http.get(format!("{}/search", self.urls.serpapi)).query(&[
            ("engine", "google_maps"),
            ("type", "search"),
            ("q", &args.query),
            ("api_key", &self.keys.serpapi),
        ]);
        let reply: Value = read_json("serpapi", &self.keys.serpapi, request).await?;
        let pages = reply["local_results"]
            .as_array()
            .into_iter()
            .flatten()
            .chain(reply["place_results"].as_object().map(|_| &reply["place_results"])) // a search that names one business
            .filter_map(business)
            .take(args.results)
            .collect();
        Ok(Found { provider: "serpapi", usd: SERPAPI_SEARCH, pages })
    }

    async fn serpapi(&self, args: &SearchArgs) -> Result<Found, Error> {
        let request = self.http.get(format!("{}/search", self.urls.serpapi)).query(&[
            ("engine", "google_patents"),
            ("q", &args.query),
            ("api_key", &self.keys.serpapi),
        ]);
        let reply: Value = read_json("serpapi", &self.keys.serpapi, request).await?;
        let text = |hit: &Value, name: &str| hit[name].as_str().map(str::to_owned);
        let pages = reply["organic_results"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|hit| {
                let facts = ["publication_number", "assignee", "inventor", "filing_date"]
                    .iter()
                    .filter_map(|name| Some(format!("{}: {}", name.replace('_', " "), hit[*name].as_str()?)))
                    .collect::<Vec<_>>()
                    .join(", ");
                let about = format!("{facts}. {}", text(hit, "snippet").unwrap_or_default());
                Some(page(text(hit, "patent_link")?, text(hit, "title"), Some(about), text(hit, "publication_date")))
            })
            .take(args.results)
            .collect();
        Ok(Found { provider: "serpapi", usd: SERPAPI_SEARCH, pages })
    }

    /// The claims and citations of one patent, written with the headings of its page. Only the description is missing.
    async fn serpapi_patent(&self, url: &str) -> Result<Found, Error> {
        let id = patent_id(url).ok_or_else(|| Error::BadRequest("not a patent".into()))?;
        let request = self.http.get(format!("{}/search", self.urls.serpapi)).query(&[
            ("engine", "google_patents_details"),
            ("patent_id", id),
            ("api_key", &self.keys.serpapi),
        ]);
        let reply: Value = read_json("serpapi", &self.keys.serpapi, request).await?;
        let Some(text) = patent_text(&reply) else {
            return Err(Error::paid(SERPAPI_SEARCH, Error::Provider("the patent has no claims we can read".into())));
        };
        let word = |name: &str| reply[name].as_str().map(str::to_owned);
        let pages = vec![page(url.to_owned(), word("title"), Some(text), word("publication_date"))];
        Ok(Found { provider: "serpapi", usd: SERPAPI_SEARCH, pages })
    }

    async fn arxiv(&self, args: &SearchArgs) -> Result<Found, Error> {
        let words = arxiv_words(&args.query);
        let asking = async {
            let mut next = self.limits.arxiv.lock().await; // held during the request: one at a time
            sleep_until(*next).await;
            let request = self.http.get(format!("{}/api/query", self.urls.arxiv)).query(&[
                ("search_query", words.as_str()),
                ("max_results", &args.results.to_string()),
                ("sortBy", "relevance"),
            ]);
            let reply = send("arxiv", request).await;
            *next = Instant::now() + self.arxiv_gap;
            reply?.text().await.map_err(|e| down("arxiv", &e.without_url().to_string()))
        };
        // arXiv is often slow or refuses. Past 10 seconds the backup answers instead.
        let xml = timeout(Duration::from_secs(10), asking).await.map_err(|_| down("arxiv", "too slow"))??;
        let pages = arxiv_pages(&xml).ok_or_else(|| down("arxiv", "an answer we can't read"))?;
        Ok(Found { provider: "arxiv", usd: 0.0, pages })
    }
}

/// The first answer that has results. If neither has, an empty answer still beats an error.
/// What we paid the first one stays counted, also when it gave us nothing.
async fn or_backup(
    first: impl Future<Output = Result<Found, Error>>,
    backup: impl Future<Output = Result<Found, Error>>,
) -> Result<Found, Error> {
    let first = first.await;
    if matches!(&first, Ok(found) if !found.pages.is_empty()) {
        return first;
    }
    match (first, backup.await) {
        (Ok(empty), Ok(found)) => Ok(Found { usd: empty.usd + found.usd, ..found }), // we paid both
        (Err(why), Ok(found)) => Ok(Found { usd: why.usd() + found.usd, ..found }),
        (first, Err(_)) => first,
    }
}

fn down(provider: &str, why: &str) -> Error {
    tracing::warn!(provider, why, "web call failed");
    Error::Provider(format!("{provider} did not answer: {why}"))
}

async fn send(provider: &str, request: RequestBuilder) -> Result<reqwest::Response, Error> {
    // without_url: SerpApi's address holds our key, and this text reaches logs and models
    let reply = request
        .timeout(Duration::from_secs(45))
        .send()
        .await
        .map_err(|e| down(provider, &e.without_url().to_string()))?;
    match reply.status() {
        status if status.is_success() => Ok(reply),
        StatusCode::UNAUTHORIZED | StatusCode::FORBIDDEN => Err(down(provider, "our key was not accepted")),
        StatusCode::TOO_MANY_REQUESTS | StatusCode::PAYMENT_REQUIRED => Err(down(provider, "its limit is used up")),
        status => Err(down(provider, &format!("error {status}"))),
    }
}

async fn read_json<T: serde::de::DeserializeOwned>(provider: &str, key: &str, request: RequestBuilder) -> Result<T, Error> {
    if key.is_empty() {
        return Err(down(provider, "no key is set"));
    }
    send(provider, request).await?.json().await.map_err(|e| down(provider, &e.without_url().to_string()))
}

fn page(url: String, title: Option<String>, text: Option<String>, date: Option<String>) -> Page {
    Page { url, title: title.unwrap_or_default(), text: text.unwrap_or_default(), date }
}

fn cut(text: &str, longest: usize) -> String {
    match text.char_indices().nth(longest) {
        Some((end, _)) => format!("{} [cut]", &text[..end]),
        None => text.to_owned(),
    }
}

/// (memory) (idle OR offline), "persistent memory", assignee:Acme: words a search by meaning does not understand.
fn is_exact(query: &str) -> bool {
    query.contains(['(', '"']) || query.contains("assignee:")
}

/// One patent has a page per language, and one without. We want the English one, and each patent once.
fn in_english(url: &str) -> String {
    match patent_id(url).and_then(|id| id.split('/').nth(1)) {
        Some(number) => format!("https://{PATENTS}/patent/{number}/en"),
        None => url.to_owned(),
    }
}

/// "patent/US12626167B2/en" in https://patents.google.com/patent/US12626167B2/en
fn patent_id(url: &str) -> Option<&str> {
    let id = url.strip_prefix("https://patents.google.com/")?.split(['?', '#']).next()?;
    id.starts_with("patent/").then_some(id)
}

/// agent/agents/researcher/patents.py takes it apart again, like the page itself.
fn patent_text(reply: &Value) -> Option<String> {
    let list = |value: &Value| value.as_array().cloned().unwrap_or_default();
    let word = |value: &Value, name: &str| value[name].as_str().unwrap_or_default().to_owned();
    let claims: Vec<String> = list(&reply["claims"]).iter().filter_map(|c| c.as_str().map(str::to_owned)).collect();
    if claims.is_empty() {
        return None;
    }
    let owner = list(&reply["assignees"]).first().and_then(Value::as_str).unwrap_or_default().to_owned();
    let codes: Vec<String> = list(&reply["classifications"])
        .iter()
        .map(|c| format!("[G](#)\n\n[{}](#){}", word(c, "code"), word(c, "description")))
        .collect();
    let cited = |name: &str| {
        list(&reply[name]["original"])
            .iter()
            .map(|c| format!("[{}](#)\n\n{} {}", word(c, "publication_number"), word(c, "assignee_original"), word(c, "title")))
            .collect::<Vec<_>>()
            .join("\n\n")
    };
    Some(format!(
        "Current Assignee\n{owner}\n\n### Abstract\n\n{}\n\n### Classifications\n\n{}\n\n### Claims\n\n{}\n\n### Patent Citations\n\n{}\n\n### Cited By\n\n{}",
        word(reply, "abstract"), codes.join("\n\n"), claims.join("\n\n"), cited("patent_citations"), cited("cited_by"),
    ))
}

fn days_ago(days: u16) -> time::Date {
    (OffsetDateTime::now_utc() - time::Duration::days(days.into())).date()
}

/// One arXiv paper has many addresses: /abs/2505.17344, /pdf/2505.17344v1, /pdf/2505.17344v2. Other addresses stay as they are.
fn same_paper(url: &str) -> String {
    let Some((_, paper)) = url.split_once("arxiv.org/") else { return url.to_owned() };
    let id = paper.rsplit('/').next().unwrap_or(paper).trim_end_matches(".pdf");
    match id.rsplit_once('v') {
        Some((id, version)) if version.parse::<u32>().is_ok() => id.to_owned(),
        _ => id.to_owned(),
    }
}

/// arXiv wants `all:agent AND all:memory`. Small words are left out: it looks for them literally and finds nothing.
/// Words with a hyphen stay together: no-show becomes `all:"no show"`.
fn arxiv_words(query: &str) -> String {
    const SMALL: [&str; 20] = [
        "a", "an", "and", "are", "about", "by", "for", "from", "how", "in", "is", "latest", "new", "of", "on", "or", "papers", "the",
        "to", "with",
    ];
    query
        .split(|c: char| !c.is_alphanumeric() && c != '-')
        .map(|word| word.trim_matches('-'))
        .filter(|word| !word.is_empty() && !SMALL.contains(&word.to_lowercase().as_str()))
        .map(|word| if word.contains('-') { format!("all:\"{}\"", word.replace('-', " ")) } else { format!("all:{word}") })
        .collect::<Vec<_>>()
        .join(" AND ")
}

fn arxiv_pages(xml: &str) -> Option<Vec<Page>> {
    let document = roxmltree::Document::parse(xml).ok()?;
    let entries = document.descendants().filter(|node| node.has_tag_name(("http://www.w3.org/2005/Atom", "entry")));
    let read = |entry: roxmltree::Node, name: &str| {
        let text = entry.children().find(|child| child.tag_name().name() == name)?.text()?;
        Some(text.split_whitespace().collect::<Vec<_>>().join(" "))
    };
    Some(
        entries
            .filter_map(|entry| {
                let url = read(entry, "id")?.replacen("http://", "https://", 1);
                Some(page(url, read(entry, "title"), read(entry, "summary"), read(entry, "published")))
            })
            .collect(),
    )
}

/// One business of Google Maps as a page. Its address is its own website, or else its place on the map.
fn business(hit: &Value) -> Option<Page> {
    let title = hit["title"].as_str()?;
    let on_map = || Some(format!("https://www.google.com/maps/place/?q=place_id:{}", hit["place_id"].as_str()?));
    let website = hit["website"].as_str();
    let url = website.map(str::to_owned).or_else(on_map)?;
    let mut facts: Vec<String> = ["type", "address", "phone"].iter().filter_map(|name| Some(format!("{name}: {}", hit[*name].as_str()?))).collect();
    if let Some(rating) = hit["rating"].as_f64() {
        facts.push(format!("rating: {rating} from {} reviews", hit["reviews"].as_u64().unwrap_or(0)));
    }
    facts.push(format!("website: {}", website.unwrap_or("none")));
    Some(Page { url, title: title.to_owned(), text: facts.join("; "), date: None })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cuts_between_letters_not_inside_them() {
        assert_eq!(cut("नमस्ते", 2), "नम [cut]");
        assert_eq!(cut("short", 5), "short");
    }

    #[test]
    fn arxiv_gets_only_the_words_that_matter() {
        assert_eq!(arxiv_words("the latest papers on \"agent memory\""), "all:agent AND all:memory");
        assert_eq!(arxiv_words("patient no-show -"), "all:patient AND all:\"no show\"");
    }

    #[test]
    fn versions_of_one_paper_are_one_result() {
        for url in ["https://arxiv.org/abs/2505.17344", "https://arxiv.org/pdf/2505.17344v2", "https://arxiv.org/pdf/2505.17344v1.pdf"] {
            assert_eq!(same_paper(url), "2505.17344");
        }
        assert_eq!(same_paper("https://a.org/v2"), "https://a.org/v2");
    }

    #[test]
    fn a_patent_is_known_by_its_address() {
        assert_eq!(patent_id("https://patents.google.com/patent/US12626167B2/en"), Some("patent/US12626167B2/en"));
        assert_eq!(patent_id("https://patents.google.com/?q=memory"), None);
        assert_eq!(patent_id("https://example.com/patent/US1/en"), None);
    }

    #[test]
    fn each_patent_once_and_in_english() {
        for url in ["https://patents.google.com/patent/WO2025147358A1", "https://patents.google.com/patent/WO2025147358A1/fr"] {
            assert_eq!(in_english(url), "https://patents.google.com/patent/WO2025147358A1/en");
        }
        assert!(is_exact("(G06N3/08) (memory)") && is_exact("assignee:Acme") && !is_exact("memory of an agent while idle"));
    }

    #[test]
    fn a_patent_without_claims_is_no_use() {
        assert!(patent_text(&json!({"title": "x", "abstract": "y"})).is_none());
        let text = patent_text(&json!({"claims": ["1. A system"], "assignees": ["Acme"]})).unwrap();
        assert!(text.contains("### Claims\n\n1. A system") && text.contains("Current Assignee\nAcme"));
    }

    #[test]
    fn bad_arguments_are_refused_before_we_pay() {
        for args in [json!({}), json!({"query": "x"}), json!({"query": "ok", "results": 11}), json!({"query": "ok", "extra": 1})] {
            assert!(matches!(Job::new("search_web", &args, &[]), Err(Error::BadRequest(_))), "{args}");
        }
    }
}
