const test = require("node:test");
const assert = require("node:assert");
const H = require("../app/static/heading.js");

const RAD = Math.PI / 180;
const mul = (a, b) => a.map((r) => b[0].map((_, j) => r.reduce((s, v, k) => s + v * b[k][j], 0)));
const Rz = (t) => [[Math.cos(t), -Math.sin(t), 0], [Math.sin(t), Math.cos(t), 0], [0, 0, 1]];
const Rx = (t) => [[1, 0, 0], [0, Math.cos(t), -Math.sin(t)], [0, Math.sin(t), Math.cos(t)]];
const Ry = (t) => [[Math.cos(t), 0, Math.sin(t)], [0, 1, 0], [-Math.sin(t), 0, Math.cos(t)]];
const close = (got, want, msg) => assert.ok(Math.abs(((got - want + 540) % 360) - 180) < 0.01, `${msg}: ${got} != ${want}`);

// W3C alpha grows anticlockwise, so facing compass direction d while upright means alpha = -d.
test("portrait, held upright", () => {
  for (const d of [0, 45, 90, 180, 270, 359]) close(H.cameraHeading(360 - d, 90, 0).heading, d, "portrait " + d);
});

test("portrait, tilted up or down keeps the heading", () => {
  for (const beta of [50, 70, 89, 91, 110, 130]) close(H.cameraHeading(270, beta, 0).heading, 90, "beta " + beta);
  assert.ok(H.cameraHeading(0, 110, 0).pitch > 0, "tipped back looks up");
  assert.ok(H.cameraHeading(0, 70, 0).pitch < 0);
});

test("landscape both ways gives the same heading as portrait", () => {
  for (const d of [0, 90, 200]) {
    // Top of phone pointing left (gamma -90) or right (gamma +90) while the camera faces d.
    close(H.cameraHeading(90 - d, 0, -90).heading, d, "left " + d);
    close(H.cameraHeading(270 - d, 0, 90).heading, d, "right " + d);
  }
});

test("matches the full rotation matrix for arbitrary attitudes", () => {
  for (let a = 0; a < 360; a += 37) for (let b = -170; b < 180; b += 23) for (let g = -89; g < 90; g += 19) {
    const R = mul(mul(Rz(a * RAD), Rx(b * RAD)), Ry(g * RAD));
    const [e, n] = [-R[0][2], -R[1][2]];
    if (Math.hypot(e, n) < 0.3) continue;
    close(H.cameraHeading(a, b, g).heading, (Math.atan2(e, n) / RAD + 360) % 360, `${a},${b},${g}`);
  }
});

test("no heading when lying flat", () => {
  assert.strictEqual(H.cameraHeading(123, 0, 0).heading, null);
  assert.strictEqual(H.cameraHeading(123, 180, 0).heading, null);
});

test("iOS calibration while flat carries over to upright", () => {
  const zero = 77; // iOS alpha = true alpha - arbitrary zero
  for (const facing of [0, 135, 300]) {
    // Phone tilted 30 degrees: compass reports where the top points.
    const R = mul(Rz((360 - facing) * RAD), Rx(30 * RAD));
    const compass = (Math.atan2(R[0][1], R[1][1]) / RAD + 360) % 360;
    close(compass, facing, "top of phone");
    const offset = H.iosOffset(compass, 360 - facing - zero);
    close(H.cameraHeading(360 - facing - zero + offset, 95, 0).heading, facing, "raised " + facing);
  }
  assert.ok(H.iosCalibratable(30, 0));
  assert.ok(!H.iosCalibratable(90, 0));
  assert.ok(!H.iosCalibratable(0, -90));
  close(H.blendAngle(350, 10, 0.5), 0, "wraps");
});
