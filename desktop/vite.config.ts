import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          const normalized = id.replace(/\\/g, "/");
          if (
            normalized.includes("/node_modules/@tiptap/") ||
            normalized.includes("/node_modules/prosemirror-")
          ) {
            return "vendor-tiptap";
          }
          if (
            normalized.includes("/node_modules/katex/") ||
            normalized.includes("/node_modules/react-markdown/") ||
            normalized.includes("/node_modules/remark-") ||
            normalized.includes("/node_modules/rehype-") ||
            normalized.includes("/node_modules/micromark") ||
            normalized.includes("/node_modules/mdast") ||
            normalized.includes("/node_modules/hast") ||
            normalized.includes("/node_modules/unified") ||
            normalized.includes("/node_modules/unist") ||
            normalized.includes("/node_modules/vfile")
          ) {
            return "vendor-markdown-katex";
          }
          if (normalized.includes("/node_modules/framer-motion/")) {
            return "vendor-motion";
          }
          if (normalized.includes("/node_modules/lucide-react/")) {
            return "vendor-icons";
          }
          if (
            normalized.includes("/node_modules/react/") ||
            normalized.includes("/node_modules/react-dom/") ||
            normalized.includes("/node_modules/scheduler/")
          ) {
            return "vendor-react";
          }
          return undefined;
        },
      },
    },
  },
});
