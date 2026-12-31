// Renders render/video.html frame by frame and pipes JPEG frames into ffmpeg.
// Usage: node render/capture.mjs <out.mp4> [fps] | --stills t1,t2,...
import { chromium } from "playwright";
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const FFMPEG = process.env.FFMPEG || "ffmpeg";
const TYPES = { ".html": "text/html", ".json": "application/json", ".jpg": "image/jpeg", ".ttf": "font/ttf", ".js": "text/javascript" };
const server = http.createServer((req, res) => {
  const p = path.join(ROOT, decodeURIComponent(new URL(req.url, "http://x").pathname));
  if (!p.startsWith(ROOT) || !fs.existsSync(p)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(p)] || "application/octet-stream" });
  fs.createReadStream(p).pipe(res);
}).listen(0);
const port = server.address().port;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
page.on("console", m => { if (m.type() === "error") console.error("page:", m.text()); });
await page.goto(`http://127.0.0.1:${port}/render/video.html`);
await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 });
const tl = await page.evaluate(() => window.TIMELINE);
fs.writeFileSync(path.join(ROOT, "render/timeline.json"), JSON.stringify(tl, null, 1));
console.log("total", tl.total.toFixed(2), "s,", tl.scenes.length, "scenes");

const grab = t => page.evaluate(t => { window.renderAt(t); return document.getElementById("c").toDataURL("image/jpeg", 0.93).split(",")[1]; }, t);

if (process.argv[2] === "--stills") {
  fs.mkdirSync(path.join(ROOT, "out/stills"), { recursive: true });
  for (const t of process.argv[3].split(",").map(Number)) fs.writeFileSync(path.join(ROOT, `out/stills/t${t.toFixed(1)}.jpg`), Buffer.from(await grab(t), "base64"));
} else {
  const out = process.argv[2], fps = Number(process.argv[3] || 30), n = Math.round(tl.total * fps);
  const ff = spawn(FFMPEG, ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(fps), "-c:v", "mjpeg", "-i", "-",
    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", out], { stdio: ["pipe", "inherit", "inherit"] });
  for (let i = 0; i < n; i++) {
    const buf = Buffer.from(await grab(i / fps), "base64");
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once("drain", r));
    if (i % 300 === 0) console.log(`frame ${i}/${n}`);
  }
  ff.stdin.end(); await new Promise(r => ff.on("close", r));
}
await browser.close(); server.close();
