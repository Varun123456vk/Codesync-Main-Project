# Minimal hardened Node.js sandbox image for CodeSync user-code execution
FROM node:22-alpine

# Create dedicated non-root user and group (UID/GID 10001)
RUN addgroup -g 10001 -S sandbox && \
    adduser -u 10001 -S sandbox -G sandbox && \
    mkdir -p /workspace && \
    chown -R sandbox:sandbox /workspace

WORKDIR /workspace
USER 10001:10001

ENV NODE_ENV=production \
    HOME=/tmp \
    NPM_CONFIG_UPDATE_NOTIFIER=false

CMD ["node", "--version"]
