//! The gateway is the front door for the browser. Read it in this order:
//!
//! 1. `auth.rs`:   is this token real, and who is it?  (gives a `User`)
//! 2. `db.rs`:     open the database as that user's tenant
//! 3. `routes.rs`: the endpoints
//! 4. `error.rs`:  what the browser sees when something goes wrong

pub mod auth;
pub mod db;
pub mod error;
pub mod routes;
