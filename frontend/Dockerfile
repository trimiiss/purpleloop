FROM node:24-slim
RUN npm install -g pnpm@9.15.9
WORKDIR /srv

COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .
RUN pnpm build

CMD ["pnpm", "start"]
