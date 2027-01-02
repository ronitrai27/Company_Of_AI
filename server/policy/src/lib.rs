//! Policy: the only way from an agent to the outside world. It holds the keys, so an agent never sees one.
//! Contract: shared/policy.schema.json. Tools that change something run only when the founder accepts it,
//! or set that kind of action to Allow.
//!
//! One call goes through these files in order:
//! 1. `routes.rs`: is the caller our own runtime?
//! 2. `tools.rs`:  is the tool on our list (shared/tools.json)?
//! 3. `caller.rs`: which agent is this, and has it read private data?
//! 4. `rules.rs`:  may this agent use it, and is the web address fine?
//! 5. `db.rs`:     is there budget? Write down the decision, the cost and the search before anything runs
//!    `approval.rs`: on Ask me, wait for the founder's yes
//!    `ledger.rs`: a change is written down first too, so a retry never does it twice
//! 6. `web.rs` or `apps.rs`: run it. `attach.rs` first puts files of the Vault on an email
//! 7. `db.rs`:     write down what came back
//!
//! `model.rs` is asked before and after every model call: may this agent go on, and is there money?
//! `talk.rs` is the same question for a voice call.
//!
//! `error.rs` is what the caller sees when something goes wrong.

pub mod approval;
pub mod about;
pub mod apps;
pub mod attach;
pub mod caller;
pub mod db;
pub mod error;
pub mod ledger;
pub mod model;
pub mod routes;
pub mod rules;
pub mod talk;
pub mod tools;
pub mod web;
