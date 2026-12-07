import { spawn } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const PROJECT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

// `npm run dev` also starts the Python backend (webapp/server.py on port 5050),
// which loads the model files and runs the predict / score scripts.
function pythonBackend() {
  return {
    name: "python-backend",
    apply: "serve",
    configureServer() {
      const py = spawn("python3", ["webapp/server.py", "--no-browser"], { cwd: PROJECT_DIR, stdio: "inherit" });
      const stop = () => py.kill();
      process.on("exit", stop);
      process.on("SIGINT", () => { stop(); process.exit(); });
      process.on("SIGTERM", () => { stop(); process.exit(); });
    },
  };
}

export default defineConfig({
  plugins: [react(), pythonBackend()],
  server: {
    port: 3000,
    strictPort: true,
    open: true,
    proxy: { "/api": "http://127.0.0.1:5050" }, // the page asks /api/... -> Python server answers
  },
});
