// Use the exact Phase 2 wire schedules. No detector, file access or JS at runtime.
import {probe} from '../bench/probe.mjs';
import {writeFileSync} from 'node:fs';
let text='// Generated from bench/probe.mjs\n';
for(const rate of [44100,48000]){
  const a=probe(rate).messages;
  text+='static constexpr Wire probe'+rate+'[]={\n'+a.map(({d,bytes})=>'  {'+[d,...bytes].join(',')+'},').join('\n')+'\n};\n';
}
writeFileSync(process.argv[2],text);
