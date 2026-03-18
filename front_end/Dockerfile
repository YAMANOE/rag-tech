FROM node:20-alpine AS deps

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app/front_end

COPY front_end/package.json front_end/package-lock.json ./

RUN npm ci

FROM deps AS builder

COPY front_end/ ./

RUN mkdir -p public && npm run build

FROM deps AS dev

ENV CHOKIDAR_USEPOLLING=true

COPY front_end/ ./

EXPOSE 3000

CMD ["npm", "run", "dev", "--", "--hostname", "0.0.0.0", "--port", "3000"]

FROM node:20-alpine AS runtime

ENV NEXT_TELEMETRY_DISABLED=1 \
    NODE_ENV=production

WORKDIR /app/front_end

COPY --from=builder /app/front_end/.next/standalone ./
COPY --from=builder /app/front_end/.next/static ./.next/static
COPY --from=builder /app/front_end/public ./public
COPY extracting_data/data/structured /app/extracting_data/data/structured

EXPOSE 3000

CMD ["node", "server.js"]
