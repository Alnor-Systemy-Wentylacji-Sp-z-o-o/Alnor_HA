// VM/browser doubles do not provide an ES-module loader. Keep the actual shared
// implementation and component together, scoped to avoid global collisions.
const fs = require('node:fs');
const path = require('node:path');
module.exports = function source(filename) {
  const localization = fs.readFileSync(path.join(__dirname, '../assets/alnor-localize.js'), 'utf8')
    .replace(/^export /gm, '');
  const component = fs.readFileSync(filename, 'utf8')
    .replace(/^import \{localize\} from .*;\r?\n/gm, '');
  return `(() => {\n${localization}\n${component}\n})();`;
};
