// Build-time loader for maplibre-gl's main file (F-ATLAS finding 7; wired in next.config.ts `turbopack.rules`).
//
// maplibre-gl.mjs works out its own default worker address from a variable holding `import.meta.url`
// (`let e=import.meta.url; … new URL(\`./${t}\`, e)`). The bundler reads that as "any file next to this module" and
// copied every file of maplibre-gl/dist (~5 MB: both engines, dev builds) into the build. The Atlas never uses that
// default (worker-url.ts sets the worker address, which emits just the minified worker), so the variable is made
// opaque to the bundler; at run time the value is the same string. Pinned to maplibre-gl 6.22.0: if an upgrade changes
// the text, the file is left as it is (the build still works, only bigger) and a test fails (guards.test.ts).
const FROM = 'let e=import.meta.url;'
const TO = 'let e=globalThis.String(import.meta.url);'

module.exports = function maplibreBuildLoader(source) {
  return source.includes(FROM) ? source.replace(FROM, TO) : source
}
module.exports.FROM = FROM
module.exports.TO = TO
