# infra

- `docker-compose.yml`: local stack (Postgres+pgvector, Valkey; Temporal is Temporal Cloud, or `temporal server start-dev` offline).
- Terraform for AWS (VPC, ECS Fargate, RDS, ElastiCache, S3, CloudFront, KMS).
- Load tests (k6) and chaos scripts live here too, since they prove the scale claims.
