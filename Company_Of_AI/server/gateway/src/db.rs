//! The only way to reach the database: as one user's tenant.
//!
//! Postgres row-level security hides every other tenant's rows (db/0001_core.sql). It needs to know
//! the tenant, so always start with `as_tenant` instead of using the pool directly.

use sqlx::{PgPool, Postgres, Transaction};

use crate::auth::User;

pub async fn as_tenant(pool: &PgPool, user: &User) -> Result<Transaction<'static, Postgres>, sqlx::Error> {
    let mut tx = pool.begin().await?;
    // `true` = only for this transaction, so the next user of this connection starts clean
    sqlx::query_scalar!("SELECT set_config('app.tenant_id', $1, true)", user.tenant_id.to_string())
        .fetch_one(&mut *tx)
        .await?;
    Ok(tx)
}
