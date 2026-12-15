# Build the page with Vite, then serve the static files with nginx.
FROM node:24-alpine AS build
WORKDIR /app/dashboard
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci
COPY shared ../shared
COPY dashboard .
RUN npm run build

FROM nginx:1.29-alpine
COPY dashboard/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dashboard/dist /usr/share/nginx/html
EXPOSE 80
