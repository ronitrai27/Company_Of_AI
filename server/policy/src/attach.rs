//! Puts files of the Vault on an email. The agent only names them. The bytes come from the web app, which makes the PDF as it
//! does for a download, and go straight to the app: no model writes or reads them.

use std::time::Duration;

use md5::{Digest, Md5};
use reqwest::header::CONTENT_TYPE;
use serde_json::{Value, json};

use crate::apps::Apps;
use crate::error::Error;
use crate::routes::Call;

const MOST: usize = 5;
/// Where the web app is. The first that answers: in Docker, or run beside it with `pnpm dev`.
const WEB: &str = "http://web:3000,http://host.docker.internal:3000";

/// The arguments of the email, with `vault_files` (names) turned into `attachment` (files the app already has).
pub async fn attach(apps: &Apps, token: &str, call: &Call) -> Result<Value, Error> {
    let mut args = call.args.clone();
    let Some(fields) = args.as_object_mut() else { return Ok(args) };
    fields.remove("attachment"); // only we put files on
    let names: Vec<String> = match fields.remove("vault_files") {
        None | Some(Value::Null) => return Ok(args),
        Some(names) => serde_json::from_value(names).map_err(|_| Error::BadRequest("vault_files is a list of file names".into()))?,
    };
    if names.len() > MOST {
        return Err(Error::BadRequest(format!("at most {MOST} files in one email")));
    }
    let mut files = Vec::new();
    for name in names {
        let (mimetype, bytes) = read(apps, token, call, &name).await?;
        let key = upload(apps, &name, &mimetype, bytes).await?;
        files.push(json!({ "name": name, "mimetype": mimetype, "s3key": key }));
    }
    if !files.is_empty() {
        args["attachment"] = Value::Array(files);
    }
    Ok(args)
}

/// One file as the bytes of a download, and its type.
async fn read(apps: &Apps, token: &str, call: &Call, name: &str) -> Result<(String, Vec<u8>), Error> {
    let web = std::env::var("WEB_URL").ok().filter(|url| !url.is_empty()).unwrap_or_else(|| WEB.into());
    for url in web.split(',') {
        let sent = apps
            .http
            .post(format!("{url}/api/internal/attachment"))
            .bearer_auth(token)
            .json(&json!({ "tenant": call.tenant_id, "run": call.run_id, "name": name }))
            .timeout(Duration::from_secs(30))
            .send()
            .await;
        let Ok(reply) = sent else { continue };
        if reply.status().as_u16() == 404 {
            return Err(Error::Provider(format!("there is no file {name} in the Vault")));
        }
        let reply = reply.error_for_status().map_err(|e| Error::Provider(format!("the web app did not give {name}: {}", e.without_url())))?;
        let mimetype = reply.headers().get(CONTENT_TYPE).and_then(|v| v.to_str().ok()).and_then(|v| v.split(';').next());
        let mimetype = mimetype.unwrap_or("application/octet-stream").to_string();
        let bytes = reply.bytes().await.map_err(|e| Error::Provider(format!("could not read {name}: {}", e.without_url())))?;
        return Ok((mimetype, bytes.to_vec()));
    }
    Err(Error::Provider("the web app is not running, so the file could not be made".into()))
}

/// Gives the file to Composio. Returns its key there.
async fn upload(apps: &Apps, name: &str, mimetype: &str, bytes: Vec<u8>) -> Result<String, Error> {
    #[derive(serde::Deserialize)]
    struct Place {
        key: String,
        new_presigned_url: Option<String>,
    }
    let failed = |e: reqwest::Error| Error::Provider(format!("could not attach the file: {}", e.without_url()));
    let place: Place = apps
        .http
        .post(format!("{}/files/upload/request", apps.url))
        .header("x-api-key", &apps.key)
        .json(&json!({ "toolkit_slug": "gmail", "tool_slug": "GMAIL_SEND_EMAIL", "filename": name, "mimetype": mimetype,
                       "md5": format!("{:x}", Md5::digest(&bytes)) }))
        .timeout(Duration::from_secs(20))
        .send()
        .await
        .and_then(|reply| reply.error_for_status())
        .map_err(failed)?
        .json()
        .await
        .map_err(failed)?;
    if let Some(url) = place.new_presigned_url {
        apps.http
            .put(url)
            .header(CONTENT_TYPE, mimetype)
            .body(bytes)
            .timeout(Duration::from_secs(30))
            .send()
            .await
            .and_then(|reply| reply.error_for_status())
            .map_err(failed)?;
    }
    Ok(place.key)
}
