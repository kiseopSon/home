FROM node:24-bookworm-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --omit=optional
COPY scripts ./scripts
COPY worker ./worker
COPY drizzle ./drizzle
COPY server ./server
COPY .openai/hosting.json ./.openai/hosting.json
RUN npm run build && mkdir /app/data && chown node:node /app/data
USER node
ENV HOST=0.0.0.0 PORT=8787 DATABASE_PATH=/app/data/observatory.sqlite
EXPOSE 8787
CMD ["node", "server/index.mjs"]
