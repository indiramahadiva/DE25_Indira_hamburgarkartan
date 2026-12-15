# Azure setup for the dashboard: resource group, registry for the image, and the app itself

terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

provider "azurerm" {
  features {}
  subscription_id = var.subscription_id

  # Don't switch on every Azure service, only the 2 we need
  resource_provider_registrations = "none"
  resource_providers_to_register = [
    "Microsoft.App",               # Container Apps
    "Microsoft.ContainerRegistry", # the registry for our image
  ]
}

# One folder in Azure for everything (delete it all with terraform destroy)
resource "azurerm_resource_group" "rg" {
  name     = "rg-hamburgarkartan"
  location = var.location
}

# Private Docker Hub in Azure, our image goes here
resource "azurerm_container_registry" "acr" {
  name                = var.acr_name
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
  sku                 = "Basic"
  admin_enabled       = true # simple login for the app to pull the image
}

# The "space" where container apps live
resource "azurerm_container_app_environment" "env" {
  name                = "cae-hamburgarkartan"
  resource_group_name = azurerm_resource_group.rg.name
  location            = azurerm_resource_group.rg.location
}

# The dashboard: runs our image and gives a public https link
resource "azurerm_container_app" "app" {
  name                         = "hamburgarkartan"
  resource_group_name          = azurerm_resource_group.rg.name
  container_app_environment_id = azurerm_container_app_environment.env.id
  revision_mode                = "Single"

  # Password so the app can pull from our registry
  secret {
    name  = "acr-password"
    value = azurerm_container_registry.acr.admin_password
  }

  registry {
    server               = azurerm_container_registry.acr.login_server
    username             = azurerm_container_registry.acr.admin_username
    password_secret_name = "acr-password"
  }

  template {
    min_replicas = 0 # sleeps when nobody visits = cheap
    max_replicas = 1

    container {
      name   = "dashboard"
      image  = "${azurerm_container_registry.acr.login_server}/hamburgarkartan-dashboard:${var.image_tag}"
      cpu    = 0.5
      memory = "1Gi"
    }
  }

  # Open to the internet on Streamlit's port
  ingress {
    external_enabled = true
    target_port      = 8501

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }
}