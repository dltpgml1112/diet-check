# 저장소 맨 위에서 빌드한다: docker build -f web/Dockerfile .
FROM node:24-alpine AS build
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web ./
# 프록시 주소는 빌드할 때 정해진다. 서버 주소가 바뀌면 다시 빌드한다.
ARG API_URL=http://api:8000
ENV API_URL=$API_URL NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:24-alpine
WORKDIR /app/web
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
ARG API_URL=http://api:8000
ENV API_URL=$API_URL CATALOG_DIR=/app/data/sample
COPY --from=build /app/web/.next/standalone ./
COPY --from=build /app/web/.next/static ./.next/static
COPY --from=build /app/web/public ./public
COPY data/sample /app/data/sample
# 줄인 그림을 여기에 모아 둔다.
RUN mkdir -p .next/cache && chown node:node .next/cache
USER node
EXPOSE 3000
CMD ["node", "server.js"]
