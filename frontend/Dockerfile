# Build JS on the host platform (BUILDPLATFORM). Vite/PWA under qemu-amd64 on
# Apple Silicon OOMs with write EPIPE; the dist is arch-independent static assets.
FROM --platform=$BUILDPLATFORM node:22-alpine@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a AS builder

WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine@sha256:65e3e85dbaed8ba248841d9d58a899b6197106c23cb0ff1a132b7bfe0547e4c0
COPY nginx-security-headers.conf /etc/nginx/snippets/security-headers.conf.template
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --chmod=755 docker-entrypoint.d/30-media-csp.sh /docker-entrypoint.d/30-media-csp.sh
COPY --chmod=755 docker-entrypoint.d/40-well-known.sh /docker-entrypoint.d/40-well-known.sh
COPY --from=builder /app/dist /usr/share/nginx/html
# Bake a default CSP file so nginx can start even if entrypoint order changes.
RUN sed 's| data: blob: ${MEDIA_IMG_ORIGINS}| data: blob:|g; s|${MEDIA_IMG_ORIGINS}||g' \
      /etc/nginx/snippets/security-headers.conf.template > /tmp/security-headers.conf \
    && chmod 644 /tmp/security-headers.conf
EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
