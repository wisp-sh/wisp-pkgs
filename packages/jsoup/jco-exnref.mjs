// Pass JCO's documented Wasm EH option without changing the authenticated CLI.
// Wisp uses the same Node environment for pack and admission regeneration.
import {realpathSync} from 'node:fs';
if (process.argv[2] === 'transpile' && process.env.WISP_JCO &&
    realpathSync(process.argv[1]) === realpathSync(process.env.WISP_JCO) &&
    !process.argv.includes('--bindgen-enable-wasm-exnref')) {
  process.argv.push('--bindgen-enable-wasm-exnref');
}
