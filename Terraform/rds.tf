
variable "db_username" {
  description = "Username for PostgreSQL database"
  type        = string
}

variable "db_password" {
  description = "Password for PostgreSQL database"
  type        = string
  sensitive   = true
}

variable "db_name" {
  description = "Name of the PostgreSQL database"
  type        = string
}


