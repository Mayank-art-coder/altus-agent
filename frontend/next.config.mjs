// The browser only talks to Next.js; Next.js forwards /api to the local FastAPI server.
export default {
  async rewrites() {
    return [{ source: "/api/:path*", destination: "http://127.0.0.1:8000/api/:path*" }];
  },
};
