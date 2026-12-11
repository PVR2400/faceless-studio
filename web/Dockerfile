FROM node:20-alpine AS builder

WORKDIR /app

# Install dependencies
COPY package.json package-lock.json* ./
RUN npm ci

# Build Next.js
COPY . .
# Railway passes service variables as build args; NEXT_PUBLIC_* must be
# present at build time for Next.js to inline them into the client bundle.
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build

FROM node:20-alpine AS runner

WORKDIR /app

# Set Node env
ENV NODE_ENV=production

# Don't run as root
RUN addgroup -S nodegroup && adduser -S nodeuser -G nodegroup
USER nodeuser

# Copy standalone Next.js output
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

EXPOSE 3000

CMD ["node", "server.js"]