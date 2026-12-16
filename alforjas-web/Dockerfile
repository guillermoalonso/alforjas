FROM node:25-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:25-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
# Las variables NEXT_PUBLIC_* se fijan al compilar
ARG NEXT_PUBLIC_API_URL=""
ARG NEXT_PUBLIC_MIN_KM=100
ARG NEXT_PUBLIC_MIN_DAYS=2
ARG NEXT_PUBLIC_DEMO=""
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_PUBLIC_MIN_KM=$NEXT_PUBLIC_MIN_KM NEXT_PUBLIC_MIN_DAYS=$NEXT_PUBLIC_MIN_DAYS NEXT_PUBLIC_DEMO=$NEXT_PUBLIC_DEMO
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:25-alpine
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
# En ejecución solo hace falta `node`: fuera npm, corepack y yarn, que no se usan y acumulan avisos.
RUN rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack \
      /usr/local/bin/yarn /usr/local/bin/yarnpkg /opt/yarn-* \
    && addgroup -S app && adduser -S app -G app
COPY --from=build --chown=app:app /app/.next/standalone ./
COPY --from=build --chown=app:app /app/.next/static ./.next/static
USER app
EXPOSE 3000
CMD ["node", "server.js"]
