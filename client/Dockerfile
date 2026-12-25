# The web app, as `docker compose up` runs it. For development use `pnpm dev` instead.
FROM node:24-slim
RUN corepack enable
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1 COREPACK_ENABLE_DOWNLOAD_PROMPT=0

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .
# The build loads the login code, which wants a secret. This one is never used to run the app.
RUN BETTER_AUTH_SECRET=build-only-not-a-real-secret-0000000000 BETTER_AUTH_URL=http://localhost:3000 pnpm build

# The volume for the generated login secret takes this folder's owner
RUN mkdir /data && chown node:node /data && chown -R node:node .next
ENV NODE_ENV=production
USER node
EXPOSE 3000
CMD ["node_modules/.bin/next", "start"]
