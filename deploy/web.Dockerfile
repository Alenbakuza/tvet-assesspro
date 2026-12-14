# Builds one of the three web apps and serves it with nginx, proxying /api to the API.
# Build context: ./web   --build-arg APP=staff-console | exam-client | student-assess
FROM node:22-slim AS build
# Caps the build's memory so it fits a small server (Coolify can override it as a build variable).
ARG NODE_OPTIONS=--max-old-space-size=1536
ARG APP
RUN corepack enable
WORKDIR /web
COPY . .
RUN pnpm install --frozen-lockfile && pnpm --filter "@assess/${APP}" build

FROM nginx:1.27-alpine
ARG APP
COPY --from=build /web/apps/${APP}/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY 40-site-gate.sh /docker-entrypoint.d/40-site-gate.sh
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1/healthz || exit 1
