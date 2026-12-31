import type { NextConfig } from "next";

const config: NextConfig = {
  // S3 + CloudFront から配信する (D-13)。
  output: "export",
};

export default config;
