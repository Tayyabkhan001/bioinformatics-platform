# GitHub Actions logs in with a short-lived token (OIDC). No AWS keys are stored anywhere.

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "github_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = var.github_subjects
    }
  }
}

resource "aws_iam_role" "deploy" {
  name               = "${var.project}-github-deploy"
  assume_role_policy = data.aws_iam_policy_document.github_trust.json
}

# The most that any role created by the deploy pipeline can ever do.
data "aws_iam_policy_document" "boundary" {
  statement {
    actions = ["s3:GetObject", "s3:PutObject", "s3:ListBucket"]
    resources = [
      "arn:aws:s3:::${var.project}-uploads-*",
      "arn:aws:s3:::${var.project}-results-*",
    ]
  }
  statement {
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"]
    resources = ["arn:aws:dynamodb:${local.regional}:table/${var.project}-*"]
  }
  statement {
    actions   = ["batch:SubmitJob"]
    resources = ["arn:aws:batch:${local.regional}:job*/${var.project}-*"]
  }
  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["arn:aws:logs:${local.regional}:log-group:/${var.project}/*"]
  }
  statement {
    actions   = ["ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
    resources = ["arn:aws:ecr:${local.regional}:repository/${var.project}-*"]
  }
  statement {
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
}

resource "aws_iam_policy" "boundary" {
  name   = "${var.project}-boundary"
  policy = data.aws_iam_policy_document.boundary.json
}

data "aws_iam_policy_document" "deploy" {
  statement {
    sid       = "StateBucket"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.state.arn]
  }
  statement {
    sid       = "StateFiles"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.state.arn}/main/*"]
  }
  statement {
    sid       = "ProjectBuckets"
    actions   = ["s3:*"]
    resources = [for name in ["uploads", "results", "site"] : "arn:aws:s3:::${var.project}-${name}-*"]
  }
  statement {
    sid     = "ProjectResources"
    actions = ["dynamodb:*", "lambda:*", "ecr:*", "events:*", "batch:*", "logs:*"]
    resources = [
      "arn:aws:dynamodb:${local.regional}:table/${var.project}-*",
      "arn:aws:lambda:${local.regional}:function:${var.project}-*",
      "arn:aws:ecr:${local.regional}:repository/${var.project}-*",
      "arn:aws:events:${local.regional}:rule/${var.project}-*",
      "arn:aws:batch:${local.regional}:*/${var.project}-*",
      "arn:aws:logs:${local.regional}:log-group:/${var.project}/*",
    ]
  }
  statement {
    sid       = "Dashboard"
    actions   = ["cloudwatch:GetDashboard", "cloudwatch:PutDashboard", "cloudwatch:DeleteDashboards"]
    resources = ["arn:aws:cloudwatch::${local.account_id}:dashboard/${var.project}*"]
  }
  statement {
    sid     = "HttpApi"
    actions = ["apigateway:GET", "apigateway:POST", "apigateway:PUT", "apigateway:PATCH", "apigateway:DELETE", "apigateway:TagResource"]
    resources = [
      "arn:aws:apigateway:${var.region}::/apis*",
      "arn:aws:apigateway:${var.region}::/tags/*",
    ]
  }
  statement {
    # These either need "*" or use random IDs, so they are limited by action instead of by name.
    sid = "CloudFrontAndLookups"
    actions = [
      "cloudfront:CreateDistribution", "cloudfront:UpdateDistribution", "cloudfront:DeleteDistribution",
      "cloudfront:Get*", "cloudfront:List*", "cloudfront:TagResource", "cloudfront:CreateInvalidation",
      "cloudfront:CreateOriginAccessControl", "cloudfront:UpdateOriginAccessControl",
      "cloudfront:DeleteOriginAccessControl",
      "ec2:Describe*", "ec2:CreateSecurityGroup", "ec2:CreateTags",
      "batch:Describe*", "batch:List*", "logs:DescribeLogGroups", "ecr:GetAuthorizationToken",
    ]
    resources = ["*"]
  }
  statement {
    sid = "ProjectSecurityGroup"
    actions = [
      "ec2:DeleteSecurityGroup", "ec2:AuthorizeSecurityGroupEgress", "ec2:RevokeSecurityGroupEgress",
    ]
    resources = ["*"]
    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = [var.project]
    }
  }
  statement {
    # New roles must carry the boundary, so the pipeline cannot give itself more access.
    sid       = "CreateLimitedRoles"
    actions   = ["iam:CreateRole", "iam:PutRolePolicy", "iam:PutRolePermissionsBoundary"]
    resources = [local.app_roles]
    condition {
      test     = "StringEquals"
      variable = "iam:PermissionsBoundary"
      values   = [aws_iam_policy.boundary.arn]
    }
  }
  statement {
    sid = "ManageLimitedRoles"
    actions = [
      "iam:GetRole", "iam:GetRolePolicy", "iam:ListRolePolicies", "iam:ListAttachedRolePolicies",
      "iam:ListInstanceProfilesForRole", "iam:DeleteRole", "iam:DeleteRolePolicy",
      "iam:UpdateAssumeRolePolicy", "iam:TagRole", "iam:UntagRole",
    ]
    resources = [local.app_roles]
  }
  statement {
    sid       = "PassLimitedRoles"
    actions   = ["iam:PassRole"]
    resources = [local.app_roles]
    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["lambda.amazonaws.com", "ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "deploy" {
  name   = "deploy"
  role   = aws_iam_role.deploy.id
  policy = data.aws_iam_policy_document.deploy.json
}
