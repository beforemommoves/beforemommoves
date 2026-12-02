// Before Mom Moves: approximate-location helper (Cloudflare Worker).
// Route it at beforemommoves.com/where and beforedadmoves.com/where, then set
// GEO_URL = '/where' in index.html. It reads Cloudflare's own estimate of where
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
