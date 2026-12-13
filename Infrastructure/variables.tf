variable "aws_region" {
  description = "AWS Region to deploy into"
  type        = string
  default     = "eu-north-1"
}

variable "project_name" {
  description = "Prefix for resource naming"
  type        = string
  default     = "event-booking"
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "app_port" {
  description = "Port exposed by the Docker application container"
  type        = number
  default     = 8000
}

variable "db_password" {
  description = "Master password for the RDS PostgreSQL database"
  type        = string
  sensitive   = true
}

variable "app_secret_key" {
  description = "Flask SECRET_KEY for session signing and security"
  type        = string
  sensitive   = true
}
