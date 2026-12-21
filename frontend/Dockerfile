FROM node:24-bookworm-slim
WORKDIR /srv/frontend
COPY package*.json ./
RUN npm ci
COPY . .
CMD ["npm", "run", "dev", "--", "--hostname", "0.0.0.0"]
