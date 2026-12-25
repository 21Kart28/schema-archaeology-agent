import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// base "./" makes every path relative, so the site works at
// username.github.io/repo-name/ without knowing the repo name
export default defineConfig({ base: "./", plugins: [react()] });
