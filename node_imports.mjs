// Resolve packages from a normal installation first, then from the bundled
// Codex runtime. This avoids checking a machine-specific node_modules link
// into Git while keeping the project runnable inside Codex.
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
      throw new Error(
        `无法加载 ${specifier}。请先执行 npm install，或在Codex桌面环境运行。\n原始错误：${firstError.message}`,
      );
    }
  }
}

const artifact = await loadPackage("@oai/artifact-tool", ["@oai", "artifact-tool", "dist", "artifact_tool.mjs"]);
export const Presentation = artifact.Presentation;
export const PresentationFile = artifact.PresentationFile;
export const FileBlob = artifact.FileBlob;
export const image = artifact.image;
export const layers = artifact.layers;
export const shape = artifact.shape;
export const table = artifact.table;
export const text = artifact.text;
