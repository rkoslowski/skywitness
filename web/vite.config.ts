import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Relative paths, so that the built site works in any folder of any web server.
export default defineConfig({ base: "./", plugins: [react()], build: { target: "es2022" }, worker: { format: "es" } });
