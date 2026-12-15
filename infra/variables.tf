# Things you can change, values go in terraform.tfvars

variable "subscription_id" {
  description = "Your Azure subscription id (az account show)"
  type        = string
}

variable "location" {
  description = "Azure region"
  type        = string
  default     = "swedencentral"
}

variable "acr_name" {
  description = "Registry name: unique in all of Azure, only lowercase letters and numbers"
  type        = string
}

variable "image_tag" {
  description = "Which version of the image to run"
  type        = string
  default     = "v1"
}
