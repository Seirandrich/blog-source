import { warnSourceImages } from '../site/lib/image-fallback.mjs';

// Run before Astro can reuse/background a static preview server, so warnings
// always reach the terminal that invoked make serve / npm run preview.
await warnSourceImages();
