# Build JS on the host platform (BUILDPLATFORM). Vite/PWA under qemu-amd64 on
# Apple Silicon OOMs with write EPIPE; the dist is arch-independent static assets.
FROM --platform=$BUILDPLATFORM node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 AS builder

WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:alpine@sha256:b5047b9b76845eac124358373c6852377c52e4b05834a47647e955dd91cb8f1e
USER root
RUN apk upgrade --no-cache
USER 101
COPY nginx-security-headers.conf /etc/nginx/snippets/security-headers.conf.template
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --chmod=755 docker-entrypoint.d/30-media-csp.sh /docker-entrypoint.d/30-media-csp.sh
COPY --chmod=755 docker-entrypoint.d/40-well-known.sh /docker-entrypoint.d/40-well-known.sh
COPY --from=builder /app/dist /usr/share/nginx/html
# Bake a default CSP file so nginx can start even if entrypoint order changes.
# hadolint ignore=SC2016
RUN sed 's| data: blob: ${MEDIA_IMG_ORIGINS}| data: blob:|g; s|${MEDIA_IMG_ORIGINS}||g' \
      /etc/nginx/snippets/security-headers.conf.template > /tmp/security-headers.conf \
    && chmod 644 /tmp/security-headers.conf
EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
