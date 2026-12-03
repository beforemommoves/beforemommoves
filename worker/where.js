// Before Mom Moves: approximate-location helper (Cloudflare Worker).
// Deployed (see wrangler.toml) as a Worker custom domain at https://geo.beforemommoves.com/,
// which GEO_URL in index.html points at. It reads Cloudflare's own estimate of where
// the request came from (no browser prompt, nothing stored) and returns:
//   { country, regionCode, region, city, latitude, longitude }
// The page uses regionCode to open on the visitor's state and the coordinates
// to sort that state's homes nearest first.
export default {
  async fetch(request) {
    const cf = request.cf || {};
    const body = {
      country: cf.country || null,
      regionCode: cf.regionCode || null,
      region: cf.region || null,
      city: cf.city || null,
      latitude: cf.latitude != null ? Number(cf.latitude) : null,
      longitude: cf.longitude != null ? Number(cf.longitude) : null,
    };
    return new Response(JSON.stringify(body), {
      headers: {
        "content-type": "application/json; charset=utf-8",
        "cache-control": "private, no-store",
        "access-control-allow-origin": "*",
      },
    });
  },
};
