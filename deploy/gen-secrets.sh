#!/bin/sh
# Prints fresh secrets for AssessPro in KEY=value form, ready to paste into Coolify.
set -eu
for k in DEV_JWT_SECRET EXAM_TOKEN_SECRET TOKEN_PEPPER AUDIT_HMAC_KEY FILE_LINK_SECRET; do echo "$k=$(openssl rand -hex 24)"; done
for k in FIELD_ENCRYPTION_KEY KMS_MASTER_KEY; do echo "$k=$(openssl rand -base64 32)"; done
echo "SITE_PASSWORD=$(openssl rand -base64 12 | tr -d '/+=')"
