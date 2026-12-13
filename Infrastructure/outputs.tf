output "rds_endpoint" {
  description = "Connection endpoint for the PostgreSQL database"
  value       = aws_db_instance.postgres.endpoint
}
