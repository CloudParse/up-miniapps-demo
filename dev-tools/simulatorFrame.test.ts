import assert from "node:assert/strict";
import { test } from "node:test";
import { simulatorFrameFrom } from "../miniapp/src/lib/simulatorFrame.ts";

test("?frame=0 turns the simulator phone mock off", () => {
  assert.equal(simulatorFrameFrom("?frame=0"), false);
  assert.equal(simulatorFrameFrom("?user=a&frame=0"), false);
  // The first value wins.
  assert.equal(simulatorFrameFrom("?frame=0&frame=1"), false);
});

test("the simulator phone mock stays on by default", () => {
  assert.equal(simulatorFrameFrom(""), true);
  assert.equal(simulatorFrameFrom("?frame=1"), true);
  assert.equal(simulatorFrameFrom("?frame=false"), true);
  assert.equal(simulatorFrameFrom("?other=0"), true);
});
