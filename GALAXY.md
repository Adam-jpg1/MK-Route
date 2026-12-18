# Galaxy workspace

Choose Overview to see the scene. The upper right expand control fills the window. Escape returns to routing. The pause button remembers the preference. A first launch honors reduced motion. Animation suspends while hidden or outside the viewport and targets 10 fps during forwarding, 24 fps otherwise. Hardware and WebView2 settings affect actual frame rate. Without WebGL the app uses a drifting cloud layer over a static illustration.

The WebGL scene uses a precomputed table of null geodesics in Schwarzschild geometry to approximate the first two crossings of an inclined thin disk. Gas, colors, beaming, planets, jets, stellar positions and the illustrated galaxy textures are artistic. The scene is independent of live network telemetry. The apparent motions and scales do not represent physical time or a specific observed object.

References include [NASA Goddard and Jeremy Schnittman’s visualization](https://svs.gsfc.nasa.gov/13326/) and the [EHT M87 observations](https://eventhorizontelescope.org/press-release-april-10-2019-astronomers-capture-first-image-black-hole). No NASA footage or EHT data is bundled. The MK icon comes from MK Tweaks App/mk.ico.

Run npm ci, npm run build and node release/sky-preview.mjs to produce MK-Route-Galaxy.html. Open the standalone scene in a WebGL browser. The file contains no networking service or access codes. The desktop build is separate.
