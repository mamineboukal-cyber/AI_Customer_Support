# Build the page with Vite, then serve the static files with nginx.
FROM node:24-alpine AS build
WORKDIR /app/chat
COPY chat/package.json chat/package-lock.json ./
RUN npm ci
COPY shared ../shared
COPY chat .
RUN npm run build

FROM nginx:1.29-alpine
COPY chat/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/chat/dist /usr/share/nginx/html
EXPOSE 80
