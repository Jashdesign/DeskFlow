# Production image of the DeskFlow frontend: the built single-page app served
# by Nginx, which also forwards /api/ to the Django backend.

FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# VITE_ variables are compiled into public JavaScript: never pass secrets here.
ARG VITE_API_BASE_URL=/api/v1
ARG VITE_ROOT_DOMAIN=
RUN VITE_API_BASE_URL=$VITE_API_BASE_URL VITE_ROOT_DOMAIN=$VITE_ROOT_DOMAIN npm run build

FROM nginx:1.27-alpine
# Where Nginx forwards /api/ requests; the default is the `web` service of docker-compose.yml.
ENV API_UPSTREAM=http://web:8000
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
