import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const { listify } = await import(pathToFileURL(resolve(process.argv[2], 'src/kicad/tokenizer.ts')));
assert.deepEqual(listify('(at 1e-06 -1E-05 0)'), [['at', 1e-6, -1e-5, 0]]);
assert.deepEqual(listify('(e4 +3V3 123e0567-e89b-12d3-a456-426614174000 "1e-06")'),
    [['e4', '+3V3', '123e0567-e89b-12d3-a456-426614174000', '1e-06']]);
console.log('KiCanvas accepts numeric exponents without changing identifiers or quoted strings.');
