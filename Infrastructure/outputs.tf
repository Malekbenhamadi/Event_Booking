output "rds_endpoint" {
  description = "Connection endpoint for the PostgreSQL database"
  value       = aws_db_instance.postgres.endpoint
}

# (we will paste this into GitHub Actions )
output "github_actions_role_arn" {
  description = "IAM Role ARN for GitHub Actions"
  value       = aws_iam_role.github_actions.arn
}

output "alb_dns_name" {
  description = "Public DNS URL of the Application Load Balancer"
  value       = "http://${aws_lb.main.dns_name}"
}
