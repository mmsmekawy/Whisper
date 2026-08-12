# =========================
# Stage 1: Build Angular
# =========================
FROM node:22-bookworm-slim AS build

WORKDIR /app

COPY package.json package-lock.json ./

RUN npm ci

RUN npm install -g @angular/cli

COPY . .

RUN ng build


# =========================
# Stage 2: Nginx
# =========================
FROM nginx:alpine

COPY --from=build /app/dist/MedicalReportFrontend /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]