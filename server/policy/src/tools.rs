//! The list of tools, read from shared/tools.json when we compile. A tool that is not on it can't be used.

use std::collections::HashMap;

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    Read,
    Draft,
    Edit,
    Send,
    Post,
    Signup,
    Spend,
    Delete,
}

impl Kind {
    /// As in tools.json and the database.
    pub fn name(self) -> &'static str {
        match self {
            Kind::Read => "read",
            Kind::Draft => "draft",
            Kind::Edit => "edit",
            Kind::Send => "send",
            Kind::Post => "post",
            Kind::Signup => "signup",
            Kind::Spend => "spend",
            Kind::Delete => "delete",
        }
    }
}

/// `"all"` or a list of roles.
#[derive(Debug, Clone, Deserialize)]
#[serde(untagged)]
pub enum Roles {
    Everyone(String),
    Only(Vec<String>),
}

#[derive(Debug, Clone, Deserialize)]
pub struct Tool {
    pub name: String,
    pub kind: Kind,
    pub roles: Roles,
    /// The connected app it needs, such as "gmail". None for our own web tools.
    pub app: Option<String>,
    /// What Composio calls it.
    pub composio: Option<String>,
    /// Roles that have it from the start and use it without asking, such as the GTM agent saving the leads it found.
    #[serde(default)]
    pub free_for: Vec<String>,
}

impl Tool {
    pub fn is_for(&self, role: &str) -> bool {
        match &self.roles {
            Roles::Everyone(word) => word == "all",
            Roles::Only(roles) => roles.iter().any(|r| r.eq_ignore_ascii_case(role)),
        }
    }

    pub fn is_free_for(&self, role: &str) -> bool {
        self.free_for.iter().any(|r| r.eq_ignore_ascii_case(role))
    }

    /// Its app is for specialists only, such as Reddit for the Researcher and the GTM agent. The Manager's apps are shared.
    pub fn is_own_app(&self) -> bool {
        self.app.is_some() && matches!(&self.roles, Roles::Only(roles) if !roles.iter().any(|r| r.eq_ignore_ascii_case("manager")))
    }
}

pub type Tools = HashMap<String, Tool>;

pub fn load() -> Result<Tools, serde_json::Error> {
    #[derive(Deserialize)]
    struct File {
        tools: Vec<Tool>,
    }
    let file: File = serde_json::from_str(include_str!("../../../shared/tools.json"))?;
    Ok(file.tools.into_iter().map(|tool| (tool.name.clone(), tool)).collect())
}
