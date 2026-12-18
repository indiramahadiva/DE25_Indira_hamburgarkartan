# Deploy the dashboard to Azure

The dashboard runs on **Azure Container Apps**. Terraform (`infra/`) creates everything, Docker builds the image.

```
docker compose build  →  push image to Azure Container Registry  →  Container App  →  public link
```

## Before you start

- Docker Desktop is running
- Azure CLI, Terraform installed
- `infra/terraform.tfvars` exists (copy from `terraform.tfvars.example`, add your subscription id)
- Bad connection? Use a phone hotspot (school Wi-Fi drops Terraform's connections)

## Deploy (~15 min)

**1. Log in** (approve MFA on your phone)

```bash
az login --use-device-code
```

Open https://microsoft.com/devicelogin and enter the code. If Terraform later says _without authenticating through MFA_, see the table at the bottom.

**2. Build the image** (repo root)

```bash
docker compose build
```

**3. Create the registry first**, the app needs the image to exist before it starts

```bash
cd infra
terraform init
terraform apply -target=azurerm_container_registry.acr
```

**4. Push the image**

```bash
az acr login --name hamburgarkartanindira
docker tag hamburgarkartan-dashboard hamburgarkartanindira.azurecr.io/hamburgarkartan-dashboard:v1
docker push hamburgarkartanindira.azurecr.io/hamburgarkartan-dashboard:v1
```

**5. Create the app**

```bash
terraform apply
```

Open the `dashboard_url` it prints. First visit takes ~30 s (the app wakes up).

## Update the dashboard

Build, push as a new tag (`v2`), set `image_tag = "v2"` in `terraform.tfvars`, then `terraform apply`.

## Keep it running or remove it

The app scales to zero when nobody visits, so only the registry costs money (≈ 2 kr/day from the student credit). Plan: keep it running until after the presentation (Jan 7), then:

```bash
cd infra
terraform destroy
```

## If something goes wrong

| Error                                                    | Fix                                                                                                                                                                                                                                          |
| -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `without authenticating through MFA`                     | `az logout`, then `az login --use-device-code --tenant <tenant-id> --scope "https://management.core.windows.net//.default"` (tenant id: `az account show --query tenantId -o tsv`). If Azure prints a `--claims-challenge` command, run that |
| `connection may have been reset`                         | Run the same command again, or switch to a hotspot. Also try `export GODEBUG=http2client=0`                                                                                                                                                  |
| `retrieving credentials for Registry` + connection reset | Everything exists already, Terraform just can't fetch the registry password. Run `terraform apply -refresh=false`                                                                                                                            |
| `disallowed by policy`                                   | Change `location` in `terraform.tfvars` (e.g. `northeurope`)                                                                                                                                                                                 |
| Registry name taken                                      | Change `acr_name` in `terraform.tfvars`                                                                                                                                                                                                      |

**Backup:** `docker compose up --build` runs the exact same dashboard locally on http://localhost:8501.
