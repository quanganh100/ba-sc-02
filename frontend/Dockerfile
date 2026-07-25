# Dockerfile cho Next.js frontend (đặt tại thư mục frontend/, ngang hàng với package.json)

# ---- Stage 1: Cài dependency ----
FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json ./
RUN npm install

# ---- Stage 2: Build ----
FROM node:20-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .

# QUAN TRỌNG: biến NEXT_PUBLIC_* được "đóng cứng" vào bundle NGAY LÚC BUILD,
# không phải lúc container chạy — nên phải truyền qua build arg, không phải env_file.
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}

RUN npm run build

# ---- Stage 3: Chạy production (dùng output "standalone" đã cấu hình trong next.config.mjs) ----
FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production

COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

EXPOSE 3000
CMD ["node", "server.js"]
