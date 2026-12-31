import type { NextConfig } from "next";

const config: NextConfig = {
  // S3 + CloudFront から配信する (D-13)。
  output: "export",
  // next dev は AGENTS.md を自動で作る。エージェントへの指示は CLAUDE.md にまとめるため、止める。
  agentRules: false,
  experimental: { agentUpgrade: false },
};

export default config;
