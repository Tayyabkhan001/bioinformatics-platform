# Infrastructure

| Folder | What it does | Who runs it |
|---|---|---|
| `bootstrap/` | State bucket, GitHub OIDC login, deploy role, budget alert | You, once, from your PC |
| `main/` | The whole platform | GitHub Actions on every push to `master` |

## First-time setup

1. In `bootstrap/`, create `terraform.tfvars` (it is ignored by Git) with `alert_email = "you@example.com"`.
2. On a brand-new account, move `backend.tf` out of the folder, then run `terraform init` and `terraform apply`.
3. Put `backend.tf` back and run
   `terraform init -migrate-state -backend-config="bucket=<state_bucket output>"`.
4. In GitHub, add the repository secrets `AWS_DEPLOY_ROLE_ARN` and `TF_STATE_BUCKET` from the outputs.
5. In `main/`, run `terraform init -backend-config="bucket=<state_bucket output>"` and
   `terraform apply -var image_tag=initial`. After that, pushes to `master` deploy everything.

## CloudFront

AWS blocks CloudFront on some new accounts until AWS Support verifies them. `enable_cloudfront` is
therefore `false` by default and Vercel serves the website. Set it to `true` once the account is verified.

## Remove everything

`terraform destroy -var image_tag=initial` in `main/` deletes the platform and all its data.
