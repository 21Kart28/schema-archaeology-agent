// The site shows the committed files in ../results and nothing else.
// This copies them to where Vite serves static files from.
import { cpSync, rmSync } from "node:fs";

rmSync("public/results", { recursive: true, force: true });
cpSync("../results", "public/results", { recursive: true });
console.log("copied ../results to public/results");
