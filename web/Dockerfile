FROM node:20-alpine AS builder

WORKDIR /app

# Install dependencies
COPY package.json package-lock.json* ./
RUN npm ci

# Build Next.js
COPY . .
RUN npm run build

FROM node:20-alpine AS runner

WORKDIR /app

# Set Node env
ENV NODE_ENV=production

# Don't run as root
RUN addgroup -S nodegroup && adduser -S nodeuser -G nodegroup
USER nodeuser

# Copy built Next.js app
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/package.json ./
COPY --from=builder /app/next.config.ts ./
COPY --from=builder /app/tailwind.config.ts ./
COPY --from=builder /app/postcss.config.mjs ./
COPY --from=builder /app/tsconfig.json ./
COPY --from=builder /app/tsconfig.paths.json ./

EXPOSE 3000

CMD ["node", "server.js"]