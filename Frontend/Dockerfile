# Stage 1: Build the Angular application
FROM node:20-alpine AS build
WORKDIR /app

# Copy dependency files
COPY package.json package-lock.json ./

# Install all dependencies cleanly
RUN npm ci

# Install Angular CLI globally so the 'ng' command is globally recognized in the container shell
RUN npm install -g @angular/cli

# Copy the rest of the application source code
COPY . .

# Run the build securely
RUN ng build

# Stage 2: Serve the app using Nginx
FROM nginx:alpine
COPY --from=build /app/dist/MedicalReportFrontend /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]