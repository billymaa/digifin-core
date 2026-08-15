import path from "node:path";
import { pathToFileURL } from "node:url";

const home = process.env.USERPROFILE || process.env.HOME || "";
const bundledRoot = path.join(
  home,
  ".cache",
  "codex-runtimes",
  "codex-primary-runtime",
  "dependencies",
  "node",
  "node_modules",
);

async function loadPackage(specifier, fallbackParts) {
  try {
    return await import(specifier);
  } catch (firstError) {
    const fallback = path.join(bundledRoot, ...fallbackParts);
    try {
      return await import(pathToFileURL(fallback).href);
    } catch {
      throw new Error(`无法加载 ${specifier}。请执行 npm install。\n${firstError.message}`);
    }
  }
}

const viz = await loadPackage("@viz-js/viz", ["@viz-js", "viz", "dist", "viz.js"]);
const sharpModule = await loadPackage("sharp", ["sharp", "lib", "index.js"]);

export const vizInstance = viz.instance;
export const sharpImage = sharpModule.default || sharpModule;
