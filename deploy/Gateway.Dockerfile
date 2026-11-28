FROM node:22-bookworm-slim AS build
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
ARG VITE_DEMO_ENABLED=false
RUN npm run build && test -s /build/dist/index.html

FROM caddy:2-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /build/dist /srv


