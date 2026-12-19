/* Exercise both webpack route components from a staged OEM package. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const test = require("node:test");
const stage = process.argv[2];
for (const [file, chunk, id] of [
  ["chunk-2d213e6a.55213edf.js", "chunk-2d213e6a", "af3b"],
  ["chunk-2d0ac0aa.35b5718e.js", "chunk-2d0ac0aa", "189f"],
]) {
  test(chunk + " renders a local notice on direct navigation", () => {
    const win = {};
    const js = fs.readFileSync(path.join(stage, "files/www/assets/js", file), "utf8");
    vm.runInNewContext(js, {window: win});
    const [[names, modules]] = win.webpackJsonp;
    assert.deepEqual(Array.from(names), [chunk]);
    const exports = {};
    modules[id]({}, exports, {r() {}});
    const component = exports.default;
    assert.deepEqual(Object.keys(component), ["render"]);
    assert.deepEqual(component.render((tag, text) => [tag, text]),
      ["p", "Cloud management is unavailable on this firmware."]);
  });
}
