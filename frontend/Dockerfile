# Stage 1 – Build React/Vite SPA
FROM node:22-alpine AS builder

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci && npm audit --audit-level=moderate

COPY . .
RUN npm run build

# Stage 2 – Serve via Apache httpd 2.4 Unified TLS Gateway
FROM httpd:2.4-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends openssl curl \
    && rm -rf /var/lib/apt/lists/*

# Enable required Apache modules (TLS, proxy, rewrite, headers, deflate)
RUN sed -i \
      -e 's/^#LoadModule ssl_module/LoadModule ssl_module/' \
      -e 's/^#LoadModule socache_shmcb_module/LoadModule socache_shmcb_module/' \
      -e 's/^#LoadModule proxy_module/LoadModule proxy_module/' \
      -e 's/^#LoadModule proxy_http_module/LoadModule proxy_http_module/' \
      -e 's/^#LoadModule rewrite_module/LoadModule rewrite_module/' \
      -e 's/^#LoadModule headers_module/LoadModule headers_module/' \
      -e 's/^#LoadModule deflate_module/LoadModule deflate_module/' \
      /usr/local/apache2/conf/httpd.conf \
    && sed -i \
      's|#Include conf/extra/httpd-vhosts.conf|Include conf/extra/httpd-vhosts.conf|' \
      /usr/local/apache2/conf/httpd.conf

# Copy compiled SPA from Stage 1
COPY --from=builder /app/dist/ /usr/local/apache2/htdocs/

# Copy MAIS virtual-host config and TLS bootstrap entrypoint
COPY apache/mais-vhost.conf /usr/local/apache2/conf/extra/httpd-vhosts.conf
COPY entrypoint.sh /usr/local/bin/frontend-entrypoint.sh
RUN chmod +x /usr/local/bin/frontend-entrypoint.sh

EXPOSE 80 443

ENTRYPOINT ["/usr/local/bin/frontend-entrypoint.sh"]
