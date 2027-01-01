// Compass math. Device axes: x = screen right, y = screen top, z = out of the screen.
// W3C orientation is R = Rz(alpha) Rx(beta) Ry(gamma) into Earth axes (East, North, Up).
(function (root) {
  const RAD = Math.PI / 180;
  const norm = (deg) => ((deg % 360) + 360) % 360;

  // Direction the BACK camera faces, i.e. device -z expressed in Earth axes.
  // It is a fixed device axis, so screen rotation (portrait/landscape) needs no correction.
  function cameraHeading(alpha, beta, gamma) {
    const a = alpha * RAD, b = beta * RAD, g = gamma * RAD;
    const east = -Math.sin(g) * Math.cos(a) - Math.cos(g) * Math.sin(b) * Math.sin(a);
    const north = -Math.sin(g) * Math.sin(a) + Math.cos(g) * Math.sin(b) * Math.cos(a);
    const up = -Math.cos(g) * Math.cos(b);
    const pitch = Math.asin(Math.max(-1, Math.min(1, up))) / RAD;
    // Pointing nearly straight up or down has no meaningful heading.
    const heading = Math.hypot(east, north) < 0.25 ? null : norm(Math.atan2(east, north) / RAD);
    return { heading, pitch };
  }

  // iOS: alpha has an arbitrary zero and webkitCompassHeading describes the TOP of the phone,
  // which is only unambiguous while the phone is fairly flat. There, top heading = -alpha.
  function iosCalibratable(beta, gamma) {
    return beta > -30 && beta < 55 && Math.abs(gamma) < 35;
  }
  function iosOffset(compass, alpha) {
    return norm(360 - compass - alpha);
  }
  // Move an angle a fraction of the way towards another, the short way round.
  function blendAngle(from, to, weight) {
    return norm(from + (norm(to - from + 180) - 180) * weight);
  }

  const api = { norm, cameraHeading, iosCalibratable, iosOffset, blendAngle };
  if (typeof module !== "undefined") module.exports = api;
  else root.Heading = api;
})(this);
