variable "name" {
  description = "The name every resource is named by."
  type        = string
  default     = "onetrace-console"
}

variable "region" {
  description = "The AWS region."
  type        = string
}

variable "vpc_id" {
  description = "The VPC the service, the database and the file system are in."
  type        = string
}

variable "private_subnet_ids" {
  description = "The private subnets the tasks, the database and the file system's mount targets are in."
  type        = list(string)
}

variable "public_subnet_ids" {
  description = "The public subnets the load balancer is in, in two Availability Zones or more."
  type        = list(string)
  validation {
    condition     = length(var.public_subnet_ids) >= 2
    error_message = "public_subnet_ids must name two subnets or more, in different Availability Zones."
  }
}

variable "certificate_arn" {
  description = "The ACM certificate the load balancer serves HTTPS with, in this region; the deployer brings it."
  type        = string
  validation {
    condition     = can(regex("^arn:aws[a-z-]*:acm:[a-z0-9-]+:[0-9]{12}:certificate/", var.certificate_arn))
    error_message = "certificate_arn must be an ACM certificate's ARN."
  }
}

variable "public_url" {
  description = "The https origin people open the console at, the name the DNS record gives the load balancer."
  type        = string
  validation {
    condition     = startswith(var.public_url, "https://")
    error_message = "public_url must be the console's https origin, such as https://onetrace.example.org."
  }
}

variable "allowed_cidrs" {
  description = "The IPv4 ranges the load balancer takes 443 and 80 from."
  type        = list(string)
  default     = ["0.0.0.0/0"]
  validation {
    condition     = length(var.allowed_cidrs) > 0 && alltrue([for c in var.allowed_cidrs : can(cidrnetmask(c))])
    error_message = "allowed_cidrs must name one IPv4 range or more, each as a CIDR."
  }
}

variable "image" {
  description = "The console's image, by digest alone: <repository>@sha256:<64 hex>."
  type        = string
  validation {
    condition     = can(regex("^[^@:]+(:[0-9]+)?(/[^@:]+)*@sha256:[0-9a-f]{64}$", var.image))
    error_message = "image must name the image by its sha256 digest, never by a tag."
  }
}

variable "replicas" {
  description = "How many replicas of the console serve."
  type        = number
  default     = 2
}

variable "index_dsn_secret_arn" {
  description = "The Secrets Manager secret holding the index's connection string (sslmode=verify-full)."
  type        = string
}

variable "replicas_dsn_secret_arn" {
  description = "The Secrets Manager secret holding the replicas' connection string (sslmode=verify-full)."
  type        = string
}

variable "store_prefix" {
  description = "The prefix the store's names begin with in the bucket, ending in /."
  type        = string
  default     = "console/"
  validation {
    condition     = endswith(var.store_prefix, "/")
    error_message = "store_prefix must end in /."
  }
}

variable "postgres_major_version" {
  description = "PostgreSQL's major version (docs/design/service.md, section 2)."
  type        = string
  default     = "18"
}
