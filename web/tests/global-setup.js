// Builds web/dist before the tests. PYTHON must be 3.12 or newer.
const {execFileSync} = require("node:child_process");
const path = require("node:path");

module.exports = async () => {
  const web = path.resolve(__dirname, "..");
  const python = process.env.PYTHON || "python3";
  execFileSync(python, [path.join(web, "build.py"), "--out", path.join(web, "dist")], {
    stdio: "inherit",
  });
};
