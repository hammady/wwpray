module.exports = async (dataFilePath, destinationDir) => {
  const fs = require("fs");
  const { execFileSync } = require("child_process");
  const path = require("path");
  const writableRootDir = "/tmp/generator";
  const svelteDir = path.join(writableRootDir, "svelte");
  // Lambda reuses the process between invocations, so never rely on the
  // current directory to find the source files
  const sourceDir = __dirname;

  const cleanAndCreateDir = (dir) => {
    if (fs.existsSync(dir)) {
      console.log(`Deleting directory: ${dir}...`);
      fs.rmSync(dir, { recursive: true });
    }
    console.log(`Creating directory: ${dir}...`);
    fs.mkdirSync(dir, { recursive: true });
  }

  // Create destination directory and writable root directory
  cleanAndCreateDir(destinationDir);
  cleanAndCreateDir(writableRootDir);

  // Copy necessary files to writable root directory
  console.log(`Copying code files from ${sourceDir} to writable root directory: ${writableRootDir}...`);
  for (const file of [
    "svelte",
    "package.json",
    "package-lock.json",
  ]) {
    fs.cpSync(path.join(sourceDir, file), path.join(writableRootDir, file), { recursive: true });
  }
  // The build only reads node_modules, so link to it: copying its thousands of
  // files takes seconds on Lambda
  fs.symlinkSync(path.join(sourceDir, "node_modules"), path.join(writableRootDir, "node_modules"), "dir");

  // Copy data files to be used by Svelte
  console.log(`Copying data file to svelte directory: ${svelteDir}...`);
  fs.cpSync(
    dataFilePath,
    path.join(svelteDir, "src/routes/notified.json"));

  // Generate static site using vite. It runs in its own process because
  // SvelteKit cannot build a second time in the same one
  console.log(`Building static site using vite in ${svelteDir}...`);
  execFileSync(
    process.execPath,
    [path.join(writableRootDir, "node_modules/vite/bin/vite.js"), "build"],
    { cwd: svelteDir, stdio: "inherit" });

  // Copy necessary static files to destination directory
  console.log(`Copying generated static files to destination directory: ${destinationDir}...`);
  const svelteBuildDir = path.join(svelteDir, "build");
  for (const file of ["index.html", "_app", "favicon.png", "favicon.svg", "apple-touch-icon.png",
    "favicon.ico", "icon-192.png", "icon-512.png", "icon-maskable-512.png", "site.webmanifest"]) {
    fs.cpSync(path.join(svelteBuildDir, file), path.join(destinationDir, file), {
      recursive: true,
    });
  }
  // layouts need to be handled separately to make them http navigable
  for (const file of ["jumas.html", "masjids.html"]) {
    // strip .html extension
    const destFileName = file.replace(".html", "");
    fs.cpSync(path.join(svelteBuildDir, file), path.join(destinationDir, destFileName));
  }
};
