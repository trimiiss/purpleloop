FROM node:24-slim
RUN npm install -g pnpm@9.15.9
WORKDIR /srv

COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .
# Built into the pages. Without it the dashboard only plays its built-in demo.
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN pnpm build

CMD ["pnpm", "start"]
