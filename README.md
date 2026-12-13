Event Booking Application — Production-Grade AWS & Terraform Architecture

A containerized full-stack Event Booking web application deployed on AWS (eu-north-1) using Infrastructure as Code (Terraform) and an automated, keyless GitHub Actions CI/CD pipeline.

Architecture Overview

Show Code
flowchart TB
    User([End User / Browser]) -->|HTTP :80| WAF[AWS WAFv2 Web ACL<br/>Common Rules · SQLi · Rate Limiting]
    WAF --> ALB[Application Load Balancer<br/>Public Subnets · AZ1 & AZ2]

    subgraph VPC["Custom VPC (10.0.0.0/16) — eu-north-1"]
        subgraph Public["Public Subnets (AZ1 & AZ2)"]
            ALB
            NAT[NAT Gateway]
            IGW[Internet Gateway]
        end

        subgraph PrivateApp["Private App Subnets (AZ1 & AZ2)"]
            ASG[Auto Scaling Group]
            EC2_1[EC2 Instance · AZ1<br/>Docker + Gunicorn :8000]
            EC2_2[EC2 Instance · AZ2<br/>Docker + Gunicorn :8000]
            ASG --- EC2_1
            ASG --- EC2_2
        end

        subgraph PrivateDB["Private Database Subnets (AZ1 & AZ2)"]
            RDS_P[(RDS PostgreSQL 16.3<br/>Primary · AZ1)]
            RDS_S[(RDS PostgreSQL 16.3<br/>Synchronous Standby · AZ2)]
            RDS_P <-->|Synchronous Replication| RDS_S
        end
    end

    ALB -->|HTTP :8000| EC2_1
    ALB -->|HTTP :8000| EC2_2
    EC2_1 -->|PostgreSQL :5432| RDS_P
    EC2_2 -->|PostgreSQL :5432| RDS_P
    EC2_1 -.->|Outbound Image Pull & OS Updates| NAT
    EC2_2 -.->|Outbound Image Pull & OS Updates| NAT
    NAT -.-> IGW

    subgraph CICD["GitHub Actions CI/CD & Container Registry"]
        GH[Push to main] -->|1. Run Unit Tests| TEST[Python unittest Gate]
        TEST -->|2. OIDC Auth| OIDC[AWS IAM OIDC Role<br/>Zero Static Keys]
        OIDC -->|3. Build & Push :latest / :sha| ECR[Amazon ECR<br/>Scan on Push · Lifecycle Policy]
        OIDC -->|4. Trigger Rolling Update| SSM[AWS Systems Manager<br/>SSM Send-Command]
    end

    EC2_1 -.->|Pull Image| ECR
    EC2_2 -.->|Pull Image| ECR
    SSM -.->|Zero-SSH Container Swap| EC2_1
    SSM -.->|Zero-SSH Container Swap| EC2_2

Key Engineering & Architectural Highlights


1. Multi-Tier Network Isolation (network.tf & routing.tf)

• High Availability Across 2 Availability Zones: Architected a custom VPC segmented into 6 subnets—2 public subnets (ALB & NAT Gateway), 2 private application subnets (EC2 Auto Scaling Group), and 2 private database subnets (RDS PostgreSQL).
• Controlled Outbound Access: Application and database instances have no public IP addresses. Private EC2 instances route outbound traffic (for Amazon ECR image pulls and OS security patches) exclusively through a NAT Gateway.

2. Defense-in-Depth Security (security.tf & waf.tf)

• Edge Protection with AWS WAFv2: Attached a regional Web ACL directly to the Application Load Balancer enforcing AWS Managed Common Rules (XSS/exploit protection), SQL Injection filtering, and IP-based rate limiting (1,000 requests / 5 minutes).
• Chained Security Groups (Least Privilege): Enforced strict one-way traffic flow (Internet -> ALB -> EC2 -> RDS) by referencing Security Group IDs rather than static IP ranges:
	• ALB SG: Accepts public web traffic (80/443).
	• EC2 App SG: Accepts traffic on port 8000 only from the ALB Security Group. Port 22 (SSH) is completely closed.
	• RDS DB SG: Accepts PostgreSQL traffic on port 5432 only from the EC2 App Security Group.

3. High-Availability Persistence (rds.tf)

• Multi-AZ RDS PostgreSQL (16.3): Deployed encrypted gp3 storage across two Availability Zones with automatic synchronous standby replication and automated failover.
• Secret Hygiene: Database credentials and Flask SECRET_KEY values are injected at runtime via sensitive Terraform environment variables (TF_VAR_*) and stored with 0600 permissions on instances—never hardcoded in version control.

4. Auto Scaling & Zero-SSH Management (compute.tf & alb.tf)

• Self-Healing Compute: Configured an EC2 Auto Scaling Group (Amazon Linux 2023) backed by an Application Load Balancer monitoring /healthz (HTTP 200).
• AWS Systems Manager (SSM): EC2 instances authenticate via an IAM Instance Profile with AmazonSSMManagedInstanceCore and AmazonEC2ContainerRegistryReadOnly, enabling secure shell access and remote deployments without bastion hosts or SSH keys.

5. Keyless CI/CD Pipeline (github_oidc.tf, ecr.tf, & .github/workflows/deploy.yml)

• Automated Test Gate: Pushes to main touching application code trigger a unittest suite before any container build occurs.
• OpenID Connect (OIDC) Federation: Eliminated long-lived AWS_ACCESS_KEY_ID secrets in GitHub by federating trust directly to the repository's main branch.
• Automated Rolling Container Deployment: Images are scanned for vulnerabilities on push to Amazon ECR (with a lifecycle policy retaining the 5 most recent builds), followed by an AWS SSM Send-Command execution that pulls :latest and swaps the running Docker container on all active EC2 instances with zero instance reboots.

Repository Structure

├── .github/
│   └── workflows/
│       └── deploy.yml          # CI/CD pipeline: unit tests, OIDC auth, ECR push, SSM deploy
├── event-booking-starter/      # Flask + SQLAlchemy + Gunicorn application & unit tests
└── Infrastructure/             # Modular Terraform configuration
    ├── network.tf              # VPC, public/private subnets across 2 AZs
    ├── routing.tf              # Internet Gateway, NAT Gateway, route tables
    ├── security.tf             # Chained ALB, EC2, and RDS security groups
    ├── rds.tf                  # Multi-AZ PostgreSQL instance & DB subnet group
    ├── ecr.tf                  # Private container registry & lifecycle policy
    ├── github_oidc.tf          # GitHub OIDC provider & least-privilege deploy role
    ├── alb.tf                  # Application Load Balancer, target group, HTTP listener
    ├── compute.tf              # EC2 IAM role, Launch Template, Auto Scaling Group
    ├── waf.tf                  # AWS WAFv2 Web ACL & ALB association
    ├── variables.tf            # Input variable declarations
    └── outputs.tf              # ALB DNS endpoint & resource outputs


Quick Deployment Guide


Prerequisites

• Terraform >= 1.5 & AWS CLI v2 configured for eu-north-1
• GitHub repository secret AWS_ROLE_ARN set to the github-actions-deploy-role ARN

Provision Infrastructure

bash
cd Infrastructure
export TF_VAR_db_password="YourStrongAlphanumericPassword"
export TF_VAR_app_secret_key="$(openssl rand -hex 32)"

terraform init
terraform apply
Use code with caution.

Initialize Database Schema (First-Time Setup)

Connect to a running EC2 instance via AWS Systems Manager Session Manager and run:
bash
sudo docker exec -it event-booking-app python manage.py init-db
Use code with caution.

Tear Down Environment

bash
terraform destroy
Use code with caution.
