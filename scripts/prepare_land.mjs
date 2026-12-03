/** Natural Earth via world-atlas (ISC). No third-party map calls at runtime. */
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {feature} from 'topojson-client';
const require = createRequire(import.meta.url);
const topo = JSON.parse(await readFile(require.resolve('world-atlas/land-110m.json'), 'utf8'));
const land = feature(topo, topo.objects.land);
const collection = land.type === 'FeatureCollection' ? land : {type:'FeatureCollection',features:[land]};
await mkdir('public/data', {recursive:true});
await writeFile('public/data/land.geojson', JSON.stringify(collection));
console.log(`Prepared land.geojson (${collection.features.length} features).`);
