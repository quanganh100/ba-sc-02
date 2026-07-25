/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone", // quan trọng cho Docker: tạo build gọn nhẹ, không cần copy node_modules đầy đủ
  reactStrictMode: true,
};

export default nextConfig;
