import { mkdir, copyFile } from "node:fs/promises";
import { resolve } from "node:path";

const root = process.cwd();
const webDir = resolve(root, "www");
const vendorDir = resolve(webDir, "vendor");

await mkdir(webDir, { recursive: true });
await mkdir(vendorDir, { recursive: true });

for (const file of ["index.html", "styles.css", "app.js", "profile-worker.js"]) {
  await copyFile(resolve(root, file), resolve(webDir, file));
}

const vendorFiles = [
  [
    resolve(root, "node_modules/libphonenumber-js/bundle/libphonenumber-max.js"),
    resolve(vendorDir, "libphonenumber-max.js")
  ],
  [
    resolve(root, "node_modules/xlsx/dist/xlsx.full.min.js"),
    resolve(vendorDir, "xlsx.full.min.js")
  ]
];

for (const [source, destination] of vendorFiles) {
  await copyFile(source, destination);
}

console.log("Prepared offline-capable Capacitor web bundle in ./www");
